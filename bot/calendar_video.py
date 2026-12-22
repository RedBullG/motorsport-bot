"""Reel „Calendarul sezonului”: fiecare etapă apare pe rând (~1 s), cu traseul circuitului desenat cu lumină."""
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from . import audio, calendar_post as cp, config
from .render import font, slant_label
from .video import VW, VH, FPS, MX, ease, trace_path, find_circuit

ROUND_S = 1.05
INTRO_S = 1.8
OUTRO_S = 2.4


def _fit_norm(pts, box):
    """Puncte deja normalizate (y în jos) → încadrate în box, 720 de puncte egal distanțate."""
    xy = np.array(pts, dtype=np.float64)
    xy = np.vstack([xy, xy[:1]])
    xy -= xy.min(0)
    x0, y0, x1, y1 = box
    sc = min((x1 - x0) / max(xy[:, 0].max(), 1e-9), (y1 - y0) / max(xy[:, 1].max(), 1e-9))
    xy = xy * sc
    xy += [x0 + ((x1 - x0) - xy[:, 0].max()) / 2, y0 + ((y1 - y0) - xy[:, 1].max()) / 2]
    seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
    t = np.linspace(0, seg[-1], 720, endpoint=False)
    return np.c_[np.interp(t, seg, xy[:, 0]), np.interp(t, seg, xy[:, 1])]


def _rgba():
    return Image.new("RGBA", (VW, VH), (0, 0, 0, 0))


def _np(im):
    return np.asarray(im)


def _over(frame, layer, a=1.0, dx=0):
    if dx:
        layer = np.roll(layer, dx, axis=1)
        if dx > 0:
            layer[:, :dx] = 0
    A = (layer[:, :, 3:4].astype(np.float32) / 255.0) * a
    rgb = layer[:, :, 2::-1].astype(np.float32)
    frame[:] = (frame * (1 - A) + rgb * A).astype(np.uint8)


def _background(accent):
    y, x = np.mgrid[0:VH, 0:VW].astype(np.float32)
    g = np.exp(-(((x - VW * 0.85) / 700) ** 2 + ((y - VH * 0.25) / 800) ** 2))
    base = np.zeros((VH, VW, 3), np.float32) + 10
    acc = np.array(accent[::-1], np.float32)
    base += g[..., None] * acc * 0.28
    for k in range(-VH, VW, 60):                    # dungi diagonale fine
        cv2.line(base, (k, VH), (k + int(VH * 0.6), 0), (18, 18, 22), 2)
    return np.clip(base, 0, 255).astype(np.uint8)


def _header(series, season, accent):
    im = _rgba()
    d = ImageDraw.Draw(im)
    slant_label(im, MX, 110, config.SERIES_STYLE[series]["label"], font("cond", 44), accent, h=66)
    d.text((MX, 200), f"{season} CALENDAR", font=font("cond", 46), fill=(235, 235, 240, 255))
    d.text((VW - MX, 1790), f"@{config.INSTAGRAM_USER.upper()}", font=font("cond", 36),
           fill=(200, 200, 205, 255), anchor="ra")
    return _np(im)


def _round_layer(r, n, accent):
    im = _rgba()
    d = ImageDraw.Draw(im)
    d.text((MX - 8, 330), f"{r['r']:02d}", font=font("display", 300), fill=tuple(accent) + (255,))
    d.text((MX + 2, 650), f"/ {n}", font=font("cond", 44), fill=(170, 170, 178, 255))
    name = r["gp"].upper()
    f = font("display", 170 if len(name) <= 8 else (130 if len(name) <= 11 else 104))
    d.text((MX, 1240), name, font=f, fill=(255, 255, 255, 255))
    d.text((MX, 1450), f"{cp.span(r['start'], r['end'])}  ·  {r['circuit'].upper()}", font=font("cond", 58),
           fill=(230, 230, 235, 255))
    if r.get("sprint"):
        slant_label(im, MX, 1550, "SPRINT", font("cond", 44), accent, h=66)
    return _np(im)


def _intro_layer(series, cal, accent):
    im = _rgba()
    d = ImageDraw.Draw(im)
    rs = cal["rounds"]
    d.text((MX - 8, 560), str(cal["season"]), font=font("display", 330), fill=tuple(accent) + (255,))
    d.text((MX, 930), "SEASON", font=font("display", 200), fill=(255, 255, 255, 255))
    d.text((MX, 1130), "CALENDAR", font=font("display", 200), fill=(255, 255, 255, 255))
    sp = sum(1 for r in rs if r.get("sprint"))
    d.text((MX, 1380), f"{len(rs)} ROUNDS" + (f"  ·  {sp} SPRINTS" if sp else ""), font=font("cond", 64),
           fill=tuple(accent) + (255,))
    return _np(im)


def _outro_layer(accent):
    im = _rgba()
    d = ImageDraw.Draw(im)
    d.text((MX, 700), "SAVE IT.", font=font("display", 210), fill=(255, 255, 255, 255))
    d.text((MX, 920), "DON'T MISS", font=font("display", 150), fill=tuple(accent) + (255,))
    d.text((MX, 1080), "A RACE.", font=font("display", 150), fill=tuple(accent) + (255,))
    slant_label(im, MX, 1320, f"FOLLOW @{config.INSTAGRAM_USER.upper()}", font("cond", 48), accent, h=78)
    return _np(im)


def make_calendar_video(series, out_path, seed=0):
    cal = cp.load(series)
    accent = config.SERIES_STYLE[series]["accent"]
    rs = cal["rounds"]
    total = INTRO_S + ROUND_S * len(rs) + OUTRO_S
    acc_bgr = tuple(int(c) for c in accent[::-1])
    bg = _background(accent)
    head = _header(series, cal["season"], accent)
    layers = [_round_layer(r, len(rs), accent) for r in rs]
    intro, outro = _intro_layer(series, cal, accent), _outro_layer(accent)
    traces = []
    for r in rs:
        tr = None
        if series == "F1":
            _, coords = find_circuit({"circuit": r["circuit"]})
            if coords:
                tr = trace_path(coords, (420, 340, VW - MX, 1150)).astype(np.int32)
        else:                                   # MotoGP: traseul din planul oficial motogp.com
            pts = cp._motogp_track(r)
            if pts is not None:
                tr = _fit_norm(pts, (420, 340, VW - MX, 1150)).astype(np.int32)
        traces.append(tr)

    tmp = Path(tempfile.mkdtemp())
    wav = tmp / "m.wav"
    audio.mix_track(total, [], wav, seed=seed, style="bright_pop")
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{VW}x{VH}",
           "-r", str(FPS), "-i", "-", "-i", str(wav), "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
           "-pix_fmt", "yuv420p", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "160k",
           "-ar", "44100", "-shortest", "-movflags", "+faststart", str(out_path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for fi in range(int(total * FPS)):
        t = fi / FPS
        frame = bg.copy()
        if t < INTRO_S:
            _over(frame, intro, min(1.0, t / 0.25), dx=int(80 * (1 - ease(min(1, t / 0.35)))))
        elif t < INTRO_S + ROUND_S * len(rs):
            k = min(len(rs) - 1, int((t - INTRO_S) / ROUND_S))
            local = t - INTRO_S - k * ROUND_S
            tr = traces[k]
            if tr is not None:
                n = len(tr)
                m = max(2, int(n * ease(min(1.0, local / 0.75))))
                pts = tr[:m].reshape(-1, 1, 2)
                glow = np.zeros_like(frame)
                cv2.polylines(glow, [pts], local >= 0.75, acc_bgr, 26, cv2.LINE_AA)
                glow = cv2.GaussianBlur(glow, (0, 0), 9)
                cv2.add(frame, glow, dst=frame)
                cv2.polylines(frame, [pts], local >= 0.75, (255, 255, 255), 6, cv2.LINE_AA)
                cv2.circle(frame, tuple(int(v) for v in tr[m - 1]), 12, (255, 255, 255), -1, cv2.LINE_AA)
            a = min(1.0, local / 0.12)
            _over(frame, layers[k], a, dx=int(60 * (1 - ease(min(1, local / 0.18)))))
            # bara de progres a sezonului
            x1 = MX + int((VW - 2 * MX) * (k + min(1, local / ROUND_S)) / len(rs))
            cv2.rectangle(frame, (MX, 300), (VW - MX, 306), (60, 60, 66), -1)
            cv2.rectangle(frame, (MX, 300), (x1, 306), acc_bgr, -1)
        else:
            lt = t - INTRO_S - ROUND_S * len(rs)
            _over(frame, outro, min(1.0, lt / 0.25), dx=int(80 * (1 - ease(min(1, lt / 0.35)))))
        _over(frame, head)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError("ffmpeg a eșuat")
    return {"duration": round(total, 1), "rounds": len(rs)}

"""Seria video „EXPLAINED” (Reel / Short, ~45-50 s): un subiect explicat pe capitole, cu harta traseului
desenată etapă cu etapă. Conținutul fiecărui episod stă în data/explained/<id>.json (date verificate)."""
import json
import math
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from . import audio, config
from .render import WHITE, fit_text, font, on_color, slant_label, vmetrics
from .video import FPS, MX, VH, VW, ease

INTRO_S = 2.6
ITEM_S = 1.7
OUTRO_S = 4.2
SAND = (236, 196, 140)


def load(eid):
    return json.load(open(config.ROOT / "data" / "explained" / f"{eid}.json"))


# ---------- straturi decupate (rapid la compunere) ----------
class Layer:
    def __init__(self, im):
        a = np.asarray(im)
        ys, xs = np.nonzero(a[:, :, 3])
        if len(xs) == 0:
            self.x = self.y = 0
            self.rgb = np.zeros((1, 1, 3), np.float32)
            self.a = np.zeros((1, 1, 1), np.float32)
            return
        x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        crop = a[y0:y1, x0:x1]
        self.x, self.y = int(x0), int(y0)
        self.rgb = crop[:, :, 2::-1].astype(np.float32)       # BGR pentru OpenCV/ffmpeg
        self.a = crop[:, :, 3:4].astype(np.float32) / 255.0

    def draw(self, frame, alpha=1.0, dx=0, dy=0):
        if alpha <= 0.01:
            return
        h, w = self.a.shape[:2]
        x, y = self.x + int(dx), self.y + int(dy)
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(VW, x + w), min(VH, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        sa = self.a[y0 - y:y1 - y, x0 - x:x1 - x] * alpha
        sr = self.rgb[y0 - y:y1 - y, x0 - x:x1 - x]
        roi = frame[y0:y1, x0:x1].astype(np.float32)
        frame[y0:y1, x0:x1] = (roi * (1 - sa) + sr * sa).astype(np.uint8)


def _rgba():
    return Image.new("RGBA", (VW, VH), (0, 0, 0, 0))


def _bg(accent):
    y, x = np.mgrid[0:VH, 0:VW].astype(np.float32)
    g = np.exp(-(((x - VW * 0.8) / 760) ** 2 + ((y - VH * 0.3) / 900) ** 2))
    base = np.zeros((VH, VW, 3), np.float32) + 11
    base += g[..., None] * np.array(accent[::-1], np.float32) * 0.30
    for k in range(-VH, VW, 60):
        cv2.line(base, (k, VH), (k + int(VH * 0.6), 0), (19, 19, 23), 2)
    return np.clip(base, 0, 255).astype(np.uint8)


def _header(series_label, accent, kicker):
    im = _rgba()
    x = slant_label(im, MX, 150, series_label, font("cond", 40), accent, h=62, pad=24)
    slant_label(im, x + 10, 150, kicker, font("cond", 40), (14, 14, 16), WHITE, h=62, pad=24, outline=True)
    ImageDraw.Draw(im).text((MX, 236), config.HANDLE, font=font("cond", 32), fill=(200, 200, 206, 255))
    return Layer(im)


def _title_layer(kicker, title, accent, y=330):
    im = _rgba()
    d = ImageDraw.Draw(im)
    kf = font("cond", 50)
    spaced = "  ".join(kicker.upper())
    d.text((MX, y), spaced, font=kf, fill=(235, 235, 240, 255))
    f, lines, lh = fit_text(d, title.upper(), "display", VW - 2 * MX, 260, 160, 90, 1.0, 2)
    top, vh = vmetrics(f, len(lines), lh)
    for i, line in enumerate(lines):
        d.text((MX, y + 70 - top + i * lh), line, font=f, fill=tuple(accent) + (255,))
    return Layer(im), y + 70 + vh


def _item_layer(i, it, accent, y):
    """Un punct: număr mare / valoare mare + etichetă + o propoziție."""
    im = _rgba()
    d = ImageDraw.Draw(im)
    big = it.get("big") or f"{i + 1:02d}"
    bf = font("display", 120 if it.get("big") else 130)
    col = tuple(accent) if (i == 2 and not it.get("big")) else WHITE
    d.text((MX, y), big, font=bf, fill=col + (255,))
    bw = d.textlength(big, font=bf)
    tx = MX + (bw + 34 if not it.get("big") else 0)
    ty = y + (8 if not it.get("big") else 140)
    if not it.get("big"):
        d.line([(tx - 18, y + 14), (tx - 18, y + 150)], fill=col + (255,), width=4)
    d.text((tx, ty), it["label"].upper(), font=font("cond", 52), fill=col + (255,))
    tf, tl, tlh = fit_text(d, it["text"], "body_med", VW - MX - tx, 120, 40, 32, 1.22, 3)
    for k, line in enumerate(tl):
        d.text((tx, ty + 66 + k * tlh), line, font=tf, fill=(225, 225, 230, 255))
    h = (ty - y) + 66 + len(tl) * tlh
    return Layer(im), y + max(h, 150) + 46


def _note_layer(note, accent, y):
    im = _rgba()
    d = ImageDraw.Draw(im)
    tf, tl, tlh = fit_text(d, note["text"], "body_med", VW - 2 * MX - 80, 140, 40, 32, 1.22, 3)
    h = 40 + 62 + len(tl) * tlh + 30
    d.rounded_rectangle([MX, y, VW - MX, y + h], 26, fill=(28, 24, 20, 225), outline=tuple(accent) + (255,), width=3)
    d.text((VW // 2, y + 40), note["title"].upper(), font=font("cond", 48), fill=tuple(accent) + (255,), anchor="mt")
    for k, line in enumerate(tl):
        d.text((VW // 2, y + 108 + k * tlh), line, font=tf, fill=(235, 235, 240, 255), anchor="mt")
    return Layer(im)


# ---------- harta ----------
def _projector(box, lon0=-16.6, lon1=-0.4, lat0=23.2, lat1=38.4):
    x0, y0, x1, y1 = box
    k = math.cos(math.radians((lat0 + lat1) / 2))
    sx = (x1 - x0) / ((lon1 - lon0) * k)
    sy = (y1 - y0) / (lat1 - lat0)
    s = min(sx, sy)
    ox = x0 + ((x1 - x0) - (lon1 - lon0) * k * s) / 2
    oy = y0 + ((y1 - y0) - (lat1 - lat0) * s) / 2
    return lambda lon, lat: (ox + (lon - lon0) * k * s, oy + (lat1 - lat) * s)


def _land_layer(proj, accent, box):
    geo = json.load(open(config.ROOT / "data" / "geo_iberia_maghreb.json"))
    im = _rgba()
    d = ImageDraw.Draw(im)
    fill = (54, 45, 35, 255)
    for ring in geo["land"]:                         # doar uscatul, fără granițe între țări
        pts = [proj(x, y) for x, y in ring]
        d.polygon(pts, fill=fill, outline=fill)
    for name, lon, lat in (("PORTUGAL", -7.9, 38.0), ("MOROCCO", -7.6, 34.0), ("ATLANTIC", -13.0, 33.0),
                           ("MEDITERRANEAN", -3.6, 36.6)):
        x, y = proj(lon, lat)
        d.text((x, y), name, font=font("cond", 32), fill=(125, 112, 95, 255), anchor="mm")
    # harta rămâne în chenarul ei, cu margini estompate (nu intră peste titlu sau cifre)
    x0, y0, x1, y1 = box
    m = np.zeros((VH, VW), np.float32)
    m[y0:y1, x0 - MX:x1 + MX] = 1.0
    m = cv2.GaussianBlur(m, (0, 0), 28)
    a = np.asarray(im).copy()
    a[:, :, 3] = (a[:, :, 3].astype(np.float32) * m).astype(np.uint8)
    return Layer(Image.fromarray(a))


def _route_points(stops, proj):
    pts = [proj(s["lon"], s["lat"]) for s in stops]
    segs = []
    for i in range(len(pts) - 1):
        a, b = np.array(pts[i]), np.array(pts[i + 1])
        n = max(2, int(np.linalg.norm(b - a) / 3))
        line = [tuple(a + (b - a) * t) for t in np.linspace(0, 1, n)]
        segs.append({"pts": np.array(line), "sea": bool(stops[i + 1].get("sea")), "to": i + 1})
    total = sum(len(s["pts"]) for s in segs)
    return pts, segs, total


def _stop_labels(stops, pts, accent):
    out = []
    for s, (x, y) in zip(stops, pts):
        if s.get("skip_label"):
            out.append(None)
            continue
        im = _rgba()
        d = ImageDraw.Draw(im)
        side = s.get("side", "right")
        if side == "up":
            d.text((x, y - 64), s["name"], font=font("cond", 38), fill=(255, 255, 255, 255), anchor="mm")
            if s.get("label"):
                d.text((x, y - 30), s["label"], font=font("cond", 28), fill=tuple(accent) + (255,), anchor="mm")
        else:
            anchor = "rm" if side == "left" else "lm"
            tx = x - 24 if side == "left" else x + 24
            d.text((tx, y - 4), s["name"], font=font("cond", 38), fill=(255, 255, 255, 255), anchor=anchor)
            if s.get("label"):
                d.text((tx, y + 32), s["label"], font=font("cond", 28), fill=tuple(accent) + (255,), anchor=anchor)
        out.append(Layer(im))
    return out


def _stage_table(stages, accent):
    """Etapă cu etapă: dată, etapă, traseu, km cronometrați (+ bară proporțională)."""
    rows = []
    mx = max(s.get("special", 0) for s in stages)
    y = 560
    rh = 66
    for s in stages:
        im = _rgba()
        d = ImageDraw.Draw(im)
        f = font("cond", 38)
        dim = s.get("special", 0) == 0
        col = (150, 150, 158, 255) if dim else (255, 255, 255, 255)
        d.text((MX, y), s["date"], font=f, fill=(200, 200, 206, 255))
        d.text((MX + 150, y), s["stage"], font=f, fill=tuple(accent) + (255,) if not dim else col)
        d.text((MX + 330, y), s["route"], font=font("cond", 34), fill=col)
        if s.get("special"):
            w = int(170 * s["special"] / mx)
            d.rectangle([VW - MX - 290, y + 12, VW - MX - 290 + w, y + 30], fill=tuple(accent) + (200,))
            d.text((VW - MX, y), f"{s['special']} KM", font=f, fill=col, anchor="ra")
        rows.append(Layer(im))
        y += rh
    return rows


# ---------- videoclipul ----------
def make_video(eid, out_path, seed=0):
    ep = load(eid)
    series = ep["series"]
    style = config.SERIES_STYLE.get(series, config.SERIES_STYLE["OTHER"])
    accent = style["accent"]
    acc_bgr = tuple(int(c) for c in accent[::-1])
    bg = _bg(accent)
    head = {}

    # plan: (start, end, kind, payload)
    plan = []
    t = 0.0
    plan.append((t, t + INTRO_S, "intro", None))
    t += INTRO_S
    for ch in ep["chapters"]:
        n = len(ch["items"])
        dur = 1.0 + n * ITEM_S + (1.6 if ch.get("note") else 0) + 1.4 + (3.0 if ch.get("map") else 0)
        plan.append((t, t + dur, "chapter", ch))
        t += dur
        if ch.get("map") and ep.get("stages"):
            sd = 1.0 + 0.28 * len(ep["stages"]) + 2.6
            plan.append((t, t + sd, "stages", None))
            t += sd
    plan.append((t, t + OUTRO_S, "outro", None))
    total = t + OUTRO_S

    # straturi pregătite o singură dată
    intro = _rgba()
    d = ImageDraw.Draw(intro)
    if ep.get("title_lines"):
        lines = ep["title_lines"]
        f = font("display", 230)
        while max(d.textlength(x, font=f) for x in lines) > VW - 2 * MX and f.size > 120:
            f = font("display", f.size - 8)
        lh = int(f.size * 0.95)
    else:
        f, lines, lh = fit_text(d, ep["title"], "display", VW - 2 * MX, 420, 230, 120, 0.95, 2)
    top, vh = vmetrics(f, len(lines), lh)
    for i, line in enumerate(lines):
        d.text((MX, 640 - top + i * lh), line, font=f, fill=WHITE + (255,))
    ky = 640 + vh + 30
    d.text((MX, ky), ep["kicker"], font=font("display", 170), fill=tuple(accent) + (255,))
    tag = ("  " if len(ep["tagline"]) <= 24 else " ").join(ep["tagline"])
    tf = font("cond", 40)
    while d.textlength(tag, font=tf) > VW - 2 * MX and tf.size > 26:
        tf = font("cond", tf.size - 2)
    d.text((MX, ky + 210), tag, font=tf, fill=(230, 230, 236, 255))
    intro_l = Layer(intro)

    chapters = {}
    map_box = (MX, 520, VW - MX, 1270)
    proj = _projector(map_box)
    land = _land_layer(proj, accent, map_box)
    pts, segs, nroute = _route_points(ep["map"], proj) if ep.get("map") else (None, None, 0)
    labels = _stop_labels(ep["map"], pts, accent) if pts else []
    for ch in ep["chapters"]:
        tl, y = _title_layer(ch["kicker"], ch["title"], accent)
        items = []
        if ch.get("map"):
            # pe capitolul cu harta, cifrele stau jos, pe un singur rând fiecare
            yy = 1320
            for i, it in enumerate(ch["items"]):
                im = _rgba()
                dd = ImageDraw.Draw(im)
                dd.text((MX, yy), it["big"], font=font("display", 96), fill=tuple(accent) + (255,))
                bw = dd.textlength(it["big"], font=font("display", 96))
                dd.text((MX + bw + 28, yy + 8), it["label"], font=font("cond", 42), fill=(255, 255, 255, 255))
                dd.text((MX + bw + 28, yy + 58), it["text"], font=font("body_med", 32), fill=(215, 215, 222, 255))
                items.append(Layer(im))
                yy += 128
        else:
            y = max(y + 60, 640)
            for i, it in enumerate(ch["items"]):
                L, y = _item_layer(i, it, accent, y)
                items.append(L)
        note = _note_layer(ch["note"], accent, y + 10) if ch.get("note") else None
        chapters[id(ch)] = (tl, items, note)
    stages_title, _ = _title_layer("STAGE BY STAGE", "THE ROUTE", accent)
    stage_rows = _stage_table(ep["stages"], accent) if ep.get("stages") else []

    outro = _rgba()
    d = ImageDraw.Draw(outro)
    p = ep["poll"]
    slant_label(outro, MX, 520, "YOUR CALL", font("cond", 46), accent, h=70, pad=26)
    d = ImageDraw.Draw(outro)
    f, lines, lh = fit_text(d, p["question"].upper(), "display", VW - 2 * MX, 420, 150, 84, 1.0, 3)
    top, vh = vmetrics(f, len(lines), lh)
    y = 630
    for i, line in enumerate(lines):
        d.text((MX, y - top + i * lh), line, font=f, fill=WHITE + (255,))
    y += vh + 60
    for letter, opt in (("A", p["a"]), ("B", p["b"])):
        bh = 104
        d.rounded_rectangle([MX, y, VW - MX, y + bh], 18, fill=(18, 18, 22, 240), outline=tuple(accent) + (255,), width=4)
        d.rounded_rectangle([MX + 14, y + 14, MX + bh - 14, y + bh - 14], 12, fill=tuple(accent) + (255,))
        d.text((MX + bh / 2, y + bh / 2 + 2), letter, font=font("display", 64), fill=on_color(accent) + (255,), anchor="mm")
        d.text((MX + bh + 18, y + bh / 2 + 2), opt.upper(), font=font("cond", 56), fill=WHITE + (255,), anchor="lm")
        y += bh + 26
    d.text((MX, y + 20), "COMMENT  A  OR  B", font=font("cond", 50), fill=tuple(accent) + (255,))
    slant_label(outro, MX, y + 120, f"FOLLOW @{config.INSTAGRAM_USER.upper()}", font("cond", 44), accent, h=70)
    ImageDraw.Draw(outro).text((MX, y + 210), "60-SECOND MOTORSPORT NEWS & RACE TIMES", font=font("cond", 38),
                               fill=(235, 235, 240, 255))
    outro_l = Layer(outro)
    header = _header(style["label"], accent, ep.get("header", "EXPLAINED"))

    tmp = Path(tempfile.mkdtemp())
    wav = tmp / "m.wav"
    audio.mix_track(total, [], wav, seed=seed, style="bright_pop")
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{VW}x{VH}",
           "-r", str(FPS), "-i", "-", "-i", str(wav), "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
           "-pix_fmt", "yuv420p", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "160k",
           "-ar", "44100", "-shortest", "-movflags", "+faststart", str(out_path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    def slide_in(lt, delay=0.0, dist=70):
        u = min(1.0, max(0.0, (lt - delay) / 0.3))
        return u, dist * (1 - ease(u))

    for fi in range(int(total * FPS)):
        t = fi / FPS
        frame = bg.copy()
        seg = next(s for s in plan if s[0] <= t < s[1] or s is plan[-1])
        t0, t1, kind, ch = seg
        lt = t - t0
        if kind == "intro":
            a, dx = slide_in(lt)
            intro_l.draw(frame, a, dx=dx)
        elif kind == "chapter":
            tl, items, note = chapters[id(ch)]
            a, dx = slide_in(lt)
            tl.draw(frame, a, dx=dx)
            base = 1.0
            if ch.get("map"):
                land.draw(frame, min(1.0, lt / 0.4))
                # traseul, desenat progresiv
                prog = ease(min(1.0, max(0.0, (lt - 0.5) / 3.6)))
                left = int(nroute * prog)
                reached = 0
                for sgm in segs:
                    if left <= 0:
                        break
                    sp = sgm["pts"][:left].astype(np.int32)
                    left -= len(sgm["pts"])
                    if len(sp) < 2:
                        continue
                    if sgm["sea"]:
                        for k in range(0, len(sp) - 1, 6):
                            cv2.line(frame, tuple(sp[k]), tuple(sp[min(k + 3, len(sp) - 1)]), (240, 210, 150), 5,
                                     cv2.LINE_AA)
                    else:
                        glow = np.zeros_like(frame)
                        cv2.polylines(glow, [sp.reshape(-1, 1, 2)], False, acc_bgr, 18, cv2.LINE_AA)
                        frame[:] = cv2.add(frame, cv2.GaussianBlur(glow, (0, 0), 7))
                        cv2.polylines(frame, [sp.reshape(-1, 1, 2)], False, (255, 255, 255), 5, cv2.LINE_AA)
                    if left >= 0:
                        reached = sgm["to"]
                for i in range(len(pts)):
                    if i <= reached:
                        cv2.circle(frame, (int(pts[i][0]), int(pts[i][1])), 11, (255, 255, 255), -1, cv2.LINE_AA)
                        cv2.circle(frame, (int(pts[i][0]), int(pts[i][1])), 11, acc_bgr, 3, cv2.LINE_AA)
                        if labels[i]:
                            labels[i].draw(frame, 1.0)
                base = 4.2
            for i, L in enumerate(items):
                u, ddx = slide_in(lt, base + i * ITEM_S)
                L.draw(frame, u, dx=ddx)
            if note:
                u, ddy = slide_in(lt, base + len(items) * ITEM_S, 50)
                note.draw(frame, u, dy=ddy)
        elif kind == "stages":
            a, dx = slide_in(lt)
            stages_title.draw(frame, a, dx=dx)
            for i, L in enumerate(stage_rows):
                u, ddx = slide_in(lt, 0.8 + i * 0.28, 50)
                L.draw(frame, u, dx=ddx)
        else:
            a, dx = slide_in(lt)
            outro_l.draw(frame, a, dx=dx)
        header.draw(frame)
        # bara de progres a videoclipului (cât mai e)
        cv2.rectangle(frame, (MX, 300), (VW - MX, 305), (60, 60, 66), -1)
        cv2.rectangle(frame, (MX, 300), (MX + int((VW - 2 * MX) * t / total), 305), acc_bgr, -1)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError("ffmpeg a eșuat")
    return {"duration": round(total, 1)}


def texts(ep):
    """(descriere Instagram, titlu YouTube, descriere YouTube)."""
    p = ep["poll"]
    cap = (f"🗳️ {p['question']}\n🅰️ {p['a']}   🅱️ {p['b']}\n\n{ep['caption']}\n\n👇 Comment A or B\n\n"
           f"{ep['caption_ro']}\n\n" + " ".join(ep["hashtags"][:5]))
    yt_desc = (ep["caption"].split("\n")[0] + "\n\nFollow for 60-second motorsport news & race times.\n\n"
               + " ".join(ep["hashtags"][:3]))
    return cap, ep["yt_title"], yt_desc

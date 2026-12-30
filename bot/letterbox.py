"""Varianta „letterbox” pentru Shorts-urile zilnice (test A/B): titlul fix sus pe negru, poza în bandă la
mijloc, textul mare dedesubt, întrebarea A/B la final. Fără voce, doar muzică (ca formatul actual)."""
import re
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from . import audio, config
from .render import font

VW, VH, FPS = 1080, 1920, 30
BAND_Y, BAND_H = 560, 860
SUB_Y = BAND_Y + BAND_H
HL = (255, 196, 0)


def _wrap(d, text, f, maxw):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) > maxw and cur:
            lines.append(cur)
            cur = w
        else:
            cur = t
    if cur:
        lines.append(cur)
    return lines


def _key_word(text):
    """Cuvântul evidențiat în galben: o cifră, altfel cel mai lung cuvânt."""
    words = [w.strip(".,!?:;\"'’") for w in text.split()]
    nums = [w for w in words if re.search(r"\d", w)]
    if nums:
        return nums[0]
    long = sorted((w for w in words if len(w) >= 5), key=len, reverse=True)
    return long[0] if long else ""


def head_layer(headline, label, accent):
    img = Image.new("RGB", (VW, BAND_Y), (0, 0, 0))
    d = ImageDraw.Draw(img)
    fl = font("cond", 38)
    tw = d.textlength(label, font=fl)
    d.rounded_rectangle([60, 70, 60 + tw + 36, 124], 8, fill=tuple(accent))
    d.text((78, 76), label, font=fl, fill=(255, 255, 255))
    text = headline.upper()
    key = _key_word(text)
    for size in (104, 94, 84, 76, 68):
        f = font("display", size)
        lines = _wrap(d, text, f, VW - 120)
        if len(lines) <= 3:
            break
    lh = int(size * 1.08)
    y = 150 + (BAND_Y - 150 - 30 - lh * len(lines)) // 2
    for ln in lines:
        x = (VW - d.textlength(ln, font=f)) / 2
        for w in ln.split(" "):
            col = HL if key and w.strip(".,!?:;\"'’") == key else (255, 255, 255)
            d.text((x, y), w, font=f, fill=col)
            x += d.textlength(w + " ", font=f)
        y += lh
    return np.asarray(img)


def sub_layer(text, poll=None):
    img = Image.new("RGBA", (VW, VH - SUB_Y), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if poll:
        f = font("cond", 52)
        y = 36
        for ln in _wrap(d, poll["question"], f, VW - 140)[:2]:
            d.text((VW / 2, y), ln, font=f, fill=(255, 255, 255), anchor="ma")
            y += 62
        fo = font("cond", 44)
        for tag, opt in (("A", poll["a"]), ("B", poll["b"])):
            t = f"{tag}  {opt}"[:42]
            w = d.textlength(t, font=fo)
            d.rounded_rectangle([(VW - w) / 2 - 24, y + 8, (VW + w) / 2 + 24, y + 70], 12, fill=(40, 40, 40))
            d.text((VW / 2, y + 16), t, font=fo, fill=HL if tag == "A" else (255, 255, 255), anchor="ma")
            y += 80
        return np.asarray(img)
    for size in (60, 54, 48):
        f = font("cond", size)
        lines = _wrap(d, text, f, VW - 140)
        if len(lines) <= 3:
            break
    y = 50
    for ln in lines[:3]:
        d.text((VW / 2, y), ln, font=f, fill=(255, 255, 255), anchor="ma")
        y += int(size * 1.2)
    return np.asarray(img)


def _band(img, p):
    h, w = img.shape[:2]
    ar = VW / BAND_H
    z = 1.0 + 0.12 * p
    cw = min(w, h * ar) / z
    ch = cw / ar
    cx = w / 2 + (w - cw) * 0.2 * (p - 0.5)
    cy = h * 0.5
    x0 = int(max(0, min(w - cw, cx - cw / 2)))
    y0 = int(max(0, min(h - ch, cy - ch / 2)))
    return cv2.resize(img[y0:y0 + int(ch), x0:x0 + int(cw)], (VW, BAND_H), interpolation=cv2.INTER_AREA)


def segments(content):
    pts = content.get("video_points") or [s["body"] for s in content.get("slides", [])[:3]]
    seg = [(t, None, float(np.clip(len(t) / 18 + 1.2, 3.0, 6.0))) for t in pts[:3] if t]
    st = content.get("stat") or {}
    if st.get("value", "").strip() and seg:
        seg.insert(1, (f"{st['value']} – {st.get('label', '')}".strip(" –"), None, 2.4))
    poll = content.get("poll") or {}
    if poll.get("question") and poll.get("a") and poll.get("b"):
        seg.append(("", poll, 3.6))
    return seg


def make(content, bg, accent, out_path, seed=0, music_style=None):
    style = config.SERIES_STYLE.get(content["series"], config.SERIES_STYLE["OTHER"])
    src = bg.info.get("raw", bg) if hasattr(bg, "info") else bg
    photo = np.asarray(src.convert("RGB"))
    if photo.shape[1] < VW:
        photo = cv2.resize(photo, (VW, int(photo.shape[0] * VW / photo.shape[1])), interpolation=cv2.INTER_CUBIC)
    head = head_layer(content.get("hook") or content["headline"], style["label"], accent)
    segs = segments(content)
    starts, t = [], 0.0
    for s in segs:
        starts.append(t)
        t += s[2]
    total = t
    subs = [sub_layer(tx, poll) for tx, poll, _ in segs]
    credit = (getattr(bg, "info", {}) or {}).get("credit", "")
    base = Image.new("RGBA", (VW, VH), (0, 0, 0, 0))
    bd = ImageDraw.Draw(base)
    if credit:
        bd.text((VW - 24, SUB_Y - 34), str(credit)[:80], font=font("cond", 22), fill=(220, 220, 220, 210),
                anchor="ra")
    bd.text((VW / 2, VH - 110), "@" + config.HANDLE.lstrip("@"), font=font("cond", 34), fill=(160, 160, 160, 255),
            anchor="ma")
    base = np.asarray(base)
    ba = base[:, :, 3:4] / 255.0

    tmp = Path(tempfile.mkdtemp())
    wav = tmp / "mix.wav"
    audio.mix_track(total, [], wav, seed=seed, style=music_style)
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{VW}x{VH}", "-r", str(FPS),
           "-i", "-", "-i", str(wav), "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
           "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-shortest",
           "-movflags", "+faststart", str(out_path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    acc = np.array(accent, np.uint8)
    for fi in range(int(total * FPS)):
        tt = fi / FPS
        i = max(k for k, s0 in enumerate(starts) if s0 <= tt + 1e-6)
        fr = np.zeros((VH, VW, 3), np.uint8)
        fr[:BAND_Y] = head
        fr[BAND_Y:SUB_Y] = _band(photo, tt / total)
        fr[SUB_Y:SUB_Y + 8, :int(VW * tt / total)] = acc
        sub = subs[i]
        a = min(1.0, (tt - starts[i]) / 0.2) * sub[:, :, 3:4] / 255.0
        region = fr[SUB_Y + 8:SUB_Y + 8 + sub.shape[0] - 8]
        region[:] = (region * (1 - a[:-8]) + sub[:-8, :, :3] * a[:-8]).astype(np.uint8)
        fr = (fr * (1 - ba) + base[:, :, :3] * ba).astype(np.uint8)
        proc.stdin.write(fr.tobytes())
    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError("ffmpeg a eșuat")
    return {"duration": round(total, 1), "voice": False, "scenes": len(segs), "music": music_style,
            "style": "letterbox", "fx": [], "circuit": None}

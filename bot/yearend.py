"""Reel vertical „The best moments of 2026 weren't about trophies” – format letterbox: titlu fix sus,
poză (licență liberă, fără portrete) la mijloc, subtitrare mare sub ea, voce + muzică.
Fapte verificate (F1.com, Autosport, NASCAR.com, Sky Sports, GPblog, Crash, Motorcycle.com etc.)."""
import math
import re
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from . import audio, config, music
from .render import font

VW, VH, FPS = 1080, 1920, 30
BAND_Y, BAND_H = 0, 1920        # poza pe tot ecranul (formatul actual)
SUB_TOP = 1180
YELLOW = (255, 196, 0)
HEAD = [("THE MOMENTS OF 2026", None), ("WE'LL NEVER FORGET", "NEVER FORGET")]
VOICE = "kokoro:am_fenrir"

# poze alese manual (Wikimedia Commons, licență liberă), descărcate cu scripts/fetch_selected.py --ye
PHOTO_DIR = Path("assets/longform/photos")
# arc: amuzant -> cifra -> trist -> familie -> bucurie -> lacrimi -> promisiune de familie (final pozitiv)
# (cheie, text narat, poza, eticheta, cifra mare, eticheta cifrei)
SCRIPT = [
    ("y0", "Twenty twenty-six in motorsport. The moments we'll never forget.", "ye_intro", "", "", ""),
    ("y1", "In March, Kimi Antonelli won in Japan. But at nineteen, he was too young to drink the champagne. "
           "He got a bottle with no label instead. By the end of the year, he was the youngest champion in "
           "Formula One history.", "ye_mercedes26", "FUNNIEST MOMENT", "20", "YEARS OLD · YOUNGEST F1 CHAMPION EVER"),
    ("y2", "Marc Márquez won his tenth world title. Only two riders in history have more. Five days later, he "
           "held up a few cards to the camera. The last one said: this will be my last race.", "ye_ducati",
     "BIGGEST NUMBER", "10", "WORLD TITLES · ONLY AGOSTINI AND NIETO HAVE MORE"),
    ("y3", "In May, NASCAR lost Kyle Busch, at just forty-one.", "ye_nascar2", "HARDEST GOODBYE", "", ""),
    ("y4", "In October, his eleven-year-old son Brexton climbed into his dad's car, and did a burnout for him.",
     "ye_nascar", "FAMILY", "", ""),
    ("y5", "Elfyn Evans had finished second in the world five times. On the final stage, his rival went off, two "
           "corners from the end. Evans' father jumped for joy.", "ye_wrc", "FINALLY", "", ""),
    ("y6", "Lewis Hamilton won for Ferrari, and cried on the podium.", "ye_ferrari26", "TEARS", "", ""),
    ("y7", "And in Abu Dhabi, Max Verstappen kept a promise to his grieving family, and won. His engineer's last "
           "words on the radio: thank you, my friend.", "ye_redbull26", "A PROMISE KEPT", "", ""),
    ("y8", "What was your moment of twenty twenty-six?", "ye_sunset", "", "", ""),
]
FOCUS_X = {"y1": 0.27, "y6": 0.56, "y7": 0.47}   # Ferrari SF-26: cockpitul și numărul 44 în cadru
ZOOM = {"y1": (1.7, 0.62)}   # Mercedes-ul lui Antonelli e mic în cadru: apropiem
BIG_AT = {"y1": (0.70, 1.0), "y2": (0.02, 0.45)}   # când apare cifra mare (fracțiuni din segment)
SOURCES = ("Sources: NASCAR.com, Fox Sports, Formula1.com, GPFans, Cycle News, Autosport, GPblog, Sky Sports, Crash.net, "
           "Motorcycle.com, RacingNews365")


def _head_layer():
    img = Image.new("RGBA", (VW, 620), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = font("display", 112)
    y = 150
    for line, hl in HEAD:
        w = d.textlength(line, font=f)
        x = (VW - w) / 2
        if hl and hl in line:
            pre = line[:line.index(hl)]
            d.text((x, y), pre, font=f, fill=(255, 255, 255))
            d.text((x + d.textlength(pre, font=f), y), hl, font=f, fill=YELLOW)
        else:
            d.text((x, y), line, font=f, fill=(255, 255, 255))
        y += 128
    return np.asarray(img)


def _gradient():
    g = np.ones((VH, 1, 1), np.float32)
    y = np.arange(VH)[:, None, None]
    g = g * np.clip(0.15 + (y - 120) / 800, 0.15, 1.0)                    # sus: întunecat pentru titlu
    g = g * np.clip(1.0 - (y - 1050) / 900, 0.22, 1.0)                  # jos: întunecat pentru subtitrare
    return g


def _sub_layer(text, alpha):
    img = Image.new("RGBA", (VW, 420), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = font("cond", 58)
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) > VW - 160:
            lines.append(cur)
            cur = w
        else:
            cur = t
    lines.append(cur)
    lines = lines[:3]
    f2 = f
    wmax = max(d.textlength(l, font=f2) for l in lines)
    d.rounded_rectangle([(VW - wmax) / 2 - 30, 40, (VW + wmax) / 2 + 30, 60 + 70 * len(lines) + 10], 16,
                        fill=(0, 0, 0, int(170 * alpha)))
    y = 60
    for ln in lines:
        d.text((VW / 2 + 3, y + 3), ln, font=f, fill=(0, 0, 0, 200), anchor="ma")
        d.text((VW / 2, y), ln, font=f, fill=(255, 255, 255, int(255 * alpha)), anchor="ma")
        y += 70
    return np.asarray(img)


def _chunks(text, dur, max_chars=58):
    words, out, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > max_chars and cur:
            out.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    out.append(cur)
    if len(out) > 1 and len(out[-1]) < 18:
        last = out.pop()
        out[-1] = out[-1] + " " + last
    total = sum(len(c) for c in out)
    t, cues = 0.0, []
    for c in out:
        d = dur * len(c) / total
        cues.append((t, t + d, c))
        t += d
    return cues


def _band(img, t, dur, fx=0.5, zb=1.0, fy=0.48):
    """Ken Burns lent în banda din mijloc."""
    h, w = img.shape[:2]
    p = t / max(dur, 0.1)
    z = zb * (1.0 + 0.10 * p)
    ar = VW / BAND_H
    cw = min(w, h * ar) / z
    ch = cw / ar
    cx = w * fx + (w - cw) * 0.15 * (p - 0.5)
    cy = h * fy
    x0, y0 = int(max(0, min(w - cw, cx - cw / 2))), int(max(0, min(h - ch, cy - ch / 2)))
    crop = img[y0:y0 + int(ch), x0:x0 + int(cw)]
    return cv2.resize(crop, (VW, BAND_H), interpolation=cv2.INTER_AREA)


def make(out_path, voice=VOICE, seed=26):
    import json
    cred = json.load(open(PHOTO_DIR / "credits.json"))
    from .longform import _speak
    tmp = Path(tempfile.mkdtemp())
    used, clips, segs, photos, credits = [], [], [], {}, {}
    t = 0.6
    bigs = {}
    for key, text, photo_name, month, big, blabel in SCRIPT:
        bigs[key] = (big, blabel)
        wav = tmp / f"{key}.wav"
        dur = _speak(text, wav, voice)
        if not dur:
            raise RuntimeError("vocea kokoro nu e disponibilă")
        segs.append((key, t, dur, text, month))
        clips.append((t, wav))
        t += dur + 0.45
        f = PHOTO_DIR / f"{photo_name}.jpg"
        photos[key] = np.asarray(Image.open(f).convert("RGB"))
        m = cred.get(photo_name, {})
        credits[key] = f"Photo: {(m.get('author') or 'Unknown')[:40]} / Wikimedia Commons, {m.get('license', '')}"
    if not photos:
        raise RuntimeError("nicio poză găsită")
    total = t + 1.2
    head = Image.fromarray(_head_layer())
    grad = _gradient()
    logo = font("cond", 34)
    vid = tmp / "v.mp4"
    proc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                             "-s", f"{VW}x{VH}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                             "-crf", "20", "-pix_fmt", "yuv420p", str(vid)], stdin=subprocess.PIPE)
    cues = {k: _chunks(tx, d) for k, s0, d, tx, m in segs}
    last_img = None
    for fi in range(int(total * FPS)):
        tt = fi / FPS
        fr = np.zeros((VH, VW, 3), np.uint8)
        cur = next((s for s in reversed(segs) if s[1] - 0.3 <= tt), segs[0])
        key, s0, d, tx, month = cur
        img = photos.get(key, last_img)
        if img is not None:
            last_img = img
            band = _band(img, tt - s0 + 0.3, d + 0.8, FOCUS_X.get(key, 0.5), *ZOOM.get(key, (1.0, 0.48)))
            a = min(1.0, max(0.0, (tt - s0 + 0.3) / 0.35))
            band = band.astype(np.float32) * grad * (0.35 + 0.65 * a)
            fr[:] = band.clip(0, 255).astype(np.uint8)
        im = Image.fromarray(fr)
        im.paste(head, (0, 0), head)
        dr = ImageDraw.Draw(im)
        if month and tt - s0 < d:
            q = min(1.0, max(0.0, (tt - s0) / 0.3))
            dr.rounded_rectangle([40, 560, 40 + dr.textlength(month, font=font("cond", 44)) + 44,
                                  630], 10, fill=(0, 0, 0))
            dr.text((62, 570), month, font=font("cond", 44), fill=YELLOW + (int(255 * q),))
        big, blabel = bigs.get(key, ("", ""))
        w0, w1 = BIG_AT.get(key, (0.45, 1.0))
        if big and d * w0 < tt - s0 < d * w1 + 0.3:
            q = min(1.0, (tt - s0 - d * w0) / 0.3, max(0.0, (d * w1 + 0.3 - (tt - s0)) / 0.3))
            fb = font("display", 300)
            dr.text((VW / 2 + 5, 690 + 5), big, font=fb, fill=(0, 0, 0, int(160 * q)), anchor="ma")
            dr.text((VW / 2, 690), big, font=fb, fill=YELLOW + (int(255 * q),), anchor="ma")
            fl = font("cond", 40)
            dr.text((VW / 2 + 2, 1030 + 2), blabel, font=fl, fill=(0, 0, 0, int(200 * q)), anchor="ma")
            dr.text((VW / 2, 1030), blabel, font=fl, fill=(255, 255, 255, int(255 * q)), anchor="ma")
        if key in credits:
            dr.text((VW - 30, VH - 60), credits[key][:70], font=font("cond", 22),
                    fill=(220, 220, 220), anchor="ra")
        for c0, c1, ctext in cues[key]:
            if s0 + c0 <= tt < s0 + c1 + 0.25:
                sub = _sub_layer(ctext, 1.0)
                im.paste(Image.fromarray(sub), (0, SUB_TOP), Image.fromarray(sub))
                break
        dr.text((VW / 2, VH - 150), "@" + config.HANDLE.lstrip("@"), font=logo, fill=(170, 170, 170), anchor="ma")
        fr = np.asarray(im)
        if tt > total - 0.6:
            fr = (fr.astype(np.float32) * max(0, (total - tt) / 0.6)).astype(np.uint8)
        proc.stdin.write(fr.tobytes())
    proc.stdin.close()
    proc.wait()
    nsm = int(total * audio.SR)
    bed = music.generate("sunset_synth", total + 1, seed)[:nsm]
    bed = np.pad(bed, (0, max(0, nsm - len(bed)))) * 0.22
    voice_t = np.zeros(nsm, np.float32)
    for st, path in clips:
        v = audio.read_wav(path)
        a = int(st * audio.SR)
        voice_t[a:a + len(v)] += v[:max(0, nsm - a)]
    voice_t = voice_t / max(1e-6, np.abs(voice_t).max()) * 0.95
    mix = np.tanh(bed + voice_t)
    wav = tmp / "mix.wav"
    audio.write_wav(wav, mix)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(vid), "-i", str(wav), "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out_path)], check=True)
    return {"duration": round(total, 1), "credits": credits}


def texts(info):
    cr = "\n".join(f"📸 {c}" for c in dict.fromkeys(info.get("credits", {}).values()))
    body = ("😂 Antonelli, too young for the champagne… then the youngest F1 champion ever\n"
            "🔟 Márquez: 10 world titles, then the cards\n"
            "🕊️ Goodbye, Kyle Busch\n"
            "💙 Brexton's burnout for his dad\n"
            "🏆 Elfyn Evans, finally, after five second places\n"
            "🔴 Hamilton's tears in red\n"
            "📻 Verstappen: a promise kept. \"Thank you, my friend\"")
    caption = (f"The moments of 2026 we'll never forget 🏁\n\n{body}\n\n"
               f"What was YOUR moment of 2026? 👇\n\n{SOURCES}\n{cr}\n\n"
               "#Motorsport #F1 #MotoGP #WRC #NASCAR #2026Recap")
    yt_title = "The motorsport moments of 2026 we'll never forget #Shorts"
    yt_desc = caption.replace("👇", "Tell us in the comments 👇")
    tiktok = ("The motorsport moments of 2026 we'll never forget 🏁 Which one hit you hardest? 👇\n\n"
              "#Motorsport #F1 #MotoGP #WRC #NASCAR #2026Recap")
    xtext = "The motorsport moments of 2026 we'll never forget 🏁\n\nWhich one was yours? 👇\n\n#F1 #MotoGP #WRC #NASCAR"
    first = "📌 Ours: Brexton Busch's burnout for his dad. Nothing else came close. What was yours? 👇"
    return caption, yt_title, yt_desc, tiktok, xtext, first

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
HEAD = [("THE BEST MOMENTS", None), ("OF 2026 WEREN'T", None), ("ABOUT TROPHIES", "TROPHIES")]
VOICE = "kokoro:am_fenrir"

# (cheie, text narat, căutare Wikimedia Commons fără persoane anume, eticheta lunii)
SCRIPT = [
    ("y0", "The best moments of twenty twenty-six weren't about trophies.", "Formel 1 Start|Formel 1 Großer Preis 2024|Formula One race start@Formel 1|Formula One|F1|Grand Prix", ""),
    ("y1", "In May, NASCAR lost Kyle Busch, at just forty-one. In October, at his celebration of life, his "
           "eleven-year-old son Brexton climbed into his dad's car, and did a burnout for him.",
     "NASCAR burnout|NASCAR Cup Series car|NASCAR race@NASCAR", "MAY · OCTOBER"),
    ("y2", "In June, Lewis Hamilton finally won for Ferrari. On the radio, he thanked them, in Italian, for helping "
           "him achieve his dream. On the podium, he couldn't hold back the tears.", "Formel 1 Ferrari 2024|Scuderia Ferrari Formula One|Ferrari SF-24@Ferrari", "JUNE"),
    ("y3", "In October, Elfyn Evans had already finished second in the world five times. On the final stage, his "
           "rival was faster, until he went off, two corners from the end. Evans' father jumped for joy. Oliver "
           "Solberg, heartbroken, still congratulated him.", "Toyota Gazoo Racing WRT|Toyota GR Yaris Rally1|Rallye Toyota WRC@Toyota|Yaris", "OCTOBER"),
    ("y4", "At twenty, Kimi Antonelli became the youngest champion in Formula One history. Two other world "
           "champions, Verstappen and Hamilton, lifted him onto their shoulders.", "Formel 1 Mercedes 2024|Mercedes-AMG Petronas Formula One|Mercedes W15@Formel 1|Formula One|F1|W1[0-9]|Grand Prix", ""),
    ("y5", "In November, Marc Márquez held up a few cards to the camera. The last one said: this will be my last "
           "race. He had told only his brother.", "Ducati Desmosedici GP|Ducati Lenovo Team|MotoGP Ducati 2024|MotoGP@Ducati|MotoGP", "NOVEMBER"),
    ("y6", "And in December, Max Verstappen promised his grieving family he would win in Abu Dhabi. He did. It was "
           "his last race with the engineer who had also called his very first win. You've just summed up the last "
           "eleven years, the engineer said. Thank you, my friend.", "Formel 1 Red Bull 2024|Red Bull Racing RB20|Oracle Red Bull Racing@Red Bull", "DECEMBER"),
    ("y7", "What was your moment of twenty twenty-six?", "Yas Marina Circuit|Formel 1 Abu Dhabi|Formula One Abu Dhabi night@Yas Marina|Abu Dhabi|Formel 1|Formula One", ""),
]
SOURCES = ("Sources: NASCAR.com, Fox Sports, Formula1.com, Autosport, GPblog, Sky Sports, Crash.net, "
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


def _band(img, t, dur):
    """Ken Burns lent în banda din mijloc."""
    h, w = img.shape[:2]
    p = t / max(dur, 0.1)
    z = 1.0 + 0.10 * p
    ar = VW / BAND_H
    cw = min(w, h * ar) / z
    ch = cw / ar
    cx = w / 2 + (w - cw) * 0.15 * (p - 0.5)
    cy = h * 0.48
    x0, y0 = int(max(0, min(w - cw, cx - cw / 2))), int(max(0, min(h - ch, cy - ch / 2)))
    crop = img[y0:y0 + int(ch), x0:x0 + int(cw)]
    return cv2.resize(crop, (VW, BAND_H), interpolation=cv2.INTER_AREA)


def make(out_path, voice=VOICE, seed=26):
    from .backgrounds import commons_background
    from .longform import _speak
    tmp = Path(tempfile.mkdtemp())
    used, clips, segs, photos, credits = [], [], [], {}, {}
    t = 0.6
    for key, text, query, month in SCRIPT:
        wav = tmp / f"{key}.wav"
        dur = _speak(text, wav, voice)
        if not dur:
            raise RuntimeError("vocea kokoro nu e disponibilă")
        segs.append((key, t, dur, text, month))
        clips.append((t, wav))
        t += dur + 0.45
        qs, need = query.split("@")
        for q in qs.split("|"):
            try:
                for _ in range(4):                     # titlul trebuie să conțină echipa/seria potrivită
                    img, credit, title = commons_background(q, used, min_score=0.25)
                    used.append(title)
                    if re.search(need, title, re.I):
                        break
                    print("  [yearend] respinsă:", title)
                else:
                    raise RuntimeError("nimic potrivit")
                raw = img.info.get("raw", img)
                photos[key] = np.asarray(raw.convert("RGB"))
                credits[key] = credit
                break
            except Exception as e:
                print("  [yearend] fără poză:", q, e)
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
            band = _band(img, tt - s0 + 0.3, d + 0.8)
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
    caption = ("The best moments of 2026 weren't about trophies 🏁\n\n"
               "💙 Brexton Busch's burnout for his dad\n🔴 Hamilton's tears in red\n🏆 Elfyn Evans, after five "
               "second places\n🎉 Antonelli on the shoulders of two champions\n🃏 Márquez and the last card\n📻 "
               "Verstappen and GP: \"Thank you, my friend\"\n\n🗳️ What was YOUR moment of 2026? Tell us 👇\n\n"
               f"{SOURCES}\n{cr}\n\n#Motorsport #F1 #MotoGP #WRC #NASCAR")
    yt_title = "The best moments of 2026 weren't about trophies #Shorts"
    yt_desc = caption.replace("Tell us 👇", "Tell us in the comments 👇")
    tiktok = ("The best motorsport moments of 2026 weren't about trophies 🏁\n\nWhat was YOUR moment of 2026? 👇\n\n"
              "▶️ YouTube: youtube.com/@motorsport_news_intl\n\n#Motorsport #F1 #MotoGP #WRC #NASCAR")
    xtext = "The best motorsport moments of 2026 weren't about trophies 🏁\n\nWhat was yours? 👇\n\n#F1 #MotoGP #WRC"
    first = "📌 Ours: Brexton Busch's burnout for his dad. Nothing else came close. What was yours? 👇"
    return caption, yt_title, yt_desc, tiktok, xtext, first

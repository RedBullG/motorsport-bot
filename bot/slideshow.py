"""Reel din imagini (tracker de lansări, grilă, rezumatul săptămânii, race week): fiecare imagine pe fundal
estompat, cu zoom lent și trecere scurtă, plus muzică. Postările statice aproape nu sunt descoperite pe
Instagram, așa că fiecare vine și ca Reel."""
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from . import audio, config
from .render import font, slant_label
from .video import FPS, MX, VH, VW, ease

FADE = 0.35


def _prep(path):
    """Imaginea (1080x1350) pe un fundal vertical estompat din ea însăși."""
    im = Image.open(path).convert("RGB")
    w, h = im.size
    s = max(VW / w, VH / h)
    bg = im.resize((int(w * s) + 1, int(h * s) + 1))
    l, t = (bg.width - VW) // 2, (bg.height - VH) // 2
    bg = np.asarray(bg.crop((l, t, l + VW, t + VH)))[:, :, ::-1]
    bg = cv2.GaussianBlur(cv2.resize(bg, (VW // 4, VH // 4)), (0, 0), 6)
    bg = (cv2.resize(bg, (VW, VH)).astype(np.float32) * 0.35).astype(np.uint8)
    fg = np.asarray(im.resize((VW, int(h * VW / w))))[:, :, ::-1]
    return bg, fg


def _cta_layer(accent, text):
    im = Image.new("RGBA", (VW, 260), (0, 0, 0, 0))
    slant_label(im, MX, 40, text, font("cond", 46), accent, h=72, pad=26)
    ImageDraw.Draw(im).text((MX, 140), f"FOLLOW @{config.INSTAGRAM_USER.upper()}", font=font("cond", 40),
                            fill=(235, 235, 240, 255))
    a = np.asarray(im)
    return a[:, :, 2::-1].astype(np.float32), a[:, :, 3:4].astype(np.float32) / 255.0


def make_slideshow(images, out_path, accent, per=2.6, first=3.2, cta="SAVE IT FOR LATER", seed=0):
    images = [Path(p) for p in images]
    prepped = [_prep(p) for p in images]
    durs = [first] + [per] * (len(images) - 1)
    durs[-1] += 1.4                                    # ultimul cadru rămâne mai mult (îndemnul de la final)
    total = sum(durs)
    cta_rgb, cta_a = _cta_layer(accent, cta)
    tmp = Path(tempfile.mkdtemp())
    wav = tmp / "m.wav"
    audio.mix_track(total, [], wav, seed=seed, style="bright_pop")
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{VW}x{VH}",
           "-r", str(FPS), "-i", "-", "-i", str(wav), "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
           "-pix_fmt", "yuv420p", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "160k",
           "-ar", "44100", "-shortest", "-movflags", "+faststart", str(out_path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    starts = np.cumsum([0] + durs[:-1])

    def render(k, lt, d):
        bg, fg = prepped[k]
        z = 1.0 + 0.05 * (lt / d)                     # zoom lent
        h, w = fg.shape[:2]
        nw, nh = int(w * z), int(h * z)
        f2 = cv2.resize(fg, (nw, nh), interpolation=cv2.INTER_LINEAR)
        f2 = f2[(nh - h) // 2:(nh - h) // 2 + h, (nw - w) // 2:(nw - w) // 2 + w]
        frame = bg.copy()
        y = 150
        frame[y:y + h] = f2
        return frame

    for fi in range(int(total * FPS)):
        t = fi / FPS
        k = int(np.searchsorted(starts, t, side="right") - 1)
        lt = t - starts[k]
        frame = render(k, lt, durs[k])
        if k > 0 and lt < FADE:                        # trecere scurtă de la imaginea anterioară
            prev = render(k - 1, durs[k - 1], durs[k - 1])
            a = ease(lt / FADE)
            frame = cv2.addWeighted(prev, 1 - a, frame, a, 0)
        if k == len(images) - 1:
            u = ease(min(1.0, max(0.0, (lt - 0.4) / 0.35)))
            if u > 0:
                y0 = 150 + 1350 + 30
                roi = frame[y0:y0 + 260].astype(np.float32)
                al = cta_a * u
                frame[y0:y0 + 260] = (roi * (1 - al) + cta_rgb * al).astype(np.uint8)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError("ffmpeg a eșuat")
    return {"duration": round(total, 1)}

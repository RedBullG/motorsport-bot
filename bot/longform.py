"""Videoclip LUNG pentru YouTube (16:9, 1920x1080, 4-6 minute), cu voce care povestește.
Acum: un EXEMPLU (~70 s) din episodul Dakar 2027, ca să se vadă formatul și vocea."""
import json
import math
import subprocess
import tempfile
import wave
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from . import audio, config
from .render import WHITE, fit_text, font, slant_label

W, H = 1920, 1080
FPS = 30
MX = 110
SAND = (236, 196, 140)
VOICES = ["en_US-ryan-high", "en_GB-alan-medium", "en_US-lessac-high"]


def ease(t):
    t = min(1.0, max(0.0, t))
    return 1 - (1 - t) ** 3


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
        self.rgb = crop[:, :, :3].astype(np.float32)
        self.a = crop[:, :, 3:4].astype(np.float32) / 255.0

    def draw(self, frame, alpha=1.0, dx=0, dy=0):
        if alpha <= 0.01:
            return
        h, w = self.a.shape[:2]
        x, y = self.x + int(dx), self.y + int(dy)
        x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        sa = self.a[y0 - y:y1 - y, x0 - x:x1 - x] * alpha
        sr = self.rgb[y0 - y:y1 - y, x0 - x:x1 - x]
        roi = frame[y0:y1, x0:x1].astype(np.float32)
        frame[y0:y1, x0:x1] = (roi * (1 - sa) + sr * sa).astype(np.uint8)


def _rgba():
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


def _bg(accent):
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    g = np.exp(-(((x - W * 0.78) / 900) ** 2 + ((y - H * 0.25) / 600) ** 2))
    base = np.zeros((H, W, 3), np.float32) + 11
    base += g[..., None] * np.array(accent, np.float32) * 0.28
    for k in range(-H, W, 70):
        cv2.line(base, (k, H), (k + int(H * 0.6), 0), (19, 19, 23), 2)
    return np.clip(base, 0, 255).astype(np.uint8)


def _brand(accent, chapter=None):
    im = _rgba()
    x = slant_label(im, MX, 56, "DAKAR", font("cond", 34), accent, h=54, pad=20)
    slant_label(im, x + 8, 56, "EXPLAINED", font("cond", 34), (14, 14, 16), WHITE, h=54, pad=20, outline=True)
    d = ImageDraw.Draw(im)
    d.text((W - MX, 70), config.HANDLE, font=font("cond", 30), fill=(200, 200, 206, 255), anchor="ra")
    if chapter:
        d.text((W - MX, H - 60), chapter, font=font("cond", 30), fill=(160, 160, 168, 255), anchor="rs")
    return Layer(im)


def _subtitle(text):
    im = _rgba()
    d = ImageDraw.Draw(im)
    f, lines, lh = fit_text(d, text, "body_med", W - 600, 120, 40, 34, 1.2, 2)
    y = H - 70 - len(lines) * lh
    for i, line in enumerate(lines):
        tw = d.textlength(line, font=f)
        d.rounded_rectangle([W / 2 - tw / 2 - 18, y + i * lh - 6, W / 2 + tw / 2 + 18, y + (i + 1) * lh + 2], 10,
                            fill=(0, 0, 0, 170))
        d.text((W / 2, y + i * lh), line, font=f, fill=(255, 255, 255, 255), anchor="ma")
    return Layer(im)


# ---------- scene ----------
def scene_intro(accent):
    im = _rgba()
    d = ImageDraw.Draw(im)
    d.text((MX, 330), "  ".join("EXPLAINED"), font=font("cond", 54), fill=(235, 235, 240, 255))
    d.text((MX, 400), "DAKAR 2027", font=font("display", 230), fill=tuple(accent) + (255,))
    d.text((MX, 690), "ROUTE  ·  RULES  ·  STRATEGY  ·  FAVOURITES", font=font("cond", 50), fill=WHITE + (255,))
    title = Layer(im)

    def draw(frame, t, dur):
        a = ease(t / 0.8) * (1 - ease((t - dur + 0.5) / 0.5))
        title.draw(frame, a, dx=-60 * (1 - ease(t / 0.8)))
    return draw


def scene_chapter(num, name, accent):
    im = _rgba()
    d = ImageDraw.Draw(im)
    d.text((W / 2, 380), f"CHAPTER {num}", font=font("cond", 56), fill=tuple(accent) + (255,), anchor="mm")
    d.text((W / 2, 520), name, font=font("display", 170), fill=WHITE + (255,), anchor="mm")
    d.line([(W / 2 - 160, 640), (W / 2 + 160, 640)], fill=tuple(accent) + (255,), width=6)
    lay = Layer(im)

    def draw(frame, t, dur):
        a = ease(t / 0.5) * (1 - ease((t - dur + 0.4) / 0.4))
        lay.draw(frame, a, dy=30 * (1 - ease(t / 0.5)))
    return draw


def _projector(box, lon0=-16.6, lon1=-0.4, lat0=23.2, lat1=38.4):
    x0, y0, x1, y1 = box
    k = math.cos(math.radians((lat0 + lat1) / 2))
    s = min((x1 - x0) / ((lon1 - lon0) * k), (y1 - y0) / (lat1 - lat0))
    ox = x0 + ((x1 - x0) - (lon1 - lon0) * k * s) / 2
    oy = y0 + ((y1 - y0) - (lat1 - lat0) * s) / 2
    return lambda lon, lat: (ox + (lon - lon0) * k * s, oy + (lat1 - lat) * s)


def scene_map(ep, accent, cues):
    """Traseul desenat pe hartă (stânga) + cifrele-cheie (dreapta). cues = momentele (s) pentru fiecare oprire."""
    box = (MX, 140, 1150, 890)
    proj = _projector(box)
    geo = json.load(open(config.ROOT / "data" / "geo_iberia_maghreb.json"))
    im = _rgba()
    d = ImageDraw.Draw(im)
    for ring in geo["land"]:
        pts = [proj(x, y) for x, y in ring]
        d.polygon(pts, fill=(54, 45, 35, 255), outline=(54, 45, 35, 255))
    for name, lon, lat in (("PORTUGAL", -7.9, 38.0), ("MOROCCO", -7.6, 34.0), ("ATLANTIC", -13.5, 33.0)):
        x, y = proj(lon, lat)
        d.text((x, y), name, font=font("cond", 30), fill=(125, 112, 95, 255), anchor="mm")
    a = np.asarray(im).copy()
    m = np.zeros((H, W), np.float32)
    xr = int(min(box[2], proj(-1.3, 30)[0]))          # datele hărții se termină la est: estompăm înainte
    m[box[1]:box[3] + 40, 0:xr] = 1
    m = cv2.GaussianBlur(m, (0, 0), 34)
    a[:, :, 3] = (a[:, :, 3] * m).astype(np.uint8)
    land = Layer(Image.fromarray(a))

    stops = ep["map"]
    pts = [proj(s["lon"], s["lat"]) for s in stops]
    labels = []
    for s, (x, y) in zip(stops, pts):
        if s.get("skip_label"):
            labels.append(None)
            continue
        li = _rgba()
        ld = ImageDraw.Draw(li)
        side = s.get("side", "right")
        if side == "up":
            ld.text((x, y - 58), s["name"], font=font("cond", 34), fill=WHITE + (255,), anchor="mm")
            if s.get("label"):
                ld.text((x, y - 28), s["label"], font=font("cond", 26), fill=tuple(accent) + (255,), anchor="mm")
        else:
            anc = "rm" if side == "left" else "lm"
            tx = x - 22 if side == "left" else x + 22
            ld.text((tx, y - 4), s["name"], font=font("cond", 34), fill=WHITE + (255,), anchor=anc)
            if s.get("label"):
                ld.text((tx, y + 28), s["label"], font=font("cond", 26), fill=tuple(accent) + (255,), anchor=anc)
        labels.append(Layer(li))

    stats = []
    y = 260
    for it in ep["chapters"][0]["items"]:
        si = _rgba()
        sd = ImageDraw.Draw(si)
        sd.text((1260, y), it["big"], font=font("display", 110), fill=tuple(accent) + (255,))
        sd.text((1260, y + 130), it["label"], font=font("cond", 40), fill=WHITE + (255,))
        stats.append(Layer(si))
        y += 230

    def draw(frame, t, dur):
        fade = 1 - ease((t - dur + 0.5) / 0.5)
        land.draw(frame, ease(t / 0.6) * fade)
        for i in range(len(pts) - 1):
            p = (t - cues[i]) / max(0.3, cues[i + 1] - cues[i]) if i + 1 < len(cues) else 0
            p = min(1.0, max(0.0, p))
            if p <= 0:
                continue
            a_, b_ = np.array(pts[i]), np.array(pts[i + 1])
            e = a_ + (b_ - a_) * p
            sea = stops[i + 1].get("sea")
            col = (120, 180, 235) if sea else accent
            if sea:
                n = int(np.linalg.norm(e - a_) / 16)
                for k in range(n):
                    q0 = a_ + (b_ - a_) * (k * 16 / np.linalg.norm(b_ - a_))
                    q1 = a_ + (b_ - a_) * ((k * 16 + 9) / np.linalg.norm(b_ - a_))
                    cv2.line(frame, tuple(map(int, q0)), tuple(map(int, q1)), col, 4, cv2.LINE_AA)
            else:
                cv2.line(frame, tuple(map(int, a_)), tuple(map(int, e)), col, 6, cv2.LINE_AA)
        for i, (x, y_) in enumerate(pts):
            if t >= cues[i]:
                cv2.circle(frame, (int(x), int(y_)), 11, (255, 255, 255), -1, cv2.LINE_AA)
                cv2.circle(frame, (int(x), int(y_)), 6, accent, -1, cv2.LINE_AA)
                if labels[i]:
                    labels[i].draw(frame, ease((t - cues[i]) / 0.4) * fade)
        st0 = cues[-1] + 0.3
        for k, s_ in enumerate(stats):
            tt = t - st0 - k * 0.9
            s_.draw(frame, ease(tt / 0.5) * fade, dx=50 * (1 - ease(tt / 0.5)))
    return draw


def scene_items(ch, accent, cues):
    lays = []
    y = 250
    for i, it in enumerate(ch["items"]):
        im = _rgba()
        d = ImageDraw.Draw(im)
        d.text((MX, y), f"{i + 1:02d}", font=font("display", 130), fill=tuple(accent) + (255,))
        d.line([(MX + 190, y + 18), (MX + 190, y + 150)], fill=tuple(accent) + (255,), width=4)
        d.text((MX + 220, y + 6), it["label"].upper(), font=font("cond", 56), fill=WHITE + (255,))
        d.text((MX + 220, y + 80), it["text"], font=font("body_med", 42), fill=(220, 220, 226, 255))
        lays.append(Layer(im))
        y += 230
    head = _rgba()
    ImageDraw.Draw(head).text((MX, 130), (ch["kicker"] + " " + ch["title"]).upper(), font=font("cond", 60),
                              fill=tuple(accent) + (255,))
    head = Layer(head)

    def draw(frame, t, dur):
        fade = 1 - ease((t - dur + 0.5) / 0.5)
        head.draw(frame, ease(t / 0.4) * fade)
        for i, l_ in enumerate(lays):
            tt = t - cues[i]
            l_.draw(frame, ease(tt / 0.5) * fade, dx=-60 * (1 - ease(tt / 0.5)))
    return draw


def scene_end(accent):
    im = _rgba()
    d = ImageDraw.Draw(im)
    d.text((W / 2, 400), "THIS WAS A SAMPLE", font=font("cond", 60), fill=tuple(accent) + (255,), anchor="mm")
    d.text((W / 2, 520), "FULL EPISODE: 5 MINUTES", font=font("display", 120), fill=WHITE + (255,), anchor="mm")
    d.text((W / 2, 650), "SUBSCRIBE  ·  " + config.HANDLE.upper(), font=font("cond", 48),
           fill=(210, 210, 216, 255), anchor="mm")
    lay = Layer(im)
    return lambda frame, t, dur: lay.draw(frame, ease(t / 0.6))


# ---------- textul vorbit (din datele verificate ale episodului) ----------
NARRATION = [
    ("intro", "On the ninth of January, the Dakar Rally returns to Africa for the first time in twenty years. "
              "Here is everything you need to know: the route, the rules, and the strategy."),
    ("chapter1", "Chapter one. The route."),
    ("map", "It starts in Loulé, in southern Portugal, with a prologue and the first stage. "
            "Then everyone crosses the sea overnight, to Nador in Morocco. "
            "From there, the rally heads south, through Bouârfa and Zagora, to a rest day in Agadir. "
            "Next comes the deep desert, towards Smara, and a remote marathon refuge. "
            "The finish is in Marrakech, on the twenty-third of January. "
            "In total: seven thousand eight hundred kilometres, and more than four thousand three hundred "
            "of them against the clock."),
    ("chapter2", "Chapter two. How a stage works."),
    ("items", "Every day has two parts. First, a liaison: an untimed road section to the start. "
              "Then the special stage, the timed part, raced flat out. "
              "And there is no GPS route to follow. Competitors navigate with a paper-style roadbook, "
              "and getting lost costs time."),
]


def _speak(text, out, voice):
    from . import tts
    if voice.startswith("kokoro:"):
        return tts.speak(text, out, voice)
    text = tts.normalize(text)
    old = config.VOICE_NAME
    config.VOICE_NAME = voice
    audio._VOICE_FAILED = False
    try:
        return audio.speak(text, out)
    finally:
        config.VOICE_NAME = old


def voice_samples(out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    text = NARRATION[0][1]
    res = []
    for v in VOICES:
        wav = out_dir / f"{v}.wav"
        if _speak(text, wav, v):
            mp3 = out_dir / f"voice_{v}.mp3"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-b:a", "128k", str(mp3)], check=True)
            res.append((v, mp3))
    return res


def thumbnail(ep, out):
    accent = tuple(config.SERIES_STYLE.get("DAKAR", config.SERIES_STYLE["OTHER"])["accent"])
    base = Image.fromarray(_bg(accent)).convert("RGBA")
    d = ImageDraw.Draw(base)
    proj = _projector((900, 120, 1840, 1000))
    geo = json.load(open(config.ROOT / "data" / "geo_iberia_maghreb.json"))
    for ring in geo["land"]:
        d.polygon([proj(x, y) for x, y in ring], fill=(54, 45, 35, 255))
    pts = [proj(s["lon"], s["lat"]) for s in ep["map"]]
    d.line(pts, fill=accent + (255,), width=12, joint="curve")
    d.text((MX, 200), "DAKAR", font=font("display", 250), fill=WHITE + (255,))
    d.text((MX, 470), "2027", font=font("display", 250), fill=accent + (255,))
    slant_label(base, MX, 790, "EXPLAINED", font("cond", 80), accent, h=120, pad=40)
    base.convert("RGB").resize((1280, 720), Image.LANCZOS).save(out, quality=92)
    return out


def make_sample(out_path, voice=None, seed=0):
    from .explained_video import load
    ep = load("dakar_2027")
    accent = tuple(config.SERIES_STYLE.get("DAKAR", config.SERIES_STYLE["OTHER"])["accent"])
    voice = voice or VOICES[0]
    tmp = Path(tempfile.mkdtemp())
    clips, t, plan = [], 0.6, []
    for key, text in NARRATION:
        wav = tmp / f"{key}.wav"
        dur = _speak(text, wav, voice)
        if not dur:
            raise RuntimeError("vocea nu e disponibilă")
        clips.append((t, wav))
        plan.append((key, t, dur, text))
        t += dur + (0.9 if key.startswith("chapter") else 0.6)
    end_start = t
    total = end_start + 4.0

    # momentele în care apare fiecare oprire / punct (aproximate după poziția cuvintelor în text)
    def word_cues(text, start, dur, words):
        low = text.lower()
        return [start + dur * (low.find(w.lower()) / len(low)) for w in words]
    _, ms, md, mt = plan[2]
    map_cues = word_cues(mt, 0, md, ["Loulé", "Nador", "Bouârfa", "Zagora", "Agadir", "Smara", "refuge",
                                     "desert", "Marrakech"])
    map_cues[7] = map_cues[6] + 0.8                  # înapoi la Smara după refugiu
    _, is_, idur, it_ = plan[4]
    item_cues = word_cues(it_, 0, idur, ["liaison", "special stage", "GPS"])

    scenes = [
        (0, plan[1][1], scene_intro(accent), "INTRO"),
        (plan[1][1], plan[2][1], scene_chapter("01", "THE ROUTE", accent), None),
        (plan[2][1], plan[3][1], scene_map(ep, accent, map_cues), "01 · THE ROUTE"),
        (plan[3][1], plan[4][1], scene_chapter("02", "HOW A STAGE WORKS", accent), None),
        (plan[4][1], end_start, scene_items(ep["chapters"][1], accent, item_cues), "02 · HOW A STAGE WORKS"),
        (end_start, total, scene_end(accent), None),
    ]
    subs = []
    for key, st, dur, text in plan:
        sents = [s.strip() + "." for s in text.replace("…", ".").split(". ") if s.strip()]
        n = sum(len(s) for s in sents)
        tt = st
        for s in sents:
            sd = dur * len(s) / n
            subs.append((tt, tt + sd, _subtitle(s.rstrip(".") + ".")))
            tt += sd
    brands = {}
    bg = _bg(accent)
    wav_out = tmp / "mix.wav"
    audio.mix_track(total, clips, wav_out, seed=seed, style="drive")
    out_path = Path(out_path)
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", str(wav_out),
                          "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
                          "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(out_path)],
                         stdin=subprocess.PIPE)
    for f in range(int(total * FPS)):
        tm = f / FPS
        frame = bg.copy()
        for s0, s1, fn, chap in scenes:
            if s0 <= tm < s1:
                fn(frame, tm - s0, s1 - s0)
                if chap:
                    brands.setdefault(chap, _brand(accent, chap)).draw(frame)
        for a, b, lay in subs:
            if a <= tm < b:
                lay.draw(frame)
        p.stdin.write(frame.tobytes())
    p.stdin.close()
    p.wait()
    return {"duration": round(total, 1), "voice": voice}

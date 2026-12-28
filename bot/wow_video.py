"""Exemplu „WOW” pentru videoclipul lung (16:9): intro cu poveste, hartă 3D cu relief, cifre animate,
profilul etapelor, comparația 2026 cu zoom dramatic, sunet lucrat. Fapte verificate (surse în SOURCES)."""
import json
import math
import random
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import audio, config, music
from .render import font

W, H = 1920, 1080
FPS = 30
SR = audio.SR
ACC = (236, 160, 52)          # portocaliu Dakar
RED = (230, 50, 45)
SEA = (110, 175, 235)
VOICE = "en_US-ryan-high"
SOURCES = ("2008: cancelled 4 Jan 2008, a day before the Lisbon start (Wikipedia, Reuters, Al Jazeera). "
           "2027 route/km: FIM stage table 30.10.2026 + ASO. 2026 results: Wikipedia '2026 Dakar Rally' "
           "(bikes +2 s, cars +9:42, trucks +20:18).")

# (cheie, text, pauză după)
LINES = [
    ("o1", "January the fourth, two thousand and eight.", 0.5),
    ("o2", "The Dakar Rally is one day from the start, in Lisbon.", 0.5),
    ("o3", "Then, it's cancelled.", 1.6),
    ("o4", "Nineteen years later, the Dakar starts in Portugal again. And this time, it goes back to Africa.", 0.4),
    ("m1", "It starts in Loulé, on the ninth of January. After the first stage, an overnight ferry takes "
           "everyone to Nador, in Morocco.", 0.3),
    ("m2", "Then the route crosses the Atlas mountains, through Bouârfa and Zagora, to a rest day in Agadir.", 0.3),
    ("m3", "Next comes the deep desert, towards Smara, before the finish in Marrakech, on the twenty-third.", 0.4),
    ("m4", "Seven thousand eight hundred and twenty-four kilometres. Four thousand three hundred and forty-one "
           "of them, against the clock.", 0.8),
    ("p1", "Day by day, the specials get longer. The longest: five hundred kilometres, on stage seven.", 0.4),
    ("p2", "Then, stages eight and nine. The marathon. One night in a remote refuge, with no mechanics. "
           "Whatever breaks, you fix yourself.", 0.9),
    ("c1", "Last year, the fight was closer than ever. In the cars, Nasser Al-Attiyah won by nine minutes.", 0.2),
    ("c2", "In the trucks, Vaidotas Zala won by twenty minutes.", 0.3),
    ("c3", "And in the bikes.", 1.7),
    ("c4", "Luciano Benavides won by two seconds. The smallest margin in Dakar history.", 0.9),
    ("e1", "So, who wins in twenty twenty-seven? The full episode is coming soon.", 0.2),
]


def ease(t):
    t = min(1.0, max(0.0, t))
    return 1 - (1 - t) ** 3


def ease_io(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


# ------------------------------------------------------------------ desen
def blit(frame, spr, x, y, alpha=1.0):
    """spr = RGBA uint8 (h,w,4); x,y = colțul stânga-sus pe ecran."""
    if alpha <= 0.01:
        return
    h, w = spr.shape[:2]
    x, y = int(round(x)), int(round(y))
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    s = spr[y0 - y:y1 - y, x0 - x:x1 - x]
    a = s[:, :, 3:4].astype(np.float32) / 255 * alpha
    roi = frame[y0:y1, x0:x1].astype(np.float32)
    frame[y0:y1, x0:x1] = (roi * (1 - a) + s[:, :, :3].astype(np.float32) * a).astype(np.uint8)


def text_sprite(text, fnt, fill=(255, 255, 255), stroke=0, stroke_fill=(0, 0, 0), tracking=0, shadow=True):
    d = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    if tracking:
        widths = [d.textlength(c, font=fnt) for c in text]
        tw = int(sum(widths) + tracking * (len(text) - 1))
    else:
        tw = int(d.textlength(text, font=fnt))
    asc, desc = fnt.getmetrics()
    pad = 30
    im = Image.new("RGBA", (tw + 2 * pad, asc + desc + 2 * pad), (0, 0, 0, 0))
    dd = ImageDraw.Draw(im)

    def put(dr, col, sw=0, sf=None, off=(0, 0)):
        if tracking:
            x = pad + off[0]
            for c, cw in zip(text, widths):
                dr.text((x, pad + off[1]), c, font=fnt, fill=col, stroke_width=sw, stroke_fill=sf)
                x += cw + tracking
        else:
            dr.text((pad + off[0], pad + off[1]), text, font=fnt, fill=col, stroke_width=sw, stroke_fill=sf)
    if shadow:
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        put(ImageDraw.Draw(sh), (0, 0, 0, 170), off=(0, 6))
        im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(10)))
        dd = ImageDraw.Draw(im)
    put(dd, tuple(fill) + (255,), stroke, tuple(stroke_fill) + (255,) if stroke else None)
    return np.asarray(im).copy(), pad


def center_blit(frame, spr, cx, cy, alpha=1.0, scale=1.0):
    if scale != 1.0:
        spr = cv2.resize(spr, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR)
    h, w = spr.shape[:2]
    blit(frame, spr, cx - w / 2, cy - h / 2, alpha)


def slam(frame, spr, cx, cy, t, dur, hold_out=0.4):
    """Text care „lovește”: vine mare și transparent, se fixează, iese la final."""
    a = ease(t / 0.25) * (1 - ease((t - dur + hold_out) / hold_out))
    sc = 1.0 + 0.35 * (1 - ease(t / 0.3))
    center_blit(frame, spr, cx, cy, a, sc)


def soft_dot(r):
    k = int(r * 3)
    y, x = np.mgrid[-k:k + 1, -k:k + 1]
    a = np.exp(-(x * x + y * y) / (2 * r * r))
    spr = np.zeros(a.shape + (4,), np.uint8)
    spr[..., :3] = (255, 236, 205)
    spr[..., 3] = (a * 255).astype(np.uint8)
    return spr


class Dust:
    """Particule de nisip care trec prin cadru (dau adâncime)."""

    def __init__(self, n=90, seed=3):
        rng = np.random.default_rng(seed)
        self.p = [(rng.uniform(0, W), rng.uniform(0, H), rng.uniform(0.3, 1.0), rng.uniform(0, 6.28)) for _ in range(n)]
        self.spr = {r: soft_dot(r) for r in (2, 3, 5, 8)}

    def draw(self, frame, t, strength=1.0):
        for x, y, z, ph in self.p:
            r = 2 if z < 0.45 else 3 if z < 0.7 else 5 if z < 0.9 else 8
            xx = (x + t * 260 * z) % (W + 100) - 50
            yy = y + math.sin(t * 1.3 + ph) * 18 * z
            s = self.spr[r]
            blit(frame, s, xx - s.shape[1] / 2, yy - s.shape[0] / 2, 0.25 * z * strength)


def grade(frame, grain, t):
    """Vignetă + granulație de film (aspect cinematic)."""
    g = grain[int(t * FPS) % len(grain)]
    f = frame.astype(np.int16) + g[..., None]
    np.clip(f, 0, 255, out=f)
    out = f.astype(np.uint8)
    return cv2.multiply(out, VIG, scale=1 / 255)


VIG = None


def _vignette():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((x - W / 2) / (W * 0.62)) ** 2 + ((y - H / 2) / (H * 0.62)) ** 2)
    v = np.clip(1.15 - 0.55 * d ** 2, 0.45, 1.0)
    return np.repeat((v * 255).astype(np.uint8)[..., None], 3, 2)


def _grain(n=8):
    rng = np.random.default_rng(1)
    return [cv2.GaussianBlur(rng.normal(0, 7, (H, W)).astype(np.float32), (0, 0), 0.7).astype(np.int16)
            for _ in range(n)]


# ------------------------------------------------------------------ scene
def photo_scene(path):
    im = Image.open(path).convert("RGB")
    s = max(W * 1.25 / im.width, H * 1.25 / im.height)
    im = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
    a = np.asarray(im).astype(np.float32)
    gray = a.mean(2, keepdims=True)
    a = gray * 0.65 + a * 0.35                     # aproape alb-negru, cald
    a = a * np.array((1.08, 1.0, 0.86)) * 0.62
    return np.clip(a, 0, 255).astype(np.uint8)


def ken_burns(img, t, dur, z0=1.0, z1=1.14, dx=-60):
    p = ease_io(t / dur)
    z = z0 + (z1 - z0) * p
    h, w = img.shape[:2]
    cw, ch = W / z * (w / (W * 1.25)), H / z * (h / (H * 1.25))
    cx = w / 2 + dx * p
    cy = h / 2
    M = np.array([[W / cw, 0, -(cx - cw / 2) * W / cw], [0, H / ch, -(cy - ch / 2) * H / ch]], np.float32)
    return cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


DAKAR_SEA = [{"name": "", "lat": 36.75, "lon": -7.6, "sea": True, "skip_label": True, "via": True},
             {"name": "", "lat": 35.95, "lon": -5.75, "sea": True, "skip_label": True, "via": True},
             {"name": "", "lat": 35.75, "lon": -4.3, "sea": True, "skip_label": True, "via": True}]


class MapScene:
    def __init__(self, terrain, ep, sea_path=None, label_scale=1.0):
        self.T = terrain
        stops = list(ep["map"])
        sea_path = DAKAR_SEA if sea_path is None else sea_path
        stops = stops[:1] + sea_path + stops[1:]
        self.stops = stops
        pts = [terrain.px(s["lon"], s["lat"]) for s in stops]
        dense, seg_sea, cum = [], [], [0.0]
        seg_col = []
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            n = max(2, int(np.linalg.norm(b - a) / 4))
            for k in range(n):
                q = a + (b - a) * (k / n)
                if dense:
                    cum.append(cum[-1] + float(np.linalg.norm(q - dense[-1])))
                dense.append(q)
                seg_sea.append(bool(stops[i + 1].get("sea")))
                seg_col.append(tuple(stops[i + 1].get("line", ACC)))
        dense.append(pts[-1])
        cum.append(cum[-1] + float(np.linalg.norm(pts[-1] - dense[-2])))
        seg_sea.append(False)
        seg_col.append(seg_col[-1] if seg_col else ACC)
        self.segcol = seg_col
        self.dense = np.array(dense)
        self.sea = np.array(seg_sea)
        self.cum = np.array(cum)
        self.stop_s = []
        start = 0
        for p in pts:                                   # căutare în ordine (Smara apare de două ori)
            d = np.linalg.norm(self.dense[start:] - p, axis=1)
            j = start + int(np.argmin(d[:max(1, len(d))]))
            if self.stop_s and len(d) > 1:
                near = np.nonzero(d < 6)[0]
                if len(near):
                    j = start + int(near[0])
            self.stop_s.append(float(self.cum[j]))
            start = j + 1 if j + 1 < len(self.dense) else j
        self.labels = []
        for s in stops:
            if s.get("skip_label"):
                self.labels.append(None)
                continue
            a, pad = text_sprite(s["name"], font("cond", int(46 * label_scale)), stroke=4, stroke_fill=(20, 16, 12))
            b = text_sprite(s["label"], font("cond", int(32 * label_scale)), fill=s.get("col", ACC), stroke=3,
                            stroke_fill=(20, 16, 12))[0] \
                if s.get("label") else None
            self.labels.append((a, b, s.get("side", "right")))
        self.cam = None

    def head_at(self, s):
        i = int(np.searchsorted(self.cum, s))
        i = min(max(i, 1), len(self.cum) - 1)
        f = (s - self.cum[i - 1]) / max(1e-6, self.cum[i] - self.cum[i - 1])
        return self.dense[i - 1] + (self.dense[i] - self.dense[i - 1]) * f, i

    def screen(self, P, Hm, fwd):
        T = self.T
        P = np.atleast_2d(P)
        xi = np.clip(P[:, 0].astype(int), 0, T.W - 1)
        yi = np.clip(P[:, 1].astype(int), 0, T.H - 1)
        q = P + fwd[None, :] * (T.hpos[yi, xi] * T.k)[:, None]
        inv = np.linalg.inv(Hm)
        v = np.c_[q, np.ones(len(q))] @ inv.T
        out = v[:, :2] / v[:, 2:3]
        bad = (v[:, 2] <= 1e-6) | (np.abs(out) > 6000).any(1)
        out[bad] = np.nan
        return out

    def draw(self, t, s_head, cam):
        center, span, tilt, rot = cam
        Hm, fwd = self.T.camera(center, span, tilt, rot)
        frame = self.T.render(Hm, fwd)
        head, idx = self.head_at(s_head)
        P = np.vstack([self.dense[:idx], head[None]])
        S = self.screen(P, Hm, fwd)
        sea = np.append(self.sea[:idx], self.sea[min(idx, len(self.sea) - 1)])
        glow = np.zeros((H // 4, W // 4, 3), np.uint8)
        line = np.zeros((H, W, 3), np.uint8)
        for k in range(len(S) - 1):
            if np.isnan(S[k]).any() or np.isnan(S[k + 1]).any():
                continue
            p0, p1 = tuple(map(int, S[k])), tuple(map(int, S[k + 1]))
            if sea[k + 1]:
                if (k // 3) % 2 == 0:
                    cv2.line(line, p0, p1, SEA, 5, cv2.LINE_AA)
                    cv2.line(glow, (p0[0] // 4, p0[1] // 4), (p1[0] // 4, p1[1] // 4), SEA, 3, cv2.LINE_AA)
            else:
                col = self.segcol[min(k + 1, len(self.segcol) - 1)]
                core = tuple(min(255, int(c * 0.5 + 128)) for c in col)
                cv2.line(line, p0, p1, core, 7, cv2.LINE_AA)
                cv2.line(glow, (p0[0] // 4, p0[1] // 4), (p1[0] // 4, p1[1] // 4), col, 4, cv2.LINE_AA)
        glow = cv2.resize(cv2.GaussianBlur(glow, (0, 0), 3), (W, H), interpolation=cv2.INTER_LINEAR)
        frame = cv2.add(frame, glow)
        frame = cv2.add(frame, line)
        # opririle atinse
        SS = self.screen(np.array([self.T.px(s["lon"], s["lat"]) for s in self.stops]), Hm, fwd)
        for i, (x, y) in enumerate(SS):
            if self.stops[i].get("via"):
                continue
            if s_head + 1 < self.stop_s[i] or np.isnan(x):
                continue
            cv2.circle(frame, (int(x), int(y)), 13, (255, 255, 255), -1, cv2.LINE_AA)
            cv2.circle(frame, (int(x), int(y)), 7, ACC, -1, cv2.LINE_AA)
            lab = self.labels[i]
            if lab:
                a, b, side = lab
                al = 1.0
                if side == "left":
                    blit(frame, a, x - a.shape[1] + 8, y - a.shape[0] / 2 - 10, al)
                    if b is not None:
                        blit(frame, b, x - b.shape[1] + 8, y - 4, al)
                elif side == "up":
                    blit(frame, a, x - a.shape[1] / 2, y - a.shape[0] - 30, al)
                    if b is not None:
                        blit(frame, b, x - b.shape[1] / 2, y - b.shape[0] - 2, al)
                else:
                    blit(frame, a, x - 8, y - a.shape[0] / 2 - 10, al)
                    if b is not None:
                        blit(frame, b, x - 8, y - 4, al)
        # capul traseului, pulsând
        hx, hy = self.screen(head[None], Hm, fwd)[0]
        if np.isnan(hx):
            return frame
        r = 16 + 6 * math.sin(t * 8)
        cv2.circle(frame, (int(hx), int(hy)), int(r + 10), (255, 220, 150), 2, cv2.LINE_AA)
        cv2.circle(frame, (int(hx), int(hy)), 10, (255, 255, 255), -1, cv2.LINE_AA)
        return frame


def counter_panel(value, label, sub=None, accent=ACC):
    im = Image.new("RGBA", (760, 230), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, 760, 230], 22, fill=(10, 10, 12, 170))
    d.rectangle([0, 30, 8, 200], fill=accent + (255,))
    d.text((40, 18), value, font=font("display", 128), fill=accent + (255,))
    d.text((44, 168), label, font=font("cond", 40), fill=(255, 255, 255, 255))
    return np.asarray(im)


def profile_frame(t, ep, cues, base):
    """Profilul etapelor ca munți: fiecare etapă o creastă, cu km cronometrați."""
    frame = base.copy()
    st = ep["stages"]
    x0, x1, yb = 150, W - 120, 860
    n = len(st)
    step = (x1 - x0) / n
    mx = 520
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((150, 120), "STAGE BY STAGE", font=font("cond", 56), fill=ACC + (255,))
    d.text((150, 185), "KILOMETRES AGAINST THE CLOCK", font=font("display", 84), fill=(255, 255, 255, 255))
    d.line([(x0 - 20, yb), (x1 + 10, yb)], fill=(120, 110, 100, 255), width=3)
    for i, s in enumerate(st):
        p = ease((t - cues["start"] - i * 0.16) / 0.6)
        cx = x0 + step * (i + 0.5)
        km = s["special"]
        marathon = s["stage"] in ("STAGE 8", "STAGE 9")
        longest = s["stage"] == "STAGE 7"
        col = RED if (marathon and t > cues["marathon"]) else ACC
        hgt = (km / mx) * 440 * p
        if km:
            pts = [(cx - step * 0.62, yb)]
            for k in range(21):
                u = k / 20
                xx = cx - step * 0.62 + u * step * 1.24
                yy = yb - hgt * (math.sin(math.pi * u) ** 1.6) * (1 + 0.06 * math.sin(u * 23 + i))
                pts.append((xx, yy))
            pts.append((cx + step * 0.62, yb))
            fill = tuple(int(c * 0.55) for c in col) + (235,)
            d.polygon(pts, fill=fill)
            d.line(pts[1:-1], fill=col + (255,), width=4)
            if p > 0.9:
                d.text((cx, yb - hgt - 46), f"{km}", font=font("cond", 38 if not longest else 48),
                       fill=(255, 255, 255, 255), anchor="mm")
        lab = s["stage"].replace("STAGE ", "S").replace("PROLOGUE", "PRO").replace("TRANSFER", "FERRY") \
            .replace("REST DAY", "REST")
        d.text((cx, yb + 36), lab, font=font("cond", 32), fill=(200, 196, 190, 255) if km else (130, 126, 120, 255),
               anchor="mm")
    # evidențieri
    if t > cues["longest"]:
        a = int(255 * ease((t - cues["longest"]) / 0.4))
        i = [s["stage"] for s in st].index("STAGE 7")
        cx = x0 + step * (i + 0.5)
        d.text((cx, yb - 440 * 500 / 520 - 100), "LONGEST", font=font("cond", 42), fill=(255, 255, 255, a), anchor="mm")
    if t > cues["marathon"]:
        a = int(255 * ease((t - cues["marathon"]) / 0.4))
        i = [s["stage"] for s in st].index("STAGE 8")
        cx = x0 + step * (i + 1)
        d.rounded_rectangle([cx - 260, 935, cx + 260, 1045], 18, fill=(120, 20, 18, int(a * 0.9)))
        d.line([(cx, 915), (cx, 935)], fill=(230, 50, 45, a), width=4)
        d.text((cx, 965), "MARATHON", font=font("display", 60), fill=(255, 255, 255, a), anchor="mm")
        d.text((cx, 1020), "NO MECHANICS · REMOTE REFUGE", font=font("cond", 32), fill=(255, 220, 210, a), anchor="mm")
    blit(frame, np.asarray(img), 0, 0)
    return frame


def compare_frame(t, cues, base, sprites):
    """Marjele de victorie 2026: bare lungi pentru mașini/camioane, apoi zoom pe bara motocicletelor."""
    frame = base.copy()
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((150, 120), "DAKAR 2026", font=font("cond", 56), fill=ACC + (255,))
    d.text((150, 185), "WINNING MARGINS", font=font("display", 84), fill=(255, 255, 255, 255))
    rows = [("CARS", "AL-ATTIYAH", 582, "9 MIN 42 S", cues["cars"]),
            ("TRUCKS", "ŽALA", 1218, "20 MIN 18 S", cues["trucks"]),
            ("BIKES", "L. BENAVIDES", 2, "2 S", cues["bikes"])]
    x0, xmax = 520, 1700
    y = 400
    bike_end = None
    for name, who, sec, txt, tc in rows:
        if t < tc - 0.2:
            y += 200
            continue
        p = ease((t - tc) / 1.0)
        d.text((150, y + 10), name, font=font("display", 70), fill=(255, 255, 255, 255))
        d.text((150, y + 95), who, font=font("cond", 34), fill=(190, 186, 180, 255))
        wbar = max(3, (xmax - x0) * sec / 1218 * p)
        col = RED if name == "BIKES" else ACC
        d.rectangle([x0, y + 20, x0 + wbar, y + 110], fill=col + (255,))
        if name != "BIKES" and p > 0.7:
            d.text((x0 + wbar + 24, y + 38), txt, font=font("cond", 48), fill=(255, 255, 255, 255))
        if name == "BIKES":
            bike_end = (x0 + wbar, y + 65)
        y += 200
    blit(frame, np.asarray(img), 0, 0)
    # zoom pe bara motocicletelor + „2 SECONDS”
    if t > cues["reveal"] and bike_end:
        z = 1 + 5.0 * ease_io((t - cues["reveal"]) / 0.9)
        cx, cy = bike_end[0] - 4, bike_end[1]
        M = np.array([[z, 0, W * 0.38 - cx * z], [0, z, H / 2 - cy * z]], np.float32)
        frame = cv2.warpAffine(frame, M, (W, H), flags=cv2.INTER_LINEAR, borderValue=(12, 11, 10))
        tt = t - cues["reveal"] - 0.6
        if tt > 0:
            slam(frame, sprites["2s"], W * 0.66, H / 2 - 60, tt, 99)
            if tt > 1.2:
                center_blit(frame, sprites["smallest"], W * 0.66, H / 2 + 110, ease((tt - 1.2) / 0.5))
    return frame


# ------------------------------------------------------------------ sunet
def sfx_impact(sr=SR):
    n = int(1.6 * sr)
    t = np.arange(n) / sr
    f = 70 * np.exp(-t * 1.5) + 35
    body = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-t * 2.6)
    noise = np.random.default_rng(0).normal(0, 1, n) * np.exp(-t * 14)
    noise = np.convolve(noise, np.ones(30) / 30, "same")
    return (body * 0.9 + noise * 0.8) * 0.9


def sfx_whoosh(dur=0.9, sr=SR):
    n = int(dur * sr)
    t = np.arange(n) / sr
    x = np.random.default_rng(1).normal(0, 1, n)
    out = np.zeros(n)
    k0 = 60
    for i in range(0, n, 2048):
        u = i / n
        k = max(3, int(k0 * (1 - 0.9 * math.sin(math.pi * u))))
        seg = x[i:i + 2048]
        out[i:i + 2048] = np.convolve(seg, np.ones(k) / k, "same") * math.sqrt(k / 3)
    env = np.sin(np.pi * t / dur) ** 2
    return out * env * 0.35


def sfx_riser(dur=1.6, sr=SR):
    n = int(dur * sr)
    t = np.arange(n) / sr
    f = 120 + 500 * (t / dur) ** 2
    tone = np.sin(2 * np.pi * np.cumsum(f) / sr)
    x = np.random.default_rng(2).normal(0, 1, n) * 0.4
    return (tone * 0.25 + x * 0.25) * (t / dur) ** 2


def sfx_tick(sr=SR):
    n = int(0.03 * sr)
    t = np.arange(n) / sr
    return np.sin(2 * np.pi * 2400 * t) * np.exp(-t * 300) * 0.25


def sfx_drone(dur, sr=SR):
    n = int(dur * sr)
    t = np.arange(n) / sr
    x = sum(np.sin(2 * np.pi * f * t + i) / (i + 1) for i, f in enumerate((55, 55.4, 82.5, 110.2)))
    env = np.minimum(1, t / 1.5) * np.minimum(1, (dur - t) / 1.0)
    return x * env * 0.22


# ------------------------------------------------------------------ montaj
def make(out_path, seed=7, stills=None):
    global VIG
    from .explained_video import load
    from .longform import _speak
    from .terrain3d import Terrain
    VIG = _vignette()
    grain = _grain()
    ep = load("dakar_2027")
    tmp = Path(tempfile.mkdtemp())

    # 1) vocea + cronologia
    t = 0.8
    seg = {}
    clips = []
    for key, text, gap in LINES:
        wav = tmp / f"{key}.wav"
        dur = _speak(text, wav, VOICE)
        if not dur:
            raise RuntimeError("vocea nu e disponibilă")
        if key == "m1":
            t += 2.4                                   # titlul „DAKAR 2027” are nevoie de spațiu
        if key == "p1" or key == "c1" or key == "e1":
            t += 0.6
        seg[key] = (t, dur, text)
        clips.append((t, wav))
        t += dur + gap
    total = t + 4.5

    def at(key, word=None, frac=None):
        s0, d0, tx = seg[key]
        if word:
            return s0 + d0 * tx.lower().find(word.lower()) / len(tx)
        return s0 + d0 * (frac or 0)

    T_title = seg["o4"][0] + seg["o4"][1] + 0.4
    T_map = seg["m1"][0] - 0.6
    T_prof = seg["p1"][0] - 0.6
    T_comp = seg["c1"][0] - 0.6
    T_end = seg["e1"][0] - 0.4

    # 2) materiale vizuale
    terrain = Terrain()
    ms = MapScene(terrain, ep)
    photo = photo_scene(config.ROOT / "assets" / "longform" / "truck_0.jpg")
    dust = Dust()
    base = np.zeros((H, W, 3), np.uint8)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    g = np.exp(-(((xx - W * 0.75) / 900) ** 2 + ((yy - H * 0.2) / 600) ** 2))
    base[:] = np.clip(12 + g[..., None] * np.array(ACC) * 0.22, 0, 255).astype(np.uint8)
    for k in range(-H, W, 70):
        cv2.line(base, (k, H), (k + int(H * 0.6), 0), (20, 19, 18), 2)

    S = {
        "archive": text_sprite("ARCHIVE · PARIS–DAKAR 1990, LIBYA · PHOTO: FASTESTKID / CC BY-SA 4.0",
                               font("cond", 26), fill=(200, 196, 188))[0],
        "date": text_sprite("4 JANUARY 2008", font("display", 150), tracking=6)[0],
        "lisbon": text_sprite("LISBON · 1 DAY TO THE START", font("cond", 54), fill=(230, 225, 215))[0],
        "cancel": text_sprite("CANCELLED", font("display", 230), fill=RED, tracking=10)[0],
        "years": text_sprite("19 YEARS LATER", font("display", 140), tracking=6)[0],
        "back": text_sprite("BACK TO AFRICA", font("display", 140), fill=ACC, tracking=6)[0],
        "t1": text_sprite("DAKAR 2027", font("display", 260), tracking=8)[0],
        "t2": text_sprite("E X P L A I N E D", font("cond", 70), fill=ACC)[0],
        "2s": text_sprite("2 SECONDS", font("display", 210), fill=RED)[0],
        "smallest": text_sprite("THE SMALLEST MARGIN IN DAKAR HISTORY", font("cond", 50))[0],
        "who": text_sprite("WHO WINS IN 2027?", font("display", 160))[0],
        "full": text_sprite("FULL EPISODE · COMING SOON", font("cond", 60), fill=ACC)[0],
        "sub": text_sprite("SUBSCRIBE  ·  " + config.HANDLE.upper(), font("cond", 46), fill=(220, 220, 225))[0],
    }
    brand = text_sprite(config.HANDLE.upper(), font("cond", 30), fill=(230, 230, 235), shadow=True)[0]

    # traseul: momentele în care capul ajunge la fiecare oprire (după cuvintele din text)
    names = ["Loulé", "v", "v", "v", "Nador", "Bouârfa", "Zagora", "Agadir", "Smara", None, None, "Marrakech"]
    times = []
    for i, nm in enumerate(names):
        if nm is None:
            times.append(None)
            continue
        if nm == "v":
            times.append(None)
            continue
        key = "m1" if i < 5 else "m2" if i < 8 else "m3"
        times.append(at(key, nm))
    times[0] = seg["m1"][0] + 0.2
    t_ferry = at("m1", "ferry")
    for j, f in zip((1, 2, 3), (0.25, 0.55, 0.8)):     # traversarea mării, uniform până la Nador
        times[j] = t_ferry + (times[4] - t_ferry) * f
    times[9] = times[8] + 0.9                          # refugiul
    times[10] = times[9] + 0.7                         # înapoi la Smara
    times[11] = max(times[11], times[10] + 0.8)
    stop_s = ms.stop_s

    def s_at(tt):
        if tt <= times[0]:
            return 0.0
        for i in range(len(times) - 1):
            if tt < times[i + 1]:
                f = ease_io((tt - times[i]) / max(0.2, times[i + 1] - times[i]))
                return stop_s[i] + (stop_s[i + 1] - stop_s[i]) * f
        return stop_s[-1]

    loule = terrain.px(-8.02, 37.14)
    wide_c = terrain.px(-8.2, 31.2)
    reveal_c = terrain.px(-9.8, 29.0)
    cam_state = {"c": None}
    T_count = at("m4", frac=0.0)
    T_reveal = seg["m3"][0] + seg["m3"][1] + 0.1

    def map_cam(tt):
        head = ms.head_at(s_at(tt))[0]
        if tt < times[0]:                              # intrarea: de sus, peste Atlantic, spre Portugalia
            p = ease_io((tt - T_map) / max(0.5, times[0] - T_map))
            c = wide_c + (loule + np.array([0, 260]) - wide_c) * p
            return c, 2400 - 1350 * p, 0.25 + 0.3 * p, -0.25 * (1 - p)
        if tt > T_reveal:                              # la final: retragere care arată tot traseul
            p = ease_io((tt - T_reveal) / 2.2)
            c0 = cam_state["c"] if cam_state["c"] is not None else head + np.array([0, 180])
            return c0 + (reveal_c - c0) * p, 1050 + 1950 * p, 0.55 - 0.33 * p, 0.12 * (1 - p)
        tgt = head + np.array([0, 180])
        c = cam_state["c"]
        c = tgt if c is None else c + (tgt - c) * 0.06
        cam_state["c"] = c
        return c, 1050, 0.55, 0.12 * math.sin((tt - T_map) * 0.25)

    prof_cues = {"start": T_prof + 0.6, "longest": at("p1", "longest"), "marathon": at("p2", "marathon")}
    comp_cues = {"cars": at("c1", "cars"), "trucks": at("c2", "trucks"), "bikes": at("c3", "bikes"),
                 "reveal": seg["c4"][0] - 0.5}

    # 3) sunet
    sfx = [(seg["o3"][0] + 0.55, "impact"), (T_title - 0.25, "whoosh"), (T_title, "impact"),
           (T_map - 0.3, "whoosh"), (T_prof - 0.4, "whoosh"), (T_comp - 0.4, "whoosh"),
           (comp_cues["bikes"] + 0.5, "riser"), (seg["c4"][0] - 0.05, "impact"), (T_end - 0.3, "whoosh")]
    for k in range(18):                                 # tic-tac la numărătoare
        sfx.append((T_count + k * 0.09, "tick"))

    # 4) cadre
    vid = tmp / "v.mp4"
    proc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                             "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                             "-b:v", "3300k", "-maxrate", "4200k", "-bufsize", "8400k", "-pix_fmt", "yuv420p", str(vid)], stdin=subprocess.PIPE)
    frames = range(int(total * FPS))
    if stills:
        proc.stdin.close(); proc.wait()
        frames = [int(x * FPS) for x in stills]
    for fi in frames:
        tt = fi / FPS
        if tt < seg["o3"][0] + 0.55:                   # intro: fotografia din 1990, Libia
            fr = ken_burns(photo, tt, seg["o3"][0] + 0.55)
            fr = (fr.astype(np.float32) * ease(tt / 1.2)).astype(np.uint8)
            band = np.exp(-((np.arange(H) - H / 2) / 230.0) ** 2).astype(np.float32)
            fr = (fr.astype(np.float32) * (1 - 0.55 * band[:, None, None])).astype(np.uint8)
            dust.draw(fr, tt)
            blit(fr, S["archive"], 40, H - S["archive"].shape[0] - 20, 0.85)
            if tt > seg["o1"][0]:
                slam(fr, S["date"], W / 2, H / 2 - 40, tt - seg["o1"][0], 99)
            if tt > seg["o2"][0]:
                center_blit(fr, S["lisbon"], W / 2, H / 2 + 90, ease((tt - seg["o2"][0]) / 0.5))
        elif tt < seg["o4"][0]:                        # „CANCELLED”, apoi liniște
            fr = np.zeros((H, W, 3), np.uint8) + 8
            tl = tt - (seg["o3"][0] + 0.55)
            shake = 14 * math.exp(-tl * 6) * math.sin(tl * 60)
            a = 1 - ease((tt - seg["o4"][0] + 0.5) / 0.5)
            center_blit(fr, S["cancel"], W / 2 + shake, H / 2, a)
        elif tt < T_title:                             # „19 YEARS LATER” / „BACK TO AFRICA”
            p = (tt - seg["o4"][0]) / (T_title - seg["o4"][0])
            c = terrain.px(-8.0, 37.0) + (terrain.px(-6.5, 33.0) - terrain.px(-8.0, 37.0)) * ease_io(p)
            Hm, fwd = terrain.camera(c, 900 + 300 * p, 0.6, 0.1)
            fr = (terrain.render(Hm, fwd).astype(np.float32) * (0.42 * ease((tt - seg["o4"][0]) / 0.8))).astype(np.uint8)
            tl = tt - seg["o4"][0]
            half = at("o4", "and this")
            if tt < half:
                slam(fr, S["years"], W / 2, H / 2, tl, half - seg["o4"][0])
            else:
                slam(fr, S["back"], W / 2, H / 2, tt - half, T_title - half, 0.25)
        elif tt < T_map:                               # titlul peste harta 3D văzută de sus
            p = (tt - T_title) / (T_map - T_title)
            Hm, fwd = terrain.camera(wide_c, 2600 - 200 * p, 0.2, -0.25)
            fr = terrain.render(Hm, fwd)
            fr = (fr.astype(np.float32) * 0.55).astype(np.uint8)
            slam(fr, S["t1"], W / 2, H / 2 - 40, tt - T_title, T_map - T_title)
            if tt - T_title > 0.35:
                center_blit(fr, S["t2"], W / 2, H / 2 + 160, ease((tt - T_title - 0.35) / 0.4) *
                            (1 - ease((tt - T_map + 0.4) / 0.4)))
            if tt - T_title < 0.12:                    # flash alb la impact
                fr = cv2.addWeighted(fr, 0.4, np.full_like(fr, 255), 0.6, 0)
        elif tt < T_prof:                              # harta 3D: traseul pe relief
            fr = ms.draw(tt, s_at(tt), map_cam(tt))
            if tt > T_count:
                p1 = ease((tt - T_count) / 1.6)
                v1 = counter_panel(f"{int(7824 * p1):,} KM", "TOTAL DISTANCE")
                blit(fr, v1, 60, 120, ease((tt - T_count) / 0.3))
                tc2 = at("m4", "four thousand")
                if tt > tc2:
                    p2 = ease((tt - tc2) / 1.4)
                    blit(fr, counter_panel(f"{int(4341 * p2):,} KM", "AGAINST THE CLOCK"), 60, 380,
                         ease((tt - tc2) / 0.3))
            fade = ease((tt - T_map) / 0.4) * (1 - ease((tt - T_prof + 0.3) / 0.3))
            fr = (fr.astype(np.float32) * fade).astype(np.uint8)
        elif tt < T_comp:
            fr = profile_frame(tt, ep, prof_cues, base)
            fr = (fr.astype(np.float32) * ease((tt - T_prof) / 0.4) * (1 - ease((tt - T_comp + 0.3) / 0.3))).astype(np.uint8)
        elif tt < T_end:
            fr = compare_frame(tt, comp_cues, base, S)
            fr = (fr.astype(np.float32) * ease((tt - T_comp) / 0.4) * (1 - ease((tt - T_end + 0.3) / 0.3))).astype(np.uint8)
        else:                                          # final
            p = (tt - T_end) / (total - T_end)
            Hm, fwd = terrain.camera(terrain.px(-7.5, 30.5), 1500 + 500 * p, 0.45, 0.3 * p)
            fr = (terrain.render(Hm, fwd).astype(np.float32) * 0.4).astype(np.uint8)
            dust.draw(fr, tt, 0.6)
            slam(fr, S["who"], W / 2, H / 2 - 90, tt - T_end, 99)
            if tt - T_end > 0.8:
                center_blit(fr, S["full"], W / 2, H / 2 + 60, ease((tt - T_end - 0.8) / 0.4))
            if tt - T_end > 1.4:
                center_blit(fr, S["sub"], W / 2, H / 2 + 150, ease((tt - T_end - 1.4) / 0.4))
            fr = (fr.astype(np.float32) * (1 - ease((tt - total + 0.8) / 0.8))).astype(np.uint8)
        if T_title <= tt < T_end and not (T_prof <= tt < T_comp):
            blit(fr, brand, W - brand.shape[1] - 50, H - brand.shape[0] - 30, 0.8)
        fr = grade(fr, grain, tt)
        if stills:
            cv2.imwrite(f"/tmp/st_{tt:05.1f}.jpg", cv2.cvtColor(cv2.resize(fr, (960, 540)), cv2.COLOR_RGB2BGR))
            continue
        proc.stdin.write(fr.tobytes())
    if stills:
        return {"duration": total, "seg": seg}
    proc.stdin.close()
    proc.wait()

    # 5) mixajul: muzică (cu goluri și „tensiune”), voce, efecte
    n = int(total * SR)
    bed = music.generate("sunset_synth", total + 1, seed)[:n]
    bed = np.pad(bed, (0, max(0, n - len(bed))))
    gain = np.ones(n, np.float32) * 0.5

    def ramp(t0, t1, v):
        a, b = int(t0 * SR), int(t1 * SR)
        gain[a:b] = v

    ramp(0, T_title, 0.0)                                 # intro fără muzică: doar vocea și efectele
    ramp(prof_cues["marathon"] - 0.3, T_comp, 0.22)        # tensiune la maraton
    ramp(comp_cues["bikes"] + 0.2, seg["c4"][0], 0.0)      # pauza dramatică
    gain = np.convolve(gain, np.ones(int(0.3 * SR)) / int(0.3 * SR), "same")
    music_t = bed * gain
    voice = np.zeros(n, np.float32)
    for st, path in clips:
        v = audio.read_wav(path)
        a = int(st * SR)
        voice[a:a + len(v)] += v[:max(0, n - a)]
    voice = voice / max(1e-6, np.abs(voice).max()) * 0.95
    env = np.convolve(np.abs(voice), np.ones(int(0.25 * SR)) / int(0.25 * SR), "same")
    music_t *= 1 - 0.6 * np.clip(env * 12, 0, 1)
    fx = np.zeros(n, np.float32)
    bank = {"impact": sfx_impact(), "whoosh": sfx_whoosh(), "riser": sfx_riser(), "tick": sfx_tick()}
    for st, kind in sfx:
        s = bank[kind]
        a = int(st * SR)
        if a < n:
            fx[a:a + len(s)] += s[:n - a] * (1.0 if kind != "tick" else 0.6)
    a, b = int((prof_cues["marathon"] - 0.3) * SR), int(T_comp * SR)
    dr = sfx_drone((b - a) / SR + 0.1)
    fx[a:b] += dr[:b - a]
    mix = np.tanh((music_t + voice + fx * 0.7) * 1.05)
    wav = tmp / "mix.wav"
    audio.write_wav(wav, mix)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(vid), "-i", str(wav), "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out_path)], check=True)
    return {"duration": round(total, 1)}


# ------------------------------------------------------------------ subtitrări
SUB_Y = H - 88          # centrul benzii de subtitrare (zona 960–1040 rămâne liberă în scene)


def subtitle_cues(seg, max_chars=42):
    """Din cronologia vocii -> bucăți scurte de text cu început/sfârșit (proporțional cu lungimea)."""
    cues = []
    for key, (t0, dur, text) in sorted(seg.items(), key=lambda kv: kv[1][0]):
        words, chunks, cur = text.split(), [], ""
        for w in words:
            nxt = (cur + " " + w).strip()
            if len(nxt) > max_chars and cur:
                chunks.append(cur)
                cur = w
            else:
                cur = nxt
            if (cur.endswith((".", "?", "!", ":")) and len(cur) > 14) or (cur.endswith(",") and len(cur) > 22):
                chunks.append(cur)
                cur = ""
        if cur:
            chunks.append(cur)
        total = sum(len(c) for c in chunks) or 1
        t = t0
        for c in chunks:
            d = dur * len(c) / total
            cues.append((t, t + d, c))
            t += d
    return cues


_SUB_CACHE = {}


def subtitle_sprite(text):
    if text not in _SUB_CACHE:
        f = font("cond", 52)
        d = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
        tw = int(d.textlength(text, font=f))
        im = Image.new("RGBA", (tw + 56, 78), (0, 0, 0, 0))
        dd = ImageDraw.Draw(im)
        dd.rounded_rectangle([0, 0, tw + 56, 78], 14, fill=(0, 0, 0, 175))
        dd.text((28, 39), text, font=f, fill=(255, 255, 255, 255), anchor="lm")
        _SUB_CACHE[text] = np.asarray(im).copy()
    return _SUB_CACHE[text]


def draw_subtitle(frame, cues, t):
    for a, b, txt in cues:
        if a <= t < b:
            spr = subtitle_sprite(txt)
            blit(frame, spr, W / 2 - spr.shape[1] / 2, SUB_Y - spr.shape[0] / 2)
            return

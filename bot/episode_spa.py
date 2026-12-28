"""CIRCUIT STORIES #1 – Spa-Francorchamps (YouTube 16:9, ~10 min). Intro, nașterea, Spa-ul vechi și Clark, 1966,
noul Spa, Eau Rouge de-a lungul anilor, legendele, haosul și 2021, anduranța și motocicletele, Spa azi.
Fapte verificate: vezi SOURCES."""
import json
import math
import os
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from . import audio, config, music
from . import wow_video as wv
from .episode import PH, card_frame
from .render import font, slant_label
from .wow_video import ACC, FPS, H, RED, SR, W, Dust, blit, center_blit, ease, ease_io, slam, text_sprite

VOICE = os.environ.get("EP_VOICE") or "kokoro:am_fenrir"
OLD_C = (90, 200, 255)
NEW_C = (255, 165, 40)
GOLD = (240, 200, 90)
WHITE = (255, 255, 255)
TITLE = "Spa-Francorchamps: The Full Story of F1's Greatest Circuit | Circuit Stories"

SOURCES = [
    "Circuit history, lengths (14.98 km original, 6.947 km in 1979, 7.004 km today), lap record: Wikipedia "
    "'Circuit de Spa-Francorchamps'; spa-francorchamps.be (history: 1939 Raidillon)",
    "Eau Rouge through the decades (barriers, 1985 tyre walls, 1993-95 chicane debate, 1999 wall, 2011 pass): "
    "Formula1.com 'The best corner in F1 racing: a pictorial history of Eau Rouge'",
    "Raidillon built in 1939 to bypass the Ancienne Douane hairpin; public road until 2000: Motor Sport magazine; "
    "circuitsofthepast.com",
    "1960 and 1963 Belgian GP, Jim Clark at Spa: Formula1.com; Motor Sport magazine",
    "1966 Belgian GP (Stewart trapped 25 minutes at Masta Kink; 6 of 16 completed lap 1): Wikipedia; Speedcafe",
    "Belgian GP winners and records (Schumacher 6, Senna 5, Hamilton 5, Clark 4, Raikkonen 4): Wikipedia "
    "'Belgian Grand Prix'; 2026 result: Formula1.com, FIA",
    "2000 Belgian GP (Hakkinen, Schumacher, Zonta at Les Combes): Formula1.com; McLaren",
    "1998 Belgian GP (13-car pile-up, Jordan 1-2): Formula1.com; Autosport; GPblog",
    "2021 Belgian GP (half points, shortest race, 3+ hour delay): FIA; Formula1.com; Motorsport.com",
    "1985 1000 km of Spa (Stefan Bellof): Wikipedia; Motor Sport magazine. 2019 (Anthoine Hubert) and the "
    "2022 renovation (EUR 80m, gravel, new Raidillon grandstand): Autosport; Motor Sport magazine; ELMS",
    "Spa 24 Hours (first run 19-20 July 1924, centenary 2024): crowdstrike24hoursofspa.com; 24h motorcycle race "
    "return 2022: Motor Sport magazine",
    "F1 contract 2026, 2027, 2029, 2031: Formula 1 (8 Jan 2025)",
    "Track layouts: © OpenStreetMap contributors (ODbL); old layout traced along today's roads (approximate)",
    "Relief: AWS Terrain Tiles (public data)",
]

CHAPTERS = ["THE BIRTH", "THE OLD SPA", "1966", "A NEW SPA", "EAU ROUGE", "THE LEGENDS", "CHAOS",
            "24 HOURS & BIKES", "SPA TODAY"]

SCRIPT = [
    ("intro", None, None, 7.4),
    ("hook", "h1", "Deep in the forests of eastern Belgium, there is a racetrack where the weather can change from "
                   "one corner to the next.", 0.4),
    ("hook", "h2", "Drivers have loved it, feared it, and lost their lives on it. For many of them, it is the "
                   "greatest circuit in the world.", 0.8),
    ("open", "o1", "It began as fifteen kilometres of public roads, through the forests and villages of the "
                   "Ardennes.", 0.4),
    ("open", "o2", "Flat out, past houses, trees and telegraph poles.", 0.6),
    ("open", "o3", "This is Spa-Francorchamps. And this is its story.", 0.3),
    ("title", None, None, 2.8),
    ("menu", "i1", "From a triangle of country roads to the most famous corner in the world. The legends, the "
                   "tragedies, the storms, and the races nobody forgot.", 0.6),

    ("card:01:THE BIRTH:sp_1925", None, None, 2.2),
    ("birth", "b1", "Spa opened in nineteen twenty-one: a triangle of public roads between Francorchamps, Malmedy and "
                    "Stavelot.", 0.3),
    ("birth", "b2", "Almost fifteen kilometres long, through forests, fields and villages.", 0.6),
    ("bw", "b3", "In nineteen twenty-four, it held its first twenty-four hour race. A year later came the first "
                 "Grand Prix, won by Antonio Ascari for Alfa Romeo.", 0.3),
    ("bw", "b4", "Spectators stood just metres from the cars, on roads that were open to everyday traffic the rest "
                 "of the year.", 0.3),
    ("bw", "b5", "And in nineteen fifty, Spa was part of the very first Formula One World Championship.", 0.8),

    ("card:02:THE OLD SPA:sp_eau", None, None, 2.2),
    ("old", "c1", "The old track was terrifyingly fast. Down to Burnenville, through the Malmedy corner, and onto the "
                  "Masta straight.", 0.3),
    ("old", "c2", "At the Masta Kink, drivers arrived at close to three hundred kilometres an hour, between houses "
                  "and trees.", 0.6),
    ("clark", "k1", "In nineteen sixty, two drivers lost their lives in the same Belgian Grand Prix.", 0.3),
    ("clark", "k2", "A young Scot, in only his second Grand Prix, saw it all. His name was Jim Clark, and he hated Spa "
                    "for the rest of his career.", 0.3),
    ("clark", "k3", "And yet, he won here four years in a row, from nineteen sixty-two to nineteen sixty-five.", 0.3),
    ("clark", "k4", "In nineteen sixty-three, in torrential rain, he finished almost five minutes ahead of everyone "
                    "else.", 0.8),

    ("card:03:1966:sp_fog", None, None, 2.2),
    ("s66", "s1", "In nineteen sixty-six, a sudden rainstorm hit the field on the opening lap. Of sixteen starters, "
                  "only six completed it.", 0.3),
    ("s66", "s2", "Jackie Stewart crashed at the Masta Kink, and was trapped in his BRM, soaked in fuel, for "
                  "twenty-five minutes.", 0.4),
    ("s66", "s3", "He survived, and started a campaign that changed Formula One safety forever.", 0.8),

    ("card:04:A NEW SPA:sp_70s", None, None, 2.2),
    ("new", "n1", "Formula One walked away. After a driver boycott in nineteen sixty-nine, the last Grand Prix on the "
                  "old circuit was held in nineteen seventy.", 0.3),
    ("new", "n1b", "For more than a decade, the Belgian Grand Prix moved to Nivelles and Zolder.", 0.3),
    ("new", "n2", "In nineteen seventy-nine, the track was cut to under seven kilometres, keeping its fastest, most "
                  "famous parts.", 0.3),
    ("new", "n3", "Formula One came back in nineteen eighty-three. And Spa was reborn.", 0.8),

    ("card:05:EAU ROUGE:sp_snow", None, None, 2.2),
    ("red", "e1", "And then, there is Eau Rouge. It means red water, named after the small stream with reddish water "
                  "that runs under the track.", 0.4),
    ("e39", "e2", "Originally, the road turned left here, and climbed to a slow hairpin by the old customs post.", 0.3),
    ("e39", "e3", "In nineteen thirty-nine, a new road was cut straight up the hill: the Raidillon. Spa had found its "
                  "most famous corner.", 0.5),
    ("eau", "e4", "Drivers plunge to the bottom of the valley, then climb straight up, completely blind over the "
                  "crest.", 0.3),
    ("eau", "e5", "Taken flat out, it's the most famous corner in the world.", 0.6),
    ("etl", "e6", "In the early years, there were no barriers at all. A low guardrail arrived in the fifties. By "
                  "nineteen seventy, steel barriers and catch fencing lined the corner.", 0.6),
    ("mem1", "e7", "Its beauty has a dark side. In nineteen eighty-five, Stefan Bellof lost his life here, during a "
                   "sportscar race. Tyre walls were added at the bottom of the hill.", 0.8),
    ("ech", "e8", "In nineteen ninety-three, Alex Zanardi crashed heavily here, and there was talk of a chicane.", 0.3),
    ("ech", "e9", "Ayrton Senna was against it. Without Eau Rouge, he said, there would be no reason to race.", 0.3),
    ("ech", "e10", "In nineteen ninety-four, a temporary chicane slowed the cars. A year later, the real corner was "
                   "back.", 0.6),
    ("eph", "e11", "Until two thousand, Eau Rouge was still part of a public road. Then Spa became a permanent "
                   "circuit.", 0.3),
    ("eph", "e12", "Cars grew faster, and many drivers could now take it flat out, in top gear.", 0.3),
    ("eph", "e13", "In twenty eleven, Mark Webber passed Fernando Alonso right through it, wheel to wheel.", 0.6),
    ("mem2", "e14", "In twenty nineteen, Formula Two driver Anthoine Hubert was killed at Raidillon.", 0.8),
    ("ecmp", "e15", "So in twenty twenty-two, the barriers were moved back, gravel traps were added, and a new "
                    "grandstand was built at the top of the hill.", 0.8),

    ("card:06:THE LEGENDS:sp_1989a", None, None, 2.2),
    ("leg", "l1", "Spa has crowned some of the greatest drivers in history.", 0.3),
    ("leg", "l2", "Juan Manuel Fangio won here three times in the fifties. Jim Clark, four.", 0.3),
    ("leg", "l3", "Ayrton Senna won five, including four in a row, from nineteen eighty-eight to nineteen "
                  "ninety-one.", 0.3),
    ("leg", "l4", "Michael Schumacher made his Formula One debut here in nineteen ninety-one. A year later, he won "
                  "his first Grand Prix here. He would win at Spa six times: still the record.", 0.3),
    ("leg", "l5", "In two thousand, Mika Häkkinen passed him at more than three hundred kilometres an hour, with a "
                  "backmarker in between. One of the greatest overtakes ever.", 0.3),
    ("leg", "l6", "Kimi Räikkönen won four times in six years. Lewis Hamilton matched Senna, with five wins. Max "
                  "Verstappen won three in a row.", 0.3),
    ("leg", "l7", "And in twenty twenty-six, Kimi Antonelli became the newest name on the list.", 0.8),

    ("card:07:CHAOS:sp_raidillon", None, None, 2.2),
    ("c98", "x1", "Spa makes its own weather. It can rain on one part of the track, and be dry on another.", 0.3),
    ("c98", "x2", "In nineteen ninety-eight, the race started in heavy rain. On the first lap, thirteen cars "
                  "crashed.", 0.3),
    ("c98", "x3", "Later, Michael Schumacher, leading, hit the back of David Coulthard's McLaren in the spray. "
                  "Furious, he stormed into the McLaren garage.", 0.3),
    ("c98", "x4", "Damon Hill won, with Ralf Schumacher second. A one-two, and Jordan's first ever victory.", 0.6),
    ("c21", "x5", "In twenty twenty-one, it rained all day. After more than three hours of waiting, the cars "
                  "completed a few laps behind the safety car, and the race was stopped.", 0.3),
    ("c21", "x6", "Max Verstappen was declared the winner. Half points. The shortest race in Formula One "
                  "history.", 0.3),
    ("t21", "x7", "And that season became one of the greatest title fights ever. Hamilton and Verstappen arrived "
                  "at the final race level on points.", 0.3),
    ("t21", "x8", "It was decided on the last lap in Abu Dhabi. Both men finished the year with half a point in "
                  "their totals: a souvenir from Spa.", 0.8),

    ("card:08:24 HOURS & BIKES:sp_24h2001", None, None, 2.2),
    ("end24", "y1", "Spa is not only Formula One. Its twenty-four hour race was born in nineteen twenty-four, just one "
                    "year after Le Mans.", 0.3),
    ("end24", "y2", "In twenty twenty-four, it celebrated its one hundredth anniversary.", 0.3),
    ("end24", "y3", "Motorcycles raced here too. The Belgian motorcycle Grand Prix was held at Spa until nineteen "
                    "ninety.", 0.3),
    ("end24", "y4", "And in twenty twenty-two, the bikes came back, with a twenty-four hour race of their own.", 0.8),

    ("card:09:SPA TODAY:sp_pouhon", None, None, 2.2),
    ("today", "t1", "Today, Spa is seven kilometres long, the longest track in Formula One.", 0.3),
    ("today", "t2", "The lap record belongs to Sergio Pérez: one minute, forty-four point seven, set in twenty "
                    "twenty-four.", 0.3),
    ("today", "t3", "Its Formula One deal runs to twenty thirty-one, in a new rotation: no race in twenty "
                    "twenty-eight, or in twenty thirty.", 0.3),
    ("today", "t4", "From a triangle of country roads to the most famous corner in the world. A hundred years on, "
                    "Spa is still Spa.", 0.8),

    ("end", "z9", "Which circuit should we tell next? Monza, the Nordschleife, Monaco? Tell us in the comments, and "
                  "subscribe for more Circuit Stories.", 0.3),
]

LEGENDS = [("SCHUMACHER", 6, "1992 · 95 · 96 · 97 · 2001 · 02", (230, 50, 40)),
           ("SENNA", 5, "1985 · 88 · 89 · 90 · 91", (250, 215, 60)),
           ("HAMILTON", 5, "2010 · 15 · 17 · 20 · 24", (40, 200, 180)),
           ("CLARK", 4, "1962 · 63 · 64 · 65", (90, 170, 90)),
           ("RÄIKKÖNEN", 4, "2004 · 05 · 07 · 09", (200, 205, 215)),
           ("FANGIO", 3, "1950 · 54 · 55", (220, 160, 100)),
           ("D. HILL", 3, "1993 · 94 · 98", (90, 150, 230)),
           ("VETTEL", 3, "2011 · 13 · 18", (150, 110, 220)),
           ("VERSTAPPEN", 3, "2021 · 22 · 23", (60, 90, 200))]


# ------------------------------------------------------------------ traseu pe teren
class Route:
    def __init__(self, terrain, lonlat):
        self.T = terrain
        pts = np.array([terrain.px(lo, la) for lo, la in lonlat], np.float64)
        d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
        self.pts, self.cum = pts, d

    def screen(self, P, Hm, fwd):
        T = self.T
        xi = np.clip(P[:, 0].astype(int), 0, T.W - 1)
        yi = np.clip(P[:, 1].astype(int), 0, T.H - 1)
        q = P + fwd[None, :] * (T.hpos[yi, xi] * T.k)[:, None]
        v = np.c_[q, np.ones(len(q))] @ np.linalg.inv(Hm).T
        out = v[:, :2] / v[:, 2:3]
        bad = (v[:, 2] <= 1e-6) | (np.abs(out) > 5000).any(1)
        out[bad] = np.nan
        return out

    def point(self, frac):
        s = self.cum[-1] * min(1.0, max(0.0, frac))
        i = min(max(1, int(np.searchsorted(self.cum, s))), len(self.cum) - 1)
        f = (s - self.cum[i - 1]) / max(1e-9, self.cum[i] - self.cum[i - 1])
        return self.pts[i - 1] + (self.pts[i] - self.pts[i - 1]) * f

    def draw(self, frame, Hm, fwd, frac=1.0, col=NEW_C, width=7, alpha=1.0, head=True):
        if frac <= 0 or alpha <= 0.02:
            return frame
        n = max(2, int(np.searchsorted(self.cum, self.cum[-1] * min(1.0, frac))) + 1)
        S = self.screen(self.pts[:n], Hm, fwd)
        line = np.zeros_like(frame)
        glow = np.zeros((H // 4, W // 4, 3), np.uint8)
        for a, b in zip(S[:-1], S[1:]):
            if np.isnan(a).any() or np.isnan(b).any():
                continue
            cv2.line(line, tuple(map(int, a)), tuple(map(int, b)), col, width, cv2.LINE_AA)
            cv2.line(glow, (int(a[0]) // 4, int(a[1]) // 4), (int(b[0]) // 4, int(b[1]) // 4), col, 3, cv2.LINE_AA)
        glow = cv2.resize(cv2.GaussianBlur(glow, (0, 0), 3), (W, H))
        add = cv2.add(line, glow)
        frame = cv2.addWeighted(frame, 1.0, add, alpha, 0) if alpha < 1 else cv2.add(frame, add)
        if head and frac < 1:
            hx, hy = self.screen(self.point(frac)[None], Hm, fwd)[0]
            if not np.isnan(hx):
                cv2.circle(frame, (int(hx), int(hy)), 13, (255, 255, 255), -1, cv2.LINE_AA)
        return frame


def marker(frame, T, Hm, fwd, lonlat, text, col=(255, 255, 255), side="right", a=1.0, cache={}):
    r = Route(T, [lonlat])
    x, y = r.screen(r.pts, Hm, fwd)[0]
    if np.isnan(x) or a <= 0.02:
        return
    cv2.circle(frame, (int(x), int(y)), 12, (255, 255, 255), -1, cv2.LINE_AA)
    cv2.circle(frame, (int(x), int(y)), 6, col, -1, cv2.LINE_AA)
    k = (text, col)
    if k not in cache:
        cache[k] = text_sprite(text, font("cond", 46), fill=col, stroke=4, stroke_fill=(10, 14, 10))[0]
    spr = cache[k]
    if side == "left":
        blit(frame, spr, x - spr.shape[1] + 4, y - spr.shape[0] / 2 - 10, a)
    elif side == "up":
        blit(frame, spr, x - spr.shape[1] / 2, y - spr.shape[0] - 4, a)
    else:
        blit(frame, spr, x - 4, y - spr.shape[0] / 2 - 10, a)


class Rain:
    """Ploaie: dâre oblice desenate la sfert de rezoluție, apoi mărite (ieftin)."""

    def __init__(self, n=420, seed=9):
        rng = np.random.default_rng(seed)
        self.p = np.c_[rng.uniform(0, W, n), rng.uniform(0, H, n), rng.uniform(0.4, 1.0, n)]

    def draw(self, frame, t, strength=1.0):
        lay = np.zeros((H // 2, W // 2), np.uint8)
        for x, y, z in self.p:
            yy = (y + t * 1900 * z) % (H + 80) - 40
            xx = (x - t * 420 * z) % W
            L = 26 * z
            cv2.line(lay, (int(xx / 2), int(yy / 2)), (int((xx - L * 0.22) / 2), int((yy + L) / 2)),
                     int(150 * z * strength), 1, cv2.LINE_AA)
        lay = cv2.resize(lay, (W, H))
        return cv2.add(frame, cv2.merge([lay, lay, lay]))


def panel(value, label, accent=ACC):
    return wv.counter_panel(value, label, accent=accent)


# ------------------------------------------------------------------ scene grafice


# ------------------------------------------------------------------ fotografii și scene noi
def pload(name, dim=0.9):
    """Fotografie la 125% din cadru (pentru ken burns), ușor întunecată."""
    p = PH / f"{name}.jpg"
    if not p.exists():
        return None
    im = Image.open(p).convert("RGB")
    s = max(W * 1.25 / im.width, H * 1.25 / im.height)
    im = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
    return cv2.convertScaleAbs(np.asarray(im), alpha=dim)


def darken(fr, k):
    return cv2.convertScaleAbs(fr, alpha=k)


def blur_dark(img, k=0.35):
    small = cv2.resize(img, (img.shape[1] // 6, img.shape[0] // 6))
    small = cv2.GaussianBlur(small, (0, 0), 3)
    return darken(cv2.resize(small, (W, H)), k)


def year_tag(fr, text, sub, a, x=90, y=80, col=GOLD):
    if a <= 0.02:
        return
    s1 = text_sprite(text, font("display", 120), fill=col, stroke=4, stroke_fill=(0, 0, 0))[0]
    blit(fr, s1, x + 30 * (1 - a), y, a)
    if sub:
        s2 = text_sprite(sub, font("cond", 44), fill=WHITE, stroke=3, stroke_fill=(0, 0, 0))[0]
        blit(fr, s2, x + 4 + 30 * (1 - a), y + s1.shape[0] - 34, a)


def slideshow(tt, items, fallback, dur_each=12.0):
    """items: [(t0, photo, tag, sub)] – fotografii în fade, fiecare cu eticheta ei. Întoarce (cadru, nume foto)."""
    cur = [it for it in items if it[0] <= tt] or items[:1]
    i = len(cur) - 1
    t0, ph, tag, sub = items[i]
    fr = wv.ken_burns(ph, tt - t0, dur_each, 1.02, 1.12, dx=-40 if i % 2 else 40) if ph is not None else fallback.copy()
    if i > 0 and tt - t0 < 0.6:
        p0 = items[i - 1]
        prev = wv.ken_burns(p0[1], tt - p0[0], dur_each, 1.02, 1.12, dx=40 if i % 2 else -40) \
            if p0[1] is not None else fallback.copy()
        fr = cv2.addWeighted(prev, 1 - ease((tt - t0) / 0.6), fr, ease((tt - t0) / 0.6), 0)
    if tag:
        year_tag(fr, tag, sub, ease((tt - t0 - 0.2) / 0.4))
    return fr, i


def intro_frame(t, dur, mist, logo_pts):
    """Intro cu atmosferă: ceață peste pădure, traseul se desenează, apare logo-ul seriei."""
    fr = wv.ken_burns(mist, t, dur + 2, 1.0, 1.08, dx=-30) if mist is not None else np.zeros((H, W, 3), np.uint8)
    fr = darken(fr, 0.55 * ease(t / 1.5))
    # ceață care curge
    fog = np.zeros((H // 8, W // 8), np.float32)
    rng = np.random.default_rng(3)
    for k in range(6):
        cx = (rng.uniform(0, W) + t * 25 * (k + 1)) % (W + 400) - 200
        cy = rng.uniform(H * 0.35, H * 0.9)
        cv2.ellipse(fog, (int(cx / 8), int(cy / 8)), (int(70 + 20 * k), 14), 0, 0, 360, 0.5, -1)
    fog = cv2.resize(cv2.GaussianBlur(fog, (0, 0), 6), (W, H))
    fr = cv2.add(fr, cv2.merge([cv2.convertScaleAbs(fog, alpha=60)] * 3))
    # traseul se desenează
    p = ease_io((t - 1.2) / 2.6)
    if p > 0:
        n = max(2, int(len(logo_pts) * p))
        lay = np.zeros_like(fr)
        cv2.polylines(lay, [logo_pts[:n].astype(np.int32)], False, NEW_C, 6, cv2.LINE_AA)
        glow = cv2.GaussianBlur(cv2.resize(lay, (W // 4, H // 4)), (0, 0), 4)
        fr = cv2.add(fr, cv2.add(lay, cv2.resize(glow, (W, H))))
        if n < len(logo_pts):
            x, y = logo_pts[n - 1]
            cv2.circle(fr, (int(x), int(y)), 10, WHITE, -1, cv2.LINE_AA)
    a = ease((t - 3.6) / 0.6) * (1 - ease((t - dur + 0.6) / 0.6))
    if a > 0:
        s1 = text_sprite("C I R C U I T   S T O R I E S", font("display", 96), fill=WHITE, tracking=4)[0]
        s2 = text_sprite("EPISODE 01", font("cond", 48), fill=NEW_C)[0]
        center_blit(fr, s1, W / 2, H * 0.72, a)
        center_blit(fr, s2, W / 2, H * 0.72 + 90, a * ease((t - 4.1) / 0.5))
    return darken(fr, 1 - ease((t - dur + 0.5) / 0.5)) if t > dur - 0.5 else fr


def memorial_frame(t, dur, lines):
    """Card de comemorare: negru, sobru, fără efecte."""
    fr = np.zeros((H, W, 3), np.uint8) + 8
    a = ease(t / 1.0) * (1 - ease((t - dur + 0.6) / 0.6))
    for i, (big, small) in enumerate(lines):
        s1 = text_sprite(big, font("display", 96), fill=(235, 235, 235))[0]
        s2 = text_sprite(small, font("cond", 40), fill=(170, 170, 170))[0]
        y = H * 0.40 + i * 190 - (len(lines) - 1) * 95
        center_blit(fr, s1, W / 2, y, a)
        center_blit(fr, s2, W / 2, y + 80, a)
    cv2.line(fr, (W // 2 - 60, int(H * 0.40) - 120 - (len(lines) - 1) * 95),
             (W // 2 + 60, int(H * 0.40) - 120 - (len(lines) - 1) * 95), (120, 120, 120), 2, cv2.LINE_AA)
    return darken(fr, a) if a < 1 else fr


def compare_frame(t, before, after, tl, tr, sl, sr):
    """Înainte / după, cu o cortină care alunecă."""
    a = wv.ken_burns(before, t, 14, 1.02, 1.08, dx=0) if before is not None else np.zeros((H, W, 3), np.uint8)
    b = wv.ken_burns(after, t, 14, 1.02, 1.08, dx=0) if after is not None else np.zeros((H, W, 3), np.uint8)
    x = int(W * (1 - 0.5 * ease_io((t - 0.8) / 1.6)))
    fr = a.copy()
    fr[:, x:] = b[:, x:]
    cv2.line(fr, (x, 0), (x, H), WHITE, 4, cv2.LINE_AA)
    year_tag(fr, tl, sl, ease(t / 0.4), x=70, y=70, col=OLD_C)
    year_tag(fr, tr, sr, ease((t - 1.6) / 0.4), x=W // 2 + 70, y=70, col=NEW_C)
    return fr


def legends_board(t, bg, cues, focus):
    fr = bg.copy()
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((140, 60), "MOST BELGIAN GP WINS", font=font("cond", 52), fill=GOLD + (255,))
    for i, (name, n, years, col) in enumerate(LEGENDS):
        p = ease((t - cues["start"] - i * 0.18) / 0.4)
        if p <= 0:
            continue
        y = 140 + i * 88
        hl = focus is None or name in focus
        al = int(255 * p * (1.0 if hl else 0.35))
        d.text((140 + 40 * (1 - p), y), name, font=font("display", 64), fill=(255, 255, 255, al))
        for k in range(n):
            q = ease((t - cues["start"] - i * 0.18 - 0.2 - k * 0.08) / 0.3)
            if q <= 0:
                continue
            x0 = 640 + k * 74
            d.rounded_rectangle([x0, y + 10, x0 + 62, y + 62], 10, fill=col + (int(al * q),))
        d.text((640 + 6 * 74 + 30, y + 6), str(n), font=font("display", 64), fill=col + (al,))
        d.text((640 + 6 * 74 + 100, y + 22), years, font=font("cond", 36), fill=(225, 220, 212, al))
    blit(fr, np.asarray(img), 0, 0)
    return fr


def title_fight(t, bg, cues):
    """2021: egalitate înainte de Abu Dhabi, apoi scorul final cu jumătățile de punct de la Spa."""
    fr = bg.copy()
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((140, 80), "2021 · THE TITLE FIGHT", font=font("cond", 56), fill=GOLD + (255,))
    fin = ease((t - cues["final"]) / 1.4)
    for i, (nm, v0, v1, col) in enumerate((("VERSTAPPEN", 369.5, 395.5, (60, 110, 230)),
                                           ("HAMILTON", 369.5, 387.5, (40, 200, 180)))):
        p = ease((t - cues["level"] - i * 0.2) / 0.5)
        if p <= 0:
            continue
        a = int(255 * p)
        x = 160 + i * 820
        d.rounded_rectangle([x, 200, x + 760, 640], 26, fill=(10, 12, 16, int(215 * p)), outline=col + (a,), width=4)
        d.text((x + 40, 230), nm, font=font("display", 80), fill=col + (a,))
        v = v0 + (v1 - v0) * fin
        whole = f"{int(v)}"
        d.text((x + 40, 340), whole, font=font("display", 200), fill=(255, 255, 255, a))
        wpx = d.textlength(whole, font=font("display", 200))
        half_col = GOLD if fin > 0.95 else (255, 255, 255)
        d.text((x + 50 + wpx, 340), ".5", font=font("display", 200), fill=half_col + (a,))
        lab = "BEFORE ABU DHABI" if fin < 0.05 else "FINAL STANDINGS" if fin > 0.95 else ""
        d.text((x + 44, 580), lab, font=font("cond", 40), fill=(210, 210, 210, a))
    if t > cues["half"]:
        q = ease((t - cues["half"]) / 0.5)
        d.rounded_rectangle([160, 700, 1760, 830], 24, fill=GOLD + (int(235 * q),))
        d.text((W / 2, 765), "THE HALF POINTS FROM SPA STAYED IN BOTH TOTALS", font=font("display", 64),
               fill=(20, 16, 8, int(255 * q)), anchor="mm")
    blit(fr, np.asarray(img), 0, 0)
    return fr


def chip_row(fr, items, t, x0=150, y0=760, w=300, col=GOLD):
    """Rând de „cipuri” (ani, cifre) care apar unul după altul. items: [(text, sub, t0)]."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i, (tx, sub, t0) in enumerate(items):
        q = ease((t - t0) / 0.35)
        if q <= 0:
            continue
        x = x0 + i * (w + 24)
        d.rounded_rectangle([x, y0, x + w, y0 + 150], 18, fill=(10, 12, 14, int(215 * q)), outline=col + (int(255 * q),),
                            width=3)
        d.text((x + w / 2, y0 + 62), tx, font=font("display", 76), fill=col + (int(255 * q),), anchor="mm")
        d.text((x + w / 2, y0 + 122), sub, font=font("cond", 32), fill=(230, 230, 230, int(255 * q)), anchor="mm")
    blit(fr, np.asarray(img), 0, 0)


def today_frame(t, base, cues, photo):
    fr = wv.ken_burns(photo, t - cues["start"], 40, 1.0, 1.06) if photo is not None else base.copy()
    fr = (fr.astype(np.float32) * 0.32).astype(np.uint8)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((150, 100), "SPA TODAY", font=font("cond", 56), fill=NEW_C + (255,))
    cards = [("7.004 KM", "LONGEST TRACK IN F1", cues["len"]), ("1:44.701", "LAP RECORD · PÉREZ · 2024", cues["rec"])]
    for i, (big, lab, tc) in enumerate(cards):
        p = ease((t - tc) / 0.45)
        if p <= 0:
            continue
        a = int(255 * p)
        x = 150 + i * 830
        d.rounded_rectangle([x, 190, x + 780, 420], 22, fill=(12, 12, 14, int(210 * p)), outline=NEW_C + (a,), width=3)
        d.text((x + 40, 210), big, font=font("display", 120), fill=NEW_C + (a,))
        d.text((x + 44, 352), lab, font=font("cond", 40), fill=(232, 228, 222, a))
    if t > cues["rot"]:
        p = ease((t - cues["rot"]) / 0.4)
        a = int(255 * p)
        d.text((150, 470), "F1 AT SPA", font=font("cond", 46), fill=(220, 220, 225, a))
        years = [("2026", True), ("2027", True), ("2028", False), ("2029", True), ("2030", False), ("2031", True)]
        for i, (yr, on) in enumerate(years):
            q = ease((t - cues["rot"] - i * 0.15) / 0.35)
            if q <= 0:
                continue
            x = 150 + i * 270
            col = (70, 200, 110) if on else (90, 90, 96)
            d.rounded_rectangle([x, 530, x + 240, 680], 18, fill=col + (int(230 * q),))
            d.text((x + 120, 580), yr, font=font("display", 70), fill=(255, 255, 255, int(255 * q)), anchor="mm")
            d.text((x + 120, 645), "RACE" if on else "NO RACE", font=font("cond", 32), fill=(255, 255, 255, int(255 * q)),
                   anchor="mm")
    if t > cues["moto"]:
        p = ease((t - cues["moto"]) / 0.4)
        a = int(255 * p)
        d.rounded_rectangle([150, 740, 1770, 900], 22, fill=(12, 12, 14, int(210 * p)))
        d.text((190, 760), "MOTORCYCLE GP AT SPA", font=font("display", 70), fill=(255, 255, 255, a))
        d.text((194, 845), "BELGIAN MOTORCYCLE GRAND PRIX · UNTIL 1990", font=font("cond", 40), fill=(220, 216, 210, a))
    blit(fr, np.asarray(img), 0, 0)
    return fr


def profile_panel(T, route, t, tc, marks):
    """Profilul de altitudine al turului actual, din datele de relief."""
    p = ease((t - tc) / 1.6)
    if p <= 0:
        return None
    sel = route.cum <= route.cum[-1] * 0.32                  # La Source -> Les Combes
    h = np.array([T.height_at(q) for q in route.pts[sel]])
    h = cv2.GaussianBlur(h.reshape(1, -1).astype(np.float32), (0, 0), 4).ravel()
    im = Image.new("RGBA", (900, 330), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, 900, 330], 22, fill=(10, 12, 10, 190))
    d.text((30, 18), "ELEVATION · LA SOURCE TO LES COMBES", font=font("cond", 38), fill=NEW_C + (255,))
    d.text((870, 26), "TERRAIN DATA · APPROX.", font=font("cond", 26), fill=(170, 170, 170, 255), anchor="ra")
    lo, hi = h.min(), h.max()
    n = int(len(h) * p)
    xs = np.linspace(30, 870, len(h))
    ys = 300 - (h - lo) / (hi - lo + 1e-6) * 210
    poly = [(30, 300)] + list(zip(xs[:n], ys[:n])) + [(xs[max(0, n - 1)], 300)]
    if n > 2:
        d.polygon(poly, fill=NEW_C + (90,))
        d.line(list(zip(xs[:n], ys[:n])), fill=NEW_C + (255,), width=4)
    for j, (frac, lab) in enumerate(marks):
        i = int(frac / 0.32 * (len(h) - 1))
        if 0 <= i < n:
            d.ellipse([xs[i] - 8, ys[i] - 8, xs[i] + 8, ys[i] + 8], fill=(255, 255, 255, 255))
            anc = "ls" if j == 0 else "rs" if j == len(marks) - 1 else "ms"
            dy = 16 + (34 if j == 2 else 0)                     # Raidillon puțin mai sus, să nu se suprapună
            if j == 2:
                d.line([xs[i], ys[i] - 8, xs[i], ys[i] - dy + 6], fill=(255, 255, 255, 200), width=2)
            d.text((xs[i], ys[i] - dy), lab, font=font("cond", 30), fill=(255, 255, 255, 255), anchor=anc)
    return np.asarray(im)


# ------------------------------------------------------------------ montaj
def make(out_path, preview_path=None, stills=None, seed=31):
    from .longform import _speak
    from .spa_map import layouts, spa_terrain
    wv.VIG = wv._vignette()
    grain = [g // 2 for g in wv._grain()]
    tmp = Path(tempfile.mkdtemp())

    t = 0.8
    seg, clips, scenes = {}, [], []
    cur = None
    for scene, key, text, gap in SCRIPT:
        if cur is None or cur[0] != scene:
            if cur:
                cur[2] = t
            cur = [scene, t, None]
            scenes.append(cur)
        if key:
            wav = tmp / f"{key}.wav"
            dur = _speak(text, wav, VOICE)
            if not dur:
                raise RuntimeError("vocea nu e disponibilă")
            if scene != "open" and not scenes[-1][1] < t - 0.01:
                t += 0.5
            seg[key] = (t, dur, text)
            clips.append((t, wav))
            t += dur + gap
        else:
            t += gap
    cur[2] = max(t + 6.0, seg["z9"][0] + 15.0)
    total = cur[2]
    subs = wv.subtitle_cues(seg)

    def at(key, word=None, frac=0.0):
        s0, d0, tx = seg[key]
        if word:
            i = tx.lower().find(word.lower())
            return s0 + d0 * max(0, i) / len(tx)
        return s0 + d0 * frac

    def span(name):
        for sc in scenes:
            if sc[0] == name:
                return sc[1], sc[2]

    T = spa_terrain()
    old_ll, new_ll, corners = layouts()
    OLD, NEW = Route(T, old_ll), Route(T, new_ll)
    P = {"FRANCORCHAMPS": (5.9528, 50.4532), "BURNENVILLE": (5.9977, 50.4265), "MALMEDY CORNER": (5.9915, 50.4165),
         "MASTA KINK": (5.9692, 50.4099), "STAVELOT": (5.9477, 50.4035), "LA SOURCE": tuple(corners["La Source"]),
         "EAU ROUGE": tuple(corners["Eau Rouge"]), "RAIDILLON": tuple(corners["Raidillon"]),
         "LES COMBES": tuple(corners["Les Combes"]), "BLANCHIMONT": tuple(corners["Blanchimont"]),
         "KEMMEL": tuple(corners["Kemmel"])}
    dust = Dust()
    rain = Rain()
    base = np.zeros((H, W, 3), np.uint8)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    g = np.exp(-(((xx - W * 0.75) / 900) ** 2 + ((yy - H * 0.2) / 600) ** 2))
    base[:] = np.clip(12 + g[..., None] * np.array((60, 140, 80)) * 0.22, 0, 255).astype(np.uint8)
    for k in range(-H, W, 70):
        cv2.line(base, (k, H), (k + int(H * 0.6), 0), (18, 22, 18), 2)
    names = {sc[0].split(":")[3] for sc in scenes if sc[0].startswith("card:")}
    names |= {"sp_mist", "sp_valley05", "sp_clouds", "sp_er2007", "sp_1925", "sp_1930", "sp_1931", "sp_1939",
              "sp_redwater", "sp_er1997", "sp_er1999", "sp_er2021", "sp_er2022", "sp_1989a", "sp_1989b", "sp_1989c",
              "sp_24h2001", "sp_today", "sp_bikes", "sp_stand", "sp_fog"}
    photos = {nm: pload(nm, 0.9) for nm in names}
    bg_leg = blur_dark(photos["sp_1989b"], 0.3) if photos.get("sp_1989b") is not None else base
    bg_fight = blur_dark(photos["sp_1989c"], 0.28) if photos.get("sp_1989c") is not None else base
    bg_er = blur_dark(photos["sp_er1997"], 0.35) if photos.get("sp_er1997") is not None else base
    lo = np.array(new_ll, np.float64)
    xy = np.c_[lo[:, 0] * math.cos(math.radians(50.44)), -lo[:, 1]]
    xy -= xy.min(0)
    sc_ = min(640 / xy[:, 0].max(), 430 / xy[:, 1].max())
    logo_pts = xy * sc_ + np.array([W / 2 - xy[:, 0].max() * sc_ / 2, H * 0.36 - xy[:, 1].max() * sc_ / 2])
    credits = {}
    try:
        credits = {k: v for k, v in json.load(open(PH / "credits.json")).items() if k in photos}
    except Exception:
        pass
    credit_spr = {nm: text_sprite(f"PHOTO: {c['author'][:40].upper()} / {c['license']}", font("cond", 24),
                                  fill=(190, 186, 180))[0] for nm, c in credits.items()}
    osm_spr = text_sprite("MAP DATA © OPENSTREETMAP CONTRIBUTORS · RELIEF: AWS TERRAIN TILES", font("cond", 22),
                          fill=(190, 190, 190))[0]
    S = {
        "15": text_sprite("15 KM", font("display", 220), fill=OLD_C, tracking=6)[0],
        "roads": text_sprite("OF PUBLIC ROADS", font("cond", 64))[0],
        "flat": text_sprite("FLAT OUT", font("display", 200), tracking=6)[0],
        "t1": text_sprite("SPA-FRANCORCHAMPS", font("display", 190), tracking=4)[0],
        "t2": text_sprite("C I R C U I T   S T O R I E S", font("cond", 64), fill=NEW_C)[0],
        "next": text_sprite("WHICH CIRCUIT NEXT?", font("display", 120))[0],
        "opts": text_sprite("MONZA · NORDSCHLEIFE · MONACO", font("cond", 60), fill=NEW_C)[0],
        "sub": text_sprite("SUBSCRIBE FOR MORE CIRCUIT STORIES", font("cond", 46), fill=(220, 220, 225))[0],
    }
    brand = text_sprite(config.HANDLE.upper(), font("cond", 30), fill=(230, 230, 235))[0]

    # camere
    C_WIDE = T.px(5.972, 50.428)

    def cam_old(p):                                     # zbor de-a lungul traseului vechi
        q = OLD.point(p)
        return q, 900, 0.55, 0.05 * math.sin(p * 6)

    T_intro, T_hook = span("intro")
    sfx = [(1.8, "riser"), (3.6, "impact"), (at("o1"), "whoosh"), (at("o2", "flat"), "impact")]
    T_title, _ = span("title")
    sfx += [(T_title - 0.25, "whoosh"), (T_title, "impact")]
    for sc in scenes:
        if sc[0].startswith("card:"):
            sfx += [(sc[1] - 0.25, "whoosh"), (sc[1] + 0.05, "impact")]
    sfx += [(at("s2", "trapped"), "impact"), (at("l4", "six times"), "impact"), (at("x2", "thirteen"), "impact"),
            (at("n3", "reborn"), "impact"), (at("e3", "thirty-nine"), "impact"), (at("x8", "half a point"), "impact")]

    vid = tmp / "v.mp4"
    proc = None
    if not stills:
        proc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                                 "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                                 "-crf", "21", "-pix_fmt", "yuv420p", str(vid)], stdin=subprocess.PIPE)
    frames = [int(x * FPS) for x in stills] if stills else range(int(total * FPS))
    if os.environ.get("EP_FAST"):
        frames = range(0, int(total * FPS), 40)
    chapters = [(sc[1], sc[0].split(":")[2].title()) for sc in scenes if sc[0].startswith("card:")]
    for fi in frames:
        tt = fi / FPS
        sc = next((s for s in scenes if s[1] <= tt < s[2]), scenes[-1])
        name, s0, s1 = sc
        lt = tt - s0
        credit, osm = None, False
        if name == "open":                                    # zbor jos peste Ardeni, pe traseul vechi
            p = lt / (s1 - s0)
            cam = cam_old(0.35 + 0.25 * ease_io(p))
            cam = (cam[0], 650 + 250 * p, 0.62, -0.3 + 0.3 * p)
            Hm, fwd = T.camera_at(*cam)
            fr = T.render(Hm, fwd).astype(np.float32) * (0.75 * ease(lt / 1.2))
            fr = np.clip(fr * np.array((0.9, 0.95, 1.0)), 0, 255).astype(np.uint8)
            fr = OLD.draw(fr, Hm, fwd, 1.0, OLD_C, 6, 0.7 * ease(lt / 1.5), head=False)
            dust.draw(fr, tt, 0.6)
            osm = True
            if tt > seg["o1"][0]:
                if tt < seg["o2"][0]:
                    slam(fr, S["15"], W / 2, H / 2 - 70, tt - seg["o1"][0], seg["o2"][0] - seg["o1"][0])
                    if tt > at("o1", "public"):
                        center_blit(fr, S["roads"], W / 2, H / 2 + 110, ease((tt - at("o1", "public")) / 0.4) *
                                    (1 - ease((tt - seg["o2"][0] + 0.3) / 0.3)))
                elif tt < seg["o3"][0]:
                    slam(fr, S["flat"], W / 2, H / 2, tt - seg["o2"][0], seg["o3"][0] - seg["o2"][0])
        elif name == "title":
            p = lt / (s1 - s0)
            Hm, fwd = T.camera_at(C_WIDE, 1650 - 150 * p, 0.35, 0.0)
            fr = (T.render(Hm, fwd).astype(np.float32) * 0.5).astype(np.uint8)
            fr = OLD.draw(fr, Hm, fwd, 1.0, OLD_C, 5, 0.5, head=False)
            fr = NEW.draw(fr, Hm, fwd, 1.0, NEW_C, 5, 0.8, head=False)
            slam(fr, S["t1"], W / 2, H / 2 - 50, lt, s1 - s0)
            if lt > 0.4:
                center_blit(fr, S["t2"], W / 2, H / 2 + 110, ease((lt - 0.4) / 0.4) * (1 - ease((tt - s1 + 0.4) / 0.4)))
            if lt < 0.12:
                fr = cv2.addWeighted(fr, 0.4, np.full_like(fr, 255), 0.6, 0)
        elif name == "menu":
            fr = base.copy()
            items = CHAPTERS
            img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            d.text((150, 110), "IN THIS EPISODE", font=font("cond", 56), fill=NEW_C + (255,))
            st0 = seg["i1"][0] + 0.6
            stp = (seg["i1"][1] - 0.8) / len(items)
            for i, it in enumerate(items):
                q = ease((tt - st0 - i * stp) / 0.35)
                if q > 0:
                    x = 150 + (i // 5) * 830 + 50 * (1 - q)
                    y = 210 + (i % 5) * 136
                    d.text((x, y), f"{i + 1:02d}", font=font("display", 90), fill=NEW_C + (int(255 * q),))
                    d.text((x + 150, y + 6), it, font=font("display", 90), fill=(255, 255, 255, int(255 * q)))
            blit(fr, np.asarray(img), 0, 0)
        elif name.startswith("card:"):
            _, num, title, ph = name.split(":")
            fr = card_frame(lt, s1 - s0, num, title, photos.get(ph), dust, base)
            credit = ph
        elif name == "birth":                                  # triunghiul se desenează pe relief
            p = ease_io((tt - seg["b1"][0]) / max(1.0, seg["b1"][1] + 1.0))
            Hm, fwd = T.camera_at(C_WIDE + np.array([0, 60]), 1500, 0.42, 0.0)
            fr = T.render(Hm, fwd)
            fr = OLD.draw(fr, Hm, fwd, p, OLD_C, 7)
            osm = True
            for nm, side, w_ in (("FRANCORCHAMPS", "left", "francorchamps"), ("MALMEDY CORNER", "right", "malmedy"),
                                 ("STAVELOT", "left", "stavelot")):
                tc = at("b1", w_)
                marker(fr, T, Hm, fwd, P[nm], nm.split()[0], (255, 255, 255), side, ease((tt - tc) / 0.4))
            if tt > at("b2", "almost"):
                q = ease((tt - at("b2", "almost")) / 1.4)
                blit(fr, panel(f"{14.98 * q:.2f} KM", "ORIGINAL LAYOUT · 1921", OLD_C), 60, 440,
                     ease((tt - at("b2", "almost")) / 0.3))
        elif name == "old":                                    # cameră care urmează traseul vechi spre Masta
            # pornim de la Les Combes (~22% din tur) până după Masta (~62%)
            p = 0.2 + 0.45 * ease_io((tt - s0) / max(1.0, s1 - s0 - 0.6))
            c, sp, tl, rt = cam_old(p)
            Hm, fwd = T.camera_at(c, 820, 0.6, 0.35)
            fr = T.render(Hm, fwd)
            fr = OLD.draw(fr, Hm, fwd, p, OLD_C, 8)
            osm = True
            for nm, w_, side in (("BURNENVILLE", ("c1", "burnenville"), "right"),
                                 ("MALMEDY CORNER", ("c1", "malmedy"), "right"), ("MASTA KINK", ("c1", "masta"), "left")):
                marker(fr, T, Hm, fwd, P[nm], nm, (255, 255, 255) if nm != "MASTA KINK" else RED, side,
                       ease((tt - at(*w_)) / 0.4))
            if tt > at("c2", "three hundred"):
                q = ease((tt - at("c2", "three hundred")) / 1.2)
                blit(fr, panel(f"~{int(300 * q)} KM/H", "INTO THE MASTA KINK", RED), 60, 120,
                     ease((tt - at("c2", "three hundred")) / 0.3))
        elif name == "s66":                                    # ploaie la Masta
            Hm, fwd = T.camera_at(T.px(5.9692, 50.4099), 560 + 30 * lt, 0.62, 0.3 + 0.01 * lt)
            fr = T.render(Hm, fwd).astype(np.float32) * np.array((0.45, 0.5, 0.62))
            fr = np.clip(fr, 0, 255).astype(np.uint8)
            fr = OLD.draw(fr, Hm, fwd, 1.0, OLD_C, 7, 0.7, head=False)
            fr = rain.draw(fr, tt, 1.0)
            marker(fr, T, Hm, fwd, P["MASTA KINK"], "MASTA KINK", RED, "left", 1.0)
            osm = True
            if tt > at("s1", "sixteen"):
                q = ease((tt - at("s1", "sixteen")) / 0.4)
                blit(fr, panel("16 → 6", "CARS COMPLETED LAP 1", OLD_C), 60, 120, q)
            if tt > at("s2", "twenty-five"):
                q = ease((tt - at("s2", "twenty-five")) / 1.2)
                blit(fr, panel(f"{int(25 * q)} MIN", "STEWART TRAPPED IN THE CAR", RED), 60, 380,
                     ease((tt - at("s2", "twenty-five")) / 0.3))
            if tt > at("s3", "campaign"):
                q = ease((tt - at("s3", "campaign")) / 0.4)
                spr = text_sprite("THE START OF THE F1 SAFETY CAMPAIGN", font("cond", 56), fill=(255, 255, 255))[0]
                center_blit(fr, spr, W / 2, H - 190, q)
        elif name == "new":                                    # vechiul se stinge, noul se desenează
            z = ease_io((tt - at("n2", "cut")) / 3.0)
            cnew = NEW.pts.mean(0)
            Hm, fwd = T.camera_at((C_WIDE + np.array([0, 40])) * (1 - z) + cnew * z, 1450 - 800 * z, 0.42 + 0.12 * z, 0.0)
            fr = T.render(Hm, fwd)
            fade_old = 1 - 0.75 * ease((tt - at("n2", "cut")) / 1.5)
            fr = OLD.draw(fr, Hm, fwd, 1.0, OLD_C if tt < at("n2", "cut") else (120, 140, 160), 6, fade_old, head=False)
            pn = ease_io((tt - at("n2", "cut")) / 2.5)
            fr = NEW.draw(fr, Hm, fwd, pn, NEW_C, 8)
            osm = True
            if tt > at("n1", "nineteen seventy"):
                blit(fr, panel("1970", "LAST GP ON THE OLD TRACK", OLD_C), 60, 120, ease((tt - at("n1", "nineteen seventy")) / 0.3))
            if tt > at("n2", "cut"):
                q = ease((tt - at("n2", "cut")) / 1.4)
                blit(fr, panel(f"{14.1 - (14.1 - 6.947) * q:.3f} KM", "1979 · THE NEW LAYOUT", NEW_C), 60, 380,
                     ease((tt - at("n2", "cut")) / 0.3))
            if tt > at("n3", "nineteen eighty"):
                blit(fr, panel("1983", "F1 RETURNS TO SPA", NEW_C), 60, 640, ease((tt - at("n3", "nineteen eighty")) / 0.3))
        elif name == "eau":                                    # zoom pe Eau Rouge + profil
            if True:
                lt2 = tt - s0
                c = (T.px(*P["EAU ROUGE"]) + T.px(*P["RAIDILLON"])) / 2
                Hm, fwd = T.camera_at(c, 520 - 140 * ease_io(lt2 / 10), 0.6, 0.45 + 0.02 * lt2)
                fr = T.render(Hm, fwd)
                fr = NEW.draw(fr, Hm, fwd, 1.0, NEW_C, 9, 1.0, head=False)
                osm = True
                marker(fr, T, Hm, fwd, P["EAU ROUGE"], "EAU ROUGE", NEW_C, "left", ease(lt2 / 0.4))
                marker(fr, T, Hm, fwd, P["RAIDILLON"], "RAIDILLON", (255, 255, 255), "right",
                       ease((tt - at("e4", "climb")) / 0.4))
                fe = NEW.cum[np.argmin(np.linalg.norm(NEW.pts - T.px(*P["EAU ROUGE"]), axis=1))] / NEW.cum[-1]
                fr_ = NEW.cum[np.argmin(np.linalg.norm(NEW.pts - T.px(*P["RAIDILLON"]), axis=1))] / NEW.cum[-1]
                fs_ = NEW.cum[np.argmin(np.linalg.norm(NEW.pts - T.px(*P["LA SOURCE"]), axis=1))] / NEW.cum[-1]
                fc_ = NEW.cum[np.argmin(np.linalg.norm(NEW.pts - T.px(*P["LES COMBES"]), axis=1))] / NEW.cum[-1]
                prof = profile_panel(T, NEW, tt, s0 + 0.8, [(fs_, "LA SOURCE"), (fe, "EAU ROUGE"),
                                                                      (fr_, "RAIDILLON"), (fc_, "LES COMBES")])
                if prof is not None:
                    blit(fr, prof, W - prof.shape[1] - 50, 70)
        elif name == "intro":
            fr = intro_frame(lt, s1 - s0, photos.get("sp_mist"), logo_pts)
            credit = "sp_mist" if lt > 1.5 else None
        elif name == "hook":
            fr, i = slideshow(tt, [(s0, photos.get("sp_valley05"), None, None),
                                   (seg["h2"][0], photos.get("sp_clouds"), None, None),
                                   (at("h2", "for many"), photos.get("sp_er2007"), None, None)], base)
            credit = ["sp_valley05", "sp_clouds", "sp_er2007"][i]
        elif name == "bw":                                     # fotografii de epocă
            fr, i = slideshow(tt, [(s0, photos.get("sp_1925"), "1925", "THE START OF THE FIRST GRAND PRIX"),
                                   (seg["b4"][0], photos.get("sp_1931"), "1931", "THE START, ON PUBLIC ROADS"),
                                   (at("b4", "everyday"), photos.get("sp_1930"), "1930", "BELGIAN GRAND PRIX")], base)
            credit = ["sp_1925", "sp_1931", "sp_1930"][i]
            chip_row(fr, [("1924", "FIRST 24 HOURS", at("b3", "twenty-four hour")),
                          ("1925", "FIRST GRAND PRIX", at("b3", "grand prix")),
                          ("1950", "FIRST F1 SEASON", at("b5", "nineteen fifty"))], tt, x0=W - 3 * 324 - 60, y0=740)
        elif name == "clark":                                  # vechiul traseu, ud
            Hm, fwd = T.camera_at(C_WIDE + np.array([0, 60]), 1450, 0.45, -0.15 + 0.012 * lt)
            fr = T.render(Hm, fwd).astype(np.float32) * np.array((0.55, 0.6, 0.68))
            fr = np.clip(fr, 0, 255).astype(np.uint8)
            fr = OLD.draw(fr, Hm, fwd, 1.0, OLD_C, 6, 0.8, head=False)
            fr = rain.draw(fr, tt, 0.5)
            osm = True
            blit(fr, panel("1960", "A BLACK WEEKEND AT SPA", (170, 170, 175)), 60, 120, ease((tt - at("k1", "nineteen")) / 0.4))
            if tt > at("k2", "jim clark"):
                blit(fr, panel("J. CLARK", "HIS SECOND GRAND PRIX", OLD_C), 60, 380, ease((tt - at("k2", "jim clark")) / 0.4))
            chip_row(fr, [(str(y), "CLARK WINS", at("k3", "four years") + i * 0.35) for i, y in enumerate((1962, 1963, 1964, 1965))],
                     tt, x0=W - 4 * 260 - 60, y0=620, w=236, col=GOLD)
            if tt > at("k4", "almost"):
                q = ease((tt - at("k4", "almost")) / 1.2)
                blit(fr, panel(f"~{4.6 * q + 0.4:.0f} MIN", "1963 · WINNING MARGIN, IN THE RAIN", GOLD), W - 760 - 60, 120,
                     ease((tt - at("k4", "almost")) / 0.3))
        elif name == "red":
            ph = photos.get("sp_redwater")
            fr = wv.ken_burns(ph, lt, s1 - s0 + 1, 1.02, 1.14) if ph is not None else base.copy()
            spr = text_sprite("EAU ROUGE = RED WATER", font("display", 120), fill=(255, 120, 90), stroke=5,
                              stroke_fill=(0, 0, 0))[0]
            center_blit(fr, spr, W / 2, H / 2 - 60, ease((tt - at("e1", "red water")) / 0.4))
            credit = "sp_redwater"
        elif name == "e39":
            if tt < seg["e3"][0]:                              # înainte de 1939: stânga, apoi acul de păr
                c = (T.px(*P["EAU ROUGE"]) + T.px(*P["RAIDILLON"])) / 2
                Hm, fwd = T.camera_at(c, 900, 0.55, 0.3 + 0.01 * lt)
                fr = darken(T.render(Hm, fwd), 0.8)
                fr = NEW.draw(fr, Hm, fwd, 1.0, NEW_C, 6, 0.6, head=False)
                marker(fr, T, Hm, fwd, P["EAU ROUGE"], "EAU ROUGE", NEW_C, "left", ease(lt / 0.4))
                osm = True
                blit(fr, panel("BEFORE 1939", "LEFT, THEN UP TO A SLOW HAIRPIN", OLD_C), 60, 120,
                     ease((tt - at("e2", "slow")) / 0.4))
            else:
                ph = photos.get("sp_1939")
                fr = wv.ken_burns(ph, tt - seg["e3"][0], 10, 1.02, 1.12) if ph is not None else base.copy()
                year_tag(fr, "1939", "RAIDILLON IS BUILT · BELGIAN GP START THAT YEAR",
                         ease((tt - at("e3", "thirty-nine")) / 0.4))
                credit = "sp_1939"
        elif name == "etl":                                    # cronologia barierelor
            fr = bg_er.copy()
            chip_row(fr, [("1920s", "NO BARRIERS", at("e6", "no barriers")),
                          ("1950s", "A LOW GUARDRAIL", at("e6", "low guardrail")),
                          ("1970", "STEEL + CATCH FENCING", at("e6", "steel"))], tt, x0=150, y0=380, w=520, col=OLD_C)
            spr = text_sprite("EAU ROUGE · SAFETY THROUGH THE YEARS", font("cond", 56), fill=GOLD)[0]
            blit(fr, spr, 150, 220, ease(lt / 0.4))
        elif name in ("mem1", "mem2"):
            lines = [("1985", "STEFAN BELLOF · 1000 KM OF SPA")] if name == "mem1" else \
                [("2019", "ANTHOINE HUBERT · FORMULA 2")]
            fr = memorial_frame(lt, s1 - s0, lines)
        elif name == "ech":
            fr = bg_er.copy()
            chip_row(fr, [("1993", "ZANARDI CRASHES", at("e8", "zanardi")),
                          ("1994", "TEMPORARY CHICANE", at("e10", "chicane")),
                          ("1995", "EAU ROUGE IS BACK", at("e10", "a year later"))], tt, x0=150, y0=380, w=520, col=NEW_C)
            if tt > seg["e9"][0]:
                spr = text_sprite("SENNA: NO CHICANE AT EAU ROUGE", font("display", 84), fill=WHITE)[0]
                blit(fr, spr, 150, 200, ease((tt - seg["e9"][0]) / 0.4) * (1 - ease((tt - seg["e10"][0]) / 0.4)))
        elif name == "eph":
            fr, i = slideshow(tt, [(s0, photos.get("sp_er1997"), "1997", "STILL A PUBLIC ROAD"),
                                   (at("e11", "then spa"), photos.get("sp_er1999"), "1999", "THE WALL IS MOVED BACK"),
                                   (seg["e12"][0], photos.get("sp_er2007"), "2007", "FLAT OUT IN TOP GEAR")], base)
            credit = ["sp_er1997", "sp_er1999", "sp_er2007"][i]
            if tt > at("e13", "mark webber"):
                blit(fr, panel("2011", "WEBBER PASSES ALONSO, WHEEL TO WHEEL", NEW_C), 60, 640,
                     ease((tt - at("e13", "mark webber")) / 0.4))
        elif name == "ecmp":
            fr = compare_frame(lt, photos.get("sp_er2021"), photos.get("sp_er2022"), "2021", "2022",
                               "BEFORE THE WORKS", "GRAVEL · NEW GRANDSTAND")
            credit = "sp_er2022" if lt > 1.6 else "sp_er2021"
        elif name == "leg":
            if tt < seg["l2"][0]:
                focus = None
            elif tt < seg["l3"][0]:
                focus = {"FANGIO", "CLARK"}
            elif tt < seg["l4"][0]:
                focus = {"SENNA"}
            elif tt < seg["l6"][0]:
                focus = {"SCHUMACHER"}
            elif tt < seg["l7"][0]:
                focus = {"RÄIKKÖNEN", "HAMILTON", "VERSTAPPEN"}
            else:
                focus = None
            fr = legends_board(tt, bg_leg, {"start": s0 + 0.3}, focus)
            credit = "sp_1989b"
            if seg["l5"][0] <= tt < seg["l6"][0]:
                q = ease((tt - seg["l5"][0]) / 0.4) * (1 - ease((tt - seg["l6"][0] + 0.4) / 0.4))
                fr = darken(fr, 1 - 0.8 * q)
                box = fr[370:620, W // 2 - 390:W // 2 + 390]
                fr[370:620, W // 2 - 390:W // 2 + 390] = darken(box, 1 - 0.9 * q)
                blit(fr, panel("2000", "HÄKKINEN · SCHUMACHER · ZONTA · LES COMBES", OLD_C), W / 2 - 380, 380, q)
            if tt > seg["l7"][0]:
                q = ease((tt - seg["l7"][0]) / 0.4)
                fr = darken(fr, 1 - 0.8 * q)
                box = fr[370:620, W // 2 - 390:W // 2 + 390]
                fr[370:620, W // 2 - 390:W // 2 + 390] = darken(box, 1 - 0.9 * q)
                blit(fr, panel("2026", "KIMI ANTONELLI · THE NEWEST WINNER", GOLD), W / 2 - 380, 380, q)
        elif name == "c98":
            if tt < seg["x2"][0]:
                ph = photos.get("sp_clouds")
                fr = wv.ken_burns(ph, lt, 12, 1.0, 1.1) if ph is not None else base.copy()
                credit = "sp_clouds"
            else:
                l2 = tt - seg["x2"][0]
                Hm, fwd = T.camera_at(T.px(*P["LA SOURCE"]), 700 - 120 * ease_io(l2 / 12), 0.58, 2.4 + 0.01 * l2)
                fr = T.render(Hm, fwd).astype(np.float32) * np.array((0.5, 0.55, 0.62))
                fr = np.clip(fr, 0, 255).astype(np.uint8)
                fr = NEW.draw(fr, Hm, fwd, 1.0, NEW_C, 7, 0.8, head=False)
                fr = rain.draw(fr, tt, 1.1)
                marker(fr, T, Hm, fwd, P["LA SOURCE"], "LA SOURCE", WHITE, "right", ease(l2 / 0.4))
                osm = True
                blit(fr, panel("13 CARS", "1998 · FIRST-LAP PILE-UP", OLD_C), 60, 120, ease((tt - at("x2", "thirteen")) / 0.3))
                if tt > seg["x3"][0]:
                    blit(fr, panel("IN THE SPRAY", "SCHUMACHER HITS COULTHARD", RED), 60, 380, ease((tt - seg["x3"][0]) / 0.3))
                if tt > seg["x4"][0]:
                    blit(fr, panel("JORDAN 1-2", "HILL WINS · FIRST EVER VICTORY", GOLD), 60, 640, ease((tt - seg["x4"][0]) / 0.3))
        elif name == "c21":
            Hm, fwd = T.camera_at(NEW.pts.mean(0), 1100 + 8 * lt, 0.5, 0.2 + 0.004 * lt)
            fr = T.render(Hm, fwd).astype(np.float32) * np.array((0.42, 0.46, 0.55))
            fr = np.clip(fr, 0, 255).astype(np.uint8)
            fr = NEW.draw(fr, Hm, fwd, 1.0, NEW_C, 7, 0.7, head=False)
            fr = rain.draw(fr, tt, 1.3)
            osm = True
            blit(fr, panel("3+ HOURS", "2021 · WAITING FOR THE RAIN TO STOP", OLD_C), 60, 120, ease((tt - at("x5", "three hours")) / 0.3))
            if tt > at("x6", "half points"):
                blit(fr, panel("HALF POINTS", "12.5 FOR THE WINNER", GOLD), 60, 380, ease((tt - at("x6", "half points")) / 0.3))
            if tt > at("x6", "shortest"):
                blit(fr, panel("1 LAP", "THE SHORTEST RACE IN F1 HISTORY", RED), 60, 640, ease((tt - at("x6", "shortest")) / 0.3))
        elif name == "t21":
            fr = title_fight(tt, bg_fight, {"level": s0 + 0.3, "final": at("x8", "decided"), "half": at("x8", "half a point")})
            credit = "sp_1989c"
        elif name == "end24":
            fr, i = slideshow(tt, [(s0, photos.get("sp_24h2001"), "24 HOURS", "BORN IN 1924, ONE YEAR AFTER LE MANS"),
                                   (seg["y2"][0], photos.get("sp_today"), "100 YEARS", "1924 – 2024"),
                                   (seg["y3"][0], photos.get("sp_bikes"), "1973", "125CC RIDERS AT SPA"),
                                   (seg["y4"][0], photos.get("sp_er2022"), "2022", "A RENEWED SPA · THE BIKES RETURN")], base)
            credit = ["sp_24h2001", "sp_today", "sp_bikes", "sp_er2022"][i]
        elif name == "today":
            fr = today_frame(tt, base, {"start": s0, "len": at("t1", "seven"), "rec": at("t2", "lap record"),
                                        "rot": at("t3", "rotation"), "moto": 1e9}, photos.get("sp_stand"))
            credit = "sp_stand"
        else:                                                  # final de 15 s, text sus-stânga
            Hm, fwd = T.camera_at(C_WIDE + np.array([-420, 80]), 1300 + 20 * lt, 0.45, 0.01 * lt)
            fr = (T.render(Hm, fwd).astype(np.float32) * 0.45).astype(np.uint8)
            fr = NEW.draw(fr, Hm, fwd, 1.0, NEW_C, 5, 0.7, head=False)
            blit(fr, S["next"], 100, 80, ease(lt / 0.4))
            if lt > 1.0:
                blit(fr, S["opts"], 104, 240, ease((lt - 1.0) / 0.4))
            if lt > 1.8:
                blit(fr, S["sub"], 104, 330, ease((lt - 1.8) / 0.4))
            osm = True
        fade = ease(lt / 0.25) * (1 - ease((tt - s1 + 0.2) / 0.2))
        if name != "open" and fade < 1:
            fr = (fr.astype(np.float32) * fade).astype(np.uint8)
        if tt > total - 0.8:
            fr = (fr.astype(np.float32) * (1 - ease((tt - total + 0.8) / 0.8))).astype(np.uint8)
        if credit and credit in credit_spr:                    # creditele sus-dreapta, departe de subtitrări
            blit(fr, credit_spr[credit], W - credit_spr[credit].shape[1] - 30, 18, 0.8)
        elif osm:
            blit(fr, osm_spr, W - osm_spr.shape[1] - 30, 18, 0.75)
        wv.draw_subtitle(fr, subs, tt)
        if name not in ("open", "title", "end", "intro", "mem1", "mem2") and not name.startswith("card:"):
            blit(fr, brand, W - brand.shape[1] - 50, H - brand.shape[0] - 26, 0.75)
        fr = wv.grade(fr, grain, tt)
        if stills:
            cv2.imwrite(f"/tmp/spa_{tt:06.1f}.jpg", cv2.cvtColor(cv2.resize(fr, (960, 540)), cv2.COLOR_RGB2BGR))
            continue
        proc.stdin.write(fr.tobytes())
    info = {"duration": round(total, 1), "chapters": chapters, "scenes": [(s[0], round(s[1], 1)) for s in scenes],
            "seg": {k: (round(v[0], 2), round(v[1], 2)) for k, v in seg.items()}, "credits": credits}
    if stills:
        return info
    proc.stdin.close()
    proc.wait()

    nsm = int(total * SR)
    bed = music.generate("sunset_synth", total + 1, seed)[:nsm]
    bed = np.pad(bed, (0, max(0, nsm - len(bed))))
    gain = np.ones(nsm, np.float32) * 0.42
    gain[:int(T_title * SR)] = 0.2
    a66, b66 = span("s66")
    gain[int(a66 * SR):int(b66 * SR)] = 0.18
    gain[:int(T_hook * SR)] = 0.32
    for nm_ in ("mem1", "mem2"):
        a_, b_ = span(nm_)
        gain[int(a_ * SR):int(b_ * SR)] = 0.1
    k = int(0.3 * SR)
    gain = np.convolve(gain, np.ones(k) / k, "same")
    music_t = bed * gain
    voice = np.zeros(nsm, np.float32)
    for st, path in clips:
        v = audio.read_wav(path)
        a = int(st * SR)
        voice[a:a + len(v)] += v[:max(0, nsm - a)]
    voice = voice / max(1e-6, np.abs(voice).max()) * 0.95
    env = np.convolve(np.abs(voice), np.ones(int(0.25 * SR)) / int(0.25 * SR), "same")
    music_t *= 1 - 0.6 * np.clip(env * 12, 0, 1)
    fx = np.zeros(nsm, np.float32)
    bank = {"impact": wv.sfx_impact(), "whoosh": wv.sfx_whoosh(), "riser": wv.sfx_riser(), "tick": wv.sfx_tick()}
    for st, kind in sfx:
        s = bank[kind]
        a = int(st * SR)
        if 0 <= a < nsm:
            fx[a:a + len(s)] += s[:nsm - a] * (0.6 if kind == "tick" else 1.0)
    a, b = int(a66 * SR), int(b66 * SR)
    dr = wv.sfx_drone((b - a) / SR + 0.1)
    fx[a:b] += dr[:b - a] * 0.8
    mix = np.tanh((music_t + voice + fx * 0.7) * 1.05)
    wav = tmp / "mix.wav"
    audio.write_wav(wav, mix)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(vid), "-i", str(wav), "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out_path)], check=True)
    if preview_path:
        kbps = int(38e6 * 8 / total / 1000) - 130
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(out_path), "-vf", "scale=1280:720",
                        "-c:v", "libx264", "-preset", "veryfast", "-b:v", f"{kbps}k", "-c:a", "aac", "-b:a", "128k",
                        "-movflags", "+faststart", str(preview_path)], check=True)
    return info



def description(info):
    def ts(s):
        s = int(s)
        return f"{s // 60}:{s % 60:02d}"
    lines = ["From 15 km of public roads through the Ardennes to the most famous corner in the world. The story of "
             "Spa-Francorchamps, from 1921 to today: the old 15 km road circuit, Jim Clark, Jackie Stewart's 1966 crash, "
             "the new Spa, a century of Eau Rouge, the legends, Spa's wild weather and the 2021 title fight, the 24 Hours "
             "and the bikes.", "", "0:00 Intro"]
    lines += [f"{ts(t0)} {nm}" for t0, nm in info["chapters"]]
    lines += ["", "Sources:"] + [f"• {s}" for s in SOURCES]
    if info.get("credits"):
        lines += ["", "Photos (Wikimedia Commons):"]
        for nm, c in info["credits"].items():
            lines.append(f"• {c['author']}, {c['license']} – {c['page']}")
    lines += ["", "Circuit Stories #1", "#F1 #SpaFrancorchamps #EauRouge #BelgianGP #CircuitStories"]
    return "\n".join(lines)


def thumbnail(out):
    from .spa_map import layouts, spa_terrain
    T = spa_terrain()
    old_ll, new_ll, corners = layouts()
    ro, rn = Route(T, old_ll), Route(T, new_ll)
    Hm, fwd = T.camera_at(ro.pts.mean(0) + np.array([-330, -60]), 1250, 0.3, 0.0)
    fr = (T.render(Hm, fwd).astype(np.float32) * 0.8).astype(np.uint8)
    fr = ro.draw(fr, Hm, fwd, 1.0, OLD_C, 9, 0.85, head=False)
    S = rn.screen(rn.pts, Hm, fwd)                          # noul traseu: plin, peste cel vechi
    cv2.polylines(fr, [np.nan_to_num(S).astype(np.int32)], True, (20, 14, 6), 16, cv2.LINE_AA)
    cv2.polylines(fr, [np.nan_to_num(S).astype(np.int32)], True, NEW_C, 9, cv2.LINE_AA)
    grad = np.linspace(1, 0, W, dtype=np.float32) ** 1.4
    fr = (fr.astype(np.float32) * (1 - 0.7 * grad[None, :, None])).astype(np.uint8)
    blit(fr, text_sprite("SPA", font("display", 330))[0], 60, 30)
    blit(fr, text_sprite("15 KM → 7 KM", font("display", 130), fill=NEW_C)[0], 70, 400)
    im = Image.fromarray(fr).convert("RGBA")
    slant_label(im, 110, 640, "CIRCUIT STORIES", font("cond", 72), NEW_C, h=110, pad=34)
    fr = np.asarray(im.convert("RGB")).copy()
    Image.fromarray(fr).resize((1280, 720), Image.LANCZOS).save(out, quality=92)
    return out

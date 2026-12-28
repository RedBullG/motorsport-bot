"""CIRCUIT STORIES #1 – Spa-Francorchamps (YouTube 16:9, ~5 min): nașterea, vechiul circuit de 15 km,
1966, noul Spa, Eau Rouge, legendele, haosul, Spa azi. Fapte verificate: vezi SOURCES."""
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
from .episode import PH, card_frame, photo_bg
from .render import font, slant_label
from .wow_video import ACC, FPS, H, RED, SR, W, Dust, blit, center_blit, ease, ease_io, slam, text_sprite

VOICE = os.environ.get("EP_VOICE") or "kokoro:am_fenrir"
OLD_C = (90, 200, 255)
NEW_C = (255, 165, 40)
GOLD = (240, 200, 90)
TITLE = "Spa-Francorchamps: The Story of F1's Greatest Circuit | Circuit Stories"

SOURCES = [
    "Circuit history, lengths (14.98 km original, 6.947 km in 1979, 7.004 km today), lap record: Wikipedia "
    "'Circuit de Spa-Francorchamps'",
    "1966 Belgian GP (Stewart trapped 25 minutes at Masta Kink; 6 of 16 completed lap 1): Wikipedia; Speedcafe",
    "Belgian GP history, most wins (Schumacher 6, Senna 5): Wikipedia 'Belgian Grand Prix'; Autosport",
    "1998 first-lap pile-up: Formula1.com; Wikipedia '1998 Belgian Grand Prix'",
    "2021 half-points race: FIA; Wikipedia '2021 Belgian Grand Prix'",
    "F1 contract 2026, 2027, 2029, 2031: Formula 1 (8 Jan 2025)",
    "Track layouts: © OpenStreetMap contributors (ODbL); old layout traced along today's roads (approximate)",
    "Relief: AWS Terrain Tiles (public data)",
]

SCRIPT = [
    ("open", "o1", "Fifteen kilometres of public roads, through the forests and villages of the Ardennes.", 0.4),
    ("open", "o2", "Flat out, past houses, trees and telegraph poles.", 0.6),
    ("open", "o3", "This was Spa-Francorchamps. And this is its story.", 0.3),
    ("title", None, None, 2.8),
    ("menu", "i1", "From a road circuit in the woods, to the most famous corner in the world. How Spa was born, how "
                   "it changed, and the moments nobody forgot.", 0.6),

    ("card:01:THE BIRTH:sp_valley", None, None, 2.2),
    ("birth", "b1", "Spa opened in nineteen twenty-one: a triangle of public roads between Francorchamps, Malmedy and "
                    "Stavelot.", 0.3),
    ("birth", "b2", "Almost fifteen kilometres long. The first Grand Prix came in nineteen twenty-five, and in "
                    "nineteen fifty, Spa was part of the very first Formula One World Championship.", 0.8),

    ("card:02:THE OLD SPA:sp_eau", None, None, 2.2),
    ("old", "c1", "The old track was terrifyingly fast. Down to Burnenville, through the Malmedy corner, and onto the "
                  "Masta straight.", 0.3),
    ("old", "c2", "At the Masta Kink, drivers arrived at close to three hundred kilometres an hour, between houses "
                  "and trees.", 0.8),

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
    ("eau", "e1", "And then, there is Eau Rouge. It means red water, named after the small stream that runs under "
                  "the track.", 0.3),
    ("eau", "e2", "Drivers plunge to the bottom of the valley, then climb straight up Raidillon, completely blind "
                  "over the crest.", 0.3),
    ("eau", "e3", "Taken flat out, it's the most famous corner in the world.", 0.8),

    ("card:06:THE LEGENDS:sp_trophy", None, None, 2.2),
    ("leg", "l1", "Michael Schumacher made his Formula One debut here, in nineteen ninety-one. A year later, he won "
                  "his first Grand Prix here.", 0.3),
    ("leg", "l2", "He won at Spa six times, a record. Ayrton Senna won five, four of them in a row.", 0.3),
    ("leg", "l3", "And in two thousand, Mika Häkkinen passed Schumacher at full speed, with a backmarker in between. "
                  "One of the greatest overtakes ever.", 0.8),

    ("card:07:CHAOS:sp_raidillon", None, None, 2.2),
    ("chaos", "x1", "Spa's weather is legendary. In nineteen ninety-eight, heavy rain caused a pile-up of more than "
                    "ten cars, seconds after the start.", 0.3),
    ("chaos", "x2", "And in twenty twenty-one, the rain never stopped. A few laps behind the safety car, half points, "
                    "and the shortest race in Formula One history.", 0.8),

    ("card:08:SPA TODAY:sp_today", None, None, 2.2),
    ("today", "t1", "Today, Spa is seven kilometres long, the longest track in Formula One.", 0.3),
    ("today", "t2", "The lap record belongs to Sergio Pérez: one minute, forty-four point seven, set in twenty "
                    "twenty-four.", 0.3),
    ("today", "t3", "Its Formula One deal runs to twenty thirty-one, but in a new rotation: no race in twenty "
                    "twenty-eight, or in twenty thirty.", 0.3),
    ("today", "t4", "And motorcycles raced here too: the Belgian motorcycle Grand Prix ran at Spa until nineteen "
                    "ninety.", 0.8),

    ("end", "e9", "Which circuit should we tell next? Monza, the Nordschleife, Monaco? Tell us in the comments, and "
                  "subscribe for more Circuit Stories.", 0.3),
]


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
def legends_frame(t, base, cues, photo):
    fr = wv.ken_burns(photo, t - cues["start"], 30, 1.0, 1.06) if photo is not None else base.copy()
    fr = (fr.astype(np.float32) * 0.3).astype(np.uint8)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((150, 100), "THE LEGENDS OF SPA", font=font("cond", 56), fill=GOLD + (255,))
    items = [("1991", "SCHUMACHER'S F1 DEBUT", cues["debut"], (255, 255, 255)),
             ("1992", "HIS FIRST GRAND PRIX WIN", cues["win"], (255, 255, 255)),
             ("6", "WINS · SCHUMACHER · RECORD", cues["six"], RED),
             ("5", "WINS · SENNA · 4 IN A ROW", cues["senna"], (255, 220, 60)),
             ("2000", "HÄKKINEN'S PASS ON SCHUMACHER", cues["pass"], (190, 200, 210))]
    for i, (big, lab, tc, col) in enumerate(items):
        p = ease((t - tc) / 0.45)
        if p <= 0:
            continue
        a = int(255 * p)
        x = 150 + (i % 2) * 830
        y = 200 + (i // 2) * 240 + 30 * (1 - p)
        d.text((x, y), big, font=font("display", 150), fill=col + (a,))
        d.text((x + 4, y + 180), lab, font=font("cond", 40), fill=(232, 228, 222, a))
    blit(fr, np.asarray(img), 0, 0)
    return fr


def chaos_frame(t, base, cues, photo, dust):
    fr = wv.ken_burns(photo, t - cues["start"], 30, 1.0, 1.08) if photo is not None else base.copy()
    fr = (fr.astype(np.float32) * 0.35).astype(np.uint8)
    fr = dust.draw(fr, t, 0.8)                                 # ploaie
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if t > cues["p98"]:
        p = ease((t - cues["p98"]) / 0.4)
        a = int(255 * p)
        d.text((150, 150), "1998", font=font("display", 200), fill=OLD_C + (a,))
        d.text((154, 370), "FIRST-LAP PILE-UP IN THE RAIN · 10+ CARS", font=font("cond", 50), fill=(240, 240, 245, a))
    if t > cues["r21"]:
        p = ease((t - cues["r21"]) / 0.4)
        a = int(255 * p)
        d.text((150, 520), "2021", font=font("display", 200), fill=RED + (a,))
        d.text((154, 740), "HALF POINTS · THE SHORTEST RACE IN F1 HISTORY", font=font("cond", 50), fill=(240, 240, 245, a))
    blit(fr, np.asarray(img), 0, 0)
    return fr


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
    cur[2] = max(t + 6.0, seg["e9"][0] + 15.0)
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
    photos = {}
    for sc in scenes:
        if sc[0].startswith("card:"):
            nm = sc[0].split(":")[3]
            photos[nm] = photo_bg(nm)
    for nm in ("sp_trophy", "sp_fog", "sp_today", "sp_stream", "sp_bikes", "sp_wreck"):
        if nm not in photos:
            photos[nm] = photo_bg(nm)
    credits = {}
    try:
        credits = {k: v for k, v in json.load(open(PH / "credits.json")).items() if k.startswith("sp_")}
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

    sfx = [(at("o1"), "whoosh"), (at("o2", "flat"), "impact")]
    T_title, _ = span("title")
    sfx += [(T_title - 0.25, "whoosh"), (T_title, "impact")]
    for sc in scenes:
        if sc[0].startswith("card:"):
            sfx += [(sc[1] - 0.25, "whoosh"), (sc[1] + 0.05, "impact")]
    sfx += [(at("s2", "trapped"), "impact"), (at("l2", "six"), "impact"), (at("x1", "pile"), "impact"),
            (at("n3", "reborn"), "impact")]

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
            p = tt / s1
            cam = cam_old(0.35 + 0.25 * ease_io(p))
            cam = (cam[0], 650 + 250 * p, 0.62, -0.3 + 0.3 * p)
            Hm, fwd = T.camera_at(*cam)
            fr = T.render(Hm, fwd).astype(np.float32) * (0.75 * ease(tt / 1.2))
            fr = np.clip(fr * np.array((0.9, 0.95, 1.0)), 0, 255).astype(np.uint8)
            fr = OLD.draw(fr, Hm, fwd, 1.0, OLD_C, 6, 0.7 * ease(tt / 1.5), head=False)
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
            items = ["THE BIRTH", "THE OLD SPA", "1966", "A NEW SPA", "EAU ROUGE", "THE LEGENDS", "CHAOS", "SPA TODAY"]
            img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            d.text((150, 110), "IN THIS EPISODE", font=font("cond", 56), fill=NEW_C + (255,))
            st0 = seg["i1"][0] + 0.6
            stp = (seg["i1"][1] - 0.8) / len(items)
            for i, it in enumerate(items):
                q = ease((tt - st0 - i * stp) / 0.35)
                if q > 0:
                    x = 150 + (i // 4) * 830 + 50 * (1 - q)
                    y = 230 + (i % 4) * 160
                    d.text((x, y), f"{i + 1:02d}", font=font("display", 100), fill=NEW_C + (int(255 * q),))
                    d.text((x + 170, y + 8), it, font=font("display", 100), fill=(255, 255, 255, int(255 * q)))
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
            if tt > at("b2", "nineteen fifty"):
                blit(fr, panel("1950", "IN THE FIRST F1 SEASON", NEW_C), 60, 700, ease((tt - at("b2", "nineteen fifty")) / 0.3))
        elif name == "old":                                    # cameră care urmează traseul vechi spre Masta
            i0 = OLD.cum[-1]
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
            if tt < seg["e2"][0] and photos.get("sp_stream") is not None:
                fr = wv.ken_burns(photos["sp_stream"], tt - seg["e1"][0], 10, 1.02, 1.12)
                fr = (fr.astype(np.float32) * 0.75).astype(np.uint8)
                spr = text_sprite("EAU ROUGE = RED WATER", font("display", 120), fill=(255, 120, 90), stroke=5,
                                  stroke_fill=(0, 0, 0))[0]
                center_blit(fr, spr, W / 2, H / 2 - 40, ease((tt - at("e1", "red water")) / 0.4))
                credit = "sp_stream"
            else:
                lt2 = tt - seg["e2"][0]
                c = (T.px(*P["EAU ROUGE"]) + T.px(*P["RAIDILLON"])) / 2
                Hm, fwd = T.camera_at(c, 520 - 140 * ease_io(lt2 / 10), 0.6, 0.45 + 0.02 * lt2)
                fr = T.render(Hm, fwd)
                fr = NEW.draw(fr, Hm, fwd, 1.0, NEW_C, 9, 1.0, head=False)
                osm = True
                marker(fr, T, Hm, fwd, P["EAU ROUGE"], "EAU ROUGE", NEW_C, "left", ease(lt2 / 0.4))
                marker(fr, T, Hm, fwd, P["RAIDILLON"], "RAIDILLON", (255, 255, 255), "right",
                       ease((tt - at("e2", "raidillon")) / 0.4))
                fe = NEW.cum[np.argmin(np.linalg.norm(NEW.pts - T.px(*P["EAU ROUGE"]), axis=1))] / NEW.cum[-1]
                fr_ = NEW.cum[np.argmin(np.linalg.norm(NEW.pts - T.px(*P["RAIDILLON"]), axis=1))] / NEW.cum[-1]
                fs_ = NEW.cum[np.argmin(np.linalg.norm(NEW.pts - T.px(*P["LA SOURCE"]), axis=1))] / NEW.cum[-1]
                fc_ = NEW.cum[np.argmin(np.linalg.norm(NEW.pts - T.px(*P["LES COMBES"]), axis=1))] / NEW.cum[-1]
                prof = profile_panel(T, NEW, tt, seg["e2"][0] + 0.5, [(fs_, "LA SOURCE"), (fe, "EAU ROUGE"),
                                                                      (fr_, "RAIDILLON"), (fc_, "LES COMBES")])
                if prof is not None:
                    blit(fr, prof, W - prof.shape[1] - 50, 70)
        elif name == "leg":
            fr = legends_frame(tt, base, {"start": s0, "debut": at("l1", "debut"), "win": at("l1", "a year"),
                                          "six": at("l2", "six"), "senna": at("l2", "senna"), "pass": at("l3", "häkkinen")},
                               photos.get("sp_trophy"))
            credit = "sp_trophy"
        elif name == "chaos":
            fr = chaos_frame(tt, base, {"start": s0, "p98": at("x1", "nineteen ninety"), "r21": at("x2", "twenty twenty")},
                             photos.get("sp_fog"), rain)
            credit = "sp_fog"
        elif name == "today":
            ph = "sp_bikes" if tt > at("t4") and photos.get("sp_bikes") is not None else "sp_today"
            fr = today_frame(tt, base, {"start": s0, "len": at("t1", "seven"), "rec": at("t2", "lap record"),
                                        "rot": at("t3", "rotation"), "moto": at("t4", "motorcycles")}, photos.get(ph))
            credit = ph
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
        if name not in ("open", "title", "end") and not name.startswith("card:"):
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
             "Spa-Francorchamps: its birth, the old circuit, Jackie Stewart's 1966 crash, the new Spa, Eau Rouge, "
             "the legends, the chaos and Spa today.", "", "0:00 Intro"]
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

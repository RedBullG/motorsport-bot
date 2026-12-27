"""Episod complet pentru YouTube (16:9, ~4-5 minute): „Dakar 2027 Explained”.
Folosește piesele din wow_video (hartă 3D, text animat, sunet). Fapte verificate: vezi SOURCES."""
import json
import math
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from . import audio, config, music
from . import wow_video as wv
from .render import font
from .wow_video import (ACC, FPS, H, RED, SR, W, Dust, MapScene, blit, center_blit, ease, ease_io,
                        slam, text_sprite)

PH = config.ROOT / "assets" / "longform" / "photos"
VOICE = "en_US-ryan-high"
BLUE = (70, 140, 230)

SOURCES = [
    "2008 cancellation: Wikipedia '2008 Dakar Rally'; Reuters; Al Jazeera (4 Jan 2008)",
    "2027 route, stages and kilometres: FIM stage table (30 Oct 2026); ASO / dakar.com",
    "2026 results and starters: Wikipedia '2026 Dakar Rally'",
    "2027 bike teams: KTM and Honda HRC team announcements (Dec 2026)",
    "Al-Attiyah to Ford: Ford Racing / Red Bull (2026)",
    "Aston Martin Dreadnought entry: Aston Martin Racing announcement (17 Nov 2026)",
    "Relief: AWS Terrain Tiles (public data)",
]

# (scenă, cheie, text, pauză după). Scena "card:*" e un titlu de capitol (fără voce).
SCRIPT = [
    ("open", "o1", "January the fourth, two thousand and eight.", 0.5),
    ("open", "o2", "The Dakar Rally is one day from the start, in Lisbon.", 0.5),
    ("open", "o3", "Then, it's cancelled.", 1.6),
    ("open", "o4", "Nineteen years later, the Dakar starts in Portugal again. And this time, it goes back to Africa.", 0.3),
    ("title", None, None, 2.6),
    ("menu", "i1", "In the next few minutes: the route, how a day works, the marathon, the machines, and who can win.", 0.6),

    ("card:01:THE ROUTE:ep_erg_caravan", None, None, 2.2),
    ("map", "m1", "It starts in Loulé, on the ninth of January. After the first stage, an overnight ferry takes "
                  "everyone to Nador, in Morocco.", 0.3),
    ("map", "m2", "Then the route crosses the Atlas mountains, through Bouârfa and Zagora, to a rest day in Agadir.", 0.3),
    ("map", "m3", "Next comes the deep desert, towards Smara, before the finish in Marrakech, on the twenty-third.", 0.4),
    ("map", "m4", "Seven thousand eight hundred and twenty-four kilometres. Four thousand three hundred and forty-one "
                  "of them, against the clock.", 0.8),

    ("card:02:HOW A DAY WORKS:ep_spray", None, None, 2.2),
    ("day", "d1", "Every day starts at the bivouac. First comes the liaison: an untimed road section to the start "
                  "of the special.", 0.3),
    ("day", "d2", "Then the special stage. The timed part, raced flat out.", 0.3),
    ("day", "d3", "There is no GPS route to follow. Competitors navigate with a roadbook, and they must pass hidden "
                  "waypoints along the way. Miss one, and you get a time penalty.", 0.3),
    ("day", "d4", "After the finish, another liaison takes them back to the bivouac, where the mechanics get to work.", 0.8),

    ("card:03:STAGE BY STAGE:ep_dunes_ssv", None, None, 2.2),
    ("prof", "p1", "Day by day, the specials get longer. The longest: five hundred kilometres, on stage seven, "
                   "from Agadir to Smara.", 0.3),
    ("prof", "p2", "Just before that, there's the only rest day, in Agadir, on the seventeenth of January.", 0.8),

    ("card:04:THE MARATHON:ep_dust", None, None, 2.2),
    ("mara", "k1", "Then comes the hardest test. Stages eight and nine: the marathon.", 0.3),
    ("mara", "k2", "Three hundred and fifty-five kilometres, then three hundred and ninety, with one night at a remote "
                   "refuge in between.", 0.3),
    ("mara", "k3", "The assistance crews can't get there. Whatever breaks, you fix yourself.", 0.3),
    ("mara", "k4", "Here, slowing down to save the machine can win you more time than pushing.", 0.8),

    ("card:05:THE MACHINES:ep_jump", None, None, 2.2),
    ("cats", "x1", "The route is the same for everyone, but the machines are very different.", 0.2),
    ("cats", "x2", "Bikes: one rider, alone, navigating and racing at the same time.", 0.2),
    ("cats", "x3", "Ultimate: the fastest cars, purpose-built prototypes.", 0.2),
    ("cats", "x4", "Challenger and SSV: lighter, smaller machines.", 0.2),
    ("cats", "x5", "Stock: cars based on production models. And the trucks, the heaviest of them all.", 0.2),
    ("cats", "x6", "Last year, more than three hundred of them started.", 0.8),

    ("card:06:HOW YOU WIN:ep_storm", None, None, 2.2),
    ("win", "w1", "The winner is the fastest over all the stages combined, not the one with the most stage wins.", 0.3),
    ("win", "w2", "And winning a stage has a price. The next day, you start first, opening the road with no tracks "
                  "to follow.", 0.3),
    ("win", "w3", "Penalties for missed waypoints, or for speeding in controlled zones, add time.", 0.8),

    ("card:07:LAST YEAR:ep_rocks", None, None, 2.2),
    ("comp", "c1", "Last year, the fight was closer than ever. In the cars, Nasser Al-Attiyah won by nine minutes.", 0.2),
    ("comp", "c2", "In the trucks, Vaidotas Zala won by twenty minutes.", 0.3),
    ("comp", "c3", "And in the bikes.", 1.7),
    ("comp", "c4", "Luciano Benavides won by two seconds. The smallest margin in Dakar history.", 0.9),

    ("card:08:WHO CAN WIN:ep_erg_gold", None, None, 2.2),
    ("fav", "f1", "So, who can win in twenty twenty-seven? In the bikes, Benavides defends his title with KTM, "
                  "alongside Daniel Sanders, the twenty twenty-five winner.", 0.3),
    ("fav", "f2", "Honda answers with Ricky Brabec, looking for revenge after those two seconds, and Tosha Schareina.", 0.6),
    ("fav", "f3", "In the cars, the big story: Nasser Al-Attiyah, six times a winner, moves to Ford, alongside "
                  "Carlos Sainz.", 0.3),
    ("fav", "f4", "And Aston Martin arrives for the first time, with Sébastien Loeb, world rally-raid champion "
                  "Lucas Moraes, and a Formula One world champion: Fernando Alonso.", 0.8),

    ("end", "e1", "The Dakar starts on the ninth of January. Who's your pick? Tell us in the comments, and "
                  "subscribe for daily Dakar updates.", 0.3),
]


# ------------------------------------------------------------------ piese grafice
def photo_bg(name):
    p = PH / f"{name}.jpg"
    if not p.exists():
        return None
    im = Image.open(p).convert("RGB")
    s = max(W * 1.25 / im.width, H * 1.25 / im.height)
    im = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
    a = np.asarray(im).astype(np.float32) * 0.72
    return np.clip(a, 0, 255).astype(np.uint8)


def card_frame(t, dur, num, name, photo, dust, fallback):
    fr = wv.ken_burns(photo, t, dur + 1.0, 1.04, 1.12, dx=-40) if photo is not None else fallback.copy()
    band = np.exp(-((np.arange(H) - H * 0.55) / 260.0) ** 2).astype(np.float32)
    fr = (fr.astype(np.float32) * (1 - 0.5 * band[:, None, None])).astype(np.uint8)
    dust.draw(fr, t, 0.8)
    a = ease(t / 0.3) * (1 - ease((t - dur + 0.3) / 0.3))
    nm = text_sprite(num, font("display", 220), fill=ACC)[0]
    tt = text_sprite(name, font("display", 150))[0]
    x = 150 + 80 * (1 - ease(t / 0.4))
    blit(fr, nm, x, H * 0.55 - nm.shape[0] / 2 - 10, a)
    blit(fr, tt, x + nm.shape[1] - 30, H * 0.55 - tt.shape[0] / 2 + 10, a)
    bw = int((W - 300) * ease((t - 0.15) / 0.6))
    if bw > 0:
        cv2.rectangle(fr, (150, int(H * 0.55) + 110), (150 + bw, int(H * 0.55) + 116), ACC, -1)
    return (fr.astype(np.float32) * ease(t / 0.2)).astype(np.uint8)


def menu_frame(t, base, cues):
    fr = base.copy()
    items = ["THE ROUTE", "HOW A DAY WORKS", "THE MARATHON", "THE MACHINES", "WHO CAN WIN"]
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((150, 150), "IN THIS EPISODE", font=font("cond", 56), fill=ACC + (255,))
    for i, it in enumerate(items):
        tc = cues[i]
        p = ease((t - tc) / 0.4)
        if p <= 0:
            continue
        y = 280 + i * 140
        a = int(255 * p)
        d.text((150 + 60 * (1 - p), y), f"{i + 1:02d}", font=font("display", 100), fill=ACC + (a,))
        d.text((330 + 60 * (1 - p), y + 8), it, font=font("display", 100), fill=(255, 255, 255, a))
    blit(fr, np.asarray(img), 0, 0)
    return fr


def day_frame(t, base, cues):
    """O zi de Dakar ca o linie: bivuac → legătură → specială (cu waypoint-uri) → legătură → bivuac."""
    fr = base.copy()
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((150, 120), "A DAY ON THE DAKAR", font=font("cond", 56), fill=ACC + (255,))
    y = 560
    xs = [180, 520, 1400, 1740]          # bivuac, start specială, finiș specială, bivuac
    segs = [(xs[0], xs[1], "LIAISON", "UNTIMED", (150, 150, 158), cues["liaison"]),
            (xs[1], xs[2], "SPECIAL STAGE", "TIMED · FLAT OUT", ACC, cues["special"]),
            (xs[2], xs[3], "LIAISON", "BACK TO BIVOUAC", (150, 150, 158), cues["back"])]
    prog = 0.0
    for x0, x1, lab, sub, col, tc in segs:
        p = ease_io((t - tc) / 1.6)
        if p <= 0:
            continue
        xe = x0 + (x1 - x0) * p
        if lab == "LIAISON":
            for k in range(int(x0), int(xe), 34):
                d.line([(k, y), (min(k + 18, xe), y)], fill=col + (255,), width=8)
        else:
            d.line([(x0, y), (xe, y)], fill=col + (255,), width=14)
        if p > 0.5:
            a = int(255 * ease((p - 0.5) / 0.3))
            d.text(((x0 + x1) / 2, y - 90), lab, font=font("display", 64), fill=col + (a,), anchor="mm")
            d.text(((x0 + x1) / 2, y - 40), sub, font=font("cond", 34), fill=(220, 216, 210, a), anchor="mm")
        prog = xe
    # nodurile
    nodes = [(xs[0], "BIVOUAC", cues["liaison"] - 0.6), (xs[1], "START", cues["special"]),
             (xs[2], "FINISH", cues["special"] + 1.6), (xs[3], "BIVOUAC", cues["back"] + 1.6)]
    for x, lab, tc in nodes:
        if t < tc:
            continue
        a = int(255 * ease((t - tc) / 0.3))
        d.ellipse([x - 22, y - 22, x + 22, y + 22], fill=(255, 255, 255, a))
        d.ellipse([x - 12, y - 12, x + 12, y + 12], fill=ACC + (a,))
        d.text((x, y + 60), lab, font=font("cond", 40), fill=(255, 255, 255, a), anchor="mm")
    # waypoint-uri ascunse pe specială + penalizare
    if t > cues["waypoints"]:
        for i, fx in enumerate((0.25, 0.5, 0.75)):
            tc = cues["waypoints"] + i * 0.5
            if t < tc:
                continue
            a = int(255 * ease((t - tc) / 0.3))
            x = xs[1] + (xs[2] - xs[1]) * fx
            missed = i == 1 and t > cues["miss"]
            col = RED if missed else (120, 210, 255)
            d.polygon([(x, y - 34), (x + 30, y - 22), (x, y - 10)], fill=col + (a,))
            d.line([(x, y - 36), (x, y)], fill=col + (a,), width=4)
            if missed:
                d.text((x, y + 130), "MISSED WAYPOINT", font=font("cond", 40), fill=RED + (a,), anchor="mm")
                d.text((x, y + 190), "+ TIME PENALTY", font=font("display", 70), fill=RED + (a,), anchor="mm")
        d.text((W / 2, 300), "NO GPS ROUTE · ROADBOOK NAVIGATION", font=font("cond", 48),
               fill=(120, 210, 255, int(255 * ease((t - cues["waypoints"]) / 0.4))), anchor="mm")
    if t > cues["mech"]:
        a = int(255 * ease((t - cues["mech"]) / 0.4))
        d.text((xs[3], y + 120), "MECHANICS", font=font("cond", 40), fill=ACC + (a,), anchor="mm")
        d.text((xs[3], y + 165), "GET TO WORK", font=font("cond", 40), fill=ACC + (a,), anchor="mm")
    blit(fr, np.asarray(img), 0, 0)
    return fr


CATS = [("BIKES", 115, "ONE RIDER, ALONE", (236, 160, 52)), ("ULTIMATE", 72, "FASTEST CARS · PROTOTYPES", (230, 80, 60)),
        ("CHALLENGER", 37, "LIGHTER · T3", (90, 170, 240)), ("SSV", 41, "SIDE-BY-SIDES", (110, 200, 150)),
        ("STOCK", 7, "PRODUCTION-BASED", (200, 200, 210)), ("TRUCKS", 45, "THE HEAVIEST", (180, 120, 230))]


def cats_frame(t, base, cues, photo):
    fr = wv.ken_burns(photo, t - cues["start"], 30, 1.0, 1.08) if photo is not None else base.copy()
    fr = (fr.astype(np.float32) * 0.35).astype(np.uint8)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((150, 110), "SAME ROUTE · DIFFERENT MACHINES", font=font("cond", 56), fill=ACC + (255,))
    cw, ch = 520, 300
    for i, (name, n, sub, col) in enumerate(CATS):
        tc = cues["cat"][i]
        p = ease((t - tc) / 0.45)
        if p <= 0:
            continue
        cx = 150 + (i % 3) * (cw + 40)
        cy = 230 + (i // 3) * (ch + 40) + 40 * (1 - p)
        a = int(255 * p)
        d.rounded_rectangle([cx, cy, cx + cw, cy + ch], 24, fill=(14, 14, 16, int(210 * p)), outline=col + (a,), width=3)
        d.rectangle([cx, cy + 30, cx + 8, cy + ch - 30], fill=col + (a,))
        d.text((cx + 40, cy + 30), name, font=font("display", 76), fill=(255, 255, 255, a))
        d.text((cx + 40, cy + 130), sub, font=font("cond", 36), fill=(210, 206, 200, a))
        if t > cues["count"]:
            q = ease((t - cues["count"] - i * 0.12) / 0.9)
            d.text((cx + cw - 40, cy + ch - 30), f"{int(n * q)}", font=font("display", 90), fill=col + (a,), anchor="rs")
            d.text((cx + 40, cy + ch - 40), "STARTERS 2026", font=font("cond", 28), fill=(160, 156, 150, a), anchor="ls")
    if t > cues["count"] + 1.2:
        a = int(255 * ease((t - cues["count"] - 1.2) / 0.4))
        d.text((W / 2, 975), "317 VEHICLES AT THE START IN 2026 (EXCLUDING CLASSICS)", font=font("cond", 40),
               fill=(255, 255, 255, a), anchor="mm")
    blit(fr, np.asarray(img), 0, 0)
    return fr


def win_frame(t, base, cues, dust):
    fr = base.copy()
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((150, 120), "HOW YOU WIN THE DAKAR", font=font("cond", 56), fill=ACC + (255,))
    rows = [("TOTAL TIME", "Fastest over all stages combined wins, not the most stage wins.", cues[0]),
            ("OPENING THE ROAD", "Win a stage, start first next day, with no tracks to follow.", cues[1]),
            ("PENALTIES", "Missed waypoints and speeding in controlled zones add time.", cues[2])]
    y = 250
    for i, (lab, txt, tc) in enumerate(rows):
        p = ease((t - tc) / 0.5)
        if p <= 0:
            y += 240
            continue
        a = int(255 * p)
        x = 150 - 60 * (1 - p)
        col = RED if i == 2 else ACC
        d.text((x, y), f"{i + 1:02d}", font=font("display", 150), fill=col + (a,))
        d.line([(x + 230, y + 30), (x + 230, y + 170)], fill=col + (a,), width=5)
        d.text((x + 270, y + 20), lab, font=font("display", 80), fill=(255, 255, 255, a))
        d.text((x + 274, y + 120), txt, font=font("body_med", 40), fill=(220, 216, 210, a))
        y += 240
    blit(fr, np.asarray(img), 0, 0)
    return fr


FAVS = {
    "bikes": [("LUCIANO BENAVIDES", "KTM", "DEFENDING CHAMPION", (255, 110, 20)),
              ("DANIEL SANDERS", "KTM", "2025 WINNER", (255, 110, 20)),
              ("RICKY BRABEC", "HONDA", "2nd IN 2026 · BY 2 SECONDS", (230, 40, 40)),
              ("TOSHA SCHAREINA", "HONDA", "", (230, 40, 40))],
    "cars": [("NASSER AL-ATTIYAH", "FORD", "6× WINNER · NEW TEAM", (40, 110, 220)),
             ("CARLOS SAINZ", "FORD", "TEAM-MATE", (40, 110, 220)),
             ("SÉBASTIEN LOEB", "ASTON MARTIN", "DAKAR DEBUT FOR THE TEAM", (0, 150, 120)),
             ("LUCAS MORAES", "ASTON MARTIN", "WORLD RALLY-RAID CHAMPION", (0, 150, 120)),
             ("FERNANDO ALONSO", "ASTON MARTIN", "2× F1 WORLD CHAMPION", (0, 150, 120))],
}


def fav_frame(t, base, cues):
    fr = base.copy()
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    group = "bikes" if t < cues["cars"][0] - 0.3 else "cars"
    d.text((150, 110), "WHO CAN WIN · " + ("BIKES" if group == "bikes" else "CARS"), font=font("cond", 56),
           fill=ACC + (255,))
    rows = FAVS[group]
    tcs = cues[group]
    y = 220
    rh = 150 if group == "cars" else 175
    for i, (name, team, note, col) in enumerate(rows):
        tc = tcs[i]
        p = ease((t - tc) / 0.45)
        if p <= 0:
            y += rh
            continue
        a = int(255 * p)
        x = 150 + 80 * (1 - p)
        big = name == "FERNANDO ALONSO"
        d.rounded_rectangle([x, y, x + 1620, y + rh - 22], 18, fill=(14, 14, 16, int(215 * p)))
        d.rectangle([x, y, x + 14, y + rh - 22], fill=col + (a,))
        d.text((x + 50, y + 18), name, font=font("display", 74 if not big else 80),
               fill=(ACC if big else (255, 255, 255)) + (a,))
        d.text((x + 1580, y + 24), team, font=font("cond", 46), fill=col + (a,), anchor="ra")
        if note:
            d.text((x + 1580, y + 78), note, font=font("cond", 32), fill=(205, 200, 195, a), anchor="ra")
        y += rh
    blit(fr, np.asarray(img), 0, 0)
    return fr


def mara_frame(t, ms, terrain, cues):
    """Zoom pe Smara și refugiu: traseul maratonului desenat în roșu."""
    idx_smara = 8
    s0 = ms.stop_s[idx_smara]
    s1 = ms.stop_s[idx_smara + 2]
    p = ease_io((t - cues["draw"]) / 3.5)
    head = s0 + (s1 - s0) * max(0.0, p)
    c = terrain.px(-13.0, 25.2)
    cam = (c, 980 - 80 * ease_io(t / 12), 0.55, 0.12 + 0.06 * math.sin(t * 0.2))
    fr = ms.draw(t, head, cam)
    Hm, fwd = terrain.camera(*cam)
    # suprapunere roșie peste porțiunea maraton
    seg = ms.dense[(ms.cum >= s0) & (ms.cum <= head)]
    if len(seg) > 1:
        S = ms.screen(seg, Hm, fwd)
        for k in range(len(S) - 1):
            if np.isnan(S[k]).any() or np.isnan(S[k + 1]).any():
                continue
            cv2.line(fr, tuple(map(int, S[k])), tuple(map(int, S[k + 1])), (240, 60, 50), 9, cv2.LINE_AA)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if t > cues["km1"]:
        a = int(255 * ease((t - cues["km1"]) / 0.4))
        d.rounded_rectangle([60, 120, 700, 330], 20, fill=(10, 10, 12, int(a * 0.7)))
        d.text((100, 135), "STAGE 8 · 355 KM", font=font("display", 70), fill=(255, 255, 255, a))
        if t > cues["km2"]:
            d.text((100, 225), "STAGE 9 · 390 KM", font=font("display", 70),
                   fill=(255, 255, 255, int(255 * ease((t - cues["km2"]) / 0.4))))
    if t > cues["nohelp"]:
        a = ease((t - cues["nohelp"]) / 0.3)
        sc = 1 + 0.4 * (1 - ease((t - cues["nohelp"]) / 0.25))
        spr = text_sprite("NO ASSISTANCE", font("display", 130), fill=RED, stroke=6, stroke_fill=(20, 0, 0))[0]
        blit(fr, np.asarray(img), 0, 0)
        center_blit(fr, spr, W * 0.68, H * 0.8, a, sc)
        return fr
    blit(fr, np.asarray(img), 0, 0)
    return fr


def end_frame(t, terrain, dust, S):
    Hm, fwd = terrain.camera(terrain.px(-7.5, 30.5), 1500 + 30 * t, 0.45, 0.02 * t)
    fr = (terrain.render(Hm, fwd).astype(np.float32) * 0.4).astype(np.uint8)
    dust.draw(fr, t, 0.6)
    slam(fr, S["start"], W / 2, H / 2 - 150, t, 99)
    if t > 1.2:
        center_blit(fr, S["pick"], W / 2, H / 2 + 10, ease((t - 1.2) / 0.4))
    if t > 2.4:
        center_blit(fr, S["sub"], W / 2, H / 2 + 130, ease((t - 2.4) / 0.4))
    return fr


# ------------------------------------------------------------------ montaj
def make(out_path, preview_path=None, stills=None, seed=11):
    from .longform import _speak
    from .terrain3d import Terrain
    from .explained_video import load
    wv.VIG = wv._vignette()
    grain = [g // 2 for g in wv._grain()]                 # granulație mai fină (comprimare mai bună)
    ep = load("dakar_2027")
    tmp = Path(tempfile.mkdtemp())

    # 1) vocea și cronologia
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
            if scene not in ("open",) and not scenes[-1][1] < t - 0.01:
                t += 0.5                                   # o mică respirație la începutul scenei
            seg[key] = (t, dur, text)
            clips.append((t, wav))
            t += dur + gap
        else:
            t += gap
    cur[2] = t + 5.0
    total = cur[2]

    def at(key, word=None, frac=0.0):
        s0, d0, tx = seg[key]
        if word:
            i = tx.lower().find(word.lower())
            return s0 + d0 * max(0, i) / len(tx)
        return s0 + d0 * frac

    def scene_span(name):
        for sc in scenes:
            if sc[0] == name:
                return sc[1], sc[2]

    # 2) materiale
    terrain = Terrain()
    ms = MapScene(terrain, ep)
    dust = Dust()
    base = np.zeros((H, W, 3), np.uint8)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    g = np.exp(-(((xx - W * 0.75) / 900) ** 2 + ((yy - H * 0.2) / 600) ** 2))
    base[:] = np.clip(12 + g[..., None] * np.array(ACC) * 0.22, 0, 255).astype(np.uint8)
    for k in range(-H, W, 70):
        cv2.line(base, (k, H), (k + int(H * 0.6), 0), (20, 19, 18), 2)
    photos = {}
    for sc in scenes:
        if sc[0].startswith("card:"):
            nm = sc[0].split(":")[3]
            photos[nm] = photo_bg(nm)
    photos["ep_jump"] = photo_bg("ep_jump")
    old = wv.photo_scene(config.ROOT / "assets" / "longform" / "truck_0.jpg")
    credits = {}
    try:
        credits = json.load(open(PH / "credits.json"))
    except Exception:
        pass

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
        "start": text_sprite("9 JANUARY · LOULÉ", font("display", 130))[0],
        "pick": text_sprite("WHO'S YOUR PICK? COMMENT BELOW", font("cond", 64), fill=ACC)[0],
        "sub": text_sprite("SUBSCRIBE FOR DAILY DAKAR UPDATES  ·  " + config.HANDLE.upper(), font("cond", 44),
                           fill=(220, 220, 225))[0],
    }
    brand = text_sprite(config.HANDLE.upper(), font("cond", 30), fill=(230, 230, 235))[0]
    credit_spr = {}
    for nm, c in credits.items():
        credit_spr[nm] = text_sprite(f"PHOTO: {c['author'][:40].upper()} / {c['license']}", font("cond", 24),
                                     fill=(190, 186, 180))[0]

    # --- cronologia hărții (ca în exemplu) ---
    T_open0, T_open1 = scene_span("open")
    T_title, T_title1 = scene_span("title")
    T_map, T_map1 = scene_span("map")
    names = ["Loulé", "v", "v", "v", "Nador", "Bouârfa", "Zagora", "Agadir", "Smara", None, None, "Marrakech"]
    times = []
    for i, nm in enumerate(names):
        if nm in (None, "v"):
            times.append(None)
            continue
        key = "m1" if i < 5 else "m2" if i < 8 else "m3"
        times.append(at(key, nm))
    times[0] = seg["m1"][0] + 0.2
    t_ferry = at("m1", "ferry")
    for j, f in zip((1, 2, 3), (0.25, 0.55, 0.8)):
        times[j] = t_ferry + (times[4] - t_ferry) * f
    times[9] = times[8] + 0.9
    times[10] = times[9] + 0.7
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
    T_count = at("m4")
    T_reveal = seg["m3"][0] + seg["m3"][1] + 0.1

    def map_cam(tt):
        head = ms.head_at(s_at(tt))[0]
        if tt < times[0]:
            p = ease_io((tt - T_map) / max(0.5, times[0] - T_map))
            c = wide_c + (loule + np.array([0, 260]) - wide_c) * p
            return c, 2400 - 1350 * p, 0.25 + 0.3 * p, -0.25 * (1 - p)
        if tt > T_reveal:
            p = ease_io((tt - T_reveal) / 2.2)
            c0 = cam_state["c"] if cam_state["c"] is not None else head + np.array([0, 180])
            return c0 + (reveal_c - c0) * p, 1050 + 1950 * p, 0.55 - 0.33 * p, 0.12 * (1 - p)
        tgt = head + np.array([0, 180])
        c = cam_state["c"]
        c = tgt if c is None else c + (tgt - c) * 0.06
        cam_state["c"] = c
        return c, 1050, 0.55, 0.12 * math.sin((tt - T_map) * 0.25)

    menu_cues = [at("i1", w) for w in ("route", "day", "marathon", "machines", "who can")]
    day_cues = {"liaison": at("d1", "liaison"), "special": at("d2", "special"), "waypoints": at("d3", "waypoints"),
                "miss": at("d3", "miss one"), "back": at("d4", "another"), "mech": at("d4", "mechanics")}
    prof_cues = {"start": seg["p1"][0], "longest": at("p1", "longest"), "marathon": 1e9}
    mara_cues = {"draw": at("k1", "stages"), "km1": at("k2"), "km2": at("k2", "then"), "nohelp": at("k3", "can't")}
    cat_cues = {"start": scene_span("cats")[0], "cat": [at("x2"), at("x3"), at("x4"), at("x4", "ssv"), at("x5"),
                                                        at("x5", "trucks")], "count": at("x6")}
    win_cues = [at("w1"), at("w2"), at("w3")]
    comp_cues = {"cars": at("c1", "cars"), "trucks": at("c2", "trucks"), "bikes": at("c3", "bikes"),
                 "reveal": seg["c4"][0] - 0.5}
    fav_cues = {"bikes": [at("f1", "benavides"), at("f1", "sanders"), at("f2", "brabec"), at("f2", "schareina")],
                "cars": [at("f3", "nasser"), at("f3", "carlos"), at("f4", "loeb"), at("f4", "lucas"),
                         at("f4", "fernando")]}
    fav_cues["cars_t"] = at("f3")

    # 3) sunet: whoosh + impact la fiecare titlu de capitol
    sfx = [(seg["o3"][0] + 0.55, "impact"), (T_title - 0.25, "whoosh"), (T_title, "impact")]
    for sc in scenes:
        if sc[0].startswith("card:"):
            sfx += [(sc[1] - 0.25, "whoosh"), (sc[1] + 0.05, "impact")]
    sfx += [(comp_cues["bikes"] + 0.5, "riser"), (seg["c4"][0] - 0.05, "impact"), (mara_cues["nohelp"], "impact")]
    for k in range(18):
        sfx.append((T_count + k * 0.09, "tick"))
    for i in range(6):
        sfx.append((cat_cues["cat"][i], "tick"))

    # 4) cadre
    vid = tmp / "v.mp4"
    proc = None
    if not stills:
        proc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                                 "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                                 "-crf", "21", "-pix_fmt", "yuv420p", str(vid)], stdin=subprocess.PIPE)
    frames = [int(x * FPS) for x in stills] if stills else range(int(total * FPS))
    import os
    if os.environ.get("EP_FAST"):                    # test rapid: un cadru din 40
        frames = range(0, int(total * FPS), 40)
    chapters = []
    for sc in scenes:
        if sc[0].startswith("card:"):
            chapters.append((sc[1], sc[0].split(":")[2].title()))
    for fi in frames:
        tt = fi / FPS
        sc = next((s for s in scenes if s[1] <= tt < s[2]), scenes[-1])
        name, s0, s1 = sc
        lt = tt - s0
        credit = None
        if name == "open":
            if tt < seg["o3"][0] + 0.55:
                fr = wv.ken_burns(old, tt, seg["o3"][0] + 0.55)
                fr = (fr.astype(np.float32) * ease(tt / 1.2)).astype(np.uint8)
                band = np.exp(-((np.arange(H) - H / 2) / 230.0) ** 2).astype(np.float32)
                fr = (fr.astype(np.float32) * (1 - 0.55 * band[:, None, None])).astype(np.uint8)
                dust.draw(fr, tt)
                blit(fr, S["archive"], 40, H - S["archive"].shape[0] - 20, 0.85)
                if tt > seg["o1"][0]:
                    slam(fr, S["date"], W / 2, H / 2 - 40, tt - seg["o1"][0], 99)
                if tt > seg["o2"][0]:
                    center_blit(fr, S["lisbon"], W / 2, H / 2 + 90, ease((tt - seg["o2"][0]) / 0.5))
            elif tt < seg["o4"][0]:
                fr = np.zeros((H, W, 3), np.uint8) + 8
                tl = tt - (seg["o3"][0] + 0.55)
                shake = 14 * math.exp(-tl * 6) * math.sin(tl * 60)
                center_blit(fr, S["cancel"], W / 2 + shake, H / 2, 1 - ease((tt - seg["o4"][0] + 0.5) / 0.5))
            else:
                p = (tt - seg["o4"][0]) / (s1 - seg["o4"][0])
                c = terrain.px(-8.0, 37.0) + (terrain.px(-6.5, 33.0) - terrain.px(-8.0, 37.0)) * ease_io(p)
                Hm, fwd = terrain.camera(c, 900 + 300 * p, 0.6, 0.1)
                fr = (terrain.render(Hm, fwd).astype(np.float32) * (0.42 * ease((tt - seg["o4"][0]) / 0.8))).astype(np.uint8)
                half = at("o4", "and this")
                if tt < half:
                    slam(fr, S["years"], W / 2, H / 2, tt - seg["o4"][0], half - seg["o4"][0])
                else:
                    slam(fr, S["back"], W / 2, H / 2, tt - half, s1 - half, 0.25)
        elif name == "title":
            p = lt / (s1 - s0)
            Hm, fwd = terrain.camera(wide_c, 2600 - 200 * p, 0.2, -0.25)
            fr = (terrain.render(Hm, fwd).astype(np.float32) * 0.55).astype(np.uint8)
            slam(fr, S["t1"], W / 2, H / 2 - 40, lt, s1 - s0)
            if lt > 0.35:
                center_blit(fr, S["t2"], W / 2, H / 2 + 160, ease((lt - 0.35) / 0.4) * (1 - ease((tt - s1 + 0.4) / 0.4)))
            if lt < 0.12:
                fr = cv2.addWeighted(fr, 0.4, np.full_like(fr, 255), 0.6, 0)
        elif name == "menu":
            fr = menu_frame(tt, base, menu_cues)
        elif name.startswith("card:"):
            _, num, title, ph = name.split(":")
            fr = card_frame(lt, s1 - s0, num, title, photos.get(ph), dust, base)
            credit = ph
        elif name == "map":
            fr = ms.draw(tt, s_at(tt), map_cam(tt))
            if tt > T_count:
                p1 = ease((tt - T_count) / 1.6)
                blit(fr, wv.counter_panel(f"{int(7824 * p1):,} KM", "TOTAL DISTANCE"), 60, 120, ease((tt - T_count) / 0.3))
                tc2 = at("m4", "four thousand")
                if tt > tc2:
                    p2 = ease((tt - tc2) / 1.4)
                    blit(fr, wv.counter_panel(f"{int(4341 * p2):,} KM", "AGAINST THE CLOCK"), 60, 380,
                         ease((tt - tc2) / 0.3))
        elif name == "day":
            fr = day_frame(tt, base, day_cues)
        elif name == "prof":
            fr = wv.profile_frame(tt, ep, prof_cues, base)
            if tt > at("p2", "rest day"):
                a = ease((tt - at("p2", "rest day")) / 0.4)
                spr = text_sprite("REST DAY · AGADIR · 17 JAN", font("cond", 44), fill=(255, 255, 255))[0]
                st = ep["stages"]
                i = [s["stage"] for s in st].index("REST DAY")
                step = (W - 120 - 150) / len(st)
                cx = 150 + step * (i + 0.5)
                cv2.line(fr, (int(cx), 905), (int(cx), 935), (255, 255, 255), 3, cv2.LINE_AA)
                center_blit(fr, spr, cx, 965, a)
        elif name == "mara":
            fr = mara_frame(lt, ms, terrain, {k: v - s0 for k, v in mara_cues.items()})
        elif name == "cats":
            fr = cats_frame(tt, base, cat_cues, photos.get("ep_jump"))
            credit = "ep_jump"
        elif name == "win":
            fr = win_frame(tt, base, win_cues, dust)
        elif name == "comp":
            fr = wv.compare_frame(tt, comp_cues, base, S)
        elif name == "fav":
            fr = fav_frame(tt, base, fav_cues)
        else:
            fr = end_frame(lt, terrain, dust, S)
        # tranziții: intrare/ieșire scurtă din negru între scene
        fade = ease(lt / 0.25) * (1 - ease((tt - s1 + 0.2) / 0.2))
        if name not in ("open",) and fade < 1:
            fr = (fr.astype(np.float32) * fade).astype(np.uint8)
        if tt > total - 0.8:
            fr = (fr.astype(np.float32) * (1 - ease((tt - total + 0.8) / 0.8))).astype(np.uint8)
        if credit and credit in credit_spr:
            blit(fr, credit_spr[credit], 40, H - credit_spr[credit].shape[0] - 16, 0.8)
        if name not in ("open", "title", "end") and not name.startswith("card:"):
            blit(fr, brand, W - brand.shape[1] - 50, H - brand.shape[0] - 26, 0.75)
        fr = wv.grade(fr, grain, tt)
        if stills:
            cv2.imwrite(f"/tmp/ep_{tt:06.1f}.jpg", cv2.cvtColor(cv2.resize(fr, (960, 540)), cv2.COLOR_RGB2BGR))
            continue
        proc.stdin.write(fr.tobytes())
    info = {"duration": round(total, 1), "chapters": chapters, "scenes": [(s[0], round(s[1], 1)) for s in scenes],
            "seg": {k: (round(v[0], 2), round(v[1], 2)) for k, v in seg.items()}}
    if stills:
        return info
    proc.stdin.close()
    proc.wait()

    # 5) mixaj
    n = int(total * SR)
    bed = music.generate("sunset_synth", total + 1, seed)[:n]
    bed = np.pad(bed, (0, max(0, n - len(bed))))
    gain = np.ones(n, np.float32) * 0.45

    def ramp(t0, t1, v):
        gain[int(t0 * SR):int(t1 * SR)] = v
    ramp(0, T_title, 0.0)
    m0, m1 = scene_span("mara")
    ramp(m0, m1, 0.2)
    ramp(comp_cues["bikes"] + 0.2, seg["c4"][0], 0.0)
    k = int(0.3 * SR)
    gain = np.convolve(gain, np.ones(k) / k, "same")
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
    bank = {"impact": wv.sfx_impact(), "whoosh": wv.sfx_whoosh(), "riser": wv.sfx_riser(), "tick": wv.sfx_tick()}
    for st, kind in sfx:
        s = bank[kind]
        a = int(st * SR)
        if 0 <= a < n:
            fx[a:a + len(s)] += s[:n - a] * (0.6 if kind == "tick" else 1.0)
    a, b = int(m0 * SR), int(m1 * SR)
    dr = wv.sfx_drone((b - a) / SR + 0.1)
    fx[a:b] += dr[:b - a]
    mix = np.tanh((music_t + voice + fx * 0.7) * 1.05)
    wav = tmp / "mix.wav"
    audio.write_wav(wav, mix)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(vid), "-i", str(wav), "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out_path)], check=True)
    if preview_path:                                   # variantă mai mică pentru Telegram (limita de 50 MB)
        kbps = int(38e6 * 8 / total / 1000) - 130
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(out_path), "-vf", "scale=1280:720",
                        "-c:v", "libx264", "-preset", "veryfast", "-b:v", f"{kbps}k", "-maxrate", f"{int(kbps * 1.3)}k",
                        "-bufsize", f"{kbps * 2}k", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
                        str(preview_path)], check=True)
    info["credits"] = credits
    return info


def description(info):
    def ts(s):
        s = int(s)
        return f"{s // 60}:{s % 60:02d}"
    lines = ["Dakar 2027 goes back to Africa for the first time in 20 years. The route from Portugal to Morocco, "
             "how a day works, the marathon stages, the machines, last year's 2-second finish and the favourites.",
             "", "0:00 Intro"]
    for t0, name in info["chapters"]:
        lines.append(f"{ts(t0)} {name}")
    lines += ["", "Sources:"] + [f"• {s}" for s in SOURCES]
    lines += ["", "Photos (Wikimedia Commons):", "• Paris–Dakar 1990 archive: Fastestkid, CC BY-SA 4.0"]
    for nm, c in (info.get("credits") or {}).items():
        lines.append(f"• {c['author']}, {c['license']} – {c['page']}")
    lines += ["", "#Dakar #Dakar2027 #DakarRally #RallyRaid #motorsport"]
    return "\n".join(lines)


def thumbnail(out):
    """Copertă YouTube 1280x720: hartă 3D + titlu mare."""
    from .terrain3d import Terrain
    T = Terrain()
    Hm, fwd = T.camera(T.px(-8.0, 32.0), 1500, 0.5, 0.15)
    fr = T.render(Hm, fwd)
    fr = (fr.astype(np.float32) * 0.75).astype(np.uint8)
    grad = np.linspace(1, 0, W, dtype=np.float32) ** 1.5
    fr = (fr.astype(np.float32) * (1 - 0.7 * grad[None, :, None])).astype(np.uint8)
    a = text_sprite("DAKAR", font("display", 300))[0]
    b = text_sprite("2027", font("display", 300), fill=ACC)[0]
    c = text_sprite("BACK TO AFRICA", font("display", 120), fill=(255, 255, 255), stroke=4, stroke_fill=(0, 0, 0))[0]
    blit(fr, a, 70, 60)
    blit(fr, b, 70, 340)
    im = Image.fromarray(fr).convert("RGBA")
    from .render import slant_label
    slant_label(im, 110, 790, "EXPLAINED", font("cond", 90), ACC, h=130, pad=40)
    fr = np.asarray(im.convert("RGB")).copy()
    blit(fr, c, 900, 870)
    Image.fromarray(fr).resize((1280, 720), Image.LANCZOS).save(out, quality=92)
    return out

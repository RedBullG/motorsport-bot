"""Episod YouTube (16:9): „Monte Carlo 2027 Explained” – noua eră WRC, traseul pe harta 3D a Alpilor,
de ce e greu, etapele, echipele, recordurile, cine poate câștiga. Fapte verificate: vezi SOURCES."""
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
from .render import font
from .wow_video import (ACC, FPS, H, RED, SR, W, Dust, MapScene, blit, center_blit, ease, ease_io, slam, text_sprite)

VOICE = os.environ.get("EP_VOICE") or "kokoro:am_fenrir"
ICE = (150, 205, 255)
TITLE = "Monte Carlo 2027 Explained: WRC's New Era | Route, Turini, Teams & Favourites"

SOURCES = [
    "2027 itinerary (stages, km, times): Automobile Club de Monaco press release, 8 Sep 2026 (provisional)",
    "Power Stage via Col de Turini, 2026 winner: Visit Monaco / ACM",
    "WRC27 regulations (€345,000 cost cap, ~300 hp, space frame): FIA / Motorsport.com",
    "Lancia's return to the top class: Autosport (15 Dec 2026)",
    "2027 top-class line-ups incl. Project Rally One, Skoda/Toksport: Autosport (21 Dec 2026); Hyundai plans: DirtFish",
    "Toyota 2027 line-ups: Toyota Gazoo Racing announcement (3 Nov 2026)",
    "2026 drivers' title (Evans): Toyota Gazoo Racing / Autosport",
    "Monte Carlo records (Ogier 10, Loeb 8): ACM; Ouest-France results list",
    "Relief: AWS Terrain Tiles (public data)",
]

MAP = [
    {"name": "MONACO", "lat": 43.738, "lon": 7.425, "label": "START · 21 JAN", "side": "right"},
    {"name": "COL DE BLEINE", "lat": 43.865, "lon": 6.805, "label": "SS1", "side": "right"},
    {"name": "CLUMANC", "lat": 44.03, "lon": 6.39, "label": "SS2", "side": "left"},
    {"name": "SEYNE", "lat": 44.35, "lon": 6.36, "label": "SS3 · NIGHT", "side": "right", "col": ICE},
    {"name": "GAP", "lat": 44.56, "lon": 6.08, "label": "THE HUB", "side": "right"},
    {"name": "", "lat": 44.70, "lon": 5.90, "skip_label": True, "line": (110, 190, 255)},
    {"name": "FRIDAY LOOP", "lat": 44.86, "lon": 5.85, "label": "DÉVOLUY", "side": "up", "line": (110, 190, 255),
     "col": (110, 190, 255)},
    {"name": "", "lat": 44.80, "lon": 6.07, "skip_label": True, "line": (110, 190, 255)},
    {"name": "GAP", "lat": 44.56, "lon": 6.08, "skip_label": True, "line": (110, 190, 255)},
    {"name": "", "lat": 44.29, "lon": 5.59, "skip_label": True, "line": (255, 140, 60)},
    {"name": "SATURDAY LOOP", "lat": 44.57, "lon": 5.27, "label": "DRÔME", "side": "left", "line": (255, 140, 60),
     "col": (255, 140, 60)},
    {"name": "", "lat": 44.54, "lon": 5.65, "skip_label": True, "line": (255, 140, 60)},
    {"name": "GAP", "lat": 44.56, "lon": 6.08, "skip_label": True, "line": (255, 140, 60)},
    {"name": "CLUMANC", "lat": 44.03, "lon": 6.39, "skip_label": True},
    {"name": "COL DE BLEINE", "lat": 43.865, "lon": 6.805, "skip_label": True},
    {"name": "COL DE TURINI", "lat": 43.978, "lon": 7.39, "label": "POWER STAGE", "side": "right", "col": RED,
     "line": RED},
    {"name": "MONACO", "lat": 43.738, "lon": 7.425, "label": "FINISH · 24 JAN", "side": "left", "skip_label": True},
]

DAYS = [("THU 21", 66.19, ["COL DE BLEINE / AIGLUN · 21.41", "CLUMANC / LAMBRUISSE · 20.98",
                           "ESCLANGON / SEYNE · 23.80 (NIGHT)"]),
        ("FRI 22", 100.76, ["AGNIÈRES / PELLAFOL · 17.33 ×2", "LA SALLE / CÔTES-DE-CORPS · 14.37 ×2",
                            "SAINT-MAURICE / AUBESSAGNE · 18.68 ×2"]),
        ("SAT 23", 112.74, ["LABOREL / MONTAUBAN · 18.53 ×2", "ST-NAZAIRE / LA MOTTE · 22.00 ×2",
                            "LA BÂTIE / SIGOTTIER · 15.84 ×2"]),
        ("SUN 24", 65.84, ["CLUMANC / LAMBRUISSE · 20.98", "COL DE BLEINE / AIGLUN · 21.41",
                           "LA BOLLÈNE / MOULINET · 23.45 · POWER STAGE"])]

SCRIPT = [
    ("open", "o1", "Col de Turini. Sixteen hundred metres up, in the mountains above Monaco.", 0.5),
    ("open", "o2", "In January, this road can be dry in one corner, and covered in ice in the next.", 0.6),
    ("open", "o3", "This is the Monte Carlo Rally, the oldest rally in the championship. And this year, it opens a "
                   "whole new era.", 0.3),
    ("title", None, None, 2.6),
    ("menu", "i1", "In the next few minutes: the new era, the route, why Monte Carlo is so hard, the teams, and who "
                   "can win.", 0.6),

    ("card:01:THE NEW ERA:mc_newera", None, None, 2.2),
    ("era", "n1", "From twenty twenty-seven, the top cars are built to a cost cap of three hundred and forty-five "
                  "thousand euros.", 0.3),
    ("era", "n2", "Around three hundred horsepower, a tubular space-frame chassis, and parts shared with Rally2 "
                  "cars.", 0.3),
    ("era", "n3", "The goal: cheaper cars, and more teams fighting at the front.", 0.3),
    ("era", "n4", "And one of them is Lancia, fighting for outright wins for the first time since nineteen "
                  "ninety-three.", 0.8),

    ("card:02:THE ROUTE:mc_route", None, None, 2.2),
    ("map", "r1", "The rally starts in Monaco on Thursday, the twenty-first of January, and heads straight into the "
                  "mountains for three stages, the last one in the dark.", 0.3),
    ("map", "r2", "Then everything revolves around Gap, with two days of loops: on Friday in the Dévoluy, on "
                  "Saturday in the Drôme.", 0.3),
    ("map", "r3", "On Sunday, the crews head back towards Monaco, with the Power Stage over the famous Col de "
                  "Turini.", 0.3),
    ("map", "r4", "Eighteen stages. Three hundred and forty-five kilometres against the clock.", 0.8),

    ("card:03:WHY IT'S SO HARD:mc_hard", None, None, 2.2),
    ("hard", "h1", "Monte Carlo is mostly tarmac. But in January, a mountain road can go from dry, to wet, to ice "
                   "and snow, within a single stage.", 0.3),
    ("hard", "h2", "So the big decision is the tyres, chosen long before the stage starts. Pick the wrong ones, and "
                   "you can lose minutes.", 0.3),
    ("hard", "h3", "And some stages run at night, with ice hiding in the dark.", 0.8),

    ("card:04:STAGE BY STAGE:mc_stages", None, None, 2.2),
    ("days", "s1", "Thursday: three stages, sixty-six kilometres. Friday and Saturday: two loops each, more than a "
                   "hundred kilometres a day.", 0.3),
    ("days", "s2", "The longest stage is Esclangon to Seyne-les-Alpes, almost twenty-four kilometres, at night.", 0.3),
    ("days", "s3", "And on Sunday, it all ends with the Power Stage, where extra points are on offer.", 0.5),
    ("turini", "u1", "The Power Stage climbs from La Bollène over the Col de Turini, at sixteen hundred and seven "
                     "metres, and drops down to Moulinet.", 0.3),
    ("turini", "u2", "Hairpin after hairpin, with the first bonus points of the season on the line.", 0.8),

    ("card:05:THE TEAMS:mc_teams", None, None, 2.2),
    ("teams", "t1", "Toyota arrives with two teams and two different cars.", 0.2),
    ("teams", "t2", "The new GR Celica, for world champion Elfyn Evans, Oliver Solberg and Sami Pajari.", 0.3),
    ("teams", "t3", "And the GR Yaris, for Takamoto Katsuta and two returning champions: Kalle Rovanperä and Ott "
                    "Tänak.", 0.4),
    ("teams", "t4", "Lancia brings two Ypsilons, for Yohan Rossel and Nikolay Gryazin. M-Sport Ford runs the "
                    "Fiesta, and newcomers Project Rally One bring Stéphane Lefebvre and Léo Rossel.", 0.3),
    ("teams", "t5", "And Hyundai? There's no official Hyundai team this year. Thierry Neuville and Adrien Fourmaux "
                    "are expected in Rally2 cars, run by private teams.", 0.3),
    ("teams", "t6", "And Skoda returns to the top class too, with Toksport, but its Fabia is only expected later in "
                    "the season.", 0.8),

    ("card:06:THE RECORDS:mc_records", None, None, 2.2),
    ("rec", "x1", "First held in nineteen eleven, this is the ninety-fifth edition of the rally.", 0.3),
    ("rec", "x2", "The king of Monte Carlo is Sébastien Ogier, with ten wins. Sébastien Loeb has eight.", 0.8),

    ("card:07:WHO CAN WIN:mc_win", None, None, 2.2),
    ("win", "w1", "So, who wins? Elfyn Evans starts as world champion. Oliver Solberg won here last year, the "
                  "first Swede to do it since nineteen seventy-one.", 0.3),
    ("win", "w2", "Rovanperä and Tänak are back. And with new cars, it's a blank page for everyone.", 0.8),

    ("end", "e1", "The Monte Carlo Rally starts on the twenty-first of January. Who's your pick? Tell us in the "
                  "comments, and subscribe for the new WRC season.", 0.3),
]


# ------------------------------------------------------------------ scene
def era_frame(t, base, cues):
    fr = base.copy()
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((150, 110), "WRC27 · THE NEW RULES", font=font("cond", 56), fill=ACC + (255,))
    cards = [("€345,000", "COST CAP PER CAR", cues["cap"]), ("~300 HP", "POWER", cues["hp"]),
             ("SPACE FRAME", "TUBULAR CHASSIS", cues["frame"]), ("RALLY2 PARTS", "SHARED COMPONENTS", cues["parts"])]
    for i, (big, sub, tc) in enumerate(cards):
        p = ease((t - tc) / 0.45)
        if p <= 0:
            continue
        a = int(255 * p)
        x = 150 + (i % 2) * 820
        y = 220 + (i // 2) * 270 + 40 * (1 - p)
        d.rounded_rectangle([x, y, x + 780, y + 230], 24, fill=(14, 14, 16, int(215 * p)), outline=ACC + (a,), width=3)
        d.text((x + 40, y + 30), big, font=font("display", 110), fill=ACC + (a,))
        d.text((x + 44, y + 160), sub, font=font("cond", 42), fill=(230, 226, 220, a))
    if t > cues["lancia"]:
        p = ease((t - cues["lancia"]) / 0.5)
        a = int(255 * p)
        d.rounded_rectangle([150, 760, 1770, 930], 24, fill=(110, 16, 24, int(230 * p)))
        d.text((200, 772), "LANCIA IS BACK", font=font("display", 100), fill=(255, 255, 255, a))
        d.text((1720, 790), "FIGHTING FOR WINS", font=font("cond", 46), fill=(255, 220, 200, a), anchor="ra")
        d.text((1720, 852), "FIRST TIME SINCE 1993", font=font("cond", 46), fill=(255, 220, 200, a), anchor="ra")
    blit(fr, np.asarray(img), 0, 0)
    return fr


def hard_frame(t, base, cues, dust, photo):
    fr = wv.ken_burns(photo, t - cues["start"], 30, 1.0, 1.07) if photo is not None else base.copy()
    fr = (fr.astype(np.float32) * 0.33).astype(np.uint8)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((150, 110), "ONE STAGE · FOUR SURFACES", font=font("cond", 56), fill=ICE + (255,))
    segs = [("DRY", (120, 120, 126)), ("WET", (70, 110, 160)), ("ICE", (170, 215, 255)), ("SNOW", (245, 247, 250))]
    x0, x1, y = 150, 1770, 430
    p = ease_io((t - cues["road"]) / 2.4)
    seg_w = (x1 - x0) / 4
    for i, (lab, col) in enumerate(segs):
        sx = x0 + i * seg_w
        q = min(1.0, max(0.0, (p * 4) - i))
        if q <= 0:
            continue
        d.rectangle([sx, y, sx + seg_w * q, y + 90], fill=col + (255,))
        if q > 0.6:
            d.text((sx + seg_w / 2, y + 140), lab, font=font("display", 70), fill=col + (255,), anchor="mm")
    if p > 0:
        cx = x0 + (x1 - x0) * p
        d.ellipse([cx - 20, y + 25, cx + 20, y + 65], fill=(255, 255, 255, 255))
    if t > cues["tyres"]:
        a = int(255 * ease((t - cues["tyres"]) / 0.4))
        d.text((150, 620), "THE TYRE GAMBLE", font=font("display", 90), fill=(255, 255, 255, a))
        d.text((150, 730), "Chosen long before the stage. The wrong pick can cost minutes.",
               font=font("body_med", 44), fill=(225, 222, 216, a))
    if t > cues["night"]:
        a = int(255 * ease((t - cues["night"]) / 0.4))
        d.rounded_rectangle([150, 840, 980, 930], 20, fill=(10, 16, 30, int(a * 0.9)), outline=ICE + (a,), width=3)
        d.text((190, 855), "NIGHT STAGES · HIDDEN ICE", font=font("cond", 52), fill=ICE + (a,))
    blit(fr, np.asarray(img), 0, 0)
    if t > cues["night"]:
        dust.draw(fr, t, 0.9)                         # ca o ninsoare ușoară
    return fr


def days_frame(t, base, cues):
    fr = base.copy()
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((150, 110), "345.53 KM AGAINST THE CLOCK · 18 STAGES", font=font("cond", 56), fill=ACC + (255,))
    mx = 112.74
    for i, (day, km, stages) in enumerate(DAYS):
        tc = cues["start"] + i * 0.7
        p = ease((t - tc) / 0.8)
        if p <= 0:
            continue
        y = 210 + i * 170
        a = int(255 * min(1, p * 1.5))
        d.text((150, y + 10), day, font=font("display", 76), fill=(255, 255, 255, a))
        wbar = 560 * km / mx * p
        night = i == 0 and t > cues["longest"]
        d.rectangle([420, y + 22, 420 + wbar, y + 92], fill=ACC + (a,))
        d.text((420 + wbar + 20, y + 30), f"{km:.2f} KM", font=font("cond", 50), fill=(255, 255, 255, a))
        for k, st in enumerate(stages):
            hl = (night and k == 2) or (i == 3 and k == 2 and t > cues["power"])
            col = ICE if (night and k == 2) else RED if hl else (190, 186, 180)
            d.text((1270, y + 4 + k * 40), st, font=font("cond", 32 if not hl else 34), fill=col + (a,))
    if t > cues["power"]:
        a = int(255 * ease((t - cues["power"]) / 0.4))
        d.text((150, 880), "POWER STAGE: BONUS POINTS FOR THE FASTEST · VIA COL DE TURINI", font=font("cond", 40),
               fill=RED + (a,))
    blit(fr, np.asarray(img), 0, 0)
    return fr


TEAMS = [("TOYOTA RACING", "GR CELICA", ["ELFYN EVANS", "OLIVER SOLBERG", "SAMI PAJARI"], (220, 30, 40)),
         ("GAZOO RACING", "GR YARIS", ["TAKAMOTO KATSUTA", "KALLE ROVANPERÄ", "OTT TÄNAK"], (235, 235, 240)),
         ("LANCIA", "YPSILON", ["YOHAN ROSSEL", "NIKOLAY GRYAZIN"], (30, 90, 200)),
         ("M-SPORT FORD", "FIESTA", ["MCERLEAN · ARMSTRONG · VIRVES"], (40, 120, 220)),
         ("PROJECT RALLY ONE", "NEW TEAM", ["LEFEBVRE · L. ROSSEL"], (240, 170, 60)),
         ("HYUNDAI", "NO OFFICIAL TEAM", ["NEUVILLE · FOURMAUX EXPECTED IN RALLY2 CARS"], (150, 150, 160)),
         ("SKODA", "LATER IN 2027", ["TOKSPORT · SUNINEN · SARRAZIN"], (80, 190, 110))]


def teams_frame(t, base, cues):
    fr = base.copy()
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((150, 100), "THE 2027 TOP CLASS · PROVISIONAL", font=font("cond", 52), fill=ACC + (255,))
    y = 190
    for i, (team, car, drivers, col) in enumerate(TEAMS):
        tc = cues[i]
        p = ease((t - tc) / 0.45)
        h = 100 + 40 * len(drivers) if i < 2 else 64
        if p > 0:
            a = int(255 * p)
            x = 150 + 60 * (1 - p)
            d.rounded_rectangle([x, y, x + 1620, y + h - 14], 20, fill=(14, 14, 16, int(215 * p)))
            d.rectangle([x, y, x + 14, y + h - 14], fill=col + (a,))
            if i < 2:
                d.text((x + 50, y + 18), team, font=font("display", 62), fill=(255, 255, 255, a))
                d.text((x + 1580, y + 26), car, font=font("cond", 50), fill=col + (a,), anchor="ra")
            else:
                d.text((x + 50, y + 4), team, font=font("display", 44), fill=(255, 255, 255, a))
                d.text((x + 1580, y + 10), car, font=font("cond", 36), fill=col + (a,), anchor="ra")
                x += 480
            if i < 2:
                for k, dr in enumerate(drivers):
                    d.text((x + 54, y + 86 + k * 40), dr, font=font("cond", 36), fill=(220, 216, 210, a))
            else:
                d.text((x + 54, y + 14), " · ".join(drivers), font=font("cond", 30), fill=(220, 216, 210, a))
        y += h
    blit(fr, np.asarray(img), 0, 0)
    return fr


def rec_frame(t, base, cues):
    fr = base.copy()
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    items = [("1911", "FIRST EDITION", ACC, cues["first"]), ("95th", "EDITION IN 2027", ACC, cues["ed"]),
             ("10", "WINS · SÉBASTIEN OGIER", RED, cues["ogier"]), ("8", "WINS · SÉBASTIEN LOEB", (220, 220, 225),
                                                                    cues["loeb"])]
    for i, (big, lab, col, tc) in enumerate(items):
        p = ease((t - tc) / 0.4)
        if p <= 0:
            continue
        a = int(255 * p)
        x = 150 + (i % 2) * 830
        y = 170 + (i // 2) * 420
        sc = 1 + 0.25 * (1 - ease((t - tc) / 0.3))
        f = font("display", int(220 * sc))
        d.text((x, y), big, font=f, fill=col + (a,))
        d.text((x + 6, y + 260), lab, font=font("cond", 50), fill=(235, 232, 226, a))
    blit(fr, np.asarray(img), 0, 0)
    return fr


WINNERS = [("ELFYN EVANS", "TOYOTA · GR CELICA", "2026 WORLD CHAMPION", (220, 30, 40)),
           ("OLIVER SOLBERG", "TOYOTA · GR CELICA", "2026 MONTE CARLO WINNER", (220, 30, 40)),
           ("KALLE ROVANPERÄ", "TOYOTA · GR YARIS", "2× WORLD CHAMPION · RETURNS", (235, 235, 240)),
           ("OTT TÄNAK", "TOYOTA · GR YARIS", "2019 WORLD CHAMPION · RETURNS", (235, 235, 240))]


def win_frame(t, base, cues):
    fr = base.copy()
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((150, 110), "WHO CAN WIN", font=font("cond", 56), fill=ACC + (255,))
    y = 200
    for i, (name, team, note, col) in enumerate(WINNERS):
        p = ease((t - cues[i]) / 0.45)
        if p > 0:
            a = int(255 * p)
            x = 150 + 80 * (1 - p)
            d.rounded_rectangle([x, y, x + 1620, y + 140], 18, fill=(14, 14, 16, int(215 * p)))
            d.rectangle([x, y, x + 14, y + 140], fill=col + (a,))
            d.text((x + 50, y + 22), name, font=font("display", 78), fill=(255, 255, 255, a))
            d.text((x + 1580, y + 28), team, font=font("cond", 44), fill=col + (a,), anchor="ra")
            d.text((x + 1580, y + 88), note, font=font("cond", 34), fill=(205, 200, 195, a), anchor="ra")
        y += 160
    if t > cues[4]:
        a = int(255 * ease((t - cues[4]) / 0.4))
        d.text((W / 2, 905), "NEW CARS · A BLANK PAGE FOR EVERYONE", font=font("cond", 50), fill=ACC + (a,), anchor="mm")
    blit(fr, np.asarray(img), 0, 0)
    return fr


TURINI = [(7.336, 43.994, "LA BOLLÈNE"), (7.362, 43.986, None), (7.392, 43.978, "COL DE TURINI"),
          (7.405, 43.962, None), (7.415, 43.944, "MOULINET")]


def turini_frame(t, terrain, cues, cache):
    c = terrain.px(7.37, 44.005)
    cam = (c, 215 - 25 * ease_io(t / 14), 0.6, -0.45 + 0.05 * t)
    Hm, fwd = terrain.camera(*cam)
    fr = terrain.render(Hm, fwd)
    pts = [terrain.px(lo, la) for lo, la, _ in TURINI]
    dense = []
    for a, b in zip(pts[:-1], pts[1:]):
        for k in range(20):
            dense.append(a + (b - a) * k / 20)
    dense.append(pts[-1])
    p = ease_io((t - cues["draw"]) / 4.0)
    n = max(1, int(len(dense) * p))
    S = [terrain.to_screen(q, Hm, fwd) for q in dense[:n]]
    glow = np.zeros((H // 4, W // 4, 3), np.uint8)
    for a, b in zip(S[:-1], S[1:]):
        cv2.line(fr, tuple(map(int, a)), tuple(map(int, b)), (255, 120, 110), 8, cv2.LINE_AA)
        cv2.line(glow, (int(a[0]) // 4, int(a[1]) // 4), (int(b[0]) // 4, int(b[1]) // 4), RED, 4, cv2.LINE_AA)
    fr = cv2.add(fr, cv2.resize(cv2.GaussianBlur(glow, (0, 0), 3), (W, H)))
    for j, ((lo, la, nm), q) in enumerate(zip(TURINI, pts)):
        if not nm:
            continue
        x, y = terrain.to_screen(q, Hm, fwd)
        idx = j * 20
        if idx > n:
            continue
        cv2.circle(fr, (int(x), int(y)), 12, (255, 255, 255), -1, cv2.LINE_AA)
        if nm not in cache:
            cache[nm] = text_sprite(nm, font("cond", 50), stroke=4, stroke_fill=(20, 16, 12))[0]
        spr = cache[nm]
        if nm == "LA BOLLÈNE":
            blit(fr, spr, x - spr.shape[1] + 6, y - spr.shape[0] / 2 - 14)
        elif nm == "COL DE TURINI":
            blit(fr, spr, x - spr.shape[1] / 2, y - spr.shape[0] - 6)
        else:
            blit(fr, spr, x + 10, y - spr.shape[0] / 2 - 14)
    if t > cues["alt"]:
        q = ease((t - cues["alt"]) / 1.3)
        blit(fr, wv.counter_panel(f"{int(1607 * q):,} M", "COL DE TURINI", accent=ICE), 60, H - 370,
             ease((t - cues["alt"]) / 0.3))
    if t > cues["ps"]:
        blit(fr, wv.counter_panel("23.45 KM", "POWER STAGE · SUNDAY", accent=RED), 60, H - 620,
             ease((t - cues["ps"]) / 0.3))
    return fr


# ------------------------------------------------------------------ montaj
def make(out_path, preview_path=None, stills=None, seed=21):
    from .longform import _speak
    from .terrain3d import Terrain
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
    cur[2] = max(t + 6.0, seg["e1"][0] + 15.0)      # ecran final de ~15 s (loc pentru elementele YouTube)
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

    terrain = Terrain(name="dem_alps", palette="alps", k=0.012, slope_gain=2.2)
    ms = MapScene(terrain, {"map": MAP}, sea_path=[], label_scale=0.85)
    dust = Dust()
    base = np.zeros((H, W, 3), np.uint8)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    g = np.exp(-(((xx - W * 0.75) / 900) ** 2 + ((yy - H * 0.2) / 600) ** 2))
    base[:] = np.clip(12 + g[..., None] * np.array((90, 140, 220)) * 0.22, 0, 255).astype(np.uint8)
    for k in range(-H, W, 70):
        cv2.line(base, (k, H), (k + int(H * 0.6), 0), (18, 19, 22), 2)
    photos = {}
    for sc in scenes:
        if sc[0].startswith("card:"):
            nm = sc[0].split(":")[3]
            photos[nm] = photo_bg(nm)
    photos["mc_hard"] = photos.get("mc_hard") if photos.get("mc_hard") is not None else photo_bg("mc_hard")
    credits = {}
    try:
        credits = {k: v for k, v in json.load(open(PH / "credits.json")).items() if k.startswith("mc_")}
    except Exception:
        pass

    S = {
        "turini": text_sprite("COL DE TURINI", font("display", 170), tracking=6)[0],
        "alt": text_sprite("1,607 M · ABOVE MONACO", font("cond", 64), fill=ICE)[0],
        "dry": text_sprite("DRY", font("display", 150), fill=(230, 230, 230))[0],
        "ice": text_sprite("ICE", font("display", 150), fill=ICE)[0],
        "oldest": text_sprite("THE OLDEST RALLY IN THE CHAMPIONSHIP", font("cond", 60), fill=ACC)[0],
        "era": text_sprite("A NEW ERA", font("display", 200), fill=ICE, tracking=8)[0],
        "t1": text_sprite("MONTE CARLO", font("display", 220), tracking=6)[0],
        "t1b": text_sprite("2027", font("display", 220), fill=ICE, tracking=6)[0],
        "t2": text_sprite("E X P L A I N E D", font("cond", 70), fill=ACC)[0],
        "start": text_sprite("21 JANUARY · MONACO", font("display", 120), shadow=True)[0],
        "pick": text_sprite("WHO'S YOUR PICK? COMMENT BELOW", font("cond", 60), fill=ACC)[0],
        "sub": text_sprite("SUBSCRIBE FOR THE NEW WRC SEASON", font("cond", 46), fill=(220, 220, 225))[0],
    }
    brand = text_sprite(config.HANDLE.upper(), font("cond", 30), fill=(230, 230, 235))[0]
    credit_spr = {nm: text_sprite(f"PHOTO: {c['author'][:40].upper()} / {c['license']}", font("cond", 24),
                                  fill=(190, 186, 180))[0] for nm, c in credits.items()}

    # --- harta: momentele opririlor ---
    T_map, T_map1 = span("map")
    n = len(ms.stops)
    groups = [("r1", [0, 1, 2, 3], ["monaco", "mountains", "three stages", "dark"]),
              ("r2", [4, 5, 6, 7, 8, 9, 10, 11, 12], ["gap", "loops", "friday", "dévoluy", "dévoluy", "saturday",
                                                       "saturday", "drôme", "drôme"]),
              ("r3", [13, 14, 15, 16], ["sunday", "crews", "turini", "turini"])]
    times = [0.0] * n
    for key, idxs, words in groups:
        for j, (i, w) in enumerate(zip(idxs, words)):
            times[i] = at(key, w) + (0.0 if j == 0 else 0.15 * j)
    for i in range(1, n):
        times[i] = max(times[i], times[i - 1] + 0.35)
    times[0] = seg["r1"][0] + 0.2
    stop_s = ms.stop_s

    def s_at(tt):
        if tt <= times[0]:
            return 0.0
        for i in range(n - 1):
            if tt < times[i + 1]:
                f = ease_io((tt - times[i]) / max(0.2, times[i + 1] - times[i]))
                return stop_s[i] + (stop_s[i + 1] - stop_s[i]) * f
        return stop_s[-1]

    monaco = terrain.px(7.425, 43.738)
    wide_c = terrain.px(6.4, 44.25)
    cam_state = {"c": None}
    T_reveal = seg["r3"][0] + seg["r3"][1] + 0.1

    def map_cam(tt):
        head = ms.head_at(s_at(tt))[0]
        if tt < times[0]:
            p = ease_io((tt - T_map) / max(0.5, times[0] - T_map))
            c = wide_c + (monaco + np.array([0, 150]) - wide_c) * p
            return c, 2000 - 1050 * p, 0.3 + 0.28 * p, 0.0
        if tt > T_reveal:
            p = ease_io((tt - T_reveal) / 2.2)
            c0 = cam_state["c"] if cam_state["c"] is not None else head + np.array([0, 140])
            return c0 + (wide_c - c0) * p, 950 + 1050 * p, 0.58 - 0.2 * p, 0.0
        tgt = head + np.array([0, 140])
        c = cam_state["c"]
        c = tgt if c is None else c + (tgt - c) * 0.07
        cam_state["c"] = c
        return c, 950, 0.58, 0.1 * math.sin((tt - T_map) * 0.25)

    menu_cues = [at("i1", w) for w in ("new era", "route", "hard", "teams", "who can")]
    era_cues = {"cap": at("n1", "cost cap"), "hp": at("n2"), "frame": at("n2", "space"), "parts": at("n2", "parts"),
                "lancia": at("n4", "lancia")}
    hard_cues = {"start": span("hard")[0], "road": at("h1", "dry"), "tyres": at("h2", "tyres"), "night": at("h3", "night")}
    day_cues = {"start": seg["s1"][0], "longest": at("s2", "esclangon"), "power": at("s3", "power")}
    team_cues = [at("t1", "two teams"), at("t3", "gr yaris"), at("t4", "lancia"), at("t4", "m-sport"),
                 at("t4", "project"), at("t5", "hyundai"), at("t6", "skoda")]
    team_cues[0] = at("t2", "gr celica")
    rec_cues = {"first": at("x1", "nineteen"), "ed": at("x1", "ninety-fifth"), "ogier": at("x2", "ogier"),
                "loeb": at("x2", "loeb")}
    win_cues = [at("w1", "evans"), at("w1", "oliver"), at("w2", "rovanper"), at("w2", "tänak"), at("w2", "new cars")]
    tur0 = span("turini")[0]
    tur_cues = {"draw": at("u1", "la boll") - tur0, "alt": at("u1", "sixteen") - tur0, "ps": at("u2") - tur0}
    tur_cache = {}
    hard_photo = photos.get("mc_hard") if photos.get("mc_hard") is not None else photo_bg("mc_hard")

    sfx = [(at("o3", "new era"), "impact")]
    T_title, _ = span("title")
    sfx += [(T_title - 0.25, "whoosh"), (T_title, "impact")]
    for sc in scenes:
        if sc[0].startswith("card:"):
            sfx += [(sc[1] - 0.25, "whoosh"), (sc[1] + 0.05, "impact")]
    for k in range(4):
        sfx.append((list(era_cues.values())[k], "tick"))
    sfx += [(era_cues["lancia"], "impact"), (rec_cues["ogier"], "impact"), (tur0 - 0.25, "whoosh"),
            (at("o2", "covered"), "impact"), (at("o1"), "whoosh")]

    vid = tmp / "v.mp4"
    proc = None
    if not stills:
        proc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                                 "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                                 "-crf", "21", "-pix_fmt", "yuv420p", str(vid)], stdin=subprocess.PIPE)
    frames = [int(x * FPS) for x in stills] if stills else range(int(total * FPS))
    if os.environ.get("EP_FAST"):
        frames = range(0, int(total * FPS), 40)
    chapters = [(sc[1], sc[0].split(":")[2].title().replace("'S", "'s")) for sc in scenes if sc[0].startswith("card:")]
    for fi in frames:
        tt = fi / FPS
        sc = next((s for s in scenes if s[1] <= tt < s[2]), scenes[-1])
        name, s0, s1 = sc
        lt = tt - s0
        credit = None
        if name == "open":
            if tt < seg["o2"][0] - 0.2 or hard_photo is None:       # Turini noaptea, pe relief
                p = tt / max(1.0, seg["o2"][0])
                Hm, fwd = terrain.camera(terrain.px(7.39, 43.978), 420 + 140 * p, 0.6, -0.6 + 0.35 * p)
                fr = terrain.render(Hm, fwd).astype(np.float32) * np.array((0.38, 0.46, 0.66)) * ease(tt / 1.5)
                fr = np.clip(fr, 0, 255).astype(np.uint8)
                dust.draw(fr, tt, 1.0)
                if tt > seg["o1"][0]:
                    slam(fr, S["turini"], W / 2, H / 2 - 80, tt - seg["o1"][0], seg["o2"][0] - seg["o1"][0] - 0.1)
                    if tt > at("o1", "sixteen"):
                        center_blit(fr, S["alt"], W / 2, H / 2 + 60, ease((tt - at("o1", "sixteen")) / 0.4) *
                                    (1 - ease((tt - seg["o2"][0] + 0.5) / 0.3)))
            elif tt < seg["o3"][0]:                                     # zăpadă la Turini: DRY -> ICE
                fr = wv.ken_burns(hard_photo, tt - seg["o2"][0], 8, 1.02, 1.12)
                fr = (fr.astype(np.float32) * 0.6).astype(np.uint8)
                dust.draw(fr, tt, 1.0)
                if tt < at("o2", "covered"):
                    slam(fr, S["dry"], W / 2, H / 2 - 40, tt - at("o2", "dry"), at("o2", "covered") - at("o2", "dry"), 0.15)
                else:
                    slam(fr, S["ice"], W / 2, H / 2 - 40, tt - at("o2", "covered"), seg["o3"][0] - at("o2", "covered"))
            else:                                                       # cel mai vechi raliu + „A NEW ERA”
                p = (tt - seg["o3"][0]) / (s1 - seg["o3"][0])
                c = terrain.px(7.5, 43.7) + (terrain.px(6.6, 44.2) - terrain.px(7.5, 43.7)) * ease_io(p)
                Hm, fwd = terrain.camera(c, 1100 + 600 * p, 0.55, -0.2 + 0.2 * p)
                fr = (terrain.render(Hm, fwd).astype(np.float32) * 0.45).astype(np.uint8)
                dust.draw(fr, tt, 0.7)
                if tt < at("o3", "and this"):
                    center_blit(fr, S["oldest"], W / 2, H / 2, ease((tt - seg["o3"][0]) / 0.4) *
                                (1 - ease((tt - at("o3", "and this") + 0.3) / 0.3)))
                if tt > at("o3", "new era"):
                    slam(fr, S["era"], W / 2, H / 2, tt - at("o3", "new era"), s1 - at("o3", "new era"))
        elif name == "title":
            p = lt / (s1 - s0)
            Hm, fwd = terrain.camera(wide_c, 2100 - 200 * p, 0.25, 0.0)
            fr = (terrain.render(Hm, fwd).astype(np.float32) * 0.5).astype(np.uint8)
            slam(fr, S["t1"], W / 2, H / 2 - 175, lt, s1 - s0)
            slam(fr, S["t1b"], W / 2, H / 2 + 75, max(0, lt - 0.15), s1 - s0 - 0.15)
            if lt > 0.4:
                center_blit(fr, S["t2"], W / 2, H / 2 + 250, ease((lt - 0.4) / 0.4) * (1 - ease((tt - s1 + 0.4) / 0.4)))
            if lt < 0.12:
                fr = cv2.addWeighted(fr, 0.4, np.full_like(fr, 255), 0.6, 0)
        elif name == "menu":
            fr = base.copy()
            items = ["THE NEW ERA", "THE ROUTE", "WHY IT'S SO HARD", "THE TEAMS", "WHO CAN WIN"]
            img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            d.text((150, 150), "IN THIS EPISODE", font=font("cond", 56), fill=ICE + (255,))
            for i, it in enumerate(items):
                q = ease((tt - menu_cues[i]) / 0.4)
                if q > 0:
                    y = 280 + i * 140
                    d.text((150 + 60 * (1 - q), y), f"{i + 1:02d}", font=font("display", 100), fill=ACC + (int(255 * q),))
                    d.text((330 + 60 * (1 - q), y + 8), it, font=font("display", 100), fill=(255, 255, 255, int(255 * q)))
            blit(fr, np.asarray(img), 0, 0)
        elif name.startswith("card:"):
            _, num, title, ph = name.split(":")
            fr = card_frame(lt, s1 - s0, num, title, photos.get(ph), dust, base)
            credit = ph
        elif name == "era":
            fr = era_frame(tt, base, era_cues)
        elif name == "map":
            fr = ms.draw(tt, s_at(tt), map_cam(tt))
            if tt > seg["r4"][0]:
                p1 = ease((tt - seg["r4"][0]) / 1.2)
                blit(fr, wv.counter_panel(f"{int(18 * p1)}", "SPECIAL STAGES", accent=ICE), 60, H - 620,
                     ease((tt - seg["r4"][0]) / 0.3))
                tc2 = at("r4", "three hundred")
                if tt > tc2:
                    p2 = ease((tt - tc2) / 1.4)
                    blit(fr, wv.counter_panel(f"{345.53 * p2:.2f} KM", "AGAINST THE CLOCK"), 60, H - 370,
                         ease((tt - tc2) / 0.3))
        elif name == "hard":
            fr = hard_frame(tt, base, hard_cues, dust, photos.get("mc_hard"))
            credit = "mc_hard"
        elif name == "days":
            fr = days_frame(tt, base, day_cues)
        elif name == "turini":
            fr = turini_frame(lt, terrain, tur_cues, tur_cache)
        elif name == "teams":
            fr = teams_frame(tt, base, team_cues)
        elif name == "rec":
            fr = rec_frame(tt, base, rec_cues)
        elif name == "win":
            fr = win_frame(tt, base, win_cues)
        else:
            Hm, fwd = terrain.camera(terrain.px(7.0, 44.0), 1300 + 25 * lt, 0.5, -0.15 + 0.012 * lt)
            fr = (terrain.render(Hm, fwd).astype(np.float32) * 0.42).astype(np.uint8)
            dust.draw(fr, lt, 0.6)
            blit(fr, S["start"], 100, 90, ease(lt / 0.4))
            if lt > 1.0:
                blit(fr, S["pick"], 104, 250, ease((lt - 1.0) / 0.4))
            if lt > 1.8:
                blit(fr, S["sub"], 104, 330, ease((lt - 1.8) / 0.4))
        fade = ease(lt / 0.25) * (1 - ease((tt - s1 + 0.2) / 0.2))
        if name != "open" and fade < 1:
            fr = (fr.astype(np.float32) * fade).astype(np.uint8)
        if tt > total - 0.8:
            fr = (fr.astype(np.float32) * (1 - ease((tt - total + 0.8) / 0.8))).astype(np.uint8)
        if credit and credit in credit_spr:
            blit(fr, credit_spr[credit], 40, H - credit_spr[credit].shape[0] - 16, 0.8)
        wv.draw_subtitle(fr, subs, tt)
        if name not in ("open", "title", "end") and not name.startswith("card:"):
            blit(fr, brand, W - brand.shape[1] - 50, H - brand.shape[0] - 26, 0.75)
        fr = wv.grade(fr, grain, tt)
        if stills:
            cv2.imwrite(f"/tmp/mc_{tt:06.1f}.jpg", cv2.cvtColor(cv2.resize(fr, (960, 540)), cv2.COLOR_RGB2BGR))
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
    gain = np.ones(nsm, np.float32) * 0.45
    gain[:int(T_title * SR)] = 0.18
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
    h0, h1 = span("hard")
    a, b = int(h0 * SR), int(h1 * SR)
    dr = wv.sfx_drone((b - a) / SR + 0.1)
    fx[a:b] += dr[:b - a] * 0.7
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
    lines = ["The 2027 WRC season starts in Monte Carlo with brand-new rules. The new cars, the route through the "
             "French Alps on a 3D map, why Monte Carlo is so hard, the teams, the records and who can win.",
             "", "0:00 Intro"]
    lines += [f"{ts(t0)} {nm}" for t0, nm in info["chapters"]]
    lines += ["", "Sources:"] + [f"• {s}" for s in SOURCES]
    if info.get("credits"):
        lines += ["", "Photos (Wikimedia Commons):"]
        for nm, c in info["credits"].items():
            lines.append(f"• {c['author']}, {c['license']} – {c['page']}")
    lines += ["", "Itinerary and entry list are provisional and may change before the start.",
              "", "#WRC #MonteCarlo #RallyeMonteCarlo #WRC2027 #rally"]
    return "\n".join(lines)


def thumbnail(out):
    from .render import slant_label
    im = Image.open(PH / "mc_hard.jpg").convert("RGB")
    sc = max(W / im.width, H / im.height)
    im = im.resize((int(im.width * sc), int(im.height * sc)), Image.LANCZOS)
    x0, y0 = (im.width - W) // 2, im.height - H
    fr = np.asarray(im.crop((x0, y0, x0 + W, y0 + H))).astype(np.float32)
    grad = np.linspace(1, 0, W, dtype=np.float32) ** 1.2
    fr = np.clip(fr * (1 - 0.75 * grad[None, :, None]) * 0.95, 0, 255).astype(np.uint8)
    blit(fr, text_sprite("MONTE", font("display", 250))[0], 60, 30)
    blit(fr, text_sprite("CARLO", font("display", 250))[0], 60, 280)
    blit(fr, text_sprite("2027", font("display", 190), fill=ICE)[0], 70, 530)
    im2 = Image.fromarray(fr).convert("RGBA")
    slant_label(im2, 110, 830, "EXPLAINED", font("cond", 80), ACC, h=118, pad=36)
    fr = np.asarray(im2.convert("RGB")).copy()
    blit(fr, text_sprite("A NEW ERA", font("display", 130), stroke=5, stroke_fill=(0, 0, 0))[0], 1180, 60)
    Image.fromarray(fr).resize((1280, 720), Image.LANCZOS).save(out, quality=92)
    return out

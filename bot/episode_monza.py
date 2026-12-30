"""CIRCUIT STORIES #2 – Monza (YouTube 16:9, ~13 min). Nașterea în 110 zile, traseele vechi (1922–1954), războiul,
noua Monza din 1955 și bankingul, 1956, Monzanapolis, anii negri, 1971, șicanele, tifosii, surprizele, bankingul azi.
Fapte verificate: vezi SOURCES și data/episodes/monza_research.md. Traseele dinainte de 1955: reconstituiri aproximative."""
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
from .episode_spa import (Route, blur_dark, chip_row, darken, marker, memorial_frame, panel, pload, slideshow,
                          year_tag)
from .render import font, slant_label
from .wow_video import ACC, FPS, H, RED, SR, W, Dust, blit, center_blit, ease, ease_io, slam, text_sprite

VOICE = os.environ.get("EP_VOICE") or "kokoro:am_fenrir"
OLD_C = (90, 200, 255)       # traseele vechi / ovalul
NEW_C = (255, 165, 40)       # traseul rutier / cel de azi
GOLD = (240, 200, 90)
FERRARI = (230, 40, 35)
GREY = (125, 135, 145)
WHITE = (255, 255, 255)
TITLE = "Monza: The Full Story of the Temple of Speed | Circuit Stories"

SOURCES = [
    "Construction 1922 (110 days, 3,500 workers, 200 carts, 30 trucks, 5 km Decauville railway), opening 3 Sep "
    "1922: monzanet.it (history); Regione Lombardia – Lombardia Beni Culturali (photo archive notes); Motor Sport "
    "magazine 'Autodromo di Monza – a lap in 93 years'",
    "Layouts and lengths (1922 road 5.5 km + oval 4.49 km; 1934 4.329 km; Florio 1935-37 6.952 km; 1938-54 "
    "6.3 km; 1955 road 5.75 km + oval 4.25 km; chicanes 1972, 1976; 1994; 2000; 5.793 km today): Wikipedia "
    "'Monza Circuit'; Formula1.com; Pirelli",
    "1922 Italian Grand Prix (Bordino, Fiat 804, 80 laps, 5h43m): Wikipedia; Stellantis Heritage; Motor Sport",
    "Third purpose-built circuit after Brooklands and Indianapolis: Formula1.com; monzanet.it",
    "1928 (Materassi) and 1933 'Black Day of Monza': Wikipedia; Motor Sport magazine",
    "WWII (Milan zoo animals, war-surplus store, April 1945 Allied armoured parade, 1948 reopening): monzanet.it; "
    "Lombardia Beni Culturali; italia.it; Comune di Monza ('Belve nel parco')",
    "1955 banking (~30 degrees, built for speeds approaching 180 mph), Parabolica replacing two porphyry hairpins, "
    "corner names (Curva della Querce, Curva del Platano/Vialone, Curva Alboreto 2021): Wikipedia; Formula1.com "
    "'How every corner at Monza got its name'; monzanet.it; Sky Sport Italia; Motor Sport",
    "1956 Italian GP (Collins hands his car to Fangio): Ferrari.com; Motor Sport magazine; Autosport",
    "Race of Two Worlds 1957-58 (anticlockwise; Bryan, Rathmann): Wikipedia; Motor Sport magazine; Formula1.com",
    "1960 Italian GP (British boycott, Ferrari 1-2-3, last win for a front-engined car): Wikipedia; Motor Sport",
    "1961 (von Trips) and 1970 (Rindt): Ferrari.com; Formula1.com; Motor Sport magazine; Autosport. Spectator "
    "numbers in 1961 differ between sources (11 to 15)",
    "1971 Italian GP (Gethin by 0.01 s, top five in 0.61 s, 25 lead changes, 242.615 km/h record until 2003): "
    "Wikipedia; Pirelli; RacingNews365; Motor Sport",
    "1988 Italian GP (Ferrari 1-2 after Enzo Ferrari's death, Senna-Schlesser): Ferrari.com; Formula1.com; Autosport",
    "2008 (Vettel, Toro Rosso) and 2020 (Gasly, AlphaTauri, 4,371 days later): Formula1.com; Autosport; Red Bull",
    "Leclerc 2019 and 2024, track invasion: Ferrari.com; Formula1.com",
    "Monza banking today, Monza Rally (since 1978), WRC finale 2020 and 2021 (Ogier): Wikipedia; FIA; Goodwood",
    "Fastest lap in F1 history (Verstappen, 2025, 264.682 km/h): Formula1.com circuit guide. F1 contract to 2031, "
    "335,000 fans in 2024, every year since 1950 except 1980: Formula1.com; ESPN; Sportcal",
    "Track layouts: © OpenStreetMap contributors (ODbL); layouts before 1955 are approximate reconstructions "
    "based on period maps (Wikimedia Commons)",
]

CHAPTERS = ["THE BIRTH", "A CHANGING TRACK", "THE WAR", "THE NEW MONZA", "THE GIFT", "MONZANAPOLIS",
            "THE DARK YEARS", "0.01 SECONDS", "THE CHICANES", "THE TIFOSI", "UNDERDOGS", "THE BANKING TODAY",
            "MONZA TODAY"]

SCRIPT = [
    ("intro", None, None, 7.4),
    ("hook", "h1", "Just north of Milan, inside a royal park, there is a racetrack where the cars run faster than "
                   "anywhere else in Formula One.", 0.4),
    ("hook", "h2", "It has seen the closest finish, the fastest race, and some of the darkest days in the history of "
                   "motor racing.", 0.8),
    ("open", "o1", "It was built in a single summer, more than a hundred years ago.", 0.4),
    ("open", "o2", "And it holds the record for the fastest lap ever driven in Formula One.", 0.6),
    ("open", "o3", "This is Monza. The Temple of Speed. And this is its story.", 0.3),
    ("title", None, None, 2.8),
    ("menu", "i1", "From a road course and a banked oval built in a hundred and ten days, to the most passionate "
                   "crowd in the sport. The layouts, the legends, the tragedies, and the records.", 0.6),

    ("card:01:THE BIRTH:mz_1922open", None, None, 2.2),
    ("birth", "b1", "In January nineteen twenty-two, the Automobile Club of Milan decided to build a permanent "
                    "racetrack, to celebrate its twenty-fifth anniversary.", 0.3),
    ("birth", "b2", "They chose the park of the royal villa in Monza. Work started on the fifteenth of May.", 0.3),
    ("birth", "b3", "Three thousand five hundred workers, two hundred carts, thirty trucks, and a five-kilometre "
                    "narrow-gauge railway.", 0.3),
    ("birth", "b4", "The track was finished in just one hundred and ten days.", 0.6),
    ("lay22", "b5", "It was really two tracks in one: a road course of five and a half kilometres, and a banked oval "
                    "of four and a half.", 0.3),
    ("lay22", "b6", "Together, they made a ten-kilometre lap. And where the two crossed, the road passed underneath "
                    "the oval, on two levels.", 0.6),
    ("bw", "b7", "Monza opened on the third of September, nineteen twenty-two. One week later, it held the Italian "
                 "Grand Prix.", 0.3),
    ("bw", "b8", "Pietro Bordino won it for Fiat: eighty laps, eight hundred kilometres, in five hours and "
                 "forty-three minutes.", 0.3),
    ("bw", "b9", "Monza was the third purpose-built racetrack in the world, after Brooklands, in England, and "
                 "Indianapolis.", 0.8),

    ("card:02:A CHANGING TRACK:mz_1922tower", None, None, 2.2),
    ("dark", "d1", "The early years were brutal. In nineteen twenty-eight, Emilio Materassi's car flew into the crowd "
                   "beside the main straight. He and more than twenty spectators lost their lives.", 0.3),
    ("dark", "d2", "In nineteen thirty-three, three drivers were killed on the same afternoon, on the banking. It is "
                   "still remembered as the Black Day of Monza.", 0.8),
    ("lays", "l1", "And the track kept changing its shape, almost every year.", 0.3),
    ("lays", "l2", "In nineteen thirty-four, a short circuit of just over four kilometres, with thirteen corners. Too "
                   "slow, everyone agreed.", 0.4),
    ("lays", "l3", "From nineteen thirty-five, the Florio circuit: almost seven kilometres, mixing the road course "
                   "with the south banking, slowed down by temporary chicanes.", 0.4),
    ("lays", "l4", "Then, in nineteen thirty-eight, a major rebuild. The high-speed oval was taken out, and a new "
                   "road course of six point three kilometres was born. It stayed until nineteen fifty-four.", 0.8),

    ("card:03:THE WAR:mz_park", None, None, 2.2),
    ("war", "w1", "Then came the war, and racing stopped.", 0.3),
    ("war", "w2", "For a while, part of the autodromo became a home for the exotic animals of the Milan zoo, moved "
                  "out of the city for safety.", 0.3),
    ("war", "w3", "Another part was used to store war-surplus vehicles.", 0.3),
    ("war", "w4", "And in April nineteen forty-five, a parade of Allied armoured vehicles drove down the main "
                  "straight, and broke up the surface.", 0.3),
    ("war", "w5", "The track was repaired in about two months. In October nineteen forty-eight, the cars were back.", 0.3),
    ("war", "w6", "And in nineteen fifty, Monza hosted the final round of the very first Formula One World "
                  "Championship.", 0.8),

    ("card:04:THE NEW MONZA:mz_banking1", None, None, 2.2),
    ("lay55", "n1", "In nineteen fifty-five, Monza was rebuilt once more, into the shape we still recognise today.", 0.3),
    ("lay55", "n2", "A road course of five point seven five kilometres, and a brand-new oval with steep banked "
                    "curves, built for speeds of nearly three hundred kilometres an hour.", 0.3),
    ("lay55", "n3", "Put together, they made a ten-kilometre lap, with the cars running side by side on the main "
                    "straight.", 0.5),
    ("bank", "n4", "The concrete banking rose at around thirty degrees. On its bumpy surface, cars broke under the "
                   "pounding, and drivers could barely hold on to the steering wheel.", 0.6),
    ("parab", "n5", "That same year, the last corner was transformed. Two slow hairpins, paved with porphyry stone, "
                    "were replaced by one long, sweeping curve: the Parabolica.", 0.6),
    ("names", "n6", "Many corners still carry the old names of the park. Lesmo was once the Curve of the Oaks. "
                    "Ascari was the Plane Tree Curve, until nineteen fifty-five, when two-time world champion Alberto "
                    "Ascari was killed there, testing a sportscar.", 0.3),
    ("names", "n7", "And in twenty twenty-one, the Parabolica was renamed Curva Alboreto, after Michele Alboreto, the "
                    "Ferrari driver who died in a test crash in two thousand and one.", 0.8),

    ("card:05:THE GIFT:mz_maserati", None, None, 2.2),
    ("gift", "f1", "In nineteen fifty-six, the title was decided at Monza, on the full ten-kilometre track, with the "
                   "banking.", 0.3),
    ("gift", "f2", "Juan Manuel Fangio led the championship. But his Ferrari broke down.", 0.3),
    ("gift", "f3", "His young team-mate, Peter Collins, was still running, and still had a chance of the title "
                   "himself.", 0.3),
    ("gift", "f4", "When Collins came into the pits, he handed his car to Fangio. Fangio finished second, and won his "
                   "fourth world title.", 0.3),
    ("gift", "f5", "Collins never became world champion. He was killed two years later, at the Nürburgring.", 0.8),

    ("card:06:MONZANAPOLIS:mz_banking2", None, None, 2.2),
    ("oval", "m1", "The banking also hosted one of the strangest races ever held.", 0.3),
    ("oval", "m2", "In nineteen fifty-seven and fifty-eight, the Race of Two Worlds brought the Indianapolis cars to "
                   "Italy, to race against Europe's best.", 0.3),
    ("oval", "m3", "They raced anticlockwise, like at Indianapolis. People called it Monzanapolis.", 0.3),
    ("oval", "m4", "And the Americans won both times: Jimmy Bryan, then Jim Rathmann.", 0.6),
    ("boy", "m5", "In nineteen sixty, the banking was put back into the Grand Prix. The British teams refused to race "
                  "on it, and stayed at home.", 0.3),
    ("boy", "m6", "Ferrari finished one, two, three. Phil Hill won: the first American to win a Grand Prix since "
                  "nineteen twenty-one, and the last driver to win a world championship race with the engine in front.", 0.8),

    ("card:07:THE DARK YEARS:mz_kerb", None, None, 2.2),
    ("d61", "k1", "In nineteen sixty-one, Ferrari's Wolfgang von Trips arrived at Monza leading the championship.", 0.3),
    ("d61", "k2", "On the second lap, approaching the Parabolica, he touched wheels with Jim Clark's Lotus, and his "
                  "car went into the crowd.", 0.3),
    ("mem61", "k3", "Von Trips and more than a dozen spectators were killed. His team-mate, Phil Hill, became world "
                    "champion, on the saddest day of his career.", 0.8),
    ("noban", "k4", "Formula One never raced on the banking again.", 0.8),
    ("mem70", "k5", "Nine years later, Jochen Rindt crashed at the Parabolica in practice, and lost his life. He had "
                    "already won five races that season, and his lead held to the end. He is Formula One's only "
                    "posthumous world champion.", 0.8),

    ("card:08:0.01 SECONDS:mz_straight", None, None, 2.2),
    ("s71", "g1", "The old Monza, with no chicanes, was all about the slipstream. Cars raced in packs, swapping "
                  "places every lap.", 0.3),
    ("s71", "g2", "In nineteen seventy-one, there were twenty-five lead changes, between eight different drivers.", 0.3),
    ("s71", "g3", "Starting the last lap, Peter Gethin was fourth. He crossed the line first: one hundredth of a "
                  "second ahead of Ronnie Peterson.", 0.3),
    ("s71", "g4", "The top five finished within six tenths of a second. It is still the closest finish in Formula "
                  "One history.", 0.3),
    ("s71", "g5", "And at an average of two hundred and forty-two kilometres an hour, it stayed the fastest Grand "
                  "Prix ever, for thirty-two years.", 0.8),

    ("card:09:THE CHICANES:mz_ascari", None, None, 2.2),
    ("chic", "c1", "Speeds like that could not last.", 0.3),
    ("chic", "c2", "In nineteen seventy-two, two chicanes were added: one at the end of the main straight, and one at "
                   "the old Vialone curve, now called Ascari.", 0.4),
    ("chic", "c3", "In nineteen seventy-six, a third chicane arrived: the Roggia, just before the Lesmo corners.", 0.4),
    ("chic", "c4", "In the nineties, the big curves were tightened for larger gravel traps. And in two thousand, the "
                   "first chicane became the slow right-left we know today.", 0.3),
    ("chic", "c5", "Today's lap: five point seven nine three kilometres.", 0.8),

    ("card:10:THE TIFOSI:mz_crowd", None, None, 2.2),
    ("s88", "t1", "Monza is Ferrari's home.", 0.3),
    ("s88", "t2", "In August nineteen eighty-eight, Enzo Ferrari died, at ninety. That season, McLaren were "
                  "unbeatable.", 0.3),
    ("s88", "t3", "Four weeks later, at Monza, Ayrton Senna was leading with two laps to go. Lapping Jean-Louis "
                  "Schlesser, a stand-in driver in his only Grand Prix, the two collided at the first chicane.", 0.3),
    ("s88", "t4", "Gerhard Berger and Michele Alboreto finished one, two for Ferrari. It was the only race McLaren "
                  "did not win all year.", 0.6),
    ("inv", "t5", "And when Ferrari wins here, the crowd pours onto the main straight, and fills it with red, under a "
                  "podium that hangs over the track.", 0.3),
    ("inv", "t6", "Charles Leclerc gave them that moment in twenty nineteen, and again in twenty twenty-four.", 0.8),

    ("card:11:UNDERDOGS:mz_start", None, None, 2.2),
    ("dog", "u1", "Monza also loves an underdog.", 0.3),
    ("dog", "u2", "In two thousand and eight, in the rain, Sebastian Vettel won for Toro Rosso, the former Minardi "
                  "team. At twenty-one years and seventy-three days, he was the youngest winner Formula One had ever "
                  "seen.", 0.3),
    ("dog", "u3", "Four thousand three hundred and seventy-one days later, the same team, now called AlphaTauri, won "
                  "here again, with Pierre Gasly.", 0.8),

    ("card:12:THE BANKING TODAY:mz_aerial", None, None, 2.2),
    ("btoday", "r1", "The old banking is still there, hidden among the trees. It survived plans to demolish it in "
                     "the nineteen nineties.", 0.3),
    ("btoday", "r2", "It still comes back to life for the Monza Rally. And in twenty twenty and twenty twenty-one, it "
                     "hosted the final round of the World Rally Championship.", 0.3),
    ("btoday", "r3", "The fastest rally cars in the world climbed the historic banking, and Sébastien Ogier won the "
                     "title here, both times.", 0.8),

    ("card:13:MONZA TODAY:mz_sunset", None, None, 2.2),
    ("today", "z1", "Today, Monza is still the fastest track in Formula One.", 0.3),
    ("today", "z2", "In twenty twenty-five, Max Verstappen set the fastest lap in Formula One history here: an average "
                    "of two hundred and sixty-four point seven kilometres an hour.", 0.3),
    ("today", "z3", "It has held a Grand Prix every year since nineteen fifty, except one: nineteen eighty, when the "
                    "track was being renovated.", 0.3),
    ("today", "z4", "More than three hundred thousand fans came in twenty twenty-four, and the race is signed until "
                    "twenty thirty-one.", 0.3),
    ("today", "z5", "Built in a hundred and ten days, more than a century ago. Monza is still the Temple of Speed.", 0.8),

    ("end", "z9", "Which circuit should we tell next? The Nordschleife, Monaco, Silverstone? Tell us in the comments, "
                  "and subscribe for more Circuit Stories.", 0.3),
]

# colțuri (lon, lat), din OpenStreetMap
P = {"RETTIFILO": (9.2821, 45.6247), "CURVA GRANDE": (9.2840, 45.6287), "ROGGIA": (9.2915, 45.6303),
     "LESMO": (9.2960, 45.6303), "SERRAGLIO": (9.2921, 45.6265), "ASCARI": (9.2856, 45.6218),
     "PARABOLICA": (9.2826, 45.6127), "BANKING N": (9.2860, 45.6256), "BANKING S": (9.2843, 45.6100),
     "PARK": (9.2905, 45.6190)}


def _isect(A, B):
    """Primul punct unde două polilinii (px) se intersectează."""
    for i in range(len(A) - 1):
        p, r = A[i], A[i + 1] - A[i]
        for j in range(len(B) - 1):
            q, s = B[j], B[j + 1] - B[j]
            den = r[0] * s[1] - r[1] * s[0]
            if abs(den) < 1e-9:
                continue
            t = ((q - p)[0] * s[1] - (q - p)[1] * s[0]) / den
            u = ((q - p)[0] * r[1] - (q - p)[1] * r[0]) / den
            if 0 <= t <= 1 and 0 <= u <= 1 and (i > 5 or j > 5):
                return p + r * t
    return None


def intro_frame(t, dur, bg, logo_pts):
    fr = wv.ken_burns(bg, t, dur + 2, 1.0, 1.08, dx=-30) if bg is not None else np.zeros((H, W, 3), np.uint8)
    fr = darken(fr, 0.5 * ease(t / 1.5))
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
        s2 = text_sprite("EPISODE 02", font("cond", 48), fill=NEW_C)[0]
        center_blit(fr, s1, W / 2, H * 0.74, a)
        center_blit(fr, s2, W / 2, H * 0.74 + 90, a * ease((t - 4.1) / 0.5))
    return darken(fr, 1 - ease((t - dur + 0.5) / 0.5)) if t > dur - 0.5 else fr


def finish_board(t, bg, cues):
    """1971: primii cinci la sosire, cu diferențele."""
    fr = bg.copy()
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((140, 70), "1971 ITALIAN GP · THE FINISH", font=font("cond", 54), fill=GOLD + (255,))
    rows = [("GETHIN", "BRM", "WINNER", (230, 230, 235)), ("PETERSON", "MARCH", "+0.01 S", (255, 140, 60)),
            ("CEVERT", "TYRRELL", "+0.09 S", (90, 150, 230)), ("HAILWOOD", "SURTEES", "+0.18 S", (200, 200, 205)),
            ("GANLEY", "BRM", "+0.61 S", (230, 230, 235))]
    for i, (nm, car, gap, col) in enumerate(rows):
        p = ease((t - cues["rows"] - i * 0.22) / 0.4)
        if p <= 0:
            continue
        a = int(255 * p)
        y = 170 + i * 120
        d.rounded_rectangle([140, y, 1780, y + 100], 16, fill=(10, 12, 16, int(205 * p)))
        d.text((175, y + 10), str(i + 1), font=font("display", 80), fill=GOLD + (a,))
        d.text((270 + 40 * (1 - p), y + 10), nm, font=font("display", 80), fill=(255, 255, 255, a))
        d.text((900, y + 30), car, font=font("cond", 44), fill=(200, 200, 200, a))
        d.text((1740, y + 10), gap, font=font("display", 80), fill=col + (a,), anchor="ra")
    if t > cues["record"]:
        q = ease((t - cues["record"]) / 0.5)
        d.rounded_rectangle([140, 800, 1780, 960], 22, fill=GOLD + (int(235 * q),))
        d.text((W / 2, 880), "242.615 KM/H · FASTEST GP FOR 32 YEARS", font=font("display", 76),
               fill=(20, 16, 8, int(255 * q)), anchor="mm")
    blit(fr, np.asarray(img), 0, 0)
    return fr


def today_frame(t, photo, base, cues, s0):
    fr = wv.ken_burns(photo, t - s0, 40, 1.0, 1.06) if photo is not None else base.copy()
    fr = (fr.astype(np.float32) * 0.32).astype(np.uint8)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((150, 90), "MONZA TODAY", font=font("cond", 56), fill=NEW_C + (255,))
    cards = [("264.682", "KM/H · FASTEST LAP IN F1 HISTORY", cues["rec"]),
             ("5.793 KM", "11 CORNERS · SINCE 2000", cues["len"]),
             ("75 YEARS", "OF F1 · EVERY YEAR BUT 1980", cues["years"]),
             ("2031", "CONTRACT · 335,000 FANS IN 2024", cues["fans"])]
    for i, (big, lab, tc) in enumerate(cards):
        p = ease((t - tc) / 0.45)
        if p <= 0:
            continue
        a = int(255 * p)
        x, y = 150 + (i % 2) * 830, 180 + (i // 2) * 300
        d.rounded_rectangle([x, y, x + 780, y + 250], 22, fill=(12, 12, 14, int(210 * p)), outline=NEW_C + (a,),
                            width=3)
        d.text((x + 40, y + 20), big, font=font("display", 120), fill=NEW_C + (a,))
        d.text((x + 44, y + 165), lab, font=font("cond", 40), fill=(232, 228, 222, a))
    blit(fr, np.asarray(img), 0, 0)
    return fr


def make(out_path, preview_path=None, stills=None, seed=32):
    from .longform import _speak
    from .monza_map import LENGTHS, layouts, monza_terrain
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

    T = monza_terrain()
    LL = layouts()
    R = {k: Route(T, v) for k, v in LL.items()}
    CEN = R["today"].pts.mean(0) + np.array([0, 60])
    X22 = _isect(R["road22"].pts, R["oval22"].pts)
    dust = Dust()
    base = np.zeros((H, W, 3), np.uint8)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    g = np.exp(-(((xx - W * 0.75) / 900) ** 2 + ((yy - H * 0.2) / 600) ** 2))
    base[:] = np.clip(12 + g[..., None] * np.array((150, 60, 50)) * 0.22, 0, 255).astype(np.uint8)
    for k in range(-H, W, 70):
        cv2.line(base, (k, H), (k + int(H * 0.6), 0), (22, 18, 18), 2)
    names = {sc[0].split(":")[3] for sc in scenes if sc[0].startswith("card:")}
    names |= {"mz_trees", "mz_sunset", "mz_banking1", "mz_banking2", "mz_1922start", "mz_1922bridge",
              "mz_1922stand", "mz_1922crowd", "mz_1922straight", "mz_1922banking", "mz_park", "mz_tunnel",
              "mz_aerial", "mz_1959", "mz_maserati", "mz_historic", "mz_ferrari", "mz_crowd", "mz_start",
              "mz_start2", "mz_straight", "mz_kerb", "mz_ascari"}
    photos = {nm: pload(nm, 0.9) for nm in names}
    bg_gift = blur_dark(photos["mz_1959"], 0.32) if photos.get("mz_1959") is not None else base
    bg_71 = blur_dark(photos["mz_straight"], 0.3) if photos.get("mz_straight") is not None else base
    bg_88 = blur_dark(photos["mz_ferrari"], 0.3) if photos.get("mz_ferrari") is not None else base
    bg_dog = blur_dark(photos["mz_start2"], 0.3) if photos.get("mz_start2") is not None else base
    lo = np.array(LL["today"], np.float64)
    xy = np.c_[lo[:, 0] * math.cos(math.radians(45.62)), -lo[:, 1]]
    xy -= xy.min(0)
    sc_ = min(520 / xy[:, 0].max(), 440 / xy[:, 1].max())
    logo_pts = xy * sc_ + np.array([W / 2 - xy[:, 0].max() * sc_ / 2, H * 0.36 - xy[:, 1].max() * sc_ / 2])
    credits = {}
    try:
        credits = {k: v for k, v in json.load(open(PH / "credits.json")).items() if k in photos}
    except Exception:
        pass
    credit_spr = {nm: text_sprite(f"PHOTO: {c['author'][:40].upper()} / {c['license']}", font("cond", 24),
                                  fill=(190, 186, 180))[0] for nm, c in credits.items()}
    osm_spr = text_sprite("MAP DATA © OPENSTREETMAP CONTRIBUTORS · PRE-1955 LAYOUTS APPROXIMATE", font("cond", 22),
                          fill=(190, 190, 190))[0]
    S = {
        "built": text_sprite("ONE SUMMER", font("display", 200), fill=NEW_C, tracking=6)[0],
        "fast": text_sprite("THE FASTEST LAP EVER", font("display", 150), tracking=4)[0],
        "t1": text_sprite("MONZA", font("display", 230), tracking=10)[0],
        "t2": text_sprite("THE TEMPLE OF SPEED · CIRCUIT STORIES", font("cond", 60), fill=NEW_C)[0],
        "next": text_sprite("WHICH CIRCUIT NEXT?", font("display", 120))[0],
        "opts": text_sprite("NORDSCHLEIFE · MONACO · SILVERSTONE", font("cond", 60), fill=NEW_C)[0],
        "sub": text_sprite("SUBSCRIBE FOR MORE CIRCUIT STORIES", font("cond", 46), fill=(220, 220, 225))[0],
        "under": text_sprite("THE ROAD PASSES UNDER THE OVAL", font("cond", 44), fill=WHITE, stroke=4,
                             stroke_fill=(10, 14, 10))[0],
    }
    brand = text_sprite(config.HANDLE.upper(), font("cond", 30), fill=(230, 230, 235))[0]

    def mapcam(center, spanpx, tilt, rot):
        return T.camera_at(center, spanpx, tilt, rot)

    def lay_panel(fr, key, label, a, y=120, col=NEW_C):
        blit(fr, panel(LENGTHS[key], label, col), 60, y, a)

    T_intro, T_hook = span("intro")
    T_title, _ = span("title")
    sfx = [(1.8, "riser"), (3.6, "impact"), (at("o1"), "whoosh"), (at("o2", "fastest"), "impact"),
           (T_title - 0.25, "whoosh"), (T_title, "impact")]
    for sc in scenes:
        if sc[0].startswith("card:"):
            sfx += [(sc[1] - 0.25, "whoosh"), (sc[1] + 0.05, "impact")]
    sfx += [(at("b4", "one hundred"), "impact"), (at("g3", "one hundredth"), "impact"), (at("k4"), "impact"),
            (at("z2", "fastest"), "impact"), (at("c5"), "impact")]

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
        if name == "intro":
            fr = intro_frame(lt, s1 - s0, photos.get("mz_trees"), logo_pts)
            credit = "mz_trees" if lt > 1.5 else None
        elif name == "hook":
            fr, i = slideshow(tt, [(s0, photos.get("mz_sunset"), None, None),
                                   (seg["h2"][0], photos.get("mz_banking1"), None, None),
                                   (at("h2", "darkest"), photos.get("mz_1922start"), None, None)], base)
            credit = ["mz_sunset", "mz_banking1", "mz_1922start"][i]
        elif name == "open":                                   # zbor peste parc, traseul de azi
            p = lt / (s1 - s0)
            Hm, fwd = mapcam(CEN, 1500 - 300 * ease_io(p), 0.32, -0.5 + 0.5 * p)
            fr = (T.render(Hm, fwd).astype(np.float32) * (0.8 * ease(lt / 1.2))).astype(np.uint8)
            fr = R["today"].draw(fr, Hm, fwd, ease_io(p * 1.4), NEW_C, 7)
            dust.draw(fr, tt, 0.5)
            osm = True
            if seg["o1"][0] < tt < seg["o2"][0]:
                slam(fr, S["built"], W / 2, H / 2 - 40, tt - seg["o1"][0], seg["o2"][0] - seg["o1"][0])
            elif seg["o2"][0] <= tt < seg["o3"][0]:
                slam(fr, S["fast"], W / 2, H / 2 - 40, tt - seg["o2"][0], seg["o3"][0] - seg["o2"][0])
        elif name == "title":
            p = lt / (s1 - s0)
            Hm, fwd = mapcam(CEN, 1900 - 200 * p, 0.22, 0.0)
            fr = (T.render(Hm, fwd).astype(np.float32) * 0.45).astype(np.uint8)
            fr = R["oval"].draw(fr, Hm, fwd, 1.0, OLD_C, 5, 0.6, head=False)
            fr = R["today"].draw(fr, Hm, fwd, 1.0, NEW_C, 5, 0.9, head=False)
            slam(fr, S["t1"], W / 2, H / 2 - 60, lt, s1 - s0)
            if lt > 0.4:
                center_blit(fr, S["t2"], W / 2, H / 2 + 110, ease((lt - 0.4) / 0.4) * (1 - ease((tt - s1 + 0.4) / 0.4)))
            if lt < 0.12:
                fr = cv2.addWeighted(fr, 0.4, np.full_like(fr, 255), 0.6, 0)
        elif name == "menu":
            fr = base.copy()
            img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            d.text((150, 80), "IN THIS EPISODE", font=font("cond", 56), fill=NEW_C + (255,))
            st0 = seg["i1"][0] + 0.6
            stp = (seg["i1"][1] - 0.8) / len(CHAPTERS)
            for i, it in enumerate(CHAPTERS):
                q = ease((tt - st0 - i * stp) / 0.35)
                if q > 0:
                    x = 150 + (i // 7) * 830 + 50 * (1 - q)
                    y = 170 + (i % 7) * 120
                    d.text((x, y), f"{i + 1:02d}", font=font("display", 76), fill=NEW_C + (int(255 * q),))
                    d.text((x + 130, y + 4), it, font=font("display", 76), fill=(255, 255, 255, int(255 * q)))
            blit(fr, np.asarray(img), 0, 0)
        elif name.startswith("card:"):
            _, num, title, ph = name.split(":")
            fr = card_frame(lt, s1 - s0, num, title, photos.get(ph), dust, base)
            credit = ph
        elif name == "birth":                                  # parcul vilei regale, apoi traseul se desenează
            z = ease_io(lt / max(1.0, s1 - s0))
            Hm, fwd = mapcam(CEN, 1900 - 450 * z, 0.3 * z, 0.0)
            fr = T.render(Hm, fwd)
            osm = True
            marker(fr, T, Hm, fwd, P["PARK"], "MONZA PARK", WHITE, "right", ease((tt - at("b2", "royal")) / 0.4))
            pr = ease_io((tt - seg["b3"][0]) / max(1.0, seg["b4"][0] + seg["b4"][1] - seg["b3"][0]))
            fr = R["oval22"].draw(fr, Hm, fwd, pr, OLD_C, 6)
            fr = R["road22"].draw(fr, Hm, fwd, pr, NEW_C, 6)
            chip_row(fr, [("1922", "JANUARY · DECISION", at("b1", "january")),
                          ("25", "YEARS OF THE MILAN CLUB", at("b1", "twenty-fifth")),
                          ("15 MAY", "WORK BEGINS", at("b2", "fifteenth"))], tt, x0=W - 3 * 324 - 60, y0=760)
            if tt > at("b3", "three thousand"):
                blit(fr, panel("3,500", "WORKERS", NEW_C), 60, 120, ease((tt - at("b3", "three thousand")) / 0.3))
            if tt > at("b3", "railway"):
                blit(fr, panel("5 KM", "OF NARROW-GAUGE RAILWAY", OLD_C), 60, 380, ease((tt - at("b3", "railway")) / 0.3))
            if tt > at("b4", "one hundred"):
                q = ease((tt - at("b4", "one hundred")) / 1.2)
                blit(fr, panel(f"{int(110 * q)} DAYS", "TO BUILD THE AUTODROMO", GOLD), 60, 640,
                     ease((tt - at("b4", "one hundred")) / 0.3))
        elif name == "lay22":
            Hm, fwd = mapcam(CEN, 1450, 0.3, -0.15 + 0.008 * lt)
            fr = T.render(Hm, fwd)
            osm = True
            fr = R["oval22"].draw(fr, Hm, fwd, 1.0, OLD_C, 7, ease((tt - at("b5", "banked")) / 0.5) * 0.7 + 0.3,
                                  head=False)
            fr = R["road22"].draw(fr, Hm, fwd, 1.0, NEW_C, 7, ease((tt - at("b5", "road course")) / 0.5) * 0.7 + 0.3,
                                  head=False)
            if tt > at("b5", "road course"):
                lay_panel(fr, "road22", "1922 · ROAD COURSE", ease((tt - at("b5", "road course")) / 0.3))
            if tt > at("b5", "banked"):
                lay_panel(fr, "oval22", "1922 · BANKED OVAL", ease((tt - at("b5", "banked")) / 0.3), 380, OLD_C)
            if tt > at("b6", "ten-kilometre"):
                blit(fr, panel("10 KM", "THE FULL LAP", GOLD), 60, 640, ease((tt - at("b6", "ten-kilometre")) / 0.3))
            if X22 is not None and tt > at("b6", "crossed"):
                a = ease((tt - at("b6", "crossed")) / 0.4)
                xs, ys = R["road22"].screen(X22[None], Hm, fwd)[0]
                if not np.isnan(xs):
                    r = int(18 + 8 * math.sin(tt * 5))
                    cv2.circle(fr, (int(xs), int(ys)), r, WHITE, 4, cv2.LINE_AA)
                    blit(fr, S["under"], xs + 30, ys - 70, a)
        elif name == "bw":
            fr, i = slideshow(tt, [(s0, photos.get("mz_1922bridge"), "1922", "THE ROAD PASSES UNDER THE OVAL"),
                                   (seg["b8"][0], photos.get("mz_1922start"), "1922", "THE START · ITALIAN GRAND PRIX"),
                                   (at("b8", "eighty"), photos.get("mz_1922banking"), "1922", "ON THE OLD BANKING"),
                                   (seg["b9"][0], photos.get("mz_1922stand"), "1922", "THE MAIN GRANDSTAND")], base)
            credit = ["mz_1922bridge", "mz_1922start", "mz_1922banking", "mz_1922stand"][i]
            if seg["b8"][0] < tt < seg["b9"][0]:
                chip_row(fr, [("80", "LAPS", at("b8", "eighty")), ("800", "KILOMETRES", at("b8", "eight hundred")),
                              ("5H43", "RACE TIME", at("b8", "five hours"))], tt, x0=W - 3 * 324 - 60, y0=760)
            if tt > seg["b9"][0]:
                chip_row(fr, [("1907", "BROOKLANDS", at("b9", "brooklands")),
                              ("1909", "INDIANAPOLIS", at("b9", "indianapolis")),
                              ("1922", "MONZA", at("b9", "indianapolis") + 0.5)], tt, x0=W - 3 * 324 - 60, y0=760)
        elif name == "dark":
            fr = memorial_frame(lt, s1 - s0, [("1928", "EMILIO MATERASSI AND THE SPECTATORS"),
                                              ("1933", "THE BLACK DAY OF MONZA")])
        elif name == "lays":                                   # 1934 -> 1935 -> 1938
            Hm, fwd = mapcam(CEN + np.array([0, 80]), 1500, 0.2, 0.0)
            fr = darken(T.render(Hm, fwd), 0.85)
            osm = True
            fr = R["road22"].draw(fr, Hm, fwd, 1.0, GREY, 4, 0.35, head=False)
            fr = R["oval22"].draw(fr, Hm, fwd, 1.0, GREY, 4, 0.35, head=False)
            for key, k0, k1, lab in (("short34", "l2", "l3", "1934 · SHORT CIRCUIT"),
                                     ("florio35", "l3", "l4", "1935–37 · FLORIO CIRCUIT"),
                                     ("gp38", "l4", None, "1938–1954 · NEW ROAD COURSE")):
                a0 = seg[k0][0]
                a1 = seg[k1][0] if k1 else s1
                if a0 <= tt < a1 + 0.4:
                    fade = 1 - ease((tt - a1) / 0.4) if tt > a1 else 1.0
                    fr = R[key].draw(fr, Hm, fwd, ease_io((tt - a0) / 2.2), NEW_C, 8, fade)
                    lay_panel(fr, key, lab, ease((tt - a0) / 0.3) * fade)
        elif name == "war":
            fr, i = slideshow(tt, [(s0, photos.get("mz_park"), None, None),
                                   (seg["w4"][0], photos.get("mz_tunnel"), None, None),
                                   (seg["w6"][0], photos.get("mz_1959"), "1950s", "MONZA · F1 WORLD CHAMPIONSHIP")],
                              base)
            credit = ["mz_park", "mz_tunnel", "mz_1959"][i]
            chip_row(fr, [("1942", "ZOO ANIMALS MOVED IN", at("w2", "zoo")),
                          ("1945", "TANKS ON THE STRAIGHT", at("w4", "april")),
                          ("1948", "RACING RETURNS", at("w5", "october")),
                          ("1950", "FIRST F1 SEASON", at("w6", "nineteen fifty"))], tt, x0=150, y0=760, w=380)
        elif name == "lay55":
            z = ease_io(lt / 3.0)
            Hm, fwd = mapcam(CEN, 1700 - 250 * z, 0.28, 0.15 - 0.15 * z)
            fr = T.render(Hm, fwd)
            osm = True
            fr = R["road55"].draw(fr, Hm, fwd, ease_io((tt - at("n2", "road course")) / 2.5), NEW_C, 7)
            fr = R["oval"].draw(fr, Hm, fwd, ease_io((tt - at("n2", "oval")) / 2.5), OLD_C, 7)
            if tt > at("n2", "road course"):
                lay_panel(fr, "road55", "1955 · ROAD COURSE", ease((tt - at("n2", "road course")) / 0.3))
            if tt > at("n2", "oval"):
                lay_panel(fr, "oval", "1955 · HIGH-SPEED OVAL", ease((tt - at("n2", "oval")) / 0.3), 380, OLD_C)
            if tt > at("n3", "ten-kilometre"):
                blit(fr, panel("10 KM", "ROAD + OVAL · 1955–1961", GOLD), 60, 640, ease((tt - at("n3", "ten")) / 0.3))
        elif name == "bank":
            fr, i = slideshow(tt, [(s0, photos.get("mz_banking1"), "~30°", "THE BANKING TODAY"),
                                   (at("n4", "bumpy"), photos.get("mz_banking2"), None, None)], base)
            credit = ["mz_banking1", "mz_banking2"][i]
        elif name == "parab":                                  # cele două ace de păr -> Parabolica
            c = T.px(*P["PARABOLICA"])
            Hm, fwd = mapcam(c + np.array([0, -60]), 760, 0.3, 0.0)
            fr = T.render(Hm, fwd)
            osm = True
            fr = R["road22"].draw(fr, Hm, fwd, 1.0, OLD_C, 8, 1 - 0.6 * ease((tt - at("n5", "replaced")) / 0.8),
                                  head=False)
            if tt > at("n5", "replaced"):
                fr = R["road55"].draw(fr, Hm, fwd, 1.0, NEW_C, 9, ease((tt - at("n5", "replaced")) / 0.8), head=False)
            blit(fr, panel("TWO HAIRPINS", "PORPHYRY STONE · BEFORE 1955", OLD_C), 60, 120, ease((tt - at("n5", "two")) / 0.3))
            if tt > at("n5", "parabolica"):
                blit(fr, panel("PARABOLICA", "1955 · ONE LONG, FAST CURVE", NEW_C), 60, 380,
                     ease((tt - at("n5", "parabolica")) / 0.3))
        elif name == "names":
            Hm, fwd = mapcam(CEN, 1350, 0.28, 0.0)
            fr = T.render(Hm, fwd)
            osm = True
            fr = R["today"].draw(fr, Hm, fwd, 1.0, NEW_C, 6, 0.9, head=False)
            for nm, label, w_, side in (("LESMO", "LESMO · ONCE 'CURVE OF THE OAKS'", ("n6", "lesmo"), "left"),
                                        ("ASCARI", "ASCARI · ONCE 'PLANE TREE CURVE'", ("n6", "ascari was"), "right"),
                                        ("PARABOLICA", "CURVA ALBORETO · SINCE 2021", ("n7", "renamed"), "right")):
                marker(fr, T, Hm, fwd, P[nm], label, WHITE, side, ease((tt - at(*w_)) / 0.4))
        elif name == "gift":
            fr = bg_gift.copy()
            credit = "mz_1959"
            if tt > seg["f1"][0]:
                blit(fr, panel("1956", "TITLE DECIDER · 10 KM WITH THE BANKING", GOLD), 60, 120, ease((tt - seg["f1"][0]) / 0.3))
            if tt > seg["f2"][0]:
                blit(fr, panel("FANGIO", "LEADER · HIS FERRARI BREAKS DOWN", (200, 200, 205)), 60, 380,
                     ease((tt - seg["f2"][0]) / 0.3))
            if tt > seg["f3"][0]:
                blit(fr, panel("COLLINS", "TEAM-MATE · STILL IN THE TITLE FIGHT", FERRARI), W - 820, 380,
                     ease((tt - seg["f3"][0]) / 0.3))
            if tt > at("f4", "handed"):
                blit(fr, panel("4TH TITLE", "FANGIO, IN COLLINS' CAR", GOLD), W / 2 - 380, 660, ease((tt - at("f4", "handed")) / 0.3))
        elif name == "oval":                                   # zbor în sens invers acelor de ceasornic
            p = ease_io(lt / max(1.0, s1 - s0))
            q = R["oval"].point(1 - p)
            Hm, fwd = mapcam(q * 0.6 + R["oval"].pts.mean(0) * 0.4, 900, 0.5, 2.6 - 3.0 * p)
            fr = T.render(Hm, fwd)
            osm = True
            fr = R["oval"].draw(fr, Hm, fwd, 1.0, OLD_C, 9, 1.0, head=False)
            chip_row(fr, [("1957", "JIMMY BRYAN · USA", at("m4", "bryan")), ("1958", "JIM RATHMANN · USA", at("m4", "rathmann"))],
                     tt, x0=W - 2 * 524 - 60, y0=760, w=500, col=OLD_C)
            if tt > at("m3", "anticlockwise"):
                spr = text_sprite("ANTICLOCKWISE · 'MONZANAPOLIS'", font("display", 72), fill=WHITE, stroke=4,
                                  stroke_fill=(0, 0, 0))[0]
                blit(fr, spr, 80, 90, ease((tt - at("m3", "anticlockwise")) / 0.4))
        elif name == "boy":
            fr = blur_dark(photos["mz_historic"], 0.35) if photos.get("mz_historic") is not None else base.copy()
            credit = "mz_historic"
            chip_row(fr, [("LOTUS", "STAY AT HOME", at("m5", "british")), ("BRM", "STAY AT HOME", at("m5", "british") + 0.3),
                          ("COOPER", "STAY AT HOME", at("m5", "british") + 0.6)], tt, x0=150, y0=200, w=500, col=GREY)
            chip_row(fr, [("1-2-3", "FERRARI", at("m6", "one, two")), ("P. HILL", "FIRST US WINNER SINCE 1921", at("m6", "phil hill")),
                          ("LAST", "FRONT-ENGINED WIN", at("m6", "engine in front"))], tt, x0=150, y0=560, w=500, col=GOLD)
        elif name == "d61":
            c = T.px(*P["PARABOLICA"]) + np.array([0, -120])
            Hm, fwd = mapcam(c, 900, 0.45, 0.0)
            fr = darken(T.render(Hm, fwd), 0.6)
            osm = True
            fr = R["road55"].draw(fr, Hm, fwd, 1.0, (170, 170, 175), 6, 0.8, head=False)
            fr = R["oval"].draw(fr, Hm, fwd, 1.0, (120, 150, 170), 5, 0.6, head=False)
            marker(fr, T, Hm, fwd, P["PARABOLICA"], "PARABOLICA", WHITE, "right", ease((tt - at("k2", "parabolica")) / 0.4))
            blit(fr, panel("1961", "VON TRIPS LEADS THE CHAMPIONSHIP", (200, 200, 205)), 60, 120, ease((tt - seg["k1"][0]) / 0.4))
        elif name == "mem61":
            fr = memorial_frame(lt, s1 - s0, [("1961", "WOLFGANG VON TRIPS AND THE SPECTATORS")])
        elif name == "noban":
            Hm, fwd = mapcam(R["oval"].pts.mean(0), 1250, 0.32, 0.1)
            fr = T.render(Hm, fwd)
            osm = True
            k = ease((lt - 0.6) / 1.2)
            col = tuple(int(OLD_C[i] * (1 - k) + GREY[i] * k) for i in range(3))
            fr = R["oval"].draw(fr, Hm, fwd, 1.0, col, 8, 1.0 - 0.5 * k, head=False)
            fr = R["road55"].draw(fr, Hm, fwd, 1.0, NEW_C, 7, 1.0, head=False)
            spr = text_sprite("1961 · THE LAST F1 RACE ON THE BANKING", font("display", 76), fill=WHITE, stroke=4,
                              stroke_fill=(0, 0, 0))[0]
            blit(fr, spr, 80, 90, ease(lt / 0.4))
        elif name == "mem70":
            fr = memorial_frame(lt, s1 - s0, [("1970", "JOCHEN RINDT · WORLD CHAMPION")])
        elif name == "s71":
            fr = finish_board(tt, bg_71, {"rows": at("g3", "starting"), "record": at("g5", "two hundred")})
            credit = "mz_straight"
            if tt < at("g3", "starting"):
                blit(fr, panel("25", "LEAD CHANGES · 8 DRIVERS", GOLD), W / 2 - 380, 380, ease((tt - at("g2", "twenty-five")) / 0.3))
        elif name == "chic":
            Hm, fwd = mapcam(CEN, 1400, 0.28, 0.0)
            fr = T.render(Hm, fwd)
            osm = True
            if tt < seg["c2"][0]:
                fr = R["road55"].draw(fr, Hm, fwd, 1.0, OLD_C, 7, 1.0, head=False)
                lay_panel(fr, "road55", "1971 · NO CHICANES", ease(lt / 0.3), col=OLD_C)
            elif tt < seg["c3"][0]:
                fr = R["road55"].draw(fr, Hm, fwd, 1.0, GREY, 5, 0.5, head=False)
                fr = R["c72"].draw(fr, Hm, fwd, 1.0, NEW_C, 7, ease((tt - seg["c2"][0]) / 0.6), head=False)
                blit(fr, panel("1972", "RETTIFILO + ASCARI CHICANES", NEW_C), 60, 120, ease((tt - seg["c2"][0]) / 0.3))
                marker(fr, T, Hm, fwd, P["RETTIFILO"], "RETTIFILO", WHITE, "left", ease((tt - at("c2", "main straight")) / 0.4))
                marker(fr, T, Hm, fwd, P["ASCARI"], "ASCARI", WHITE, "right", ease((tt - at("c2", "vialone")) / 0.4))
            else:
                fr = R["c72"].draw(fr, Hm, fwd, 1.0, GREY, 5, 0.5, head=False)
                fr = R["today"].draw(fr, Hm, fwd, 1.0, NEW_C, 7, ease((tt - seg["c3"][0]) / 0.6), head=False)
                blit(fr, panel("1976", "+ ROGGIA CHICANE", NEW_C), 60, 120, ease((tt - seg["c3"][0]) / 0.3))
                marker(fr, T, Hm, fwd, P["ROGGIA"], "ROGGIA", WHITE, "up", ease((tt - at("c3", "roggia")) / 0.4))
                if tt > seg["c4"][0]:
                    blit(fr, panel("2000", "FIRST CHICANE · ONE SLOW RIGHT-LEFT", NEW_C), 60, 380, ease((tt - seg["c4"][0]) / 0.3))
                if tt > seg["c5"][0]:
                    q = ease((tt - seg["c5"][0]) / 1.2)
                    blit(fr, panel(f"{5.75 + 0.043 * q:.3f} KM", "TODAY'S LAP", GOLD), 60, 640, ease((tt - seg["c5"][0]) / 0.3))
        elif name == "s88":
            fr = bg_88.copy()
            credit = "mz_ferrari"
            chip_row(fr, [("14 AUG", "ENZO FERRARI DIES, AT 90", at("t2", "august")),
                          ("15/16", "McLAREN WINS IN 1988", at("t2", "unbeatable"))], tt, x0=150, y0=160, w=600, col=GOLD)
            if tt > at("t3", "two laps"):
                blit(fr, panel("2 LAPS TO GO", "SENNA & SCHLESSER COLLIDE", (200, 200, 205)), 150, 470, ease((tt - at("t3", "two laps")) / 0.3))
            if tt > seg["t4"][0]:
                blit(fr, panel("1-2", "BERGER · ALBORETO · FERRARI", FERRARI), 150, 730, ease((tt - seg["t4"][0]) / 0.3))
        elif name == "inv":
            fr, i = slideshow(tt, [(s0, photos.get("mz_crowd"), None, None),
                                   (seg["t6"][0], photos.get("mz_ferrari"), None, None)], base)
            credit = ["mz_crowd", "mz_ferrari"][i]
            chip_row(fr, [("2019", "LECLERC WINS", at("t6", "twenty nineteen")), ("2024", "LECLERC WINS", at("t6", "twenty twenty-four"))],
                         tt, x0=W - 2 * 424 - 60, y0=760, w=400, col=FERRARI)
        elif name == "dog":
            fr = bg_dog.copy()
            credit = "mz_start2"
            if tt > at("u2", "two thousand"):
                blit(fr, panel("2008", "VETTEL · TORO ROSSO · IN THE RAIN", OLD_C), 60, 160, ease((tt - at("u2", "two thousand")) / 0.3))
            if tt > at("u2", "twenty-one"):
                blit(fr, panel("21Y 73D", "YOUNGEST WINNER AT THE TIME", GOLD), 60, 420, ease((tt - at("u2", "twenty-one")) / 0.3))
            if tt > seg["u3"][0]:
                q = ease((tt - seg["u3"][0]) / 1.6)
                blit(fr, panel(f"{int(4371 * q):,} DAYS", "LATER · 2020 · GASLY · ALPHATAURI", NEW_C), W - 820, 420,
                     ease((tt - seg["u3"][0]) / 0.3))
        elif name == "btoday":
            if tt < seg["r2"][0]:
                ph = photos.get("mz_aerial")
                fr = wv.ken_burns(ph, lt, 14, 1.0, 1.12) if ph is not None else base.copy()
                credit = "mz_aerial"
                spr = text_sprite("THE OLD BANKING · STILL STANDING", font("display", 76), fill=WHITE, stroke=4,
                                  stroke_fill=(0, 0, 0))[0]
                blit(fr, spr, 80, 90, ease(lt / 0.4))
            else:
                Hm, fwd = mapcam(T.px(*P["BANKING N"]), 700, 0.5, 2.8 + 0.01 * (tt - seg["r2"][0]))
                fr = T.render(Hm, fwd)
                osm = True
                fr = R["oval"].draw(fr, Hm, fwd, 1.0, OLD_C, 9, 1.0, head=False)
                chip_row(fr, [("1978", "MONZA RALLY BEGINS", at("r2", "monza rally")),
                              ("2020", "WRC FINALE · OGIER", at("r2", "twenty twenty")),
                              ("2021", "WRC FINALE · OGIER", at("r2", "twenty twenty-one"))], tt, x0=150, y0=760, w=420,
                         col=OLD_C)
        elif name == "today":
            fr = today_frame(tt, photos.get("mz_sunset"), base, {"rec": at("z2", "fastest"), "len": seg["z1"][0] + 0.4,
                                                                  "years": at("z3", "every year"),
                                                                  "fans": at("z4", "three hundred")}, s0)
            credit = "mz_sunset"
        else:                                                  # final
            Hm, fwd = mapcam(CEN + np.array([-300, 60]), 1600 + 20 * lt, 0.25, 0.01 * lt)
            fr = (T.render(Hm, fwd).astype(np.float32) * 0.45).astype(np.uint8)
            fr = R["today"].draw(fr, Hm, fwd, 1.0, NEW_C, 5, 0.7, head=False)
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
        if credit and credit in credit_spr:
            blit(fr, credit_spr[credit], W - credit_spr[credit].shape[1] - 30, 18, 0.8)
        elif osm:
            blit(fr, osm_spr, W - osm_spr.shape[1] - 30, 18, 0.75)
        wv.draw_subtitle(fr, subs, tt)
        if name not in ("open", "title", "end", "intro", "dark", "mem61", "mem70") and not name.startswith("card:"):
            blit(fr, brand, W - brand.shape[1] - 50, H - brand.shape[0] - 26, 0.75)
        fr = wv.grade(fr, grain, tt)
        if stills:
            cv2.imwrite(f"/tmp/monza_{tt:06.1f}.jpg", cv2.cvtColor(cv2.resize(fr, (960, 540)), cv2.COLOR_RGB2BGR))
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
    gain[:int(T_hook * SR)] = 0.32
    for nm_ in ("dark", "mem61", "mem70", "d61"):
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
            fx[a:a + len(s)] += s[:nsm - a]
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


SOURCES_URL = "https://github.com/RedBullG/motorsport-bot/blob/main/docs/sources/monza.md"


def sources_page(info):
    """Pagina completă cu surse și credite foto (descrierea YouTube are maximum 5.000 de caractere)."""
    lines = ["# Circuit Stories #2 – Monza: sources and photo credits", "", "## Sources", ""]
    lines += [f"- {s}" for s in SOURCES]
    if info.get("credits"):
        lines += ["", "## Photos (Wikimedia Commons, free licences)", ""]
        for nm, c in info["credits"].items():
            lines.append(f"- {c['author']}, {c['license']} – {c['page']}")
    lines += ["", "Map data © OpenStreetMap contributors (ODbL). Layouts before 1955 are approximate reconstructions."]
    return "\n".join(lines) + "\n"


def description(info):
    def ts(s):
        s = int(s)
        return f"{s // 60}:{s % 60:02d}"
    lines = ["Built in 110 days in 1922, still the fastest track in Formula One. The full story of Monza: the original "
             "road course and banked oval, the layouts of the 1930s, the war, the 1955 banking and the Parabolica, "
             "Fangio's gift from Collins, Monzanapolis, the dark years, the closest finish in F1 history, the "
             "chicanes, the tifosi, the underdogs and the banking today.", "", "0:00 Intro"]
    lines += [f"{ts(t0)} {nm}" for t0, nm in info["chapters"]]
    lines += ["", "Main sources: Formula1.com, Autodromo Nazionale Monza (monzanet.it), Motor Sport magazine, Autosport, "
              "Ferrari.com, Pirelli, FIA, Regione Lombardia archives, Wikipedia.",
              "Photos: Wikimedia Commons (free licences, authors credited on screen). Map data © OpenStreetMap "
              "contributors. Layouts before 1955 are approximate reconstructions.",
              f"Full list of sources and photo credits: {SOURCES_URL}",
              "", "📲 Follow us for daily motorsport news:", f"📸 Instagram: {config.INSTAGRAM_URL}",
              f"🎵 TikTok: {config.TIKTOK_URL}", f"📣 Telegram: {config.TELEGRAM_URL}", f"🦋 Bluesky: {config.BLUESKY_URL}",
              f"𝕏 X: {config.X_URL}",
              "", "Circuit Stories #2", "#F1 #Monza #ItalianGP #TempleOfSpeed #CircuitStories"]
    out = "\n".join(lines)
    assert len(out) <= 5000, len(out)
    return out


def thumbnail(out):
    from .monza_map import layouts, monza_terrain
    T = monza_terrain()
    LL = layouts()
    ro, rn = Route(T, LL["oval"]), Route(T, LL["today"])
    Hm, fwd = T.camera_at(rn.pts.mean(0) + np.array([-380, 40]), 1700, 0.25, 0.0)
    fr = (T.render(Hm, fwd).astype(np.float32) * 0.8).astype(np.uint8)
    fr = ro.draw(fr, Hm, fwd, 1.0, OLD_C, 9, 0.85, head=False)
    S = rn.screen(rn.pts, Hm, fwd)
    cv2.polylines(fr, [np.nan_to_num(S).astype(np.int32)], True, (20, 14, 6), 16, cv2.LINE_AA)
    cv2.polylines(fr, [np.nan_to_num(S).astype(np.int32)], True, NEW_C, 9, cv2.LINE_AA)
    grad = np.linspace(1, 0, W, dtype=np.float32) ** 1.4
    fr = (fr.astype(np.float32) * (1 - 0.7 * grad[None, :, None])).astype(np.uint8)
    blit(fr, text_sprite("MONZA", font("display", 300))[0], 60, 40)
    blit(fr, text_sprite("BUILT IN 110 DAYS", font("display", 120), fill=NEW_C)[0], 70, 380)
    im = Image.fromarray(fr).convert("RGBA")
    slant_label(im, 110, 620, "CIRCUIT STORIES #2", font("cond", 72), NEW_C, h=110, pad=34)
    fr = np.asarray(im.convert("RGB")).copy()
    Image.fromarray(fr).resize((1280, 720), Image.LANCZOS).save(out, quality=92)
    return out

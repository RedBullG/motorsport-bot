"""„Launch tracker 2027”: când își prezintă fiecare echipă mașina/motocicleta. Se actualizează singur.

Baza: data/launches_2027.json (verificată manual). Datele noi găsite în știri (extrase de Gemini doar dacă sunt
anunțate explicit) se păstrează în istoricul botului (kv) și se suprapun peste bază.
"""
import datetime as dt
import json
import re

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import config, storage
from .render import W, H, M, WHITE, font, slant_label, top_bar, footer

MON = ["", "JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
LAUNCH_RE = re.compile(r"(?i)\b(launch|livery|unveil|reveal|presentation|presents?|launches)\b")


def load(conn=None):
    data = json.load(open(config.ROOT / "data" / "launches_2027.json"))
    if conn is not None:
        upd = json.loads(storage.kv_get(conn, "launch_updates", "{}") or "{}")
        for series, teams in upd.items():
            for t in data[series]["teams"]:
                if t["team"] in teams:
                    t.update(teams[t["team"]])
    return data


# ------------------------------------------------------------------ desen
def _covered_car(w, h, color, bike=False):
    """Silueta unei mașini (sau motociclete) acoperite cu prelată, desenată de noi."""
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    xs = np.linspace(0, 1, 160)

    def bump(c, wdt, hgt, sharp=6):          # „deal” cu vârf plat (prelata peste o componentă)
        return hgt / (1 + np.abs((xs - c) / wdt) ** sharp)

    if bike:   # din lateral: roată față, carenaj înalt, rezervor, șa, coadă
        prof = np.maximum.reduce([bump(0.18, 0.13, 0.42), bump(0.38, 0.16, 0.78, 4), bump(0.55, 0.12, 0.62),
                                  bump(0.72, 0.10, 0.50), bump(0.84, 0.10, 0.58), bump(0.80, 0.16, 0.40)])
    else:      # monopost: bot jos, roata față, cockpit + airbox, pontoane, roata spate, eleron spate
        prof = np.maximum.reduce([0.10 + 0.14 * xs, bump(0.22, 0.07, 0.40), bump(0.55, 0.30, 0.30, 8),
                                  bump(0.60, 0.07, 0.62, 4), bump(0.80, 0.07, 0.44), bump(0.95, 0.045, 0.66, 10)])
    k = np.exp(-np.linspace(-3, 3, 31) ** 2); k /= k.sum()   # prelata cade moale: netezim profilul
    prof = np.convolve(np.pad(prof, 15, mode="edge"), k, mode="valid")
    prof = np.minimum(prof, 0.9)
    base = h * 0.92
    top = [(x * w, base - p * h * 1.05) for x, p in zip(xs, prof)]
    poly = top + [(w, base), (0, base)]
    c = np.array(color, float)
    d.polygon(poly, fill=tuple(int(v) for v in c * 0.55) + (255,))
    for k_ in range(1, 6):                                  # cute ale prelatei
        x0 = w * (0.12 + 0.15 * k_)
        d.line([(x0, base - 4), (x0 + w * 0.05, base - prof[int(len(xs) * (x0 / w))] * h * 0.85)],
               fill=tuple(int(min(255, v)) for v in c * 0.9) + (200,), width=3)
    d.line(top, fill=tuple(int(min(255, v * 1.25 + 40)) for v in c) + (255,), width=5)
    glow = im.filter(ImageFilter.GaussianBlur(10))
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out.alpha_composite(glow)
    out.alpha_composite(im)
    return out


def _fmt(date):
    d = dt.date.fromisoformat(date)
    return f"{d.day} {MON[d.month]}"


def tracker_image(series, data, new_team=None):
    accent = config.SERIES_STYLE[series]["accent"]
    s = data[series]
    img = Image.new("RGB", (W, H), (10, 10, 12))
    a = np.asarray(img).astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    a += np.exp(-(((xx - W * 0.5) / 700) ** 2 + ((yy - 120) / 380) ** 2))[..., None] * np.array(accent) * 0.35
    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    top_bar(img, 0, 1, config.SERIES_STYLE[series]["label"], "LAUNCH TRACKER", accent)
    d.text((W // 2, 168), "2027 LAUNCHES", font=font("display", 96), fill=WHITE, anchor="mt")
    confirmed = sum(1 for t in s["teams"] if t.get("date"))
    d.text((W // 2, 286), f"{confirmed} OF {len(s['teams'])} CONFIRMED", font=font("cond", 40), fill=accent, anchor="mt")
    teams = sorted(s["teams"], key=lambda t: (t.get("date") is None, t.get("date") or "", t["team"]))
    cols, gap = 3, 18
    tw = (W - 2 * M - (cols - 1) * gap) // cols
    th = 186
    y0 = 340
    for i, t in enumerate(teams):
        r, c = divmod(i, cols)
        n_row = min(cols, len(teams) - r * cols)
        x = M + c * (tw + gap) + (cols - n_row) * (tw + gap) // 2
        y = y0 + r * (th + gap)
        col = tuple(t["color"])
        tile = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
        td = ImageDraw.Draw(tile)
        g = np.linspace(0.42, 0.12, th)[:, None, None] * np.array(col + (0,), float)
        grad = np.zeros((th, tw, 4), np.float32) + g
        grad[..., 3] = 255
        tile = Image.fromarray(np.clip(grad, 0, 255).astype(np.uint8), "RGBA")
        td = ImageDraw.Draw(tile)
        td.rounded_rectangle([1, 1, tw - 2, th - 2], 18, outline=col + (255,), width=3)
        td.text((tw // 2, 16), t["team"].upper(), font=font("cond", 30 if len(t["team"]) < 13 else 24),
                fill=(255, 255, 255, 255), anchor="mt")
        light = sum(col) > 520
        if t.get("date"):
            dd = dt.date.fromisoformat(t["date"])
            td.text((tw // 2, 100), f"{dd.day}", font=font("display", 92), fill=(255, 255, 255, 255), anchor="mm")
            td.text((tw // 2, 160), MON[dd.month] + (f" · {t['car']}" if t.get("car") else ""),
                    font=font("cond", 30), fill=(235, 235, 240, 255), anchor="mm")
        else:   # încă nu se știe: semnul întrebării „acoperit”, în culoarea echipei
            q = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
            ImageDraw.Draw(q).text((tw // 2, 96), "?", font=font("display", 96), fill=col + (255,), anchor="mm")
            tile.alpha_composite(q.filter(ImageFilter.GaussianBlur(9)))
            tile.alpha_composite(q)
            ImageDraw.Draw(tile).text((tw // 2, 162), "TBC", font=font("cond", 30), fill=(190, 190, 198, 255),
                                      anchor="mm")
        img.paste(tile, (x, y), tile)
        if new_team and t["team"] == new_team:
            slant_label(img, x + tw - 104, y - 12, "NEW", font("cond", 28), accent, h=42, pad=14)
    ev = s.get("event")
    y = y0 + ((len(teams) + cols - 1) // cols) * (th + gap) - 2
    if ev:
        d.rounded_rectangle([M, y, W - M, y + 74], 37, outline=tuple(accent), width=3)
        d.text((W // 2, y + 37), f"{ev['label']}  ·  {_fmt(ev['date'])}", font=font("cond", 38), fill=WHITE, anchor="mm")
    footer(img, accent)
    return img


def tracker_post(series, out_dir, conn=None, new_team=None):
    data = load(conn)
    img = tracker_image(series, data, new_team)
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / f"launches_{series.lower()}.jpg"
    img.save(p, quality=93)
    s = data[series]
    label = {"F1": "Formula 1", "MOTOGP": "MotoGP"}[series]
    conf = [t for t in sorted(s["teams"], key=lambda t: t.get("date") or "9") if t.get("date")]
    lines = [f"{t['team']}{' ' + t['car'] if t.get('car') else ''}: {_fmt(t['date']).title()}"
             f"{' (' + t['venue'] + ')' if t.get('venue') else ''}" for t in conf]
    head = (f"🚨 NEW: {new_team} confirmed its 2027 launch date!\n\n" if new_team else "")
    caption = (
        f"{head}{label} 2027 launch tracker 🗓️ When will we see the new "
        f"{'bikes' if series == 'MOTOGP' else 'cars'}?\n\n" + "\n".join(lines) +
        f"\n\n{len(conf)} of {len(s['teams'])} teams confirmed – we update this as soon as a date is announced. "
        "Save it 📌\n\nWhich launch are you waiting for? 👇\n\n"
        f"🇷🇴 Când își prezintă echipele {'motocicletele' if series == 'MOTOGP' else 'mașinile'} pentru 2027: "
        f"{len(conf)} din {len(s['teams'])} au anunțat data. Actualizăm lista la fiecare anunț nou.\n\n"
        + ("#F1 #Formula1 #F1Launch #F12027" if series == "F1" else "#MotoGP #MotoGP2027 #MotoGPLaunch") +
        " #motorsport"
    )
    return [p], caption


# ------------------------------------------------------------------ actualizare din știri
SCHEMA = {"type": "object", "properties": {
    "found": {"type": "boolean"},
    "series": {"type": "string", "enum": ["F1", "MOTOGP", "OTHER"]},
    "team": {"type": "string"}, "date": {"type": "string", "description": "YYYY-MM-DD"},
    "venue": {"type": "string"}, "car": {"type": "string"}},
    "required": ["found", "series", "team", "date", "venue", "car"]}


def check_story(conn, story):
    """Dacă știrea anunță OFICIAL data de lansare a unei echipe, o salvează. Întoarce (series, team) sau None."""
    from . import writer
    title = story.main.title
    if not LAUNCH_RE.search(title):
        return None
    key = f"launchchk:{story.main.link}"
    if storage.kv_get(conn, key):
        return None
    storage.kv_set(conn, key, 1)
    data = load(conn)
    teams = {s: [t["team"] for t in data[s]["teams"]] for s in ("F1", "MOTOGP")}
    user = (f"Story title: {title}\nSummary: {story.main.summary[:1200]}\n\nF1 teams: {teams['F1']}\n"
            f"MotoGP teams: {teams['MOTOGP']}\n\nDoes this story report that ONE of these teams has OFFICIALLY "
            "announced the date of its 2027 car/bike launch or livery reveal? Only answer found=true if an exact "
            "day is stated as confirmed (not rumoured, not 'expected'). Use the exact team name from the lists.")
    try:
        res = writer.structured("You extract facts precisely. Never guess.", user, SCHEMA, "launch", heavy=False,
                                max_tokens=400)
    except Exception:
        return None
    if not res or not res.get("found") or res.get("series") not in ("F1", "MOTOGP"):
        return None
    team = res.get("team")
    if team not in teams[res["series"]]:
        return None
    try:
        d = dt.date.fromisoformat(res["date"])
        if d.year != 2027:
            return None
    except Exception:
        return None
    cur = next(t for t in data[res["series"]]["teams"] if t["team"] == team)
    if cur.get("date") == res["date"]:
        return None
    upd = json.loads(storage.kv_get(conn, "launch_updates", "{}") or "{}")
    entry = {"date": res["date"]}
    if res.get("venue"):
        entry["venue"] = res["venue"]
    if res.get("car"):
        entry["car"] = res["car"]
    upd.setdefault(res["series"], {})[team] = entry
    storage.kv_set(conn, "launch_updates", json.dumps(upd))
    return res["series"], team

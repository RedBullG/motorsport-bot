"""Carusel „Calendarul sezonului” (F1 / MotoGP) din data/calendar_2027.json.

Datele sunt verificate manual din sursele oficiale (vezi câmpul _sources din fișier), nu scrise de AI.
"""
import datetime as dt
import json

import numpy as np
from PIL import Image, ImageDraw

from . import config
from .render import W, H, M, WHITE, BG_DARK, font, slant, slant_label, top_bar, footer

MON = ["", "JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
LUNI = ["", "ian", "feb", "mar", "apr", "mai", "iun", "iul", "aug", "sep", "oct", "nov", "dec"]
GREY = (165, 165, 172)
KEYS = {"F1": "F1", "MOTOGP": "MotoGP"}
TAGS = {"F1": "#F1 #Formula1 #F1Calendar #F12027", "MOTOGP": "#MotoGP #MotoGP2027 #MotoGPCalendar"}


def load(series):
    data = json.load(open(config.ROOT / "data" / "calendar_2027.json"))
    return data[KEYS[series]]


def _d(s):
    return dt.date.fromisoformat(s)


def span(a, b):
    a, b = _d(a), _d(b)
    if a.month == b.month:
        return f"{a.day}–{b.day} {MON[b.month]}"
    return f"{a.day} {MON[a.month]} – {b.day} {MON[b.month]}"


def _mini_track(name):
    """Traseul circuitului (data/circuits.geojson) ca listă de puncte normalizate, sau None."""
    from .video import find_circuit
    _, coords = find_circuit({"circuit": name})
    if not coords:
        return None
    pts = np.array(coords, dtype=float)
    lat0 = np.radians(pts[:, 1].mean())
    xy = np.c_[pts[:, 0] * np.cos(lat0), -pts[:, 1]]
    xy -= xy.min(0)
    return xy / max(xy.max(), 1e-9)


def _motogp_track(r):
    """Traseul MotoGP din planul oficial (API-ul public motogp.com), sau None."""
    try:
        from .motogp_tracks import circuit_info
        info = circuit_info(r)
        return info["pts"] if info and info.get("pts") is not None else None
    except Exception as e:
        print(f"  [MotoGP] {r.get('circuit')}: traseu indisponibil ({e})")
        return None


def _draw_track(img, xy, box, color, width=3):
    x0, y0, x1, y1 = box
    s = min(x1 - x0, y1 - y0)
    w, h = xy[:, 0].max() * s, xy[:, 1].max() * s
    ox, oy = x0 + (x1 - x0 - w) / 2, y0 + (y1 - y0 - h) / 2
    pts = [(ox + x * s, oy + y * s) for x, y in xy]
    ImageDraw.Draw(img).line(pts + [pts[0]], fill=color, width=width, joint="curve")


def _bg(accent):
    img = Image.new("RGB", (W, H), BG_DARK)
    d = ImageDraw.Draw(img)
    for x in range(-H, W, 46):
        d.line([(x, H), (x + H * 0.6, 0)], fill=(16, 16, 19), width=2)
    return img


def _cover(series, cal, accent, total):
    style = config.SERIES_STYLE[series]
    img = _bg(accent)
    d = ImageDraw.Draw(img)
    top_bar(img, 0, total, style["label"], "CALENDAR", accent)
    rs = cal["rounds"]
    d.text((M - 6, 230), str(cal["season"]), font=font("display", 300), fill=accent)
    d.text((M, 580), "SEASON CALENDAR", font=font("display", 104), fill=WHITE)
    facts = [f"{len(rs)} ROUNDS"]
    n_sprint = sum(1 for r in rs if r.get("sprint"))
    if n_sprint:
        facts.append(f"{n_sprint} SPRINTS")
    a, b = _d(rs[0]["end"]), _d(rs[-1]["end"])
    facts.append(f"{a.day} {MON[a.month]} – {b.day} {MON[b.month]}")
    d.text((M, 720), "  ·  ".join(facts), font=font("cond", 52), fill=accent)
    y = 840
    for label, r in (("OPENER", rs[0]), ("FINALE", rs[-1])):
        slant_label(img, M, y, label, font("cond", 40), accent, h=60)
        d.text((M + 230, y + 4), f"{r['gp'].upper()}", font=font("display", 60), fill=WHITE)
        d.text((M + 230, y + 74), f"{r['circuit']}  ·  {span(r['start'], r['end'])}",
               font=font("body_med", 32), fill=GREY)
        y += 170
    if cal.get("status") == "provisional":
        d.text((M, H - 150), "PROVISIONAL CALENDAR – DATES MAY CHANGE", font=font("cond", 36), fill=GREY)
    elif cal.get("testing"):
        d.text((M, H - 150), f"PRE-SEASON TESTING  ·  {cal['testing']}", font=font("cond", 36), fill=GREY)
    footer(img, accent)
    return img


def _list(series, cal, rows, accent, idx, total):
    style = config.SERIES_STYLE[series]
    img = _bg(accent)
    d = ImageDraw.Draw(img)
    top_bar(img, idx, total, style["label"], f"{cal['season']} CALENDAR", accent)
    y0, rh = 175, min(86, (H - 175 - 150) // len(rows))
    notes = []
    for i, r in enumerate(rows):
        y = y0 + i * rh
        if i % 2 == 0:
            d.rectangle([M - 20, y, W - M + 20, y + rh - 6], fill=(20, 20, 24))
        cy = y + (rh - 6) / 2
        d.text((M, cy), f"{r['r']:02d}", font=font("display", 46), fill=accent, anchor="lm")
        d.text((M + 95, cy), span(r["start"], r["end"]), font=font("cond", 36), fill=GREY, anchor="lm")
        name = r["gp"].upper() + ("*" if r.get("note") else "")
        if r.get("note"):
            notes.append(f"*{r['gp']}: {r['note']}")
        d.text((M + 330, y + 8), name, font=font("cond", 42), fill=WHITE)
        d.text((M + 330, y + 50), r["circuit"], font=font("body_med", 24), fill=GREY)
        if r.get("sprint"):
            slant_label(img, W - M - 250, int(cy - 20), "SPRINT", font("cond", 28), accent, h=40, pad=14)
        tr = _mini_track(r["circuit"]) if series == "F1" else _motogp_track(r)
        if tr is not None:
            _draw_track(img, tr, (W - M - 80, y + 8, W - M, y + rh - 14), (235, 235, 240), 2)
    if notes:
        f = font("body_med", 22)
        d.text((M, H - 130), "   ".join(sorted(set(notes)))[:140], font=f, fill=GREY)
    footer(img, accent)
    return img


def calendar_post(series, out_dir):
    cal = load(series)
    accent = config.SERIES_STYLE[series]["accent"]
    rs = cal["rounds"]
    half = (len(rs) + 1) // 2
    total = 3
    imgs = [_cover(series, cal, accent, total),
            _list(series, cal, rs[:half], accent, 1, total),
            _list(series, cal, rs[half:], accent, 2, total)]
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for i, im in enumerate(imgs):
        p = out_dir / f"calendar_{series.lower()}_{i + 1}.jpg"
        im.save(p, quality=93)
        files.append(p)
    a, b = rs[0], rs[-1]
    label = {"F1": "Formula 1", "MOTOGP": "MotoGP"}.get(series, config.SERIES_STYLE[series]["label"].title())
    prov = cal.get("status") == "provisional"
    sprints = sum(1 for r in rs if r.get("sprint"))
    da, db = _d(a["end"]), _d(b["end"])
    caption = (
        f"The {cal['season']} {label} calendar is here 🗓️{' (provisional)' if prov else ''}\n\n"
        f"{len(rs)} rounds{f', {sprints} Sprints' if sprints else ''}: it all starts in {a['gp']} "
        f"({span(a['start'], a['end']).title()}) and ends in {b['gp']} ({span(b['start'], b['end']).title()}).\n\n"
        "Save this post so you never miss a race weekend 📌\nWhich round are you going to? 👇\n\n"
        f"🇷🇴 Calendarul {label} {cal['season']}{' (provizoriu)' if prov else ''}: {len(rs)} de etape"
        f"{f', {sprints} sprinturi' if sprints else ''}, de la {a['gp']} ({da.day} {LUNI[da.month]}) "
        f"până la {b['gp']} ({db.day} {LUNI[db.month]}).\n\n"
        f"{TAGS[series]} #motorsport"
    )
    return files, caption

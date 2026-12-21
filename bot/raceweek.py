"""Postarea „Săptămâna cursei”: traseul, datele circuitului, orele de start în fusurile publicului și cine
transmite. Orele: F1 – FIA; MotoGP – programul standard oficial. Conversia cu zoneinfo (ora de vară inclusă).
"""
import datetime as dt
import json
from zoneinfo import ZoneInfo

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import calendar_post as cp, config
from .render import W, H, M, WHITE, font, slant_label, top_bar, footer

DAYS = {"fri": 4, "sat": 5, "sun": 6, "thu": 3}
DNAME = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
SNAME = {"SQ": "SPRINT QUALI", "S": "SPRINT", "Q": "QUALIFYING", "R": "RACE"}
SNAME_MOTO = {**SNAME, "Q": "GP QUALI", "R": "GRAND PRIX"}     # MotoGP 2027: două calificări, două grile
RO_S = {"SQ": "Calificări sprint", "S": "Sprint", "Q": "Calificări", "R": "Cursa"}
RO_S_MOTO = {**RO_S, "Q": "Calificări Grand Prix (Q1+Q2)", "R": "Grand Prix"}
RO_D = ["luni", "marți", "miercuri", "joi", "vineri", "sâmbătă", "duminică"]
ORDER = ("SQ", "S", "Q", "R")


def session_times(r):
    end = dt.date.fromisoformat(r["end"])
    tz = ZoneInfo(r["tz"])
    out = {}
    for code, (day, hhmm) in r["sessions"].items():
        d = end - dt.timedelta(days=(end.weekday() - DAYS[day]) % 7)
        h, m = map(int, hhmm.split(":"))
        out[code] = dt.datetime(d.year, d.month, d.day, h, m, tzinfo=tz)
    return dict(sorted(out.items(), key=lambda kv: kv[1]))


def find_round(series, when=None):
    """Etapa care începe în următoarele 6 zile, sau None."""
    today = when or dt.date.today()
    for r in cp.load(series)["rounds"]:
        if 0 <= (dt.date.fromisoformat(r["start"]) - today).days <= 6:
            return r
    return None


def broadcasters(series):
    data = json.load(open(config.ROOT / "data" / "broadcasters_2027.json"))
    return [(c["country"], c["F1" if series == "F1" else "MOTOGP"]) for c in data["countries"]]


# ------------------------------------------------------------------ fundal: poză reală, nu negru plat
def _photo(series, r, seed=0):
    from . import backgrounds
    from .video import render_fit
    for q in (f"{r['circuit']} circuit", f"{r['gp']} Grand Prix {r['circuit']}", f"{r['circuit']} race track"):
        try:
            img, credit, _ = backgrounds.commons_background(q, ())
            return render_fit(img.info.get("raw", img), W, H).convert("RGB"), credit
        except Exception:
            continue
    accent = config.SERIES_STYLE[series]["accent"]
    return backgrounds.generated_background(series, accent, seed, size=(W, H)).convert("RGB"), ""


def _grade(photo, accent, heavy):
    """Poza întunecată + gradient + strălucire în culoarea campionatului."""
    base = photo.filter(ImageFilter.GaussianBlur(14 if heavy else 3))
    a = np.asarray(base).astype(np.float32) * (0.24 if heavy else 0.42)
    y = np.linspace(0, 1, H)[:, None, None]
    a *= (1 - 0.55 * y)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    glow = np.exp(-(((xx - W * 0.9) / 600) ** 2 + ((yy - H * 0.12) / 520) ** 2))[..., None]
    a += glow * np.array(accent, np.float32) * 0.35
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def _band(img, box):
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(ov).rectangle(box, fill=(0, 0, 0, 115))
    return Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")


def _track_pts(series, r):
    """(puncte normalizate, info) – F1 din data/circuits.geojson, MotoGP din API-ul oficial."""
    if series == "F1":
        from .video import find_circuit
        feats = json.load(open(config.ROOT / "data" / "circuits.geojson"))["features"]
        name, _ = find_circuit({"circuit": r["circuit"]})
        props = next((f["properties"] for f in feats
                      if name in (f["properties"].get("Location"), f["properties"].get("Name"))), {})
        info = {"length_km": round(props["length"] / 1000, 2) if props.get("length") else None,
                "first_gp": props.get("firstgp"), "name": props.get("Name")}
        return cp._mini_track(r["circuit"]), info
    try:
        from . import motogp_tracks
        info = motogp_tracks.circuit_info(r) or {}
        return info.get("pts"), info
    except Exception as e:
        print(f"  [raceweek] info circuit MotoGP: {e}")
        return None, {}


def _neon(img, pts, box, accent):
    x0, y0, x1, y1 = box
    s = min(x1 - x0, y1 - y0)
    w, h = pts[:, 0].max() * s, pts[:, 1].max() * s
    ox, oy = x0 + (x1 - x0 - w) / 2, y0 + (y1 - y0 - h) / 2
    poly = [(ox + x * s, oy + y * s) for x, y in pts]
    glow = Image.new("RGB", img.size, (0, 0, 0))
    ImageDraw.Draw(glow).line(poly + [poly[0]], fill=tuple(accent), width=26, joint="curve")
    glow = glow.filter(ImageFilter.GaussianBlur(12))
    out = Image.fromarray(np.clip(np.asarray(img).astype(np.int16) + np.asarray(glow), 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(out)
    d.line(poly + [poly[0]], fill=(255, 255, 255), width=6, joint="curve")
    st = poly[0]
    d.ellipse([st[0] - 11, st[1] - 11, st[0] + 11, st[1] + 11], fill=tuple(accent))
    return out


def _slide1(series, cal, r, accent, photo, pts, info):
    img = _grade(photo, accent, False)
    if pts is not None:
        img = _neon(img, pts, (M + 40, 560, W - M - 40, H - 300), accent)
    d = ImageDraw.Draw(img)
    top_bar(img, 0, 3, config.SERIES_STYLE[series]["label"], "RACE WEEK", accent)
    d.text((M, 160), f"ROUND {r['r']:02d} / {len(cal['rounds'])}", font=font("cond", 48), fill=accent)
    name = r["gp"].upper()
    d.text((M, 215), name, font=font("display", 150 if len(name) <= 9 else 112), fill=WHITE)
    d.text((M, 400), (info.get("name") or r["circuit"]).upper(), font=font("cond", 44), fill=(235, 235, 240))
    d.text((M, 456), cp.span(r["start"], r["end"]), font=font("cond", 46), fill=accent)
    if r.get("sprint"):
        slant_label(img, W - M - 300, 456, "SPRINT WEEKEND", font("cond", 36), accent, h=56)
    stats = []
    if info.get("length_km"):
        stats.append(("LENGTH", f"{info['length_km']:.2f} KM"))
    if info.get("corners"):
        stats.append(("CORNERS", str(info["corners"])))
    if info.get("straight_m"):
        stats.append(("LONGEST STRAIGHT", f"{info['straight_m']:,} M"))
    if info.get("first_gp"):
        stats.append(("FIRST F1 GP", str(info["first_gp"])))
    if stats:
        cw = (W - 2 * M) // len(stats)
        y = H - 250
        for i, (lab, val) in enumerate(stats):
            x = M + i * cw
            d.rectangle([x, y, x + 6, y + 96], fill=tuple(accent))
            d.text((x + 22, y - 2), lab, font=font("cond", 30), fill=(200, 200, 206))
            d.text((x + 22, y + 34), val, font=font("display", 58), fill=WHITE)
    footer(img, accent)
    return img


def _slide2(series, cal, r, accent, photo):
    img = _grade(photo, accent, True)
    st = session_times(r)
    codes = list(st)                      # în ordinea în care au loc
    zones = [("LOCAL", r["tz"])] + list(config.VIEWER_ZONES)
    y0 = 386
    rh = min(116, (H - 190 - y0) // len(zones))
    for k in range(0, len(zones), 2):
        img = _band(img, [M - 20, y0 + k * rh, W - M + 20, y0 + k * rh + rh - 8])
    d = ImageDraw.Draw(img)
    top_bar(img, 1, 3, config.SERIES_STYLE[series]["label"], "START TIMES", accent)
    d.text((M, 150), "START TIMES", font=font("display", 84), fill=WHITE)
    d.text((M, 250), f"{r['gp'].upper()} · {cp.span(r['start'], r['end'])}", font=font("cond", 40), fill=accent)
    x0 = M + 300
    cw = (W - M - x0) // len(codes)
    names = SNAME_MOTO if series == "MOTOGP" else SNAME
    for i, c in enumerate(codes):
        d.text((x0 + i * cw + cw - 10, 330), names[c], font=font("cond", 28 if len(codes) > 3 else 34),
               fill=accent, anchor="ra")
    for k, (label, tz) in enumerate(zones):
        y = y0 + k * rh
        d.text((M, y + rh / 2 - 4), label, font=font("cond", 38), fill=accent if k == 0 else WHITE, anchor="lm")
        for i, c in enumerate(codes):
            t = st[c].astimezone(ZoneInfo(tz))
            cx = x0 + i * cw + cw - 10
            d.text((cx, y + rh / 2 - 20), t.strftime("%H:%M"), font=font("display", 50), fill=WHITE, anchor="rm")
            d.text((cx, y + rh / 2 + 24), DNAME[t.weekday()], font=font("cond", 25), fill=(185, 185, 192), anchor="rm")
    if r.get("standard_times"):
        d.text((M, H - 140), "New 2027 format: Sprint Quali (Fri) sets the Sprint grid, GP Quali (Q1 + Q2, Sat)",
               font=font("body_med", 23), fill=(185, 185, 192))
        d.text((M, H - 112), "sets the Grand Prix grid. Standard schedule – check the official timetable.",
               font=font("body_med", 23), fill=(185, 185, 192))
    footer(img, accent)
    return img


def _slide3(series, cal, r, accent, photo):
    img = _grade(photo, accent, True)
    rows = broadcasters(series)
    y0 = 330
    rh = (H - 200 - y0) // len(rows)
    for k in range(0, len(rows), 2):
        img = _band(img, [M - 20, y0 + k * rh, W - M + 20, y0 + k * rh + rh - 8])
    d = ImageDraw.Draw(img)
    top_bar(img, 2, 3, config.SERIES_STYLE[series]["label"], "WHERE TO WATCH", accent)
    d.text((M, 150), "WHERE TO WATCH", font=font("display", 84), fill=WHITE)
    d.text((M, 250), f"{config.SERIES_STYLE[series]['label']} · {cal['season']} TV & STREAMING",
           font=font("cond", 40), fill=accent)
    for k, (country, who) in enumerate(rows):
        y = y0 + k * rh
        d.rectangle([M, y + 14, M + 6, y + rh - 22], fill=tuple(accent))
        d.text((M + 24, y + rh / 2 - 4), country, font=font("cond", 40), fill=WHITE, anchor="lm")
        d.text((W - M, y + rh / 2 - 4), who, font=font("cond", 40 if len(who) <= 24 else 32),
               fill=(235, 235, 240), anchor="rm")
    d.text((M, H - 128), "Broadcast rights can change – check your local listings.", font=font("body_med", 23),
           fill=(185, 185, 192))
    footer(img, accent)
    return img


def raceweek_post(series, r, out_dir, seed=0):
    cal = cp.load(series)
    accent = config.SERIES_STYLE[series]["accent"]
    photo, credit = _photo(series, r, seed)
    pts, info = _track_pts(series, r)
    slides = [_slide1(series, cal, r, accent, photo, pts, info), _slide2(series, cal, r, accent, photo),
              _slide3(series, cal, r, accent, photo)]
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for i, im in enumerate(slides):
        p = out_dir / f"raceweek_{series.lower()}_{r['r']:02d}_{i + 1}.jpg"
        im.save(p, quality=93)
        files.append(p)
    st = session_times(r)
    label = {"F1": "Formula 1", "MOTOGP": "MotoGP"}[series]
    uk, ro = ZoneInfo("Europe/London"), ZoneInfo("Europe/Bucharest")
    names, ro_names = (SNAME_MOTO, RO_S_MOTO) if series == "MOTOGP" else (SNAME, RO_S)
    lines_en = [f"{names[c].title().replace('Gp ', 'GP ')}: {DNAME[t.astimezone(uk).weekday()].title()} {t.astimezone(uk):%H:%M} UK"
                for c, t in st.items()]
    lines_ro = [f"{ro_names[c]}: {RO_D[t.astimezone(ro).weekday()]}, ora {t.astimezone(ro):%H:%M}" for c, t in st.items()]
    ro_tv = dict(broadcasters(series)).get("ROMANIA", "")
    tags = {"F1": "#F1 #Formula1", "MOTOGP": "#MotoGP"}[series]
    caption = (
        f"It's race week! 🏁 Round {r['r']} of the {cal['season']} {label} season takes us to {r['gp']} "
        f"({r['circuit']}, {cp.span(r['start'], r['end']).title()}).\n\n" + "\n".join(lines_en) +
        "\n\nSwipe for start times in your time zone ⏰ and where to watch 📺 Save this post!\n\n"
        f"🇷🇴 Săptămâna cursei: {r['gp']}, etapa {r['r']}. Ora României:\n" + "\n".join(lines_ro) +
        (f"\nÎn România: {ro_tv}" if ro_tv else "") +
        f"\n\n{tags} #{r['gp'].replace(' ', '')}GP #motorsport" +
        (f"\n\n📷 {credit}" if credit else "") +
        ("\n🗺️ Circuit data: MotoGP.com" if series == "MOTOGP" and pts is not None else "")
    )
    return files, caption

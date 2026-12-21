"""Postarea „Săptămâna cursei”: traseul, datele și orele de start în fusurile orare ale publicului.

Orele vin din data/calendar_2027.json (F1: FIA; MotoGP: programul standard oficial), convertite cu zoneinfo
(ține cont de ora de vară / iarnă din fiecare țară).
"""
import datetime as dt
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw

from . import calendar_post as cp, config
from .render import W, H, M, WHITE, font, slant_label, top_bar, footer

DAYS = {"fri": 4, "sat": 5, "sun": 6, "thu": 3}
DNAME = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
SNAME = {"SQ": "SPRINT QUALI", "S": "SPRINT", "Q": "QUALIFYING", "R": "RACE"}
RO_S = {"SQ": "Calificări sprint", "S": "Sprint", "Q": "Calificări", "R": "Cursa"}
RO_D = ["luni", "marți", "miercuri", "joi", "vineri", "sâmbătă", "duminică"]


def session_times(r):
    """{cod: datetime local} pentru sesiunile etapei."""
    end = dt.date.fromisoformat(r["end"])
    tz = ZoneInfo(r["tz"])
    out = {}
    for code, (day, hhmm) in r["sessions"].items():
        d = end - dt.timedelta(days=(end.weekday() - DAYS[day]) % 7)
        h, m = map(int, hhmm.split(":"))
        out[code] = dt.datetime(d.year, d.month, d.day, h, m, tzinfo=tz)
    return out


def find_round(series, when=None):
    """Etapa din săptămâna următoare (de luni până duminică), sau None."""
    cal = cp.load(series)
    today = when or dt.date.today()
    for r in cal["rounds"]:
        start = dt.date.fromisoformat(r["start"])
        if 0 <= (start - today).days <= 6:
            return r
    return None


def _slide1(series, cal, r, accent):
    img = cp._bg(accent)
    d = ImageDraw.Draw(img)
    top_bar(img, 0, 2, config.SERIES_STYLE[series]["label"], "RACE WEEK", accent)
    d.text((M, 170), f"ROUND {r['r']:02d} / {len(cal['rounds'])}", font=font("cond", 50), fill=accent)
    name = r["gp"].upper()
    f = font("display", 150 if len(name) <= 9 else 112)
    d.text((M, 230), name, font=f, fill=WHITE)
    d.text((M, 420), f"{r['circuit'].upper()}  ·  {cp.span(r['start'], r['end'])}", font=font("cond", 52), fill=(225, 225, 230))
    if r.get("sprint"):
        slant_label(img, M, 500, "SPRINT WEEKEND", font("cond", 40), accent, h=62)
    tr = cp._mini_track(r["circuit"]) if series == "F1" else None
    if tr is not None:
        cp._draw_track(img, tr, (M + 60, 600, W - M - 60, H - 200), accent, 14)
        cp._draw_track(img, tr, (M + 60, 600, W - M - 60, H - 200), (255, 255, 255), 4)
    else:
        loc = session_times(r)["R"]
        d.text((M, 640), "RACE", font=font("cond", 60), fill=accent)
        big = font("display", 260)
        d.text((M, 700), loc.strftime("%H:%M"), font=big, fill=WHITE)
        bb = d.textbbox((M, 700), loc.strftime("%H:%M"), font=big)
        d.text((M, bb[3] + 30), f"{DNAME[loc.weekday()]} · LOCAL TIME", font=font("cond", 50), fill=(225, 225, 230))
    footer(img, accent)
    return img


def _slide2(series, cal, r, accent):
    img = cp._bg(accent)
    d = ImageDraw.Draw(img)
    top_bar(img, 1, 2, config.SERIES_STYLE[series]["label"], "START TIMES", accent)
    st = session_times(r)
    codes = [c for c in ("SQ", "S", "Q", "R") if c in st]
    d.text((M, 160), f"{r['gp'].upper()} · START TIMES", font=font("display", 70), fill=WHITE)
    x0 = M + 300
    cw = (W - M - x0) // len(codes)
    y = 290
    for i, c in enumerate(codes):
        d.text((x0 + i * cw + cw - 10, y), SNAME[c], font=font("cond", 30 if len(codes) > 2 else 38),
               fill=accent, anchor="ra")
    y += 60
    zones = [("LOCAL", r["tz"])] + list(config.VIEWER_ZONES)
    rh = min(118, (H - 200 - y) // len(zones))
    for k, (label, tz) in enumerate(zones):
        if k % 2 == 0:
            d.rectangle([M - 20, y, W - M + 20, y + rh - 8], fill=(20, 20, 24))
        d.text((M, y + rh / 2 - 4), label, font=font("cond", 40), fill=WHITE if k else accent, anchor="lm")
        for i, c in enumerate(codes):
            t = st[c].astimezone(ZoneInfo(tz))
            cx = x0 + i * cw + cw - 10
            d.text((cx, y + rh / 2 - 22), t.strftime("%H:%M"), font=font("display", 52), fill=WHITE, anchor="rm")
            d.text((cx, y + rh / 2 + 24), DNAME[t.weekday()], font=font("cond", 26), fill=(170, 170, 178), anchor="rm")
        y += rh
    if r.get("standard_times"):
        d.text((M, H - 130), "Standard MotoGP schedule (local time) – check the official timetable on race week",
               font=font("body_med", 24), fill=(150, 150, 158))
    footer(img, accent)
    return img


def raceweek_post(series, r, out_dir):
    cal = cp.load(series)
    accent = config.SERIES_STYLE[series]["accent"]
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for i, im in enumerate([_slide1(series, cal, r, accent), _slide2(series, cal, r, accent)]):
        p = out_dir / f"raceweek_{series.lower()}_{r['r']:02d}_{i + 1}.jpg"
        im.save(p, quality=93)
        files.append(p)
    st = session_times(r)
    label = {"F1": "Formula 1", "MOTOGP": "MotoGP"}[series]
    lines_en = [f"{SNAME[c].title()}: {DNAME[t.astimezone(ZoneInfo('Europe/London')).weekday()].title()} "
                f"{t.astimezone(ZoneInfo('Europe/London')):%H:%M} UK" for c, t in st.items()]
    lines_ro = [f"{RO_S[c]}: {RO_D[t.astimezone(ZoneInfo('Europe/Bucharest')).weekday()]}, "
                f"ora {t.astimezone(ZoneInfo('Europe/Bucharest')):%H:%M}" for c, t in st.items()]
    tags = {"F1": "#F1 #Formula1", "MOTOGP": "#MotoGP"}[series]
    caption = (
        f"It's race week! 🏁 Round {r['r']} of the {cal['season']} {label} season takes us to {r['gp']} "
        f"({r['circuit']}, {cp.span(r['start'], r['end']).title()}).\n\n" + "\n".join(lines_en) +
        "\n\nSwipe for start times in your time zone ⏰ Save this post!\n\n"
        f"🇷🇴 Săptămâna cursei: {r['gp']}, etapa {r['r']}. Ora României:\n" + "\n".join(lines_ro) +
        f"\n\n{tags} #{r['gp'].replace(' ', '')}GP #motorsport"
    )
    return files, caption

"""„Calendarul lansărilor” (prezentările echipelor + testele) din data/launches/<serie>_<an>.json.
Datele le introduce Claude din surse verificate; nu le scrie AI-ul."""
import datetime as dt
import json

from PIL import ImageDraw

from . import config
from .calendar_post import MON, GREY, _bg
from .render import W, H, M, WHITE, font, slant_label, top_bar, footer


def load(name):
    return json.load(open(config.ROOT / "data" / "launches" / f"{name}.json"))


def _day(s):
    d = dt.date.fromisoformat(s)
    return f"{d.day} {MON[d.month]}", dt.date(d.year, d.month, d.day).strftime("%a").upper()


def _cover(cal, accent, total):
    style = config.SERIES_STYLE[cal["series"]]
    img = _bg(accent)
    d = ImageDraw.Draw(img)
    top_bar(img, 0, total, style["label"], "LAUNCH SEASON", accent)
    d.text((M - 6, 230), str(cal["season"]), font=font("display", 300), fill=accent)
    d.text((M, 580), "LAUNCH CALENDAR", font=font("display", 104), fill=WHITE)
    teams = [e for e in cal["events"] if not e.get("kind")]
    d.text((M, 720), f"{len(teams)} TEAM LAUNCHES CONFIRMED  ·  NEW 850cc ERA", font=font("cond", 50), fill=accent)
    y = 840
    first = teams[0]
    day, wd = _day(first["date"])
    slant_label(img, M, y, "FIRST", font("cond", 40), accent, h=60)
    d.text((M + 230, y + 4), first["team"].upper(), font=font("display", 60), fill=WHITE)
    d.text((M + 230, y + 74), f"{wd} {day}" + (f"  ·  {first['place']}" if first["place"] else ""),
           font=font("body_med", 32), fill=GREY)
    d.text((M, H - 150), "DATES MAY CHANGE  ·  WE'LL UPDATE AS TEAMS ANNOUNCE", font=font("cond", 36), fill=GREY)
    footer(img, accent)
    return img


def _list(cal, accent, idx, total):
    style = config.SERIES_STYLE[cal["series"]]
    img = _bg(accent)
    d = ImageDraw.Draw(img)
    top_bar(img, idx, total, style["label"], f"{cal['season']} LAUNCHES", accent)
    rows = cal["events"]
    y0 = 175
    rh = min(120, (H - y0 - 330) // len(rows))
    for i, e in enumerate(rows):
        y = y0 + i * rh
        special = e.get("kind")
        if i % 2 == 0:
            d.rectangle([M - 20, y, W - M + 20, y + rh - 6], fill=(20, 20, 24))
        day, wd = _day(e["date"])
        cy = y + (rh - 6) / 2
        d.text((M, cy - 18), day, font=font("display", 44), fill=accent if not special else GREY, anchor="lm")
        d.text((M, cy + 24), wd, font=font("cond", 26), fill=GREY, anchor="lm")
        d.text((M + 230, y + 12), e["team"].upper(), font=font("cond", 44), fill=WHITE if not special else accent)
        sub = "  ·  ".join(x for x in (e["what"], e["place"]) if x)
        d.text((M + 230, y + 62), sub, font=font("body_med", 26), fill=GREY)
    if cal.get("tba"):
        d.text((M, H - 300), "STILL TO ANNOUNCE", font=font("cond", 36), fill=accent)
        txt, y = "", H - 250
        for t in cal["tba"]:
            nxt = (txt + "  ·  " if txt else "") + t.upper()
            if d.textlength(nxt, font=font("cond", 34)) > W - 2 * M:
                d.text((M, y), txt, font=font("cond", 34), fill=WHITE)
                y += 46
                txt = t.upper()
            else:
                txt = nxt
        d.text((M, y), txt, font=font("cond", 34), fill=WHITE)
    footer(img, accent, last=True)
    return img


def post(name, out_dir):
    cal = load(name)
    accent = config.SERIES_STYLE[cal["series"]]["accent"]
    imgs = [_cover(cal, accent, 2), _list(cal, accent, 1, 2)]
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for i, im in enumerate(imgs):
        p = out_dir / f"launches_{name}_{i + 1}.jpg"
        im.save(p, quality=93)
        files.append(p)
    teams = [e for e in cal["events"] if not e.get("kind")]
    lines = "\n".join(f"🏍️ {_day(e['date'])[0].title()} – {e['team']}" + (f" ({e['place']})" if e["place"] else "")
                      for e in teams)
    tests = [e for e in cal["events"] if e.get("kind") == "test"]
    launch = next((e for e in cal["events"] if e.get("kind") == "series"), None)
    caption = (
        f"The {cal['season']} MotoGP launch season is coming 🗓️ New 850cc bikes, new colours, new era.\n\n"
        f"{lines}\n\n"
        + ("🧪 Tests: " + ", ".join(f"{e['team'].title().replace(' Test', '')} {e['what']}" for e in tests) + "\n" if tests else "")
        + (f"🎉 Season launch: {_day(launch['date'])[0].title()}, {launch['place']}\n\n" if launch else "\n")
        + ("Still to announce: " + ", ".join(cal["tba"]) + ". We'll update this as teams confirm.\n\n" if cal.get("tba") else "")
        + "Which launch are you waiting for the most? 👇\n\n"
        f"🇷🇴 Calendarul prezentărilor MotoGP {cal['season']}: prima este {teams[0]['team']} "
        f"pe {dt.date.fromisoformat(teams[0]['date']).day} ianuarie.\n\n"
        "Sources: " + ", ".join(sorted({e["src"] for e in cal["events"]})) + "\n\n"
        "#MotoGP #MotoGP2027 #MotoGPLaunch #Ducati #Aprilia #motorsport"
    )
    return files, caption

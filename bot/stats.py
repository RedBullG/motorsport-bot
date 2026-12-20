"""Postări „utile” cu date oficiale F1 (clasamente), din API-ul gratuit Jolpica (succesorul Ergast).

Datele vin direct din API, nu din AI, ca cifrele să fie exacte.
"""
import datetime as dt

import requests
from PIL import Image, ImageDraw

from . import config, render
from .render import W, H, M, WHITE, BG_DARK, font, text_w, slant, slant_label, top_bar, footer

API = "https://api.jolpi.ca/ergast/f1"
GREY = (150, 150, 158)


def _get(path):
    r = requests.get(f"{API}/{path}", timeout=30, headers={"User-Agent": "motorsport-bot"})
    r.raise_for_status()
    return r.json()["MRData"]


def standings(season=None):
    """Clasamentul piloților și constructorilor; fără sezon, cel mai recent sezon cu curse."""
    year = season or dt.date.today().year
    for y in ([year] if season else [year, year - 1]):
        d = _get(f"{y}/driverStandings.json")["StandingsTable"]["StandingsLists"]
        if d:
            c = _get(f"{y}/constructorStandings.json")["StandingsTable"]["StandingsLists"]
            races = int(_get(f"{y}.json")["total"])
            return {"season": int(d[0]["season"]), "round": int(d[0]["round"]), "races": races,
                    "drivers": d[0]["DriverStandings"], "constructors": c[0]["ConstructorStandings"] if c else []}
    raise RuntimeError("Jolpica nu are clasamente pentru sezonul cerut")


def team_color(name):
    n = name.lower()
    if n.startswith("rb ") or "racing bulls" in n or "visa" in n:
        return config.TEAM_COLORS.get("racing bulls", GREY)
    for k, c in config.TEAM_COLORS.items():
        if k in n:
            return c
    return GREY


def _base(accent):
    img = Image.new("RGB", (W, H), BG_DARK)
    d = ImageDraw.Draw(img)
    for x in range(-H, W, 46):
        d.line([(x, H), (x + H * 0.6, 0)], fill=(16, 16, 19), width=2)
    return img


def _cover(st, accent, total):
    img = _base(accent)
    d = ImageDraw.Draw(img)
    top_bar(img, 0, total, "FORMULA 1", "STANDINGS", accent)
    final = st["round"] >= st["races"]
    champ = st["drivers"][0]
    second = st["drivers"][1]
    name = f"{champ['Driver']['givenName']} {champ['Driver']['familyName']}"
    d.text((M - 6, 250), str(st["season"]), font=font("display", 300), fill=accent)
    d.text((M, 600), "FINAL STANDINGS" if final else f"STANDINGS AFTER ROUND {st['round']}",
           font=font("display", 96), fill=WHITE)
    y = 760
    slant_label(img, M, y, "CHAMPION" if final else "LEADER", font("cond", 44), accent, h=66)
    d.text((M, y + 100), name.upper(), font=font("display", 110), fill=WHITE)
    team = champ["Constructors"][-1]["name"]
    d.text((M, y + 250), f"{team.upper()}  ·  {champ['points']} PTS  ·  {champ['wins']} WINS",
           font=font("cond", 50), fill=(225, 225, 230))
    gap = float(champ["points"]) - float(second["points"])
    facts = f"{st['round']} ROUNDS  ·  {gap:g} PTS AHEAD OF {second['Driver']['familyName'].upper()}"
    d.text((M, y + 330), facts, font=font("cond", 44), fill=accent)
    footer(img, accent)
    return img


def _table(rows, title, accent, idx, total, subtitle):
    """rows: (poz, nume_mare, nume_mic, echipă, culoare, puncte, victorii)"""
    img = _base(accent)
    d = ImageDraw.Draw(img)
    top_bar(img, idx, total, "FORMULA 1", "", accent)
    d.text((M, 150), title, font=font("display", 84), fill=WHITE)
    d.text((M, 262), subtitle, font=font("cond", 38), fill=accent)
    d.text((W - M, 262), "PTS", font=font("cond", 38), fill=GREY, anchor="ra")
    y, rh = 330, 88
    for i, (pos, big, small, team, col, pts, wins) in enumerate(rows):
        if i % 2 == 0:
            d.rectangle([M - 20, y - 6, W - M + 20, y + rh - 14], fill=(20, 20, 24))
        d.text((M, y + rh / 2 - 10), f"{pos:>2}", font=font("display", 52), fill=accent if pos == 1 else WHITE,
               anchor="lm")
        slant(img, M + 92, y + 8, 12, rh - 34, col)
        x = M + 130
        d.text((x, y + 4), big.upper(), font=font("cond", 46), fill=WHITE)
        sub = f"{small}  ·  {team}" if small else team
        if wins:
            sub += f"  ·  {wins} {'WIN' if wins == 1 else 'WINS'}"
        d.text((x, y + 50), sub, font=font("body_med", 26), fill=(190, 190, 196))
        d.text((W - M, y + rh / 2 - 10), f"{float(pts):g}", font=font("display", 52), fill=WHITE, anchor="rm")
        y += rh
    d.text((M, H - 112), "Data: Jolpica F1 API", font=font("body_med", 24), fill=(120, 120, 128))
    footer(img, accent)
    return img


def standings_post(out_dir, season=None):
    st = standings(season)
    accent = config.SERIES_STYLE["F1"]["accent"] if "accent" in config.SERIES_STYLE["F1"] else (225, 6, 0)
    total = 3
    drows = [(int(r["position"]), r["Driver"]["familyName"], r["Driver"]["givenName"],
              r["Constructors"][-1]["name"], team_color(r["Constructors"][-1]["name"]), r["points"],
              int(r["wins"])) for r in st["drivers"][:10]]
    crows = [(int(r["position"]), r["Constructor"]["name"], "", r["Constructor"]["nationality"],
              team_color(r["Constructor"]["name"]), r["points"], int(r["wins"])) for r in st["constructors"][:10]]
    final = st["round"] >= st["races"]
    sub = f"{st['season']} · {'FINAL' if final else 'AFTER ROUND ' + str(st['round'])}"
    imgs = [_cover(st, accent, total),
            _table(drows, "DRIVERS", accent, 1, total, sub + " · TOP 10"),
            _table(crows, "CONSTRUCTORS", accent, 2, total, sub)]
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for i, im in enumerate(imgs):
        p = out_dir / f"standings_{i + 1}.jpg"
        im.save(p, quality=93)
        files.append(p)
    c0, c1 = st["drivers"][0], st["drivers"][1]
    k0 = st["constructors"][0] if st["constructors"] else None
    cname = f"{c0['Driver']['givenName']} {c0['Driver']['familyName']}"
    caption = (
        f"The {st['season']} Formula 1 standings{' are final' if final else ''} 🏁\n\n"
        f"{cname} {'takes the title' if final else 'leads'} with {c0['points']} points and {c0['wins']} wins, "
        f"{float(c0['points']) - float(c1['points']):g} ahead of {c1['Driver']['givenName']} "
        f"{c1['Driver']['familyName']}."
        + (f" {k0['Constructor']['name']} top the constructors' table with {k0['points']} points." if k0 else "")
        + "\n\nSave this post for the full top 10 👆\n\n"
        f"🇷🇴 Clasamentul Formula 1 {st['season']}: {cname} "
        f"{'este campion' if final else 'conduce'} cu {c0['points']} de puncte și {c0['wins']} victorii."
        + (f" La constructori, pe primul loc: {k0['Constructor']['name']} ({k0['points']} de puncte)." if k0 else "")
        + "\n\nData: Jolpica F1 API\n\n#F1 #Formula1 #F1Standings #motorsport"
    )
    return files, caption

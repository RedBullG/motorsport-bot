"""Grila de piloți 2027 (F1 / MotoGP): cine pe ce mașină/motocicletă merge. Date verificate manual."""
import json
import re

import numpy as np
from PIL import Image, ImageDraw

from . import config, storage
from .render import W, H, M, WHITE, font, slant_label, top_bar, footer, text_w


def load(conn=None):
    """Grila din fișier, sau ultima versiune actualizată din știri (salvată în baza de date)."""
    if conn is not None:
        saved = storage.kv_get(conn, "lineup_data")
        if saved:
            return json.loads(saved)
    return json.load(open(config.ROOT / "data" / "lineups_2027.json"))


LINEUP_RE = re.compile(r"\b(sign|signs|signed|signing|replac\w*|joins?|joining|confirm\w*|retire\w*|seat|line-?up|"
                       r"deal|contract|promot\w*|axed|dropped|sacked|replacement|grid)\b", re.I)

SCHEMA = {"type": "object", "properties": {
    "found": {"type": "boolean"},
    "series": {"type": "string", "enum": ["F1", "MOTOGP", "OTHER"]},
    "team": {"type": "string"},
    "rider_in": {"type": "string"},
    "rider_out": {"type": "string"}},
    "required": ["found", "series", "team", "rider_in", "rider_out"]}


def _same(a, b):
    a, b = a.lower().strip(), b.lower().strip()
    return bool(a) and bool(b) and (a == b or a.split()[-1] == b.split()[-1])


def check_story(conn, story):
    """Dacă știrea anunță OFICIAL un pilot nou la o echipă pentru 2027, actualizează grila.
    Întoarce (series, team, rider_in, rider_out) sau None."""
    from . import writer
    title = story.main.title
    if not LINEUP_RE.search(title):
        return None
    key = f"lineupchk:{story.main.link}"
    if storage.kv_get(conn, key):
        return None
    storage.kv_set(conn, key, 1)
    data = load(conn)
    teams = {s: {t["team"]: t["riders"] for t in data[s]} for s in ("F1", "MOTOGP")}
    user = (f"Story title: {title}\nSummary: {story.main.summary[:1200]}\n\nCurrent 2027 F1 line-ups: {teams['F1']}\n"
            f"Current 2027 MotoGP line-ups: {teams['MOTOGP']}\n\n"
            "Does this story report that a team has OFFICIALLY CONFIRMED (team announcement, signed deal) a NEW "
            "race driver/rider for the 2027 season who is not already listed with that team? Rumours, talks, "
            "'linked', 'expected', test/reserve roles and one-off stand-ins are found=false. Use the exact team "
            "name from the lists. rider_in = full name of the confirmed driver/rider; rider_out = the listed "
            "driver/rider they replace at that team (exact name from the list), or 'TBA' if they fill the TBA "
            "seat, or '' if unclear.")
    try:
        res = writer.structured("You extract facts precisely. Never guess.", user, SCHEMA, "lineup", heavy=False,
                                max_tokens=400)
    except Exception:
        return None
    if not res or not res.get("found") or res.get("series") not in ("F1", "MOTOGP"):
        return None
    series, team = res["series"], res.get("team", "")
    rin, rout = res.get("rider_in", "").strip(), res.get("rider_out", "").strip()
    if team not in teams[series] or not rin:
        return None
    riders = teams[series][team]
    if any(_same(r, rin) for r in riders):
        return None                                   # deja în grilă
    slot = next((i for i, r in enumerate(riders) if rout and _same(r, rout)), None)
    if slot is None and "TBA" in riders:
        slot = riders.index("TBA")
    if slot is None:
        return None                                   # nu e clar pe cine înlocuiește: nu ghicim
    out_name = riders[slot]
    for t in data[series]:                            # pilotul pleacă de la vechea echipă → locul ei devine TBA
        for i, r in enumerate(t["riders"]):
            if _same(r, rin):
                t["riders"][i] = "TBA"
        t["new"] = [n for n in t.get("new", []) if not _same(n, rin)]
    t = next(t for t in data[series] if t["team"] == team)
    t["riders"][slot] = rin
    t.setdefault("new", []).append(rin)
    data["_updated"] = f"{series}: {rin} → {team}"
    storage.kv_set(conn, "lineup_data", json.dumps(data, ensure_ascii=False))
    return series, team, rin, out_name


def _split(name):
    if name == "TBA":
        return "", "TBA"
    parts = name.split(" ", 1)
    return (parts[0], parts[1]) if len(parts) == 2 else ("", name)


def lineup_image(series, data, changed_team=None):
    accent = config.SERIES_STYLE[series]["accent"]
    teams = data[series]
    img = Image.new("RGB", (W, H), (10, 10, 12))
    a = np.asarray(img).astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    a += np.exp(-(((xx - W * 0.5) / 700) ** 2 + ((yy - 120) / 380) ** 2))[..., None] * np.array(accent) * 0.35
    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    top_bar(img, 0, 1, config.SERIES_STYLE[series]["label"], "2027 GRID", accent)
    d.text((W // 2, 160), "THE 2027 GRID", font=font("display", 92), fill=WHITE, anchor="mt")
    n_new = sum(len(t.get("new", [])) for t in teams)
    sub = f"{len(teams)} TEAMS · {sum(1 for t in teams for r in t['riders'] if r != 'TBA')} {'RIDERS' if series == 'MOTOGP' else 'DRIVERS'}"
    if n_new:
        sub += f" · {n_new} ON THE MOVE"
    d.text((W // 2, 272), sub, font=font("cond", 38), fill=accent, anchor="mt")
    cols, gap = 2, 14
    tw = (W - 2 * M - gap) // cols
    rows = (len(teams) + 1) // 2
    th = min(150, (H - 150 - 330) // rows - gap)
    for i, t in enumerate(teams):
        r, c = divmod(i, cols)
        x = M + c * (tw + gap) if not (i == len(teams) - 1 and len(teams) % 2) else (W - tw) // 2
        y = 330 + r * (th + gap)
        col = tuple(t["color"])
        hot = t["team"] == changed_team
        d.rounded_rectangle([x, y, x + tw, y + th], 16, fill=tuple(int(v * (0.38 if hot else 0.22)) for v in col),
                            outline=WHITE if hot else col, width=6 if hot else 3)
        d.rectangle([x + 14, y + 14, x + 22, y + th - 14], fill=col)
        lum = 0.3 * col[0] + 0.59 * col[1] + 0.11 * col[2]
        tcol = col if lum > 110 else tuple(min(255, int(v + (255 - v) * 0.55)) for v in col)
        d.text((x + 38, y + 10), t["team"].upper(), font=font("cond", 28), fill=tcol)
        for k, name in enumerate(t["riders"]):
            first, last = _split(name)
            yy0 = y + 46 + k * 40
            fl = font("display", 33)
            d.text((x + 38, yy0), last.upper(), font=fl, fill=WHITE if name != "TBA" else (150, 150, 158))
            lw = text_w(d, last.upper(), fl)
            if first:
                d.text((x + 38 + lw + 10, yy0 + 9), first, font=font("body_med", 22), fill=(200, 200, 206))
            if name in t.get("new", []):
                d.text((x + tw - 18, yy0 + 6), "NEW", font=font("cond", 24), fill=accent, anchor="ra")
    footer(img, accent)
    return img


def lineup_post(series, out_dir, conn=None, change=None):
    """change = (team, rider_in, rider_out) când grila e trimisă pentru că s-a confirmat o mutare."""
    data = load(conn)
    img = lineup_image(series, data, change[0] if change else None)
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / f"grid_{series.lower()}_2027.jpg"
    img.save(p, quality=93)
    teams = data[series]
    label = {"F1": "Formula 1", "MOTOGP": "MotoGP"}[series]
    lines = [f"{t['team']}: {' & '.join(t['riders'])}" for t in teams]
    if change:
        team, rin, rout = change
        head = (f"🚨 OFFICIAL: {rin} joins {team} for 2027" + (f", replacing {rout}" if rout and rout != "TBA" else "") +
                f".\n\nThe updated {label} 2027 grid 🏁\n\n")
        ro = f"🇷🇴 OFICIAL: {rin} merge la {team} în 2027. Grila {label} actualizată.\n\n"
    else:
        head = f"The {label} 2027 grid 🏁 Who's racing where next season?\n\n"
        ro = (f"🇷🇴 Grila {label} 2027: cine pe ce {'motocicletă' if series == 'MOTOGP' else 'mașină'} "
              "concurează în sezonul viitor.\n\n")
    caption = (
        head + "\n".join(lines) +
        "\n\nSave it for the new season 📌 Which line-up is the strongest? 👇\n\n" +
        ro + ("#F1 #Formula1 #F12027 #F1Grid" if series == "F1" else "#MotoGP #MotoGP2027 #MotoGPGrid") + " #motorsport"
    )
    return [p], caption

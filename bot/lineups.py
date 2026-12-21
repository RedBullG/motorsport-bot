"""Grila de piloți 2027 (F1 / MotoGP): cine pe ce mașină/motocicletă merge. Date verificate manual."""
import json

import numpy as np
from PIL import Image, ImageDraw

from . import config
from .render import W, H, M, WHITE, font, slant_label, top_bar, footer, text_w


def load():
    return json.load(open(config.ROOT / "data" / "lineups_2027.json"))


def _split(name):
    if name == "TBA":
        return "", "TBA"
    parts = name.split(" ", 1)
    return (parts[0], parts[1]) if len(parts) == 2 else ("", name)


def lineup_image(series, data):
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
        d.rounded_rectangle([x, y, x + tw, y + th], 16, fill=tuple(int(v * 0.22) for v in col), outline=col, width=3)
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


def lineup_post(series, out_dir):
    data = load()
    img = lineup_image(series, data)
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / f"grid_{series.lower()}_2027.jpg"
    img.save(p, quality=93)
    teams = data[series]
    label = {"F1": "Formula 1", "MOTOGP": "MotoGP"}[series]
    lines = [f"{t['team']}: {' & '.join(t['riders'])}" for t in teams]
    caption = (
        f"The {label} 2027 grid 🏁 Who's racing where next season?\n\n" + "\n".join(lines) +
        "\n\nSave it for the new season 📌 Which line-up is the strongest? 👇\n\n"
        f"🇷🇴 Grila {label} 2027: cine pe ce {'motocicletă' if series == 'MOTOGP' else 'mașină'} concurează în sezonul viitor.\n\n"
        + ("#F1 #Formula1 #F12027 #F1Grid" if series == "F1" else "#MotoGP #MotoGP2027 #MotoGPGrid") + " #motorsport"
    )
    return [p], caption

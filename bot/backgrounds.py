"""Fundaluri pentru slide-uri, din patru surse:
  - "commons":   poză reală cu licență liberă din Wikimedia Commons (gratuit, cu credit)
  - "ai":        imagine generată cu AI (OpenAI, plătit, opțional)
  - "local":     o poză din folderul fundal/ (numită după campionat: F1_*.jpg, WRC_*.jpg ...)
  - "generated": grafică abstractă de curse generată din cod (gratuită, mereu disponibilă)
"""
import base64
import html
import io
import math
import random
import re

import requests

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import config

W, H = config.W, config.H

# Fișierele vechi din fundal/ au alte nume; le mapăm pe campionat
LOCAL_ALIASES = {"FIA": "F1", "FIM": "MOTOGP", "GENERIC": "F1"}


def fit_cover(img, size=(W, H), focus_y=0.5):
    """Redimensionează și decupează imaginea ca să umple exact formatul."""
    img = img.convert("RGB")
    tw, th = size
    scale = max(tw / img.width, th / img.height)
    nw, nh = math.ceil(img.width * scale), math.ceil(img.height * scale)
    img = img.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - tw) // 2
    top = int((nh - th) * focus_y)
    return img.crop((left, top, left + tw, top + th))


# ------------------------------------------------------------------ AI
def ai_background(prompt):
    if not config.OPENAI_API_KEY:
        raise RuntimeError("fără OPENAI_API_KEY")
    from openai import OpenAI
    full = (f"Cinematic professional motorsport photograph, vertical composition. {prompt}. "
            "Generic unbranded vehicles, no real team liveries, no sponsor logos, no text, "
            "no numbers, no people's faces. Dramatic lighting, motion, shallow depth of field, "
            "rich contrast. Keep the top quarter and bottom third visually calm (for text overlay).")
    res = OpenAI(api_key=config.OPENAI_API_KEY).images.generate(
        model=config.IMAGE_MODEL, prompt=full, size="1024x1536",
        quality=config.IMAGE_QUALITY, n=1,
    )
    img = Image.open(io.BytesIO(base64.b64decode(res.data[0].b64_json))).convert("RGB")
    out = fit_cover(img)
    out.info["raw"] = img
    return out


# ------------------------------------------------------------------ Wikimedia Commons
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
COMMONS_UA = {"User-Agent": "MotorsportNewsBot/1.0 (https://github.com; Instagram @motorsport_news_intl)"}
FREE_LICENSE = re.compile(r"(?i)^(cc0|public domain|pd|cc by(-sa)? [0-9.]+|cc by(-sa)?)")


def _strip_html(t):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", t or ""))).strip()


BAD_WORDS = re.compile(r"(?i)\b(logo|map|diagram|museum|building|headquarters|factory|poster|stamp|"
                       r"trophy|plaque|sign|ticket|model kit|toy|lego|scale model|drawing|chart|flag of)\b")
STOP_Q = {"the", "and", "car", "race", "racing", "with", "for", "of", "in"}


def _tokens(text):
    return {w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(w) > 2 and w not in STOP_Q}


def _score(query, title, meta):
    q = _tokens(query)
    if not q:
        return 0.0
    hay = " ".join([title or "",
                    _strip_html((meta.get("Categories") or {}).get("value")),
                    _strip_html((meta.get("ImageDescription") or {}).get("value"))[:400]])
    if BAD_WORDS.search(hay):
        return -1.0
    score = len(q & _tokens(hay)) / len(q)
    years = [int(y) for y in re.findall(r"\b(20[0-3][0-9])\b", hay)]
    if years and max(years) >= 2023:
        score += 0.25                 # poze recente = mașini/livrări actuale
    return score


def commons_background(query, used=(), min_score=0.6):
    """Caută o poză relevantă cu licență liberă. Întoarce (imagine, credit, titlu_fisier)."""
    params = {
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": f"{query} filetype:bitmap", "gsrnamespace": 6, "gsrlimit": 40,
        "prop": "imageinfo", "iiprop": "url|size|extmetadata|mime", "iiurlwidth": 1600,
    }
    r = requests.get(COMMONS_API, params=params, headers=COMMONS_UA, timeout=20)
    r.raise_for_status()
    candidates = []
    for p in (r.json().get("query") or {}).get("pages", {}).values():
        info = (p.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata") or {}
        lic = _strip_html((meta.get("LicenseShortName") or {}).get("value"))
        if not FREE_LICENSE.match(lic) or info.get("mime") not in ("image/jpeg", "image/png"):
            continue
        if info.get("width", 0) < 1200 or info.get("height", 0) < 750 or p.get("title") in used:
            continue
        sc = _score(query, p.get("title"), meta)
        if sc >= min_score:
            candidates.append((sc, p.get("index", 99), p, info, meta, lic))
    candidates.sort(key=lambda c: (-c[0], c[1]))
    for sc, _, p, info, meta, lic in candidates[:3]:
        img_r = requests.get(info.get("thumburl") or info.get("url"), headers=COMMONS_UA, timeout=30)
        if img_r.status_code != 200:
            continue
        artist = _strip_html((meta.get("Artist") or {}).get("value"))[:60] or "Unknown"
        credit = f"Photo: {artist} / Wikimedia Commons, {lic}"
        print(f"  [fundal] Wikimedia '{query}': {p.get('title')} (scor {sc:.2f})")
        raw = Image.open(io.BytesIO(img_r.content)).convert("RGB")
        out = fit_cover(raw, focus_y=0.45)
        out.info["raw"] = raw
        return out, credit, p.get("title")
    raise RuntimeError(f"nicio poză relevantă pentru '{query}'")


def unsplash_background(query, used=(), min_score=0.6):
    """Poză gratuită de pe Unsplash (licența Unsplash: folosire comercială liberă). Sare peste Unsplash+ (plătit,
    adesea Getty). Cere UNSPLASH_ACCESS_KEY. Întoarce (imagine, credit, id)."""
    key = config.UNSPLASH_ACCESS_KEY
    if not key:
        raise RuntimeError("fără UNSPLASH_ACCESS_KEY")
    r = requests.get("https://api.unsplash.com/search/photos", timeout=20,
                     headers={"Authorization": f"Client-ID {key}", "Accept-Version": "v1"},
                     params={"query": query, "per_page": 30, "content_filter": "high"})
    r.raise_for_status()
    best = []
    for ph in r.json().get("results", []):
        if ph.get("premium") or ph.get("plus") or f"unsplash:{ph.get('id')}" in used:
            continue
        if ph.get("width", 0) < 1200 or ph.get("height", 0) < 1000:
            continue
        hay = " ".join([ph.get("description") or "", ph.get("alt_description") or "",
                        " ".join(t.get("title", "") for t in ph.get("tags", []) or [])])
        sc = _score(query, hay, {})
        if sc >= min_score:
            best.append((sc, ph))
    best.sort(key=lambda x: -x[0])
    for sc, ph in best[:3]:
        img_r = requests.get(ph["urls"]["regular"].split("?")[0] + "?w=1600&q=85&fm=jpg", timeout=30)
        if img_r.status_code != 200:
            continue
        try:                                                  # cerință API Unsplash: anunțăm descărcarea
            requests.get(ph["links"]["download_location"], timeout=10,
                         headers={"Authorization": f"Client-ID {key}"})
        except Exception:
            pass
        name = (ph.get("user") or {}).get("name") or "Unknown"
        print(f"  [fundal] Unsplash '{query}': {ph.get('id')} de {name} (scor {sc:.2f})")
        raw = Image.open(io.BytesIO(img_r.content)).convert("RGB")
        out = fit_cover(raw, focus_y=0.45)
        out.info["raw"] = raw
        return out, f"Photo: {name} / Unsplash", f"unsplash:{ph.get('id')}"
    raise RuntimeError(f"nicio poză Unsplash pentru '{query}'")


CATEGORY_POOLS = {       # rezervă sigură: poze reale din categorii Commons ale campionatului (fără scor de relevanță)
    "F1": ["Category:2026 Formula One season", "Category:2025 Formula One season", "Category:Formula One cars in 2025"],
    "MOTOGP": ["Category:2026 MotoGP season", "Category:2025 MotoGP season", "Category:MotoGP motorcycles"],
    "WEC": ["Category:2025 24 Hours of Le Mans", "Category:2025 FIA World Endurance Championship"],
    "WRC": ["Category:2025 World Rally Championship", "Category:Rally1 cars"],
    "DAKAR": ["Category:2025 Dakar Rally", "Category:2024 Dakar Rally"],
    "WSBK": ["Category:2025 Superbike World Championship"],
    "INDYCAR": ["Category:2025 IndyCar Series"],
    "NASCAR": ["Category:2025 NASCAR Cup Series"],
    "FORMULA E": ["Category:2025–26 Formula E World Championship", "Category:2024–25 Formula E World Championship"],
    "OTHER": ["Category:Motorsport in 2025"],
}


def commons_category_background(series, used=(), seed=None):
    """Ultima rezervă reală: o poză aleatoare dintr-o categorie Commons a campionatului."""
    rnd = random.Random(seed)
    cats = CATEGORY_POOLS.get(series) or CATEGORY_POOLS["OTHER"]
    for allow_used in (False, True):
        for cat in cats:
            try:
                r = requests.get(COMMONS_API, headers=COMMONS_UA, timeout=20, params={
                    "action": "query", "format": "json", "generator": "categorymembers", "gcmtitle": cat,
                    "gcmtype": "file", "gcmlimit": 80, "prop": "imageinfo",
                    "iiprop": "url|size|extmetadata|mime", "iiurlwidth": 1600})
                r.raise_for_status()
            except Exception as e:
                print(f"  [fundal] categorie {cat}: {e}")
                continue
            pool = []
            for p in (r.json().get("query") or {}).get("pages", {}).values():
                info = (p.get("imageinfo") or [{}])[0]
                meta = info.get("extmetadata") or {}
                lic = _strip_html((meta.get("LicenseShortName") or {}).get("value"))
                t = (p.get("title") or "").lower()
                if not FREE_LICENSE.match(lic) or info.get("mime") != "image/jpeg":
                    continue
                if info.get("width", 0) < 1400 or info.get("height", 0) < 800:
                    continue
                if (p.get("title") in used and not allow_used) or any(w in t for w in ("logo", "map", "ticket", "poster")):
                    continue
                pool.append((p, info, meta, lic))
            rnd.shuffle(pool)
            for p, info, meta, lic in pool[:3]:
                img_r = requests.get(info.get("thumburl") or info.get("url"), headers=COMMONS_UA, timeout=30)
                if img_r.status_code != 200:
                    continue
                artist = _strip_html((meta.get("Artist") or {}).get("value"))[:60] or "Unknown"
                print(f"  [fundal] Wikimedia (categorie {cat}): {p.get('title')}")
                raw = Image.open(io.BytesIO(img_r.content)).convert("RGB")
                out = fit_cover(raw, focus_y=0.45)
                out.info["raw"] = raw
                return out, f"Photo: {artist} / Wikimedia Commons, {lic}", p.get("title")
    raise RuntimeError(f"nicio poză în categoriile {series}")


# ------------------------------------------------------------------ local
def local_background(series):
    files = [p for p in config.LOCAL_BG_DIR.glob("*") if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")]
    def series_of(p):
        key = p.stem.upper().replace(" ", "_").split("_")[0]
        key = LOCAL_ALIASES.get(key, key)
        if "F1" in p.stem.upper():
            key = "F1"
        return key
    matching = [p for p in files if series_of(p) == series]
    if not matching:
        raise RuntimeError(f"nicio poză locală pentru {series}")
    raw = Image.open(random.choice(matching)).convert("RGB")
    out = fit_cover(raw)
    out.info["raw"] = raw
    return out


# ------------------------------------------------------------------ generat din cod
GEN_STYLES = ["speed", "circuit", "split", "hex", "grid", "contour"]
GENERIC_QUERIES = {        # rezervă: mașini, motociclete, circuite și curse (fără persoane anume)
    "F1": ["Formula One car 2024 race", "Formula One Grand Prix grid", "Formula One car 2025",
           "Formula One pit stop", "Formula One race start"],
    "MOTOGP": ["MotoGP 2024 race", "MotoGP motorcycle racing", "MotoGP 2025 motorcycle", "MotoGP grid"],
    "WEC": ["24 Hours of Le Mans 2024", "Le Mans Hypercar", "FIA World Endurance Championship car"],
    "WRC": ["World Rally Championship 2024 rally car", "Rally Finland", "Rally1 car", "WRC rally stage"],
    "DAKAR": ["Dakar Rally dunes", "Dakar Rally motorcycle", "Dakar Rally truck", "Dakar Rally car"],
    "WSBK": ["Superbike World Championship race", "WorldSBK motorcycle"],
    "INDYCAR": ["IndyCar Series race", "IndyCar car oval"],
    "NASCAR": ["NASCAR Cup Series race", "NASCAR stock car"],
    "FORMULA E": ["Formula E race", "Formula E car"],
    "GT": ["GT3 race car", "GT World Challenge"],
    "OTHER": ["motor racing circuit", "race car on track", "motorsport race start"],
}


def generated_background(series, accent=None, seed=None, size=None, style=None):
    """Fundal desenat din cod, în unul din mai multe stiluri (rotite ca să nu se repete)."""
    rnd = random.Random(seed)
    style = style or rnd.choice(GEN_STYLES)
    fn = {"speed": _gen_speed, "circuit": _gen_circuit, "split": _gen_split, "hex": _gen_hex,
          "grid": _gen_grid, "contour": _gen_contour}.get(style, _gen_speed)
    try:
        img = fn(series, accent, seed, size)
    except Exception as e:
        print(f"  [fundal] stil {style} nereușit ({e}), folosesc speed")
        img = _gen_speed(series, accent, seed, size)
    img.info["style"] = style
    return img


def _base(series, accent, seed, size, glow_k=0.35):
    W, H = size or (config.W, config.H)
    rnd = random.Random(seed)
    st = config.SERIES_STYLE.get(series, config.SERIES_STYLE["OTHER"])
    acc = np.array(accent or st["accent"], dtype=np.float32)
    dark = np.array(st["dark"], dtype=np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    t = (yy / H) * 0.8 + (xx / W) * 0.2
    base = dark[None, None, :] * (0.5 + 0.8 * t[..., None])
    cx, cy = rnd.uniform(0.15, 0.85) * W, rnd.uniform(0.1, 0.5) * H
    glow = np.exp(-(((xx - cx) / (W * 0.6)) ** 2 + ((yy - cy) / (H * 0.5)) ** 2))
    base += acc[None, None, :] * glow[..., None] * glow_k
    return W, H, rnd, acc, base, xx, yy


def _finish(arr, rnd, xx, yy):
    noise = np.random.default_rng(rnd.randint(0, 10**6)).normal(0, 6, arr.shape[:2] + (1,)).astype(np.float32)
    return Image.fromarray(np.clip(arr + noise, 0, 255).astype(np.uint8))


def _gen_circuit(series, accent, seed, size):
    """Trasee de circuite reale, mari și discrete, ca o hartă în fundal."""
    import json as _json
    W, H, rnd, acc, base, xx, yy = _base(series, accent, seed, size)
    img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8)).convert("RGBA")
    feats = _json.load(open(config.ROOT / "data" / "circuits.geojson"))["features"]
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for k in range(3):
        coords = rnd.choice(feats)["geometry"]["coordinates"]
        if coords and isinstance(coords[0][0], list):
            coords = coords[0]
        xs = np.array([c[0] for c in coords]); ys = -np.array([c[1] for c in coords])
        xs = (xs - xs.min()) / max(np.ptp(xs), 1e-9); ys = (ys - ys.min()) / max(np.ptp(ys), 1e-9)
        s = rnd.uniform(0.7, 1.25) * W
        ox, oy = rnd.uniform(-0.3, 0.5) * W, rnd.uniform(-0.1, 0.7) * H
        pts = [(ox + x * s, oy + y * s) for x, y in zip(xs, ys)]
        col = tuple(int(c) for c in acc) if k == 0 else (255, 255, 255)
        d.line(pts, fill=col + ((90 if k == 0 else 28),), width=(10 if k == 0 else 5), joint="curve")
    img = Image.alpha_composite(img, lay.filter(ImageFilter.GaussianBlur(5)))
    img = Image.alpha_composite(img, lay)
    return _finish(np.asarray(img.convert("RGB")).astype(np.float32), rnd, xx, yy)


def _gen_split(series, accent, seed, size):
    """Două tonuri pe diagonală, în culoarea echipei, cu dungi subțiri pe tăietură."""
    W, H, rnd, acc, base, xx, yy = _base(series, accent, seed, size, glow_k=0.2)
    ang = rnd.uniform(0.35, 0.75)
    edge = (yy - H * rnd.uniform(0.25, 0.55)) - (xx - W / 2) * math.tan(ang) * rnd.choice([-1, 1])
    side = (edge < 0)[..., None]
    arr = np.where(side, base * 0.55 + acc * 0.22, base)
    for k, off in enumerate((0, 22, 40)):
        band = (np.abs(edge - off) < (6 - k * 2))[..., None]
        arr = np.where(band, arr * 0.4 + (acc if k != 1 else np.array([235, 235, 240])) * 0.6, arr)
    return _finish(arr.astype(np.float32), rnd, xx, yy)


def _gen_hex(series, accent, seed, size):
    """Fagure de carbon, luminat dintr-o parte."""
    W, H, rnd, acc, base, xx, yy = _base(series, accent, seed, size)
    img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8)).convert("RGBA")
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    r = rnd.choice([38, 46, 56])
    hx, hy = r * 1.732, r * 1.5
    lx, ly = rnd.uniform(0, W), rnd.uniform(0, H * 0.6)
    for j in range(-1, int(H / hy) + 2):
        for i in range(-1, int(W / hx) + 2):
            cx = i * hx + (hx / 2 if j % 2 else 0); cy = j * hy
            dist = math.hypot(cx - lx, cy - ly) / max(W, H)
            a = int(max(0, 70 * (1 - dist * 1.6)))
            if a < 4:
                continue
            pts = [(cx + r * 0.92 * math.cos(math.radians(60 * k + 30)), cy + r * 0.92 * math.sin(math.radians(60 * k + 30)))
                   for k in range(6)]
            d.polygon(pts, outline=tuple(int(c) for c in acc) + (a,), width=2)
    img = Image.alpha_composite(img, lay)
    return _finish(np.asarray(img.convert("RGB")).astype(np.float32), rnd, xx, yy)


def _gen_grid(series, accent, seed, size):
    """Grila de start în perspectivă (căsuțe și linii), privită de sus."""
    W, H, rnd, acc, base, xx, yy = _base(series, accent, seed, size)
    img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8)).convert("RGBA")
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    vx, vy = W * rnd.uniform(0.3, 0.7), -H * 0.35
    for k in range(-6, 7):
        x = W / 2 + k * W * 0.22
        d.line([(vx, vy), (x, H * 1.1)], fill=(255, 255, 255, 22), width=3)
    for n in range(1, 9):
        y = vy + (H * 1.45) * (1 - 0.8 ** n)
        w = (y - vy) / (H * 1.45 - vy if H * 1.45 != vy else 1) * W * 0.9
        side = -1 if n % 2 else 1
        x0 = W / 2 + side * w * 0.18
        d.line([(x0 - w * 0.12, y), (x0 + w * 0.12, y)], fill=tuple(int(c) for c in acc) + (110,), width=6)
        d.line([(x0 - w * 0.12, y), (x0 - w * 0.12, y - w * 0.06)], fill=(255, 255, 255, 60), width=4)
        d.line([(x0 + w * 0.12, y), (x0 + w * 0.12, y - w * 0.06)], fill=(255, 255, 255, 60), width=4)
    img = Image.alpha_composite(img, lay.filter(ImageFilter.GaussianBlur(1.2)))
    return _finish(np.asarray(img.convert("RGB")).astype(np.float32), rnd, xx, yy)


def _gen_contour(series, accent, seed, size):
    """Curbe de nivel (ca o hartă de raliu) — potrivite mai ales pentru Dakar și WRC."""
    W, H, rnd, acc, base, xx, yy = _base(series, accent, seed, size)
    f = np.zeros_like(xx)
    for _ in range(5):
        cx, cy = rnd.uniform(0, W), rnd.uniform(0, H)
        s = rnd.uniform(0.25, 0.6) * max(W, H)
        f += rnd.uniform(0.5, 1.0) * np.exp(-(((xx - cx) / s) ** 2 + ((yy - cy) / s) ** 2))
    f += 0.08 * np.sin(xx / W * rnd.uniform(4, 8)) * np.cos(yy / H * rnd.uniform(3, 6))
    lev = (f * 18) % 1.0
    line = (np.abs(lev - 0.5) < 0.045).astype(np.float32)[..., None]
    major = (np.abs(((f * 18) % 5) - 2.5) < 0.12).astype(np.float32)[..., None]
    arr = base + line * acc * 0.35 + major * np.array([230, 230, 235]) * 0.12
    return _finish(arr.astype(np.float32), rnd, xx, yy)


def _gen_speed(series, accent=None, seed=None, size=None):
    W, H = size or (config.W, config.H)
    rnd = random.Random(seed)
    style = config.SERIES_STYLE.get(series, config.SERIES_STYLE["OTHER"])
    acc = np.array(accent or style["accent"], dtype=np.float32)
    dark = np.array(style["dark"], dtype=np.float32)

    # Gradient de bază (diagonal) + vignetă
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    ang = rnd.uniform(-0.6, 0.6)
    t = ((xx / W) * math.sin(ang) + (yy / H) * math.cos(ang))
    t = (t - t.min()) / (t.max() - t.min())
    base = dark[None, None, :] * (0.6 + 0.8 * t[..., None])
    cx, cy = rnd.uniform(0.2, 0.8) * W, rnd.uniform(0.15, 0.5) * H
    glow = np.exp(-(((xx - cx) / (W * 0.55)) ** 2 + ((yy - cy) / (H * 0.45)) ** 2))
    base += acc[None, None, :] * glow[..., None] * 0.35
    img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))

    # Linii de viteză
    streaks = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(streaks)
    slope = rnd.uniform(-0.45, -0.2)
    for _ in range(rnd.randint(28, 42)):
        y0 = rnd.uniform(-0.3 * H, 1.2 * H)
        x0 = rnd.uniform(-200, W * 0.6)
        length = rnd.uniform(250, 1100)
        width = rnd.choice([1, 2, 2, 3, 4, 8, 14])
        col = tuple(int(c) for c in acc) if rnd.random() < 0.55 else (255, 255, 255)
        alpha = rnd.randint(25, 120) if width < 6 else rnd.randint(20, 55)
        d.line([(x0, y0), (x0 + length, y0 + length * slope)], fill=col + (alpha,), width=width)
    streaks_blur = streaks.filter(ImageFilter.GaussianBlur(6))
    img = Image.alpha_composite(img.convert("RGBA"), streaks_blur)
    img = Image.alpha_composite(img, streaks)

    # Fragment de steag în carouri, discret
    if rnd.random() < 0.7:
        flag = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        fd = ImageDraw.Draw(flag)
        sq = 46
        ox, oy = rnd.choice([(W - 8 * sq, 0), (0, H - 7 * sq)])
        for i in range(10):
            for j in range(9):
                if (i + j) % 2 == 0:
                    fade = max(0, 1 - math.hypot(i, j) / 9)
                    fd.rectangle([ox + i * sq, oy + j * sq, ox + (i + 1) * sq, oy + (j + 1) * sq],
                                 fill=(255, 255, 255, int(28 * fade)))
        img = Image.alpha_composite(img, flag)

    # Textură fină de carbon + zgomot
    noise = np.random.default_rng(rnd.randint(0, 10**6)).normal(0, 7, (H, W, 1)).astype(np.float32)
    arr = np.asarray(img.convert("RGB")).astype(np.float32)
    carbon = ((((xx // 6) + (yy // 6)) % 2) * 6 - 3)[..., None]
    arr = np.clip(arr + noise + carbon, 0, 255).astype(np.uint8)
    return Image.fromarray(arr)


# ------------------------------------------------------------------ alegere
def pick_background(series, accent, content, seed=None, used_commons=()):
    """Întoarce (imagine, tip, credit, id_sursa). Încearcă tipul ales aleator după ponderi,
    apoi trece la celelalte dacă eșuează."""
    weights = {k: v for k, v in config.BG_WEIGHTS.items() if v > 0}
    rnd = random.Random(seed)
    order, pool = [], dict(weights)
    while pool:
        k = rnd.choices(list(pool), weights=list(pool.values()))[0]
        order.append(k)
        pool.pop(k)
    if "generated" not in order:
        order.append("generated")
    style = content.get("_bg_style")
    for kind in order:
        try:
            if kind == "ai":
                return ai_background(content.get("image_prompt", "")), "ai", "", ""
            if kind == "commons":
                queries = list(content.get("image_queries") or [])
                if content.get("image_query"):
                    queries.append(content["image_query"])
                names = []                     # „Diogo Moreira Honda” -> întâi doar „Diogo Moreira” (poza omului)
                for q in queries[:2]:
                    w = q.split()
                    if len(w) >= 3 and w[0][:1].isupper() and w[1][:1].isupper():
                        names.append(" ".join(w[:2]))
                queries = list(dict.fromkeys(queries[:1] + names + queries[1:]))
                queries += GENERIC_QUERIES.get(series, GENERIC_QUERIES["OTHER"])     # dacă subiectul exact nu are poze, una a campionatului
                last = None
                generic = set(GENERIC_QUERIES.get(series, GENERIC_QUERIES["OTHER"]))
                unsplash_ok = bool(config.UNSPLASH_ACCESS_KEY)
                for q in queries[:9]:          # Commons și Unsplash pe picior de egalitate, căutare cu căutare
                    ms = 0.5 if q in generic else 0.6
                    srcs = [("commons", commons_background), ("unsplash", unsplash_background)]
                    if q in generic:
                        rnd.shuffle(srcs)      # la pozele generale alternăm sursele, ca să nu fie mereu aceeași
                    for name, fn in srcs:
                        if name == "unsplash" and not unsplash_ok:
                            continue
                        try:
                            img, credit, title = fn(q, used_commons, min_score=ms)
                            return img, "commons", credit, title
                        except Exception as e:
                            last = e
                            print(f"  [fundal] {name} '{q}': {e}")
                for q in GENERIC_QUERIES.get(series, GENERIC_QUERIES["OTHER"]):      # a doua trecere, mai îngăduitoare
                    try:
                        img, credit, title = commons_background(q, used_commons, min_score=0.3)
                        return img, "commons", credit, title
                    except Exception as e:
                        last = e
                try:
                    img, credit, title = commons_category_background(series, used_commons, seed)
                    return img, "commons", credit, title
                except Exception as e:
                    last = e
                try:
                    return local_background(series), "local", "", ""
                except Exception:
                    pass
                raise RuntimeError(last or "fără căutări de imagine")
            if kind == "local":
                return local_background(series), "local", "", ""
            g = generated_background(series, accent, seed, style=style)
            g.info["raw"] = generated_background(series, accent, seed, size=(1350, 2400), style=g.info["style"])
            return g, "generated", "", f"gen:{g.info['style']}"
        except Exception as e:
            print(f"  [fundal] {kind} indisponibil: {e}")
    return generated_background(series, accent, seed), "generated", "", ""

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
def generated_background(series, accent=None, seed=None, size=None):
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
    for kind in order:
        try:
            if kind == "ai":
                return ai_background(content.get("image_prompt", "")), "ai", "", ""
            if kind == "commons":
                queries = list(content.get("image_queries") or [])
                if content.get("image_query"):
                    queries.append(content["image_query"])
                last = None
                for q in queries[:4]:
                    try:
                        img, credit, title = commons_background(q, used_commons)
                        return img, "commons", credit, title
                    except Exception as e:
                        last = e
                raise RuntimeError(last or "fără căutări de imagine")
            if kind == "local":
                return local_background(series), "local", "", ""
            g = generated_background(series, accent, seed)
            g.info["raw"] = generated_background(series, accent, seed, size=(1350, 2400))
            return g, "generated", "", ""
        except Exception as e:
            print(f"  [fundal] {kind} indisponibil: {e}")
    return generated_background(series, accent, seed), "generated", "", ""

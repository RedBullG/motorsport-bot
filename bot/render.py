"""Designul caruselului (1080x1350): sportiv dar curat.

Elemente-cheie: forme oblice (stil grafică TV), tipografie mare condensată,
un singur accent de culoare (campionat / echipă), mult spațiu liber.
"""
import re

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from . import config

W, H = config.W, config.H
M = 72            # margine laterală
SKEW = 0.32       # înclinarea formelor oblice
BG_DARK = (11, 11, 13)
WHITE = (255, 255, 255)

_fonts = {}


def font(name, size):
    key = (name, size)
    if key not in _fonts:
        files = {
            "display": "Anton-Regular.ttf",
            "cond": "BarlowCondensed-ExtraBold.ttf",
            "body": "Barlow-SemiBold.ttf",
            "body_med": "Barlow-Medium.ttf",
            "bold": "Barlow-Bold.ttf",
        }
        _fonts[key] = ImageFont.truetype(str(config.FONTS_DIR / files[name]), size)
    return _fonts[key]


# ================================================================ utilitare text
def text_w(draw, text, f):
    return draw.textlength(text, font=f)


def wrap(draw, text, f, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = f"{cur} {w}".strip()
        if text_w(draw, test, f) <= max_w or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def fit_text(draw, text, name, max_w, max_h, start, minimum, line_gap=1.0, max_lines=99):
    """Cea mai mare mărime de font la care textul încape în cutie."""
    size = start
    while size >= minimum:
        f = font(name, size)
        lines = wrap(draw, text, f, max_w)
        lh = int(size * line_gap)
        fits_w = all(text_w(draw, ln, f) <= max_w for ln in lines)   # un cuvânt lung nu are voie să iasă din cadru
        if len(lines) * lh <= max_h and len(lines) <= max_lines and fits_w:
            return f, lines, lh
        size -= 4
    # Nici la mărimea minimă nu încape (de ex. un nume foarte lung): micșorăm până intră în lățime.
    size = minimum
    while size > 20:
        f = font(name, size)
        lines = wrap(draw, text, f, max_w)
        if all(text_w(draw, ln, f) <= max_w for ln in lines):
            break
        size -= 4
    return f, lines, int(size * line_gap)


def vmetrics(f, n, lh):
    """(offset sus, înălțime vizibilă) pentru un bloc de n rânduri."""
    top = f.getbbox("H")[1]
    bottom = (n - 1) * lh + f.getbbox("Hgj")[3]
    return top, bottom - top


def norm(word):
    return re.sub(r"[^\w]", "", word).upper()


def draw_rich_lines(draw, lines, f, x, y, lh, highlight, accent, color=WHITE):
    hl = {norm(w) for h in highlight for w in str(h).split()}
    space = text_w(draw, " ", f)
    for line in lines:
        cx = x
        for word in line.split():
            draw.text((cx, y), word, font=f, fill=accent if norm(word) in hl else color)
            cx += text_w(draw, word, f) + space
        y += lh
    return y


def on_color(c):
    """Culoarea textului care se citește bine pe fundalul c (alb sau aproape negru)."""
    return (14, 14, 16) if 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2] > 150 else WHITE


# ================================================================ utilitare grafice
def gradient(size, stops, vertical=True):
    """stops = [(poz 0..1, alpha 0..255)] -> mască L."""
    w, h = size
    n = h if vertical else w
    col = Image.new("L", (1, n) if vertical else (n, 1))
    px = col.load()
    for i in range(n):
        p = i / max(1, n - 1)
        v = stops[-1][1]
        for (p0, a0), (p1, a1) in zip(stops, stops[1:]):
            if p0 <= p <= p1:
                t = (p - p0) / max(1e-6, p1 - p0)
                t = t * t * (3 - 2 * t)
                v = a0 + (a1 - a0) * t
                break
        px[(0, i) if vertical else (i, 0)] = int(v)
    return col.resize(size)


def shade(img, stops, color=(0, 0, 0)):
    return Image.composite(Image.new("RGB", img.size, color), img, gradient(img.size, stops))


def aa_polygon(img, pts, fill, ss=4):
    """Poligon cu margini netede (antialias prin supraeșantionare)."""
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    x0, y0 = int(max(0, min(xs) - 2)), int(max(0, min(ys) - 2))
    x1, y1 = int(min(img.width, max(xs) + 3)), int(min(img.height, max(ys) + 3))
    if x1 <= x0 or y1 <= y0:
        return
    mask = Image.new("L", ((x1 - x0) * ss, (y1 - y0) * ss), 0)
    ImageDraw.Draw(mask).polygon([((x - x0) * ss, (y - y0) * ss) for x, y in pts], fill=255)
    mask = mask.resize((x1 - x0, y1 - y0), Image.Resampling.LANCZOS)
    if len(fill) == 4 and fill[3] < 255:
        a = fill[3] / 255
        mask = mask.point(lambda v: int(v * a))
    img.paste(Image.new("RGB", mask.size, tuple(fill[:3])), (x0, y0), mask)


def slant(img, x, y, w, h, fill):
    """Paralelogram înclinat spre dreapta (stil grafică TV)."""
    o = h * SKEW
    aa_polygon(img, [(x + o, y), (x + w + o, y), (x + w, y + h), (x, y + h)], fill)


def slant_label(img, x, y, text, f, bg, fg=None, pad=20, h=52, outline=False):
    fg = fg or on_color(bg)
    d = ImageDraw.Draw(img)
    w = text_w(d, text, f) + pad * 2
    if outline:
        slant(img, x, y, w, h, fg)
        slant(img, x + 3, y + 3, w - 6, h - 6, bg)
    else:
        slant(img, x, y, w, h, bg)
    ImageDraw.Draw(img).text((x + pad + h * SKEW / 2, y + h / 2 + 1), text, font=f, fill=fg, anchor="lm")
    return x + w + h * SKEW


def stripes(img, x, y, color, n=3, w=16, h=70, gap=14):
    for i in range(n):
        slant(img, x + i * (w + gap), y, w, h, tuple(color) + (255 - i * 70,))


def chevrons(img, x, y, color, n=3, size=18):
    for i in range(n):
        cx = x + i * (size * 0.95)
        a = 255 - (n - 1 - i) * 80
        aa_polygon(img, [(cx, y - size), (cx + size * 0.55, y - size), (cx + size * 1.15, y),
                         (cx + size * 0.55, y + size), (cx, y + size), (cx + size * 0.6, y)],
                   tuple(color) + (a,))


# ================================================================ elemente comune
def top_bar(img, idx, total, series_label, tag, accent):
    f = font("cond", 34)
    x = slant_label(img, M, 60, series_label, f, accent)
    if tag and idx == 0:
        if tag == "BREAKING":
            slant_label(img, x + 10, 60, tag, f, WHITE, (12, 12, 12))
        else:
            slant_label(img, x + 10, 60, tag, f, (0, 0, 0), WHITE, outline=True)
    ImageDraw.Draw(img).text((W - M, 86), f"{idx + 1:02d}/{total:02d}", font=font("cond", 32),
                             fill=WHITE, anchor="rm")


def footer(img, accent, last=False):
    ImageDraw.Draw(img).text((M, H - 64), config.HANDLE, font=font("cond", 30),
                             fill=(235, 235, 235), anchor="lm")
    if not last:
        chevrons(img, W - M - 58, H - 64, accent)


def photo_header(bg, height, cut, accent):
    """Fond închis cu fotografia sus, tăiată oblic, și o dungă de accent pe tăietură."""
    img = Image.new("RGB", (W, H), BG_DARK)
    tex = ImageDraw.Draw(img)
    for x in range(-H, W, 46):                        # textură diagonală foarte discretă
        tex.line([(x, H), (x + H * 0.6, 0)], fill=(16, 16, 19), width=2)
    photo = ImageEnhance.Brightness(bg).enhance(0.62).crop((0, 120, W, 120 + height))
    photo = shade(photo, [(0, 40), (0.6, 60), (1, 150)])
    mask = Image.new("L", (W * 2, height * 2), 0)
    ImageDraw.Draw(mask).polygon([(0, 0), (W * 2, 0), (W * 2, (height - cut) * 2), (0, height * 2)], fill=255)
    mask = mask.resize((W, height), Image.Resampling.LANCZOS)
    img.paste(photo, (0, 0), mask)
    aa_polygon(img, [(0, height - 4), (W, height - cut - 4), (W, height - cut + 6), (0, height + 6)], accent)
    return img


# ================================================================ slide-uri
def rumour_band(width, height=78, angle=-5, word="RUMOUR"):
    """Bandă înclinată „RUMOUR · RUMOUR · …” (galben, ca o bandă de avertizare): zvon, nu fapt confirmat."""
    band_w = int(width * 1.3)
    band = Image.new("RGBA", (band_w, height), (255, 210, 0, 255))
    d = ImageDraw.Draw(band)
    f = font("display", int(height * 0.62))
    unit = f"{word}  •  "
    x = -20
    while x < band_w:
        d.text((x, height // 2), unit, font=f, fill=(12, 12, 12, 255), anchor="lm")
        x += int(text_w(d, unit, f))
    d.line([(0, 3), (band_w, 3)], fill=(12, 12, 12, 255), width=4)
    d.line([(0, height - 4), (band_w, height - 4)], fill=(12, 12, 12, 255), width=4)
    rot = band.rotate(angle, expand=True, resample=Image.BICUBIC)
    left = (rot.width - width) // 2
    return rot.crop((left, 0, left + width, rot.height))


def cover(bg, c, accent, total):
    img = ImageEnhance.Contrast(bg).enhance(1.08)
    img = shade(img, [(0, 140), (0.15, 0), (0.40, 0), (0.66, 220), (1, 250)])
    style = config.SERIES_STYLE.get(c["series"], config.SERIES_STYLE["OTHER"])
    top_bar(img, 0, total, style["label"], c.get("tag"), accent)
    d = ImageDraw.Draw(img)

    max_w = W - 2 * M
    has_dek = bool(c.get("dek"))
    dek_f, dek_lines, dek_lh = fit_text(d, c.get("dek", ""), "body_med", max_w, 2 * 52, 40, 32, 1.28, 2)
    dek_h = len(dek_lines) * dek_lh if has_dek else 0
    f, lines, lh = fit_text(d, c["headline"].upper(), "display", max_w, 560, 168, 76, 1.02, 5)
    top, vis_h = vmetrics(f, len(lines), lh)

    bottom = H - 140
    y_dek = bottom - dek_h
    y_vis = y_dek - (44 if has_dek else 0) - vis_h
    slant(img, M, y_vis - 52, 120, 14, accent)
    d = ImageDraw.Draw(img)
    draw_rich_lines(d, lines, f, M, y_vis - top, lh, c.get("highlight", []), accent)
    if has_dek:
        for i, line in enumerate(dek_lines):
            d.text((M, y_dek + i * dek_lh), line, font=dek_f, fill=(225, 225, 228))
    if c.get("photo_credit"):
        cf = font("body_med", 18)
        credit = c["photo_credit"]
        while text_w(d, credit, cf) > W - 2 * M and len(credit) > 20:
            credit = credit[:-4] + "…"
        d.text((W - M, H - 108), credit, font=cf, fill=(170, 170, 170), anchor="rm")
    if str(c.get("tag", "")).upper() in ("RUMOUR", "RUMOR"):
        band = rumour_band(W)
        img.paste(band, (0, 330), band)
    footer(img, accent)
    return img


def info(bg, slide, n, accent, idx, total, series_label):
    img = photo_header(bg, 440, 90, accent)
    top_bar(img, idx, total, series_label, None, accent)
    d = ImageDraw.Draw(img)
    max_w = W - 2 * M

    d.text((M - 6, 236), f"{n:02d}", font=font("display", 150), fill=WHITE)
    tf, tlines, tlh = fit_text(d, slide["title"].upper(), "display", max_w, 240, 104, 64, 1.04, 2)
    bf, blines, blh = fit_text(d, slide["body"], "body", max_w, 470, 54, 38, 1.36)

    ttop, th = vmetrics(tf, len(tlines), tlh)
    _, bh = vmetrics(bf, len(blines), blh)
    block = th + 34 + 50 + bh
    y = max(510, 500 + (700 - block) // 2)
    for i, line in enumerate(tlines):
        d.text((M, y - ttop + i * tlh), line, font=tf, fill=WHITE)
    y += th + 34
    slant(img, M, y, 90, 10, accent)
    d = ImageDraw.Draw(img)
    y += 50
    btop, _ = vmetrics(bf, len(blines), blh)
    for i, line in enumerate(blines):
        d.text((M, y - btop + i * blh), line, font=bf, fill=(232, 232, 236))
    footer(img, accent)
    return img


def stat(bg, value, label, accent, idx, total, series_label):
    img = photo_header(bg, 380, 80, accent)
    top_bar(img, idx, total, series_label, None, accent)
    d = ImageDraw.Draw(img)
    f, lines, lh = fit_text(d, value, "display", W - 2 * M, 380, 360, 120, 1.0, 2)
    top, vh = vmetrics(f, len(lines), lh)
    lf = font("cond", 54)
    llines = wrap(d, label.upper(), lf, W - 2 * M - 80)[:3]
    y = 470 + (560 - vh - 40 - len(llines) * 70) // 2
    for i, line in enumerate(lines):
        d.text((M, y - top + i * lh), line, font=f, fill=accent)
    y += vh + 40
    for line in llines:
        slant_label(img, M, y, line, lf, WHITE, (12, 12, 12), h=62)
        y += 70
    footer(img, accent)
    return img


def outro(bg, question, accent, idx, total, series_label):
    img = photo_header(bg, 300, 70, accent)
    top_bar(img, idx, total, series_label, None, accent)
    slant_label(img, M, 340, "YOUR TAKE", font("cond", 36), accent)
    d = ImageDraw.Draw(img)
    f, lines, lh = fit_text(d, question.upper(), "display", W - 2 * M, 430, 140, 72, 1.04, 4)
    top, vh = vmetrics(f, len(lines), lh)
    y = 440
    for i, line in enumerate(lines):
        d.text((M, y - top + i * lh), line, font=f, fill=WHITE)
    y += vh + 70
    slant_label(img, M, y, "DROP IT IN THE COMMENTS", font("cond", 44), accent, h=84, pad=34)
    d = ImageDraw.Draw(img)
    sf = font("body_med", 34)
    d.text((M, y + 150), f"Follow {config.HANDLE.lower()} for daily motorsport news", font=sf, fill=(215, 215, 220))
    d.text((M, y + 200), "Save  •  Share  •  Turn on notifications", font=sf, fill=(140, 140, 146))
    footer(img, accent, last=True)
    return img


# ================================================================ asamblare
def accent_for(content):
    team = (content.get("team") or "").lower()
    for name, col in config.TEAM_COLORS.items():
        if name in team:
            return col
    return config.SERIES_STYLE.get(content["series"], config.SERIES_STYLE["OTHER"])["accent"]


def render_post(content, bg, accent):
    """Întoarce lista de imagini, în ordine."""
    style = config.SERIES_STYLE.get(content["series"], config.SERIES_STYLE["OTHER"])
    slides = content["slides"]
    has_stat = bool((content.get("stat") or {}).get("value", "").strip())
    total = 1 + len(slides) + (1 if has_stat else 0) + 1
    bg_soft = bg.filter(ImageFilter.GaussianBlur(1))

    out = [cover(bg, content, accent, total)]
    idx = 1
    for i, s in enumerate(slides):
        out.append(info(bg_soft, s, i + 1, accent, idx, total, style["label"]))
        idx += 1
        if has_stat and i == 0:
            st = content["stat"]
            out.append(stat(bg_soft, st["value"], st["label"], accent, idx, total, style["label"]))
            idx += 1
    out.append(outro(bg_soft, content["question"], accent, idx, total, style["label"]))
    return out

"""Desenarea slide-urilor caruselului (1080x1350)."""
import re

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from . import config

W, H = config.W, config.H
M = 64  # margine laterală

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


# ------------------------------------------------------------------ utilitare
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
        if len(lines) * lh <= max_h and len(lines) <= max_lines:
            return f, lines, lh
        size -= 4
    f = font(name, minimum)
    return f, wrap(draw, text, f, max_w), int(minimum * line_gap)


def vmetrics(f, n, lh):
    """(offset sus, înălțime vizibilă) pentru un bloc de n rânduri."""
    top = f.getbbox("H")[1]
    bottom = (n - 1) * lh + f.getbbox("Hgj")[3]
    return top, bottom - top


def gradient(size, stops, vertical=True):
    """stops = [(poz 0..1, alpha 0..255)] -> mască L."""
    w, h = size
    n = h if vertical else w
    col = Image.new("L", (1, n) if vertical else (n, 1))
    px = col.load()
    for i in range(n):
        p = i / max(1, n - 1)
        for (p0, a0), (p1, a1) in zip(stops, stops[1:]):
            if p0 <= p <= p1:
                t = (p - p0) / max(1e-6, p1 - p0)
                t = t * t * (3 - 2 * t)
                v = a0 + (a1 - a0) * t
                break
        else:
            v = stops[-1][1]
        px[(0, i) if vertical else (i, 0)] = int(v)
    return col.resize(size)


def shade(img, stops, color=(0, 0, 0)):
    layer = Image.new("RGB", img.size, color)
    return Image.composite(layer, img, gradient(img.size, stops))


def norm(word):
    return re.sub(r"[^\w]", "", word).upper()


def draw_rich_lines(draw, lines, f, x, y, lh, highlight, accent, color=(255, 255, 255), shadow=True):
    hl = {norm(w) for h in highlight for w in h.split()}
    space = text_w(draw, " ", f)
    for line in lines:
        cx = x
        for word in line.split():
            col = accent if norm(word) in hl else color
            if shadow:
                draw.text((cx + 3, y + 4), word, font=f, fill=(0, 0, 0, 120))
            draw.text((cx, y), word, font=f, fill=col)
            cx += text_w(draw, word, f) + space
        y += lh
    return y


def pill(draw, x, y, text, f, bg, fg=(255, 255, 255), pad=(18, 9), radius=6, outline=None):
    tw = text_w(draw, text, f)
    asc, desc = f.getmetrics()
    h = asc + pad[1] * 2 - 4
    box = [x, y, x + tw + pad[0] * 2, y + h]
    draw.rounded_rectangle(box, radius=radius, fill=bg, outline=outline, width=3 if outline else 0)
    draw.text((x + pad[0], y + h / 2), text, font=f, fill=fg, anchor="lm")
    return box[2]


def progress(draw, idx, total, accent):
    gap, top = 8, 30
    seg = (W - 2 * M - gap * (total - 1)) / total
    for i in range(total):
        x0 = M + i * (seg + gap)
        fill = accent if i == idx else (255, 255, 255, 70)
        draw.rounded_rectangle([x0, top, x0 + seg, top + 6], radius=3, fill=fill)


def footer(draw, accent, swipe=True):
    f = font("cond", 32)
    y = H - 62
    draw.text((M, y), config.HANDLE, font=f, fill=(255, 255, 255, 220), anchor="lm")
    if swipe:
        label = "SWIPE"
        fx = W - M - 46
        draw.text((fx - 14, y), label, font=f, fill=(255, 255, 255, 220), anchor="rm")
        # săgeată
        draw.line([(fx, y), (fx + 40, y)], fill=accent, width=5)
        draw.polygon([(fx + 46, y), (fx + 30, y - 11), (fx + 30, y + 11)], fill=accent)


def header(draw, idx, total, series_label, tag, accent):
    progress(draw, idx, total, accent)
    x = pill(draw, M, 62, series_label, font("cond", 34), accent)
    if tag and idx == 0:
        tag_bg = (255, 255, 255) if tag != "BREAKING" else (0, 0, 0, 200)
        tag_fg = (15, 15, 15) if tag != "BREAKING" else (255, 255, 255)
        label = ("    " if tag == "BREAKING" else "") + tag
        pill(draw, x + 12, 62, label, font("cond", 34), tag_bg, tag_fg)
        if tag == "BREAKING":
            cx, cy = x + 12 + 30, 62 + 23
            draw.ellipse([cx - 9, cy - 9, cx + 9, cy + 9], fill=accent)


# ------------------------------------------------------------------ slide-uri
def cover(bg, c, accent, total):
    img = ImageEnhance.Brightness(bg).enhance(0.92)
    img = shade(img, [(0, 150), (0.16, 0), (0.38, 0), (0.62, 200), (1, 250)])
    d = ImageDraw.Draw(img, "RGBA")
    style = config.SERIES_STYLE.get(c["series"], config.SERIES_STYLE["OTHER"])
    header(d, 0, total, style["label"], c.get("tag"), accent)

    max_w = W - 2 * M
    dek_f, dek_lines, dek_lh = fit_text(d, c.get("dek", ""), "body_med", max_w, 2 * 50, 40, 32, 1.25, 2)
    dek_h = len(dek_lines) * dek_lh

    f, lines, lh = fit_text(d, c["headline"].upper(), "display", max_w, 560, 150, 72, 1.04, 5)
    top, vis_h = vmetrics(f, len(lines), lh)
    bottom = H - 125
    y_dek = bottom - dek_h
    y_vis = y_dek - 40 - vis_h          # marginea de sus vizibilă a titlului
    d.rectangle([M, y_vis - 44, M + 96, y_vis - 34], fill=accent)
    draw_rich_lines(d, lines, f, M, y_vis - top, lh, c.get("highlight", []), accent)
    for i, line in enumerate(dek_lines):
        d.text((M, y_dek + i * dek_lh), line, font=dek_f, fill=(230, 230, 230))
    if c.get("photo_credit"):
        cf = font("body_med", 19)
        credit = c["photo_credit"]
        while text_w(d, credit, cf) > W - 2 * M and len(credit) > 20:
            credit = credit[:-4] + "…"
        d.text((W - M, H - 96), credit, font=cf, fill=(255, 255, 255, 150), anchor="rm")
    footer(d, accent)
    return img


def soft_bg(bg, accent):
    img = bg.filter(ImageFilter.GaussianBlur(28))
    img = ImageEnhance.Brightness(img).enhance(0.28)
    img = ImageEnhance.Color(img).enhance(0.6)
    glow = Image.new("RGB", img.size, accent)
    mask = gradient(img.size, [(0, 70), (0.35, 0), (1, 0)], vertical=False)
    return Image.composite(glow, img, mask)


def info(bg_soft, slide, n, accent, idx, total, series_label):
    img = bg_soft.copy()
    d = ImageDraw.Draw(img, "RGBA")
    header(d, idx, total, series_label, None, accent)
    max_w = W - 2 * M

    num_f = font("display", 260)
    d.text((W - M + 10, 110), f"{n:02d}", font=num_f, fill=accent + (60,), anchor="ra")

    tf, tlines, tlh = fit_text(d, slide["title"].upper(), "display", max_w, 300, 110, 64, 1.05, 3)
    body_f, blines, blh = fit_text(d, slide["body"], "body", max_w, 560, 58, 38, 1.32)

    ttop, th = vmetrics(tf, len(tlines), tlh)
    btop, bh = vmetrics(body_f, len(blines), blh)
    gap = 80
    total_h = th + gap + bh
    y = max(360, (H - total_h) // 2 + 40)
    for i, line in enumerate(tlines):
        d.text((M, y - ttop + i * tlh), line, font=tf, fill=(255, 255, 255))
    y += th
    d.rectangle([M, y + 30, M + 72, y + 38], fill=accent)
    y += gap - btop
    for line in blines:
        d.text((M, y), line, font=body_f, fill=(236, 236, 236))
        y += blh
    footer(d, accent)
    return img


def stat(bg_soft, value, label, accent, idx, total, series_label):
    img = bg_soft.copy()
    d = ImageDraw.Draw(img, "RGBA")
    header(d, idx, total, series_label, None, accent)
    f, lines, lh = fit_text(d, value, "display", W - 2 * M, 420, 380, 120, 1.0, 2)
    lf, llines, llh = fit_text(d, label.upper(), "cond", W - 2 * M, 200, 64, 40, 1.15, 3)
    top, vh = vmetrics(f, len(lines), lh)
    ltop, lvh = vmetrics(lf, len(llines), llh)
    total_h = vh + 60 + lvh
    y = (H - total_h) // 2
    for i, line in enumerate(lines):
        d.text((W / 2, y - top + i * lh), line, font=f, fill=accent, anchor="ma")
    y += vh + 60 - ltop
    for line in llines:
        d.text((W / 2, y), line, font=lf, fill=(255, 255, 255), anchor="ma")
        y += llh
    footer(d, accent)
    return img


def outro(bg_soft, question, accent, idx, total, series_label):
    img = bg_soft.copy()
    d = ImageDraw.Draw(img, "RGBA")
    header(d, idx, total, series_label, None, accent)
    small = font("cond", 40)
    d.text((W / 2, 300), "YOUR TAKE", font=small, fill=accent, anchor="mm")
    f, lines, lh = fit_text(d, question.upper(), "display", W - 2 * M - 40, 480, 150, 70, 1.06, 5)
    top, vh = vmetrics(f, len(lines), lh)
    y = 360 + (500 - vh) // 2 - top
    for i, line in enumerate(lines):
        d.text((W / 2, y + i * lh), line, font=f, fill=(255, 255, 255), anchor="ma")
    # buton "comment"
    bf = font("cond", 44)
    label = "DROP IT IN THE COMMENTS"
    bw = text_w(d, label, bf) + 80
    by = 920
    d.rounded_rectangle([(W - bw) / 2, by, (W + bw) / 2, by + 92], radius=46, fill=accent)
    d.text((W / 2, by + 46), label, font=bf, fill=(255, 255, 255), anchor="mm")
    sf = font("body_med", 36)
    d.text((W / 2, by + 160), f"Follow {config.HANDLE.lower()} for daily motorsport news",
           font=sf, fill=(220, 220, 220), anchor="mm")
    d.text((W / 2, by + 212), "Save  •  Share  •  Turn on notifications", font=sf,
           fill=(160, 160, 160), anchor="mm")
    footer(d, accent, swipe=False)
    return img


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
    soft = soft_bg(bg, accent)

    out = [cover(bg, content, accent, total)]
    idx = 1
    for i, s in enumerate(slides):
        out.append(info(soft, s, i + 1, accent, idx, total, style["label"]))
        idx += 1
        if has_stat and i == 0:
            st = content["stat"]
            out.append(stat(soft, st["value"], st["label"], accent, idx, total, style["label"]))
            idx += 1
    out.append(outro(soft, content["question"], accent, idx, total, style["label"]))
    return out

"""Story-ul zilnic pentru Instagram: întrebarea zilei, cu loc liber pentru sticker-ul de sondaj (pus manual)."""
import numpy as np
from PIL import Image, ImageDraw

from . import config
from .render import WHITE, fit_text, font, on_color, slant_label, vmetrics

SW, SH, SM = 1080, 1920, 80


def story_image(content, bg, accent):
    base = bg.convert("RGB")
    bw, bh = base.size
    s = max(SW / bw, SH / bh)
    base = base.resize((int(bw * s) + 1, int(bh * s) + 1))
    l, t = (base.width - SW) // 2, (base.height - SH) // 2
    base = base.crop((l, t, l + SW, t + SH))
    a = np.asarray(base).astype(np.float32)
    yy = np.linspace(0, 1, SH)[:, None, None]
    a = a * (0.55 - 0.25 * yy) + np.array([8, 8, 10]) * (0.45 + 0.25 * yy)   # mai întunecat jos, unde e textul
    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    label = config.SERIES_STYLE.get(content.get("series", "OTHER"), {}).get("label", "MOTORSPORT")
    x = slant_label(img, SM, 250, label, font("cond", 42), accent, h=66, pad=26)
    slant_label(img, x + 12, 250, "QUESTION OF THE DAY", font("cond", 42), (14, 14, 16), WHITE, h=66, pad=26,
                outline=True)
    d = ImageDraw.Draw(img)
    # titlul știrii, mic, pentru context
    hf, hl, hlh = fit_text(d, content.get("headline", "").upper(), "cond", SW - 2 * SM, 170, 54, 40, 1.1, 3)
    y = 370
    for i, line in enumerate(hl):
        d.text((SM, y + i * hlh), line, font=hf, fill=(215, 215, 222))
    y += len(hl) * hlh + 50
    q = (content.get("poll") or {}).get("question") or content.get("question", "")
    f, lines, lh = fit_text(d, q.upper(), "display", SW - 2 * SM, 470, 150, 86, 1.0, 4)
    top, vh = vmetrics(f, len(lines), lh)
    for i, line in enumerate(lines):
        d.text((SM, y - top + i * lh), line, font=f, fill=WHITE if i < len(lines) - 1 else accent)
    # locul pentru sticker-ul de sondaj (casetă discretă, acoperită de sticker)
    by0, by1 = 1020, 1350
    for xx in range(SM, SW - SM, 36):
        d.line([(xx, by0), (min(xx + 18, SW - SM), by0)], fill=(120, 120, 128), width=3)
        d.line([(xx, by1), (min(xx + 18, SW - SM), by1)], fill=(120, 120, 128), width=3)
    for yy2 in range(by0, by1, 36):
        d.line([(SM, yy2), (SM, min(yy2 + 18, by1))], fill=(120, 120, 128), width=3)
        d.line([(SW - SM, yy2), (SW - SM, min(yy2 + 18, by1))], fill=(120, 120, 128), width=3)
    d.text((SW // 2, (by0 + by1) // 2), "POLL", font=font("cond", 44), fill=(110, 110, 118), anchor="mm")
    # jos: trimitere spre postare
    d.text((SW // 2, 1450), "FULL STORY ON OUR FEED", font=font("cond", 46), fill=WHITE, anchor="mm")
    d.text((SW // 2, 1512), config.HANDLE, font=font("cond", 38), fill=accent, anchor="mm")
    return img

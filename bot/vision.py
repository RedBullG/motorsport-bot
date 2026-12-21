"""Gemini „vede” poza de fundal și găsește detaliul relevant pentru știre (pentru zoom + săgeată)."""
import base64
import io
import json
import re

import requests

from . import config

SCHEMA = {"type": "object", "properties": {
    "found": {"type": "boolean"},
    "box_2d": {"type": "array", "items": {"type": "integer"}, "description": "[ymin, xmin, ymax, xmax], 0-1000"},
    "label": {"type": "string", "description": "1-2 words, what the detail is, e.g. 'FRONT WING', 'HELMET'"}},
    "required": ["found", "box_2d", "label"]}


def find_focus(img, content):
    """img: PIL (fundalul exact cum apare în video). Întoarce {'c': (x, y), 'z': zoom, 'label': str} sau None."""
    if not config.GEMINI_API_KEY:
        return None
    buf = io.BytesIO()
    small = img.convert("RGB").copy()
    small.thumbnail((900, 900))
    small.save(buf, "JPEG", quality=85)
    prompt = (
        f"This photo is the background of a short video about this motorsport news: \"{content.get('headline', '')}\". "
        "Find ONE clearly visible, specific detail in the photo that a viewer would want to look at "
        "(a car, a driver's helmet, a wing, a wheel, a logo, a rider…), ideally related to the news. "
        "Return its bounding box as box_2d [ymin, xmin, ymax, xmax] normalized to 0-1000 and a short English "
        "label (1-2 words) naming what it is. Only name what is really visible (no guesses about which team/"
        "driver unless it is clearly readable). If the photo has no clear subject (e.g. abstract graphic, "
        "crowd, blurry), return found=false.\n\nRespond ONLY with JSON matching: " + json.dumps(SCHEMA))
    body = {"contents": [{"role": "user", "parts": [
        {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}},
        {"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2, "maxOutputTokens": 400}}
    for model in config.GEMINI_MODELS:
        try:
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              headers={"x-goog-api-key": config.GEMINI_API_KEY}, json=body, timeout=60)
            if r.status_code != 200:
                continue
            parts = r.json()["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
            data = json.loads(re.sub(r"^```(?:json)?|```$", "", text.strip()).strip())
            break
        except Exception:
            continue
    else:
        return None
    box = data.get("box_2d") or []
    if not data.get("found") or len(box) != 4:
        return None
    y0, x0, y1, x1 = [max(0, min(1000, int(v))) / 1000 for v in box]
    if x1 - x0 < 0.04 or y1 - y0 < 0.03 or (x1 - x0) * (y1 - y0) > 0.7:
        return None                                   # prea mic sau practic toată poza
    W, H = img.size
    cx, cy = (x0 + x1) / 2 * W, (y0 + y1) / 2 * H
    bw = (x1 - x0) * W
    vw = W / 1.25                                     # lățimea vizibilă la zoom 1
    z = max(1.1, min(2.2, 0.5 * vw / max(bw, 1)))
    print(f"  [focus] {data.get('label')} la ({cx:.0f},{cy:.0f}), zoom {z:.2f}")
    return {"c": (cx, cy), "z": z, "label": str(data.get("label", "")).strip()[:20] or "DETAIL"}

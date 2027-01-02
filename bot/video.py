"""Videoclip vertical 9:16 (YouTube Shorts / Instagram Reels / TikTok) din aceeași
știre ca și caruselul: fundal în mișcare lentă (Ken Burns), text animat în stilul
oblic al contului, bară de progres sus, muzică și (opțional) voce.

Zonele sigure Shorts/Reels sunt respectate: textul stă în centru-stânga, departe de
butoanele din dreapta și de descrierea de jos.
"""
import re
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from . import audio, config, render
from .render import (WHITE, fit_text, font, on_color, slant_label,
                     text_w, vmetrics, wrap)

VW, VH = 1080, 1920
FPS = 30
MX = 80                  # margine stânga
TEXT_W = VW - MX - 150   # lățime text (lăsăm loc butoanelor din dreapta)


# ================================================================ scenariu
def build_scenes(content):
    sc = [{"kind": "cover", "say": content.get("voice_intro") or
           f"{content['headline']}. {content.get('dek', '')}".strip()}]
    for i, s in enumerate(content["slides"]):
        sc.append({"kind": "slide", "n": i + 1, "title": s["title"], "body": s["body"], "say": s["body"]})
        st = content.get("stat") or {}
        if i == 0 and st.get("value", "").strip():
            sc.append({"kind": "stat", "value": st.get("value", ""), "label": st.get("label", ""), "say": ""})
    sc.append({"kind": "outro", "q": content["question"],
               "say": f"{content['question']} Tell us in the comments, and follow for more motorsport news."})
    return sc


def _short(text, n=140):
    """Prima propoziție, tăiată la n caractere (pentru varianta fără video_points)."""
    import re
    first = re.split(r"(?<=[.!?])\s+", (text or "").strip())[0]
    return first if len(first) <= n else first[:n - 1].rsplit(" ", 1)[0] + "…"


def build_scenes_v2(content):
    """Format scurt (15-22 s): hook -> 2-3 idei scurte (+ cifra cheie) -> final identic cu începutul (buclă)."""
    hook = content.get("hook", "")
    pts = content.get("video_points") or [_short(sl["body"]) for sl in content["slides"][:3]]
    sc = [{"kind": "hook", "hook": hook, "say": ""}]
    if content.get("tease"):                 # prima secundă: doar întrebarea mare, apoi titlul complet
        sc.insert(0, {"kind": "tease", "say": ""})
    st = content.get("stat") or {}
    for i, txt in enumerate(pts[:3]):
        title = content["slides"][i]["title"] if i < len(content["slides"]) else ""
        pb = (content.get("point_big") or [])
        big = pb[i] if i < len(pb) else {}
        sc.append({"kind": "point", "n": i + 1, "title": title, "body": txt, "say": "",
                   "big": big.get("big", ""), "big_label": big.get("label", "")})
        if i == 0 and st.get("value", "").strip():
            sc.append({"kind": "stat", "value": st.get("value", ""), "label": st.get("label", ""), "say": ""})
    poll = content.get("poll") or {}
    sc.append({"kind": "end", "hook": hook, "say": "", "tease": bool(content.get("tease")),
               "poll": poll if poll.get("question") and poll.get("a") and poll.get("b") else None})
    if content.get("_focus"):
        sc.insert(next(i for i, x in enumerate(sc) if x["kind"] == "hook") + 1, {"kind": "focus", "say": ""})
    return sc


def tiktok_scenes(scenes):
    """Tăietura TikTok: TOATĂ informația rămâne (3 idei + cifra); scoatem doar zoom-ul și grăbim începutul."""
    return [s for s in scenes if s["kind"] != "focus"]


def duration_tiktok(s):
    if s["kind"] == "tease":
        return 0.7
    if s["kind"] == "hook":
        return 1.7                          # oamenii plecau la 0:02: trecem repede la prima informație
    if s["kind"] == "point":
        return duration_v2(s)               # același timp de citit ca pe Instagram/YouTube: nu tăiem din informație
    if s["kind"] == "stat":
        return 1.6
    if s["kind"] == "end" and s.get("poll"):
        return 2.8
    return 1.8


def duration_v2(s):
    if s["kind"] == "tease":
        return 0.8                          # + 0.4 s adăugate primei scene = ~1,2 s
    if s["kind"] == "hook":
        return 3.4
    if s["kind"] == "point":
        return float(np.clip(len(s["body"]) / 21 + 1.0, 3.0, 5.4))   # ~22 s în total: oamenii văd în medie 16 s
    if s["kind"] == "stat":
        return 1.8
    if s["kind"] == "focus":
        return 2.4
    if s["kind"] == "end" and s.get("poll"):
        return 3.2                          # timp să citească întrebarea și cele două variante
    return 2.2


def silent_duration(s):
    if s["kind"] == "cover":
        return 3.6
    if s["kind"] == "slide":
        return float(np.clip(len(s["body"]) / 17 + 1.6, 3.2, 7.5))
    if s["kind"] == "stat":
        return 2.8
    return 4.2


# ================================================================ straturi de text (RGBA)
def _layer():
    return Image.new("RGBA", (VW, VH), (0, 0, 0, 0))


def chrome_layer(content, accent, series_label):
    """Elementele fixe: eticheta campionatului, tag-ul și numele contului."""
    img = Image.new("RGB", (VW, VH), (0, 0, 0))
    mask = Image.new("L", (VW, VH), 0)
    f = font("cond", 38)
    # desenăm pe RGB și derivăm masca din pixelii nenegri
    tmp = Image.new("RGB", (VW, 260), (0, 0, 0))
    x = slant_label(tmp, MX, 150, series_label, f, accent, h=58)
    tag = content.get("tag")
    if tag:
        if tag == "BREAKING":
            slant_label(tmp, x + 12, 150, tag, f, WHITE, (12, 12, 12), h=58)
        else:
            slant_label(tmp, x + 12, 150, tag, f, (14, 14, 16), WHITE, h=58, outline=True)
    img.paste(tmp, (0, 0))
    tm = np.asarray(tmp).max(axis=2)
    m = Image.fromarray(np.where(tm > 8, 255, 0).astype(np.uint8))
    mask.paste(m, (0, 0))
    d = ImageDraw.Draw(img)
    d.text((MX, 250), config.HANDLE, font=font("cond", 34), fill=(235, 235, 235))
    ImageDraw.Draw(mask).text((MX, 250), config.HANDLE, font=font("cond", 34), fill=220)
    if str(content.get("tag", "")).upper() in ("RUMOUR", "RUMOR"):     # zvon: bandă galbenă vizibilă
        band = render.rumour_band(VW, 84)
        img.paste(band.convert("RGB"), (0, 330), band)
        mask.paste(band.split()[3], (0, 330), band.split()[3])
    return np.dstack([np.asarray(img), np.asarray(mask)])


def scene_layer(s, content, accent, fx=(), stat_value=None):
    """Textul unei scene, pe fundal transparent (RGBA numpy)."""
    rgb = Image.new("RGB", (VW, VH), (0, 0, 0))
    mask = Image.new("L", (VW, VH), 0)
    dr, dm = ImageDraw.Draw(rgb), ImageDraw.Draw(mask)

    def text(xy, t, f, fill, **kw):
        dr.text(xy, t, font=f, fill=fill, **kw)
        dm.text(xy, t, font=f, fill=255, **kw)

    def block(x, y, w, h, color):
        o = h * render.SKEW
        pts = [(x + o, y), (x + w + o, y), (x + w, y + h), (x, y + h)]
        dr.polygon(pts, fill=color)
        dm.polygon(pts, fill=255)

    def label(x, y, t, f, bg, fg=None, h=60, pad=22):
        fg = fg or on_color(bg)
        w = text_w(dr, t, f) + pad * 2
        block(x, y, w, h, bg)
        dr.text((x + pad + h * render.SKEW / 2, y + h / 2 + 1), t, font=f, fill=fg, anchor="lm")

    if s["kind"] == "cover":
        f, lines, lh = fit_text(dr, content["headline"].upper(), "display", TEXT_W, 760, 150, 84, 1.02, 6)
        top, vh = vmetrics(f, len(lines), lh)
        dek = content.get("dek", "")
        dek_f, dek_lines, dek_lh = fit_text(dr, dek, "body_med", TEXT_W, 160, 44, 36, 1.28, 3)
        dek_h = len(dek_lines) * dek_lh if dek else 0
        y = 1430 - dek_h - (40 if dek else 0) - vh
        block(MX, y - 56, 130, 16, accent)
        hl = {render.norm(w) for h in content.get("highlight", []) for w in str(h).split()}
        space = text_w(dr, " ", f)
        yy = y - top
        for line in lines:
            cx = MX
            for word in line.split():
                text((cx, yy), word, f, accent if render.norm(word) in hl else WHITE)
                cx += text_w(dr, word, f) + space
            yy += lh
        for i, line in enumerate(dek_lines if dek else []):
            text((MX, 1430 - dek_h + i * dek_lh), line, dek_f, (230, 230, 232))

    elif s["kind"] == "focus":
        pass                                   # ecranul cu poza: săgeata e desenată în bucla de cadre

    elif s["kind"] == "end" and s.get("poll"):
        # Finalul: întrebarea cu două variante, ca oamenii să răspundă cu o literă în comentarii.
        p = s["poll"]
        f, lines, lh = fit_text(dr, p["question"].upper(), "display", TEXT_W, 420, 150, 84, 1.0, 3)
        top, vh = vmetrics(f, len(lines), lh)
        y = 700
        label(MX, y, "YOUR CALL", font("cond", 46), accent, h=70, pad=26)
        y += 110
        for i, line in enumerate(lines):
            text((MX, y - top + i * lh), line, f, WHITE)
        y += vh + 60
        of = font("cond", 56)
        for letter, opt in (("A", p["a"]), ("B", p["b"])):
            bh = 104
            dr.rounded_rectangle([MX, y, VW - MX, y + bh], 18, fill=(18, 18, 22), outline=accent, width=4)
            dm.rounded_rectangle([MX, y, VW - MX, y + bh], 18, fill=235)
            dr.rounded_rectangle([MX + 14, y + 14, MX + 14 + bh - 28, y + bh - 14], 12, fill=accent)
            dr.text((MX + 14 + (bh - 28) / 2, y + bh / 2 + 2), letter, font=font("display", 64),
                    fill=on_color(accent), anchor="mm")
            dr.text((MX + bh + 18, y + bh / 2 + 2), opt.upper(), font=of, fill=WHITE, anchor="lm")
            y += bh + 26
        text((MX, y + 20), "COMMENT  A  OR  B", font("cond", 50), accent)

    elif s["kind"] == "tease" or (s["kind"] == "end" and s.get("tease")):
        # Doar întrebarea, uriașă, pe poză. Finalul o repetă, ca bucla să se lege.
        t = content["tease"].upper()
        f, lines, lh = fit_text(dr, t, "display", TEXT_W, 640, 230, 120, 0.98, 3)
        top, vh = vmetrics(f, len(lines), lh)
        y = 1000 - vh // 2
        block(MX, y - 60, 160, 18, accent)
        for i, line in enumerate(lines):
            text((MX, y - top + i * lh), line, f, WHITE if i < len(lines) - 1 else accent)

    elif s["kind"] in ("hook", "end"):
        # Eticheta scurtă + titlul complet al știrii + o linie de context. „end” e identic (bucla).
        f, lines, lh = fit_text(dr, content["headline"].upper(), "display", TEXT_W, 620, 150, 88, 1.02, 5)
        top, vh = vmetrics(f, len(lines), lh)
        dek = content.get("dek", "")
        use_facts = "facts" in fx and len(content.get("facts") or []) >= 2
        if use_facts:
            dek = "  ·  ".join(x.upper() for x in content["facts"][:3])
            sf, sl, slh = fit_text(dr, dek, "cond", TEXT_W, 150, 54, 34, 1.2, 2)
        else:
            sf, sl, slh = fit_text(dr, dek, "body_med", TEXT_W, 190, 46, 36, 1.28, 3)
        sub_h = len(sl) * slh if dek else 0
        kick_h = 104 if s.get("hook") else 0
        y = 1120 - (kick_h + vh + (sub_h + 50 if dek else 0)) // 2
        if "dateplace" in fx:
            import datetime as _dt
            from zoneinfo import ZoneInfo
            d = _dt.datetime.now(ZoneInfo(config.TIMEZONE))
            dp = d.strftime("%d %b %Y").upper()
            if content.get("place"):
                dp += "  ·  " + content["place"].upper()
            text((MX, y - 70), dp, font("cond", 44), accent)
            if s.get("hook"):                  # fără kicker nu desenăm blocul gol (se lipea de prima literă)
                label(MX, y, s["hook"].upper(), font("cond", 50), accent, h=72, pad=26)
        else:
            block(MX, y + 30, 130, 16, accent)
        y += kick_h
        hl = {render.norm(w) for h in content.get("highlight", []) for w in str(h).split()}
        space = text_w(dr, " ", f)
        yy = y - top
        for line in lines:
            cx = MX
            for word in line.split():
                text((cx, yy), word, f, accent if render.norm(word) in hl else WHITE)
                cx += text_w(dr, word, f) + space
            yy += lh
        if dek:
            stop, _ = vmetrics(sf, len(sl), slh)
            for i, line in enumerate(sl):
                text((MX, y + vh + 50 - stop + i * slh), line, sf, accent if use_facts else (232, 232, 236))

    elif s["kind"] == "point":
        if "bigword" in fx and s.get("big"):
            if s.get("big_label"):
                text((MX, 400), s["big_label"].upper(), font("cond", 52), (235, 235, 240))
            bf_, bl_, blh_ = fit_text(dr, s["big"].upper(), "display", TEXT_W, 240, 230, 110, 1.0, 1)
            btop_, bvh_ = vmetrics(bf_, 1, blh_)
            text((MX - 6, 470 - btop_), bl_[0], bf_, accent)
            y = 470 + bvh_ + 60
        else:
            text((MX - 6, 500), f"{s['n']:02d}", font("display", 150), accent)
            y = 730
        if s.get("title"):
            label(MX, y, s["title"].upper(), font("cond", 54), accent, h=76, pad=26)
            y += 120
        bf, bl, blh = fit_text(dr, s["body"], "body_med", TEXT_W, 640, 66, 48, 1.3, 7)
        btop, _ = vmetrics(bf, len(bl), blh)
        for i, line in enumerate(bl):
            text((MX, y - btop + i * blh), line, bf, WHITE)

    elif s["kind"] == "slide":
        text((MX - 6, 470), f"{s['n']:02d}", font("display", 170), accent)
        tf, tl, tlh = fit_text(dr, s["title"].upper(), "display", TEXT_W, 260, 110, 70, 1.04, 2)
        bf, bl, blh = fit_text(dr, s["body"], "body", TEXT_W, 560, 58, 40, 1.34)
        ttop, th = vmetrics(tf, len(tl), tlh)
        y = 720
        for i, line in enumerate(tl):
            text((MX, y - ttop + i * tlh), line, tf, WHITE)
        y += th + 36
        block(MX, y, 100, 12, accent)
        y += 56
        btop, _ = vmetrics(bf, len(bl), blh)
        for i, line in enumerate(bl):
            text((MX, y - btop + i * blh), line, bf, (236, 236, 240))

    elif s["kind"] == "stat":
        f, lines, lh = fit_text(dr, s["value"], "display", TEXT_W, 520, 420, 140, 1.0, 2)
        top, vh = vmetrics(f, len(lines), lh)
        if stat_value is not None:          # cifra care numără: același font, alt text
            lines = [stat_value]
        y = 760
        for i, line in enumerate(lines):
            text((MX, y - top + i * lh), line, f, accent)
        y += vh + 50
        lf = font("cond", 62)
        for line in wrap(dr, s["label"].upper(), lf, TEXT_W - 60)[:3]:
            label(MX, y, line, lf, WHITE, (12, 12, 12), h=74)
            y += 84

    else:  # outro
        label(MX, 600, "YOUR TAKE", font("cond", 42), accent, h=64)
        f, lines, lh = fit_text(dr, s["q"].upper(), "display", TEXT_W, 560, 140, 80, 1.04, 5)
        top, vh = vmetrics(f, len(lines), lh)
        y = 720
        for i, line in enumerate(lines):
            text((MX, y - top + i * lh), line, f, WHITE)
        y += vh + 70
        label(MX, y, "COMMENT BELOW", font("cond", 50), accent, h=90, pad=36)
        text((MX, y + 140), "Follow us on Instagram", font("body_med", 40), (220, 220, 224))
        text((MX, y + 196), f"@{config.INSTAGRAM_USER}", font("cond", 52), WHITE)

    # umbră moale sub text/blocuri: lizibil și pe fundal alb
    m = np.asarray(mask).astype(np.float32)
    sh = cv2.GaussianBlur(np.roll(m, 6, axis=0), (0, 0), 9) * 0.6
    alpha = np.maximum(m, sh)
    col = np.asarray(rgb).astype(np.float32) * (m / np.maximum(alpha, 1))[:, :, None]
    return np.dstack([np.clip(col, 0, 255).astype(np.uint8), alpha.astype(np.uint8)])


def count_values(value, steps=16):
    """„P6” -> [P0..P6], „442 pts” -> [0 pts .. 442 pts]; None dacă nu e o cifră simplă."""
    import re
    m = re.match(r"^(\D{0,3}?)(\d+(?:[.,]\d+)?)(.*)$", value.strip())
    if not m:
        return None
    pre, num, post = m.groups()
    dec = len(num.split(".")[-1].split(",")[-1]) if ("." in num or "," in num) else 0
    sep = "," if "," in num else "."
    v = float(num.replace(",", "."))
    out = []
    for k in range(steps + 1):
        x = v * ease(k / steps)
        s = f"{x:.{dec}f}".replace(".", sep) if dec else str(int(round(x)))
        out.append(pre + s + post)
    return out


_CIRCUITS = None


def find_circuit(content):
    """Traseul (listă de puncte lon/lat) pentru circuitul din știre, din data/circuits.geojson (MIT)."""
    import json
    global _CIRCUITS
    if _CIRCUITS is None:
        try:
            _CIRCUITS = json.load(open(config.ROOT / "data" / "circuits.geojson"))["features"]
        except Exception:
            _CIRCUITS = []
    key = (content.get("circuit") or "").strip().lower()
    if len(key) < 3:
        return None, None              # știrea nu e despre un circuit anume: fără traseu
    for f in _CIRCUITS:
        pr = f["properties"]
        names = [str(pr.get("Name", "")).lower(), str(pr.get("Location", "")).lower()]
        if any(n and (key == n or key in n.split() or key in n or (len(n) > 3 and n in key)) for n in names):
            return pr.get("Location") or pr.get("Name"), f["geometry"]["coordinates"]
    return None, None


def trace_path(coords, box):
    """Proiectează și încadrează traseul în box=(x0,y0,x1,y1); 720 de puncte egal distanțate."""
    pts = np.array(coords, dtype=np.float64)
    lat0 = np.radians(pts[:, 1].mean())
    xy = np.c_[pts[:, 0] * np.cos(lat0), -pts[:, 1]]
    xy -= xy.min(0)
    x0, y0, x1, y1 = box
    sc = min((x1 - x0) / max(xy[:, 0].max(), 1e-9), (y1 - y0) / max(xy[:, 1].max(), 1e-9))
    xy = xy * sc
    xy += [x0 + ((x1 - x0) - xy[:, 0].max()) / 2, y0 + ((y1 - y0) - xy[:, 1].max()) / 2]
    seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
    t = np.linspace(0, seg[-1], 720, endpoint=False)
    return np.c_[np.interp(t, seg, xy[:, 0]), np.interp(t, seg, xy[:, 1])]


def _callout(frame, x, y, label, accent, a):
    """Punct pe detaliu + linie + eticheta (stilul „Nose → Air speed”)."""
    if a <= 0 or not (40 < x < VW - 40 and 200 < y < VH - 300):
        return
    left = x > VW / 2
    ex, ey = x + (-170 if left else 170), y - 170
    hx = ex + (-90 if left else 90)
    ov = frame.copy()
    col = tuple(int(c) for c in accent[::-1])
    cv2.line(ov, (x, y), (ex, ey), (255, 255, 255), 4, cv2.LINE_AA)
    cv2.line(ov, (ex, ey), (hx, ey), (255, 255, 255), 4, cv2.LINE_AA)
    cv2.circle(ov, (x, y), 20, col, 5, cv2.LINE_AA)
    cv2.circle(ov, (x, y), 9, (255, 255, 255), -1, cv2.LINE_AA)
    im = Image.fromarray(cv2.cvtColor(ov, cv2.COLOR_BGR2RGB))
    d = ImageDraw.Draw(im)
    f = font("display", 76)
    t = label.upper()
    tw = text_w(d, t, f)
    tx = hx - tw - 16 if left else hx + 16
    tx = int(np.clip(tx, MX, VW - MX - tw))
    d.text((tx + 3, ey + 3), t, font=f, fill=(0, 0, 0), anchor="lm")
    d.text((tx, ey), t, font=f, fill=(255, 255, 255), anchor="lm")
    ov = cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR)
    cv2.addWeighted(ov, a, frame, 1 - a, 0, dst=frame)


def follow_layer(accent):
    rgb = Image.new("RGB", (VW, VH), (0, 0, 0))
    mask = Image.new("L", (VW, VH), 0)
    dr, dm = ImageDraw.Draw(rgb), ImageDraw.Draw(mask)
    f = font("cond", 50)
    t = "FOLLOW  ·  SUBSCRIBE"
    w, h = text_w(dr, t, f) + 60, 86
    x, y = MX, 400
    o = h * render.SKEW
    pts = [(x + o, y), (x + w + o, y), (x + w, y + h), (x, y + h)]
    dr.polygon(pts, fill=accent)
    dm.polygon(pts, fill=255)
    dr.text((x + 30 + o / 2, y + h / 2 + 1), t, font=f, fill=on_color(accent), anchor="lm")
    dm.polygon(pts, fill=255)
    # motivul concret pentru follow (nu doar „follow”)
    sf = font("cond", 40)
    why = f"@{config.INSTAGRAM_USER.upper()}  ·  60-SECOND MOTORSPORT NEWS"
    dr.text((x, y + h + 22), why, font=sf, fill=WHITE)
    dm.text((x, y + h + 22), why, font=sf, fill=255)
    return np.dstack([np.asarray(rgb), np.asarray(mask)])


# ================================================================ fundal în mișcare
def render_fit(img, w, h):
    from .backgrounds import fit_cover
    return fit_cover(img, (w, h))


class KenBurns:
    def __init__(self, bg, total, seed=0, loop=False):
        self.loop = loop
        rng = np.random.default_rng(seed)
        src = bg.info.get("raw", bg) if hasattr(bg, "info") else bg     # poza la rezoluția originală
        self.big = cv2.cvtColor(np.asarray(render_fit(src, int(VW * 1.25), int(VH * 1.25))), cv2.COLOR_RGB2BGR)
        dark = cv2.GaussianBlur(self.big, (0, 0), 18)
        self.dark = cv2.convertScaleAbs(dark, alpha=0.38, beta=0)
        self.total = total
        bh, bw = self.big.shape[:2]
        self.c0 = np.array([bw / 2 + rng.uniform(-60, 60), bh / 2 + rng.uniform(-80, 80)])
        self.c1 = np.array([bw / 2 + rng.uniform(-60, 60), bh / 2 + rng.uniform(-80, 80)])
        self.z0, self.z1 = 1.0, 1.16

    def params(self, t):
        p = t / max(self.total, 1e-6)
        if self.loop:                      # dus-întors: ultimul cadru = primul (bucla Shorts)
            p = float(np.sin(np.pi * min(1.0, p)))
        z = self.z0 + (self.z1 - self.z0) * p
        cx, cy = self.c0 + (self.c1 - self.c0) * p
        return cx, cy, z

    def matrix(self, cx, cy, z):
        bh, bw = self.big.shape[:2]
        h = bh / 1.25 / z
        w = h * VW / VH
        cx = float(np.clip(cx, w / 2, bw - w / 2))
        cy = float(np.clip(cy, h / 2, bh - h / 2))
        s = VW / w
        return np.float32([[s, 0, -(cx - w / 2) * s], [0, s, -(cy - h / 2) * s]])

    def frame_at(self, src, cx, cy, z):
        return cv2.warpAffine(src, self.matrix(cx, cy, z), (VW, VH), flags=cv2.INTER_LINEAR,
                              borderMode=cv2.BORDER_REFLECT)

    def frame(self, t, src):
        return self.frame_at(src, *self.params(t))


def text_scrim(img):
    """Mască de întunecare (VH, VW, 1) pentru zona textului; mai puternică dacă fundalul e luminos."""
    h, w = img.shape[:2]
    band = img[int(h * 0.28):int(h * 0.78), : int(w * 0.85)]
    gray = cv2.cvtColor(np.ascontiguousarray(band), cv2.COLOR_BGR2GRAY).astype(np.float32)
    lum = float(np.percentile(gray, 70))                  # cât de luminoase sunt zonele deschise
    strength = float(np.clip((lum - 90) / 120, 0.18, 0.72))
    ys = np.linspace(0, 1, VH, dtype=np.float32)
    vy = np.clip(np.minimum((ys - 0.2) / 0.12, (0.86 - ys) / 0.12), 0, 1)       # bandă între ~20% și ~86%
    xs = np.linspace(0, 1, VW, dtype=np.float32)
    hx = 0.55 + 0.45 * np.clip((0.95 - xs) / 0.6, 0, 1)                        # mai tare în stânga (text aliniat stânga)
    m = 1 - strength * vy[:, None] * hx[None, :]
    return m[:, :, None]


def vgrad(stops):
    ys = np.linspace(0, 1, VH)
    v = np.interp(ys, [s[0] for s in stops], [s[1] for s in stops]).astype(np.float32)
    return v[:, None, None]


# ================================================================ asamblare
def _blend(frame, layer, a, dy=0, reveal=None):
    """Suprapune un strat RGBA (numpy) cu opacitatea a și deplasarea verticală dy.
    reveal=(y_start, y_line): rândurile apar de sus în jos până la y_line (margine moale de 140 px)."""
    if a <= 0:
        return
    alpha = layer[:, :, 3]
    ys = np.where(alpha.max(axis=1) > 0)[0]
    if len(ys) == 0:
        return
    y0, y1 = ys[0], ys[-1] + 1
    t0, t1 = max(0, y0 + dy), min(VH, y1 + dy)
    if t1 <= t0:
        return
    src = layer[t0 - dy:t1 - dy]
    A = (src[:, :, 3:4].astype(np.float32) / 255.0) * a
    if reveal is not None:
        rows = np.arange(t0, t1, dtype=np.float32)
        A *= np.clip((reveal[1] - rows) / 140.0, 0, 1)[:, None, None]
    rgb = src[:, :, 2::-1].astype(np.float32)   # RGB -> BGR
    reg = frame[t0:t1].astype(np.float32)
    frame[t0:t1] = (reg * (1 - A) + rgb * A).astype(np.uint8)


def ease(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def make_video(content, bg, accent, out_path, with_voice=True, seed=0, music_style=None, fmt=None, fx=None,
               tiktok=False):
    style = config.SERIES_STYLE.get(content["series"], config.SERIES_STYLE["OTHER"])
    v2 = (fmt or config.VIDEO_STYLE) == "v2"
    if v2:
        with_voice = False
    focus = None
    if v2 and "focus" in tuple(config.VIDEO_FX if fx is None else fx):
        try:
            from . import vision
            src_img = bg.info.get("raw", bg) if hasattr(bg, "info") else bg
            prev = render_fit(src_img, int(VW * 1.25), int(VH * 1.25))
            focus = vision.find_focus(prev, content)
        except Exception as e:
            print(f"  [focus] {e}")
            focus = None
        content = {**content, "_focus": bool(focus)}
    scenes = build_scenes_v2(content) if v2 else build_scenes(content)
    if tiktok and v2:
        scenes = tiktok_scenes(scenes)
    tmp = Path(tempfile.mkdtemp())

    # 1) Durate (din voce, dacă există)
    clips, t = [], 0.4
    used_voice = False
    for i, s in enumerate(scenes):
        dur = None
        if with_voice and s["say"]:
            dur = audio.speak(s["say"], tmp / f"v{i}.wav")
        if dur:
            used_voice = True
            clips.append((t + 0.15, tmp / f"v{i}.wav"))
            s["dur"] = max(dur + 0.55, 2.4)
        elif v2:
            s["dur"] = duration_tiktok(s) if tiktok else duration_v2(s)
        else:
            s["dur"] = silent_duration(s) if not (with_voice and used_voice) else 2.4
        s["start"] = t
        t += s["dur"]
        if i == 0:
            s["start"] = 0.0
            s["dur"] += 0.4
    total = t + (0.0 if v2 else 0.3)
    if v2:
        scenes[-1]["dur"] = total - scenes[-1]["start"]
    if with_voice and not used_voice:
        print("  [video] vocea nu e disponibilă: fac varianta doar cu muzică")

    # 2) Audio
    wav = tmp / "mix.wav"
    audio.mix_track(total, clips, wav, seed=seed, style=music_style)

    # 3) Straturi
    kb = KenBurns(bg, total, seed, loop=v2)
    chrome = chrome_layer(content, accent, style["label"])
    fx = tuple(config.VIDEO_FX if fx is None else fx) if v2 else ()
    layers = [scene_layer(s, content, accent, fx) for s in scenes]
    count_layers = {}
    if "count" in fx:
        for i, s in enumerate(scenes):
            vals = count_values(s["value"]) if s["kind"] == "stat" else None
            if vals:
                count_layers[i] = [scene_layer(s, content, accent, fx, stat_value=v) for v in vals]
    bounds = []
    for L in layers:
        ys = np.where(L[:, :, 3].max(axis=1) > 0)[0]
        bounds.append((ys[0], ys[-1]) if len(ys) else (0, VH))
    trace = None
    if "trace" in fx:
        cname, coords = find_circuit(content)
        if coords:
            trace = trace_path(coords, (380, 300, VW - MX, 690))
            trace_base = np.zeros((VH, VW, 4), np.uint8)
            tp = trace.astype(np.int32).reshape(-1, 1, 2)
            cv2.polylines(trace_base, [tp], True, (255, 255, 255, 150), 6, cv2.LINE_AA)
            laps = max(1, round(total / 9.0))     # număr întreg de ture: bucla rămâne curată
            trace_name = cname
            lab = Image.new("RGBA", (VW, VH), (0, 0, 0, 0))
            ImageDraw.Draw(lab).text((VW - MX, 712), str(cname).upper(), font=font("cond", 40),
                                     fill=(255, 255, 255, 200), anchor="ra")
            la = np.asarray(lab)
            trace_base[la[:, :, 3] > 0] = la[la[:, :, 3] > 0]
    follow = follow_layer(accent) if v2 else None
    SHARP = ("cover", "tease", "hook", "end", "focus")
    g_cover = vgrad([(0, 0.55), (0.2, 1.0), (0.45, 0.95), (0.7, 0.35), (1, 0.12)])
    g_other = vgrad([(0, 0.75), (0.25, 1.0), (1, 0.85)])
    # fundal luminos (ex. mașină albă, cer) sub text alb: umbră adaptivă în zona textului (stânga, mijloc)
    g_cover = g_cover * text_scrim(kb.big)

    # 4) Cadre -> ffmpeg
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{VW}x{VH}",
           "-r", str(FPS), "-i", "-", "-i", str(wav), "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "21", "-pix_fmt", "yuv420p", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
           "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-shortest",
           "-movflags", "+faststart", str(out_path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n_frames = int(total * FPS)
    acc_bgr = tuple(int(c) for c in accent[::-1])
    seg_w = (VW - 2 * MX - 10 * (len(scenes) - 1)) / len(scenes)
    for fi in range(n_frames):
        tt = fi / FPS
        idx = max(i for i, s in enumerate(scenes) if s["start"] <= tt + 1e-6)
        s = scenes[idx]
        local = tt - s["start"]
        # fundal: clar pe copertă, întunecat+blur pe restul, cu tranziție
        sharp_w = 1.0 if s["kind"] in SHARP else 0.0
        if idx >= 1 and scenes[idx - 1]["kind"] in SHARP and s["kind"] not in SHARP and local < 0.35:
            sharp_w = 1 - ease(local / 0.35)
        elif v2 and s["kind"] == "end" and local < 0.35:
            sharp_w = ease(local / 0.35)
        if sharp_w >= 1:
            if s["kind"] == "focus" and focus is not None:
                # camera pleacă din poziția curentă și se apropie de detaliul găsit
                cx0, cy0, z0 = kb.params(s["start"])
                q = ease(min(1.0, local / 1.4))
                fx_, fy_ = focus["c"]
                cx_, cy_, z_ = cx0 + (fx_ - cx0) * q, cy0 + (fy_ - cy0) * q, z0 + (focus["z"] - z0) * q
                frame = kb.frame_at(kb.big, cx_, cy_, z_)
                Mx = kb.matrix(cx_, cy_, z_)
                px_, py_ = Mx @ np.array([fx_, fy_, 1.0])
                call = (int(px_), int(py_), focus["label"], accent, min(1.0, max(0.0, (local - 0.9) / 0.5)))
            else:
                frame = kb.frame(tt, kb.big)
            frame = (frame * (g_other * 0.25 + 0.75 if s["kind"] == "focus" else g_cover)).astype(np.uint8)
            if s["kind"] == "focus" and focus is not None:
                _callout(frame, *call)
        elif sharp_w <= 0:
            frame = kb.frame(tt, kb.dark)
            frame = (frame * g_other).astype(np.uint8)
        else:
            a = (kb.frame(tt, kb.big) * g_cover)
            b = (kb.frame(tt, kb.dark) * g_other)
            frame = (a * sharp_w + b * (1 - sharp_w)).astype(np.uint8)
        # text: intră de jos cu fade, iese cu fade
        a_in = ease(local / (0.25 if v2 else 0.4))
        if v2 and idx == 0:
            a_in = 1.0                       # textul e deja pe ecran în primul cadru
        a_out = min(1.0, (s["dur"] - local) / 0.2) if idx < len(scenes) - 1 else 1.0
        if trace is not None and s["kind"] in ("point", "stat"):
            ta = min(1.0, local / 0.3, (s["dur"] - local) / 0.2)
            _blend(frame, trace_base, max(0.0, ta))
            k = int((tt / total) * laps * len(trace)) % len(trace)
            tail = np.array([trace[(k - j) % len(trace)] for j in range(0, 90, 2)], np.int32)
            for j in range(len(tail) - 1):
                w = max(1, int(10 * (1 - j / len(tail))))
                cv2.line(frame, tuple(tail[j]), tuple(tail[j + 1]), acc_bgr, w, cv2.LINE_AA)
            cv2.circle(frame, tuple(tail[0]), 11, (255, 255, 255), -1, cv2.LINE_AA)
        lay = layers[idx]
        if idx in count_layers:
            cl = count_layers[idx]
            lay = cl[min(len(cl) - 1, int(local / 0.9 * (len(cl) - 1)))]
        reveal = None
        if "build" in fx and s["kind"] in ("point", "stat"):
            y0, y1 = bounds[idx]
            reveal = (y0, y0 + (y1 - y0 + 160) * ease(local / 0.9))
            a_in = 1.0
        _blend(frame, lay, max(0.0, min(a_in, a_out)), dy=int((40 if v2 else 60) * (1 - a_in)), reveal=reveal)
        _blend(frame, chrome, 1.0)
        if follow is not None and s["kind"] == "end":
            fa = min(ease(local / 0.25), (s["dur"] - local - 0.15) / 0.3)
            _blend(frame, follow, max(0.0, min(1.0, fa)), dy=int(30 * (1 - ease(local / 0.25))))
        # bara de progres (segmentată, ca la stories)
        for k in range(len(scenes)):
            if v2 and s["kind"] in ("tease", "hook", "end"):
                break                        # fără bară pe primul/ultimul ecran: bucla nu se vede
            x0 = int(MX + k * (seg_w + 10))
            x1 = int(x0 + seg_w)
            cv2.rectangle(frame, (x0, 100), (x1, 108), (90, 90, 90), -1)
            if k < idx:
                cv2.rectangle(frame, (x0, 100), (x1, 108), acc_bgr, -1)
            elif k == idx:
                px = int(x0 + (x1 - x0) * min(1, local / s["dur"]))
                cv2.rectangle(frame, (x0, 100), (px, 108), acc_bgr, -1)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError("ffmpeg a eșuat")
    return {"duration": round(total, 1), "voice": used_voice, "scenes": len(scenes), "music": music_style,
            "style": "v2" if v2 else "v1", "fx": list(fx),
            "circuit": trace_name if trace is not None else None}


def _dedupe(tags):
    seen, out = set(), []
    for t in tags:
        t = "#" + str(t).lstrip("#").replace(" ", "")
        if t.lower() not in seen and len(t) > 1:
            seen.add(t.lower())
            out.append(t)
    return out


TT_EXTRA = {"F1": ["#Formula1", "#F1News"], "MOTOGP": ["#MotoGPNews", "#Motorcycle"], "WRC": ["#Rally", "#RallyCar"],
            "DAKAR": ["#DakarRally", "#OffRoad"], "WEC": ["#LeMans", "#Endurance"], "FORMULA E": ["#EV"],
            "INDYCAR": ["#Indy500"], "NASCAR": ["#NASCARCup"]}


def tiktok_text(content):
    """Descriere pentru TikTok: scurtă, cu cârligul sus, 5 hashtaguri (seria, subiectul, motorsport)."""
    from .writer import SERIES_TAGS
    hook = (content.get("tease") or content.get("headline") or "").strip()
    body = (content.get("dek") or "").strip()
    if not body:
        cap = re.sub(r"#\S+", "", content.get("caption", "")).strip()
        body = re.split(r"(?<=[.!?])\s", cap, maxsplit=1)[0] if cap else ""
    series_tag = SERIES_TAGS.get(content["series"], "#Racing")
    specific = [h for h in _dedupe(content.get("hashtags", []))
                if h.lower() not in (series_tag.lower(), "#motorsport", "#shorts")][:1]
    tags = _dedupe([series_tag] + TT_EXTRA.get(content["series"], [])[:1] + specific + ["#Motorsport", "#Racing"])[:5]
    tt = (content.get("tiktok") or "").strip()
    if tt:
        lines = [tt]
    else:
        lines = [hook]
        if body and body.lower() != hook.lower():
            lines.append(body)
    pts = [sl.get("body", "").strip() for sl in content.get("slides", [])[:3] if sl.get("body")]
    if pts:                              # pe TikTok nu avem link spre sursă: punem faptele complete în descriere
        lines.append("\n".join(f"▪️ {x}" for x in pts))
    lines.append("Follow for daily motorsport news 🏁\n▶️ YouTube: " + config.YOUTUBE_URL.replace("https://www.", ""))
    if content.get("photo_credit"):
        lines.append(f"📷 {content['photo_credit']}")
    out = "\n\n".join(lines) + "\n\n" + " ".join(tags)
    if len(out) > 2100:                  # limita API TikTok: 2200 caractere (emoji = 2); tăiem din fapte, nu din final
        extra = len(out) - 2100
        lines = [ln if not ln.startswith("▪️") else ln[:max(0, len(ln) - extra - 1)].rsplit(" ", 1)[0] + "…"
                 for ln in lines]
        out = "\n\n".join(lines) + "\n\n" + " ".join(tags)
    return out[:2100]


def x_len(text):
    """Lungimea cum o numără X: emoji și caracterele largi valorează 2."""
    return sum(2 if ord(c) > 0x2000 else 1 for c in text)


def x_text(hook, body, tags, limit=275):
    """Text pentru X (cont fără Premium: max 280 de caractere). Fără linkuri: X le arată mai puțin."""
    tag_line = " ".join(tags[:3])
    hook = hook.strip()
    body = re.sub(r"[ \t]+", " ", (body or "")).strip()
    text = f"{hook}\n\n{body}\n\n{tag_line}" if body else f"{hook}\n\n{tag_line}"
    while x_len(text) > limit and body:
        body = body[:-12].rsplit(" ", 1)[0].rstrip(",;:") + "…" if len(body) > 20 else ""
        text = f"{hook}\n\n{body}\n\n{tag_line}" if body else f"{hook}\n\n{tag_line}"
    while x_len(text) > limit:
        text = text[:-2]
    return text


def x_post_text(content):
    from .writer import SERIES_TAGS
    hook = (content.get("tease") or content.get("headline") or "").strip()
    body = (content.get("dek") or "").strip()
    if body.lower() == hook.lower():
        body = ""
    series_tag = SERIES_TAGS.get(content["series"], "#Racing")
    specific = [h for h in _dedupe(content.get("hashtags", []))
                if h.lower() not in (series_tag.lower(), "#motorsport", "#shorts")][:1]
    return x_text("🏁 " + hook, body, _dedupe([series_tag] + specific + ["#Motorsport"]))


def youtube_texts(content, story):
    """Titlu + descriere pentru YouTube Shorts (fiecare se trimite separat, ca să se copieze ușor)."""
    title = content.get("yt_title") or content["headline"]
    if len(title) > 88:
        title = title[:85] + "…"
    title += " #Shorts"
    from .writer import SERIES_TAGS
    series_tag = SERIES_TAGS.get(content["series"], "#Racing")
    specific = [h for h in _dedupe(content.get("hashtags", []))
                if h.lower() not in (series_tag.lower(), "#motorsport", "#shorts")][:1]
    tags = _dedupe([series_tag] + specific + ["#Motorsport"])     # 3 hashtag-uri sunt suficiente
    desc = content.get("caption", "").strip()
    if content.get("summary_ro"):
        desc += f"\n\n🇷🇴 {content['summary_ro'].strip()}"
    desc += (f"\n\n📲 Follow us for daily motorsport news:"
             f"\n📸 Instagram: {config.INSTAGRAM_URL}"
             f"\n🎵 TikTok: {config.TIKTOK_URL}"
             f"\n📣 Telegram: {config.TELEGRAM_URL}"
             f"\n🦋 Bluesky: {config.BLUESKY_URL}"
             f"\n𝕏 X: {config.X_URL}")
    from .sources import display_source
    sources = sorted({display_source(a) for a in story.articles} - {""}) or ["News"]
    desc += f"\n\n📰 Source: {', '.join(sources)}"
    if content.get("photo_credit"):
        desc += f"\n📷 {content['photo_credit']}"
    desc += "\n\n" + " ".join(tags)
    return title, desc[:4900]

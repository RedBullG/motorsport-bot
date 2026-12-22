"""Traseul și datele circuitelor MotoGP, din API-ul public folosit de motogp.com.

Desenăm noi linia (în stilul nostru) din geometria planului oficial; nu republicăm grafica lor.
"""
import io
import re

import numpy as np
import requests

API = "https://api.motogp.pulselive.com/motogp/v1/events"
UA = {"User-Agent": "motorsport-bot/1.0"}
TRACK_GREY = "#a0a0a0"          # culoarea pistei în planurile oficiale
_CACHE = {}
_SVG = {}


def _events(season):
    if season not in _CACHE:
        r = requests.get(API, params={"seasonYear": season}, headers=UA, timeout=30)
        r.raise_for_status()
        _CACHE[season] = r.json()
    return _CACHE[season]


def _event(season, start):
    for e in _events(season):
        if (e.get("date_start") or "")[:10] == start and e.get("circuit"):
            return e
    return None


def _css(svg_text):
    """Culorile din <style>: {clasă: {'fill': ..., 'stroke': ...}}."""
    out = {}
    for block in re.findall(r"<style[^>]*>(.*?)</style>", svg_text, re.S):
        for sels, body in re.findall(r"([^{}]+)\{([^}]*)\}", block):
            props = dict((k.strip(), v.strip()) for k, v in
                         (p.split(":", 1) for p in body.split(";") if ":" in p))
            for s in sels.split(","):
                s = s.strip()
                if s.startswith("."):
                    out.setdefault(s[1:], {}).update(props)
    return out


def _norm_hex(c):
    c = (c or "").strip().lower()
    if re.fullmatch(r"#[0-9a-f]{3}", c):
        c = "#" + "".join(ch * 2 for ch in c[1:])
    return c


def track_shape(svg_text, n=420):
    """Linia pistei: cel mai lung path gri (#a0a0a0), ca linie sau ca contur umplut."""
    from svgelements import Path
    css = _css(svg_text)
    best, best_len = None, 0
    for tag in re.findall(r"<path\b[^>]*>", svg_text):
        d = re.search(r'\sd="([^"]+)"', tag)
        if not d:
            continue
        props = {}
        for cl in (re.search(r'class="([^"]+)"', tag) or [None, ""])[1].split():
            props.update(css.get(cl, {}))
        for a in ("fill", "stroke"):
            m = re.search(rf'\s{a}="([^"]+)"', tag)
            if m:
                props[a] = m.group(1)
        st = re.search(r'style="([^"]+)"', tag)
        if st:
            props.update(dict((k.strip(), v.strip()) for k, v in
                              (p.split(":", 1) for p in st.group(1).split(";") if ":" in p)))
        if TRACK_GREY not in (_norm_hex(props.get("stroke")), _norm_hex(props.get("fill"))):
            continue
        p = Path(d.group(1))
        L = p.length(error=1e-3)
        if L > best_len:
            best, best_len = (p, _norm_hex(props.get("fill")) == TRACK_GREY), L
    if not best:
        return None
    path, filled = best
    if filled:                                # contur umplut: păstrăm marginea exterioară
        subs = list(path.as_subpaths())
        path = Path(max(subs, key=lambda s: Path(s).length(error=1e-3)))
    pts = np.array([[pt.x, pt.y] for pt in (path.point(t) for t in np.linspace(0, 1, n, endpoint=False))])
    pts -= pts.min(0)
    return pts / max(pts.max(), 1e-9)


def circuit_info(r, season=2027):
    """{'pts', 'name', 'length_km', 'straight_m', 'corners', 'left', 'right'} pentru o etapă MotoGP."""
    ev = _event(season, r["start"])
    if not ev:
        return None
    c = ev["circuit"]
    tracks = c.get("tracks") or []
    t = next((x for x in tracks if x.get("is_active")), tracks[0] if tracks else {})
    info = {"name": c.get("name"), "pts": None}
    try:
        info["length_km"] = round(int(t["lenght"]) / 1000, 2)
    except Exception:
        info["length_km"] = None
    for k_out, k_in in (("straight_m", "longest_straight"), ("left", "left_corners"), ("right", "right_corners")):
        try:
            info[k_out] = int(t[k_in])
        except Exception:
            info[k_out] = None
    info["corners"] = (info["left"] or 0) + (info["right"] or 0) or None
    svg = ((t.get("assets") or {}).get("info") or {}).get("path")
    if svg:
        if svg not in _SVG:
            for attempt in range(3):
                try:
                    _SVG[svg] = track_shape(requests.get(svg, headers=UA, timeout=45).text)
                    break
                except Exception as e:
                    print(f"  [MotoGP] traseul nu a putut fi citit (încercarea {attempt + 1}): {e}")
        info["pts"] = _SVG.get(svg)
    return info

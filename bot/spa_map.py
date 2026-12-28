"""Harta Spa: relieful Ardenilor cu textură de pădure + drumurile reale (OpenStreetMap) desenate pe teren."""
import json

import cv2
import numpy as np

from . import config
from .terrain3d import Terrain

ASSET = config.ROOT / "assets" / "longform"


def spa_terrain():
    T = Terrain(name="dem_spa", palette="ardennes", k=0.22, slope_gain=14)
    tex = T.tex.astype(np.float32)
    rng = np.random.default_rng(5)
    noise = np.zeros(tex.shape[:2], np.float32)
    for sig, w in ((1.2, 0.5), (3.5, 0.35), (12, 0.25)):         # coronamentul pădurii, la mai multe scări
        n = cv2.GaussianBlur(rng.normal(0, 1, tex.shape[:2]).astype(np.float32), (0, 0), sig)
        noise += w * n / (n.std() + 1e-6)
    tex *= (1 + 0.09 * noise)[..., None]
    # poieni/câmpuri: zone mai deschise, galben-verzui
    fields = cv2.GaussianBlur(rng.normal(0, 1, tex.shape[:2]).astype(np.float32), (0, 0), 40)
    fields = np.clip((fields / (fields.std() + 1e-6) - 0.6) * 1.5, 0, 1)
    tex = tex * (1 - 0.35 * fields[..., None]) + np.array((128, 140, 86), np.float32) * 0.35 * fields[..., None]
    # drumurile reale (OSM)
    try:
        ways = json.load(open(ASSET / "osm_spa.json"))
    except Exception:
        ways = []
    roads = np.zeros(tex.shape[:2], np.float32)
    for wy in ways:
        hw = wy["tags"].get("highway")
        if hw == "raceway":
            continue
        pts = np.array([T.px(lo, la) for lo, la in wy["geom"]], np.int32)
        width = 3 if hw in ("primary", "trunk", "secondary") else 2 if hw == "tertiary" else 1
        cv2.polylines(roads, [pts], False, 1.0, width, cv2.LINE_AA)
    roads = cv2.GaussianBlur(roads, (0, 0), 0.6)
    tex = tex * (1 - 0.55 * roads[..., None]) + np.array((205, 200, 188), np.float32) * 0.55 * roads[..., None]
    T.tex = np.clip(tex, 0, 255).astype(np.uint8)
    return T


def layouts():
    L = json.load(open(ASSET / "spa_layouts.json"))
    C = json.load(open(ASSET / "spa_corners.json"))
    return L["old"], L["new"], C

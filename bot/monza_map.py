"""Harta Monza: parcul (pădure, pajiști, clădiri, drumuri) din OpenStreetMap, peste un teren plat,
plus traseele istorice (reconstituite din OSM și din hărțile de epocă; aproximative pentru anii 1922–1954)."""
import json

import cv2
import numpy as np

from . import config
from .terrain3d import Terrain

ASSET = config.ROOT / "assets" / "longform"

LENGTHS = {"road22": "5.5 KM", "oval22": "4.5 KM", "short34": "4.3 KM", "florio35": "6.95 KM", "gp38": "6.3 KM",
           "road55": "5.75 KM", "oval": "4.25 KM", "today": "5.793 KM"}


def _poly(T, geom):
    return np.array([T.px(lo, la) for lo, la in geom], np.int32)


def monza_terrain():
    T = Terrain(name="dem_monza", palette="ardennes", k=0.0, slope_gain=1)
    T.hpos[:] = 0                                            # parcul e practic plat: fără ridicarea reliefului
    h, w = T.tex.shape[:2]
    rng = np.random.default_rng(7)
    tex = np.zeros((h, w, 3), np.float32) + np.array((92, 118, 66), np.float32)      # pajiști
    n = cv2.GaussianBlur(rng.normal(0, 1, (h, w)).astype(np.float32), (0, 0), 30)
    tex *= (1 + 0.06 * n / (n.std() + 1e-6))[..., None]
    try:
        ways = json.load(open(ASSET / "osm_monza.json"))
    except Exception:
        ways = []
    wood = np.zeros((h, w), np.uint8)
    build = np.zeros((h, w), np.uint8)
    water = np.zeros((h, w), np.uint8)
    roads = np.zeros((h, w), np.float32)
    race = np.zeros((h, w), np.float32)
    for wy in ways:
        tg = wy["tags"]
        pts = _poly(T, wy["geom"])
        if len(pts) < 2:
            continue
        closed = len(wy["geom"]) > 3 and wy["geom"][0] == wy["geom"][-1]
        if tg.get("natural") == "wood" or tg.get("landuse") == "forest":
            if closed:
                cv2.fillPoly(wood, [pts], 1)
        elif "building" in tg:
            if closed:
                cv2.fillPoly(build, [pts], 1)
        elif "waterway" in tg:
            cv2.polylines(water, [pts], False, 1, 3)
        elif tg.get("highway") == "raceway":
            cv2.polylines(race, [pts], False, 1.0, 5, cv2.LINE_AA)
        elif "highway" in tg:
            hw = tg["highway"]
            width = 4 if hw in ("primary", "trunk", "secondary") else 3 if hw in ("tertiary", "residential") else 1
            cv2.polylines(roads, [pts], False, 1.0, width, cv2.LINE_AA)
    # pădure: coronament închis, cu textură la mai multe scări
    canopy = np.zeros((h, w), np.float32)
    for sig, wgt in ((1.3, 0.55), (4, 0.35), (14, 0.25)):
        nn = cv2.GaussianBlur(rng.normal(0, 1, (h, w)).astype(np.float32), (0, 0), sig)
        canopy += wgt * nn / (nn.std() + 1e-6)
    wf = cv2.GaussianBlur(wood.astype(np.float32), (0, 0), 1.5)[..., None]
    forest = np.array((40, 66, 36), np.float32) * (1 + 0.14 * canopy)[..., None]
    tex = tex * (1 - wf) + forest * wf
    bf = build.astype(np.float32)[..., None]
    tex = tex * (1 - 0.85 * bf) + np.array((176, 168, 156), np.float32) * 0.85 * bf
    tex = tex * (1 - 0.6 * roads[..., None]) + np.array((196, 192, 182), np.float32) * 0.6 * roads[..., None]
    wt = cv2.GaussianBlur(water.astype(np.float32), (0, 0), 1.0)[..., None]
    tex = tex * (1 - wt) + np.array((70, 110, 130), np.float32) * wt
    rc = cv2.GaussianBlur(race, (0, 0), 0.8)[..., None]
    tex = tex * (1 - 0.7 * rc) + np.array((70, 72, 74), np.float32) * 0.7 * rc   # asfaltul pistelor actuale, discret
    T.tex = np.clip(tex, 0, 255).astype(np.uint8)
    # margine: harta se continuă (oglindit), ca să nu se vadă capătul ei în cadrele largi sau înclinate
    pad = 1000
    T.tex = cv2.copyMakeBorder(T.tex, pad, pad, pad, pad, cv2.BORDER_REFLECT)
    T.hpos = np.zeros(T.tex.shape[:2], np.float32)
    T.H, T.W = T.hpos.shape
    _px = T.px
    T.px = lambda lon, lat: _px(lon, lat) + np.float32(pad)
    return T


def layouts():
    return json.load(open(ASSET / "monza_layouts.json"))

"""Hartă 3D cu relief (date publice AWS Terrain Tiles): cameră înclinată care „zboară” peste teren.
Randare 2.5D rapidă: perspectivă (omografie) + deplasarea pixelilor după altitudine (cv2.remap)."""
import json
import math

import cv2
import numpy as np
from PIL import Image

from . import config

ASSET = config.ROOT / "assets" / "longform"
UP = 2                     # textura e de 2x rezoluția datelor de relief


PALETTES = {
    "desert": [(0, (196, 150, 98)), (300, (214, 170, 112)), (900, (182, 128, 80)), (1600, (150, 98, 64)),
               (2400, (122, 86, 66)), (3200, (170, 160, 156)), (4000, (238, 236, 232))],
    # Ardeni: pădure deasă, poieni
    "ardennes": [(0, (52, 78, 46)), (250, (56, 84, 48)), (380, (66, 96, 54)), (480, (84, 108, 62)),
                 (560, (110, 118, 76)), (640, (138, 134, 104)), (4000, (160, 156, 140))],
    # Alpi în ianuarie: văi verzi-maronii, stâncă, zăpadă de la ~1600 m
    "alps": [(0, (86, 100, 66)), (400, (104, 110, 74)), (900, (122, 116, 86)), (1300, (136, 128, 112)),
             (1600, (176, 176, 176)), (1900, (226, 228, 232)), (4000, (250, 251, 253))],
}


class Terrain:
    def __init__(self, exaggeration=7.0, name="dem_morocco", palette="desert", k=None, slope_gain=6.0):
        meta = json.load(open(ASSET / f"{name}.json"))
        self.meta = meta
        self.palette = PALETTES[palette]
        self.slope_gain = slope_gain
        h = np.asarray(Image.open(ASSET / f"{name}.png")).astype(np.float32) - meta["offset"]
        h = cv2.resize(h, None, fx=UP, fy=UP, interpolation=cv2.INTER_CUBIC)
        self.h = h
        self.land = (h > 0.5).astype(np.float32)
        self.H, self.W = h.shape
        self.tex = self._texture(h)
        # deplasare (pixeli de textură) pe metru de altitudine
        self.k = k if k is not None else exaggeration * UP / 1200.0
        self.hpos = np.clip(h, 0, None)

    # ---- coordonate ----
    def px(self, lon, lat):
        z, m = self.meta["z"], self.meta
        tx = (lon + 180) / 360 * 2 ** z
        r = math.radians(lat)
        ty = (1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * 2 ** z
        return np.array([(tx - m["x0"]) * 256 * UP, (ty - m["y0"]) * 256 * UP], np.float32)

    def height_at(self, p):
        x, y = int(np.clip(p[0], 0, self.W - 1)), int(np.clip(p[1], 0, self.H - 1))
        return float(self.hpos[y, x])

    # ---- textura: deșert hipsometric + umbrire ----
    def _texture(self, h):
        land = h > 0.5
        gy, gx = np.gradient(cv2.GaussianBlur(h, (0, 0), 1.2))
        az, alt = math.radians(315), math.radians(38)
        sx, sy = gx / (110.0), gy / (110.0)                     # ~ metri pe pixel la zoom 7 x2
        slope = np.arctan(np.hypot(sx, sy) * self.slope_gain)
        aspect = np.arctan2(-sx, sy)
        shade = np.sin(alt) * np.cos(slope) + np.cos(alt) * np.sin(slope) * np.cos(az - aspect)
        shade = np.clip(shade, 0, 1)
        stops = self.palette
        hh = np.clip(h, 0, 4000)
        col = np.zeros(h.shape + (3,), np.float32)
        for (h0, c0), (h1, c1) in zip(stops[:-1], stops[1:]):
            m = (hh >= h0) & (hh <= h1)
            t = ((hh - h0) / (h1 - h0))[m][:, None]
            col[m] = np.array(c0) * (1 - t) + np.array(c1) * t
        lit = col * (0.42 + 0.85 * shade[..., None])
        # marea: albastru închis, mai deschis lângă coastă
        dist = cv2.distanceTransform((~land).astype(np.uint8), cv2.DIST_L2, 5)
        sea = np.array((14, 28, 44), np.float32) + np.exp(-dist / 40.0)[..., None] * np.array((22, 48, 62), np.float32)
        tex = np.where(land[..., None], lit, sea)
        # linie de coastă luminoasă
        edge = cv2.morphologyEx(land.astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)).astype(np.float32)
        edge = cv2.GaussianBlur(edge, (0, 0), 1.0)
        tex = tex + edge[..., None] * np.array((60, 70, 70), np.float32)
        return np.clip(tex, 0, 255).astype(np.uint8)

    # ---- camera ----
    def camera_at(self, center, span, tilt=0.55, rot=0.0, out=(1920, 1080)):
        """Ca camera(), dar punctul de teren `center` (cu tot cu relieful lui) ajunge chiar în centrul ecranului."""
        target = np.asarray(center, np.float64)
        c = target.copy()
        for _ in range(4):
            Hm, fwd = self.camera(c, span, tilt, rot, out)
            q = target + fwd * self.height_at(target) * self.k            # punctul ridicat de relief
            g = Hm @ np.array([out[0] / 2, out[1] / 2, 1.0])
            c = c + (q - g[:2] / g[2])
        return self.camera(c, span, tilt, rot, out)

    def camera(self, center, span, tilt=0.55, rot=0.0, out=(1920, 1080)):
        """center = punct de textură în mijlocul ecranului; span = lățimea (px textură) vizibilă jos;
        tilt 0 = de sus, ~0.6 = foarte înclinat. Întoarce omografia ecran -> teren."""
        W, H = out
        near_w = span
        far_w = span * (1 + 2.6 * tilt)
        depth = span * (H / W) * (1 + 2.2 * tilt)
        c, s = math.cos(rot), math.sin(rot)
        fwd = np.array([s, -c], np.float32)          # „înainte” = nord la rot 0
        right = np.array([c, s], np.float32)
        base = np.array(center, np.float32) - fwd * depth * 0.42
        top = base + fwd * depth
        g = np.array([top - right * far_w / 2, top + right * far_w / 2,
                      base + right * near_w / 2, base - right * near_w / 2], np.float32)
        scr = np.array([[0, 0], [W, 0], [W, H], [0, H]], np.float32)
        Hm = cv2.getPerspectiveTransform(scr, g)
        return Hm, fwd

    def render(self, Hm, fwd, out=(1920, 1080)):
        W, H = out
        sw, sh = W // 4, H // 4
        ys, xs = np.mgrid[0:sh, 0:sw].astype(np.float64)
        xs = xs * 4 + 2
        ys = ys * 4 + 2
        pts = np.stack([xs, ys, np.ones_like(xs)], -1) @ Hm.T
        gx, gy = pts[..., 0] / pts[..., 2], pts[..., 1] / pts[..., 2]
        mx = cv2.resize(gx.astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR)
        my = cv2.resize(gy.astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR)
        hv = cv2.remap(self.hpos, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        # relieful „se ridică” spre orizont: pixelul de deasupra arată vârful din fața lui
        d = hv * self.k
        mx2 = (mx - fwd[0] * d).astype(np.float32)
        my2 = (my - fwd[1] * d).astype(np.float32)
        img = cv2.remap(self.tex, mx2, my2, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(14, 28, 44))
        # ceață atmosferică spre orizont
        fog = np.linspace(1, 0, H, dtype=np.float32) ** 2.2
        img = (img.astype(np.float32) * (1 - 0.55 * fog[:, None, None]) +
               np.array((40, 34, 30), np.float32) * 0.55 * fog[:, None, None])
        return np.clip(img, 0, 255).astype(np.uint8)

    def to_screen(self, p, Hm, fwd):
        """Punct de teren -> ecran (ținând cont de ridicarea reliefului)."""
        q = np.array(p, np.float32) + fwd * self.height_at(p) * self.k
        inv = np.linalg.inv(Hm)
        v = inv @ np.array([q[0], q[1], 1.0])
        return v[:2] / v[2]

#!/usr/bin/env python3
"""Motion graphics for the SJTU Minhang campus film.

FROM DATA TO A CAMPUS (intro, global frames 00000-00119)
方寸交大 / A CAMPUS IN MINIATURE (end card, global frames 01320-01409)

Run from the workspace root (or anywhere):

    python3 SJTU_Minhang_Campus/video/motion/make_graphics.py
    python3 SJTU_Minhang_Campus/video/motion/make_graphics.py --mode intro
    python3 SJTU_Minhang_Campus/video/motion/make_graphics.py --mode outro
    python3 SJTU_Minhang_Campus/video/motion/make_graphics.py --mode review

`all` is the default: 210 final 1920x1080 RGB PNG frames, review stills and
the contact sheet.  Only this folder is written.  The generator reads the
campus geometry from ../../source/model_data.json and ../../source/trees.json.
Everything is deterministic (fixed seeds); no network or external imagery.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
from scipy.ndimage import gaussian_filter


HERE = Path(__file__).resolve().parent
CAMPUS_DIR = HERE.parents[1]
SOURCE_DIR = CAMPUS_DIR / "source"
FRAMES_DIR = HERE / "graphics_frames"
REVIEW_DIR = HERE / "review"
CONTACT_PATH = HERE / "graphics_contact.jpg"

W, H = 1920, 1080
FPS = 24
INTRO_START, INTRO_END = 0, 119
OUTRO_START, OUTRO_END = 1320, 1409

SONGTI = "/System/Library/Fonts/Supplemental/Songti.ttc"
HIRAGINO = "/System/Library/Fonts/Hiragino Sans GB.ttc"
AVENIR = "/System/Library/Fonts/Avenir Next.ttc"

# --- palette ---------------------------------------------------------------
INK_0 = (3, 11, 15)
INK_1 = (6, 23, 28)
INK_2 = (13, 43, 48)
DEEP_VOID = (2, 8, 11)
CREAM = (247, 240, 227)
GOLD = (226, 190, 118)
GOLD_LIGHT = (240, 216, 165)
GOLD_DIM = (183, 151, 95)
TEAL = (103, 214, 208)
MINT = (158, 233, 223)
WATER_BLUE = (105, 211, 219)
TERRA = (209, 120, 93)
WARM_GREY = (164, 180, 174)
COOL_GREY = (123, 149, 148)


def rgb(c, a=None):
    if a is None:
        return tuple(c)
    return (int(c[0]), int(c[1]), int(c[2]), int(max(0, min(1, a)) * 255))


def clip01(x):
    return max(0.0, min(1.0, float(x)))


def smoothstep(lo, hi, x):
    if hi == lo:
        return (x >= lo).astype(np.float32) if hasattr(x, "astype") else (0.0 if x < lo else 1.0)
    t = np.clip((x - lo) / (hi - lo), 0.0, 1.0)
    r = t * t * (3.0 - 2.0 * t)
    return float(r) if np.ndim(r) == 0 else r.astype(np.float32)


def ease_out_cubic(x):
    t = clip01(x)
    return 1.0 - (1.0 - t) ** 3


def ease_in_out_cubic(x):
    t = clip01(x)
    return 4 * t * t * t if t < 0.5 else 1 - ((-2 * t + 2) ** 3) / 2


def ease_in_cubic(x):
    t = clip01(x)
    return t * t * t


def ease_out_quint(x):
    t = clip01(x)
    return 1 - (1 - t) ** 5


def lerp(a, b, t):
    return a + (b - a) * t


# --- fonts & text helpers --------------------------------------------------
_FONT_CACHE = {}


def get_font(kind, size, index=0):
    key = (kind, float(size), index)
    if key not in _FONT_CACHE:
        path = {"song": SONGTI, "hira": HIRAGINO, "av": AVENIR}[kind]
        _FONT_CACHE[key] = ImageFont.truetype(path, int(round(size)), index=index)
    return _FONT_CACHE[key]


def tracked_width(text, font, tracking=0.0):
    if not text:
        return 0.0
    return sum(font.getlength(ch) for ch in text) + tracking * max(0, len(text) - 1)


def draw_tracked(draw, x, y_ink_top, text, font, fill, tracking=0.0, align="left", opacity=1.0):
    """Draw text with per-character tracking; y_ink_top is the top of ink.

    Returns the total width.  Intended for the uppercase micro-typography.
    """
    if opacity <= 0.003 or not text:
        return 0.0
    width = tracked_width(text, font, tracking)
    if align == "right":
        x -= width
    elif align == "center":
        x -= width / 2.0
    visible = [ch for ch in text if ch != " "]
    top = min(font.getbbox(ch)[1] for ch in visible) if visible else 0
    cx = x
    f = rgb(fill, opacity if len(fill) == 3 else None)
    for ch in text:
        draw.text((cx, y_ink_top - top), ch, font=font, fill=f)
        cx += font.getlength(ch) + tracking
    return width


def tracked_strip(text, font, fill, tracking, pad=8, opacity=1.0):
    """Tight RGBA strip for a tracked string. Returns (PIL image, x_ink_pad)."""
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    width = tracked_width(text, font, tracking)
    visible = [ch for ch in text if ch != " "]
    top = min(font.getbbox(ch)[1] for ch in visible) if visible else 0
    bottom = max(font.getbbox(ch)[3] for ch in visible) if visible else 0
    h = int(math.ceil(bottom - top)) + 2 * pad
    im = Image.new("RGBA", (int(math.ceil(width)) + 2 * pad, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    draw_tracked(d, pad, pad, text, font, fill, tracking, "left", opacity)
    return im, pad, width, h - 2 * pad


def arr_to_premult(img):
    """PIL RGBA (straight alpha) -> float premult RGB + alpha."""
    a = np.asarray(img.convert("RGBA"), dtype=np.float32) / 255.0
    alpha = a[..., 3].copy()
    prem = a[..., :3] * alpha[..., None]
    return {"p": prem.astype(np.float32), "a": alpha.astype(np.float32)}


def composite_p(canvas, layer, opacity=1.0, origin=(0, 0), use_glow=0.0):
    """Composite {'p','a'(,'g')} (premultiplied, local) onto canvas float [0,1]."""
    if opacity <= 0.0001:
        return
    p = layer["p"]
    a = layer["a"]
    h, w = a.shape
    ox, oy = int(origin[0]), int(origin[1])
    dx0, dy0 = max(0, -ox), max(0, -oy)
    dx1, dy1 = min(w, W - ox), min(h, H - oy)
    if dx1 <= dx0 or dy1 <= dy0:
        return
    sp = p[dy0:dy1, dx0:dx1]
    sa = a[dy0:dy1, dx0:dx1] * opacity
    dest = canvas[oy + dy0 : oy + dy1, ox + dx0 : ox + dx1]
    dest *= 1.0 - sa[..., None]
    dest += sp * opacity
    if use_glow and "g" in layer:
        dest += layer["g"][dy0:dy1, dx0:dx1] * (opacity * use_glow)
    np.clip(dest, 0.0, 1.0, out=dest)


def composite_small(canvas, layer, opacity=1.0, origin=(0, 0), additive=0.0):
    """Like composite_p, clipping a possibly larger layer against the canvas."""
    composite_p(canvas, layer, opacity=opacity, origin=origin, use_glow=additive)


def paste_layer(canvas, img, opacity=1.0, origin=(0, 0)):
    """PIL RGBA -> composite on canvas."""
    composite_p(canvas, arr_to_premult(img), opacity=opacity, origin=origin)


def local_to_layer(img, origin):
    """Wrap small PIL RGBA into premult dict + remember origin."""
    d = arr_to_premult(img)
    d["origin"] = (int(origin[0]), int(origin[1]))
    return d


def make_overlay_full(size=(W, H)):
    return Image.new("RGBA", size, (0, 0, 0, 0))


# --- map geometry helpers --------------------------------------------------
class MapCtx:
    """World (model) coordinates -> supersampled crop pixels."""

    def __init__(self, scale, gx0, gy0, crop, wx_min=-11.95, wy_max=7.87, ss=2):
        self.scale = float(scale)
        self.gx0 = float(gx0)
        self.gy0 = float(gy0)
        self.crop = tuple(int(v) for v in crop)
        self.cx0, self.cy0, self.cx1, self.cy1 = self.crop
        self.w = self.cx1 - self.cx0
        self.h = self.cy1 - self.cy0
        self.wx_min = float(wx_min)
        self.wy_max = float(wy_max)
        self.ss = int(ss)
        self.hw, self.hh = self.w * self.ss, self.h * self.ss

    def g(self, x, y):
        return (
            self.gx0 + (float(x) - self.wx_min) * self.scale,
            self.gy0 + (self.wy_max - float(y)) * self.scale,
        )

    def hp(self, x, y):
        gx, gy = self.g(x, y)
        return ((gx - self.cx0) * self.ss, (gy - self.cy0) * self.ss)

    def hpts(self, pts):
        s = self.ss
        return [self.hp(p[0], p[1]) for p in pts]

    def new_mask(self):
        return Image.new("L", (self.hw, self.hh), 0)

    def new_rgba(self):
        return Image.new("RGBA", (self.hw, self.hh), (0, 0, 0, 0))


def mask_add_solid(layer, mask, color, alpha):
    """Alpha-composite a solid colour through an L mask into a hi-res RGBA layer."""
    if alpha <= 0:
        return
    lut = [int(v * alpha) for v in range(256)]
    tmp = Image.new("RGBA", layer.size, (int(color[0]), int(color[1]), int(color[2]), 0))
    tmp.putalpha(mask.point(lut))
    layer.alpha_composite(tmp)


def fill_polygons_mask(ctx, polygons, holes=True, close=True):
    """Polygons here = list of [exterior, hole...] rings."""
    m = ctx.new_mask()
    d = ImageDraw.Draw(m)
    for poly in polygons:
        rings = poly if (holes and isinstance(poly[0][0], (list, tuple))) else [poly]
        # rings-normalisation: a plain list of points is one exterior ring
        if rings and rings[0] and isinstance(rings[0][0][0], (list, tuple)):
            rings = [rings[0]] if len(rings) == 1 else rings
        # robust normaliser: repeatedly descend through lists whose first child is a ring
        while rings and isinstance(rings[0], list) and rings[0] and isinstance(rings[0][0], list) and rings[0][0] and isinstance(rings[0][0][0], list):
            simplified = []
            for r in rings:
                simplified.append(r[0])
            rings = simplified
        for ri, ring in enumerate(rings):
            if len(ring) < 3:
                continue
            d.polygon(ctx.hpts(ring), fill=255 if ri == 0 else 0)
    return m


def polygon_list_from_ring(ring):
    return [ring]


def text_extent(font, text, tracking=0.0):
    vis = [ch for ch in text if ch != " "]
    if not vis:
        return 0, 0, 0
    top = min(font.getbbox(ch)[1] for ch in vis)
    bottom = max(font.getbbox(ch)[3] for ch in vis)
    return tracked_width(text, font, tracking), top, bottom


# --- display text tiles ----------------------------------------------------
def make_char_tile(ch, font, fill, pad=12):
    """Return an RGBA tile with ink starting at (pad, pad), plus ink size."""
    bbox = font.getbbox(ch)
    iw = int(math.ceil(bbox[2] - bbox[0]))
    ih = int(math.ceil(bbox[3] - bbox[1]))
    tile = Image.new("RGBA", (iw + 2 * pad, ih + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    d.text((pad - bbox[0], pad - bbox[1]), ch, font=font, fill=rgb(fill))
    return tile, iw, ih, bbox


def paste_tile_reveal(layer, tile, dest_xy, ink_wh, pad, progress, opacity=1.0, rise_px=16.0):
    """Reveal a character tile from the baseline upward through a soft clip."""
    e = clip01(progress)
    if e <= 0 or opacity <= 0.002:
        return
    tw, th = tile.size
    iw, ih = ink_wh
    vis_h = int(round((pad + ih) * ease_out_cubic(min(1.0, e * 1.08))))
    vis_h = max(1, min(th, vis_h))
    part = tile.crop((0, th - vis_h, tw, th))
    if opacity < 0.999:
        pa = np.asarray(part, dtype=np.float32).copy()
        pa[..., 3] *= opacity
        part = Image.fromarray(np.clip(pa + 0.5, 0, 255).astype(np.uint8), "RGBA")
    # raise from baseline toward the final position while revealing
    dy = int(round((1.0 - e) * rise_px))
    # tile's bottom stays anchored while the hidden top is cropped
    x = int(round(dest_xy[0] - pad))
    y = int(round(dest_xy[1] - pad + (th - vis_h) + dy))
    # alpha_composite supports negative dest only through crop; tiles are never clipped here
    if x < 0 or y < 0 or x + part.width > layer.width or y + part.height > layer.height:
        tmp = Image.new("RGBA", layer.size, (0, 0, 0, 0))
        tmp.alpha_composite(part, (max(0, x), max(0, y)))
        layer.alpha_composite(tmp)
    else:
        layer.alpha_composite(part, (x, y))


def make_mark_tile(size=46, main=GOLD, accent=TERRA, dim=TEAL):
    """Small bespoke survey mark: diamond, centre dot, soft crosshair."""
    ss = 4
    s = size * ss
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = s / 2
    d.line([(c - 8.8 * ss, c), (c - 3 * ss, c)], fill=rgb(dim, 0.64), width=int(1.1 * ss))
    d.line([(c + 3 * ss, c), (c + 8.8 * ss, c)], fill=rgb(dim, 0.64), width=int(1.1 * ss))
    d.line([(c, c - 8.8 * ss), (c, c - 3 * ss)], fill=rgb(dim, 0.64), width=int(1.1 * ss))
    d.line([(c, c + 3 * ss), (c, c + 8.8 * ss)], fill=rgb(dim, 0.64), width=int(1.1 * ss))
    r = 6.4 * ss
    d.polygon([(c, c - r), (c + r, c), (c, c + r), (c - r, c)], outline=rgb(main, 0.96), width=max(1, int(1.2 * ss)))
    r2 = 2.3 * ss
    d.polygon([(c, c - r2), (c + r2, c), (c, c + r2), (c - r2, c)], fill=rgb(accent, 0.98))
    im = im.resize((size, size), Image.Resampling.LANCZOS)
    a = np.asarray(im, dtype=np.float32) / 255.0
    pa = a[..., :3] * a[..., 3:4]
    out = np.dstack([pa, a[..., 3:4]]) * 255
    return Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8), "RGBA")


def resize_premult_layer(p, a, size):
    """High-res premult arrays -> 1x premult via float resampling."""
    w, h = size
    aa = np.asarray(
        Image.fromarray(a.astype(np.float32), mode="F").resize((w, h), Image.Resampling.LANCZOS),
        dtype=np.float32,
    )
    aa = np.clip(aa, 0.0, 1.0)
    pp = []
    for c in range(3):
        ch = np.asarray(
            Image.fromarray(p[..., c].astype(np.float32), mode="F").resize((w, h), Image.Resampling.LANCZOS),
            dtype=np.float32,
        )
        pp.append(np.clip(ch, 0.0, None))
    pp = np.stack(pp, axis=-1)
    # keep premultiplied luminance physically valid
    pp = np.minimum(pp, aa[..., None] * 1.02)
    return pp.astype(np.float32), aa.astype(np.float32)


def hi_rgba_to_layer(hi, target_size, glow_sigma=4.0, glow_gain=0.35):
    arr = np.asarray(hi, dtype=np.float32) / 255.0
    aa = arr[..., 3]
    pp = arr[..., :3] * aa[..., None]
    p, a = resize_premult_layer(pp, aa, target_size)
    out = {"p": p, "a": a}
    if glow_sigma > 0 and glow_gain > 0:
        g = gaussian_filter(p, sigma=(glow_sigma, glow_sigma, 0), mode="nearest")
        out["g"] = np.clip(g * glow_gain, 0, 1).astype(np.float32)
    return out


def _normalise_rings(item):
    """Return list of rings for a polygon encoded as [exterior, holes...] or a
    single ring (list of points)."""
    if not item:
        return []
    if isinstance(item[0][0], (int, float)):
        return [item]  # plain ring of points
    # item[0] is a ring (list of points)
    if isinstance(item[0][0][0], (int, float)):
        return list(item)  # [ring, ...]
    # overly nested: flatten one layer
    while item and isinstance(item[0][0][0][0], (int, float)):
        item = item[0]
    return list(item)


def _all_rings_for_draw(item, holes=True):
    """Normaliser used by drawing masks. Accepts polygon=[[rings]] etc."""
    out = []
    stack = [item]
    # detect by exact depth of a coordinate pair
    def coords(p):
        return isinstance(p, (list, tuple)) and len(p) >= 2 and isinstance(p[0], (int, float))
    if coords(item):
        return []
    if all(coords(p) for p in item) and item:
        return [item]
    # walk nested lists, collect maximal point lists
    def rec(x):
        if not isinstance(x, list) or not x:
            return
        if all(coords(p) for p in x):
            out.append(x)
        else:
            for y in x:
                rec(y)
    rec(item)
    return out


def draw_polygon_mask(ctx, mask, polygons, fill=255, holes=True, width=None):
    """Flexible polygon drawing. polygons = list of polygon items.
    fill -> draw filled (with optional holes when structure has them); width -> line."""
    d = ImageDraw.Draw(mask)
    for item in polygons:
        rings = _all_rings_for_draw(item)
        if not rings or len(rings[0]) < 3:
            continue
        if width is not None:
            for ring in rings:
                pts = ctx.hpts(ring)
                if len(pts) >= 2:
                    d.line(pts + [pts[0]], fill=fill, width=width, joint="curve")
        else:
            for i, ring in enumerate(rings):
                pts = ctx.hpts(ring)
                if len(pts) >= 3:
                    d.polygon(pts, fill=fill if i == 0 else 0)
    return mask


def brighten_bg_radial(canvas, cx, cy, sx, sy, delta):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    g = np.exp(-(((xx - cx) / sx) ** 2 + ((yy - cy) / sy) ** 2))
    canvas += g[..., None] * np.asarray(delta, dtype=np.float32)[None, None, :]


# ===========================================================================
#  ASSET BUILDER
# ===========================================================================

MAP_SCALE = 43.0
MAP_X0, MAP_Y0 = 806.0, 273.0
MAP_W = 23.9 * MAP_SCALE
MAP_H = 13.49 * MAP_SCALE
MAP_X1, MAP_Y1 = MAP_X0 + MAP_W, MAP_Y0 + MAP_H
MAP_CROP = (760, 220, 1880, 910)  # 1120 x 690
MAP_CW, MAP_CH = MAP_CROP[2] - MAP_CROP[0], MAP_CROP[3] - MAP_CROP[1]

OUT_SCALE = 31.5
OUT_X0, OUT_Y0 = 1130.0, 247.0
OUT_CROP = (1090, 200, 1920, 740)  # 830 x 540
OUT_CW, OUT_CH = OUT_CROP[2] - OUT_CROP[0], OUT_CROP[3] - OUT_CROP[1]

# (start, end) used consistently by the list, map layers and legend.
LAYER_TIMES = {
    "green": (10, 25),
    "roads": (14, 31),
    "water": (17, 34),
    "buildings": (22, 45),
    "trees": (37, 60),
}
LAYER_SWEEP = {
    "green": (0.15, 0.12),
    "roads": (0.08, 0.10),
    "water": (0.02, 0.10),
    "buildings": (-0.055, 0.10),
    "trees": (-0.17, 0.12),
}
LAYER_GLOW = {"green": 0.23, "roads": 0.28, "water": 0.62, "buildings": 0.46, "trees": 0.42}

LANDMARKS = [
    ("01", 11.05, 0.61, "东大门"),
    ("02", 0.34, 1.53, "新图书馆"),
    ("03", -7.72, -0.55, "包玉刚图书馆"),
    ("04", -8.25, -1.50, "思源湖心雕塑"),
    ("05", -8.20, -4.72, "思源门"),
    ("06", -10.75, 6.26, "霍英东体育中心"),
    ("07", 6.94, -4.72, "南大门"),
]

INTRO_REVIEW_FRAMES = [20, 40, 64, 86, 98, 113]
OUTRO_REVIEW_FRAMES = [1324, 1342, 1364, 1384, 1396, 1406]


def _float_rgb(c):
    return np.asarray(c, dtype=np.float32) / 255.0


class GraphicsBuilder:
    def __init__(self, verbose=True):
        t0 = time.time()
        self.verbose = verbose
        self.data = json.loads((SOURCE_DIR / "model_data.json").read_text())
        self.trees = json.loads((SOURCE_DIR / "trees.json").read_text())["trees"]
        self.notes = {}
        self._build_backgrounds()
        self._build_intro_map()
        self._build_outro_map()
        self._build_scaffolds()
        self._build_intro_text_assets()
        self._build_particle_assets()
        if verbose:
            print(f"[assets] built in {time.time() - t0:.1f}s", flush=True)

    # ------------------------------------------------------------------ bg
    def _build_backgrounds(self):
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        xn, yn = xx / (W - 1), yy / (H - 1)

        # intro: very deep ink-blue, lifting to blue-green under the map
        b = np.empty((H, W, 3), dtype=np.float32)
        b[:] = _float_rgb(INK_0)
        t = smoothstep(0.02, 0.94, 0.62 * xn + 0.30 * yn + 0.10)
        b += t[..., None] * (np.array([5.0, 17.0, 17.0]) / 255.0)[None, None, :]
        brighten_bg_radial(b, 1315, 545, 620, 430, [0.015, 0.060, 0.055])
        brighten_bg_radial(b, 1640, 260, 490, 320, [0.010, 0.030, 0.030])
        brighten_bg_radial(b, 330, 880, 560, 330, [0.058, 0.034, 0.016])
        brighten_bg_radial(b, 1480, 880, 480, 235, [0.036, 0.023, 0.010])
        rho = np.sqrt(((xx - 960) / 1180.0) ** 2 + ((yy - 540) / 720.0) ** 2)
        vig = 1.0 - 0.47 * np.power(np.clip(rho, 0, 1.2) / 1.2, 1.55)
        b *= vig[..., None]
        # very low-amplitude, large-scale tonal paper variation (keeps gradients alive)
        rng = np.random.default_rng(1409)
        coarse = rng.normal(0, 1, (14, 24)).astype(np.float32)
        ci = Image.fromarray(coarse, mode="F").resize((W, H), Image.Resampling.BICUBIC)
        b += (np.asarray(ci, dtype=np.float32) * 0.0022)[..., None]
        self.intro_bg = np.clip(b, 0, 1).astype(np.float32)

        # outro: ink-teal toward warm umber on the lower right
        b2 = np.empty((H, W, 3), dtype=np.float32)
        b2[:] = _float_rgb((3, 12, 15))
        t2 = smoothstep(0.00, 0.88, 0.58 * xn + 0.44 * yn + 0.02)
        b2 += t2[..., None] * (np.array([6.0, 18.0, 16.0]) / 255.0)[None, None, :]
        brighten_bg_radial(b2, 505, 365, 650, 440, [0.012, 0.045, 0.042])
        brighten_bg_radial(b2, 1660, 760, 640, 430, [0.106, 0.058, 0.021])
        brighten_bg_radial(b2, 1300, 470, 410, 300, [0.022, 0.016, 0.005])
        rho2 = np.sqrt(((xx - 960) / 1160.0) ** 2 + ((yy - 540) / 710.0) ** 2)
        vig2 = 1.0 - 0.42 * np.power(np.clip(rho2, 0, 1.2) / 1.2, 1.5)
        b2 *= vig2[..., None]
        coarse2 = Image.fromarray(rng.normal(0, 1, (14, 24)).astype(np.float32), mode="F").resize((W, H), Image.Resampling.BICUBIC)
        b2 += (np.asarray(coarse2, dtype=np.float32) * 0.0024)[..., None]
        # fixed faint rings behind the map; dynamic rings are added per frame
        self._add_static_ring(b2, 1488, 462, 382, _float_rgb(GOLD) * 0.065, 1.0)
        self._add_static_ring(b2, 1488, 462, 474, _float_rgb(GOLD) * 0.040, 1.0)
        self.outro_bg = np.clip(b2, 0, 1).astype(np.float32)

    @staticmethod
    def _add_static_ring(canvas, cx, cy, r, color_f, width=1.0):
        pad = 8
        x0, x1 = max(0, int(cx - r - pad)), min(W, int(cx + r + pad) + 1)
        y0, y1 = max(0, int(cy - r - pad)), min(H, int(cy + r + pad) + 1)
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
        line = np.exp(-(((d - r) / width) ** 2))
        canvas[y0:y1, x0:x1] += line[..., None] * color_f[None, None, :]

    # ------------------------------------------------------------ scaffolds
    def _build_scaffolds(self):
        # Intro scaffold: 48px minor / 192px major blueprint grid + registration
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for x in range(48, W, 48):
            if x % 192:
                d.line([(x, 0), (x, H)], fill=rgb((120, 188, 182), 0.036), width=1)
        for y in range(48, H, 48):
            if y % 192:
                d.line([(0, y), (W, y)], fill=rgb((120, 188, 182), 0.036), width=1)
        for x in range(0, W + 1, 192):
            d.line([(x, 0), (x, H)], fill=rgb((130, 199, 191), 0.070), width=1)
        for y in range(0, H + 1, 192):
            d.line([(0, y), (W, y)], fill=rgb((130, 199, 191), 0.070), width=1)
        for x in range(96, W, 192):
            for y in range(96, H, 192):
                d.line([(x - 3, y), (x + 3, y)], fill=rgb((184, 218, 203), 0.20), width=1)
                d.line([(x, y - 3), (x, y + 3)], fill=rgb((184, 218, 203), 0.20), width=1)
        # margin rulers
        for mx in (70, W - 70):
            d.line([(mx, 160), (mx, 920)], fill=rgb((132, 187, 180), 0.18), width=1)
            for i, ty in enumerate(range(160, 921, 18)):
                ln = 10 if i % 5 == 0 else 5
                d.line([(mx - ln, ty), (mx, ty)], fill=rgb((150, 199, 190), 0.20 if i % 5 == 0 else 0.11), width=1)
        # registration marks near the sheet corners
        for cx, cy in ((116, 108), (1804, 108), (116, 1000), (1804, 1000)):
            d.line([(cx - 7, cy), (cx + 7, cy)], fill=rgb((223, 190, 127), 0.42), width=1)
            d.line([(cx, cy - 7), (cx, cy + 7)], fill=rgb((223, 190, 127), 0.42), width=1)
        self.intro_scaffold = arr_to_premult(im)

        # Outro scaffold: quieter, warmer grid
        im2 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im2)
        for x in range(48, W, 48):
            if x % 192:
                d.line([(x, 0), (x, H)], fill=rgb((220, 189, 133), 0.026), width=1)
        for y in range(48, H, 48):
            if y % 192:
                d.line([(0, y), (W, y)], fill=rgb((220, 189, 133), 0.026), width=1)
        for x in range(0, W + 1, 192):
            d.line([(x, 0), (x, H)], fill=rgb((229, 204, 157), 0.052), width=1)
        for y in range(0, H + 1, 192):
            d.line([(0, y), (W, y)], fill=rgb((229, 204, 157), 0.052), width=1)
        for x in range(96, W, 384):
            for y in range(96, H, 384):
                d.line([(x - 5, y), (x + 5, y)], fill=rgb((233, 206, 154), 0.20), width=1)
                d.line([(x, y - 5), (x, y + 5)], fill=rgb((233, 206, 154), 0.20), width=1)
        # diagonals / survey arcs as barely-there construction lines
        d.line([(1090, 109), (1530, 820)], fill=rgb((226, 198, 144), 0.035), width=1)
        d.line([(1080, 740), (1900, 200)], fill=rgb((226, 198, 144), 0.030), width=1)
        self.outro_scaffold = arr_to_premult(im2)

    # -------------------------------------------------------- intro map art
    def _build_intro_map(self):
        ctx = MapCtx(MAP_SCALE, MAP_X0, MAP_Y0, MAP_CROP, ss=2)
        self.ictx = ctx
        D = self.data
        layers = {}

        # --- green: soft plan-area washes, thin pale sage edges
        hi = ctx.new_rgba()
        for cls, col, al, ocol, oal, width in [
            ("grass", (34, 102, 83), 0.30, (110, 179, 148), 0.46, 2),
            ("wood", (40, 112, 88), 0.35, (127, 197, 163), 0.42, 2),
            ("farm", (119, 111, 66), 0.20, (187, 167, 103), 0.32, 2),
        ]:
            m = ctx.new_mask()
            draw_polygon_mask(ctx, m, D["green"][cls], fill=255)
            mask_add_solid(hi, m, col, al)
            om = ctx.new_mask()
            draw_polygon_mask(ctx, om, D["green"][cls], width=width)
            mask_add_solid(hi, om, ocol, oal)
        layers["green"] = hi_rgba_to_layer(hi, (ctx.w, ctx.h), 5.0, 0.25)

        # --- water: cool, luminous pools with clipped ripple dashes
        hi = ctx.new_rgba()
        wm = ctx.new_mask()
        draw_polygon_mask(ctx, wm, D["water"], fill=255)
        mask_add_solid(hi, wm, (61, 168, 184), 0.70)
        # inner brighter wash
        inner = wm.filter(ImageFilter.GaussianBlur(3.0))
        # (kept subtle so the water reads as data, not a satellite photo)
        rip = ctx.new_mask()
        rd = ImageDraw.Draw(rip)
        rng = np.random.default_rng(949)
        for _ in range(190):
            gx = rng.uniform(MAP_X0, MAP_X1)
            gy = rng.uniform(MAP_Y0, MAP_Y1)
            ln = int(rng.integers(9, 34))
            x0, y0 = int((gx - ctx.cx0) * 2), int((gy - ctx.cy0) * 2)
            rd.line([(x0, y0), (x0 + ln, y0)], fill=255, width=2)
        rip = ImageChops.multiply(rip, wm)
        mask_add_solid(hi, rip, (166, 239, 234), 0.32)
        om = ctx.new_mask()
        draw_polygon_mask(ctx, om, D["water"], width=4)
        mask_add_solid(hi, om, (137, 234, 224), 0.92)
        om2 = ctx.new_mask()
        draw_polygon_mask(ctx, om2, D["water"], width=2)
        mask_add_solid(hi, om2, (178, 247, 237), 0.58)
        layers["water"] = hi_rgba_to_layer(hi, (ctx.w, ctx.h), 6.5, 0.66)

        # --- roads: warm-gold ribbons, arterial brightest
        hi = ctx.new_rgba()
        for cls, col, af, ocol, oa, width in [
            ("path", (196, 171, 120), 0.10, (215, 186, 131), 0.27, 1),
            ("lane", (204, 177, 121), 0.15, (224, 193, 134), 0.42, 2),
            ("local", (211, 181, 121), 0.20, (232, 200, 140), 0.58, 2),
            ("arterial", (226, 191, 124), 0.30, (244, 214, 159), 0.84, 3),
        ]:
            polys = D["roads"][cls]
            m = ctx.new_mask()
            draw_polygon_mask(ctx, m, polys, fill=255)
            mask_add_solid(hi, m, col, af)
            om = ctx.new_mask()
            draw_polygon_mask(ctx, om, polys, width=width)
            mask_add_solid(hi, om, ocol, oa)
        layers["roads"] = hi_rgba_to_layer(hi, (ctx.w, ctx.h), 4.0, 0.24)

        # --- buildings: translucent plan fills and crisp warm outlines
        hi = ctx.new_rgba()
        cat_style = {
            "academic": ((189, 145, 80), 0.26, (237, 203, 140), 0.84),
            "living": ((190, 112, 80), 0.30, (232, 164, 123), 0.82),
            "public": ((75, 165, 163), 0.27, (155, 230, 219), 0.86),
        }
        for cat, (fc, fa, oc, oa) in cat_style.items():
            polys = [b for b in D["buildings"] if b.get("category", "academic") == cat]
            flat = []
            for b in polys:
                flat.extend(b.get("polygons", []))
            if not flat:
                continue
            m = ctx.new_mask()
            draw_polygon_mask(ctx, m, flat, fill=255)
            mask_add_solid(hi, m, fc, fa)
            om = ctx.new_mask()
            draw_polygon_mask(ctx, om, flat, width=3 if cat == "public" else 2)
            mask_add_solid(hi, om, oc, oa)
        # the five hand-made footprints (in the source they are not in the
        # 266 OSM-building list): draw them a touch brighter
        for fid, cf in D.get("custom_footprints", {}).items():
            polys = cf.get("rings", [])
            if not polys:
                continue
            m = ctx.new_mask()
            draw_polygon_mask(ctx, m, polys, fill=255)
            mask_add_solid(hi, m, (222, 160, 108), 0.30)
            om = ctx.new_mask()
            draw_polygon_mask(ctx, om, polys, width=3)
            mask_add_solid(hi, om, (249, 209, 158), 0.90)
        layers["buildings"] = hi_rgba_to_layer(hi, (ctx.w, ctx.h), 4.5, 0.46)

        # --- trees: 949 authored point trees, tinted by species
        hi = ctx.new_rgba()
        kind_style = {
            "deep": ((69, 173, 148), 0.80),
            "sage": ((105, 196, 164), 0.76),
            "light": ((157, 225, 190), 0.82),
            "gold": ((236, 200, 127), 0.95),
            "cherry": ((226, 146, 119), 0.96),
        }
        for kind, (col, al) in kind_style.items():
            m = ctx.new_mask()
            md = ImageDraw.Draw(m)
            for tr in self.trees:
                if tr.get("kind") != kind:
                    continue
                px, py = ctx.hp(tr["x"], tr["y"])
                rad = (1.38 + 0.66 * float(tr.get("size", 1.0))) * ctx.ss
                md.ellipse([px - rad, py - rad, px + rad, py + rad], fill=255)
            mask_add_solid(hi, m, col, al)
        layers["trees"] = hi_rgba_to_layer(hi, (ctx.w, ctx.h), 3.0, 0.42)
        self.layers = layers
        self.map_xnorm = np.clip(
            (np.arange(MAP_CW, dtype=np.float32)[None, :] + MAP_CROP[0] - MAP_X0) / MAP_W,
            0.0,
            1.0,
        ) * np.ones((MAP_CH, 1), dtype=np.float32)

        # --- boundary layer and dynamic draw geometry
        self.boundary_hi_pts = [ctx.hp(p[0], p[1]) for p in D["boundary"]]
        hi = ctx.new_rgba()
        m = ctx.new_mask()
        d = ImageDraw.Draw(m)
        pts = self.boundary_hi_pts
        d.line(pts + [pts[0]], fill=255, width=5, joint="curve")
        mask_add_solid(hi, m, (153, 236, 224), 0.96)
        vm = ctx.new_mask()
        dv = ImageDraw.Draw(vm)
        for px, py in pts:
            dv.ellipse([px - 6, py - 6, px + 6, py + 6], fill=255)
        mask_add_solid(hi, vm, (244, 210, 150), 0.95)
        self.boundary_full = hi_rgba_to_layer(hi, (ctx.w, ctx.h), 4.0, 0.95)
        self.boundary_cum = [0.0]
        for i in range(1, len(pts) + 1):
            a, b = pts[i - 1], pts[i % len(pts)]
            self.boundary_cum.append(self.boundary_cum[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
        self.boundary_total = self.boundary_cum[-1]

        # --- inside-map blueprint grid, border and gold corner brackets
        hi = ctx.new_rgba()
        d = ImageDraw.Draw(hi)
        for wx in range(-10, 11, 2):
            px, _ = ctx.hp(wx, 0)
            d.line([(px, (MAP_Y0 - ctx.cy0) * 2), (px, (MAP_Y1 - ctx.cy0) * 2)],
                   fill=rgb((112, 190, 182), 0.060), width=2)
        for wy in range(-4, 7, 2):
            _, py = ctx.hp(0, wy)
            d.line([((MAP_X0 - ctx.cx0) * 2, py), ((MAP_X1 - ctx.cx0) * 2, py)],
                   fill=rgb((112, 190, 182), 0.060), width=2)
        # perimeter ticks
        for wx in range(-10, 11):
            px, py0 = ctx.hp(wx, 7.87)
            py1 = py0 - 5 * 2
            d.line([(px, py0 - 2), (px, py1)], fill=rgb((167, 209, 198), 0.36), width=2)
        # framed border + corner brackets
        bx0, by0, bx1, by1 = (MAP_X0 - ctx.cx0) * 2, (MAP_Y0 - ctx.cy0) * 2, (MAP_X1 - ctx.cx0) * 2, (MAP_Y1 - ctx.cy0) * 2
        margin = 16 * 2
        fx0, fy0, fx1, fy1 = bx0 - margin, by0 - margin, bx1 + margin, by1 + margin
        d.rectangle([fx0, fy0, fx1, fy1], outline=rgb((143, 183, 173), 0.16), width=2)
        L = 22 * 2
        for cx_, cy_, sx_, sy_ in [(fx0, fy0, 1, 1), (fx1, fy0, -1, 1), (fx0, fy1, 1, -1), (fx1, fy1, -1, -1)]:
            d.line([(cx_, cy_), (cx_ + sx_ * L, cy_)], fill=rgb(GOLD, 0.68), width=4)
            d.line([(cx_, cy_), (cx_, cy_ + sy_ * L)], fill=rgb(GOLD, 0.68), width=4)
        self.map_scaffold = hi_rgba_to_layer(hi, (ctx.w, ctx.h), 1.0, 0.0)

        # --- landmark badges (seven real anchors) and map callouts
        self._build_landmark_overlay()
        self._build_map_callouts()

    def _build_landmark_overlay(self):
        ctx = self.ictx
        ss = 2
        w, h = ctx.w, ctx.h
        hi = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(hi)
        for idx, wx, wy, nm in LANDMARKS:
            gx, gy = ctx.g(wx, wy)
            px, py = (gx - ctx.cx0) * ss, (gy - ctx.cy0) * ss
            r = 13.5 * ss
            # dark backing so the numeral remains readable over dense linework
            d.ellipse([px - r, py - r, px + r, py + r], fill=rgb((5, 21, 25), 0.92), outline=rgb(GOLD, 0.94), width=3)
            d.ellipse([px - 3 * ss, py - 3 * ss, px + 3 * ss, py + 3 * ss], fill=rgb(TERRA, 0.96))
            # number above-right, on a tiny plinth-like halo
            f = get_font("av", 10.5 * ss, 2)
            label = idx
            tw = f.getlength(label)
            tx, ty = px + r * 0.72, py - r * 1.24
            bbox = f.getbbox(label)
            d.rectangle([tx - 3, ty - 2, tx + tw + 3, ty + (bbox[3] - bbox[1]) + 2], fill=rgb((4, 17, 21), 0.72))
            d.text((tx, ty - bbox[1]), label, font=f, fill=rgb(GOLD_LIGHT, 0.96))
        # down to 1x and keep as premult
        hi1 = hi.resize((w, h), Image.Resampling.LANCZOS)
        self.landmark_layer = arr_to_premult(hi1)
        self.landmark_layer["origin"] = (ctx.cx0, ctx.cy0)

    def _build_map_callouts(self):
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        f_cn = get_font("hira", 12.5, 2)
        f_en = get_font("av", 9.0, 2)
        # two lake callouts + East Gate, all anchored on real data positions
        callouts = [
            (-8.25, -1.50, "思源湖", "SIYUAN LAKE", -48, 76, "left"),
            (6.35, -0.28, "致远湖", "ZHIYUAN LAKE", -44, -82, "left"),
            (11.06, 0.61, "东大门", "EAST GATE", -130, -78, "left"),
        ]
        for wx, wy, cn, en, dx, dy, align in callouts:
            gx, gy = self.ictx.g(wx, wy)
            tx, ty = gx + dx, gy + dy
            # label box size
            cw = tracked_width(cn, f_cn, 1.0)
            ew = tracked_width(en, f_en, 1.4)
            bw = max(cw, ew) + 18
            box = [tx - 8, ty - 7, tx + bw, ty + 31]
            # leader line from marker to label box
            lx = tx + 2 if dx >= 0 else tx + bw - 2
            anchor = (gx, gy)
            d.line([anchor, (lx, ty + 12)], fill=rgb(GOLD, 0.55), width=1)
            d.ellipse([anchor[0] - 3, anchor[1] - 3, anchor[0] + 3, anchor[1] + 3], fill=rgb(GOLD, 0.95))
            d.rectangle(box, fill=rgb((4, 18, 22), 0.78), outline=rgb((117, 156, 149), 0.32), width=1)
            draw_tracked(d, tx + 2, ty, cn, f_cn, CREAM, 1.0, opacity=0.94)
            draw_tracked(d, tx + 2, ty + 16, en, f_en, GOLD_LIGHT, 1.4, opacity=0.86)
        self.callout_layer = arr_to_premult(im)

    # -------------------------------------------------------- outro map art
    def _build_outro_map(self):
        D = self.data
        ctx = MapCtx(OUT_SCALE, OUT_X0, OUT_Y0, OUT_CROP, ss=2)
        self.octx = ctx
        hi = ctx.new_rgba()
        # muted sage & forest washes
        for cls, col, al, oc, oa in [
            ("grass", (43, 107, 87), 0.13, (113, 181, 145), 0.21),
            ("wood", (55, 119, 93), 0.16, (122, 185, 151), 0.20),
            ("farm", (128, 110, 67), 0.08, (186, 163, 104), 0.16),
        ]:
            m = ctx.new_mask()
            draw_polygon_mask(ctx, m, D["green"][cls], fill=255)
            mask_add_solid(hi, m, col, al)
            om = ctx.new_mask()
            draw_polygon_mask(ctx, om, D["green"][cls], width=2)
            mask_add_solid(hi, om, oc, oa)
        # cool water
        wm = ctx.new_mask()
        draw_polygon_mask(ctx, wm, D["water"], fill=255)
        mask_add_solid(hi, wm, (65, 170, 184), 0.26)
        om = ctx.new_mask()
        draw_polygon_mask(ctx, om, D["water"], width=3)
        mask_add_solid(hi, om, (130, 228, 216), 0.55)
        # road network, very quiet gold
        for cls, oa, width in [("path", 0.13, 1), ("lane", 0.19, 2), ("local", 0.25, 2), ("arterial", 0.38, 3)]:
            polys = D["roads"][cls]
            m = ctx.new_mask()
            draw_polygon_mask(ctx, m, polys, fill=255)
            mask_add_solid(hi, m, (205, 174, 112), 0.06)
            om = ctx.new_mask()
            draw_polygon_mask(ctx, om, polys, width=width)
            mask_add_solid(hi, om, (223, 192, 133), oa)
        # building footprints: gold hairlines, minimal fill
        bflat = []
        for b in D["buildings"]:
            bflat.extend(b.get("polygons", []))
        m = ctx.new_mask()
        draw_polygon_mask(ctx, m, bflat, fill=255)
        mask_add_solid(hi, m, (212, 170, 95), 0.085)
        om = ctx.new_mask()
        draw_polygon_mask(ctx, om, bflat, width=2)
        mask_add_solid(hi, om, (235, 201, 135), 0.55)
        for fid, cf in D.get("custom_footprints", {}).items():
            if cf.get("rings"):
                om = ctx.new_mask()
                draw_polygon_mask(ctx, om, cf["rings"], width=3)
                mask_add_solid(hi, om, (244, 209, 150), 0.70)
        # tree stipple
        tm = ctx.new_mask()
        td = ImageDraw.Draw(tm)
        for tr in self.trees:
            px, py = ctx.hp(tr["x"], tr["y"])
            rad = 1.05 + 0.38 * float(tr.get("size", 1.0))
            td.ellipse([px - rad, py - rad, px + rad, py + rad], fill=255)
        mask_add_solid(hi, tm, (225, 190, 121), 0.38)
        # boundary: final gold survey line
        bp = [ctx.hp(p[0], p[1]) for p in D["boundary"]]
        bm = ctx.new_mask()
        ImageDraw.Draw(bm).line(bp + [bp[0]], fill=255, width=4, joint="curve")
        mask_add_solid(hi, bm, (242, 212, 153), 0.94)
        vm = ctx.new_mask()
        vd = ImageDraw.Draw(vm)
        for px, py in bp:
            vd.ellipse([px - 5, py - 5, px + 5, py + 5], fill=255)
        mask_add_solid(hi, vm, (246, 218, 164), 0.96)

        layer = hi_rgba_to_layer(hi, (ctx.w, ctx.h), 4.0, 0.50)
        # soft edge fade so the schematic melts into the background
        yy, xx = np.mgrid[0 : ctx.h, 0 : ctx.w].astype(np.float32)
        edge = np.minimum.reduce([xx - 10, (ctx.w - 1 - xx) - 22, yy - 8, (ctx.h - 1 - yy) - 14])
        edge = np.clip(edge / 72.0, 0, 1)
        edge = edge * edge * (3 - 2 * edge)
        layer["a"] *= edge
        layer["p"] *= edge[..., None]
        if "g" in layer:
            layer["g"] *= edge[..., None]
        self.outro_map_layer = layer
        self.outro_map_origin = (ctx.cx0, ctx.cy0)
        self.outro_map_bounds = (OUT_X0, OUT_Y0, OUT_X0 + 23.9 * OUT_SCALE, OUT_Y0 + 13.49 * OUT_SCALE)

    # ------------------------------------------------------ text assets
    @staticmethod
    def _strip_piece(text, kind, size, index, fill, tracking=0.0, pad=10, opacity=1.0):
        f = get_font(kind, size, index)
        im, pad, width, ih = tracked_strip(text, f, fill, tracking, pad=pad, opacity=opacity)
        return {"img": im, "pad": pad, "w": width, "h": ih}

    @staticmethod
    def _layer_from_piece(piece, x, y_ink_top, opacity=1.0):
        layer = arr_to_premult(piece["img"]) if "img" in piece else piece
        return layer

    def _build_intro_text_assets(self):
        # --- HUD overlay (top labels, footer, emblem)
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        mark = make_mark_tile(42)
        im.alpha_composite(mark, (120 - 21, 84 - 21))
        draw_tracked(d, 148, 77, "A CAMPUS IN MINIATURE", get_font("av", 15, 2), GOLD, 3.1, opacity=0.95)
        draw_tracked(d, 1804, 77, "SJTU  ·  MINHANG   /   STUDY 01   /   MMXXVI",
                     get_font("av", 12.5, 5), WARM_GREY, 2.35, "right", 0.75)
        d.line([(116, 108), (1804, 108)], fill=rgb((129, 181, 173), 0.16), width=1)
        d.line([(116, 1000), (1804, 1000)], fill=rgb((129, 181, 173), 0.16), width=1)
        draw_tracked(d, 116, 1018, "上海交通大学 · 闵行校区   /   立体沙盘漫游短片   /   2026",
                     get_font("hira", 15.5, 0), WARM_GREY, 0.45, opacity=0.74)
        draw_tracked(d, 1804, 1018, "N 31.0274°   ·   E 121.4320°   ·   MMXXVI",
                     get_font("av", 11.5, 5), WARM_GREY, 2.0, "right", 0.54)
        self.intro_hud = arr_to_premult(im)

        # --- map header strip
        mh = Image.new("RGBA", (1060, 52), (0, 0, 0, 0))
        dm = ImageDraw.Draw(mh)
        draw_tracked(dm, 20, 6, "FIG. 01   /   CAMPUS GEOMETRY   /   MODEL DATUM", get_font("av", 12.5, 2),
                     GOLD, 2.3, opacity=0.92)
        draw_tracked(dm, 1040, 6, "N 31.0274°   ·   E 121.4320°", get_font("av", 12.5, 5),
                     WARM_GREY, 2.0, "right", 0.82)
        dm.line([(20, 32), (1040, 32)], fill=rgb((131, 185, 176), 0.25), width=1)
        for tx in (20, 275, 530, 785, 1040):
            dm.line([(tx, 30), (tx, 36)], fill=rgb((211, 195, 155), 0.56), width=1)
        self.intro_map_header = local_to_layer(mh, (786, 188))

        # --- title piece metrics
        self.intro_title = []
        f_title = get_font("song", 102, 0)
        for line, chars, base_x, top, tracking, color in [
            (0, "上海交通大学", 120, 318, 4.0, CREAM),
            (1, "闵行校区", 120, 438, 8.0, CREAM),
        ]:
            for i, ch in enumerate(chars):
                tile, iw, ih, bbox = make_char_tile(ch, f_title, color, pad=12)
                self.intro_title.append({
                    "line": line, "i": i, "x": base_x + i * (f_title.getlength(ch) + tracking),
                    "y": top, "tile": tile, "iw": iw, "ih": ih, "pad": 12,
                })
        # intro small text strips
        self.intro_kicker = self._strip_piece("SHANGHAI JIAO TONG UNIVERSITY  ·  MINHANG CAMPUS",
                                              "av", 16, 2, GOLD, 3.15, opacity=0.94)
        self.intro_subtitle = self._strip_piece("方寸之间，看见交大", "song", 37, 1, CREAM, 1.1, opacity=0.96)
        self.intro_eng = self._strip_piece("FROM REAL DATA TO A LIVING CAMPUS   /   A CAMPUS IN MINIATURE",
                                           "av", 13, 5, WARM_GREY, 2.9, opacity=0.84)
        self.intro_title_origin = (80, 250)
        self.intro_title_size = (760, 500)

        # --- outro static HUD
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        mark = make_mark_tile(42)
        im.alpha_composite(mark, (126 - 21, 84 - 21))
        draw_tracked(d, 152, 78, "SHANGHAI JIAO TONG UNIVERSITY  ·  MINHANG CAMPUS",
                     get_font("av", 15, 2), GOLD, 3.0, opacity=0.95)
        draw_tracked(d, 1806, 78, "A CAMPUS IN MINIATURE  /  MMXXVI", get_font("av", 12.5, 5),
                     WARM_GREY, 2.2, "right", 0.72)
        d.line([(132, 112), (1806, 112)], fill=rgb((226, 194, 134), 0.17), width=1)
        d.line([(132, 842), (1806, 842)], fill=rgb((226, 194, 134), 0.17), width=1)
        draw_tracked(d, 132, 984, "A FILM INSIDE THE MODEL   /   AN UNOFFICIAL CAMPUS FILM",
                     get_font("av", 11.5, 5), WARM_GREY, 2.1, opacity=0.58)
        draw_tracked(d, 1130, 694, "FIG. 02   /   BOUNDARY TRACE   ·   43 NODES   ·   N 31.0274°  E 121.4320°",
                     get_font("av", 10.0, 2), WARM_GREY, 1.75, opacity=0.56)
        self.outro_hud = arr_to_premult(im)
        # credits are stored separately so they can fade in last (0.6s)
        f_c1 = get_font("av", 13.6, 2)
        c1 = "266 BUILDING FOOTPRINTS  ·  7 HANDCRAFTED LANDMARKS  ·  949 TREES  ·  ONE CAMPUS"
        f_c2 = get_font("av", 11.4, 5)
        c2 = "DATA © OPENSTREETMAP CONTRIBUTORS (ODbL)  ·  MODEL & FILM 2026"
        cred = Image.new("RGBA", (W, 110), (0, 0, 0, 0))
        dc = ImageDraw.Draw(cred)
        draw_tracked(dc, 960, 24, c1, f_c1, CREAM, 1.9, "center", 0.88)
        draw_tracked(dc, 960, 54, c2, f_c2, WARM_GREY, 1.7, "center", 0.70)
        self.outro_credits = local_to_layer(cred, (0, 834))

        # outro local title pieces
        self.outro_title = []
        f_big = get_font("song", 224, 0)
        for i, ch in enumerate("方寸交大"):
            color = CREAM if i < 2 else (234, 205, 145)
            tile, iw, ih, bbox = make_char_tile(ch, f_big, color, pad=18)
            self.outro_title.append({"i": i, "tile": tile, "iw": iw, "ih": ih, "pad": 18})
        self.outro_subtitle = self._strip_piece("上海交通大学 · 闵行校区   |   校园立体沙盘",
                                                "hira", 24.0, 0, CREAM, 0.7, opacity=0.90)
        self.outro_motto_label = self._strip_piece("校训   /   MOTTO", "hira", 11.0, 2, GOLD, 2.2, opacity=0.72)
        self.outro_motto = self._strip_piece("饮水思源 · 爱国荣校", "song", 34, 1, (229, 200, 139), 1.6, opacity=0.96)
        self.outro_epilogue = self._strip_piece("EPILOGUE   /   02", "av", 11.5, 2, GOLD, 2.9, opacity=0.82)
        self.outro_title_origin = (70, 190)
        self.outro_title_size = (1040, 600)

    # ---------------------------------------------------------- particles
    def _build_particle_assets(self):
        rng = np.random.default_rng(20260141)
        palette = [GOLD, GOLD_LIGHT, TEAL, CREAM, GOLD]
        self.particles = []
        for i in range(78):
            self.particles.append({
                "x": float(rng.uniform(58, 1862)),
                "y": float(rng.uniform(120, 964)),
                "r": float(rng.uniform(0.65, 1.85)),
                "phase": float(rng.uniform(0, math.tau)),
                "period": float(rng.uniform(48, 140)),
                "rise": float(rng.uniform(-10, 10)),
                "sway": float(rng.uniform(2, 9)),
                "sway_phase": float(rng.uniform(0, math.tau)),
                "color": palette[int(rng.integers(0, len(palette)))],
                "bright": float(rng.uniform(0.28, 0.80)),
                "delay": float(rng.uniform(0, 16)),
            })
        rng2 = np.random.default_rng(7788)
        self.out_particles = []
        for i in range(46):
            self.out_particles.append({
                "x": float(rng2.uniform(70, 1850)),
                "y": float(rng2.uniform(135, 960)),
                "r": float(rng2.uniform(0.55, 1.55)),
                "phase": float(rng2.uniform(0, math.tau)),
                "period": float(rng2.uniform(70, 170)),
                "rise": float(rng2.uniform(-7, 7)),
                "sway": float(rng2.uniform(2, 7)),
                "sway_phase": float(rng2.uniform(0, math.tau)),
                "color": [GOLD, GOLD_LIGHT, CREAM, GOLD][int(rng2.integers(0, 4))],
                "bright": float(rng2.uniform(0.16, 0.52)),
            })


# ===========================================================================
#  REUSABLE FRAME OPERATIONS
# ===========================================================================
def composite_layer_mask(canvas, layer, mask, origin, glow=1.0):
    """Composite a premultiplied layer crop through a 2-D coverage mask."""
    a = layer["a"] * mask
    p = layer["p"] * mask[..., None]
    g = layer.get("g") if glow else None
    h, w = a.shape
    ox, oy = int(origin[0]), int(origin[1])
    dx0, dy0 = max(0, -ox), max(0, -oy)
    dx1, dy1 = min(w, W - ox), min(h, H - oy)
    if dx1 <= dx0 or dy1 <= dy0:
        return
    dest = canvas[oy + dy0 : oy + dy1, ox + dx0 : ox + dx1]
    dest *= 1.0 - a[dy0:dy1, dx0:dx1, None]
    dest += p[dy0:dy1, dx0:dx1]
    if g is not None:
        dest += g[dy0:dy1, dx0:dx1] * (mask[dy0:dy1, dx0:dx1, None] * glow)
    np.clip(dest, 0, 1, out=dest)


def add_beam(canvas, cx, region, core_w=2.5, glow_w=26.0, halo_w=82.0, tilt=0.055,
             core_col=(1.0, 0.95, 0.82), glow_col=(0.33, 0.78, 0.76), intensity=0.8):
    """Tilted luminous scan band; all brightening is local to a map rectangle."""
    if intensity <= 0.002:
        return
    rx0, ry0, rx1, ry1 = region
    half = int(halo_w * 2.4)
    xa, xb = max(int(rx0), int(cx - half)), min(int(rx1), int(cx + half) + 1)
    ya, yb = max(0, int(ry0)), min(H, int(ry1))
    if xb <= xa or yb <= ya:
        return
    yy, xx = np.mgrid[ya:yb, xa:xb].astype(np.float32)
    cy = (ry0 + ry1) * 0.5
    d = xx - (cx + tilt * (yy - cy))
    core = np.exp(-((d / core_w) ** 2))
    glow = 0.30 * np.exp(-((d / glow_w) ** 2))
    halo = 0.12 * np.exp(-((d / halo_w) ** 2))
    # soften the band at top/bottom of the map rectangle
    vy = np.minimum((yy - ry0) / 28.0, (ry1 - yy) / 28.0)
    vy = np.clip(vy, 0, 1)
    vy = vy * vy * (3 - 2 * vy)
    prof = ((core * 0.68 + glow) * vy * intensity)[..., None]
    col = np.asarray(core_col, dtype=np.float32)[None, None, :] * (core[..., None]) \
        + np.asarray(glow_col, dtype=np.float32)[None, None, :] * ((glow + halo)[..., None])
    # luminosity behaves like a quiet additive light, then clamp the region
    s = canvas[ya:yb, xa:xb]
    s += (prof * (0.42 * np.asarray(core_col)[None, None, :] + 0.58 * np.asarray(glow_col)[None, None, :]))
    # crisp bright core (thin survey-laser look)
    s += core[..., None] * vy[..., None] * (np.asarray(core_col, dtype=np.float32)[None, None, :] * (0.24 * intensity))
    np.clip(s, 0, 1, out=s)


def add_ring(canvas, cx, cy, radius, color_f, strength=0.22, width=1.25):
    if strength <= 0.001:
        return
    pad = 10
    x0, x1 = max(0, int(cx - radius - pad)), min(W, int(cx + radius + pad) + 1)
    y0, y1 = max(0, int(cy - radius - pad)), min(H, int(cy + radius + pad) + 1)
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    ring = np.exp(-(((d - radius) / width) ** 2)) + 0.22 * np.exp(-(((d - radius) / (width * 4.0)) ** 2))
    canvas[y0:y1, x0:x1] += ring[..., None] * np.asarray(color_f, dtype=np.float32)[None, None, :] * strength
    np.clip(canvas[y0:y1, x0:x1], 0, 1, out=canvas[y0:y1, x0:x1])


def _mmss(frame):
    sec = frame / FPS
    return f"{int(sec // 60):02d}:{sec % 60:05.2f}"


def make_footer_piece(global_frame, intro=True):
    y_ink = 1018 if intro else 984
    x_right = 1804 if intro else 1806
    text = f"FRAME {global_frame:05d} / 1410   ·   24 FPS   ·   {_mmss(global_frame)}"
    f = get_font("av", 12.0, 5)
    strip, pad, w, ih = tracked_strip(text, f, WARM_GREY, 1.65, pad=4, opacity=0.70)
    return local_to_layer(strip, (x_right - pad - w, y_ink - pad))


def blit_strip(layer, piece, x, y_ink_top, origin, opacity=1.0, dy=0.0, dx=0.0):
    """Alpha-composite a tracked_strip piece into a local RGBA frame layer."""
    if opacity <= 0.003:
        return
    im = piece["img"]
    if opacity < 0.997:
        arr = np.asarray(im, dtype=np.float32).copy()
        arr[..., 3] *= opacity
        im = Image.fromarray(np.clip(arr + 0.5, 0, 255).astype(np.uint8), "RGBA")
    p = piece["pad"]
    px = int(round(x - p - origin[0] + dx))
    py = int(round(y_ink_top - p - origin[1] + dy))
    # crop if needed so alpha_composite never receives out-of-bounds args
    sx0 = max(0, -px)
    sy0 = max(0, -py)
    sx1 = min(im.width, layer.width - px)
    sy1 = min(im.height, layer.height - py)
    if sx1 > sx0 and sy1 > sy0:
        layer.alpha_composite(im.crop((sx0, sy0, sx1, sy1)), (px + sx0, py + sy0))


def draw_particles(canvas, particles, local_frame, duration, strength=1.0, outro=False):
    """Sparse, slowly drifting warm/teal motes drawn on a full-frame overlay."""
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    phase_global = smoothstep(0, 20, local_frame) if not outro else smoothstep(0, 16, local_frame)
    local_frame_f = float(local_frame)
    for p in particles:
        tw = 0.58 + 0.42 * math.sin(p["phase"] + local_frame_f * math.tau / p["period"])
        if outro:
            life = 1.0 - 0.35 * smoothstep(74, 89, local_frame)
        else:
            life = 1.0
        if not outro:
            start = p.get("delay", 0.0) + 8.0
            vis = smoothstep(start, start + 20, local_frame)
        else:
            vis = smoothstep(2, 22, local_frame)
        al = p["bright"] * tw * phase_global * vis * life * strength
        if al < 0.012:
            continue
        u = local_frame_f / float(duration)
        px = p["x"] + math.sin(p["sway_phase"] + local_frame_f * 0.025) * p["sway"]
        py = p["y"] - p["rise"] * u
        col = p["color"]
        r = p["r"]
        # soft halo + crisp small core
        gr = r + 3.0
        d.ellipse([px - gr, py - gr, px + gr, py + gr], fill=rgb(col, al * 0.13))
        d.ellipse([px - r, py - r, px + r, py + r], fill=rgb(col, min(0.85, al)))
        if r > 1.45 and tw > 0.72:
            ll = r + 3.0
            d.line([(px - ll, py), (px + ll, py)], fill=rgb(col, al * 0.50), width=1)
            d.line([(px, py - ll), (px, py + ll)], fill=rgb(col, al * 0.50), width=1)
    composite_p(canvas, arr_to_premult(overlay), opacity=1.0)


def _flash_field():
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    g = np.exp(-(((xx - 1085) / 760.0) ** 2 + ((yy - 500) / 520.0) ** 2))
    edge = np.array([0.82, 0.65, 0.40], dtype=np.float32)  # burnished champagne edge
    mid = np.array([0.965, 0.86, 0.67], dtype=np.float32)
    core = np.array([1.0, 0.972, 0.905], dtype=np.float32)
    field = edge[None, None, :] + (mid - edge)[None, None, :] * np.clip(g * 1.7, 0, 1)[..., None]
    field += (core - mid)[None, None, :] * np.clip((g - 0.45) * 2.1, 0, 1)[..., None]
    return field.astype(np.float32)


# ===========================================================================
#  INTRO FRAME
# ===========================================================================
class IntroAnimator:
    def __init__(self, builder):
        self.b = builder
        self.void = _float_rgb(DEEP_VOID)
        self.flash = _flash_field()
        self.xnorm = builder.map_xnorm

        # data-panel rows mirroring the actual model counts
        self.panel_rows = [
            ("01", "BOUNDARY", "校园边界", 43, "NODES", 6, 22, TEAL, 2),
            ("02", "ROADS", "道路路径", 80, "POLYGONS", 9, 24, GOLD_DIM, 2),
            ("03", "WATER", "湖泊水系", 8, "POLYGONS", 12, 27, WATER_BLUE, 2),
            ("04", "GREEN", "绿地斑块", 93, "POLYGONS", 14, 29, (126, 192, 152), 2),
            ("05", "BUILDINGS", "建筑基底", 266, "FOOTPRINTS", 17, 38, GOLD, 3),
            ("06", "TREES", "树木点位", 949, "TREES", 26, 43, (137, 219, 172), 3),
        ]
        self.legend_rows = [
            ("BOUNDARY", 43, "NODES", 7, 30, TEAL, 2),
            ("BUILDINGS", 266, "FOOTPRINTS", 20, 48, GOLD, 3),
            ("WATER", 8, "BODIES", 15, 36, WATER_BLUE, 2),
            ("TREES", 949, "POINTS", 35, 60, (138, 221, 174), 3),
            ("LANDMARKS", 7, "HANDCRAFTED", 55, 72, TERRA, 2),
        ]

    # ---- map reveal helpers ------------------------------------------------
    def _sweep_c(self, f):
        return -0.18 + 1.56 * ease_in_out_cubic(clip01((f - 8) / 62.0))

    def _draw_boundary(self, canvas, f):
        if f < 7:
            return
        if f >= 31:
            composite_p(canvas, self.b.boundary_full, opacity=1.0,
                        origin=(self.b.ictx.cx0, self.b.ictx.cy0), use_glow=0.86)
            return
        ctx = self.b.ictx
        bp = ease_in_out_cubic(clip01((f - 7) / 24.0))
        target = bp * self.b.boundary_total
        pts = self.b.boundary_hi_pts
        poly = [pts[0]]
        done_pts = [pts[0]]
        for i in range(1, len(pts) + 1):
            a, b = pts[i - 1], pts[i % len(pts)]
            if self.b.boundary_cum[i] <= target:
                poly.append(b)
                done_pts.append(b)
            else:
                seg = self.b.boundary_cum[i] - self.b.boundary_cum[i - 1]
                if seg > 1e-6:
                    tt = (target - self.b.boundary_cum[i - 1]) / seg
                    poly.append((a[0] + (b[0] - a[0]) * tt, a[1] + (b[1] - a[1]) * tt))
                break
        hi = ctx.new_rgba()
        m = ctx.new_mask()
        ImageDraw.Draw(m).line(poly, fill=255, width=5, joint="curve")
        mask_add_solid(hi, m, (153, 236, 224), 0.96)
        vm = ctx.new_mask()
        dv = ImageDraw.Draw(vm)
        for px, py in done_pts[:-1] if len(done_pts) > 1 else done_pts:
            dv.ellipse([px - 6, py - 6, px + 6, py + 6], fill=255)
        mask_add_solid(hi, vm, (244, 210, 150), 0.95)
        arr = np.asarray(hi, dtype=np.float32) / 255.0
        aa = arr[..., 3]
        pp = arr[..., :3] * aa[..., None]
        p, a = resize_premult_layer(pp, aa, (ctx.w, ctx.h))
        g = gaussian_filter(p, sigma=(4.0, 4.0, 0), mode="nearest") * 0.86
        composite_p(canvas, {"p": p, "a": a, "g": np.clip(g, 0, 1).astype(np.float32)},
                    opacity=1.0, origin=(ctx.cx0, ctx.cy0), use_glow=1.0)

    def _draw_map(self, canvas, f):
        b = self.b
        c = self._sweep_c(f)
        org = (MAP_CROP[0], MAP_CROP[1])
        composite_p(canvas, b.map_scaffold, smoothstep(5, 19, f), org)
        if f < 8:
            return
        for name in ("green", "water", "roads", "buildings", "trees"):
            st, ed = LAYER_TIMES[name]
            g = smoothstep(st, ed, f)
            if g <= 0:
                continue
            lead, feather = LAYER_SWEEP[name]
            m = np.clip((c + lead - self.xnorm) / feather, 0.0, 1.0)
            m = m * m * (3.0 - 2.0 * m) * g
            composite_layer_mask(canvas, b.layers[name], m, org, glow=1.0)
        self._draw_boundary(canvas, f)

        # scan beam 1 — cyan/gold reveal sweep, tied to the draw-on
        inten1 = smoothstep(8, 18, f) * (1.0 - smoothstep(61, 71, f)) * 0.90
        if inten1 > 0.002:
            bx = MAP_X0 - 22 + c * (MAP_W + 44)
            add_beam(canvas, bx, (MAP_X0 - 3, MAP_Y0 - 3, MAP_X1 + 4, MAP_Y1 + 3),
                     core_w=2.2, glow_w=27.0, halo_w=92.0, intensity=inten1)
        # scan beam 2 — slow warm read-through while the title lands
        u = clip01((f - 80) / 26.0)
        if 0.0 < u < 1.0:
            inten2 = math.sin(math.pi * u) ** 1.4 * 0.30
            bx2 = MAP_X1 + 20 - u * (MAP_W + 40)
            add_beam(canvas, bx2, (MAP_X0 - 3, MAP_Y0 - 3, MAP_X1 + 4, MAP_Y1 + 3),
                     core_w=2.8, glow_w=36.0, halo_w=105.0, tilt=-0.045,
                     core_col=(1.0, 0.90, 0.70), glow_col=(0.72, 0.56, 0.31), intensity=inten2)

        # landmark badges on real anchors, then editorial data callouts
        la = smoothstep(55, 72, f)
        if la > 0:
            composite_p(canvas, b.landmark_layer, la, b.landmark_layer["origin"])
        ca = smoothstep(70, 85, f) * (1.0 - 0.55 * smoothstep(102, 112, f))
        if ca > 0:
            composite_p(canvas, b.callout_layer, ca)
        composite_p(canvas, b.intro_map_header, smoothstep(11, 23, f), b.intro_map_header["origin"])

    def _legend_overlay(self, f):
        org_x, org_y = 800, 872
        im = Image.new("RGBA", (1040, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        f_lab = get_font("av", 11.2, 2)
        f_num = get_font("av", 19.0, 2)
        f_unit = get_font("av", 9.7, 2)
        for i, (label, target, unit, vs, ve, color, digits) in enumerate(self.legend_rows):
            al = smoothstep(vs, vs + 8, f)
            if al <= 0.01:
                continue
            x = 8 + i * 206
            # small rule swatch + uppercase category
            d.line([(x, 8), (x + 14, 8)], fill=rgb(color, al * 0.95), width=2)
            draw_tracked(d, x + 21, 2, label, f_lab, CREAM, 1.65, opacity=al * 0.90)
            prog = ease_out_cubic(clip01((f - vs + 1) / float(ve - vs)))
            cur = int(round(target * prog))
            num_s = f"{cur:0{digits}d}"
            nw = draw_tracked(d, x + 1, 25, num_s, f_num, CREAM, 1.0, opacity=al * 0.96)
            draw_tracked(d, x + 1 + nw + 9, 32, unit, f_unit, WARM_GREY, 1.35, opacity=al * 0.82)
        return im, (org_x, org_y)

    def _panel_overlay(self, f):
        # local canvas 640 x 610 at (104, 232)
        im = Image.new("RGBA", (640, 610), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        draw_tracked(d, 14, 0, "RAW GEOMETRY   /   OPENSTREETMAP CONTRIBUTORS", get_font("av", 12.0, 2),
                     GOLD, 2.1, opacity=0.90)
        f_big = get_font("av", 53, 2)
        draw_tracked(d, 13, 44, "FROM DATA", f_big, CREAM, 1.8, opacity=0.97)
        x1 = 13
        w1 = draw_tracked(d, x1, 101, "TO A ", f_big, CREAM, 1.8, opacity=0.97)
        draw_tracked(d, x1 + w1, 101, "CAMPUS", f_big, GOLD_LIGHT, 1.8, opacity=0.97)
        d.line([(14, 171), (604, 171)], fill=rgb((135, 184, 174), 0.24), width=1)
        draw_tracked(d, 14, 190, "从真实数据出发，建一座校园", get_font("song", 27, 1),
                     CREAM, 1.0, opacity=0.93)
        draw_tracked(d, 14, 234, "边界  ·  道路  ·  水系  ·  绿地  ·  建筑基底  ·  树木点位",
                     get_font("hira", 12.6, 0), WARM_GREY, 0.6, opacity=0.76)
        f_idx = get_font("av", 10.2, 2)
        f_en = get_font("av", 13.4, 2)
        f_cn = get_font("hira", 12.6, 0)
        f_val = get_font("av", 12.8, 2)
        y0, step = 283, 49
        for i, (idx, en, cn, target, unit, vs, ve, color, digits) in enumerate(self.panel_rows):
            al = smoothstep(vs, vs + 7, f)
            if al <= 0.01:
                continue
            y = y0 + i * step
            draw_tracked(d, 14, y + 5, idx, f_idx, GOLD, 1.3, opacity=al * 0.68)
            draw_tracked(d, 45, y + 2, en, f_en, CREAM, 1.95, opacity=al * 0.94)
            draw_tracked(d, 217, y + 3, cn, f_cn, WARM_GREY, 0.5, opacity=al * 0.72)
            prog = ease_out_cubic(clip01((f - vs + 1) / float(ve - vs)))
            cur = int(round(target * prog))
            val_s = f"{cur:0{digits}d}  {unit}"
            draw_tracked(d, 606, y + 3, val_s, f_val, CREAM, 1.25, "right", al * 0.94)
            # hairline bar
            by = y + 29
            d.line([(14, by), (606, by)], fill=rgb((110, 166, 160), 0.18 * al), width=1)
            bw = 592.0 * prog
            if bw > 1.0:
                d.line([(14, by), (14 + bw, by)], fill=rgb(color, 0.84 * al), width=1)
                d.ellipse([14 + bw - 1.5, by - 1.5, 14 + bw + 1.5, by + 1.5], fill=rgb(color, al * 0.95))
        return im, (104, 232)

    def _panel_alpha(self, f):
        return smoothstep(6, 13, f) * (1.0 - smoothstep(44, 50, f))

    def _title_layer(self, f):
        b = self.b
        org = b.intro_title_origin
        layer = Image.new("RGBA", b.intro_title_size, (0, 0, 0, 0))
        # terracotta accent bar (opens downward)
        ap = ease_out_cubic(clip01((f - 51) / 27.0))
        if ap > 0:
            dl = ImageDraw.Draw(layer)
            x, y0 = 94 - org[0], 318 - org[1]
            dl.rectangle([x, y0, x + 3, y0 + int(round(226 * ap))], fill=rgb(TERRA, 0.96))
        # kicker
        ka = smoothstep(48, 60, f)
        kdy = (1.0 - ease_out_cubic(clip01((f - 48) / 15.0))) * 9.0
        if ka > 0.002:
            blit_strip(layer, b.intro_kicker, 120, 266, org, ka, kdy)
        # title glyphs, line-by-line, bottom-up mask reveal
        for t in b.intro_title:
            start = (52 if t["line"] == 0 else 62) + t["i"] * 3
            e = clip01((f - start) / 16.0)
            if e <= 0:
                continue
            op = smoothstep(0.0, 0.55, e)
            dest = (t["x"] - org[0], t["y"] - org[1])
            paste_tile_reveal(layer, t["tile"], dest, (t["iw"], t["ih"]), t["pad"], e, op, rise_px=18.0)
        dl = ImageDraw.Draw(layer)
        # gold rule opening from the left
        rp = ease_out_cubic(clip01((f - 73) / 22.0))
        if rp > 0:
            rx0, ry = 120 - org[0], 596 - org[1]
            rw = int(round(560 * rp))
            if rw > 0:
                dl.rectangle([rx0, ry, rx0 + rw, ry + 1], fill=rgb(GOLD, 0.86))
                dl.rectangle([rx0 + rw, ry - 2, rx0 + rw + 3, ry + 3], fill=rgb(GOLD_LIGHT, 0.92))
        # subtitle & English micro
        sa = smoothstep(76, 90, f)
        sdy = (1.0 - ease_out_cubic(clip01((f - 76) / 17.0))) * 10.0
        if sa > 0.002:
            blit_strip(layer, b.intro_subtitle, 121, 617, org, sa, sdy)
        ea = smoothstep(83, 96, f)
        edy = (1.0 - ease_out_cubic(clip01((f - 83) / 14.0))) * 6.0
        if ea > 0.002:
            blit_strip(layer, b.intro_eng, 121, 685, org, ea, edy)
        return layer

    def render(self, f):
        b = self.b
        fade = smoothstep(0, 16, f)
        canvas = b.intro_bg.copy()
        if fade < 0.999:
            canvas *= fade
            canvas += self.void[None, None, :] * (1.0 - fade)
        composite_p(canvas, b.intro_scaffold, smoothstep(2, 22, f))
        self._draw_map(canvas, f)
        # legend
        im_leg, leg_org = self._legend_overlay(f)
        composite_p(canvas, arr_to_premult(im_leg), 1.0, leg_org)
        # persistent sheet typography
        ha = smoothstep(1, 16, f)
        composite_p(canvas, b.intro_hud, ha)
        # data panel — fades out before the title locks in
        pa = self._panel_alpha(f)
        if pa > 0.002 and f < 52:
            pi, porg = self._panel_overlay(f)
            pdx = int(round(-16 * ease_in_cubic(clip01((f - 45) / 10.0))))
            pl = arr_to_premult(pi)
            composite_p(canvas, pl, pa, (porg[0] + pdx, porg[1]))
        # title block
        if f >= 48:
            tl = self._title_layer(f)
            arr = np.asarray(tl, dtype=np.float32) / 255.0
            a = arr[..., 3].copy()
            p = arr[..., :3] * a[..., None]
            g = gaussian_filter(p, sigma=(5.5, 5.5, 0), mode="nearest") * 0.28
            # keep glow inside title block; normal alpha over it
            composite_p(canvas, {"p": p, "a": a, "g": np.clip(g, 0, 1).astype(np.float32)},
                        opacity=1.0, origin=b.intro_title_origin, use_glow=1.0)
        # sparse drifting data motes
        pf = smoothstep(10, 22, f)
        draw_particles(canvas, b.particles, f, 119, strength=pf * (0.90 + 1.2 * clip01((f - 100) / 19.0)))
        # final warm flash into the bright 3D panorama
        u = clip01((f - 101) / 18.0)
        if u > 0:
            k = smoothstep(0, 1, u) ** 1.24 * 0.975
            canvas *= 1.0 - k
            canvas += self.flash * k
            # slim anamorphic warm streak on the last ~10 frames
            if f >= 108:
                yy = np.arange(H, dtype=np.float32)[:, None]
                xx = np.arange(W, dtype=np.float32)[None, :]
                st = np.exp(-(((yy - 548) / 3.5) ** 2)) * np.exp(-(((xx - 1080) / 620.0) ** 2))
                st *= smoothstep(108, 119, f) ** 1.2 * 0.70
                canvas += st[..., None] * np.array([1.0, 0.88, 0.62], dtype=np.float32)[None, None, :]
                np.clip(canvas, 0, 1, out=canvas)
        return np.clip(canvas, 0, 1)


# ===========================================================================
#  OUTRO FRAME  (global 01320-01409, local n = 0..89)
# ===========================================================================
class OutroAnimator:
    def __init__(self, builder):
        self.b = builder
        self.void = _float_rgb(DEEP_VOID)
        self.local_count = 90

    def _title_layer(self, n):
        b = self.b
        org = b.outro_title_origin
        layer = Image.new("RGBA", b.outro_title_size, (0, 0, 0, 0))
        dl = ImageDraw.Draw(layer)
        # terracotta side bar opening downward
        ap = ease_out_cubic(clip01((n - 3) / 28.0))
        if ap > 0:
            x, y = 104 - org[0], 283 - org[1]
            dl.rectangle([x, y, x + 3, y + int(round(217 * ap))], fill=rgb(TERRA, 0.96))
        # small epilogue label
        ea = smoothstep(3, 15, n)
        edy = (1.0 - ease_out_cubic(clip01((n - 3) / 14.0))) * 6.0
        blit_strip(layer, b.outro_epilogue, 136, 231, org, ea, edy)
        # headline: 方寸交大, tracking slowly closes as the characters settle
        f_big = get_font("song", 224, 0)
        tracking = lerp(15.0, 6.0, ease_out_cubic(clip01((n - 5) / 50.0)))
        for t in b.outro_title:
            i = t["i"]
            st = 6 + i * 4
            e = clip01((n - st) / 20.0)
            if e <= 0:
                continue
            op = smoothstep(0.0, 0.55, e)
            x = 134 + i * (224 + tracking)
            dest = (x - org[0], 283 - org[1])
            paste_tile_reveal(layer, t["tile"], dest, (t["iw"], t["ih"]), t["pad"], e, op, rise_px=20.0)
        # English tagline with a gentle tracking contraction
        ta = smoothstep(25, 42, n)
        if ta > 0.002:
            tdy = (1.0 - ease_out_cubic(clip01((n - 25) / 18.0))) * 10.0
            trk = lerp(13.5, 8.2, ease_out_cubic(clip01((n - 24) / 42.0)))
            draw_tracked(dl, 136 - org[0], 535 - org[1] + tdy, "A CAMPUS IN MINIATURE",
                         get_font("av", 28.0, 5), GOLD_LIGHT, trk, "left", ta * 0.96)
        # gold rule opens from the left
        rp = ease_out_cubic(clip01((n - 30) / 21.0))
        if rp > 0:
            rx0, ry = 136 - org[0], 602 - org[1]
            rw = int(round(740 * rp))
            if rw > 0:
                dl.rectangle([rx0, ry, rx0 + rw, ry + 1], fill=rgb(GOLD, 0.82))
                dl.rectangle([rx0 + rw, ry - 2, rx0 + rw + 3, ry + 3], fill=rgb(GOLD_LIGHT, 0.92))
        # Chinese subtitle
        sa = smoothstep(37, 52, n)
        sdy = (1.0 - ease_out_cubic(clip01((n - 37) / 17.0))) * 9.0
        blit_strip(layer, b.outro_subtitle, 136, 630, org, sa, sdy)
        # motto label and motto
        ma0 = smoothstep(43, 57, n)
        blit_strip(layer, b.outro_motto_label, 136, 694, org, ma0, 0.0)
        ma = smoothstep(47, 62, n)
        mdy = (1.0 - ease_out_cubic(clip01((n - 47) / 17.0))) * 8.0
        blit_strip(layer, b.outro_motto, 136, 716, org, ma, mdy)
        return layer

    def render(self, n):
        b = self.b
        # 0.25s deep-ink entry
        fade = smoothstep(0, 9, n)
        canvas = b.outro_bg.copy()
        if fade < 0.999:
            canvas *= fade
            canvas += self.void[None, None, :] * (1.0 - fade)
        composite_p(canvas, b.outro_scaffold, smoothstep(0, 18, n) * 0.95)

        # background map linework, drifting almost imperceptibly left
        map_a = smoothstep(1, 25, n) * 0.92
        mo = b.outro_map_origin
        drift = ease_out_cubic(clip01(n / 74.0))
        mx = mo[0] + int(round(lerp(14.0, -3.0, drift)))
        my = mo[1] + int(round(lerp(5.0, -2.0, drift)))
        composite_p(canvas, b.outro_map_layer, map_a, (mx, my), use_glow=0.68)

        # expanding survey halo and slow scanning light across the map
        u_ring = clip01((n - 7) / 63.0)
        if 0.0 < u_ring < 1.0:
            ring_r = 48 + 402 * ease_out_cubic(u_ring)
            ring_a = 0.18 * (math.sin(math.pi * u_ring) ** 1.35)
            add_ring(canvas, 1506, 459, ring_r, _float_rgb(GOLD_LIGHT), ring_a, width=1.05)
            if ring_r > 80:
                add_ring(canvas, 1506, 459, ring_r * 0.72, _float_rgb(TEAL), ring_a * 0.35, width=0.9)
        u_beam = clip01((n - 12) / 54.0)
        if 0.0 < u_beam < 1.0:
            ib = (math.sin(math.pi * u_beam) ** 0.9) * 0.32
            bx = OUT_X0 - 20 + u_beam * (23.9 * OUT_SCALE + 40)
            add_beam(canvas, bx, (OUT_X0 - 8, OUT_Y0 - 6, OUT_X0 + 23.9 * OUT_SCALE + 12, OUT_Y0 + 13.49 * OUT_SCALE + 6),
                     core_w=2.4, glow_w=30.0, halo_w=96.0, tilt=0.04,
                     core_col=(1.0, 0.94, 0.80), glow_col=(0.68, 0.57, 0.35), intensity=ib)

        # stable sheet furniture (credits intentionally separate)
        ha = smoothstep(2, 14, n)
        composite_p(canvas, b.outro_hud, ha)
        fp = make_footer_piece(1320 + n, intro=False)
        composite_p(canvas, fp, ha, fp["origin"])

        # local title block
        tl = self._title_layer(n)
        arr = np.asarray(tl, dtype=np.float32) / 255.0
        a = arr[..., 3].copy()
        p = arr[..., :3] * a[..., None]
        g = gaussian_filter(p, sigma=(6.0, 6.0, 0), mode="nearest") * 0.25
        composite_p(canvas, {"p": p, "a": a, "g": np.clip(g, 0, 1).astype(np.float32)},
                    opacity=1.0, origin=b.outro_title_origin, use_glow=1.0)

        # credits fade in over the last 0.6s before the hold
        ca = smoothstep(60, 74, n)
        if ca > 0.002:
            composite_p(canvas, b.outro_credits, ca, b.outro_credits["origin"])

        # sparse drifting motes
        draw_particles(canvas, b.out_particles, n, 89, strength=1.0, outro=True)

        # settle, then a slow, deliberate fade to deep ink over the final 0.4s
        fo = smoothstep(80, 89, n)
        if fo > 0:
            fk = fo * 0.55
            canvas *= 1.0 - fk
            canvas += self.void[None, None, :] * fk
        return np.clip(canvas, 0, 1)


# ===========================================================================
#  FRAME IO, REVIEW, CONTACT SHEET, CLI
# ===========================================================================
def float_to_image(arr):
    u8 = np.clip(arr * 255.0 + 0.5, 0, 255).astype(np.uint8)
    return Image.fromarray(u8, mode="RGB")


def save_frame(arr, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    float_to_image(arr).save(path, format="PNG", compress_level=4)


def verify_png(path):
    with Image.open(path) as im:
        assert im.size == (W, H), (path, im.size)
        assert im.mode == "RGB", (path, im.mode)
        assert im.format == "PNG", (path, im.format)


def review_stills(intro_frames=(98, 64, 40, 113), outro_frames=(1396, 1364, 1342, 1406)):
    made = []
    for gf in intro_frames:
        src = FRAMES_DIR / f"{gf:05d}.png"
        if src.exists():
            dst = REVIEW_DIR / f"intro_{gf:05d}.png"
            dst.write_bytes(src.read_bytes())
            made.append(dst)
    for gf in outro_frames:
        src = FRAMES_DIR / f"{gf:05d}.png"
        if src.exists():
            dst = REVIEW_DIR / f"outro_{gf:05d}.png"
            dst.write_bytes(src.read_bytes())
            made.append(dst)
    return made


CONTACT_ITEMS = [
    ("intro", 20, "GRID / BOUNDARY DRAW-ON"),
    ("intro", 40, "LAYERS ARRIVE / SCAN PASS"),
    ("intro", 64, "TITLE REVEAL / MAP IGNITES"),
    ("intro", 98, "HERO HOLD — FROM DATA TO A CAMPUS"),
    ("intro", 114, "WARM-WHITE LIGHT TRANSITION"),
    ("outro", 1324, "DEEP-INK ENTRY"),
    ("outro", 1342, "TITLE HERO / CHARACTER REVEAL"),
    ("outro", 1364, "A CAMPUS IN MINIATURE"),
    ("outro", 1396, "HERO HOLD — END CARD"),
    ("outro", 1408, "SLOW FADE TO DEEP INK"),
]


def make_contact_sheet():
    cw, ch, gap, lx = 480, 270, 20, 40
    cols = 5
    cw_total = cols * cw + (cols - 1) * gap
    CW_, CH_ = lx * 2 + cw_total, 842
    im = Image.new("RGB", (CW_, CH_), (5, 18, 22))
    d = ImageDraw.Draw(im)
    # subtle header grid
    for yy in range(0, CH_, 48):
        d.line([(0, yy), (CW_, yy)], fill=(14, 38, 41), width=1)
    d.rectangle([0, 0, CW_, 86], fill=(6, 22, 26))
    d.line([(lx, 86), (CW_ - lx, 86)], fill=(110, 146, 137), width=1)
    d.line([(lx, 86), (lx + 72, 86)], fill=rgb(GOLD, 0.95), width=3)
    draw_tracked(d, lx, 24, "MOTION GRAPHICS  /  CONTACT SHEET", get_font("av", 24, 2), CREAM, 3.2, opacity=0.97)
    draw_tracked(d, lx, 59, "SJTU · MINHANG CAMPUS   —   1920×1080 · 24 FPS · RGB PNG   /   INTRO 120 F + OUTRO 90 F",
                 get_font("av", 11.5, 5), WARM_GREY, 1.7, opacity=0.85)
    draw_tracked(d, CW_ - lx, 27, "STUDY 01  /  2026", get_font("av", 12.5, 2), GOLD, 2.4, "right", 0.9)
    draw_tracked(d, CW_ - lx, 55, "FRAME NUMBERS ARE GLOBAL  /  00000–01409", get_font("av", 10.0, 5),
                 WARM_GREY, 1.5, "right", 0.62)

    y_heads = [98, 452]
    y_thumb = [126, 480]
    heads = [
        "01 — FROM DATA TO A CAMPUS   /   INTRO · 5.00 s · FRAMES 00000–00119",
        "02 — 方寸交大 · A CAMPUS IN MINIATURE   /   END CARD · 3.75 s · FRAMES 01320–01409",
    ]
    for sec in range(2):
        draw_tracked(d, lx, y_heads[sec], heads[sec], get_font("hira", 12.4, 2), GOLD_LIGHT, 1.2, opacity=0.94)
        for col in range(cols):
            scope, gf, cap = CONTACT_ITEMS[sec * cols + col]
            src = FRAMES_DIR / f"{gf:05d}.png"
            x = lx + col * (cw + gap)
            y = y_thumb[sec]
            try:
                thumb = Image.open(src).convert("RGB").resize((cw, ch), Image.Resampling.LANCZOS)
                im.paste(thumb, (x, y))
            except Exception:
                d.rectangle([x, y, x + cw, y + ch], outline=rgb(TERRA, 0.8), width=2)
                d.text((x + 16, y + 16), "missing " + src.name, fill=rgb(TERRA))
                thumb = None
            d.rectangle([x - 1, y - 1, x + cw, y + ch], outline=(35, 73, 74), width=1)
            # small time tags and captions
            yy = y + ch + 11
            t = gf / FPS
            draw_tracked(d, x, yy, f"{gf:05d}  ·  T+{t:05.2f}s", get_font("av", 11.0, 2), CREAM, 1.6, opacity=0.82)
            draw_tracked(d, x + cw, yy, cap, get_font("av", 9.8, 2), WARM_GREY, 1.25, "right", 0.78)
    draw_tracked(d, lx, 806, "GENERATED BY video/motion/make_graphics.py  ·  DETERMINISTIC  ·  NO EXTERNAL IMAGERY  ·  DATA © OPENSTREETMAP CONTRIBUTORS (ODbL)",
                 get_font("av", 10.0, 5), WARM_GREY, 1.5, opacity=0.55)
    im.save(CONTACT_PATH, format="JPEG", quality=94, optimize=True, subsampling=0)
    return CONTACT_PATH


_WORK_INTRO = None
_WORK_OUTRO = None
_WORK_FRAMES_DIR = None


def _render_job(job):
    which, local_i, gf = job
    anim = _WORK_INTRO if which == "intro" else _WORK_OUTRO
    arr = anim.render(local_i)
    save_frame(arr, Path(_WORK_FRAMES_DIR) / f"{gf:05d}.png")
    return gf


def main(argv=None):
    ap = argparse.ArgumentParser(description="Generate SJTU Minhang intro & end-card motion graphics.")
    ap.add_argument("--mode", choices=["all", "intro", "outro", "review"], default="all")
    ap.add_argument("--start", type=int, default=None, help="optional local start frame for partial debug render")
    ap.add_argument("--end", type=int, default=None, help="optional local end frame (inclusive)")
    ap.add_argument("--workers", type=int, default=4, help="parallel worker processes (fork) for full renders")
    args = ap.parse_args(argv)
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    b = GraphicsBuilder(verbose=True)
    ia = IntroAnimator(b)
    oa = OutroAnimator(b)
    print(f"[setup] ready in {time.time() - t0:.1f}s", flush=True)

    def render_range(which):
        if which == "intro":
            base_local = INTRO_START
            lo, hi = (0, 119) if args.start is None else (args.start, args.end if args.end is not None else args.start)
            anim, scope = ia, "intro"
        else:
            base_local = 0
            lo, hi = (0, 89) if args.start is None else (args.start, args.end if args.end is not None else args.start)
            anim, scope = oa, "outro"
        t1 = time.time()
        for k, local_i in enumerate(range(lo, hi + 1)):
            if which == "intro":
                arr = anim.render(local_i)
                gf = local_i
            else:
                n = local_i
                arr = anim.render(n)
                gf = OUTRO_START + n
            path = FRAMES_DIR / f"{gf:05d}.png"
            save_frame(arr, path)
            if (k + 1) % 20 == 0 or local_i == hi:
                el = time.time() - t1
                print(f"[{scope}] {local_i - lo + 1}/{hi - lo + 1} frames, {el:.1f}s, {el / (k + 1):.2f}s/frame", flush=True)
        return time.time() - t1

    use_parallel = (
        args.workers > 1 and args.start is None and args.end is None
        and sys.platform != "win32" and hasattr(os, "fork")
    )
    if use_parallel and args.mode in ("all", "intro", "outro"):
        global _WORK_INTRO, _WORK_OUTRO, _WORK_FRAMES_DIR
        _WORK_INTRO, _WORK_OUTRO, _WORK_FRAMES_DIR = ia, oa, str(FRAMES_DIR)
        jobs = []
        if args.mode in ("all", "intro"):
            jobs.extend(("intro", f, f) for f in range(INTRO_START, INTRO_END + 1))
        if args.mode in ("all", "outro"):
            jobs.extend(("outro", n, OUTRO_START + n) for n in range(0, 90))
        import multiprocessing as mp
        from concurrent.futures import ProcessPoolExecutor
        t1 = time.time()
        done = 0
        with ProcessPoolExecutor(max_workers=min(args.workers, len(jobs)),
                                 mp_context=mp.get_context("fork")) as ex:
            for gf in ex.map(_render_job, jobs, chunksize=1):
                done += 1
                if done % 20 == 0 or done == len(jobs):
                    el = time.time() - t1
                    print(f"[parallel x{args.workers}] {done}/{len(jobs)} frames, {el:.1f}s, {el / done:.2f}s/frame effective", flush=True)
    else:
        if args.mode in ("all", "intro"):
            render_range("intro")
        if args.mode in ("all", "outro"):
            render_range("outro")
    if args.mode in ("all", "review"):
        made = review_stills()
        cp = make_contact_sheet()
        print(f"[review] {len(made)} stills + {cp.name}", flush=True)
    if args.mode in ("all", "intro", "outro") and args.start is None:
        # automatic lightweight validation of every final frame
        missing = []
        for f in list(range(INTRO_START, INTRO_END + 1)) + list(range(OUTRO_START, OUTRO_END + 1)):
            p = FRAMES_DIR / f"{f:05d}.png"
            if not p.exists():
                missing.append(f)
            else:
                verify_png(p)
        assert not missing, f"missing frames: {missing[:20]}"
        print(f"[verify] 210 PNG frames are 1920x1080 RGB 8-bit — OK ({time.time() - t0:.1f}s total)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

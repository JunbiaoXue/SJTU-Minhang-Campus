#!/usr/bin/env python3
"""FPV side-story end card — 穿行交大 / A CAMPUS IN MINIATURE · FPV DRONE CUT.

90 frames (3.75 s at 24 fps), 1920x1080 RGB PNG, endcard_frames/00000.png…00089.png.

Run from the workspace root:
    python3 SJTU_Minhang_Campus/video/fpv/make_endcard.py
    python3 SJTU_Minhang_Campus/video/fpv/make_endcard.py --mode contact
    python3 SJTU_Minhang_Campus/video/fpv/make_endcard.py --still 75 --out /tmp/fpv_hero.png

Only this folder's own files are written: make_endcard.py, endcard_frames/,
endcard_contact.jpg and endcard_notes.md.  Reuses the font/map helpers in
../motion/make_graphics.py and reads ../source/{model_data,trees}.json.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, gaussian_filter1d


HERE = Path(__file__).resolve().parent
VIDEO = HERE.parent
MOTION = VIDEO / "motion"
SOURCE = VIDEO.parent / "source"
sys.path.insert(0, str(MOTION))
import make_graphics as mg  # noqa: E402

W, H = 1920, 1080
FPS = 24
NFRAMES = 90
OUT_DIR = HERE / "endcard_frames"
CONTACT = HERE / "endcard_contact.jpg"

CREAM = mg.CREAM
GOLD = mg.GOLD
GOLD_LIGHT = mg.GOLD_LIGHT
WARM = mg.WARM_GREY
TERRA = mg.TERRA
CYAN = (102, 225, 222)
CYAN_LIGHT = (196, 247, 238)
HOT = (255, 229, 174)
VOID = np.asarray(mg.DEEP_VOID, dtype=np.float32) / 255.0

# right-hand plan window
SCALE = 35.0
MX0, MY0 = 970.0, 213.0
MW, MH = 23.9 * SCALE, 13.49 * SCALE
MX1, MY1 = MX0 + MW, MY0 + MH
FX0, FY0, FX1, FY1 = 954, 197, 1823, 702
CROP = (930, 170, 1850, 742)
CW, CH = CROP[2] - CROP[0], CROP[3] - CROP[1]
CX, CY = CROP[0], CROP[1]

RIGHT = 1822
TITLE_X = 114
TITLE_TOP = 286
TITLE_SIZE = 192
TITLE_TRACK_END = 8.0

WP_WORLD = [
    ("01", "宣怀大道", 4.60, 0.59, "XUANHUAI AVE."),
    ("02", "思源门", -8.20, -4.72, "SIYUAN GATE"),
    ("03", "思源湖", -8.25, -1.50, "SIYUAN LAKE"),
    ("04", "西区宿舍", -6.75, 3.15, "WEST DORMS"),
    ("05", "新图书馆", 0.34, 1.53, "NEW LIBRARY"),
]


def clip01(v):
    return max(0.0, min(1.0, float(v)))


def lerp(a, b, t):
    return a + (b - a) * t


def rgb(c, a=None):
    return mg.rgb(c, a)


def fp_line_progress(n):
    t = clip01((n - 4) / 36.0)
    return 0.55 * t + 0.45 * mg.ease_in_out_cubic(t)


def piece(text, kind, size, index, fill, tracking=0.0, pad=8, opacity=1.0):
    strip, p, w, h = mg.tracked_strip(text, mg.get_font(kind, size, index), fill, tracking, pad=pad, opacity=opacity)
    return {"img": strip, "pad": p, "w": w, "h": h}


def arr_layer(img):
    return mg.arr_to_premult(img)


def hi_to_layer(hi, size, glow_sigma=3.5, glow_gain=0.32):
    arr = np.asarray(hi, dtype=np.float32) / 255.0
    aa = arr[..., 3]
    pp = arr[..., :3] * aa[..., None]
    p, a = mg.resize_premult_layer(pp, aa, size)
    out = {"p": p, "a": a}
    if glow_sigma > 0:
        g = gaussian_filter(p, sigma=(glow_sigma, glow_sigma, 0), mode="nearest")
        out["g"] = np.clip(g * glow_gain, 0, 1).astype(np.float32)
    return out


def draw_piece(layer, pc, x, y_ink, origin, opacity=1.0, dy=0.0):
    mg.blit_strip(layer, pc, x, y_ink, origin, opacity, dy)


class FPVEndcard:
    def __init__(self):
        t0 = time.time()
        self.data = json.loads((SOURCE / "model_data.json").read_text())
        self.trees = json.loads((SOURCE / "trees.json").read_text())["trees"]
        self.ctx = mg.MapCtx(SCALE, MX0, MY0, CROP, ss=2)
        self._build_bg()
        self._build_map()
        self._build_path()
        self._build_text()
        self._build_particles()
        print(f"[assets] built in {time.time() - t0:.1f}s", flush=True)

    # ------------------------------------------------------------ background
    def _build_bg(self):
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        xn, yn = xx / (W - 1), yy / (H - 1)
        b = np.empty((H, W, 3), dtype=np.float32)
        b[:] = np.asarray((3, 12, 15), dtype=np.float32) / 255.0
        t = mg.smoothstep(0.00, 0.94, 0.60 * xn + 0.34 * yn + 0.08)
        b += t[..., None] * (np.array([5.0, 17.0, 17.0]) / 255.0)[None, None, :]
        # cool light pooling behind the route map
        mg.brighten_bg_radial(b, 1370, 455, 610, 390, [0.014, 0.052, 0.050])
        mg.brighten_bg_radial(b, 1690, 130, 430, 270, [0.011, 0.027, 0.026])
        # warm umber drift on the lower right and a quieter warm bounce left
        mg.brighten_bg_radial(b, 1620, 855, 610, 350, [0.112, 0.056, 0.019])
        mg.brighten_bg_radial(b, 330, 890, 560, 330, [0.060, 0.034, 0.016])
        # diagonal light wedge: very quiet forward motion in the ground
        diag = np.exp(-(((0.67 * xn - 0.42 * yn - 0.17) / 0.085) ** 2)) * mg.smoothstep(0.0, 0.8, xn) * 0.022
        b += diag[..., None] * (np.array([239.0, 222.0, 172.0]) / 255.0)[None, None, :]
        rho = np.sqrt(((xx - 960) / 1180.0) ** 2 + ((yy - 540) / 720.0) ** 2)
        b *= (1.0 - 0.44 * np.power(np.clip(rho, 0, 1.2) / 1.2, 1.55))[..., None]
        rng = np.random.default_rng(9026)
        coarse = Image.fromarray(rng.normal(0, 1, (14, 24)).astype(np.float32), mode="F").resize((W, H), Image.Resampling.BICUBIC)
        b += (np.asarray(coarse, dtype=np.float32) * 0.0022)[..., None]
        # faint concentric construction rings centered on the route's final spiral
        for rr, aa in ((362, 0.048), (456, 0.030), (566, 0.020)):
            mg.GraphicsBuilder._add_static_ring(b, 1400, 436, rr, np.asarray(GOLD, dtype=np.float32) / 255.0 * aa, 1.0)
        self.bg = np.clip(b, 0, 1).astype(np.float32)

        sc = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ds = ImageDraw.Draw(sc)
        for x in range(48, W, 48):
            if x % 192:
                ds.line([(x, 0), (x, H)], fill=rgb((222, 194, 136), 0.026), width=1)
        for y in range(48, H, 48):
            if y % 192:
                ds.line([(0, y), (W, y)], fill=rgb((222, 194, 136), 0.026), width=1)
        for x in range(0, W + 1, 192):
            ds.line([(x, 0), (x, H)], fill=rgb((232, 207, 158), 0.050), width=1)
        for y in range(0, H + 1, 192):
            ds.line([(0, y), (W, y)], fill=rgb((232, 207, 158), 0.050), width=1)
        for x in range(96, W, 384):
            for y in range(96, H, 384):
                ds.line([(x - 5, y), (x + 5, y)], fill=rgb((234, 208, 155), 0.20), width=1)
                ds.line([(x, y - 5), (x, y + 5)], fill=rgb((234, 208, 155), 0.20), width=1)
        # editorial split and diagonal construction hints
        ds.line([(936, 164), (936, 766)], fill=rgb((146, 186, 176), 0.12), width=1)
        ds.line([(1104, 706), (1834, 151)], fill=rgb((225, 198, 144), 0.038), width=1)
        ds.line([(84, 778), (889, 192)], fill=rgb((225, 198, 144), 0.030), width=1)
        # FPV screen-corner brackets, deliberately faint
        L = 34
        for (cx0, cy0, sx, sy) in ((42, 42, 1, 1), (W - 42, 42, -1, 1), (42, H - 42, 1, -1), (W - 42, H - 42, -1, -1)):
            ds.line([(cx0, cy0), (cx0 + sx * L, cy0)], fill=rgb((139, 213, 204), 0.34), width=1)
            ds.line([(cx0, cy0), (cx0, cy0 + sy * L)], fill=rgb((139, 213, 204), 0.34), width=1)
            ds.line([(cx0 + sx * 7, cy0 + sy * 7), (cx0 + sx * 7, cy0 + sy * 7)], fill=rgb((223, 190, 127), 0.55), width=2)
        self.scaffold = arr_layer(sc)

    # ----------------------------------------------------------- map linework
    def _build_map(self):
        ctx = self.ctx
        D = self.data
        hi = ctx.new_rgba()
        # green washes
        for cls, col, al, oc, oa in [
            ("grass", (43, 107, 87), 0.12, (110, 178, 143), 0.18),
            ("wood", (55, 119, 93), 0.15, (120, 184, 149), 0.18),
            ("farm", (127, 110, 67), 0.07, (185, 162, 103), 0.13),
        ]:
            m = ctx.new_mask()
            mg.draw_polygon_mask(ctx, m, D["green"][cls], fill=255)
            mg.mask_add_solid(hi, m, col, al)
            om = ctx.new_mask()
            mg.draw_polygon_mask(ctx, om, D["green"][cls], width=2)
            mg.mask_add_solid(hi, om, oc, oa)
        # water
        wm = ctx.new_mask()
        mg.draw_polygon_mask(ctx, wm, D["water"], fill=255)
        mg.mask_add_solid(hi, wm, (59, 157, 179), 0.27)
        om = ctx.new_mask()
        mg.draw_polygon_mask(ctx, om, D["water"], width=3)
        mg.mask_add_solid(hi, om, (111, 221, 216), 0.46)
        # roads (path < lane < local < arterial)
        for cls, oa, width in [("path", 0.11, 1), ("lane", 0.17, 2), ("local", 0.23, 2), ("arterial", 0.37, 3)]:
            polys = D["roads"][cls]
            m = ctx.new_mask()
            mg.draw_polygon_mask(ctx, m, polys, fill=255)
            mg.mask_add_solid(hi, m, (204, 173, 112), 0.05)
            om = ctx.new_mask()
            mg.draw_polygon_mask(ctx, om, polys, width=width)
            mg.mask_add_solid(hi, om, (224, 193, 134), oa)
        # building footprints (266) with hand-made footprint accents
        flat = []
        for b in D["buildings"]:
            flat.extend(b.get("polygons", []))
        m = ctx.new_mask()
        mg.draw_polygon_mask(ctx, m, flat, fill=255)
        mg.mask_add_solid(hi, m, (211, 170, 96), 0.075)
        om = ctx.new_mask()
        mg.draw_polygon_mask(ctx, om, flat, width=2)
        mg.mask_add_solid(hi, om, (233, 199, 134), 0.51)
        for fid, cf in D.get("custom_footprints", {}).items():
            if cf.get("rings"):
                om = ctx.new_mask()
                mg.draw_polygon_mask(ctx, om, cf["rings"], width=3)
                mg.mask_add_solid(hi, om, (244, 210, 150), 0.64)
                cm = ctx.new_mask()
                mg.draw_polygon_mask(ctx, cm, cf["rings"], fill=255)
                mg.mask_add_solid(hi, cm, (213, 171, 96), 0.075)
        # 949 tree stipple
        tm = ctx.new_mask()
        td = ImageDraw.Draw(tm)
        for tr in self.trees:
            px, py = ctx.hp(tr["x"], tr["y"])
            rad = (1.08 + 0.4 * float(tr.get("size", 1.0))) * ctx.ss
            td.ellipse([px - rad, py - rad, px + rad, py + rad], fill=255)
        mg.mask_add_solid(hi, tm, (226, 191, 123), 0.35)
        # boundary
        bp = [ctx.hp(p[0], p[1]) for p in D["boundary"]]
        bm = ctx.new_mask()
        ImageDraw.Draw(bm).line(bp + [bp[0]], fill=255, width=4, joint="curve")
        mg.mask_add_solid(hi, bm, (238, 208, 148), 0.86)
        vm = ctx.new_mask()
        vd = ImageDraw.Draw(vm)
        for px, py in bp:
            vd.ellipse([px - 5, py - 5, px + 5, py + 5], fill=255)
        mg.mask_add_solid(hi, vm, (244, 215, 160), 0.92)
        layer = hi_to_layer(hi, (ctx.w, ctx.h), 3.5, 0.35)
        # feather the crop so the drawing melts into the sheet
        yy, xx = np.mgrid[0 : ctx.h, 0 : ctx.w].astype(np.float32)
        edge = np.minimum.reduce([xx - 8, (ctx.w - 1 - xx) - 18, yy - 6, (ctx.h - 1 - yy) - 8])
        edge = np.clip(edge / 58.0, 0, 1)
        edge = edge * edge * (3 - 2 * edge)
        layer["a"] *= edge
        layer["p"] *= edge[..., None]
        if "g" in layer:
            layer["g"] *= edge[..., None]
        self.map_layer = layer
        self.map_origin = (ctx.cx0, ctx.cy0)

    # ---------------------------------------------------------- flight path
    def _build_path(self):
        ctx = self.ctx
        ctrl = []
        # 01 — east gate & Xuanhuai Avenue, east to west, then dive SW to Siyuan Gate
        ctrl += [(11.45, 0.64), (10.0, 0.63), (8.5, 0.61), (7.0, 0.60), (5.5, 0.59),
                 (4.0, 0.58), (2.5, 0.57), (1.0, 0.56), (-0.3, 0.54), (-1.3, 0.39),
                 (-2.4, 0.02), (-3.5, -0.65), (-4.6, -1.45), (-5.7, -2.35),
                 (-6.8, -3.35), (-7.65, -4.2), (-8.2, -4.72)]
        # 02 — climb north past the white arch
        ctrl += [(-8.75, -4.55), (-9.15, -3.95), (-9.25, -3.1), (-9.05, -2.45),
                 (-8.6, -2.05), (-8.25, -1.96)]
        # 03 — one teardrop orbit skimming the lake and its sail (analytic circle)
        for a in np.deg2rad(np.arange(-90, 281, 12)):
            ctrl.append((-8.25 + 0.46 * np.cos(a), -1.5 + 0.46 * np.sin(a)))
        # 04 — north into the dorm belt, then east along Siyuan North Road
        ctrl += [(-7.95, -1.72), (-7.72, -1.22), (-7.62, -0.55), (-7.57, 0.15),
                 (-7.43, 0.9), (-7.23, 1.65), (-6.98, 2.35), (-6.82, 3.05),
                 (-6.52, 3.52), (-6.08, 3.72), (-5.72, 3.42), (-5.52, 2.92),
                 (-5.35, 2.5), (-4.8, 2.39), (-4.1, 2.37), (-3.2, 2.36),
                 (-2.2, 2.36), (-1.2, 2.37), (-0.2, 2.37), (0.55, 2.35), (1.05, 2.17)]
        # 05 — rise around the new library in a tightening golden spiral
        for deg in np.linspace(45, 45 + 1.65 * 360, 82):
            th = np.deg2rad(deg)
            rr = 1.02 + (0.22 - 1.02) * (deg - 45) / (1.65 * 360)
            ctrl.append((0.34 + rr * np.cos(th), 1.53 + rr * np.sin(th)))
        ctrl.append((0.34, 1.53))
        ctrl_px = np.asarray([ctx.g(x, y) for x, y in ctrl], dtype=np.float64)
        seg = np.hypot(np.diff(ctrl_px[:, 0]), np.diff(ctrl_px[:, 1]))
        cum = np.r_[0.0, np.cumsum(seg)]
        total = float(cum[-1])
        n = int(total / 1.3) + 1
        s = np.linspace(0, total, n)
        x = np.interp(s, cum, ctrl_px[:, 0])
        y = np.interp(s, cum, ctrl_px[:, 1])
        x = gaussian_filter1d(x, 2.2, mode="nearest")
        y = gaussian_filter1d(y, 2.2, mode="nearest")
        self.path_xy = np.stack([x, y], axis=1).astype(np.float32)
        self.N = n
        self.path_hi = (self.path_xy - np.array([CX, CY], dtype=np.float32)) * 2.0
        self.path_hi_list = [tuple(map(float, p)) for p in self.path_hi]
        # trigger fractions computed by closest sample to real landmark coordinates
        self.wp_px = []
        self.wp_frac = []
        for idx, cn, wx, wy, en in WP_WORLD:
            gx, gy = ctx.g(wx, wy)
            j = int(np.argmin(np.hypot(self.path_xy[:, 0] - gx, self.path_xy[:, 1] - gy)))
            self.wp_px.append((float(gx), float(gy)))
            self.wp_frac.append(float(j / (n - 1)))
        # keep trigger fractions monotonic and human-friendly
        for i in range(1, len(self.wp_frac)):
            self.wp_frac[i] = max(self.wp_frac[i], self.wp_frac[i - 1] + 0.015)
        self.path_len_px = total

    # ------------------------------------------------------------- text assets
    def _build_text(self):
        # full-sheet persistent HUD and map chrome
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        im.alpha_composite(mg.make_mark_tile(42), (120 - 21, 82 - 21))
        mg.draw_tracked(d, 146, 75, "SJTU MINHANG  /  FPV DRONE CUT", mg.get_font("av", 15, 2), GOLD, 3.05, opacity=0.95)
        mg.draw_tracked(d, RIGHT, 75, "A CAMPUS IN MINIATURE  /  SPECIAL EPISODE", mg.get_font("av", 12.5, 5),
                        WARM, 2.15, "right", 0.74)
        d.line([(112, 108), (RIGHT, 108)], fill=rgb((128, 180, 174), 0.16), width=1)
        d.line([(112, 996), (RIGHT, 996)], fill=rgb((128, 180, 174), 0.16), width=1)
        mg.draw_tracked(d, 112, 1012, "A FILM INSIDE THE MODEL   /   AN UNOFFICIAL CAMPUS FILM",
                        mg.get_font("av", 11.5, 5), WARM, 2.05, opacity=0.58)
        mg.draw_tracked(d, RIGHT, 1012, "FPV SIDE STORY   /   END CARD   /   MMXXVI",
                        mg.get_font("av", 11.5, 5), WARM, 2.05, "right", 0.58)
        # map caption
        mg.draw_tracked(d, FX0 + 2, 166, "FIG. 03   /   FPV ROUTE TRACE   /   LOW-ALTITUDE CORRIDOR",
                        mg.get_font("av", 11.5, 2), GOLD, 1.95, opacity=0.90)
        mg.draw_tracked(d, FX1 - 2, 166, "N 31.0274°   ·   E 121.4320°", mg.get_font("av", 11.5, 5),
                        WARM, 1.9, "right", 0.75)
        # map frame: hairline, corner brackets, ruler ticks
        d.rectangle([FX0, FY0, FX1, FY1], outline=rgb((143, 183, 174), 0.17), width=1)
        L = 24
        for cx0, cy0, sx, sy in ((FX0, FY0, 1, 1), (FX1, FY0, -1, 1), (FX0, FY1, 1, -1), (FX1, FY1, -1, -1)):
            d.line([(cx0, cy0), (cx0 + sx * L, cy0)], fill=rgb(GOLD, 0.76), width=2)
            d.line([(cx0, cy0), (cx0, cy0 + sy * L)], fill=rgb(GOLD, 0.76), width=2)
        for tx in range(int(FX0 + 40), int(FX1), 48):
            d.line([(tx, FY0), (tx, FY0 + 4)], fill=rgb((160, 200, 187), 0.25), width=1)
        # tiny HUD corner captions around the map window
        mg.draw_tracked(d, FX0 + 17, FY0 + 12, "CAM / 01", mg.get_font("av", 9.5, 2), WARM, 1.45, opacity=0.58)
        mg.draw_tracked(d, FX1 - 17, FY0 + 12, "FPV · 01", mg.get_font("av", 9.5, 2), GOLD, 1.45, "right", 0.70)
        # tiny top-centre drone sight
        d.line([(958, 46), (982, 46)], fill=rgb(CREAM, 0.26), width=1)
        d.line([(970, 34), (970, 58)], fill=rgb(CREAM, 0.26), width=1)
        d.ellipse([966, 42, 974, 50], outline=rgb(GOLD, 0.62), width=1)
        self.hud = arr_layer(im)

        # credits strip, fades in during the last 0.6 s before the hold
        ci = Image.new("RGBA", (W, 76), (0, 0, 0, 0))
        dc = ImageDraw.Draw(ci)
        dc.line([(112, 0), (RIGHT, 0)], fill=rgb((226, 194, 134), 0.17), width=1)
        mg.draw_tracked(dc, 960, 17, "266 BUILDING FOOTPRINTS  ·  7 HANDCRAFTED LANDMARKS  ·  949 TREES  ·  ONE CAMPUS",
                        mg.get_font("av", 13.6, 2), CREAM, 1.9, "center", 0.88)
        mg.draw_tracked(dc, 960, 45, "DATA © OPENSTREETMAP CONTRIBUTORS (ODbL)  ·  MODEL & ORIGINAL SCORE 2026",
                        mg.get_font("av", 11.4, 5), WARM, 1.7, "center", 0.70)
        self.credits = mg.local_to_layer(ci, (0, 776))

        # local title layer (origin 64,190; 900x570)
        self.title_origin = (64, 190)
        self.title_size = (900, 570)
        self.p_kicker = piece("FPV SIDE STORY   /   番外篇 · 终章", "hira", 14.5, 2, GOLD, 2.2, opacity=0.95)
        self.p_small = piece("番外篇   /   LOW-ALTITUDE FLIGHT THROUGH SJTU", "hira", 18.5, 0, WARM, 0.8, opacity=0.88)
        self.p_sub = piece("上海交通大学 · 闵行校区  |  无人机穿行番外篇", "hira", 24.0, 0, CREAM, 0.8, opacity=0.92)
        self.p_log_header = piece("FLIGHT LOG   /   05 WAYPOINTS", "av", 11.0, 2, GOLD, 2.3, opacity=0.86)
        self.p_wp = []
        for idx, cn, wx, wy, en in WP_WORLD:
            p = piece(idx + " " + cn, "hira", 14.0, 2, CREAM, 1.0, opacity=0.95)
            self.p_wp.append(p)
        self.title_font = mg.get_font("song", TITLE_SIZE, 0)
        self.title_tiles = []
        for i, ch in enumerate("穿行交大"):
            col = CREAM if i < 2 else (233, 204, 143)
            tile, iw, ih, bbox = mg.make_char_tile(ch, self.title_font, col, pad=18)
            self.title_tiles.append({"i": i, "tile": tile, "iw": iw, "ih": ih, "pad": 18})

        # flight cursor tile (quad rotor silhouette, supersampled 4x)
        ss = 4
        cs = 52
        cim = Image.new("RGBA", (cs * ss, cs * ss), (0, 0, 0, 0))
        cd = ImageDraw.Draw(cim)
        c = cs * ss / 2
        # dark keyline backing
        cd.ellipse([c - 22 * ss / 4 * 2, c - 22 * ss / 4 * 2, c + 22 * ss / 4 * 2, c + 22 * ss / 4 * 2], fill=rgb((3, 15, 19), 0.55))
        # four rotor dots
        for ang in (45, 135, 225, 315):
            rx = c + math.cos(math.radians(ang)) * 12.5 * ss
            ry = c + math.sin(math.radians(ang)) * 12.5 * ss
            rad = 2.0 * ss
            cd.ellipse([rx - rad, ry - rad, rx + rad, ry + rad], fill=rgb(GOLD_LIGHT, 0.98))
            cd.ellipse([rx - 1.0 * ss, ry - 1.0 * ss, rx + 1.0 * ss, ry + 1.0 * ss], fill=rgb(CREAM, 0.9))
        cd.line([(c - 9 * ss, c), (c + 9 * ss, c)], fill=rgb(CYAN_LIGHT, 0.35), width=max(1, int(0.8 * ss)))
        cd.line([(c, c - 9 * ss), (c, c + 9 * ss)], fill=rgb(CYAN_LIGHT, 0.35), width=max(1, int(0.8 * ss)))
        cd.ellipse([c - 7.8 * ss, c - 7.8 * ss, c + 7.8 * ss, c + 7.8 * ss], outline=rgb((255, 235, 189), 0.98), width=max(1, int(1.3 * ss)))
        cd.ellipse([c - 3.8 * ss, c - 3.8 * ss, c + 3.8 * ss, c + 3.8 * ss], fill=rgb((255, 246, 222), 1.0))
        self.cursor = mg.arr_to_premult(cim.resize((cs, cs), Image.Resampling.LANCZOS))
        self.cursor_size = cs

        # waypoint badges (inactive / active) rendered supersampled and cached
        self.badges_inactive = []
        self.badges_active = []
        for idx, cn, wx, wy, en in WP_WORLD:
            for active, bucket in ((False, self.badges_inactive), (True, self.badges_active)):
                self.badges_inactive_or = None
                bucket.append(self._make_badge(idx, active))

    def _make_badge(self, idx, active):
        ss = 4
        size = 36
        im = Image.new("RGBA", (size * ss, size * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        c = size * ss / 2
        r = 10.5 * ss
        if active:
            d.ellipse([c - r - 1.5 * ss, c - r - 1.5 * ss, c + r + 1.5 * ss, c + r + 1.5 * ss], fill=rgb((4, 18, 22), 0.48))
            d.ellipse([c - r, c - r, c + r, c + r], fill=rgb((235, 203, 140), 0.98), outline=rgb(CREAM, 0.98), width=max(1, int(1.1 * ss)))
            txt = rgb((7, 25, 29), 0.98)
        else:
            d.ellipse([c - r, c - r, c + r, c + r], fill=rgb((5, 21, 25), 0.90), outline=rgb((90, 160, 155), 0.92), width=max(1, int(1.0 * ss)))
            txt = rgb((155, 217, 207), 0.95)
        f = ImageFont.truetype(mg.AVENIR, int(9.6 * ss), index=2)
        bb = f.getbbox(idx)
        d.text((c - (bb[0] + bb[2]) / 2, c - (bb[1] + bb[3]) / 2), idx, font=f, fill=txt)
        return mg.arr_to_premult(im.resize((size, size), Image.Resampling.LANCZOS))

    # ------------------------------------------------------------- particles
    def _build_particles(self):
        rng = np.random.default_rng(7321)
        pal = [GOLD, GOLD_LIGHT, CYAN, CREAM, GOLD]
        self.particles = []
        for _ in range(48):
            self.particles.append({
                "x": float(rng.uniform(62, 1858)),
                "y": float(rng.uniform(125, 965)),
                "r": float(rng.uniform(0.55, 1.55)),
                "phase": float(rng.uniform(0, math.tau)),
                "period": float(rng.uniform(65, 160)),
                "rise": float(rng.uniform(-8, 8)),
                "sway": float(rng.uniform(2, 7)),
                "sway_phase": float(rng.uniform(0, math.tau)),
                "color": pal[int(rng.integers(0, len(pal)))],
                "bright": float(rng.uniform(0.14, 0.50)),
            })


# ===========================================================================
#  ANIMATION
# ===========================================================================
class EndcardAnimator:
    def __init__(self, card: FPVEndcard):
        self.b = card

    def _title_layer(self, n):
        b = self.b
        org = b.title_origin
        layer = Image.new("RGBA", b.title_size, (0, 0, 0, 0))
        dl = ImageDraw.Draw(layer)
        p = fp_line_progress(n)
        # terracotta side bar opens downward
        ap = mg.ease_out_cubic(clip01((n - 4) / 26.0))
        if ap > 0:
            x, y = 90 - org[0], TITLE_TOP - org[1]
            dl.rectangle([x, y, x + 3, y + int(round(188 * ap))], fill=rgb(TERRA, 0.96))
        # kicker
        ka = mg.smoothstep(3, 16, n)
        kdy = (1.0 - mg.ease_out_cubic(clip01((n - 3) / 15.0))) * 8.0
        draw_piece(layer, b.p_kicker, 118, 246, org, ka, kdy)
        # headline: tracking closes from 15 to 8 as the four characters arrive
        track = lerp(15.0, TITLE_TRACK_END, mg.ease_out_cubic(clip01((n - 5) / 48.0)))
        for t in b.title_tiles:
            i = t["i"]
            st = 7 + i * 4
            e = clip01((n - st) / 20.0)
            if e <= 0:
                continue
            op = mg.smoothstep(0.0, 0.55, e)
            x = TITLE_X + i * (TITLE_SIZE + track)
            mg.paste_tile_reveal(layer, t["tile"], (x - org[0], TITLE_TOP - org[1]),
                                  (t["iw"], t["ih"]), t["pad"], e, op, rise_px=20.0)
        # English strap with subtle tracking contraction
        ea = mg.smoothstep(22, 38, n)
        if ea > 0.002:
            edy = (1.0 - mg.ease_out_cubic(clip01((n - 22) / 17.0))) * 9.0
            et = lerp(7.6, 6.0, mg.ease_out_cubic(clip01((n - 22) / 32.0)))
            mg.draw_tracked(dl, 118 - org[0], 500 - org[1] + edy, "A CAMPUS IN MINIATURE  ·  FPV DRONE CUT",
                            mg.get_font("av", 23.5, 2), GOLD_LIGHT, et, opacity=ea * 0.97)
        # small line, subtitle line
        sa = mg.smoothstep(28, 44, n)
        sdy = (1.0 - mg.ease_out_cubic(clip01((n - 28) / 16.0))) * 8.0
        draw_piece(layer, b.p_small, 120, 536, org, sa, sdy)
        ca = mg.smoothstep(33, 49, n)
        cdy = (1.0 - mg.ease_out_cubic(clip01((n - 33) / 16.0))) * 8.0
        draw_piece(layer, b.p_sub, 118, 572, org, ca, cdy)
        # gold rule opens to the right
        rp = mg.ease_out_cubic(clip01((n - 32) / 21.0))
        if rp > 0:
            rx0, ry = 118 - org[0], 614 - org[1]
            rw = int(round(750 * rp))
            if rw > 0:
                dl.rectangle([rx0, ry, rx0 + rw, ry + 1], fill=rgb(GOLD, 0.84))
                dl.rectangle([rx0 + rw, ry - 2, rx0 + rw + 3, ry + 3], fill=rgb(GOLD_LIGHT, 0.94))
        # flight log: header, labels, dots, progress line
        la = mg.smoothstep(15, 28, n)
        if la > 0.002:
            draw_piece(layer, b.p_log_header, 118, 640, org, la * 0.95)
            base_y = 728 - org[1]
            x0, x1 = 118 - org[0], 836 - org[0]
            dl.line([(x0, base_y), (x1, base_y)], fill=rgb((127, 164, 154), 0.30), width=1)
            fill_x = x0 + (x1 - x0) * p
            if p > 0.002:
                dl.line([(x0, base_y), (fill_x, base_y)], fill=rgb(GOLD, 0.86), width=1)
            label_end = 0.0
            for i, pc in enumerate(b.p_wp):
                frac = b.wp_frac[i]
                px = 118 + (836 - 118) * frac
                active = p >= frac - 0.004 or n >= 40
                # keep a clear 24 px gutter between adjacent flight-log labels
                lx = max(118.0, px - 8, label_end + 24.0 if i else 0.0)
                lx = min(lx, 930.0 - pc["w"])
                label_end = lx + pc["w"]
                mg.draw_tracked(dl, lx - org[0], 660 - org[1], (["01", "02", "03", "04", "05"][i] + " " + WP_WORLD[i][1]),
                                mg.get_font("hira", 14.0, 2), CREAM if active else WARM, 1.0,
                                opacity=la * (0.94 if active else 0.42))
                dx = px - org[0]
                if active:
                    dl.ellipse([dx - 4, base_y - 4, dx + 4, base_y + 4], fill=rgb(CREAM, 0.98), outline=rgb(GOLD, 0.98), width=1)
                    dl.ellipse([dx - 2, base_y - 2, dx + 2, base_y + 2], fill=rgb(TERRA, 0.96))
                else:
                    dl.ellipse([dx - 3, base_y - 3, dx + 3, base_y + 3], fill=rgb((5, 21, 25), 0.95), outline=rgb((106, 162, 155), 0.72), width=1)
        return layer

    def _draw_route(self, canvas, n):
        b = self.b
        ctx = b.ctx
        p = fp_line_progress(n)
        # prefix up to the current arc position, with interpolated head
        idxf = p * (b.N - 1)
        i0 = int(idxf)
        fr = idxf - i0
        if i0 >= b.N - 1:
            i0 = b.N - 1
            head = b.path_hi[-1]
            prefix = b.path_hi_list
        else:
            head = b.path_hi[i0] + (b.path_hi[i0 + 1] - b.path_hi[i0]) * fr
            prefix = b.path_hi_list[: i0 + 1] + [(float(head[0]), float(head[1]))]
        hi = Image.new("RGBA", (ctx.hw, ctx.hh), (0, 0, 0, 0))
        d = ImageDraw.Draw(hi)
        if n >= 4:
            if len(prefix) > 1:
                d.line(prefix, fill=(90, 226, 224, 210), width=4, joint="curve")
                tail = prefix[max(0, len(prefix) - 68):]
                if len(tail) > 1:
                    d.line(tail, fill=(245, 221, 165, 248), width=5, joint="curve")
            # soft comet re-reads the completed route once during the hold
            if 42 <= n <= 72:
                t = (n - 42) / 30.0
                env = math.sin(math.pi * t) ** 0.8
                ci = int(t * (b.N - 1))
                a = max(0, ci - 46)
                seg = b.path_hi_list[a : ci + 2]
                if len(seg) > 1 and env > 0.01:
                    d.line(seg, fill=(255, 231, 180, int(205 * env)), width=5, joint="curve")
        arr = np.asarray(hi, dtype=np.float32) / 255.0
        aa = arr[..., 3]
        pp = arr[..., :3] * aa[..., None]
        P, A = mg.resize_premult_layer(pp, aa, (ctx.w, ctx.h))
        G = gaussian_filter(P, sigma=(4.8, 4.8, 0), mode="nearest") * 0.95
        route_layer = {"p": P, "a": A, "g": np.clip(G, 0, 1).astype(np.float32)}
        mg.composite_p(canvas, route_layer, 1.0, origin=(ctx.cx0, ctx.cy0), use_glow=0.95)

        # waypoint badges sit above the trace
        ba = mg.smoothstep(10, 20, n)
        if ba > 0.002:
            for i, (gx, gy) in enumerate(b.wp_px):
                active = p >= b.wp_frac[i] - 0.004 or n >= 40
                badge = (b.badges_active if active else b.badges_inactive)[i]
                mg.composite_p(canvas, badge, ba, origin=(round(gx - 18), round(gy - 18)))

        # cursor, breathing halo, completion rings at the library tower
        if n >= 4:
            if i0 >= b.N - 1:
                hx, hy = float(b.path_xy[-1, 0]), float(b.path_xy[-1, 1])
            else:
                nxt = min(i0 + 1, b.N - 1)
                hx = float(b.path_xy[i0, 0] + (b.path_xy[nxt, 0] - b.path_xy[i0, 0]) * fr)
                hy = float(b.path_xy[i0, 1] + (b.path_xy[nxt, 1] - b.path_xy[i0, 1]) * fr)
            pulse = 0.5 + 0.5 * math.sin(n * 0.60)
            mg.add_ring(canvas, hx, hy, 14.0 + 4.0 * pulse, np.asarray(CYAN, dtype=np.float32) / 255.0,
                        0.17, width=1.0)
            mg.composite_p(canvas, b.cursor, 0.98, origin=(round(hx - b.cursor_size / 2), round(hy - b.cursor_size / 2)))
        if n >= 40:
            t = clip01((n - 40) / 30.0)
            cx, cy = b.wp_px[-1]
            for delay, gain in ((0.0, 1.0), (0.18, 0.68)):
                tt = clip01((n - 40) / 30.0 - delay)
                if tt <= 0 or tt >= 1:
                    continue
                rr = 16 + 126 * mg.ease_out_cubic(tt)
                st = 0.36 * gain * (1.0 - tt) ** 1.7
                mg.add_ring(canvas, cx, cy, rr, np.asarray(GOLD_LIGHT, dtype=np.float32) / 255.0, st, width=1.2)

    def _telemetry(self, n):
        p = fp_line_progress(n)
        passed = sum(1 for f in self.b.wp_frac if p >= f - 0.004) if n >= 4 else 0
        if n >= 40:
            passed = 5
        alt = 3.0 + 29.0 * p
        text = f"TELEMETRY   ALT {alt:02.0f} m   ·   SPD 4.2 m/s   ·   WP {passed:02d} / 05"
        f = mg.get_font("av", 11.4, 2)
        im = Image.new("RGBA", (560, 26), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        mg.draw_tracked(d, 556, 5, text, f, WARM, 1.85, "right", 0.84)
        return im

    def render(self, n):
        b = self.b
        # deep-ink entry over the first 0.33 s
        fade = mg.smoothstep(0, 8, n)
        canvas = b.bg.copy()
        if fade < 0.999:
            canvas *= fade
            canvas += VOID[None, None, :] * (1.0 - fade)
        mg.composite_p(canvas, b.scaffold, mg.smoothstep(0, 16, n) * 0.96)
        # cartographic ground: quiet, real, gold-on-ink
        ma = mg.smoothstep(0, 21, n) * 0.95
        mg.composite_p(canvas, b.map_layer, ma, b.map_origin, use_glow=0.70)
        # slow read-sweep underneath the route
        ub = clip01((n - 8) / 56.0)
        if 0.0 < ub < 1.0:
            ib = (math.sin(math.pi * ub) ** 0.9) * 0.25
            bx = MX0 - 14 + ub * (MW + 28)
            mg.add_beam(canvas, bx, (MX0 - 2, MY0 - 3, MX1 + 4, MY1 + 4),
                        core_w=2.3, glow_w=30.0, halo_w=98.0, tilt=0.04,
                        core_col=(1.0, 0.93, 0.79), glow_col=(0.60, 0.54, 0.34), intensity=ib)
        # flight trace, waypoint badges, drone cursor, tower halo
        self._draw_route(canvas, n)

        # persistent HUD & credits
        ha = mg.smoothstep(2, 14, n)
        mg.composite_p(canvas, b.hud, ha)
        ca = mg.smoothstep(61, 75, n)
        if ca > 0.002:
            mg.composite_p(canvas, b.credits, ca, b.credits["origin"])
        if n >= 18:
            ta = mg.smoothstep(18, 30, n)
            tim = self._telemetry(n)
            mg.composite_p(canvas, arr_layer(tim), ta * 0.94, (RIGHT - 560, 716))

        # left title block
        tl = self._title_layer(n)
        arr = np.asarray(tl, dtype=np.float32) / 255.0
        a = arr[..., 3].copy()
        p = arr[..., :3] * a[..., None]
        g = gaussian_filter(p, sigma=(5.5, 5.5, 0), mode="nearest") * 0.25
        mg.composite_p(canvas, {"p": p, "a": a, "g": np.clip(g, 0, 1).astype(np.float32)},
                       1.0, b.title_origin, use_glow=1.0)

        # sparse drifting light motes
        mg.draw_particles(canvas, b.particles, n, 89, strength=1.0, outro=True)

        # hold, then fade to deep ink, leaving a faint ember around the tower
        fo = mg.smoothstep(80, 89, n)
        if fo > 0:
            k = fo * 0.69
            canvas *= 1.0 - k
            canvas += VOID[None, None, :] * k
            fx, fy = b.wp_px[-1]
            yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
            ember = np.exp(-(((xx - fx) / 285.0) ** 2 + ((yy - fy) / 200.0) ** 2))
            canvas += ember[..., None] * (np.asarray(GOLD_LIGHT, dtype=np.float32) / 255.0)[None, None, :] * (0.020 * fo)
            np.clip(canvas, 0, 1, out=canvas)
        return np.clip(canvas, 0, 1)


# ===========================================================================
#  CONTACT SHEET / CLI
# ===========================================================================
CONTACT_ITEMS = [
    (8, "DEEP-INK ENTRY"),
    (22, "TITLE BREACH / TRACE BEGINS"),
    (40, "ROUTE COMPLETE — FIVE WAYPOINTS"),
    (64, "COMET RE-READ / CREDITS FADE IN"),
    (76, "HERO HOLD — THROUGH THE CAMPUS"),
    (88, "FADE TO DEEP INK"),
]


def make_contact_sheet():
    tw, th, gap, lx = 600, 338, 20, 40
    cols = 3
    cw_total = cols * tw + (cols - 1) * gap
    cw, ch = lx * 2 + cw_total, 946
    # 16:9 thumbs at 600x338 preserve 16:9 (600*9/16=337.5)
    im = Image.new("RGB", (cw, ch), (5, 18, 22))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, cw, 86], fill=(6, 22, 26))
    d.line([(lx, 86), (cw - lx, 86)], fill=(110, 146, 137), width=1)
    d.line([(lx, 86), (lx + 72, 86)], fill=rgb(GOLD, 0.95), width=3)
    mg.draw_tracked(d, lx, 22, "FPV SIDE STORY  /  END CARD CONTACT SHEET", mg.get_font("av", 23, 2), CREAM, 3.0, opacity=0.97)
    mg.draw_tracked(d, lx, 57, "穿行交大 · A CAMPUS IN MINIATURE / FPV DRONE CUT   —   1920×1080 · 24 FPS · 90 F · 3.75 s",
                    mg.get_font("hira", 11.5, 0), WARM, 0.7, opacity=0.85)
    mg.draw_tracked(d, cw - lx, 24, "STUDY 02  /  2026", mg.get_font("av", 12.5, 2), GOLD, 2.4, "right", 0.9)
    mg.draw_tracked(d, cw - lx, 54, "FPV END CARD  /  GLOBAL-FREE LOCAL 00000–00089", mg.get_font("av", 10.0, 5),
                    WARM, 1.4, "right", 0.62)
    y0 = 112
    for i, (gf, cap) in enumerate(CONTACT_ITEMS):
        col, row = i % cols, i // cols
        x = lx + col * (tw + gap)
        y = y0 + row * (th + 62)
        src = OUT_DIR / f"{gf:05d}.png"
        try:
            thim = Image.open(src).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
            im.paste(thim, (x, y))
        except Exception:
            d.rectangle([x, y, x + tw, y + th], outline=rgb(TERRA, 0.8), width=2)
        d.rectangle([x - 1, y - 1, x + tw, y + th], outline=(35, 73, 74), width=1)
        yy = y + th + 11
        mg.draw_tracked(d, x, yy, f"FRAME {gf:03d}   ·   T+{gf / FPS:04.2f}s", mg.get_font("av", 11.2, 2),
                        CREAM, 1.6, opacity=0.84)
        mg.draw_tracked(d, x + tw, yy, cap, mg.get_font("av", 10.0, 2), WARM, 1.25, "right", 0.80)
    mg.draw_tracked(d, lx, 910, "GEN: video/fpv/make_endcard.py  ·  DETERMINISTIC  ·  REAL CAMPUS GEOMETRY  ·  DATA © OPENSTREETMAP CONTRIBUTORS (ODbL)",
                    mg.get_font("av", 10.0, 5), WARM, 1.5, opacity=0.55)
    im.save(CONTACT, format="JPEG", quality=94, optimize=True, subsampling=0)
    return CONTACT


def main(argv=None):
    ap = argparse.ArgumentParser(description="Generate the 90-frame FPV side-story end card.")
    ap.add_argument("--mode", choices=["all", "contact"], default="all")
    ap.add_argument("--still", type=int, default=None, help="render just one local frame to --out")
    ap.add_argument("--out", default="/tmp/fpv_endcard_still.png")
    args = ap.parse_args(argv)
    t0 = time.time()
    b = FPVEndcard()
    an = EndcardAnimator(b)
    if args.still is not None:
        arr = an.render(args.still)
        mg.save_frame(arr, Path(args.out))
        print(f"[still] {args.out} n={args.still} in {time.time() - t0:.1f}s", flush=True)
        return 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if args.mode == "all":
        t1 = time.time()
        for n in range(NFRAMES):
            mg.save_frame(an.render(n), OUT_DIR / f"{n:05d}.png")
            if (n + 1) % 10 == 0 or n == NFRAMES - 1:
                el = time.time() - t1
                print(f"[endcard] {n + 1}/{NFRAMES} frames, {el:.1f}s, {el / (n + 1):.2f}s/frame", flush=True)
        # strict validation of the complete set
        names = {p.name for p in OUT_DIR.glob("*.png")}
        expect = {f"{i:05d}.png" for i in range(NFRAMES)}
        assert names == expect, (len(names), sorted(expect - names)[:5], sorted(names - expect)[:5])
        for n in range(NFRAMES):
            with Image.open(OUT_DIR / f"{n:05d}.png") as im:
                assert im.size == (W, H) and im.mode == "RGB" and im.format == "PNG", (n, im.size, im.mode)
        print(f"[verify] {NFRAMES} PNG frames 1920x1080 RGB — OK ({time.time() - t0:.1f}s total)", flush=True)
    make_contact_sheet()
    print(f"[contact] {CONTACT}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

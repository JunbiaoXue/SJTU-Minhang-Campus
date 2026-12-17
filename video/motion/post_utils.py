"""post_utils.py -- typography, HUD, scrims and the film-look grade for the
SJTU Minhang Campus 3D diorama tour post-composite.

Everything in this module is deterministic and CPU-only.  The heavier static
assets (text layers, scrims, grade LUTs, grain tiles, HUD strips) are built
once in the parent process and inherited by ``fork`` workers copy-on-write.

Only the Python standard library, numpy and Pillow are required.
"""
from __future__ import annotations

import math
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

# ---------------------------------------------------------------------------
# Canvas / timeline constants
# ---------------------------------------------------------------------------
W, H = 1920, 1080
FW, FH = 1920, 960            # native 2:1 EEVEE frame
TOP = 60                      # letterbox top bar
BOTTOM = 1020                 # first row of the bottom letterbox bar
FPS = 24
TOTAL_FRAMES = 1410           # 58.75 s

# ---------------------------------------------------------------------------
# Fonts (macOS system fonts -- same family/index choices as the graphics pass)
# ---------------------------------------------------------------------------
FONT_FILES = {
    "songti": "/System/Library/Fonts/Supplemental/Songti.ttc",
    "hiragino": "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "avenir": "/System/Library/Fonts/Avenir Next.ttc",
}

# role -> (family, ttc index)
F_SONG_BLACK = ("songti", 0)
F_HIRA_W3 = ("hiragino", 0)
F_HIRA_W6 = ("hiragino", 2)
F_AV_REG = ("avenir", 7)
F_AV_MED = ("avenir", 5)
F_AV_DEMI = ("avenir", 2)
F_AV_HEAVY = ("avenir", 8)


def check_fonts() -> list[str]:
    """Return a list of missing font files (empty == all good)."""
    return [p for p in FONT_FILES.values() if not Path(p).is_file()]


@lru_cache(maxsize=None)
def get_font(family: str, index: int, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_FILES[family], int(size), index=int(index))


# ---------------------------------------------------------------------------
# Shot table -- timeline, copy and typographic intents (the single source of truth)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Shot:
    key: str
    start: int
    end: int
    kicker: str
    title: str
    subtitle: str
    layout: str = "bottom_left"       # bottom_left | top_left | center
    in_delay: int = 10                # frames after shot start before fade-in begins
    in_dur: int = 16                  # fade-in length (frames)
    out_dur: int = 14                 # fade-out length (frames)
    out_margin: int = 8               # frames fully clean at the end of the shot
    title_size: int = 68
    title_tracking: float = 1.6
    sub_size: int = 25
    sub_tracking: float = 0.45
    kicker_tracking: float = 3.0
    label: str = ""


SHOTS: tuple[Shot, ...] = (
    Shot("s01_panorama", 120, 299,
         "PROLOGUE  ·  全景",
         "一座可以走进去的校园",
         "266 栋真实建筑底图  ·  7 处手工地标  ·  约 950 棵乔木",
         "top_left", in_delay=14, in_dur=18, out_dur=20, out_margin=8,
         label="校园全景"),
    Shot("s02_eastgate", 300, 404,
         "01  ·  THE EAST GATE",
         "东大门 · 紫气东来",
         "重檐青瓦、朱墙金脊与一对石狮——按华山路老校门风骨再创作",
         "bottom_left", label="东大门"),
    Shot("s03_library", 405, 509,
         "02  ·  THE NEW LIBRARY",
         "新图书馆",
         "玻璃中庭塔与层层退台的白色「书山」，从真实建筑底图中生长而出",
         "bottom_left", label="新图书馆"),
    Shot("s04_sports", 510, 584,
         "06  ·  SPORTS CENTRE",
         "霍英东体育中心",
         "鼓起的充气膜穹顶像一只舒芙蕾，两枚白色体量在此轻盈相拥",
         "top_left", in_delay=6, in_dur=10, out_dur=9, out_margin=5,
         title_size=64, title_tracking=1.4, sub_size=24, label="霍英东体育中心"),
    Shot("s05_dorms", 585, 674,
         "LIFE ON CAMPUS  ·  学生生活",
         "暖黄屋顶的宿舍区",
         "蜂蜜色墙面与陶土红屋顶成排铺开，盛放校园日常",
         "bottom_left", label="学生生活区"),
    Shot("s06_lake", 675, 779,
         "04  ·  SIYUAN LAKE",
         "思源湖 · 迸发的力量",
         "樱花环湖、三片白帆自水面鼓起，倒映着包玉刚图书馆的红砖退台",
         "bottom_left", label="思源湖"),
    Shot("s07_bao", 780, 869,
         "03  ·  BAO YUGANG LIBRARY",
         "包玉刚图书馆",
         "红砖逐级收分，象牙色层间白线像书页，在湖畔堆叠成山",
         "bottom_left", label="包玉刚图书馆"),
    Shot("s08_siyuan_gate", 870, 959,
         "05  ·  SIYUAN GATE",
         "思源门",
         "两道白色弧拱与七根斜拉索，在西南校门写下一个东方的「人」字",
         "bottom_left", label="思源门"),
    Shot("s09_south_gate", 960, 1049,
         "07  ·  SOUTH GATE · ARC DE TRIOMPHE",
         "南大门 · 凯旋门",
         "石拱、柱廊与「交通大学」匾额，庄重收束东区中轴线",
         "bottom_left", label="南大门 · 凯旋门"),
    Shot("s10_commons", 1050, 1169,
         "THE CENTRAL COMMONS",
         "大草坪与致远湖",
         "从高空俯瞰，湖水、环形草坪与林荫步道，拼成校园的绿色心脏",
         "bottom_left", label="大草坪与致远湖"),
    Shot("s11_finale", 1170, 1319,
         "A CAMPUS IN MINIATURE",
         "方寸之间，看见交大",
         "266 栋建筑底图  ·  7 处手工地标  ·  1 座可以漫游的校园",
         "center", in_delay=30, in_dur=22, out_dur=16, out_margin=4,
         title_size=80, title_tracking=2.6, sub_size=25, sub_tracking=0.6,
         kicker_tracking=4.2, label="终章 · 方寸之间，看见交大"),
)

SHOT_BY_KEY = {s.key: s for s in SHOTS}


def shot_at(frame: int) -> Shot | None:
    for s in SHOTS:
        if s.start <= frame <= s.end:
            return s
    return None


#: 3D shot cuts (incoming shot's first frame).  The dissolve window is centred
#: on the cut: [cut - 2, cut + 2] = 5 frames = 0.208 s.
CUTS: tuple[int, ...] = tuple(s.start for s in SHOTS[1:])
TRANSITION_HALF = 2
TRANSITION_N = 2 * TRANSITION_HALF + 1


def transition_at(frame: int):
    """Return (cut, previous_shot, next_shot, progress, incoming_weight, flash)
    for a frame inside a dissolve window, else None.

    progress runs 1/(N+1) .. N/(N+1); the incoming weight is a smoothstep of
    progress and the warm flash peaks exactly on the cut frame.
    """
    for cut in CUTS:
        if cut - TRANSITION_HALF <= frame <= cut + TRANSITION_HALF:
            i = frame - (cut - TRANSITION_HALF)       # 0 .. 4
            p = (i + 1) / (TRANSITION_N + 1)          # 1/6 .. 5/6
            w = float(p * p * (3 - 2 * p))
            flash = float(math.sin(math.pi * p) ** 1.4)
            prev = shot_at(cut - 1)
            nxt = shot_at(cut)
            return cut, prev, nxt, p, w, flash
    return None


def transition_dy(n: int = TRANSITION_HALF) -> int:
    """Small vertical drift (px) shared by both plates during a dissolve so the
    cut breathes like a camera move rather than a plain cross-fade."""
    return n


# ---------------------------------------------------------------------------
# Easing
# ---------------------------------------------------------------------------
def clamp01(x: float) -> float:
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def smoothstep(x: float) -> float:
    x = clamp01(x)
    return x * x * (3.0 - 2.0 * x)


def ease_out_cubic(x: float) -> float:
    x = clamp01(x)
    return 1.0 - (1.0 - x) ** 3


def presence_at(shot: Shot, frame: int) -> float:
    """Opacity envelope of a shot's title block (0..1)."""
    a0 = shot.start + shot.in_delay
    a1 = a0 + shot.in_dur
    b1 = shot.end + 1 - shot.out_margin       # first frame with opacity 0
    b0 = b1 - shot.out_dur                    # first frame of the fade-out
    if frame < a0 or frame >= b1:
        return 0.0
    if frame < a1:
        return smoothstep((frame - a0 + 1) / shot.in_dur)
    if frame < b0:
        return 1.0
    return smoothstep((b1 - frame) / shot.out_dur)


def slide_at(shot: Shot, frame: int, slide_in: int = 14, slide_out: int = 5) -> int:
    """Integer vertical offset (px) of the title block: rise in, drift out."""
    a0 = shot.start + shot.in_delay
    a1 = a0 + shot.in_dur
    b1 = shot.end + 1 - shot.out_margin
    b0 = b1 - shot.out_dur
    if frame < a0 or frame >= b1:
        return 0
    if frame < a1:
        e = (frame - a0 + 1) / shot.in_dur
        return int(round(slide_in * (1.0 - ease_out_cubic(e))))
    if frame >= b0:
        e = 1.0 - (b1 - frame) / shot.out_dur
        return -int(round(slide_out * smoothstep(e)))
    return 0


# ---------------------------------------------------------------------------
# Text rendering helpers
# ---------------------------------------------------------------------------
def _is_latin(ch: str) -> bool:
    """ASCII printable chars use the Latin face; everything else (CJK, CJK
    punctuation, em dashes, curly quotes, middle dot...) uses the CJK face."""
    return ord(ch) < 128


def _pick_font(ch: str, latin_spec, cjk_spec):
    fam, idx, size = (latin_spec if (_is_latin(ch) and latin_spec) else (cjk_spec or latin_spec))
    return get_font(fam, idx, size)


def line_width(text: str, latin_spec, cjk_spec, tracking: float) -> float:
    if not text:
        return 0.0
    total = 0.0
    for ch in text:
        f = _pick_font(ch, latin_spec, cjk_spec)
        total += f.getlength(ch) + tracking
    return total - tracking


def render_tracked(text: str, latin_spec, cjk_spec, tracking: float,
                   top_color, bottom_color=None, alpha: float = 1.0) -> Image.Image:
    """Render one line of tracked text to a tightly-cropped RGBA image.

    ``latin_spec`` / ``cjk_spec`` are (family, ttc_index, size) tuples.  A
    vertical gradient fill (top -> bottom colour) is applied through the
    anti-aliased glyph mask.  Char-by-char drawing is what gives the wide
    cinematic letter-spacing (kerning is intentionally sacrificed).
    """
    if bottom_color is None:
        bottom_color = top_color
    if not text:
        return Image.new("RGBA", (1, 1), (0, 0, 0, 0))

    specs = {(latin_spec or cjk_spec)}
    specs.add(cjk_spec or latin_spec)
    asc = max(get_font(*s).getmetrics()[0] for s in specs)
    desc = max(get_font(*s).getmetrics()[1] for s in specs)
    pad = 4
    total_w = line_width(text, latin_spec, cjk_spec, tracking)
    cw = int(math.ceil(total_w)) + 2 * pad
    chh = int(asc + desc) + 2 * pad
    baseline = pad + asc

    mask = Image.new("L", (cw, chh), 0)
    d = ImageDraw.Draw(mask)
    x = float(pad)
    for ch in text:
        f = _pick_font(ch, latin_spec, cjk_spec)
        if ch != " ":
            d.text((x, baseline), ch, font=f, fill=255, anchor="ls")
        x += f.getlength(ch) + tracking

    bbox = mask.getbbox()
    if bbox is None:
        return Image.new("RGBA", (1, 1), (0, 0, 0, 0))
    # keep 1px of anti-aliasing fringe
    l = max(0, bbox[0] - 1); t = max(0, bbox[1] - 1)
    r = min(cw, bbox[2] + 1); b = min(chh, bbox[3] + 1)
    mask = mask.crop((l, t, r, b))
    w, h = mask.size
    m = np.asarray(mask, dtype=np.float32) / 255.0
    m = np.clip(m * alpha, 0.0, 1.0)
    g = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None, None]
    tc = np.asarray(top_color, dtype=np.float32)[None, None, :]
    bc = np.asarray(bottom_color, dtype=np.float32)[None, None, :]
    rgb = tc * (1.0 - g) + bc * g              # (h,1,3)
    out = np.empty((h, w, 4), dtype=np.uint8)
    out[..., :3] = np.clip(rgb + 0.5, 0, 255).astype(np.uint8)
    out[..., 3] = np.clip(m * 255.0 + 0.5, 0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def _mask_to_rgba(mask: Image.Image, color) -> Image.Image:
    arr = np.zeros((mask.size[1], mask.size[0], 4), dtype=np.uint8)
    arr[..., 0] = color[0]; arr[..., 1] = color[1]; arr[..., 2] = color[2]
    arr[..., 3] = np.asarray(mask, dtype=np.uint8)
    return Image.fromarray(arr, "RGBA")


def make_rule(width: int = 56, height: int = 8, color=(216, 179, 108),
              alpha: float = 0.95) -> Image.Image:
    """Small gold eyebrow rule: a crisp diamond followed by a hairline."""
    S = 4
    big = Image.new("L", (width * S, height * S), 0)
    d = ImageDraw.Draw(big)
    cy = height * S / 2.0
    # diamond: ~7 x 7 px at 1x
    dx0, dx1 = 0, 9 * S
    dy = 7.2 * S / 2.0
    d.polygon([(dx0 + dx1) / 2, cy - dy, dx1, cy, (dx0 + dx1) / 2, cy + dy, dx0, cy], fill=255)
    # hairline from x=17 .. width, 1px @1x (use 3.2px @4x so it survives the resize)
    d.rectangle([17 * S, int(cy - 1.2 * S), width * S, int(cy + 1.2 * S)], fill=235)
    m = big.resize((width, height), Image.Resampling.LANCZOS)
    arr = np.asarray(m, dtype=np.float32) * alpha
    return _mask_to_rgba(Image.fromarray(np.clip(arr + 0.5, 0, 255).astype(np.uint8), "L"), color)


# ---------------------------------------------------------------------------
# Title block
# ---------------------------------------------------------------------------
@dataclass
class BlockLayer:
    key: str
    pm: np.ndarray          # premultiplied RGB float32 (h,w,3), 0..1
    a: np.ndarray           # alpha float32 (h,w), 0..1
    x0: int
    y0: int
    slide_in: int = 14
    slide_out: int = 5


# Palette (warm cream / gold from the brief)
GOLD = (231, 200, 139)        # #E7C88B -- kicker
GOLD_DEEP = (216, 179, 108)   # #D8B36C -- rule
CREAM_TOP = (255, 247, 232)
CREAM_BOTTOM = (239, 220, 190)
SUB_TOP = (247, 239, 223)
SUB_BOTTOM = (232, 220, 199)
SHADOW_RGB = (4, 11, 13)


def _shot_style(shot: Shot) -> dict:
    center = shot.layout == "center"
    if center:
        return dict(title_tr=shot.title_tracking, sub_tr=shot.sub_tracking,
                    kick_l=24, kick_c=21, kick_tr=shot.kicker_tracking)
    return dict(title_tr=shot.title_tracking, sub_tr=shot.sub_tracking,
                kick_l=23, kick_c=20, kick_tr=shot.kicker_tracking)


def build_block_layer(shot: Shot) -> BlockLayer:
    """Lay out + render the whole title block for a shot (incl. soft shadow).

    Returned arrays are cropped to their non-zero alpha bounding box and are
    meant to be alpha-composited at (x0, y0 + slide) in *canvas* coordinates.
    """
    st = _shot_style(shot)
    kick_l = (*F_AV_DEMI, st["kick_l"])
    kick_c = (*F_HIRA_W6, st["kick_c"])
    sub_l = (*F_AV_REG, shot.sub_size - 1)
    sub_c = (*F_HIRA_W3, shot.sub_size)
    title_f = (*F_SONG_BLACK, shot.title_size)

    kicker = render_tracked(shot.kicker, kick_l, kick_c, st["kick_tr"],
                            (238, 207, 148), (214, 174, 102), alpha=1.0)
    title = render_tracked(shot.title, title_f, title_f, st["title_tr"],
                           CREAM_TOP, CREAM_BOTTOM, alpha=1.0)
    subtitle = render_tracked(shot.subtitle, sub_l, sub_c, st["sub_tr"],
                              SUB_TOP, SUB_BOTTOM, alpha=0.96)
    rule = make_rule(56, 8, GOLD_DEEP, 0.96)

    center = shot.layout == "center"
    gap_rule = 16 if center else 15
    gap_kick = 6
    gap_title = 10

    lines = [(rule, gap_rule), (kicker, gap_kick), (title, gap_title), (subtitle, 0)]
    content_w = max(im.size[0] for im, _ in lines)
    content_h = sum(im.size[1] + g for im, g in lines)

    PAD_L = PAD_R = 44
    PAD_T = 28
    PAD_B = 58
    Lw = content_w + PAD_L + PAD_R
    Lh = content_h + PAD_T + PAD_B

    content = Image.new("RGBA", (Lw, Lh), (0, 0, 0, 0))
    y = PAD_T
    for im, gap in lines:
        if center:
            x = (Lw - im.size[0]) // 2
        else:
            x = PAD_L
        content.alpha_composite(im, (x, y))
        y += im.size[1] + gap

    # --- soft shadow (two radii, slight downward offset) -------------------
    alpha_im = content.getchannel("A")
    soft = np.asarray(alpha_im.filter(ImageFilter.GaussianBlur(8.0)), dtype=np.float32) / 255.0
    tight = np.asarray(alpha_im.filter(ImageFilter.GaussianBlur(1.8)), dtype=np.float32) / 255.0
    sh = np.zeros_like(soft)
    sh[3:, :] += soft[:-3, :] * 0.56
    sh[1:, :] += tight[:-1, :] * 0.40
    np.clip(sh, 0.0, 0.82, out=sh)
    shadow = np.zeros((Lh, Lw, 4), dtype=np.uint8)
    shadow[..., 0], shadow[..., 1], shadow[..., 2] = SHADOW_RGB
    shadow[..., 3] = np.clip(sh * 255.0 + 0.5, 0, 255).astype(np.uint8)
    shadow_im = Image.fromarray(shadow, "RGBA")
    layer = Image.alpha_composite(shadow_im, content)

    bbox = layer.getchannel("A").getbbox()
    if bbox is not None:
        layer = layer.crop(bbox)
    arr = np.asarray(layer, dtype=np.float32) / 255.0
    a = arr[..., 3].copy()
    pm = arr[..., :3] * a[..., None]

    # canvas anchor
    if shot.layout == "bottom_left":
        x_left = 108
        content_top = 968 - content_h
        x0 = x_left - PAD_L
        y0 = content_top - PAD_T
        slide_in, slide_out = 14, 5
    elif shot.layout == "top_left":
        x_left = 108
        content_top = 96
        x0 = x_left - PAD_L
        y0 = content_top - PAD_T
        slide_in, slide_out = 12, 5
    elif shot.layout == "center":
        content_top = 956 - content_h
        x0 = (W - content_w) // 2 - PAD_L
        y0 = content_top - PAD_T
        slide_in, slide_out = 18, 6
    else:
        raise ValueError(f"unknown layout: {shot.layout}")

    if bbox is not None:
        x0 += bbox[0]
        y0 += bbox[1]

    return BlockLayer(shot.key, pm.astype(np.float32), a.astype(np.float32),
                      int(x0), int(y0), slide_in, slide_out)


# ---------------------------------------------------------------------------
# Scrims (soft ink gradient guarantees legibility on light and busy frames)
# ---------------------------------------------------------------------------
@dataclass
class Scrim:
    a: np.ndarray           # float32, cropped
    y0: int
    y1: int
    x0: int
    x1: int
    color: np.ndarray       # float32 (3,), 0..1


SCRIM_RGB = np.array([4, 13, 15], dtype=np.float32) / 255.0


def build_scrim(shot: Shot) -> Scrim:
    yy = (np.arange(FH, dtype=np.float32)[:, None] + 0.5) / FH
    xx = (np.arange(FW, dtype=np.float32)[None, :] + 0.5) / FW
    if shot.layout == "bottom_left":
        v = np.clip((yy - 0.545) / (1.0 - 0.545), 0.0, 1.0)
        av = (v * v * (3.0 - 2.0 * v)) ** 1.12 * 0.88
        w = np.clip((0.84 - xx) / 0.84, 0.0, 1.0)
        hw = 0.60 + 0.40 * (w * w * (3.0 - 2.0 * w))
        a = av * hw
    elif shot.layout == "top_left":
        ax = np.clip((0.72 - xx) / 0.72, 0.0, 1.0)
        ay = np.clip((0.68 - yy) / 0.68, 0.0, 1.0)
        a = 0.70 * (ax ** 1.35) * (ay ** 1.2)
    elif shot.layout == "center":
        v = np.clip((yy - 0.49) / (1.0 - 0.49), 0.0, 1.0)
        av = (v * v * (3.0 - 2.0 * v)) ** 1.08 * 0.90
        cx = np.exp(-((xx - 0.5) / 0.44) ** 2).astype(np.float32)
        a = av * (0.80 + 0.20 * cx)
    else:
        raise ValueError(shot.layout)

    a = np.clip(a, 0.0, 1.0).astype(np.float32)
    ys, xs = np.nonzero(a > 0.003)
    y0 = max(0, int(ys.min()) - 2); y1 = min(FH, int(ys.max()) + 3)
    x0 = max(0, int(xs.min()) - 2); x1 = min(FW, int(xs.max()) + 3)
    return Scrim(a[y0:y1, x0:x1].copy(), y0, y1, x0, x1, SCRIM_RGB)


# ---------------------------------------------------------------------------
# Film look -- fast LUT/channel-curve grade + highlight bloom + vignette
# ---------------------------------------------------------------------------
def _sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


class Look:
    """Pre-computed grade assets (LUTs, vignette, grain)."""

    def __init__(self, grain_seed: int = 20261216, grain_std: float = 1.8,
                 grain_tiles: int = 12):
        x = np.arange(256, dtype=np.float32) / 255.0
        # gentle S contrast (endpoints preserved)
        c = 0.16
        xc = np.clip(x + c * (x - 0.5) * (1.0 - (2.0 * x - 1.0) ** 2), 0.0, 1.0)
        hi = _sstep(0.58, 0.95, xc)
        sh = 1.0 - _sstep(0.10, 0.48, xc)
        r = (xc + hi * 0.028 - sh * 0.008) * 1.012
        g = (xc + hi * 0.012 + sh * 0.004) * 1.000
        b = (xc - hi * 0.012 + sh * 0.014) * 0.985
        lut = []
        for ch in (r, g, b):
            lut.extend(np.clip(ch * 255.0 + 0.5, 0, 255).astype(np.uint8).tolist())
        self.lut = lut

        # highlight mask for the soft bloom (luma LUT)
        bl = np.clip((x - 0.62) / (0.82 - 0.62), 0.0, 1.0) ** 1.3
        self.bloom_lut = np.clip(bl * 255.0 + 0.5, 0, 255).astype(np.uint8).tolist()
        self.bloom_strength = 0.35

        # elliptical vignette: 1 at centre, ~0.85 at the extreme corners
        yy, xx = np.mgrid[0:FH, 0:FW].astype(np.float32)
        dx = (xx / (FW - 1) - 0.5) * 2.0
        dy = (yy / (FH - 1) - 0.5) * 2.0
        rr = np.sqrt(dx * dx + dy * dy) / math.sqrt(2.0)
        vig = np.clip((1.0 - 0.15 * rr ** 2.3) * 255.0 + 0.5, 0, 255).astype(np.uint8)
        self.vig_rgb = Image.fromarray(vig, "L").convert("RGB")

        # fine film grain: deterministic signed int16 tiles, shared via fork
        rng = np.random.default_rng(grain_seed)
        self.grain = [rng.normal(0.0, grain_std, (FH, FW)).astype(np.int16)
                      for _ in range(grain_tiles)]

    def grade(self, im: Image.Image) -> Image.Image:
        """Input RGB 1920x960 PIL image; returns a new graded RGB image."""
        im = im.point(self.lut)
        # saturation +10% via C-level grayscale blend (same as ImageEnhance.Color)
        gray = im.convert("L").convert("RGB")
        im = Image.blend(gray, im, 1.10)

        # very soft highlight bloom: threshold, quarter-res blur, screen, blend
        l = im.convert("L")
        hl = l.point(self.bloom_lut)
        bs = ImageChops.multiply(im, Image.merge("RGB", (hl, hl, hl)))
        bs = bs.resize((FW // 4, FH // 4), Image.Resampling.BILINEAR)
        bs = bs.filter(ImageFilter.GaussianBlur(5.5))
        bs = bs.resize((FW, FH), Image.Resampling.BILINEAR)
        im = Image.blend(im, ImageChops.screen(im, bs), self.bloom_strength)

        im = ImageChops.multiply(im, self.vig_rgb)
        return im

    def add_grain(self, frame_arr: np.ndarray, frame: int) -> np.ndarray:
        """frame_arr: uint8 (960,1920,3) -> uint8 with fine signed grain."""
        tile = self.grain[frame % len(self.grain)]
        x = frame_arr.astype(np.int16)
        x += tile[..., None]
        np.clip(x, 0, 255, out=x)
        return x.astype(np.uint8)


# ---------------------------------------------------------------------------
# Letterbox bars + persistent HUD (static, rendered once)
# ---------------------------------------------------------------------------
def _vgrad_strip(base_top, base_bottom, seed: int) -> np.ndarray:
    """60x1920x3 uint8 bar with subtle vertical gradient and static grain."""
    h = 60
    t = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None, None]
    top = np.asarray(base_top, dtype=np.float32)[None, None, :]
    bot = np.asarray(base_bottom, dtype=np.float32)[None, None, :]
    strip = top * (1.0 - t) + bot * t
    strip = np.broadcast_to(strip, (h, W, 3)).copy()
    # very mild horizontal warm-left -> cool-right drift
    xr = np.linspace(-1.0, 1.0, W, dtype=np.float32)[None, :]
    strip[..., 0] += xr * 1.2
    strip[..., 2] -= xr * 0.6
    rng = np.random.default_rng(seed)
    strip += rng.normal(0.0, 0.9, (h, W, 1)).astype(np.float32)
    return np.clip(strip + 0.5, 0, 255).astype(np.uint8)


def _paste_rgba_rgb(strip_arr: np.ndarray, layer: Image.Image, x: int, y: int) -> None:
    """Alpha-composite RGBA layer onto an RGB uint8 strip array in place."""
    if layer.mode != "RGBA":
        layer = layer.convert("RGBA")
    lw, lh = layer.size
    x = int(round(x)); y = int(round(y))
    sx0 = max(0, x); sy0 = max(0, y)
    sx1 = min(strip_arr.shape[1], x + lw); sy1 = min(strip_arr.shape[0], y + lh)
    if sx1 <= sx0 or sy1 <= sy0:
        return
    sub = np.asarray(layer.crop((sx0 - x, sy0 - y, sx1 - x, sy1 - y)), dtype=np.float32) / 255.0
    dst = strip_arr[sy0:sy1, sx0:sx1].astype(np.float32)
    a = sub[..., 3:4]
    out = dst * (1.0 - a) + sub[..., :3] * 255.0 * a
    strip_arr[sy0:sy1, sx0:sx1] = np.clip(out + 0.5, 0, 255).astype(np.uint8)


def _make_wordmark(text: str, family_spec, size: int, tracking: float,
                   top, bottom=None, alpha: float = 1.0) -> Image.Image:
    fam, idx = family_spec
    spec = (fam, idx, size)
    return render_tracked(text, spec, spec, tracking, top, bottom, alpha)


def build_hud_assets():
    """Returns (top_strip uint8 60x1920x3, bottom_strip uint8 60x1920x3,
    corner overlays list of (x,y,premul_rgb,alpha))."""
    top = _vgrad_strip((4, 10, 12), (11, 25, 24), 11)
    bot = _vgrad_strip((11, 23, 22), (3, 9, 11), 12)

    # 1px warm-gold hairlines on the frame-facing edge of both bars
    for arr, row in ((top, 59), (bot, 0)):
        line = arr[row].astype(np.float32) * 0.58 + np.array([216, 179, 108], dtype=np.float32) * 0.42
        arr[row] = np.clip(line + 0.5, 0, 255).astype(np.uint8)

    # ---------------- top bar ------------------------------------------------
    # small gold diamond marker
    mk = Image.new("L", (28 * 4, 28 * 4), 0)
    md = ImageDraw.Draw(mk)
    cx = cy_ = 14 * 4
    md.polygon([(cx, cy_ - 4.6 * 4), (cx + 4.6 * 4, cy_), (cx, cy_ + 4.6 * 4), (cx - 4.6 * 4, cy_)], fill=255)
    md.ellipse([cx - 1.2 * 4, cy_ - 1.2 * 4, cx + 1.2 * 4, cy_ + 1.2 * 4], fill=0)
    mk = mk.resize((28, 28), Image.Resampling.LANCZOS)
    mk_rgba = _mask_to_rgba(mk, (231, 200, 139))
    _paste_rgba_rgb(top, mk_rgba, 48, 16)

    wm = _make_wordmark("A FILM INSIDE THE MODEL", F_AV_MED, 13, 3.0,
                        (226, 203, 159), alpha=0.92)
    _paste_rgba_rgb(top, wm, 86, (60 - wm.size[1]) / 2)

    right_t = _make_wordmark("SJTU / 3D CAMPUS TOUR", F_AV_REG, 12, 2.6,
                             (176, 177, 162), alpha=0.64)
    _paste_rgba_rgb(top, right_t, 1856 - right_t.size[0], (60 - right_t.size[1]) / 2)

    # ---------------- bottom bar --------------------------------------------
    brand = _make_wordmark("方寸交大", F_SONG_BLACK, 26, 2.0,
                           (247, 232, 203), (223, 199, 158), alpha=1.0)
    _paste_rgba_rgb(bot, brand, 64, (60 - brand.size[1]) / 2 + 1)

    # thin vertical divider
    dx = 64 + brand.size[0] + 18
    div = Image.new("RGBA", (2, 20), (0, 0, 0, 0))
    da = np.zeros((20, 2, 4), dtype=np.uint8)
    da[..., 0], da[..., 1], da[..., 2] = 216, 179, 108
    da[..., 3] = 120
    da[2:18, :, 3] = 135
    div = Image.fromarray(da, "RGBA")
    _paste_rgba_rgb(bot, div, dx, 20)

    en = _make_wordmark("A CAMPUS IN MINIATURE", F_AV_MED, 12, 3.1,
                        (224, 192, 135), alpha=0.92)
    _paste_rgba_rgb(bot, en, dx + 20, (60 - en.size[1]) / 2)

    coords = _make_wordmark("31.027°N    121.432°E    ·    SHANGHAI", F_AV_MED, 12, 2.2,
                            (191, 184, 163), alpha=0.72)
    _paste_rgba_rgb(bot, coords, 1856 - coords.size[0], (60 - coords.size[1]) / 2)

    # ---------------- corner finder ticks (inside the 2:1 frame) ------------
    overlays = []
    tick = 22      # length
    inset_x = 30
    inset_y = 16   # from frame top/bottom
    col = (226, 198, 140)
    al = 80        # ~0.31 alpha

    def tick_layer(direction: str):
        S = 4
        w = h = tick + 4
        m = Image.new("L", (w * S, h * S), 0)
        d = ImageDraw.Draw(m)
        left = direction in ("tl", "bl")
        top_side = direction in ("tl", "tr")
        x0 = (1 if left else w - 2) * S
        y0 = (1 if top_side else h - 2) * S
        sx = 1 if left else -1
        sy = 1 if top_side else -1
        d.line([(x0, y0), (x0 + sx * tick * S, y0)], fill=255, width=int(1.3 * S))
        d.line([(x0, y0), (x0, y0 + sy * tick * S)], fill=255, width=int(1.3 * S))
        m = m.resize((w, h), Image.Resampling.LANCZOS)
        ma = np.asarray(m, dtype=np.float32) * (al / 255.0)
        return _mask_to_rgba(Image.fromarray(np.clip(ma + 0.5, 0, 255).astype(np.uint8), "L"), col)

    # ticks live inside the frame -> keep as overlays applied per frame (small)
    tl = tick_layer("tl")
    overlays.append((inset_x, TOP + inset_y, tl))
    tr = tick_layer("tr"); overlays.append((W - inset_x - tr.size[0], TOP + inset_y, tr))
    bl = tick_layer("bl"); overlays.append((inset_x, BOTTOM - inset_y - bl.size[1], bl))
    br = tick_layer("br"); overlays.append((W - inset_x - br.size[0], BOTTOM - inset_y - br.size[1], br))

    pm_overlays = []
    for x, y, im in overlays:
        arr = np.asarray(im, dtype=np.float32) / 255.0
        pm_overlays.append((int(x), int(y), arr[..., :3] * arr[..., 3:4], arr[..., 3].copy()))

    return top, bot, pm_overlays


# ---------------------------------------------------------------------------
# Preview-only placeholder for opening (0-119) / end card (1320-1409) frames
# ---------------------------------------------------------------------------
def make_placeholder(frame: int) -> Image.Image:
    """A clearly-labelled stand-in used ONLY by ``--preview`` when the other
    agent's graphics_frames/{frame}.png does not exist yet."""
    y = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, W, dtype=np.float32)[None, :]
    bg = np.empty((H, W, 3), dtype=np.float32)
    bg[..., 0] = 6 + 9 * y + 4 * (1 - x)
    bg[..., 1] = 15 + 17 * y + 3 * (1 - x)
    bg[..., 2] = 18 + 15 * y + 2 * (1 - x)
    # soft centre glow
    g = np.exp(-(((x - 0.5) / 0.42) ** 2 + ((y - 0.50) / 0.36) ** 2))
    bg += g[..., None] * np.array([15.0, 22.0, 20.0], dtype=np.float32)
    arr = np.clip(bg, 0, 255).astype(np.uint8)
    im = Image.fromarray(arr, "RGB").convert("RGBA")

    opening = frame < 120
    if opening:
        kick = "OPENING SEQUENCE  ·  MOTION GRAPHICS PLACEHOLDER"
        title = "方寸交大"
        sub = "A CAMPUS IN MINIATURE"
    else:
        kick = "END CARD  ·  MOTION GRAPHICS PLACEHOLDER"
        title = "方寸之间，看见交大"
        sub = "A CAMPUS IN MINIATURE"

    k = render_tracked(kick, (*F_AV_DEMI, 20), (*F_HIRA_W6, 19), 3.2,
                       (222, 190, 130), alpha=0.9)
    t = render_tracked(title, (*F_SONG_BLACK, 112), (*F_SONG_BLACK, 112), 4.0,
                       (255, 246, 228), (230, 207, 167), 1.0)
    s = render_tracked(sub, (*F_AV_MED, 22), (*F_HIRA_W3, 20), 5.5,
                       (234, 209, 161), alpha=0.88)
    line = make_rule(64, 8, GOLD_DEEP, 0.9)

    cx = W // 2
    ty = 430
    for lay, yy in ((k, ty), (line, ty + 42), (t, ty + 68), (s, ty + 68 + t.size[1] + 30)):
        im.alpha_composite(lay, (cx - lay.size[0] // 2, yy))

    # disclaimer making it unmistakable that this is not final artwork
    d1 = render_tracked("占位预览 PLACEHOLDER  ·  graphics_frames/%05d.png 尚未就绪" % frame,
                        (*F_AV_REG, 18), (*F_HIRA_W3, 18), 0.8,
                        (155, 164, 156), alpha=0.75)
    im.alpha_composite(d1, (cx - d1.size[0] // 2, H - 124))
    d2 = render_tracked("最终片头 / 片尾由 motion-graphics 子任务提供，--render 原样读取。",
                        (*F_HIRA_W3, 17), (*F_HIRA_W3, 17), 0.5,
                        (129, 140, 134), alpha=0.65)
    im.alpha_composite(d2, (cx - d2.size[0] // 2, H - 90))
    return im.convert("RGB")


# ---------------------------------------------------------------------------
# Small shared helpers
# ---------------------------------------------------------------------------
def format_ranges(nums) -> str:
    """Compact '1–3, 7, 10–12' formatter for missing-frame reports."""
    nums = sorted(set(int(n) for n in nums))
    if not nums:
        return ""
    out = []
    a = b = nums[0]
    for n in nums[1:]:
        if n == b + 1:
            b = n
        else:
            out.append(f"{a}" if a == b else f"{a}–{b}")
            a = b = n
    out.append(f"{a}" if a == b else f"{a}–{b}")
    return ", ".join(out)


def parse_frame_spec(spec: str) -> list[int]:
    """Parse '405,510,870' / '120-180,300' / 'all' / 'reps'."""
    s = spec.strip().lower()
    if s in ("all", "*"):
        return list(range(TOTAL_FRAMES))
    if s in ("reps", "preview", "default"):
        return list(PREVIEW_REPS)
    out = set()
    for part in spec.replace(" ", "").split(","):
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            a, b = int(a), int(b)
            if a > b:
                raise ValueError(f"bad range: {part}")
            out.update(range(a, b + 1))
        else:
            out.add(int(part))
    bad = [n for n in out if n < 0 or n >= TOTAL_FRAMES]
    if bad:
        raise ValueError(f"frame numbers out of range 0..{TOTAL_FRAMES - 1}: {format_ranges(bad)}")
    return sorted(out)


#: curated representative frames for the look-development contact sheet
PREVIEW_REPS: tuple[int, ...] = (
    # opening placeholder
    60,
    # s01 panorama (fade-in / full / fade-out)
    140, 190, 281,
    # s02 east gate
    318, 350, 390,
    # s03 new library
    422, 456, 495,
    # s04 sports centre
    520, 548, 575,
    # s05 dorms
    600, 630, 660,
    # s06 siyuan lake
    690, 724, 765,
    # s07 bao yugang library
    797, 824, 856,
    # s08 siyuan gate
    887, 914, 946,
    # s09 south gate
    977, 1004, 1036,
    # s10 central commons
    1068, 1104, 1155,
    # s11 finale (clean / title / fade-out)
    1192, 1240, 1308,
    # one frame on every cut (dissolve centre)
    300, 405, 510, 585, 675, 780, 870, 960, 1050, 1170,
    # end-card placeholder
    1360,
)

#: (frame, caption) plan for post_contact.jpg -- 4 x 4 = 16 tiles
CONTACT_PLAN: tuple[tuple[int, str], ...] = (
    (60, "OPENING  ·  graphics_frames"),
    (190, "S01  ·  校园全景"),
    (300, "CUT  ·  S1 → S2  dissolve"),
    (350, "S02  ·  东大门"),
    (456, "S03  ·  新图书馆"),
    (548, "S04  ·  霍英东体育中心"),
    (630, "S05  ·  暖黄屋顶的宿舍区"),
    (724, "S06  ·  思源湖"),
    (824, "S07  ·  包玉刚图书馆"),
    (914, "S08  ·  思源门"),
    (1004, "S09  ·  南大门 · 凯旋门"),
    (1104, "S10  ·  大草坪与致远湖"),
    (585, "CUT  ·  S4 → S5  dissolve"),
    (1192, "S11  ·  clean reveal (1.2 s)"),
    (1240, "S11  ·  finale title"),
    (1360, "END CARD  ·  graphics_frames"),
)

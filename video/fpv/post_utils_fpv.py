"""post_utils_fpv.py -- independent helpers for the SJTU FPV drone cut.

Full-frame 1920x1080 FPV episode (540 frames @ 24 fps, 22.5 s):
  frames   0-449 : FPV EEVEE renders  (4 shots: 0-89 / 90-179 / 180-299 / 300-449)
  frames 450-539 : end-card frames (local 0-89), read directly and re-encoded as JPEG

Nothing here imports or modifies the main film's post.py / post_utils.py.
Only numpy + Pillow are required.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

W, H = 1920, 1080
FPS = 24
TOTAL_FRAMES = 540
RENDER_END = 449              # last FPV 3D frame
ENDCARD_START = 450           # first end-card film frame (local 0)
ENDCARD_COUNT = 90

# ---------------------------------------------------------------------------
# System fonts (same families as the main film)
# ---------------------------------------------------------------------------
FONT_FILES = {
    "songti": "/System/Library/Fonts/Supplemental/Songti.ttc",
    "hiragino": "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "avenir": "/System/Library/Fonts/Avenir Next.ttc",
}
F_SONG_BLACK = ("songti", 0)
F_HIRA_W3 = ("hiragino", 0)
F_HIRA_W6 = ("hiragino", 2)
F_AV_REG = ("avenir", 7)
F_AV_MED = ("avenir", 5)
F_AV_DEMI = ("avenir", 2)
F_AV_HEAVY = ("avenir", 8)


def check_fonts() -> list[str]:
    return [p for p in FONT_FILES.values() if not Path(p).is_file()]


@lru_cache(maxsize=None)
def get_font(family: str, index: int, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_FILES[family], int(size), index=int(index))


# ---------------------------------------------------------------------------
# FPV shots & copy
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class FpvShot:
    index: int
    key: str
    start: int
    end: int
    chapter: str
    chapter_en: str
    chapter_sub: str
    mock_key: str


FPV_SHOTS: tuple[FpvShot, ...] = (
    FpvShot(1, "s01_xuanhuai", 0, 89,
            "01 / 宣怀大道",
            "XUANHUAI AVENUE · TREE-LINED CORRIDOR",
            "从东大门内侧起飞，沿着林荫中轴线低空切入校园",
            "shot0"),
    FpvShot(2, "s02_arch_lake", 90, 179,
            "02 / 思源门 → 思源湖",
            "UNDER THE ARCH · LAKE SKIM",
            "从双弧白拱下一钻而过，贴着湖面掠过白帆",
            "shot1"),
    FpvShot(3, "s03_dorm_canyon", 180, 299,
            "03 / 宿舍楼宇峡谷",
            "RESIDENTIAL CANYONS",
            "在暖黄与陶土红的楼群之间穿梭",
            "shot2"),
    FpvShot(4, "s04_tower_ascent", 300, 449,
            "04 / 绕塔攀升",
            "TOWER ASCENT",
            "贴着玻璃中庭塔盘旋拉升，把校园尽收眼底",
            "shot3"),
)
INTERIOR_CUTS = (90, 180, 300)


def shot_at(frame: int) -> FpvShot | None:
    for s in FPV_SHOTS:
        if s.start <= frame <= s.end:
            return s
    return None


def frame_tag(frame: int) -> str:
    if frame >= ENDCARD_START:
        return "endcard"
    s = shot_at(frame)
    return s.key if s else "unknown"


# ---------------------------------------------------------------------------
# Timing envelopes for the title layers
# ---------------------------------------------------------------------------
def clamp01(x: float) -> float:
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def smoothstep(x: float) -> float:
    x = clamp01(x)
    return x * x * (3.0 - 2.0 * x)


def ease_out_cubic(x: float) -> float:
    x = clamp01(x)
    return 1.0 - (1.0 - x) ** 3


def opening_alpha(frame: int) -> float:
    """Opening title: visible F5..F52 (fade in 5-18, hold 19-38, out 39-52)."""
    if frame < 5 or frame >= 53:
        return 0.0
    if frame < 19:
        return smoothstep((frame - 5 + 1) / 14.0)
    if frame < 39:
        return 1.0
    return smoothstep((53 - frame) / 14.0)


def opening_slide(frame: int) -> int:
    if frame < 5 or frame >= 19:
        return 0
    return int(round(18.0 * (1.0 - ease_out_cubic((frame - 5 + 1) / 14.0))))


def chapter_alpha(shot: FpvShot, frame: int) -> float:
    """Per-shot chapter block: local 6..35 (in 6-15, hold 16-25, out 26-35)."""
    lf = frame - shot.start
    if lf < 6 or lf >= 36:
        return 0.0
    if lf < 16:
        return smoothstep((lf - 6 + 1) / 10.0)
    if lf < 26:
        return 1.0
    return smoothstep((36 - lf) / 10.0)


def chapter_slide(shot: FpvShot, frame: int) -> int:
    lf = frame - shot.start
    if lf < 6 or lf >= 16:
        return 0
    return int(round(12.0 * (1.0 - ease_out_cubic((lf - 6 + 1) / 10.0))))


# ---------------------------------------------------------------------------
# Text rendering (tracked PIL text, vertical gradient fill, tight crop)
# ---------------------------------------------------------------------------
_EXTRA_LATIN = set("·−×°")


def _is_latin(ch: str) -> bool:
    return ord(ch) < 128 or ch in _EXTRA_LATIN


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
    """Render one tracked text line to a tightly cropped RGBA image."""
    if bottom_color is None:
        bottom_color = top_color
    if not text:
        return Image.new("RGBA", (1, 1), (0, 0, 0, 0))
    specs = {latin_spec or cjk_spec, cjk_spec or latin_spec}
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
    l = max(0, bbox[0] - 1); t = max(0, bbox[1] - 1)
    r = min(cw, bbox[2] + 1); b = min(chh, bbox[3] + 1)
    mask = mask.crop((l, t, r, b))
    w, h = mask.size
    m = np.asarray(mask, dtype=np.float32) / 255.0
    m = np.clip(m * alpha, 0.0, 1.0)
    g = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None, None]
    tc = np.asarray(top_color, dtype=np.float32)[None, None, :]
    bc = np.asarray(bottom_color, dtype=np.float32)[None, None, :]
    rgb = tc * (1.0 - g) + bc * g
    out = np.empty((h, w, 4), dtype=np.uint8)
    out[..., :3] = np.clip(rgb + 0.5, 0, 255).astype(np.uint8)
    out[..., 3] = np.clip(m * 255.0 + 0.5, 0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def _mask_to_rgba(mask: Image.Image, color) -> Image.Image:
    arr = np.zeros((mask.size[1], mask.size[0], 4), dtype=np.uint8)
    arr[..., 0] = color[0]; arr[..., 1] = color[1]; arr[..., 2] = color[2]
    arr[..., 3] = np.asarray(mask, dtype=np.uint8)
    return Image.fromarray(arr, "RGBA")


def scale_alpha(layer: Image.Image, k: float) -> Image.Image:
    if k >= 0.999:
        return layer
    k = max(0.0, k)
    a = layer.getchannel("A").point(lambda v: int(v * k + 0.5))
    out = layer.copy()
    out.putalpha(a)
    return out


def make_rule(width: int = 64, height: int = 8, color=(216, 179, 108),
              alpha: float = 0.95) -> Image.Image:
    S = 4
    big = Image.new("L", (width * S, height * S), 0)
    d = ImageDraw.Draw(big)
    cy = height * S / 2.0
    dx0, dx1 = 0, 10 * S
    dy = 7.4 * S / 2.0
    d.polygon([(dx0 + dx1) / 2, cy - dy, dx1, cy, (dx0 + dx1) / 2, cy + dy, dx0, cy], fill=255)
    d.rectangle([18 * S, int(cy - 1.15 * S), width * S, int(cy + 1.15 * S)], fill=235)
    m = big.resize((width, height), Image.Resampling.LANCZOS)
    arr = np.asarray(m, dtype=np.float32) * alpha
    return _mask_to_rgba(Image.fromarray(np.clip(arr + 0.5, 0, 255).astype(np.uint8), "L"), color)


# palette
CREAM = (247, 240, 222)
CREAM_TOP = (255, 247, 232)
CREAM_BOTTOM = (236, 213, 178)
GOLD = (230, 197, 134)
GOLD_DEEP = (216, 179, 108)
CYAN = (150, 220, 221)
RED = (231, 92, 79)
SHADOW_RGB = (4, 11, 13)


def _stack_block(items, left_x: int, top_y: int):
    """Stack (layer, gap_after) items into a soft-shadowed RGBA block.

    Returns (block_rgba, x0, y0); x0/y0 is the top-left of the cropped block
    in 1920x1080 canvas coordinates.
    """
    content_w = max(im.size[0] for im, _ in items)
    content_h = sum(im.size[1] + g for im, g in items)
    PL = PR = 48
    PT = 30
    PB = 60
    Lw, Lh = content_w + PL + PR, content_h + PT + PB
    content = Image.new("RGBA", (Lw, Lh), (0, 0, 0, 0))
    y = PT
    for im, gap in items:
        content.alpha_composite(im, (PL, y))
        y += im.size[1] + gap
    alpha_im = content.getchannel("A")
    soft = np.asarray(alpha_im.filter(ImageFilter.GaussianBlur(8.5)), dtype=np.float32) / 255.0
    tight = np.asarray(alpha_im.filter(ImageFilter.GaussianBlur(2.0)), dtype=np.float32) / 255.0
    sh = np.zeros_like(soft)
    sh[3:, :] += soft[:-3, :] * 0.60
    sh[1:, :] += tight[:-1, :] * 0.45
    np.clip(sh, 0.0, 0.86, out=sh)
    shadow = np.zeros((Lh, Lw, 4), dtype=np.uint8)
    shadow[..., 0], shadow[..., 1], shadow[..., 2] = SHADOW_RGB
    shadow[..., 3] = np.clip(sh * 255.0 + 0.5, 0, 255).astype(np.uint8)
    full = Image.alpha_composite(Image.fromarray(shadow, "RGBA"), content)
    bbox = full.getchannel("A").getbbox()
    if bbox is not None:
        full = full.crop(bbox)
        x0 = left_x - PL + bbox[0]
        y0 = top_y - PT + bbox[1]
    else:
        x0, y0 = left_x, top_y
    return full, int(x0), int(y0)


def build_opening_block():
    """Large opening title block for shot 1 (frames 5-52)."""
    kicker = render_tracked("番外篇  ·  FPV DRONE CUT", (*F_AV_DEMI, 20), (*F_HIRA_W6, 19), 3.6,
                            (240, 211, 153), (211, 171, 99), 1.0)
    title = render_tracked("穿行交大", (*F_SONG_BLACK, 86), (*F_SONG_BLACK, 86), 5.0,
                           CREAM_TOP, CREAM_BOTTOM, 1.0)
    rule = make_rule(72, 8, GOLD_DEEP, 0.96)
    sub = render_tracked("换一双眼睛，贴地飞过方寸校园", (*F_HIRA_W3, 27), (*F_HIRA_W3, 27), 0.9,
                         (249, 240, 221), (232, 218, 192), 0.97)
    en = render_tracked("LOW-ALTITUDE FLIGHT THROUGH SJTU", (*F_AV_MED, 13), (*F_HIRA_W3, 13), 4.0,
                        (224, 197, 143), alpha=0.86)
    items = [(kicker, 8), (title, 10), (rule, 12), (sub, 9), (en, 0)]
    block, x0, y0 = _stack_block(items, 112, 214)
    return block, x0, y0


def build_chapter_block(shot: FpvShot):
    """Compact per-shot chapter lower-left title."""
    main = render_tracked(shot.chapter, (*F_AV_DEMI, 44), (*F_SONG_BLACK, 50), 1.8,
                          CREAM_TOP, CREAM_BOTTOM, 1.0)
    en = render_tracked(shot.chapter_en, (*F_AV_DEMI, 15), (*F_HIRA_W6, 15), 3.2,
                        (231, 200, 139), alpha=0.92)
    sub = render_tracked(shot.chapter_sub, (*F_HIRA_W3, 24), (*F_HIRA_W3, 24), 0.5,
                         (244, 237, 220), (229, 218, 198), 0.95)
    rule = make_rule(48, 8, GOLD_DEEP, 0.92)
    items = [(main, 5), (en, 8), (rule, 8), (sub, 0)]
    block, x0, y0 = _stack_block(items, 112, 770)
    return block, x0, y0


# ---------------------------------------------------------------------------
# Scrims (cropped RGBA layers; alpha is pre-multiplied per opacity at use time)
# ---------------------------------------------------------------------------
def _rgba_from_alpha(alpha: np.ndarray, color, y0: int, x0: int):
    a = np.clip(alpha, 0.0, 1.0)
    arr = np.zeros(a.shape + (4,), dtype=np.uint8)
    arr[..., 0], arr[..., 1], arr[..., 2] = color
    arr[..., 3] = np.clip(a * 255.0 + 0.5, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGBA"), y0, x0


def build_hud_shade():
    """Full-frame soft ink shade around the HUD areas (top/bottom/corners)."""
    yy = (np.arange(H, dtype=np.float32)[:, None] + 0.5) / H
    xx = (np.arange(W, dtype=np.float32)[None, :] + 0.5) / W
    top = np.clip((0.185 - yy) / 0.185, 0.0, 1.0) ** 1.6 * 0.40
    bot = np.clip((yy - 0.80) / 0.20, 0.0, 1.0) ** 1.6 * 0.48
    left = np.clip((0.16 - xx) / 0.16, 0.0, 1.0) ** 1.8 * 0.22
    right = np.clip((xx - 0.84) / 0.16, 0.0, 1.0) ** 1.8 * 0.22
    a = np.clip(top + bot + left + right, 0.0, 0.66)
    return _rgba_from_alpha(a, (4, 13, 15), 0, 0)[0]


def build_opening_scrim():
    x0, x1, y0, y1 = 0, 1280, 80, 620
    yy = (np.arange(y0, y1, dtype=np.float32)[:, None] + 0.5)
    xx = (np.arange(x0, x1, dtype=np.float32)[None, :] + 0.5)
    ax = np.clip((x1 - xx) / (x1 - 40.0), 0.0, 1.0) ** 1.05
    ay = np.exp(-((yy - 318.0) / 205.0) ** 2).astype(np.float32)
    a = 0.70 * ax * ay
    return _rgba_from_alpha(a, (4, 13, 15), y0, x0)


def build_chapter_scrim():
    x0, x1, y0, y1 = 0, 1560, 520, H
    yy = (np.arange(y0, y1, dtype=np.float32)[:, None] + 0.5)
    xx = (np.arange(x0, x1, dtype=np.float32)[None, :] + 0.5)
    v = np.clip((yy - 540.0) / (H - 540.0), 0.0, 1.0)
    av = (v * v * (3.0 - 2.0 * v)) ** 1.08 * 0.80
    w = np.clip((x1 - xx) / (x1 - 80.0), 0.0, 1.0)
    hw = 0.58 + 0.42 * (w * w * (3.0 - 2.0 * w))
    a = av * hw
    return _rgba_from_alpha(a, (4, 13, 15), y0, x0)


# ---------------------------------------------------------------------------
# Look -- slightly harder-edged FPV film grade in the main film's family
# ---------------------------------------------------------------------------
def _sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


class Look:
    def __init__(self, grain_seed: int = 20261217, grain_std: float = 1.55, grain_tiles: int = 12):
        x = np.arange(256, dtype=np.float32) / 255.0
        c = 0.19                               # contrast, a little firmer than main film 0.16
        xc = np.clip(x + c * (x - 0.5) * (1.0 - (2.0 * x - 1.0) ** 2), 0.0, 1.0)
        hi = _sstep(0.58, 0.95, xc)
        sh = 1.0 - _sstep(0.10, 0.48, xc)
        r = (xc + hi * 0.030 - sh * 0.007) * 1.014
        g = (xc + hi * 0.013 + sh * 0.004) * 1.000
        b = (xc - hi * 0.014 + sh * 0.016) * 0.982
        lut = []
        for ch in (r, g, b):
            lut.extend(np.clip(ch * 255.0 + 0.5, 0, 255).astype(np.uint8).tolist())
        self.lut = lut
        bl = np.clip((x - 0.62) / (0.82 - 0.62), 0.0, 1.0) ** 1.2
        self.bloom_lut = np.clip(bl * 255.0 + 0.5, 0, 255).astype(np.uint8).tolist()
        self.bloom_strength = 0.30
        self.sat = 1.12

        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        dx = (xx / (W - 1) - 0.5) * 2.0
        dy = (yy / (H - 1) - 0.5) * 2.0
        rr = np.sqrt(dx * dx + dy * dy) / math.sqrt(2.0)
        vig = np.clip((1.0 - 0.185 * rr ** 2.1) * 255.0 + 0.5, 0, 255).astype(np.uint8)
        self.vig_rgb = Image.fromarray(vig, "L").convert("RGB")

        rng = np.random.default_rng(grain_seed)
        self.grain = [rng.normal(0.0, grain_std, (H, W)).astype(np.int16) for _ in range(grain_tiles)]

        # speed pulse at interior cuts: soft warm-gold radial + horizontal streak
        g = np.exp(-0.5 * (((xx - W / 2) / (W * 0.40)) ** 2 + ((yy - H / 2) / (H * 0.46)) ** 2) * 1.25)
        streak = np.exp(-((yy - H / 2) / 10.0) ** 2) * np.exp(-((xx - W / 2) / (W * 0.42)) ** 2) * 0.16
        g = np.clip(g + streak, 0.0, 1.0)
        rgb = np.stack([g * 255.0, g * 0.90 * 255.0, g * 0.76 * 255.0], axis=-1)
        self.cut_glow = Image.fromarray(np.clip(rgb + 0.5, 0, 255).astype(np.uint8), "RGB")

    def grade(self, im: Image.Image) -> Image.Image:
        im = im.point(self.lut)
        gray = im.convert("L").convert("RGB")
        im = Image.blend(gray, im, self.sat)
        l = im.convert("L")
        hl = l.point(self.bloom_lut)
        bs = ImageChops.multiply(im, Image.merge("RGB", (hl, hl, hl)))
        bs = bs.resize((W // 4, H // 4), Image.Resampling.BILINEAR)
        bs = bs.filter(ImageFilter.GaussianBlur(4.8))
        bs = bs.resize((W, H), Image.Resampling.BILINEAR)
        im = Image.blend(im, ImageChops.screen(im, bs), self.bloom_strength)
        im = ImageChops.multiply(im, self.vig_rgb)
        return im

    def add_grain(self, arr_u8: np.ndarray, frame: int) -> np.ndarray:
        tile = self.grain[frame % len(self.grain)]
        x = arr_u8.astype(np.int16)
        x += tile[..., None]
        np.clip(x, 0, 255, out=x)
        return x.astype(np.uint8)

    def add_cut_flash(self, im: Image.Image, frame: int) -> Image.Image:
        """One-frame soft warm-gold speed pulse on interior cuts (F90/180/300)."""
        if frame not in INTERIOR_CUTS:
            return im
        glow = Image.eval(self.cut_glow, lambda v: int(v * 0.115 + 0.5))
        return ImageChops.screen(im, glow)


# ---------------------------------------------------------------------------
# HUD / OSD
# ---------------------------------------------------------------------------
def _hud_layer(text, spec, tracking, color, alpha=1.0, bottom=None):
    return render_tracked(text, spec, spec, tracking, color, bottom, alpha)


def _draw_battery(pct: int):
    """Small RGBA battery icon (38x20 including nub) at 4x supersample."""
    S = 4
    w, h = 40, 20
    im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = (236, 230, 212, 238) if pct > 20 else (238, 110, 92, 245)
    # body
    d.rounded_rectangle([1.5 * S, 3.5 * S, 33.5 * S, 16.5 * S], radius=3.2 * S, outline=col,
                        width=int(1.7 * S))
    # nub
    d.rounded_rectangle([35.0 * S, 7.5 * S, 38.2 * S, 12.5 * S], radius=1.2 * S, fill=col)
    # fill
    p = max(0, min(100, int(round(pct)))) / 100.0
    inner_w = 27.0 * S * p
    if inner_w >= 1.0:
        fc = (235, 199, 132, 240) if pct > 20 else (238, 110, 92, 245)
        d.rectangle([4.6 * S, 6.6 * S, 4.6 * S + inner_w, 13.4 * S], fill=fc)
    return im.resize((w, h), Image.Resampling.LANCZOS)


def _draw_signal_bars():
    """Static 5-bar signal glyph 28x20 RGBA."""
    S = 4
    w, h = 28, 20
    im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    heights = [4, 7, 10, 13, 16]
    for i, hh in enumerate(heights):
        x0 = (1 + i * 5.3) * S
        y0 = (17 - hh) * S
        a = 230 if i < 4 else 115
        d.rectangle([x0, y0, x0 + 3.4 * S, 17 * S], fill=(163, 220, 219, a))
    return im.resize((w, h), Image.Resampling.LANCZOS)


def _draw_roll_ticks(w=46, h=20):
    """Small bank-angle tick row used beside the roll readout."""
    S = 4
    im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx = w * S // 2
    cy = h * S - 2 * S
    for i in range(-3, 4):
        a = 150 if i == 0 else 90
        x = cx + i * 6.3 * S
        d.line([(x, cy - 5 * S + abs(i) * 1.2 * S), (x, cy)], fill=(230, 205, 156, a), width=int(1.2 * S))
    return im.resize((w, h), Image.Resampling.LANCZOS)


def build_reticle():
    """160x160 RGBA centre reticle: thin broken ring, ticks and tiny gold dot."""
    S = 4
    size = 160
    im = Image.new("RGBA", (size * S, size * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = size * S / 2.0
    white = (244, 238, 222)
    dark = (4, 11, 13)

    def arc(r, start, end, col, width):
        box = [c - r * S, c - r * S, c + r * S, c + r * S]
        d.arc(box, start=start, end=end, fill=col, width=int(width * S))

    # dark under-stroke for readability on bright surfaces
    for (st, en) in ((12, 78), (102, 168), (192, 258), (282, 348)):
        arc(27, st, en, dark + (110,), 3.6)
    for (st, en) in ((12, 78), (102, 168), (192, 258), (282, 348)):
        arc(27, st, en, white + (150,), 1.35)
    # outer cardinal ticks with dark backing
    for (dx, dy) in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        for col, wd in ((dark + (95,), 3.2), (white + (125,), 1.2)):
            d.line([(c + dx * 38 * S, c + dy * 38 * S), (c + dx * 51 * S, c + dy * 51 * S)],
                   fill=col, width=int(wd * S))
    # tiny diagonal dots
    for a in (45, 135, 225, 315):
        xx = c + math.cos(math.radians(a)) * 27 * S
        yy = c + math.sin(math.radians(a)) * 27 * S
        d.ellipse([xx - 1.2 * S, yy - 1.2 * S, xx + 1.2 * S, yy + 1.2 * S], fill=white + (130,))
    # centre dot (gold) with subtle dark halo
    d.ellipse([c - 3.6 * S, c - 3.6 * S, c + 3.6 * S, c + 3.6 * S], fill=dark + (85,))
    d.ellipse([c - 2.0 * S, c - 2.0 * S, c + 2.0 * S, c + 2.0 * S], fill=(238, 204, 140, 225))
    return im.resize((size, size), Image.Resampling.LANCZOS)


def build_corner_brackets():
    """Full-frame static RGBA with four thin viewfinder corner brackets."""
    S = 4
    size = 64
    tile = Image.new("L", (size * S, size * S), 0)
    d = ImageDraw.Draw(tile)
    inset = 10 * S
    length = 34 * S
    # top-left L in its tile
    d.line([(inset, inset), (inset + length, inset)], fill=190, width=int(1.5 * S))
    d.line([(inset, inset), (inset, inset + length)], fill=190, width=int(1.5 * S))
    tile = tile.resize((size, size), Image.Resampling.LANCZOS)
    t_rgba = _mask_to_rgba(tile, (242, 235, 218))
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    m = 38
    ov.alpha_composite(t_rgba, (m, m))
    ov.alpha_composite(t_rgba.transpose(Image.Transpose.FLIP_LEFT_RIGHT), (W - m - size, m))
    ov.alpha_composite(t_rgba.transpose(Image.Transpose.FLIP_TOP_BOTTOM), (m, H - m - size))
    ov.alpha_composite(t_rgba.transpose(Image.Transpose.ROTATE_180), (W - m - size, H - m - size))
    return ov


class HUD:
    """Builds the static OSD once and renders telemetry-driven pieces per frame."""

    def __init__(self):
        self.tape_h = 76
        self.tape_w = 460
        self.battery_cache = {}
        self.text_cache = {}
        self.dot_full, self.dot_dim = self._build_dot()
        self.tape_mask = self._build_tape_mask()
        self.deg_layers = {d: render_tracked(f"{d:03d}", (*F_AV_MED, 12), (*F_AV_MED, 12),
                                             1.2, (235, 229, 213), alpha=0.66)
                           for d in range(0, 360, 30)}
        self.static = self._build_static()

    # ---- static layout -----------------------------------------------------
    def _build_static(self):
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))

        # corner brackets
        ov.alpha_composite(build_corner_brackets())

        # soft ink backing for the top-centre heading tape (keeps tick labels legible)
        bw, bh = 660, 132
        yy = (np.arange(bh, dtype=np.float32)[:, None] + 0.5)
        xx = (np.arange(bw, dtype=np.float32)[None, :] + 0.5)
        ax = np.clip((bw / 2.0 - np.abs(xx - bw / 2.0)) / 150.0, 0.0, 1.0)
        ax = ax * ax * (3.0 - 2.0 * ax)
        ay = np.clip((bh - yy) / bh, 0.0, 1.0) ** 1.5
        ba = (0.33 * ax * ay).astype(np.float32)
        bar = np.zeros((bh, bw, 4), dtype=np.uint8)
        bar[..., 0], bar[..., 1], bar[..., 2] = 4, 13, 15
        bar[..., 3] = np.clip(ba * 255.0 + 0.5, 0, 255).astype(np.uint8)
        ov.alpha_composite(Image.fromarray(bar, "RGBA"), ((W - bw) // 2, 0))

        # ---- top-left: REC label, second micro row -------------------------
        rec = _hud_layer("REC", (*F_AV_DEMI, 17), 2.4, CREAM, 0.94)
        self.rec_y = 54
        self.rec_x = 90
        self.rec_center_y = self.rec_y + rec.size[1] / 2.0
        ov.alpha_composite(rec, (self.rec_x, self.rec_y))
        self.tc_x = self.rec_x + rec.size[0] + 16
        self.tc_center_y = self.rec_center_y

        micro = render_tracked("AIR 01  ·  MINHANG CAMPUS  ·  5.8 GHz", (*F_AV_MED, 12), (*F_HIRA_W3, 12),
                               2.2, (221, 190, 128), alpha=0.66)
        self.micro_left_y = self.rec_y + rec.size[1] + 8
        ov.alpha_composite(micro, (self.rec_x, self.micro_left_y))

        # ---- top-right: signal + FPV · MANUAL, then BAT + pct -------------
        manual = _hud_layer("FPV  ·  MANUAL", (*F_AV_DEMI, 15), 2.5, CREAM, 0.88)
        self.manual_right = 1856
        self.manual_y = 54
        ov.alpha_composite(manual, (self.manual_right - manual.size[0], self.manual_y))
        self.manual_h = manual.size[1]
        bars = _draw_signal_bars()
        bars_x = self.manual_right - manual.size[0] - 14 - bars.size[0]
        bars_y = self.manual_y + (manual.size[1] - bars.size[1]) // 2
        ov.alpha_composite(bars, (bars_x, bars_y))
        self.manual_left_x = bars_x

        self.row2_center_y = self.manual_y + manual.size[1] + 24
        self.bat_label = _hud_layer("BAT", (*F_AV_MED, 12), 2.3, (224, 194, 134), 0.72)
        self.pct_right = self.manual_right
        pct_sample = _hud_layer("100%", (*F_AV_DEMI, 21), 1.0, CREAM, 0.95)
        self.pct_h = pct_sample.size[1]
        self.pct_top = int(round(self.row2_center_y - self.pct_h / 2.0))
        # icon sits immediately left of pct text: width of "100%" minus maybe narrower; keep fixed slot
        self.pct_x = self.pct_right - pct_sample.size[0]
        self.bat_icon_x = self.pct_x - 8 - 40
        self.bat_label_x = self.bat_icon_x - 10 - self.bat_label.size[0]
        ov.alpha_composite(self.bat_label, (self.bat_label_x,
                                            int(self.row2_center_y - self.bat_label.size[1] / 2.0)))
        self.bat_icon_y = int(round(self.row2_center_y - 10))

        # ---- bottom labels (SPD / ALT) -------------------------------------
        label_top = 934
        spd_lab = _hud_layer("SPD", (*F_AV_DEMI, 13), 3.2, GOLD, 0.88)
        alt_lab = _hud_layer("ALT", (*F_AV_DEMI, 13), 3.2, GOLD, 0.88)
        ov.alpha_composite(spd_lab, (64, label_top))
        ov.alpha_composite(alt_lab, (self.manual_right - alt_lab.size[0], label_top))
        self.label_h = spd_lab.size[1]

        # small gold hairline after SPD label
        ln = np.zeros((2, 46, 4), dtype=np.uint8)
        ln[..., 0], ln[..., 1], ln[..., 2] = 216, 179, 108
        ln[..., 3] = 120
        ov.alpha_composite(Image.fromarray(ln, "RGBA"), (64 + spd_lab.size[0] + 12, label_top + 7))

        self.num_top = label_top + spd_lab.size[1] + 9
        self.zero_layer = _hud_layer("000", (*F_AV_DEMI, 46), 1.0, CREAM, 0.97)
        self.num_h = self.zero_layer.size[1]
        self.zero_w = self.zero_layer.size[0]

        # KM/H unit (static, after fixed-width 3-digit field)
        unit = _hud_layer("KM/H", (*F_AV_MED, 14), 2.2, (233, 204, 148), 0.86)
        self.unit_x = 64 + self.zero_w + 14
        self.unit_y = self.num_top + self.num_h - unit.size[1] - 1
        ov.alpha_composite(unit, (self.unit_x, self.unit_y))

        # M unit (right aligned) for altitude
        munit = _hud_layer("M", (*F_AV_MED, 15), 2.0, (233, 204, 148), 0.86)
        self.munit_x = self.manual_right - munit.size[0]
        self.munit_y = self.num_top + self.num_h - munit.size[1] - 1
        ov.alpha_composite(munit, (self.munit_x, self.munit_y))
        self.alt_right = self.munit_x - 10

        self.bar_top = self.num_top + self.num_h + 11
        self.bar_x = 64
        self.bar_w = 205
        self.bar_h = 6
        # prebuild speed bars for 0..12 filled segments
        seg_w, gap = 15, 3
        self.bars = []
        for filled in range(13):
            arr = np.zeros((self.bar_h, self.bar_w, 4), dtype=np.uint8)
            for i in range(12):
                x0 = i * (seg_w + gap)
                if i < filled:
                    arr[:, x0:x0 + seg_w, :3] = (231, 199, 138)
                    arr[:, x0:x0 + seg_w, 3] = 224
                else:
                    arr[:, x0:x0 + seg_w, :3] = (226, 220, 204)
                    arr[:, x0:x0 + seg_w, 3] = 42
            self.bars.append(Image.fromarray(arr, "RGBA"))

        # bottom-centre micro legend
        center_micro = _hud_layer("AIR 01   ·   4K UHD / 24 FPS   ·   SJTU MINHANG", (*F_AV_MED, 12), 2.5,
                                  (221, 214, 196), 0.52)
        ov.alpha_composite(center_micro, ((W - center_micro.size[0]) // 2, 1006))

        # reticle at screen centre
        ret = build_reticle()
        ov.alpha_composite(ret, ((W - ret.size[0]) // 2, (H - ret.size[1]) // 2))

        return ov

    def _build_dot(self):
        S = 4
        size = 26
        im = Image.new("RGBA", (size * S, size * S), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        c = size * S / 2
        # soft halo
        d.ellipse([c - 4.2 * S, c - 4.2 * S, c + 4.2 * S, c + 4.2 * S], fill=(231, 92, 79, 110))
        d.ellipse([c - 2.7 * S, c - 2.7 * S, c + 2.7 * S, c + 2.7 * S], fill=(245, 104, 88, 255))
        full = im.resize((size, size), Image.Resampling.LANCZOS)
        dim = scale_alpha(full, 0.20)
        return full, dim

    def _build_tape_mask(self):
        arr = np.zeros(self.tape_w, dtype=np.float32)
        x = np.arange(self.tape_w, dtype=np.float32)
        edge = 54.0
        ramp = np.clip(np.minimum(x, self.tape_w - 1 - x) / edge, 0.0, 1.0)
        ramp = ramp * ramp * (3.0 - 2.0 * ramp)
        arr[:] = ramp
        mask = np.tile(arr[None, :], (self.tape_h, 1))
        return Image.fromarray(np.clip(mask * 255.0 + 0.5, 0, 255).astype(np.uint8), "L")

    # ---- dynamic helpers ---------------------------------------------------
    def _cached_text(self, key, text, spec, tracking, color, alpha, bottom=None):
        lk = (key, text)
        lay = self.text_cache.get(lk)
        if lay is None:
            lay = render_tracked(text, spec, spec, tracking, color, bottom, alpha)
            self.text_cache[lk] = lay
        return lay

    def _battery(self, pct: int):
        p = max(0, min(100, int(round(pct))))
        ic = self.battery_cache.get(p)
        if ic is None:
            ic = _draw_battery(p)
            self.battery_cache[p] = ic
        return ic

    def _heading_tile(self, heading: float):
        tile = Image.new("RGBA", (self.tape_w, self.tape_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(tile)
        cx = self.tape_w // 2
        base_y = 40
        h = heading % 360.0
        scale = 4.35
        # baseline
        d.line([(8, base_y), (self.tape_w - 9, base_y)], fill=(228, 220, 202, 62), width=1)
        lo = math.floor((h - 50.0) / 5.0) * 5
        hi = math.ceil((h + 50.0) / 5.0) * 5
        for deg in range(int(lo), int(hi) + 1, 5):
            delta = deg - h
            x = cx + delta * scale
            if x < 12 or x > self.tape_w - 13:
                continue
            ad = deg % 360
            major = (ad % 15 == 0)
            ln = 11 if major else 6
            col = (236, 229, 211, 150) if major else (224, 217, 199, 82)
            d.line([(x, base_y), (x, base_y + ln)], fill=col, width=1)
            if ad % 30 == 0:
                lay = self.deg_layers[ad]
                tile.alpha_composite(lay, (int(round(x - lay.size[0] / 2.0)), 54))
        # gold centre pointer
        d.polygon([(cx - 5, base_y - 10), (cx + 5, base_y - 10), (cx, base_y - 1)], fill=(235, 201, 135, 235))
        # heading readout row: HDG + degree
        val = int(round(h)) % 360
        lab = self._cached_text("hdg", "HDG", (*F_AV_DEMI, 12), 2.6, (231, 200, 139), 0.92)
        num = self._cached_text("hdgv", f"{val:03d}°", (*F_AV_DEMI, 17), 1.4, CREAM, 0.97)
        gap = 8
        total = lab.size[0] + gap + num.size[0]
        x = cx - total // 2
        ymid = 11
        tile.alpha_composite(lab, (x, int(round(ymid - lab.size[1] / 2.0))))
        tile.alpha_composite(num, (x + lab.size[0] + gap, int(round(ymid - num.size[1] / 2.0))))
        # fade both ends
        a = ImageChops.multiply(tile.getchannel("A"), self.tape_mask)
        tile.putalpha(a)
        return tile

    @staticmethod
    def _fmt_signed(v: float) -> str:
        return f"{v:+.1f}".replace("-", "−")

    def render(self, tel: dict, frame: int) -> Image.Image:
        hud = self.static.copy()
        # ---- REC blink + timecode ------------------------------------------
        dot_on = (frame % 24) < 12
        dot = self.dot_full if dot_on else self.dot_dim
        hud.alpha_composite(dot, (self.rec_x - 18 - 4, int(round(self.rec_center_y - dot.size[1] / 2.0))))
        tc = str(tel.get("timecode", "00:00:00:00"))
        tc_lay = self._cached_text("tc", tc, (*F_AV_MED, 22), 1.5, (244, 238, 222), 0.95)
        hud.alpha_composite(tc_lay, (self.tc_x, int(round(self.tc_center_y - tc_lay.size[1] / 2.0))))

        # ---- battery + pct -------------------------------------------------
        pct = float(tel.get("battery_pct", 100.0))
        icon = self._battery(pct)
        hud.alpha_composite(icon, (self.bat_icon_x, self.bat_icon_y))
        pct_txt = f"{int(round(max(0.0, min(100.0, pct))))}%"
        pct_lay = self._cached_text("pct", pct_txt, (*F_AV_DEMI, 21), 1.0, CREAM, 0.95)
        hud.alpha_composite(pct_lay, (self.pct_right - pct_lay.size[0],
                                      int(round(self.row2_center_y - pct_lay.size[1] / 2.0))))

        # ---- heading tape --------------------------------------------------
        heading = float(tel.get("heading_deg", 0.0))
        tape = self._heading_tile(heading)
        hud.alpha_composite(tape, ((W - self.tape_w) // 2, 16))

        # ---- speed ---------------------------------------------------------
        speed = float(tel.get("speed_kmh", 0.0))
        spd_txt = f"{int(round(max(0.0, min(999.0, speed)))):03d}"
        spd_lay = self._cached_text("spd", spd_txt, (*F_AV_DEMI, 46), 1.0, CREAM, 0.97)
        hud.alpha_composite(spd_lay, (64, self.num_top))
        filled = int(round(max(0.0, min(80.0, speed)) / 80.0 * 12))
        hud.alpha_composite(self.bars[filled], (self.bar_x, self.bar_top))

        # ---- altitude + attitude ------------------------------------------
        alt = float(tel.get("altitude_m", 0.0))
        alt_txt = f"{max(0.0, alt):.1f}"
        alt_lay = self._cached_text("alt", alt_txt, (*F_AV_DEMI, 46), 1.0, CREAM, 0.97)
        hud.alpha_composite(alt_lay, (self.alt_right - alt_lay.size[0], self.num_top))

        pitch = float(tel.get("pitch_deg", 0.0))
        roll = float(tel.get("roll_deg", 0.0))
        attr_txt = f"PIT {self._fmt_signed(pitch)}°   ROLL {self._fmt_signed(roll)}°"
        attr_lay = self._cached_text("attr", attr_txt, (*F_AV_MED, 13), 1.35, (238, 231, 214), 0.74)
        hud.alpha_composite(attr_lay, (self.manual_right - attr_lay.size[0],
                                       self.bar_top - 2))
        # small roll tick scale at the far left of the attribute line
        ticks = _draw_roll_ticks()
        tx = self.manual_right - attr_lay.size[0] - 12 - ticks.size[0]
        hud.alpha_composite(ticks, (tx, self.bar_top - 6))
        return hud


# ---------------------------------------------------------------------------
# Telemetry handling (graceful per-field fallback)
# ---------------------------------------------------------------------------
def _tc_from_frame(frame: int, fps: int = 24) -> str:
    ff = frame % fps
    total_s = frame // fps
    ss = total_s % 60
    mm = (total_s // 60) % 60
    hh = total_s // 3600
    return f"{hh:02d}:{mm:02d}:{ss:02d}:{ff:02d}"


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)) and math.isfinite(float(v)):
        return float(v)
    if isinstance(v, str):
        try:
            f = float(v)
            return f if math.isfinite(f) else None
        except Exception:
            return None
    return None


def fallback_telemetry(frame: int) -> dict:
    """Procedural plausible FPV readout used only for --preview or missing fields."""
    f = max(0, min(frame, RENDER_END))
    shot = shot_at(f)
    idx = shot.index if shot else 1
    lf = f - (shot.start if shot else 0)
    t = lf / 24.0
    if idx == 1:
        heading = 278.0 + 9.0 * math.sin(t * 0.9)
        pitch = -14.0 + 7.0 * math.sin(t * 1.7)
        roll = 5.5 * math.sin(t * 1.3 + 0.4)
        speed = 42.0 + 8.0 * math.sin(t * 0.8 + 0.2)
        alt = 10.5 + 4.5 * math.sin(t * 0.6 + 0.5)
    elif idx == 2:
        heading = 305.0 + 22.0 * math.sin(t * 0.8)
        pitch = -9.0 + 8.0 * math.sin(t * 1.4)
        roll = -12.0 + 9.0 * math.sin(t * 1.2)
        speed = 36.0 + 6.0 * math.sin(t * 1.1)
        alt = 7.5 + 3.0 * math.sin(t * 0.9)
    elif idx == 3:
        heading = 88.0 + 5.0 * math.sin(t * 0.7)
        pitch = -20.0 + 9.0 * math.sin(t * 1.6)
        roll = 2.2 * math.sin(t * 1.4)
        speed = 50.0 + 11.0 * math.sin(t * 1.0 + 0.3)
        alt = 12.0 + 4.0 * math.sin(t * 0.7)
    else:
        heading = 20.0 + 340.0 * (lf / 149.0) + 8.0 * math.sin(t * 1.0)
        pitch = -6.0 + 11.0 * math.sin(t * 1.3)
        roll = 15.0 + 7.0 * math.sin(t * 0.9)
        speed = 42.0 + 9.0 * math.sin(t * 0.8)
        alt = 16.0 + 12.0 * smoothstep(lf / 149.0)
    return {
        "heading_deg": heading % 360.0,
        "pitch_deg": pitch,
        "roll_deg": roll,
        "speed_kmh": max(0.0, speed),
        "altitude_m": max(0.0, alt),
        "battery_pct": max(0.0, 97.5 - f * 0.024),
        "timecode": _tc_from_frame(f),
    }


class Telemetry:
    """Loads telemetry.json; every field independently falls back when missing."""

    def __init__(self, records: dict | None, status: str, note: str = ""):
        self.records = records or {}
        self.status = status          # 'ok' | 'missing' | 'invalid' | 'mock'
        self.note = note
        self._fallback = fallback_telemetry
        self._seen_missing = set()

    def get(self, frame: int) -> dict:
        fb = self._fallback(frame)
        if frame > RENDER_END or not self.records:
            return fb
        rec = self.records.get(frame)
        if not isinstance(rec, dict):
            self._seen_missing.add(frame)
            return fb
        out = {}
        for k in ("heading_deg", "pitch_deg", "roll_deg", "speed_kmh", "altitude_m", "battery_pct"):
            v = _num(rec.get(k))
            if v is None:
                v = fb[k]
            out[k] = v
        tc = rec.get("timecode")
        out["timecode"] = str(tc) if isinstance(tc, str) and tc.strip() else fb["timecode"]
        return out


def load_telemetry_file(path: Path):
    """Return (Telemetry, status, note). Never raises."""
    if not path.is_file():
        return Telemetry(None, "missing", f"file not found: {path}"), "missing", f"file not found: {path}"
    try:
        import json
        data = json.loads(path.read_text(encoding="utf-8"))
        frames = data.get("frames", []) if isinstance(data, dict) else []
        recs = {}
        if isinstance(frames, list):
            for i, rec in enumerate(frames):
                if not isinstance(rec, dict):
                    continue
                fidx = rec.get("frame", i)
                try:
                    fidx = int(fidx)
                except Exception:
                    fidx = i
                recs[fidx] = rec
        if not recs:
            return Telemetry(None, "invalid", "telemetry.json has no usable 'frames' list"), "invalid", "no usable 'frames' list"
        covered = sum(1 for f in range(0, RENDER_END + 1) if f in recs)
        note = f"{covered}/450 frames present"
        return Telemetry(recs, "ok", note), "ok", note
    except Exception as e:
        return Telemetry(None, "invalid", f"cannot parse telemetry.json: {e}"), "invalid", str(e)


# ---------------------------------------------------------------------------
# Preview-only placeholders
# ---------------------------------------------------------------------------
def make_placeholder_endcard(local: int) -> Image.Image:
    """Clearly-labelled stand-in, used ONLY by --preview when endcard_frames is missing."""
    yy = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, W, dtype=np.float32)[None, :]
    bg = np.empty((H, W, 3), dtype=np.float32)
    bg[..., 0] = 5 + 8 * yy + 4 * (1 - xx)
    bg[..., 1] = 14 + 15 * yy + 4 * (1 - xx)
    bg[..., 2] = 17 + 14 * yy + 3 * (1 - xx)
    g = np.exp(-(((xx - 0.72) / 0.36) ** 2 + ((yy - 0.48) / 0.42) ** 2))
    bg += g[..., None] * np.array([16.0, 23.0, 21.0], dtype=np.float32)
    # faint technical rings on the right
    r = np.sqrt((xx - 0.72) ** 2 + (yy - 0.47) ** 2)
    rings = (np.sin(r * 150.0) > 0.985).astype(np.float32) * 10.0
    bg += rings[..., None] * np.array([0.55, 0.95, 0.90], dtype=np.float32)
    im = Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8), "RGB").convert("RGBA")

    kick = render_tracked("番外篇  ·  FPV DRONE CUT", (*F_AV_DEMI, 20), (*F_HIRA_W6, 19), 3.6,
                          (238, 207, 148), (211, 171, 99), 1.0)
    title = render_tracked("穿行交大", (*F_SONG_BLACK, 118), (*F_SONG_BLACK, 118), 6.0,
                           (255, 247, 232), (232, 209, 170), 1.0)
    rule = make_rule(80, 8, GOLD_DEEP, 0.95)
    sub = render_tracked("A CAMPUS IN MINIATURE  ·  FPV DRONE CUT", (*F_AV_MED, 17), (*F_HIRA_W3, 17), 4.5,
                         (232, 209, 164), alpha=0.9)
    note = render_tracked("END CARD PLACEHOLDER  ·  endcard_frames/%05d.png 尚未就绪" % local,
                          (*F_AV_MED, 14), (*F_HIRA_W3, 14), 1.6, (142, 152, 143), alpha=0.8)
    x = 132
    y = 300
    for lay, yy0 in ((kick, y), (title, y + 46), (rule, y + 178), (sub, y + 208)):
        im.alpha_composite(lay, (x, yy0))
    im.alpha_composite(note, (x, H - 120))
    return im.convert("RGB")


def format_ranges(nums) -> str:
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


#: curated look-dev frames (each shot: title fade-in / title full / HUD only / mid; + cuts + endcard)
PREVIEW_REPS: tuple[int, ...] = (
    10, 26, 45, 70,                 # shot 1: opening title in, full, holding, HUD only
    96, 108, 130, 165,              # shot 2: chapter in, full, mid, late
    186, 198, 240, 280,             # shot 3
    306, 318, 345, 400, 438,        # shot 4
    90, 180, 300,                   # interior cuts
    455, 500, 539,                  # end card (local 5, 50, 89)
)

#: 4 x 4 contact sheet: captions are (frame, caption)
CONTACT_PLAN: tuple[tuple[int, str], ...] = (
    (26, "S01 · 开场大片头"),
    (70, "S01 · HUD only"),
    (108, "S02 · 思源门 → 思源湖"),
    (130, "S02 · mid-flight"),
    (198, "S03 · 宿舍楼宇峡谷"),
    (240, "S03 · mid-flight"),
    (318, "S04 · 绕塔攀升"),
    (400, "S04 · tower ascent"),
    (90, "CUT · S1 → S2  speed pulse"),
    (180, "CUT · S2 → S3  speed pulse"),
    (300, "CUT · S3 → S4  speed pulse"),
    (438, "S04 · late"),
    (455, "END CARD · local 5"),
    (500, "END CARD · local 50"),
    (539, "END CARD · final frame"),
    (10, "S01 · title fading in"),
)

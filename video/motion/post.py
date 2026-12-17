#!/usr/bin/env python3
"""post.py -- final compositor for the SJTU Minhang Campus 3D diorama film.

  1410 frames @ 24 fps, 1920x1080, 58.75 s.
  Frames 0-119 / 1320-1409 : read motion/graphics_frames/xxxxx.png unchanged.
  Frames 120-1319          : 1920x960 EEVEE plate -> film grade -> 2:1 letterbox
                             canvas with static HUD -> per-shot title animation
                             -> 5-frame chemistry dissolve at every shot cut.

Typical use (run from anywhere):
  python3 post.py --render                 # all 1410 -> ../composed/xxxxx.jpg
  python3 post.py --preview                # curated mock look-dev samples
  python3 post.py --preview 405,510,870    # preview mock, selected frames
  python3 post.py --frames 405,510,870     # same thing (preview is implied)
  python3 post.py --render --frames 405    # selected frames with real inputs
  python3 post.py --check                  # input / output readiness report
  python3 post.py --contact                # rebuild post_contact.jpg

``--preview`` never touches renders/ or graphics_frames/ (unless a graphics
frame happens to exist, in which case it is shown; otherwise a clearly
labelled placeholder is generated in memory).  ``--render`` is strict about
missing inputs and reports them clearly.

Only numpy + Pillow are needed.  All static assets are built once and shared
with forked worker processes.
"""
from __future__ import annotations

import argparse
import glob
import math
import multiprocessing as mp
import os
import sys
import time
import traceback
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import post_utils as U  # noqa: E402

VIDEO = HERE.parent
RENDERS = VIDEO / "renders"
PREVIEWS = VIDEO / "preview"
GRAPHICS = HERE / "graphics_frames"
COMPOSED = VIDEO / "composed"
POST_PREVIEW = HERE / "post_preview"
CONTACT = HERE / "post_contact.jpg"

JPEG_QUALITY = 95
JPEG_SUBSAMPLING = 0          # 4:4:4 chroma for a crisp text overlay
DEFAULT_WORKERS = 4

# transition flash look (applied inside the 2:1 plate, under the HUD)
FLASH_STRENGTH = 0.19


# ---------------------------------------------------------------------------
# Small filesystem helpers
# ---------------------------------------------------------------------------
def frame_key(frame: int) -> str:
    if frame < 120:
        return "opening"
    if frame >= 1320:
        return "endcard"
    return U.shot_at(frame).key


def is_graphics(frame: int) -> bool:
    return frame < 120 or frame >= 1320


def input_frames_for(frame: int):
    """All source frame numbers (kind, frame) a composed frame depends on."""
    if is_graphics(frame):
        return [("gfx", frame)]
    tr = U.transition_at(frame)
    if tr is not None:
        cut = tr[0]
        a = min(frame, cut - 1)   # previous shot's plate (clamped to its end)
        b = max(frame, cut)       # next shot's plate (clamped to its start)
        return [("3d", a), ("3d", b)]
    return [("3d", frame)]


def input_path(kind: str, frame: int) -> Path:
    if kind == "gfx":
        return GRAPHICS / f"{frame:05d}.png"
    return RENDERS / f"{frame:05d}.png"


# ---------------------------------------------------------------------------
# The compositor (built once in the parent; inherited by fork workers)
# ---------------------------------------------------------------------------
class Compositor:
    def __init__(self, mode: str):
        self.mode = mode                          # 'render' | 'preview'
        self.blocks = {s.key: U.build_block_layer(s) for s in U.SHOTS}
        self.scrims = {s.key: U.build_scrim(s) for s in U.SHOTS}
        self.look = U.Look()
        self.top_strip, self.bot_strip, self.ticks = U.build_hud_assets()

        # warm transition glow field (0..1 float32), shared by all cuts
        yy = (np.arange(U.FH, dtype=np.float32)[:, None] + 0.5) / U.FH
        xx = (np.arange(U.FW, dtype=np.float32)[None, :] + 0.5) / U.FW
        g = np.exp(-0.5 * (((xx - 0.5) / 0.40) ** 2 + ((yy - 0.50) / 0.46) ** 2) * 1.25)
        # a whisper of horizontal anamorphic streak through the hot centre
        streak = np.exp(-((yy - 0.50) / 0.0085) ** 2) * np.exp(-((xx - 0.5) / 0.40) ** 2) * 0.18
        g = np.clip(g + streak, 0, 1).astype(np.float32)
        self.glow = np.stack([g * 1.00, g * 0.91, g * 0.76], axis=-1).astype(np.float32)

        self.preview_cache = {}
        if mode == "preview":
            self._warm_preview_cache()

    # ---- source plates -----------------------------------------------------
    def _warm_preview_cache(self):
        for s in U.SHOTS:
            for i in range(3):
                p = PREVIEWS / f"{s.key}_{i}.jpg"
                if not p.is_file():
                    raise FileNotFoundError(f"preview mock image missing: {p}")
                im = Image.open(p).convert("RGB")
                im = im.resize((U.FW, U.FH), Image.Resampling.LANCZOS)
                self.preview_cache[(s.key, i)] = im

    def _mock_plate(self, shot: U.Shot, idx: int) -> Image.Image:
        span = max(1, shot.end - shot.start)
        pos = (min(max(idx, shot.start), shot.end) - shot.start) / span
        which = 0 if pos < 0.25 else (1 if pos < 0.75 else 2)
        return self.preview_cache[(shot.key, which)]

    def plate(self, shot: U.Shot, idx: int) -> Image.Image:
        """Raw RGB 1920x960 plate for a global frame index."""
        if self.mode == "preview":
            return self._mock_plate(shot, idx)
        p = RENDERS / f"{idx:05d}.png"
        im = Image.open(p)
        im.load()
        if im.size != (U.FW, U.FH):
            raise ValueError(f"render {p.name}: expected {U.FW}x{U.FH}, got {im.size[0]}x{im.size[1]}")
        return im.convert("RGB")

    def graded(self, shot: U.Shot, idx: int) -> Image.Image:
        return self.look.grade(self.plate(shot, idx))

    # ---- graphics frames (opening / end card) ------------------------------
    def graphics_image(self, frame: int) -> Image.Image:
        p = GRAPHICS / f"{frame:05d}.png"
        if p.is_file():
            im = Image.open(p)
            im.load()
            if im.size == (U.W, U.H):
                return im.convert("RGB")
            if self.mode == "preview":
                return im.convert("RGB").resize((U.W, U.H), Image.Resampling.LANCZOS)
            raise ValueError(
                f"graphics frame {p.name}: expected {U.W}x{U.H}, got {im.size[0]}x{im.size[1]}"
            )
        if self.mode == "preview":
            return U.make_placeholder(frame)
        raise FileNotFoundError(f"graphics frame missing: {p}")

    # ---- low-level compositing ---------------------------------------------
    @staticmethod
    def _apply_scrim(arr, scrim: U.Scrim, p: float):
        if p <= 0.0:
            return
        sub = arr[scrim.y0:scrim.y1, scrim.x0:scrim.x1]
        a = scrim.a * p
        sub *= (1.0 - a)[..., None]
        sub += scrim.color[None, None, :] * a[..., None]

    @staticmethod
    def _apply_block(arr, block: U.BlockLayer, p: float, dy: int):
        y0 = block.y0 + dy - U.TOP
        x0 = block.x0
        h, w = block.a.shape
        if y0 < 0 or x0 < 0 or y0 + h > U.FH or x0 + w > U.FW:
            raise RuntimeError(
                f"title block {block.key} leaves the 2:1 plate: "
                f"y={y0}..{y0 + h}, x={x0}..{x0 + w}"
            )
        sub = arr[y0:y0 + h, x0:x0 + w]
        sub *= (1.0 - block.a * p)[..., None]
        sub += block.pm * p

    def _finish_plate(self, arr, frame: int) -> np.ndarray:
        """float32 plate (0..1) -> uint8 plate with fine grain."""
        u8 = np.clip(arr * 255.0 + 0.5, 0, 255).astype(np.uint8)
        return self.look.add_grain(u8, frame)

    def _assemble(self, plate_u8: np.ndarray) -> np.ndarray:
        """Put the 2:1 plate between the letterbox bars, add corner ticks."""
        canvas = np.empty((U.H, U.W, 3), dtype=np.uint8)
        canvas[:U.TOP] = self.top_strip
        canvas[U.BOTTOM:] = self.bot_strip
        canvas[U.TOP:U.BOTTOM] = plate_u8
        for x, y, pm, a in self.ticks:
            h, w = a.shape
            sub = canvas[y:y + h, x:x + w].astype(np.float32) / 255.0
            sub = sub * (1.0 - a[..., None]) + pm
            canvas[y:y + h, x:x + w] = np.clip(sub * 255.0 + 0.5, 0, 255).astype(np.uint8)
        return canvas

    # ---- main per-frame path ------------------------------------------------
    def compose_plate(self, frame: int) -> np.ndarray:
        """Float32 (0..1) 1920x960 plate for a 120..1319 frame."""
        tr = U.transition_at(frame)
        if tr is not None:
            cut, prev, nxt, p, w, flash = tr
            a_idx = min(frame, cut - 1)
            b_idx = max(frame, cut)
            im_a = self.graded(prev, a_idx)
            im_b = self.graded(nxt, b_idx)
            base = Image.blend(im_a, im_b, w)
            arr = np.asarray(base, dtype=np.float32).copy()
            arr *= (1.0 / 255.0)
            amp = flash * FLASH_STRENGTH
            arr += self.glow * (amp * (1.0 - arr))       # screen-ish warm flash
            return arr

        shot = U.shot_at(frame)
        base = self.graded(shot, frame)
        arr = np.asarray(base, dtype=np.float32).copy()
        arr *= (1.0 / 255.0)

        p = U.presence_at(shot, frame)
        if p > 0.0:
            self._apply_scrim(arr, self.scrims[shot.key], p)
            block = self.blocks[shot.key]
            dy = U.slide_at(shot, frame, block.slide_in, block.slide_out)
            self._apply_block(arr, block, p, dy)
        return arr

    def compose(self, frame: int) -> Image.Image:
        # opening / end card: read graphics frame directly, no re-layout
        if is_graphics(frame):
            return self.graphics_image(frame).copy()
        arr = self.compose_plate(frame)
        plate = self._finish_plate(arr, frame)
        canvas = self._assemble(plate)
        return Image.fromarray(canvas, "RGB")


# global read-only compositor, inherited by fork workers
_COMP = None


def _worker_compose(task):
    frame, out_path, force = task
    out_path = str(out_path)
    if not force and os.path.exists(out_path) and os.path.getsize(out_path) > 4096:
        return (frame, "skip", "")
    t0 = time.time()
    try:
        path = Path(out_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        im = _COMP.compose(frame)
        tmp = path.with_name(f".{path.stem}.{os.getpid()}.tmp")
        im.save(tmp, "JPEG", quality=JPEG_QUALITY, subsampling=JPEG_SUBSAMPLING,
                optimize=False, dpi=(72, 72))
        os.replace(tmp, path)
        return (frame, "done", f"{time.time() - t0:.2f}")
    except Exception:
        return (frame, "error", traceback.format_exc())


# ---------------------------------------------------------------------------
# Output path planning
# ---------------------------------------------------------------------------
def output_path_for(frame: int, outdir: Path, named: bool, prefix: str) -> Path:
    if named:
        return outdir / f"{prefix}_{frame:05d}_{frame_key(frame)}.jpg"
    return outdir / f"{frame:05d}.jpg"


# ---------------------------------------------------------------------------
# Preflight / missing inputs
# ---------------------------------------------------------------------------
def check_inputs_for_frames(frames):
    """Return (missing_3d, missing_gfx, missing_frames) for requested frames."""
    need_3d = set()
    need_gfx = set()
    for f in frames:
        for kind, n in input_frames_for(f):
            (need_gfx if kind == "gfx" else need_3d).add(n)
    miss_3d = sorted(n for n in need_3d if not (RENDERS / f"{n:05d}.png").is_file())
    miss_gfx = sorted(n for n in need_gfx if not (GRAPHICS / f"{n:05d}.png").is_file())
    miss_set = set(miss_3d) | set(miss_gfx)
    missing_frames = sorted(f for f in frames
                            if any(n in miss_set for _, n in input_frames_for(f)))
    return miss_3d, miss_gfx, missing_frames


def _print_missing(miss_3d, miss_gfx, prefixes=("render", "graphics")):
    if miss_3d:
        print(f"  [MISSING] {prefixes[0]} frames ({len(miss_3d)}): "
              f"{U.format_ranges(miss_3d)}  -> {RENDERS}")
    if miss_gfx:
        print(f"  [MISSING] {prefixes[1]} frames ({len(miss_gfx)}): "
              f"{U.format_ranges(miss_gfx)}  -> {GRAPHICS}")


# ---------------------------------------------------------------------------
# --check
# ---------------------------------------------------------------------------
def run_check() -> int:
    print("=" * 78)
    print("SJTU post-composite  |  input / output readiness")
    print("=" * 78)
    print(f"  work dir      : {HERE}")
    print(f"  composed dir  : {COMPOSED}")
    fonts_missing = U.check_fonts()
    print(f"  fonts         : {'OK' if not fonts_missing else 'MISSING ' + ', '.join(fonts_missing)}")
    print(f"  timeline      : {U.TOTAL_FRAMES} frames @ {U.FPS} fps = {U.TOTAL_FRAMES / U.FPS:.2f} s, "
          f"{U.W}x{U.H}; plates {U.FW}x{U.FH} at y={U.TOP}..{U.BOTTOM - 1}")

    have3d = 0
    miss3d = []
    for f in range(120, 1320):
        if (RENDERS / f"{f:05d}.png").is_file():
            have3d += 1
        else:
            miss3d.append(f)
    gfx_frames = list(range(0, 120)) + list(range(1320, 1410))
    haveg = 0
    missg = []
    for f in gfx_frames:
        if (GRAPHICS / f"{f:05d}.png").is_file():
            haveg += 1
        else:
            missg.append(f)
    print(f"  3D renders    : {have3d}/1200 present (120–1319)"
          + ("" if not miss3d else f"  | missing {len(miss3d)}: {U.format_ranges(miss3d)}"))
    print(f"  graphics      : {haveg}/{len(gfx_frames)} present (0–119, 1320–1409)"
          + ("" if not missg else f"  | missing {len(missg)}: {U.format_ranges(missg)}"))
    print(f"  preview mocks : {len(list(PREVIEWS.glob('*.jpg')))} jpg in {PREVIEWS}")

    have_comp = 0
    for f in range(U.TOTAL_FRAMES):
        if (COMPOSED / f"{f:05d}.jpg").is_file():
            have_comp += 1
    print(f"  composed out  : {have_comp}/1410 present in {COMPOSED}")
    print(f"  post_preview  : {len(list(POST_PREVIEW.glob('*.jpg')))} jpg; "
          f"contact={'yes' if CONTACT.is_file() else 'no'}")
    ready = (not miss3d) and (not missg) and (not fonts_missing)
    print("-" * 78)
    print("  READY for --render" if ready else "  NOT READY — inputs still missing (see above)")
    return 0 if ready else 1


# ---------------------------------------------------------------------------
# Contact sheet (post_contact.jpg)
# ---------------------------------------------------------------------------
def find_sample_source(frame: int):
    """Best available sample for a contact tile (composed > render-subset > preview)."""
    p = COMPOSED / f"{frame:05d}.jpg"
    if p.is_file():
        return p, "final"
    for pat in (f"render_{frame:05d}_*.jpg", f"preview_{frame:05d}_*.jpg"):
        hits = sorted(glob.glob(str(POST_PREVIEW / pat)))
        if hits:
            return Path(hits[0]), ("render" if pat.startswith("render") else "preview")
    return None, None


def build_contact() -> int:
    canvas_w = U.W
    margin = 32
    gap = 16
    tw = 452
    th = 254
    cap_h = 32
    row_gap = 16
    header_h = 96
    top0 = 22
    rows = 4
    footer_h = 56
    canvas_h = top0 + header_h + rows * (th + cap_h + row_gap) + footer_h

    # background: subtle ink gradient with a warm glow top-left / noise
    yy = np.linspace(0, 1, canvas_h, dtype=np.float32)[:, None]
    xx = np.linspace(0, 1, canvas_w, dtype=np.float32)[None, :]
    bg = np.empty((canvas_h, canvas_w, 3), dtype=np.float32)
    bg[..., 0] = 6 + 5 * yy
    bg[..., 1] = 13 + 11 * yy
    bg[..., 2] = 15 + 9 * yy
    bg += (np.exp(-((xx / 0.55) ** 2 + (yy / 0.30) ** 2))[..., None] *
           np.array([7, 7, 4], dtype=np.float32))
    rng = np.random.default_rng(7)
    bg += rng.normal(0, 0.8, (canvas_h, canvas_w, 1)).astype(np.float32)
    bgc = np.clip(bg + 0.5, 0, 255).astype(np.uint8)
    canv = Image.fromarray(bgc, "RGB")

    d = ImageDraw.Draw(canv)
    # outer thin rule
    d.rectangle([18, 18, canvas_w - 19, canvas_h - 19], outline=(92, 78, 48), width=1)

    # header ---------------------------------------------------------------
    t1 = U.render_tracked("方寸交大 · 后期合成样帧", (*U.F_SONG_BLACK, 37), (*U.F_SONG_BLACK, 37),
                          1.6, (247, 235, 213), (223, 200, 160), 1.0)
    canv.paste(t1, (margin, top0 + 2), t1)
    sub = U.render_tracked("POST-COMPOSITE LOOK DEVELOPMENT  ·  SJTU MINHANG CAMPUS 3D FILM",
                           (*U.F_AV_DEMI, 12), (*U.F_HIRA_W3, 12), 2.8,
                           (215, 180, 118), alpha=0.95)
    canv.paste(sub, (margin + 2, top0 + 61), sub)
    right = U.render_tracked("1920 × 1080  ·  24 FPS  ·  58.75 s  ·  1410 FRAMES",
                             (*U.F_AV_MED, 12), (*U.F_HIRA_W3, 12), 2.0,
                             (174, 168, 147), alpha=0.85)
    canv.paste(right, (canvas_w - margin - right.size[0], top0 + 47), right)
    d.line([(margin, top0 + header_h - 13), (canvas_w - margin, top0 + header_h - 13)],
           fill=(91, 77, 50), width=1)

    # grid -----------------------------------------------------------------
    grid_top = top0 + header_h
    missing = []
    for i, (frame, caption) in enumerate(U.CONTACT_PLAN[:16]):
        col = i % 4
        row = i // 4
        x = margin + col * (tw + gap)
        y = grid_top + row * (th + cap_h + row_gap)
        src, kind = find_sample_source(frame)
        if src is None:
            missing.append(frame)
            tile = Image.new("RGB", (tw, th), (16, 30, 31))
            dd = ImageDraw.Draw(tile)
            dd.text((tw // 2 - 50, th // 2 - 8), f"missing {frame:05d}", fill=(180, 160, 120))
        else:
            tile = Image.open(src).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        canv.paste(tile, (x, y))
        d.rectangle([x, y, x + tw - 1, y + th - 1], outline=(82, 95, 87), width=1)

        cap_l = U.render_tracked(caption, (*U.F_AV_DEMI, 15), (*U.F_HIRA_W3, 16), 0.9,
                                 (240, 229, 207), alpha=0.93)
        canv.paste(cap_l, (x + 2, y + th + 6), cap_l)
        fr = U.render_tracked(f"F {frame:05d}", (*U.F_AV_MED, 12), (*U.F_HIRA_W3, 12),
                              1.8, (206, 173, 111), alpha=0.90)
        canv.paste(fr, (x + tw - fr.size[0] - 2, y + th + 10), fr)
        # small source chip: GFX for graphics_frames, REAL for actual renders /
        # composed frames, MOCK for preview-upscaled stand-ins.
        if kind in ("final", "render", "preview"):
            if frame < 120 or frame >= U.TOTAL_FRAMES - 90:
                label, col = "GFX", (120, 195, 172)
            elif kind in ("final", "render"):
                label, col = "REAL", (120, 195, 172)
            else:
                label, col = "MOCK", (168, 160, 138)
            chip = U.render_tracked(label, (*U.F_AV_DEMI, 9), (*U.F_AV_DEMI, 9), 1.5,
                                    col, alpha=0.88)
            canv.paste(chip, (x + 2, y + 4), chip)

    footer = ("样帧来源：REAL = 真实渲染的 --render 样张（优先显示）；MOCK = --preview 960×480 放大 mock；"
              "GFX = 原样读取的 graphics_frames 成片帧（缺帧时 --preview 才用占位）。")
    foot_l = U.render_tracked(footer, (*U.F_AV_REG, 12), (*U.F_HIRA_W3, 13), 0.3,
                              (146, 152, 141), alpha=0.80)
    canv.paste(foot_l, (margin, canvas_h - footer_h + 17), foot_l)

    CONTACT.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONTACT.with_name(".post_contact.tmp")
    canv.save(tmp, "JPEG", quality=93, subsampling=0, optimize=True)
    os.replace(tmp, CONTACT)
    print(f"contact sheet -> {CONTACT}  ({canv.size[0]}x{canv.size[1]})")
    if missing:
        print(f"  WARNING: missing sample files for frames: {U.format_ranges(missing)}")
        return 1
    return 0


# ---------------------------------------------------------------------------
# Main run
# ---------------------------------------------------------------------------
def run(args) -> int:
    # ---- resolve mode / frame selection -----------------------------------
    if args.render and args.preview is not None:
        print("error: use either --render or --preview, not both", file=sys.stderr)
        return 2
    if args.preview is not None:
        mode = "preview"
    elif args.render:
        mode = "render"
    elif args.frames is not None:
        mode = "preview"                    # bare --frames = look-dev mock
    else:
        print("error: give --render, --preview [FRAMES], or --frames FRAMES "
              "(or --check / --contact)", file=sys.stderr)
        return 2

    if args.preview is not None and args.frames is not None and args.preview != "reps":
        print("error: use either --preview FRAMES or --frames FRAMES, not both", file=sys.stderr)
        return 2
    if args.preview is not None:
        spec = args.frames if (args.frames is not None and args.preview == "reps") else args.preview
    else:
        spec = args.frames
    if spec is None:
        if mode == "render":
            frames = list(range(U.TOTAL_FRAMES))
        else:
            frames = list(U.PREVIEW_REPS)
    else:
        try:
            frames = U.parse_frame_spec(spec)
        except Exception as e:
            print(f"error: bad frame selection {spec!r}: {e}", file=sys.stderr)
            return 2
    if not frames:
        print("error: no frames selected", file=sys.stderr)
        return 2

    subset_named = (mode == "preview") or (args.frames is not None)
    if args.out_dir:
        outdir = Path(args.out_dir).expanduser().resolve()
        named = False
        prefix = ""
    elif mode == "preview":
        outdir = POST_PREVIEW
        named = True
        prefix = "preview"
    elif subset_named:
        outdir = POST_PREVIEW
        named = True
        prefix = "render"
    else:
        outdir = COMPOSED
        named = False
        prefix = ""

    workers = max(1, int(args.workers))
    if workers > 10:
        print(f"warning: clamping --workers {workers} -> 8", file=sys.stderr)
        workers = 8

    print("=" * 78)
    print(f"SJTU post-composite | mode={mode} | frames={len(frames)}"
          f"{' (' + U.format_ranges(frames) + ')' if len(frames) <= 30 else ''}")
    print(f"  output : {outdir}  ({'named ' + prefix + '_xxxxx_<shot>.jpg' if named else 'xxxxx.jpg'})")
    print(f"  quality: JPEG q{JPEG_QUALITY}, 4:4:4 (subsampling=0), {U.W}x{U.H}")
    print(f"  workers: {workers} | force={bool(args.force)}")
    print("=" * 78)

    fm = U.check_fonts()
    if fm:
        print("error: required system fonts missing:\n  " + "\n  ".join(fm), file=sys.stderr)
        return 2

    # ---- preflight inputs ---------------------------------------------------
    preflight_missing = False
    full_run = (mode == "render" and args.frames is None)
    if mode == "render":
        miss3d, missg, bad_frames = check_inputs_for_frames(frames)
        if miss3d or missg:
            preflight_missing = True
            print("Missing input frames:")
            _print_missing(miss3d, missg)
            if bad_frames:
                print(f"  affected requested frames: {len(bad_frames)} "
                      f"({U.format_ranges(bad_frames[:60])}{' …' if len(bad_frames) > 60 else ''})")
            if args.strict:
                print("--strict: aborting before any work.", file=sys.stderr)
                return 2
            bad_set = set(bad_frames)
            todo = [f for f in frames if f not in bad_set]
            if not todo:
                print("Nothing composable yet — aborting. Fill inputs and rerun (existing outputs are skipped).",
                      file=sys.stderr)
                return 2
            print(f"  Processing the {len(todo)} composable frame(s); "
                  f"{len(bad_frames)} will be left for a later run.")
            frames = todo
        # output dir creation early (so a permission error surfaces now)
        outdir.mkdir(parents=True, exist_ok=True)
    else:
        outdir.mkdir(parents=True, exist_ok=True)

    # ---- count what can be skipped (avoid IPC for those) --------------------
    tasks = []
    preskip = 0
    for f in frames:
        op = output_path_for(f, outdir, named, prefix)
        if (not args.force) and op.is_file() and op.stat().st_size > 4096:
            preskip += 1
            continue
        tasks.append((f, str(op), bool(args.force)))
    if preskip:
        print(f"skipping {preskip} frame(s) already present (use --force to overwrite)")

    t_start = time.time()
    errors = []
    done = 0
    skipped = 0
    if tasks:
        # Build static assets BEFORE fork so the kids share them copy-on-write.
        print("building static assets (text layers, scrims, LUT, grain, HUD)…", flush=True)
        t_build = time.time()
        global _COMP
        _COMP = Compositor(mode)
        print(f"  assets ready in {time.time() - t_build:.2f}s", flush=True)

        if workers == 1:
            gen = (_worker_compose(t) for t in tasks)
            pool = None
        else:
            try:
                ctx = mp.get_context("fork")
            except ValueError:
                ctx = mp.get_context()
            if ctx.get_start_method() == "fork":
                pool = ctx.Pool(processes=workers)   # _COMP inherited
            else:  # pragma: no cover - macOS/Linux use fork
                print("note: fork unavailable; using spawn workers (slower asset build per worker)")
                pool = ctx.Pool(processes=workers,
                                initializer=_spawn_init, initargs=(mode,))
            gen = pool.imap_unordered(_worker_compose, tasks, chunksize=4)

        last_report = time.time()
        total = len(tasks)
        try:
            for k, (frame, status, info) in enumerate(gen, 1):
                if status == "done":
                    done += 1
                elif status == "skip":
                    skipped += 1
                else:
                    errors.append((frame, info))
                    print(f"\n[ERROR] frame {frame}: {info.strip().splitlines()[-1] if info.strip() else 'error'}")
                now = time.time()
                if k == total or k % 25 == 0 or (now - last_report) > 15:
                    el = now - t_start
                    rate = (done + skipped) / max(el, 1e-6)
                    eta = (total - k) / max(rate, 1e-6)
                    print(f"  [{k:4d}/{total}] done={done} skip={skipped} err={len(errors)} "
                          f"| {rate:5.1f} f/s | eta {int(eta // 60)}:{int(eta % 60):02d}", flush=True)
                    last_report = now
        finally:
            if pool is not None:
                pool.close()
                pool.join()
    else:
        print("all requested frames already present — nothing to do")

    elapsed = time.time() - t_start
    print("-" * 78)
    print(f"finished in {elapsed:.1f}s: composed={done}, skipped={skipped}, "
          f"pre-skipped={preskip}, errors={len(errors)}")
    print(f"output: {outdir}")
    if errors:
        print("errors on frames: " + ", ".join(str(f) for f, _ in errors[:30]))
        return 1
    if mode == "render" and preflight_missing:
        if full_run:
            print("NOTE: inputs are still missing for the full film — rerun --render after they are rendered.")
        else:
            print("NOTE: some requested frames could not be composed (missing inputs listed above).")
        return 2
    if full_run:
        miss3d, missg, bad_frames = check_inputs_for_frames(list(range(U.TOTAL_FRAMES)))
        if miss3d or missg:
            print("NOTE: inputs still missing for the full film — rerun --render after they are rendered.")
            _print_missing(miss3d, missg)
            return 2
    return 0


def _spawn_init(mode):
    global _COMP
    _COMP = Compositor(mode)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def make_parser():
    p = argparse.ArgumentParser(
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="SJTU Minhang Campus 3D film — final post-composite (1920x1080, 24 fps, 1410 f).",
        epilog="""
examples:
  python3 post.py --render                all 1410 frames -> ../composed/xxxxx.jpg (resume-safe)
  python3 post.py --preview               curated mock look-dev samples -> post_preview/
  python3 post.py --preview 405,510,870   only those frames (mock, from ../preview/*.jpg)
  python3 post.py --frames 405,510,870    same as --preview 405,510,870
  python3 post.py --render --frames 405   real-input frame(s) -> post_preview/render_0405_*.jpg
  python3 post.py --preview all           all 1410 from mock (incl. placeholder title frames)
  python3 post.py --check                 readiness report (exit 0 if all inputs present)
  python3 post.py --contact               rebuild post_contact.jpg from post_preview samples
""")
    p.add_argument("--render", action="store_true",
                   help="use real EEVEE renders + graphics_frames -> ../composed/xxxxx.jpg")
    p.add_argument("--preview", nargs="?", const="reps", default=None, metavar="FRAMES",
                   help="mock look-dev mode (960x480 previews upscaled). Optional frame list "
                        "(comma/range, 'all', 'reps'). Default: curated representatives.")
    p.add_argument("--frames", metavar="FRAMES",
                   help="frame list: 405,510,870 or ranges 120-180,300. Bare --frames implies --preview.")
    p.add_argument("--out-dir", metavar="DIR",
                   help="override output directory (predictable xxxxx.jpg names).")
    p.add_argument("--workers", type=int, default=DEFAULT_WORKERS,
                   help=f"worker processes (default {DEFAULT_WORKERS}; 1 = in-process, max 8)")
    p.add_argument("--force", action="store_true", help="overwrite existing outputs")
    p.add_argument("--strict", action="store_true",
                   help="--render: abort before processing if any input frame is missing")
    p.add_argument("--check", action="store_true", help="print input/output readiness and exit")
    p.add_argument("--contact", action="store_true", help="build post_contact.jpg and exit")
    return p


def main(argv=None) -> int:
    args = make_parser().parse_args(argv)
    if args.check and args.contact:
        print("error: --check and --contact are separate commands", file=sys.stderr)
        return 2
    if args.check:
        if args.render or args.preview is not None or args.frames:
            print("error: --check cannot be combined with rendering options", file=sys.stderr)
            return 2
        return run_check()
    if args.contact:
        if args.render or args.preview is not None or args.frames:
            print("error: --contact cannot be combined with rendering options", file=sys.stderr)
            return 2
        return build_contact()
    return run(args)


if __name__ == "__main__":
    sys.exit(main())

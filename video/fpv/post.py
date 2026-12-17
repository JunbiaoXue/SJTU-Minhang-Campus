#!/usr/bin/env python3
"""post.py -- FPV drone-cut post-composite (independent of the main film).

  SJTU Minhang Campus · 穿行交大 / FPV DRONE CUT · 540 frames @ 24 fps = 22.5 s
  frames   0-449 : 1920x1080 EEVEE plates -> FPV grade -> full-frame FPV HUD/OSD
                   (telemetry.json) -> opening title (F5-52) + chapter titles
  frames 450-539 : endcard_frames/{local:05d}.png read directly -> JPEG q95

Typical use:
  python3 post.py --render --workers 6 --strict    # all 540 -> composed/xxxxx.jpg
  python3 post.py --check                          # readiness report
  python3 post.py --preview                        # curated look-dev frames
  python3 post.py --preview 26,108,318,455         # selected frames -> post_preview/
  python3 post.py --contact                        # rebuild post_contact.jpg

Only numpy + Pillow are needed.  All static assets are built once in the parent
and inherited by forked workers.
"""
from __future__ import annotations

import argparse
import glob
import multiprocessing as mp
import os
import sys
import time
import traceback
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import post_utils_fpv as U  # noqa: E402

RENDERS = HERE / "renders"
ENDCARDS = HERE / "endcard_frames"
MOCK = HERE / "mock_plates"
PREVIEWS = HERE / "previews"
TELEMETRY = HERE / "telemetry.json"
COMPOSED = HERE / "composed"
POST_PREVIEW = HERE / "post_preview"
CONTACT = HERE / "post_contact.jpg"

JPEG_QUALITY = 95
JPEG_SUBSAMPLING = 0
DEFAULT_WORKERS = 6


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def frame_tag(frame: int) -> str:
    if frame >= U.ENDCARD_START:
        return "endcard"
    s = U.shot_at(frame)
    return s.key if s else "unknown"


def is_endcard(frame: int) -> bool:
    return frame >= U.ENDCARD_START


def endcard_local(frame: int) -> int:
    return frame - U.ENDCARD_START


# ---------------------------------------------------------------------------
# Compositor (built once in parent; fork shares via COW)
# ---------------------------------------------------------------------------
class Compositor:
    def __init__(self, mode: str, telemetry: U.Telemetry, telemetry_status: str = "ok"):
        self.mode = mode
        self.telemetry = telemetry
        self.telemetry_status = telemetry_status
        self.look = U.Look()
        self.hud = U.HUD()
        self.hud_shade = U.build_hud_shade()
        self.opening_block, self.opening_x, self.opening_y = U.build_opening_block()
        self.chapter_blocks = {s.key: U.build_chapter_block(s) for s in U.FPV_SHOTS}
        self.opening_scrim, self.opening_scrim_y, self.opening_scrim_x = U.build_opening_scrim()
        self.chapter_scrim, self.chapter_scrim_y, self.chapter_scrim_x = U.build_chapter_scrim()
        self.mock_cache = {}
        self.preview_cache = {}
        self.preview_files = []
        if PREVIEWS.is_dir():
            for p in sorted(PREVIEWS.glob("*.jpg")):
                try:
                    self.preview_files.append((int(p.name[:5]), p))
                except Exception:
                    pass
            self.preview_files.sort()
        if mode == "preview":
            self._warm_mock()

    def _nearest_preview(self, frame: int):
        """Nearest 960x540 preview still from the render team's previews/ folder."""
        if not self.preview_files:
            return None
        best = min(self.preview_files, key=lambda t: abs(t[0] - frame))[1]
        im = self.preview_cache.get(best)
        if im is None:
            im = Image.open(best).convert("RGB").resize((U.W, U.H), Image.Resampling.LANCZOS)
            self.preview_cache[best] = im
        return im

    # ---- sources -----------------------------------------------------------
    def _warm_mock(self):
        for s in U.FPV_SHOTS:
            for suffix in ("a", "b"):
                p = MOCK / f"{s.mock_key}_{suffix}.jpg"
                if p.is_file():
                    self.mock_cache[(s.mock_key, suffix)] = Image.open(p).convert("RGB")

    def _mock_plate(self, shot, frame) -> Image.Image:
        lf = frame - shot.start
        if shot.key == "s01_xuanhuai":
            suffix = "a" if lf < 50 else "b"
        elif shot.key == "s02_arch_lake":
            suffix = "a" if lf < 45 else "b"
        else:
            suffix = "a"
        im = self.mock_cache.get((shot.mock_key, suffix)) or self.mock_cache.get((shot.mock_key, "a"))
        if im is None:
            # last-resort flat ink fallback (still lets the HUD be previewed)
            im = Image.new("RGB", (U.W, U.H), (22, 44, 46))
        return im.copy()

    def plate(self, frame: int) -> Image.Image:
        """Raw 1920x1080 RGB plate for a frame in 0..449."""
        if self.mode == "preview":
            p = RENDERS / f"{frame:05d}.png"
            if p.is_file():
                im = Image.open(p)
                im.load()
                if im.size == (U.W, U.H):
                    return im.convert("RGB")
            pv = self._nearest_preview(frame)
            if pv is not None:
                return pv.copy()
            return self._mock_plate(U.shot_at(frame), frame)
        p = RENDERS / f"{frame:05d}.png"
        im = Image.open(p)
        im.load()
        if im.size != (U.W, U.H):
            raise ValueError(f"render {p.name}: expected {U.W}x{U.H}, got {im.size[0]}x{im.size[1]}")
        return im.convert("RGB")

    def endcard_image(self, frame: int) -> Image.Image:
        local = endcard_local(frame)
        p = ENDCARDS / f"{local:05d}.png"
        if p.is_file():
            im = Image.open(p)
            im.load()
            if im.size == (U.W, U.H):
                return im.convert("RGB")
            if self.mode == "preview":
                return im.convert("RGB").resize((U.W, U.H), Image.Resampling.LANCZOS)
            raise ValueError(f"endcard {p.name}: expected {U.W}x{U.H}, got {im.size[0]}x{im.size[1]}")
        if self.mode == "preview":
            return U.make_placeholder_endcard(local)
        raise FileNotFoundError(f"end card frame missing: {p}")

    # ---- 3D frame pipeline -------------------------------------------------
    def compose_3d(self, frame: int) -> Image.Image:
        shot = U.shot_at(frame)
        plate = self.plate(frame)
        im = self.look.grade(plate)
        im = self.look.add_cut_flash(im, frame)
        # fine grain on the graded plate (before UI so HUD stays crisp)
        arr = self.look.add_grain(np.asarray(im), frame)
        im = Image.fromarray(arr, "RGB").convert("RGBA")
        im.alpha_composite(self.hud_shade)

        # opening big title (shot 1, F5-52)
        op = U.opening_alpha(frame)
        if op > 0.001:
            scrim = U.scale_alpha(self.opening_scrim, op)
            im.alpha_composite(scrim, (self.opening_scrim_x, self.opening_scrim_y))
            blk = U.scale_alpha(self.opening_block, op)
            im.alpha_composite(blk, (self.opening_x, self.opening_y + U.opening_slide(frame)))

        # per-shot chapter title (local 6-35)
        ch = U.chapter_alpha(shot, frame)
        if ch > 0.001:
            scr = U.scale_alpha(self.chapter_scrim, ch)
            im.alpha_composite(scr, (self.chapter_scrim_x, self.chapter_scrim_y))
            block, bx, by = self.chapter_blocks[shot.key]
            blk = U.scale_alpha(block, ch)
            im.alpha_composite(blk, (bx, by + U.chapter_slide(shot, frame)))

        tel = self.telemetry.get(frame)
        hud = self.hud.render(tel, frame)
        im.alpha_composite(hud)
        return im.convert("RGB")

    def compose(self, frame: int) -> Image.Image:
        if is_endcard(frame):
            return self.endcard_image(frame).copy()
        return self.compose_3d(frame)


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
# output names / preflight
# ---------------------------------------------------------------------------
def output_path_for(frame: int, outdir: Path, named: bool, prefix: str) -> Path:
    if named:
        return outdir / f"{prefix}_{frame:05d}_{frame_tag(frame)}.jpg"
    return outdir / f"{frame:05d}.jpg"


def missing_render_inputs(frames):
    miss_r = [f for f in frames if f <= U.RENDER_END and not (RENDERS / f"{f:05d}.png").is_file()]
    miss_e = [f - U.ENDCARD_START for f in frames if f >= U.ENDCARD_START
              and not (ENDCARDS / f"{f - U.ENDCARD_START:05d}.png").is_file()]
    return sorted(miss_r), sorted(miss_e)


def run_check() -> int:
    print("=" * 78)
    print("SJTU FPV drone cut | post-composite input / output readiness")
    print("=" * 78)
    print(f"  work dir      : {HERE}")
    print(f"  composed dir  : {COMPOSED}")
    fonts_missing = U.check_fonts()
    print(f"  fonts         : {'OK' if not fonts_missing else 'MISSING ' + ', '.join(fonts_missing)}")
    print(f"  timeline      : {U.TOTAL_FRAMES} frames @ {U.FPS} fps = {U.TOTAL_FRAMES / U.FPS:.2f} s, "
          f"{U.W}x{U.H} full-frame (no letterbox)")

    have_r = sum(1 for f in range(0, U.RENDER_END + 1) if (RENDERS / f"{f:05d}.png").is_file())
    miss_r = [f for f in range(0, U.RENDER_END + 1) if not (RENDERS / f"{f:05d}.png").is_file()]
    print(f"  FPV renders   : {have_r}/{U.RENDER_END + 1} present (00000–00449)"
          + ("" if not miss_r else f"  | missing {len(miss_r)}: {U.format_ranges(miss_r)}"))
    have_e = sum(1 for l in range(U.ENDCARD_COUNT) if (ENDCARDS / f"{l:05d}.png").is_file())
    miss_e = [l for l in range(U.ENDCARD_COUNT) if not (ENDCARDS / f"{l:05d}.png").is_file()]
    print(f"  endcard frames: {have_e}/{U.ENDCARD_COUNT} present (local 00000–00089)"
          + ("" if not miss_e else f"  | missing {len(miss_e)}: {U.format_ranges(miss_e)}"))
    tel, tstat, tnote = U.load_telemetry_file(TELEMETRY)
    print(f"  telemetry     : {tstat.upper()}"
          + (f"  ({tnote})" if tnote else ""))
    print(f"  preview mocks : {len(list(MOCK.glob('*.jpg')))} jpg in {MOCK}")
    have_comp = sum(1 for f in range(U.TOTAL_FRAMES) if (COMPOSED / f"{f:05d}.jpg").is_file())
    print(f"  composed out  : {have_comp}/{U.TOTAL_FRAMES} present in {COMPOSED}")
    print(f"  post_preview  : {len(list(POST_PREVIEW.glob('*.jpg')))} jpg; "
          f"contact={'yes' if CONTACT.is_file() else 'no'}")
    ready = (not miss_r) and (not miss_e) and (tstat == "ok") and (not fonts_missing)
    print("-" * 78)
    print("  READY for --render" if ready else "  NOT READY — inputs still missing (see above)")
    return 0 if ready else 1


# ---------------------------------------------------------------------------
# contact sheet
# ---------------------------------------------------------------------------
def find_sample_source(frame: int):
    p = COMPOSED / f"{frame:05d}.jpg"
    if p.is_file():
        return p, "final"
    for pat, kind in ((f"render_{frame:05d}_*.jpg", "render"), (f"preview_{frame:05d}_*.jpg", "preview")):
        hits = sorted(glob.glob(str(POST_PREVIEW / pat)))
        if hits:
            return Path(hits[0]), kind
    return None, None


def build_contact() -> int:
    margin, gap, tw, th, cap_h, row_gap = 32, 16, 452, 254, 32, 16
    header_h, top0, rows, footer_h = 96, 22, 4, 56
    ch = top0 + header_h + rows * (th + cap_h + row_gap) + footer_h

    yy = np.linspace(0, 1, ch, dtype=np.float32)[:, None]
    xx = np.linspace(0, 1, U.W, dtype=np.float32)[None, :]
    bg = np.empty((ch, U.W, 3), dtype=np.float32)
    bg[..., 0] = 6 + 5 * yy
    bg[..., 1] = 13 + 11 * yy
    bg[..., 2] = 15 + 9 * yy
    bg += np.exp(-((xx / 0.55) ** 2 + (yy / 0.30) ** 2))[..., None] * np.array([7, 7, 4], dtype=np.float32)
    bg += np.random.default_rng(7).normal(0, 0.8, (ch, U.W, 1)).astype(np.float32)
    canv = Image.fromarray(np.clip(bg + 0.5, 0, 255).astype(np.uint8), "RGB")
    from PIL import ImageDraw
    d = ImageDraw.Draw(canv)
    d.rectangle([18, 18, U.W - 19, ch - 19], outline=(92, 78, 48), width=1)

    t1 = U.render_tracked("穿行交大 · FPV 番外篇 · 后期合成样帧", (*U.F_SONG_BLACK, 37), (*U.F_SONG_BLACK, 37),
                          1.6, (247, 235, 213), (223, 200, 160), 1.0)
    canv.paste(t1, (margin, top0 + 2), t1)
    sub = U.render_tracked("FPV DRONE CUT  ·  SJTU MINHANG CAMPUS  ·  POST-COMPOSITE LOOK DEVELOPMENT",
                           (*U.F_AV_DEMI, 12), (*U.F_HIRA_W3, 12), 2.8, (215, 180, 118), alpha=0.95)
    canv.paste(sub, (margin + 2, top0 + 61), sub)
    right = U.render_tracked("1920 × 1080  ·  24 FPS  ·  22.50 s  ·  540 FRAMES",
                             (*U.F_AV_MED, 12), (*U.F_HIRA_W3, 12), 2.0, (174, 168, 147), alpha=0.85)
    canv.paste(right, (U.W - margin - right.size[0], top0 + 47), right)
    d.line([(margin, top0 + header_h - 13), (U.W - margin, top0 + header_h - 13)],
           fill=(91, 77, 50), width=1)

    grid_top = top0 + header_h
    missing = []
    for i, (frame, caption) in enumerate(U.CONTACT_PLAN[:16]):
        col, row = i % 4, i // 4
        x = margin + col * (tw + gap)
        y = grid_top + row * (th + cap_h + row_gap)
        src, kind = find_sample_source(frame)
        if src is None:
            missing.append(frame)
            tile = Image.new("RGB", (tw, th), (16, 30, 31))
            tile.paste((180, 160, 120), (tw // 2 - 30, th // 2 - 8, tw // 2 + 30, th // 2 + 8))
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
        if kind in ("final", "render", "preview"):
            is_real_endcard = (frame >= U.ENDCARD_START and
                               (ENDCARDS / f"{frame - U.ENDCARD_START:05d}.png").is_file())
            if kind == "preview" and is_real_endcard:
                label, col = "ENDCARD", (120, 195, 172)
            else:
                label = {"final": "FINAL", "render": "REAL", "preview": "MOCK"}[kind]
                col = (120, 195, 172) if kind in ("final", "render") else (168, 160, 138)
            chip = U.render_tracked(label, (*U.F_AV_DEMI, 9), (*U.F_AV_DEMI, 9), 1.5, col, alpha=0.88)
            canv.paste(chip, (x + 2, y + 4), chip)

    footer = ("REAL = 真实 renders 的 --render 样张（优先）；MOCK = --preview 占位素材（renders 未就绪时用 mock_plates）；"
              "FINAL = composed 最终帧；片尾 450–539 原样读取 endcard_frames。HUD 数值来自 telemetry.json。")
    foot_l = U.render_tracked(footer, (*U.F_AV_REG, 12), (*U.F_HIRA_W3, 13), 0.3,
                              (146, 152, 141), alpha=0.80)
    canv.paste(foot_l, (margin, ch - footer_h + 17), foot_l)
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
# main run
# ---------------------------------------------------------------------------
def run(args) -> int:
    if args.render and args.preview is not None:
        print("error: use either --render or --preview, not both", file=sys.stderr)
        return 2
    if args.preview is not None:
        mode = "preview"
    elif args.render:
        mode = "render"
    elif args.frames is not None:
        mode = "preview"
    else:
        print("error: give --render, --preview [FRAMES], or --frames FRAMES (or --check / --contact)",
              file=sys.stderr)
        return 2

    if args.preview is not None and args.frames is not None and args.preview != "reps":
        print("error: use either --preview FRAMES or --frames FRAMES, not both", file=sys.stderr)
        return 2
    if args.preview is not None:
        spec = args.frames if (args.frames is not None and args.preview == "reps") else args.preview
    else:
        spec = args.frames
    if spec is None:
        frames = list(range(U.TOTAL_FRAMES)) if mode == "render" else list(U.PREVIEW_REPS)
    else:
        try:
            frames = _parse_spec(spec)
        except Exception as e:
            print(f"error: bad frame selection {spec!r}: {e}", file=sys.stderr)
            return 2
    if not frames:
        print("error: no frames selected", file=sys.stderr)
        return 2

    named = False
    prefix = ""
    if args.out_dir:
        outdir = Path(args.out_dir).expanduser().resolve()
        named = False
    elif mode == "preview":
        outdir = POST_PREVIEW
        named = True
        prefix = "preview"
    elif args.frames is not None:
        outdir = POST_PREVIEW
        named = True
        prefix = "render"
    else:
        outdir = COMPOSED
        outdir.mkdir(parents=True, exist_ok=True)

    workers = max(1, int(args.workers))
    if workers > 10:
        print(f"warning: clamping --workers {workers} -> 8", file=sys.stderr)
        workers = 8

    print("=" * 78)
    print(f"SJTU FPV post-composite | mode={mode} | frames={len(frames)}"
          f"{' (' + U.format_ranges(frames) + ')' if len(frames) <= 30 else ''}")
    print(f"  output : {outdir}  ({'named ' + prefix + '_xxxxx_<shot>.jpg' if named else 'xxxxx.jpg'})")
    print(f"  quality: JPEG q{JPEG_QUALITY}, 4:4:4 (subsampling=0), {U.W}x{U.H}")
    print(f"  workers: {workers} | force={bool(args.force)}")
    print("=" * 78)

    fm = U.check_fonts()
    if fm:
        print("error: required system fonts missing:\n  " + "\n  ".join(fm), file=sys.stderr)
        return 2

    tel, tstat, tnote = U.load_telemetry_file(TELEMETRY)
    if mode == "preview":
        if tstat != "ok":
            tel = U.Telemetry(None, "mock", "preview uses procedural fallback telemetry")
            tstat = "mock"
    preflight_missing = False
    full_run = (mode == "render" and args.frames is None)

    if mode == "render":
        need_3d = [f for f in frames if f <= U.RENDER_END]
        miss3d, misse = missing_render_inputs(frames)
        tele_missing = (tstat != "ok") and bool(need_3d)
        if miss3d or misse or tele_missing:
            preflight_missing = True
            print("Missing input frames / files:")
            if miss3d:
                print(f"  [MISSING] FPV renders ({len(miss3d)}): {U.format_ranges(miss3d)}  -> {RENDERS}")
            if misse:
                print(f"  [MISSING] end-card frames local ({len(misse)}): {U.format_ranges(misse)}  -> {ENDCARDS}")
            if tele_missing:
                print(f"  [MISSING] telemetry.json ({tstat}: {tnote})  -> {TELEMETRY}")
                print(f"            needed for frames {U.format_ranges(need_3d)}")
            bad = set(miss3d) | set(f + U.ENDCARD_START for f in misse)
            if tele_missing:
                bad |= set(need_3d)
            if args.strict:
                print("--strict: aborting before any work.", file=sys.stderr)
                return 2
            todo = [f for f in frames if f not in bad]
            if not todo:
                print("Nothing composable yet — fill inputs and rerun (existing outputs are skipped).",
                      file=sys.stderr)
                return 2
            print(f"  Processing the {len(todo)} composable frame(s); {len(bad & set(frames))} left for a later run.")
            frames = todo
        outdir.mkdir(parents=True, exist_ok=True)
    else:
        outdir.mkdir(parents=True, exist_ok=True)
        if tstat == "mock":
            print(f"  telemetry: {tstat.upper()} ({tnote})")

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

    t0 = time.time()
    errors = []
    done = skipped = 0
    if tasks:
        print("building static assets (grade LUT, HUD, titles, scrims)…", flush=True)
        tb = time.time()
        global _COMP
        _COMP = Compositor(mode, tel, tstat)
        print(f"  assets ready in {time.time() - tb:.2f}s", flush=True)

        if workers == 1:
            gen = (_worker_compose(t) for t in tasks)
            pool = None
        else:
            try:
                ctx = mp.get_context("fork")
            except ValueError:
                ctx = mp.get_context()
            if ctx.get_start_method() == "fork":
                pool = ctx.Pool(processes=workers)
            else:  # pragma: no cover
                pool = ctx.Pool(processes=workers, initializer=_spawn_init,
                                initargs=(mode, tel, tstat))
            gen = pool.imap_unordered(_worker_compose, tasks, chunksize=4)
        last = time.time()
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
                if k == total or k % 25 == 0 or (now - last) > 15:
                    el = now - t0
                    rate = (done + skipped) / max(el, 1e-6)
                    eta = (total - k) / max(rate, 1e-6)
                    print(f"  [{k:4d}/{total}] done={done} skip={skipped} err={len(errors)} "
                          f"| {rate:5.1f} f/s | eta {int(eta // 60)}:{int(eta % 60):02d}", flush=True)
                    last = now
        finally:
            if pool is not None:
                pool.close()
                pool.join()
    else:
        print("all requested frames already present — nothing to do")

    elapsed = time.time() - t0
    print("-" * 78)
    print(f"finished in {elapsed:.1f}s: composed={done}, skipped={skipped}, pre-skipped={preskip}, "
          f"errors={len(errors)}")
    print(f"output: {outdir}")
    if errors:
        print("errors on frames: " + ", ".join(str(f) for f, _ in errors[:30]))
        return 1
    if mode == "render" and preflight_missing:
        if full_run:
            print("NOTE: inputs are still missing for the full FPV cut — rerun --render when ready.")
        else:
            print("NOTE: some requested frames could not be composed (missing inputs listed above).")
        return 2
    if full_run:
        mr = [f for f in range(0, U.TOTAL_FRAMES) if not (COMPOSED / f"{f:05d}.jpg").is_file()]
        if mr:
            print(f"NOTE: composed is not complete ({len(mr)} missing): {U.format_ranges(mr[:40])}")
            return 2
    return 0


def _spawn_init(mode, tel, tstat):
    global _COMP
    _COMP = Compositor(mode, tel, tstat)


# local frame-spec parser (kept independent from the main film's utils)
def _parse_spec(spec: str) -> list[int]:
    s = spec.strip().lower()
    if s in ("all", "*"):
        return list(range(U.TOTAL_FRAMES))
    if s in ("reps", "preview", "default"):
        return list(U.PREVIEW_REPS)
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
    bad = [n for n in out if n < 0 or n >= U.TOTAL_FRAMES]
    if bad:
        raise ValueError(f"frame numbers out of range 0..{U.TOTAL_FRAMES - 1}: {U.format_ranges(bad)}")
    return sorted(out)



def make_parser():
    p = argparse.ArgumentParser(
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="SJTU FPV drone cut — final post-composite (1920x1080, 24 fps, 540 frames, 22.5 s).",
        epilog="""
examples:
  python3 post.py --render --workers 6 --strict   all 540 frames -> composed/xxxxx.jpg
  python3 post.py --preview                        curated look-dev frames -> post_preview/
  python3 post.py --preview 26,108,318,455         only those frames (mock where renders missing)
  python3 post.py --frames 198,400                 same as --preview 198,400
  python3 post.py --render --frames 318            real-input frame(s) -> post_preview/render_*.jpg
  python3 post.py --check                          readiness report (exit 0 if all inputs present)
  python3 post.py --contact                        rebuild post_contact.jpg
""")
    p.add_argument("--render", action="store_true",
                   help="final mode: FPV renders + telemetry + endcard_frames -> composed/xxxxx.jpg")
    p.add_argument("--preview", nargs="?", const="reps", default=None, metavar="FRAMES",
                   help="mock / look-dev mode (real renders used when present, mock plates otherwise). "
                        "Optional frame list (comma/range, 'all', 'reps').")
    p.add_argument("--frames", metavar="FRAMES", help="frame list: 26,108,318,455 or ranges 0-30,90")
    p.add_argument("--out-dir", metavar="DIR", help="override output directory (predictable xxxxx.jpg names)")
    p.add_argument("--workers", type=int, default=DEFAULT_WORKERS,
                   help=f"worker processes (default {DEFAULT_WORKERS}; 1 = in-process, max 8)")
    p.add_argument("--force", action="store_true", help="overwrite existing outputs")
    p.add_argument("--strict", action="store_true",
                   help="--render: abort before processing if any input is missing")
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

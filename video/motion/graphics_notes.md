# SJTU Minhang Campus — Motion Graphics Notes

## Deliverables

- `graphics_frames/00000.png` … `00119.png`: intro, 120 frames = 5.00 s at 24 fps.
- `graphics_frames/01320.png` … `01409.png`: end card, 90 frames = 3.75 s at 24 fps.
- `make_graphics.py`: deterministic generator for all 210 frames, review stills and the contact sheet.
- `graphics_contact.jpg`: 10-frame review sheet (5 intro + 5 end-card key moments).
- `review/intro_00098.png`, `review/intro_00064.png`, `review/intro_00040.png`,
  `review/intro_00113.png`, `review/outro_01396.png`, `review/outro_01364.png`,
  `review/outro_01342.png`, `review/outro_01406.png`: full-size 1920×1080 review stills copied from the final frames.

All 210 final frames are RGB PNG, 1920×1080, 8-bit, with no alpha channel. Only files under
`video/motion/` owned by this motion-graphics task were written.

## Design

### Intro — FROM DATA TO A CAMPUS (frames 00000–00119)

Deep ink-blue/green architectural sheet, fine 48/192 px survey grid, registration marks and
margin rulers. On the left, a data panel introduces the real source: 43 boundary nodes, 80 road
polygons, 8 water polygons, 93 green polygons, 266 building footprints and 949 tree points.

The right-hand blueprint is drawn directly from `source/model_data.json` and
`source/trees.json` (no plan image, no external photos): boundary polygon, green/wood/farm
washes, water polygons, OSM road classes, 266 building outlines, 949 tree dots, and seven
landmark badges anchored to their actual model positions. A cyan/gold scan band sweeps left to
right as layers resolve; landmark badges and three map callouts (思源湖, 致远湖, 东大门) appear
after the geometry has settled. The lower legend counts up in step with the layers: 43 NODES /
266 FOOTPRINTS / 08 BODIES / 949 POINTS / 07 HANDCRAFTED.

At about 2.3 s the data panel clears and the title block resolves: Songti SC Black `上海交通大学`
on line one (102 px, tracking 4 px), `闵行校区` on line two (102 px, tracking 8 px), plus the
gold tracked kicker, thin gold rule, `方寸之间，看见交大`, and the English micro-line.
The rightmost title ink is at x≈752 px and the map frame begins at x=790 px — 38 px of clean
space. A slow reverse gold read-sweep keeps the map alive while the title holds. From frame 101
the frame ramps into a champagne/warm-white light field with a thin anamorphic streak, reaching
0.975 flash mix at frame 00119 for the cut to the bright 3D panorama.

Beat accents are placed near the 96 BPM grid (15-frame beat / 60-frame bar): layer arrivals,
title lock-up and the hold are phased around 15-frame beats. Deliberate fades and eased sweeps
are mixed in so the edit does not feel mechanical.

### End card — 方寸交大 / A CAMPUS IN MINIATURE (global frames 01320–01409)

Warm umber/ink-teal gradient, quiet gold plan grid and large construction rings. The campus
geometry returns on the right as a low-key gold/teal line-art watermark, with a slow drift, a
single expanding survey ring and a soft diagonal scan light across it.

Left block: terracotta vertical bar, `EPILOGUE / 02`, oversized Songti SC Black `方寸交大`
(224 px; `方寸` cream, `交大` warm champagne-gold), `A CAMPUS IN MINIATURE` (tracking contracts
from 13.5 to 8.2 px), a gold rule opening to the right, `上海交通大学 · 闵行校区 | 校园立体沙盘`,
and `饮水思源 · 爱国荣校`. Centered credits fade in from frame n=60–74 (last 0.6 s before
hold):

`266 BUILDING FOOTPRINTS · 7 HANDCRAFTED LANDMARKS · 949 TREES · ONE CAMPUS`

`DATA © OPENSTREETMAP CONTRIBUTORS (ODbL) · MODEL & FILM 2026`

The ending stays stable from ~n=74 to n=80, then dissolves slowly back to deep ink over the
final ~0.4 s. The dark frame at local n=0 is an intentional hard-cut landing from the last 3D
shot; the end frame is still readable and is not pure black.

## Time map (24 fps)

| Section | Global frames | Local | Key events |
|---|---|---|---|
| Intro | 00000–00119 | f=0–119 | bg fade 0–16; boundary draw 7–31; layer sweeps 8–70; data panel 6–50; title kicker 48–60; title glyphs 52–90; subtitle/rule 73–96; light transition 101–119 |
| End card | 01320–01409 | n=0–89 | dark entry 0–9; map fade 1–25; title chars 6–38; tagline 25–43; rule/subtitle 30–52; motto 47–62; credits 60–74; final fade 80–89 |

## Re-running

From the workspace root:

```bash
python3 SJTU-Minhang-Campus/video/motion/make_graphics.py --mode all --workers 4
```

`--mode all` is the default and writes all 210 frames, the review stills and the contact sheet.
Other useful modes:

```bash
python3 SJTU-Minhang-Campus/video/motion/make_graphics.py --mode intro     # 120 intro frames
python3 SJTU-Minhang-Campus/video/motion/make_graphics.py --mode outro     # 90 end-card frames
python3 SJTU-Minhang-Campus/video/motion/make_graphics.py --mode review    # stills + contact.jpg
```

The full 210-frame render was measured at **151.3 s wall-clock** with `--workers 4` on this
machine (asset build ~11 s, effective ~0.65 s/frame across workers, including PNG encoding and
validation). Without `--workers` it falls back to a careful sequential render. The generator
uses fixed NumPy seeds (`1409`, `949`, `20260141`, `7788`) and deterministic layer timing, and
reads only `source/model_data.json` and `source/trees.json`.

## Verification / review

- File set is exact: 120 intro frames (`00000`–`00119`) + 90 outro frames (`01320`–`01409`), no
  gaps or extras; all 210 opened as 1920×1080 RGB PNG.
- Recommended full-resolution checks: `review/intro_00098.png` and
  `review/outro_01396.png`. Process checks: 00020/00040/00064/00086/00113/00119 and
  01324/01334/01342/01364/01384/01408.
- Intro bottom corners: Chinese film credit on the left, coordinate/MMXXVI micro-log on the
  right; the debug frame counter was removed from the intro. The end card keeps its very dim
  global frame/time line at bottom right.
- Fonts used: Songti SC Black/Bold (`/System/Library/Fonts/Supplemental/Songti.ttc`),
  Hiragino Sans GB W3/W6, Avenir Next Medium/Demi Bold. Chinese glyph rendering verified on
  the full-size stills and contact sheet; contact-sheet captions are Latin-only so no fallback
  squares appear in small metadata text.

Known limitations: none blocking. The generator intentionally depends on the supplied macOS
font paths and on Python packages Pillow, NumPy and SciPy (as provided in the task environment).

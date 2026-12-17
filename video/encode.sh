#!/bin/bash
# Assemble the finished 1080p/24fps campus tour film from composed frames + original score.
set -euo pipefail
VIDEO_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$VIDEO_DIR")"
SRC="$VIDEO_DIR/composed/%05d.jpg"
AUDIO="$VIDEO_DIR/audio/score.wav"
OUT="$ROOT/SJTU_Minhang_Campus_Tour_1080p.mp4"
if [ ! -f "$VIDEO_DIR/composed/00000.jpg" ] || [ ! -f "$VIDEO_DIR/composed/01409.jpg" ]; then
  echo "composed frames missing (expected 00000.jpg … 01409.jpg)" >&2
  exit 2
fi
if [ ! -f "$AUDIO" ]; then
  echo "score.wav missing" >&2
  exit 2
fi
ffmpeg -y -hide_banner -loglevel warning \
  -framerate 24 -start_number 0 -i "$SRC" \
  -i "$AUDIO" \
  -map 0:v:0 -map 1:a:0 \
  -vf "format=rgb24,scale=1920:1080:flags=lanczos:in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p,setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709" \
  -c:v libx264 -preset slow -crf 16 -profile:v high -level 4.2 -pix_fmt yuv420p -color_range tv \
  -x264-params "keyint=48:min-keyint=24:scenecut=40:bframes=3:ref=4" \
  -color_primaries bt709 -color_trc bt709 -colorspace bt709 \
  -c:a aac -b:a 256k -ar 48000 -ac 2 \
  -t 58.75 -movflags +faststart \
  -metadata title="方寸交大 · 上海交通大学闵行校区校园立体沙盘漫游" \
  -metadata artist="SJTU Minhang Campus Diorama / DeepSeek Harness" \
  -metadata comment="A cinematic flight through a data-driven architectural diorama. Map data © OpenStreetMap contributors (ODbL). Model and original score made with code in 2026." \
  "$OUT"
echo "WROTE $OUT"

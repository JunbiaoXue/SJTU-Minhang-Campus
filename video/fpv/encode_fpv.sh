#!/bin/bash
# Assemble the 22.5 s FPV spin-off: full-frame 1080p HUD-composited frames + original-score excerpt.
set -euo pipefail
FPV_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$(dirname "$FPV_DIR")")"
OUT="$ROOT/SJTU_Minhang_Campus_FPV_1080p.mp4"
SRC="$FPV_DIR/composed/%05d.jpg"
AUD="$FPV_DIR/audio.wav"
if [ ! -f "$FPV_DIR/composed/00000.jpg" ] || [ ! -f "$FPV_DIR/composed/00539.jpg" ]; then
  echo "composed FPV frames missing" >&2; exit 2
fi
[ -f "$AUD" ] || { echo "audio.wav missing" >&2; exit 2; }
ffmpeg -y -hide_banner -loglevel warning \
  -framerate 24 -start_number 0 -i "$SRC" -i "$AUD" \
  -map 0:v:0 -map 1:a:0 \
  -vf "format=rgb24,scale=1920:1080:flags=lanczos:in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p,setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709" \
  -c:v libx264 -preset slow -crf 16 -profile:v high -level 4.2 -pix_fmt yuv420p -color_range tv \
  -x264-params "keyint=48:min-keyint=24:scenecut=40:bframes=3:ref=4" \
  -color_primaries bt709 -color_trc bt709 -colorspace bt709 \
  -c:a aac -b:a 256k -ar 48000 -ac 2 \
  -t 22.5 -movflags +faststart \
  -metadata title="穿行交大 · FPV 无人机穿行番外篇 | 方寸交大" \
  -metadata artist="SJTU Minhang Campus Diorama / DeepSeek Harness" \
  -metadata comment="FPV side story: low-altitude drone flight through a data-driven architectural diorama of SJTU Minhang. Map data © OpenStreetMap contributors (ODbL). Original procedural score excerpt (36.25–58.75 s)." \
  "$OUT"
echo "WROTE $OUT"

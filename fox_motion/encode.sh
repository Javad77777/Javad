#!/usr/bin/env bash
# Encode rendered PNG frames + synthesized soundtrack into the final MP4.
# Usage: ./encode.sh FRAMES_DIR AUDIO_WAV OUT_MP4
set -euo pipefail
FRAMES=${1:-/tmp/frames}
AUDIO=${2:-/tmp/fox_audio.wav}
OUT=${3:-roobah-heele-gar.mp4}
FFMPEG=$(python3 -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())")
"$FFMPEG" -y -framerate 24 -i "$FRAMES/f_%04d.png" -i "$AUDIO" \
  -vf "scale=1280:720:flags=lanczos,unsharp=5:5:0.45,fade=t=in:st=0:d=0.4,fade=t=out:st=29.25:d=0.75" \
  -c:v libx264 -preset slow -crf 17 -pix_fmt yuv420p -profile:v high \
  -c:a aac -b:a 192k -movflags +faststart -shortest "$OUT"

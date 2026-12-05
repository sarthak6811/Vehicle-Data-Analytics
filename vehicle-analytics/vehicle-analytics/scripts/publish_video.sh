#!/usr/bin/env bash
# Loop an MP4 forever and publish it as a live RTSP stream to MediaMTX.
# Usage: ./scripts/publish_video.sh [video.mp4] [rtsp_url]
set -euo pipefail
VIDEO="${1:-videos/traffic.mp4}"
URL="${2:-rtsp://localhost:8554/traffic}"
[[ -f "$VIDEO" ]] || { echo "Video not found: $VIDEO (put a traffic MP4 in videos/)"; exit 1; }
echo "Publishing $VIDEO -> $URL (Ctrl+C to stop)"
exec ffmpeg -re -stream_loop -1 -i "$VIDEO" \
  -an -c:v libx264 -preset veryfast -tune zerolatency -pix_fmt yuv420p -g 30 \
  -f rtsp -rtsp_transport tcp "$URL"

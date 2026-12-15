#!/usr/bin/env bash
# Đóng đường vào từ Internet (dừng ngrok). Các dịch vụ trên máy vẫn chạy ở 127.0.0.1.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
if [ -f "$ROOT/run/ngrok.pid" ]; then
  kill "$(cat "$ROOT/run/ngrok.pid")" 2>/dev/null && echo "[ngrok] đã dừng"
  rm -f "$ROOT/run/ngrok.pid" "$ROOT/run/online_url.txt"
else
  echo "[ngrok] không chạy"
fi

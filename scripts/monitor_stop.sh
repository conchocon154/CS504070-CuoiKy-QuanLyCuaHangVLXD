#!/usr/bin/env bash
# Dừng Prometheus và Grafana do monitor_start.sh chạy. Dữ liệu số liệu giữ trong run/prometheus.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
for name in grafana prometheus; do
  f="$ROOT/run/$name.pid"
  if [ -f "$f" ]; then kill "$(cat "$f")" 2>/dev/null && echo "[$name] đã dừng"; rm -f "$f"; fi
done

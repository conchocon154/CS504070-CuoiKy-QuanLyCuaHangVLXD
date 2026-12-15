#!/usr/bin/env bash
# Dừng các service do start_all.sh khởi động (dựa trên file pid trong run/).
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

for name in gateway shipping reporting sales purchasing inventory catalog auth; do
  pidfile="$ROOT/run/$name.pid"
  if [ -f "$pidfile" ]; then
    pid="$(cat "$pidfile")"
    if kill -0 "$pid" 2>/dev/null; then
      kill "$pid"
      # Chờ tiến trình thoát hẳn (tối đa 5 giây) để lần start sau không ghi đè log đang mở
      for _ in 1 2 3 4 5 6 7 8 9 10; do kill -0 "$pid" 2>/dev/null || break; sleep 0.5; done
      echo "[$name] đã dừng (pid $pid)"
    else
      echo "[$name] không còn chạy"
    fi
    rm -f "$pidfile"
  fi
done

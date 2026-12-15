#!/usr/bin/env bash
# Chạy tất cả service của phiên bản 2 ở nền. Chỉ dùng cổng 9100-9106, không đụng app khác.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="$ROOT/.venv/bin/python"
mkdir -p "$ROOT/logs" "$ROOT/run" "$ROOT/data"
cd "$ROOT"

# Đọc JWT_SECRET và các biến khác từ .env nếu có
if [ -f "$ROOT/.env" ]; then set -a; . "$ROOT/.env"; set +a; fi

start() {
  local name="$1" module="$2" port="$3"
  local pidfile="$ROOT/run/$name.pid"
  if [ -f "$pidfile" ] && kill -0 "$(cat "$pidfile")" 2>/dev/null; then
    echo "[$name] đang chạy (pid $(cat "$pidfile"))"
    return
  fi
  nohup "$PY" -m uvicorn "$module" --host 127.0.0.1 --port "$port" \
    > "$ROOT/logs/$name.log" 2>&1 &
  echo $! > "$pidfile"
  echo "[$name] http://127.0.0.1:$port"
}

start auth       auth_service.main:app          9104
start catalog    catalog_service.main:app       9101
start inventory  inventory_service.main:app     9102
start purchasing purchasing_service.main:app    9103
start sales      sales_service.main:app         9105
start reporting  reporting_service.main:app     9106
start shipping   shipping_service.main:app      9107

# Gateway gọi các service phía trên, nên khởi động sau cùng
start gateway    gateway.app:app                9100

echo
echo "Mở giao diện: http://127.0.0.1:9100"

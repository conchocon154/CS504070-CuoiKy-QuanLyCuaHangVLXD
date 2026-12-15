#!/usr/bin/env bash
# Mở hệ thống ra Internet qua ngrok để máy khác đăng nhập. Chỉ gateway :9100 được mở, các dịch vụ khác vẫn ở 127.0.0.1.
# Điều kiện: đã có .env với JWT_SECRET và mật khẩu riêng (KHÔNG chạy online với mật khẩu mặc định <tên>123).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [ ! -f .env ] || ! grep -q "^JWT_SECRET=" .env || grep -q "DEMO_PASSWORD_ADMIN=admin123" .env; then
  echo "Chưa có .env với JWT_SECRET và mật khẩu riêng. Dừng, không mở ra Internet." >&2
  exit 1
fi

bash scripts/start_all.sh >/dev/null
for _ in $(seq 1 20); do
  curl -s -m 2 http://127.0.0.1:9100/api/health | grep -q '"reporting":"UP"' && break
  sleep 1
done

if [ -f run/ngrok.pid ] && kill -0 "$(cat run/ngrok.pid)" 2>/dev/null; then
  echo "[ngrok] đang chạy (pid $(cat run/ngrok.pid))"
else
  nohup ngrok http 9100 --log stdout > logs/ngrok.log 2>&1 &
  echo $! > run/ngrok.pid
fi

url=""
for _ in $(seq 1 20); do
  url="$(curl -s http://127.0.0.1:4040/api/tunnels | python3 -c 'import json,sys; t=json.load(sys.stdin)["tunnels"]; print(next((x["public_url"] for x in t if x["public_url"].startswith("https")), ""))' 2>/dev/null || true)"
  [ -n "$url" ] && break
  sleep 1
done
if [ -z "$url" ]; then echo "Không lấy được địa chỉ ngrok, xem logs/ngrok.log" >&2; exit 1; fi
echo "$url" > run/online_url.txt
echo "Địa chỉ online: $url"

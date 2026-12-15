#!/usr/bin/env bash
# Đưa dữ liệu demo về trạng thái chuẩn trước khi thuyết trình.
# Không xóa gì: thư mục data/ hiện tại được cất vào data-backup/<thời điểm>/, rồi seed lại từ đầu.
# Sau khi chạy: PO-2026-00001 chờ nhận (50 bao XM-PCB40 + 10 m3 CAT-VANG), PO-2026-00002 chờ duyệt,
# SO-2026-00001 chờ giao, tồn đầu kỳ XM-PCB40 lô DK-2026 12 bao ở kệ A-01-01.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# Mật khẩu demo và JWT_SECRET trong .env (nếu có): seed cần mật khẩu admin để đăng nhập
if [ -f .env ]; then set -a; . ./.env; set +a; fi

bash scripts/stop_all.sh || true

if [ -d data ] && [ -n "$(ls -A data 2>/dev/null)" ]; then
  dest="data-backup/$(date +%Y%m%d-%H%M%S)"
  mkdir -p data-backup
  mv data "$dest"
  echo "Đã cất dữ liệu cũ vào $dest"
fi
mkdir -p data

bash scripts/start_all.sh

# Chờ gateway và các dịch vụ trả lời (tối đa 30 giây)
for _ in $(seq 1 30); do
  if curl -s -m 2 http://127.0.0.1:9100/api/health | grep -q '"reporting":"UP"'; then break; fi
  sleep 1
done
curl -s http://127.0.0.1:9100/api/health; echo

.venv/bin/python scripts/seed.py
echo
echo "Sẵn sàng demo: http://127.0.0.1:9100"

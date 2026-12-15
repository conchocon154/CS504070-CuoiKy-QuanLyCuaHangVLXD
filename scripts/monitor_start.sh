#!/usr/bin/env bash
# Chạy Prometheus (127.0.0.1:9090) và Grafana (127.0.0.1:3000) thẳng trên máy, không cần Docker.
# Cài một lần: brew install prometheus grafana. Chỉ nghe ở 127.0.0.1, không mở ra Internet.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
if [ -f .env ]; then set -a; . ./.env; set +a; fi
mkdir -p run/prometheus run/grafana/data run/grafana/logs run/grafana/plugins logs

if [ -f run/prometheus.pid ] && kill -0 "$(cat run/prometheus.pid)" 2>/dev/null; then
  echo "[prometheus] đang chạy (pid $(cat run/prometheus.pid))"
else
  nohup prometheus --config.file="$ROOT/monitoring/local/prometheus.yml" \
    --storage.tsdb.path="$ROOT/run/prometheus" --storage.tsdb.retention.time=7d \
    --web.listen-address=127.0.0.1:9090 > logs/prometheus.log 2>&1 &
  echo $! > run/prometheus.pid
  echo "[prometheus] http://127.0.0.1:9090"
fi

if ! command -v grafana >/dev/null 2>&1; then
  echo "[grafana] chưa cài (brew install grafana), bỏ qua; Prometheus vẫn chạy ở http://127.0.0.1:9090"
elif [ -f run/grafana.pid ] && kill -0 "$(cat run/grafana.pid)" 2>/dev/null; then
  echo "[grafana] đang chạy (pid $(cat run/grafana.pid))"
else
  cat > run/grafana/grafana.ini <<INI
[paths]
data = $ROOT/run/grafana/data
logs = $ROOT/run/grafana/logs
plugins = $ROOT/run/grafana/plugins
provisioning = $ROOT/monitoring/local/grafana/provisioning
[server]
http_addr = 127.0.0.1
http_port = 3000
[security]
admin_user = admin
admin_password = ${GRAFANA_ADMIN_PASSWORD:-admin123}
[auth.anonymous]
enabled = false
[analytics]
reporting_enabled = false
check_for_updates = false
check_for_plugin_updates = false
[news]
news_feed_enabled = false
INI
  export KHOVT_DASHBOARDS="$ROOT/monitoring/grafana/dashboards"
  nohup grafana server --homepath "$(brew --prefix)/opt/grafana/share/grafana" \
    --config "$ROOT/run/grafana/grafana.ini" > logs/grafana.log 2>&1 &
  echo $! > run/grafana.pid
  echo "[grafana] http://127.0.0.1:3000 (tài khoản admin, mật khẩu GRAFANA_ADMIN_PASSWORD trong .env)"
fi

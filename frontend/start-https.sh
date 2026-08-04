#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

CERT_DIR="$SCRIPT_DIR/certs"
SSL_KEY="$CERT_DIR/localhost.key"
SSL_CERT="$CERT_DIR/localhost.crt"
DEV_HOST="${FRONTEND_HOST:-0.0.0.0}"
DEV_PORT="${FRONTEND_PORT:-8001}"

export VITE_DEV_HTTPS=true
export VITE_DEV_SSL_KEY="$SSL_KEY"
export VITE_DEV_SSL_CERT="$SSL_CERT"

echo "已加载 HTTPS 证书: $SSL_CERT"
echo "正在启动 Open QA 前端: https://${DEV_HOST}:${DEV_PORT}"
echo "首次访问时，浏览器会提示信任自签名证书。"

exec npm run dev -- --host "$DEV_HOST" --port "$DEV_PORT"

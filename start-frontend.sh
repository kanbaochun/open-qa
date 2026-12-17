#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FRONTEND_DIR="$ROOT_DIR/frontend"
CERT_DIR="$FRONTEND_DIR/certs"
CERT_KEY="$CERT_DIR/localhost.key"
CERT_CRT="$CERT_DIR/localhost.crt"

HOST="${FRONTEND_HOST:-0.0.0.0}"
PORT="${FRONTEND_PORT:-8001}"
HTTPS="${FRONTEND_HTTPS:-false}"
API_PROXY_TARGET="${VITE_DEV_API_PROXY_TARGET:-http://localhost:${BACKEND_PORT:-8000}}"
INSTALL_DEPS="${INSTALL_FRONTEND_DEPS:-auto}"

cd "$FRONTEND_DIR"

if ! command -v npm >/dev/null 2>&1; then
    echo "未找到 npm，请先安装 Node.js/npm 后再启动前端。" >&2
    exit 1
fi

if [ "$INSTALL_DEPS" = "true" ] || { [ "$INSTALL_DEPS" = "auto" ] && [ ! -d "node_modules" ]; }; then
    echo "安装前端依赖..."
    npm install
fi

if [ "$HTTPS" = "true" ]; then
    if [ ! -f "$CERT_KEY" ] || [ ! -f "$CERT_CRT" ]; then
        echo "生成本地 HTTPS 自签名证书..."
        mkdir -p "$CERT_DIR"
        openssl req -x509 -newkey rsa:2048 -sha256 -days 3650 -nodes \
            -keyout "$CERT_KEY" \
            -out "$CERT_CRT" \
            -subj "/CN=localhost" \
            -addext "subjectAltName=DNS:localhost,IP:127.0.0.1,IP:::1" >/dev/null 2>&1
    fi

    echo "启动前端: https://localhost:$PORT"
    exec env \
        VITE_DEV_HTTPS=true \
        VITE_DEV_SSL_KEY="$CERT_KEY" \
        VITE_DEV_SSL_CERT="$CERT_CRT" \
        VITE_DEV_API_PROXY_TARGET="$API_PROXY_TARGET" \
        npm run dev -- --host "$HOST" --port "$PORT"
fi

echo "启动前端: http://localhost:$PORT"
exec env \
    VITE_DEV_HTTPS=false \
    VITE_DEV_API_PROXY_TARGET="$API_PROXY_TARGET" \
    npm run dev -- --host "$HOST" --port "$PORT"

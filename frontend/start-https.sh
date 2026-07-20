#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

CERT_DIR="$SCRIPT_DIR/certs"
SSL_KEY="$CERT_DIR/localhost.key"
SSL_CERT="$CERT_DIR/localhost.crt"
DEV_HOST="${VITE_DEV_HOST:-localhost}"

if ! command -v npm >/dev/null 2>&1; then
  echo "错误: 未找到 npm，请先安装 Node.js 18+ 和 npm。" >&2
  exit 1
fi

if [[ ! -x "$SCRIPT_DIR/node_modules/.bin/vite" ]]; then
  echo "错误: 前端依赖尚未安装，请先在 frontend 目录执行 npm install。" >&2
  exit 1
fi

if [[ ! -f "$SSL_KEY" || ! -f "$SSL_CERT" ]]; then
  if ! command -v openssl >/dev/null 2>&1; then
    echo "错误: 未找到 openssl，无法生成 HTTPS 开发证书。" >&2
    exit 1
  fi

  mkdir -p "$CERT_DIR"
  echo "首次启动，正在生成 localhost 自签名开发证书……"
  openssl req \
    -x509 \
    -newkey rsa:2048 \
    -sha256 \
    -nodes \
    -days 825 \
    -keyout "$SSL_KEY" \
    -out "$SSL_CERT" \
    -subj "/CN=localhost" \
    -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"
  chmod 600 "$SSL_KEY"
fi

export VITE_DEV_HTTPS=true
export VITE_DEV_SSL_KEY="$SSL_KEY"
export VITE_DEV_SSL_CERT="$SSL_CERT"

echo "正在启动 Open QA 前端: https://${DEV_HOST}:5173"
echo "首次访问时，浏览器会提示信任自签名证书。"

exec npm run dev -- --host "$DEV_HOST" "$@"

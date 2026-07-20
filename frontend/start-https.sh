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

if [[ ! -r "$SSL_KEY" || ! -r "$SSL_CERT" ]]; then
  echo "错误: 未找到可读取的 HTTPS 证书。" >&2
  echo "请提前将以下文件放入 $CERT_DIR：" >&2
  echo "  - localhost.crt" >&2
  echo "  - localhost.key" >&2
  exit 1
fi

export VITE_DEV_HTTPS=true
export VITE_DEV_SSL_KEY="$SSL_KEY"
export VITE_DEV_SSL_CERT="$SSL_CERT"

echo "已加载 HTTPS 证书: $SSL_CERT"
echo "正在启动 Open QA 前端: https://${DEV_HOST}:5173"
echo "首次访问时，浏览器会提示信任自签名证书。"

exec npm run dev -- --host "$DEV_HOST" "$@"

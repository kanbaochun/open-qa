#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVER_DIR="$ROOT_DIR/server"
BACKEND_DIR="$ROOT_DIR/backend"
PORT="${HINDSIGHT_PORT:-8888}"

if ! command -v uv >/dev/null 2>&1; then
    echo "未找到 uv，请先安装 uv 后再启动 Hindsight API。" >&2
    exit 1
fi

if [ ! -d "$SERVER_DIR" ]; then
    echo "Hindsight 服务目录不存在: $SERVER_DIR" >&2
    exit 1
fi

if [ ! -f "$SERVER_DIR/.env" ]; then
    echo "提示: server/.env 不存在，请先配置 Hindsight API 环境变量。"
fi

cd "$SERVER_DIR"

echo "启动 Hindsight API: http://localhost:$PORT（工作目录: $SERVER_DIR）"
exec uv run --project "$BACKEND_DIR" hindsight-api --port "$PORT"

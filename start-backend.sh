#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"

HOST="${BACKEND_HOST:-0.0.0.0}"
PORT="${BACKEND_PORT:-8000}"
RELOAD="${BACKEND_RELOAD:-true}"
RUN_MIGRATIONS="${RUN_MIGRATIONS:-false}"
SYNC_DEPS="${SYNC_BACKEND_DEPS:-auto}"

cd "$BACKEND_DIR"

if ! command -v uv >/dev/null 2>&1; then
    echo "未找到 uv，请先安装 uv 后再启动后端。" >&2
    exit 1
fi

if [ ! -f ".env" ] && [ -f ".env.example" ]; then
    echo "提示: backend/.env 不存在，可按需从 backend/.env.example 复制并配置。"
fi

if [ "$SYNC_DEPS" = "true" ] || { [ "$SYNC_DEPS" = "auto" ] && [ ! -d ".venv" ]; }; then
    echo "安装/同步后端依赖..."
    uv sync
fi

if [ "$RUN_MIGRATIONS" = "true" ]; then
    echo "执行数据库迁移..."
    uv run alembic upgrade head
fi

echo "启动后端: http://$HOST:$PORT"
if [ "$RELOAD" = "true" ]; then
    exec uv run uvicorn app.main:app --reload --host "$HOST" --port "$PORT"
fi

exec uv run uvicorn app.main:app --host "$HOST" --port "$PORT"

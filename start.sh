#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_SCRIPT="$ROOT_DIR/start-backend.sh"
FRONTEND_SCRIPT="$ROOT_DIR/start-frontend.sh"
HINDSIGHT_SCRIPT="$ROOT_DIR/start-hindsight.sh"

BACKEND_PID=""
FRONTEND_PID=""
HINDSIGHT_PID=""

cleanup() {
    echo ""
    echo "正在停止 Open QA、前端和 Hindsight API 服务..."
    if [ -n "$HINDSIGHT_PID" ]; then
        kill "$HINDSIGHT_PID" 2>/dev/null || true
        wait "$HINDSIGHT_PID" 2>/dev/null || true
    fi
    if [ -n "$BACKEND_PID" ]; then
        kill "$BACKEND_PID" 2>/dev/null || true
        wait "$BACKEND_PID" 2>/dev/null || true
    fi
    if [ -n "$FRONTEND_PID" ]; then
        kill "$FRONTEND_PID" 2>/dev/null || true
        wait "$FRONTEND_PID" 2>/dev/null || true
    fi
    echo "已停止。"
}
trap cleanup EXIT INT TERM

echo "=== Open QA 本地启动 ==="
echo "说明: 本脚本启动 Hindsight API、Open QA 后端和前端，不启动 MinIO / PostgreSQL。"
echo ""

bash "$HINDSIGHT_SCRIPT" &
HINDSIGHT_PID=$!

HINDSIGHT_BASE_URL="${HINDSIGHT_BASE_URL:-http://127.0.0.1:${HINDSIGHT_PORT:-8888}}" \
    bash "$BACKEND_SCRIPT" &
BACKEND_PID=$!

bash "$FRONTEND_SCRIPT" &
FRONTEND_PID=$!

echo ""
echo "=== 服务启动中 ==="
echo "Hindsight API: http://localhost:${HINDSIGHT_PORT:-8888}"
echo "后端: http://${BACKEND_HOST:-0.0.0.0}:${BACKEND_PORT:-8000}"
echo "API文档: http://localhost:${BACKEND_PORT:-8000}/docs"
if [ "${FRONTEND_HTTPS:-false}" = "true" ]; then
    echo "前端: https://localhost:${FRONTEND_PORT:-8001}"
else
    echo "前端: http://localhost:${FRONTEND_PORT:-8001}"
fi
echo ""
echo "按 Ctrl+C 停止全部服务"

wait

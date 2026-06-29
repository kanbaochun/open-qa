#!/usr/bin/env bash
set -e

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"
FRONTEND_CERT_DIR="$FRONTEND_DIR/certs"
FRONTEND_CERT_KEY="$FRONTEND_CERT_DIR/localhost.key"
FRONTEND_CERT_CRT="$FRONTEND_CERT_DIR/localhost.crt"

cleanup() {
    echo ""
    echo "正在停止服务..."
    kill $BACKEND_PID 2>/dev/null || true
    kill $FRONTEND_PID 2>/dev/null || true
    wait $BACKEND_PID 2>/dev/null || true
    wait $FRONTEND_PID 2>/dev/null || true
    echo "已停止所有服务。"
}
trap cleanup EXIT INT TERM

echo "=== Open QA 一键启动 ==="

# 1. PostgreSQL
echo "[1/4] 启动 PostgreSQL..."
# cd "$ROOT_DIR"
# docker compose up -d 2>/dev/null || echo "   PostgreSQL 可能已在运行"

# 2. Backend dependencies & migration
echo "[2/4] 准备后端..."
#cd "$BACKEND_DIR"
#uv sync --quiet 2>/dev/null
#uv run alembic upgrade head 2>/dev/null || echo "   数据库迁移跳过(请确认 PostgreSQL 已启动)"

# 3. Start backend
cd "$BACKEND_DIR"
echo "[3/4] 启动后端 (http://localhost:8000)..."
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 &
BACKEND_PID=$!

# 4. Start frontend
echo "[4/4] 启动前端 (https://localhost:8001)..."
cd "$FRONTEND_DIR"
if [ ! -f "$FRONTEND_CERT_KEY" ] || [ ! -f "$FRONTEND_CERT_CRT" ]; then
    echo "   生成本地 HTTPS 自签名证书..."
    mkdir -p "$FRONTEND_CERT_DIR"
    openssl req -x509 -newkey rsa:2048 -sha256 -days 3650 -nodes \
        -keyout "$FRONTEND_CERT_KEY" \
        -out "$FRONTEND_CERT_CRT" \
        -subj "/CN=localhost" \
        -addext "subjectAltName=DNS:localhost,IP:127.0.0.1,IP:::1" >/dev/null 2>&1
fi
npm install --silent 2>/dev/null
VITE_DEV_HTTPS=true VITE_DEV_SSL_KEY="$FRONTEND_CERT_KEY" VITE_DEV_SSL_CERT="$FRONTEND_CERT_CRT" npm run dev -- --host 0.0.0.0 --port 8001 &
FRONTEND_PID=$!

echo ""
echo "=== 服务已启动 ==="
echo "前端: https://localhost:8001"
echo "后端: http://localhost:8000"
echo "API文档: http://localhost:8000/docs"
echo ""
echo "按 Ctrl+C 停止所有服务"

wait

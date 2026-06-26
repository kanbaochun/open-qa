

# 后端启动命令
uv run --no-project --python "$(which python3)" uvicorn app.main:app --reload --host 0.0.0.0 --port 8000


# 前端启动命令
npm run dev -- --host 0.0.0.0 --port 8011
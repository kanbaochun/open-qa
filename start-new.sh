
# 创建网络
docker network create openqa-net

# 后端容器
docker run -itd --network openqa-net --name openqa-backend -v /tmp:/tmp -p 8000:8000 docker-image.cai-inc.com/base/tools/open-qa:backend-20260626165244394 bash

# 前端容器
docker run -itd --network openqa-net --name openqa-frontend -v /tmp:/tmp -p 8011:8011 docker-image.cai-inc.com/base/tools/open-qa:front-20260626164904188 bash

# 联通网络
# docker network connect openqa-net openqa-backend
# docker network connect openqa-net openqa-frontend

# 数据库迁移
# 方式一
cd /path/to/open-qa/backend
uv run alembic upgrade head

# 方式二
cd /path/to/open-qa/backend
alembic upgrade head


# 后端启动命令
uv run --no-project --python "$(which python3)" uvicorn app.main:app --reload --host 0.0.0.0 --port 8000


# 前端启动命令
npm run dev -- --host 0.0.0.0 --port 8011
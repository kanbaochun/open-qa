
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

# 需要注意的配置项

##  大模型配置
LLM_API_KEY: str = "sk-6c597b5ce8d6467d93f602629a0df845"
LLM_BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
LLM_MODEL: str = "qwen3.6-flash"

## 向量模型配置
EMBEDDING_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1/embeddings"
EMBEDDING_API_KEY: str = "sk-6c597b5ce8d6467d93f602629a0df845"
EMBEDDING_BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
EMBEDDING_MODEL: str = "text-embedding-v4"
EMBEDDING_DIM: int = 1024
EMBEDDING_TIMEOUT_SECONDS: float = 30.0
EMBEDDING_MAX_CHARS: int = 8000

##  数据库配置
DB_URL: str = "postgresql+asyncpg://openqa:openqa123@172.30.122.120:5432/openqa"

# MinIO 配置
MINIO_ENDPOINT: str = "172.30.122.120:9000"
MINIO_ACCESS_KEY: str = "admin"
MINIO_SECRET_KEY: str = "gm0Hp7RMfhxQKiYaiUFkNXd"
MINIO_BUCKET: str = "open-qa"
MINIO_FILE_PREFIX: str = "files"
MINIO_IMAGE_PREFIX: str = "images"
MINIO_SECURE: bool = False
MINIO_PUBLIC_BASE_URL: str = "http://172.30.122.120:9000"






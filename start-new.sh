
# 创建网络
docker network create openqa-net

# 创建卷
docker volume create openqa_pgdata
docker volume create openqa_miniodata

# 数据库容器
docker run -d \
  --name openqa-postgres \
  --network openqa-net \
  -e POSTGRES_USER=openqa \
  -e POSTGRES_PASSWORD=openqa123 \
  -e POSTGRES_DB=openqa \
  -p 5432:5432 \
  -v openqa_pgdata:/var/lib/postgresql/data \
  docker-image.cai-inc.com/base/tools/pgvector:pg17-20260626135221238

 # 存储容器
docker run -d \
  --name openqa-minio \
  --network openqa-net \
  -e MINIO_ROOT_USER=admin \
  -e MINIO_ROOT_PASSWORD=gm0Hp7RMfhxQKiYaiUFkNXd \
  -p 9000:9000 \
  -p 9001:9001 \
  -v openqa_miniodata:/data \
  docker-image.cai-inc.com/base/minio/minio:RELEASE.2025-07-23T15-54-02Z-20260626134827606 \
  server /data --console-address ":9001"

# 初始化存储
docker run --rm \
  --network openqa-net \
  --entrypoint /bin/sh \
  docker-image.cai-inc.com/base/minio/minio:RELEASE.2025-07-23T15-54-02Z-20260626134827606 \
  -c 'mc alias set local http://openqa-minio:9000 admin gm0Hp7RMfhxQKiYaiUFkNXd && mc mb --ignore-existing local/open-qa && mc anonymous set download local/open-qa'

# 后端容器
docker run -itd --network openqa-net --name openqa-backend -v /tmp:/tmp -p 8000:8000 docker-image.cai-inc.com/base/tools/open-qa:backend-20260626165244394 bash

docker run -itd --network openqa-net --name openqa-backend -v /Users/zcy/Desktop:/Users/zcy/Desktop -p 8080:8080 openqa-backend:arm64-v1.0 bash

docker run -itd --network openqa-net --name openqa-frontend -v /Users/zcy/Desktop:/Users/zcy/Desktop -p 5173:5173 openqa-frontend:arm64-v1.2 bash



# 联通网络
# docker network connect openqa-net openqa-backend
# docker network connect openqa-net openqa-frontend

# 进入容器
docker exec -it openqa-backend bash

# 数据库迁移
# 方式一
cd /path/to/open-qa/backend
uv run  --no-project --python "$(which python3)" alembic upgrade head

# 方式二（测试可行）
cd /path/to/open-qa/backend
alembic upgrade head

# 后端启动命令
uv run --no-project --python "$(which python3)" uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# 前端容器
docker run -itd --network openqa-net --name openqa-frontend -v /Users/zcy/Desktop:/Users/zcy/Desktop -p 8011:8011 docker-image.cai-inc.com/base/tools/open-qa:front-20260626164904188 bash

# 进入容器
docker exec -it openqa-frontend bash

# 前端启动命令
npm run dev -- --host 0.0.0.0 --port 5173


# 检查问题curl
curl -i -X POST 'http://10.200.3.128:8080/api/auth/login' \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"zcy123456"}'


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
MINIO_ENDPOINT: str = "openqa-minio:9000"
MINIO_ACCESS_KEY: str = "admin"
MINIO_SECRET_KEY: str = "gm0Hp7RMfhxQKiYaiUFkNXd"
MINIO_BUCKET: str = "open-qa"
MINIO_FILE_PREFIX: str = "files"
MINIO_IMAGE_PREFIX: str = "images"
MINIO_SECURE: bool = False
# 公网访问
MINIO_PUBLIC_BASE_URL: str = "http://你的机器IP:9000"


# 镜像打包要注意保留双平台镜像
docker pull --platform linux/amd64 镜像名:tag
docker tag 镜像名:tag 镜像名:tag-amd64
docker save 镜像名:tag-amd64 -o image-amd64.tar

docker pull --platform linux/arm64 镜像名:tag
docker tag 镜像名:tag 镜像名:tag-arm64
docker save 镜像名:tag-arm64 -o image-arm64.tar









# ----------------------
# 创建新后端容器
docker run -itd --network openqa-net --name openqa-backend2 -v /data:/data -p 10680:10680 openqa-backend:arm64-v1.0 bash

# 进入容器
docker exec -it openqa-backend bash

# 后端启动命令
uv run --no-project --python "$(which python3)" uvicorn app.main:app --reload --host 0.0.0.0 --port 10680


# ----------------------
# 创建新前端容器
docker run -itd --network openqa-net --name openqa-frontend2 -v /data:/data -p 10688:5173 openqa-frontend:arm64-v1.3 bash

# 进入容器
docker exec -it openqa-frontend bash

# 前端启动命令
npm run dev -- --host 0.0.0.0 --port 5173

# 配置项
MINIO_ENDPOINT: str = "openqa-minio:10601"

#
MINIO_PUBLIC_BASE_URL: str = "http://172.20.3.92:10601"


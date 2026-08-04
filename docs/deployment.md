# Open QA 新环境部署指南

本文档用于在一台新机器上部署 Open QA。默认推荐部署形态：

- PostgreSQL + pgvector：存储业务数据和向量字段。
- MinIO：存储上传原文件和解析图片。
- FastAPI 后端：提供 `/api` 接口和 SSE 流式接口。
- Vue 前端：构建为静态文件，由 Nginx 托管。
- Nginx：同域托管前端，并把 `/api` 反向代理到后端。

## 1. 环境准备

### 1.1 基础依赖

新机器需要安装：

```bash
python3 --version
uv --version
node --version
npm --version
docker --version
```

建议版本：

- Python：项目 `backend/pyproject.toml` 当前约束为 `>=3.12.12, <=3.12.13`
- Node.js：18+
- uv：用于后端依赖安装和启动
- Docker：用于 PostgreSQL/MinIO
- Nginx：用于线上静态文件和 `/api` 代理

Office 文档统一 PDF 解析依赖 LibreOffice。默认情况下，`.doc`、`.docx`、`.docm`、
`.ppt`、`.pptx` 和 `.pptm` 会先通过 `soffice` 转为 PDF，再进入 PDF 解析流程；
`.odt` 和 `.rtf` 当前不支持。

## 2. 启动基础服务

### 2.1 使用 docker compose

仓库根目录已有 `docker-compose.yml`，包含 PostgreSQL、MinIO 和 MinIO 初始化。

```bash
cd /path/to/open-qa
docker compose up -d
```

确认服务：

```bash
docker ps
curl http://127.0.0.1:9000/minio/health/live
```

### 2.2 使用 docker run

如果部署环境不用 compose，可用下面命令。

```bash
docker network create openqa-net
docker volume create openqa_pgdata
docker volume create openqa_miniodata
```

PostgreSQL：

```bash
docker run -d \
  --name openqa-postgres \
  --network openqa-net \
  -e POSTGRES_USER=openqa \
  -e POSTGRES_PASSWORD=openqa123 \
  -e POSTGRES_DB=openqa \
  -p 5432:5432 \
  -v openqa_pgdata:/var/lib/postgresql/data \
  docker-image.cai-inc.com/base/tools/pgvector:pg17-20260626135221238
```

MinIO：

```bash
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
```

初始化 bucket：

```bash
docker run --rm \
  --network openqa-net \
  --entrypoint /bin/sh \
  docker-image.cai-inc.com/base/minio/minio:RELEASE.2025-07-23T15-54-02Z-20260626134827606 \
  -c 'mc alias set local http://openqa-minio:9000 admin gm0Hp7RMfhxQKiYaiUFkNXd && mc mb --ignore-existing local/open-qa && mc anonymous set download local/open-qa'
```

ARM64 机器如果镜像支持 ARM64，可在 `docker run` 中增加：

```bash
--platform linux/arm64
```

如果报 `no matching manifest for linux/arm64`，说明该镜像没有 ARM64 manifest，需要换 ARM64 镜像或使用 amd64 模拟运行。

## 3. 后端配置

如启用 Hindsight 长期记忆，请同时完成 [Hindsight 长期记忆接入](./hindsight-memory-integration.md) 中的配置。生产环境必须替换 `HINDSIGHT_BANK_SECRET`；数据库迁移会创建异步 Retain 所需的 Outbox 表。

### 3.1 创建环境变量

```bash
cd /path/to/open-qa/backend
cp .env.example .env
```

重点修改：

```env
DB_URL=postgresql+asyncpg://openqa:openqa123@127.0.0.1:5432/openqa

LLM_API_KEY=你的LLM Key
LLM_BASE_URL=http://llm.a800.prod-ai.cai-inc.com/v1
LLM_MODEL=Qwen3.6-27B

EMBEDDING_API_KEY=
EMBEDDING_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
EMBEDDING_MODEL=text-embedding-v4
EMBEDDING_DIM=1024

MINIO_ENDPOINT=127.0.0.1:9000
MINIO_ACCESS_KEY=admin
MINIO_SECRET_KEY=gm0Hp7RMfhxQKiYaiUFkNXd
MINIO_BUCKET=open-qa
MINIO_FILE_PREFIX=files
MINIO_IMAGE_PREFIX=images
MINIO_SECURE=false
MINIO_PUBLIC_BASE_URL=http://你的域名或IP:9000

SOFFICE_BINARY=
OFFICE_PREVIEW_LIBRARY_PATH=

DOCUMENT_PARSE_ENGINE=readable_pdf
DOCUMENT_OFFICE_PARSE_MODE=pdf
DOCUMENT_READABLE_PDF_FALLBACK=mineru_vlm
DOCUMENT_VLM_PROTOCOL=generic_json
DOCUMENT_VLM_MODEL=qwen3.6-flash
DOCUMENT_PARSE_MARKITDOWN_ENABLE_PLUGINS=true
DOCUMENT_PARSE_MARKITDOWN_ENABLE_THINKING=false
```

说明：

- `DB_URL`：后端连接 PostgreSQL 的地址。
- `EMBEDDING_API_KEY`：Embedding 独立 Key，留空时复用 `LLM_API_KEY`。
- `EMBEDDING_BASE_URL`：OpenAI-compatible embedding 服务地址，留空时复用 `LLM_BASE_URL`。
- `EMBEDDING_MODEL`：Embedding 模型名，当前默认 `text-embedding-v4`。
- `EMBEDDING_DIM`：向量维度，必须与数据库 `Vector(...)` 维度一致，当前默认 1024。
- `MINIO_ENDPOINT`：后端访问 MinIO 的内网地址，不要带 `http://`。
- `MINIO_PUBLIC_BASE_URL`：前端或 Markdown 图片最终访问 MinIO 的地址，需要浏览器可访问。
- `SOFFICE_BINARY`：Office 转 PDF 使用的 `soffice` 路径。留空时自动查找 `soffice`/`libreoffice`；ARM 环境需安装对应架构的 LibreOffice。
- `OFFICE_PREVIEW_LIBRARY_PATH`：LibreOffice 依赖库路径，多个路径用系统路径分隔符连接；通常留空，仅在运行时报动态库缺失时配置。
- `DOCUMENT_PARSE_ENGINE=readable_pdf`：PDF 默认本地提取可靠文本层；扫描 PDF 自动转入 `mineru_vlm`。
- `DOCUMENT_OFFICE_PARSE_MODE=pdf`：六类 Word/PowerPoint 文件先转 PDF，再使用 `DOCUMENT_PARSE_ENGINE` 指定的 PDF 解析器。改为 `legacy` 可立即恢复原有独立格式解析分支。
- `DOCUMENT_READABLE_PDF_FALLBACK=mineru_vlm`：只有文本层不可读时才触发 VLM。
- `DOCUMENT_VLM_PROTOCOL=generic_json`、`DOCUMENT_VLM_MODEL=qwen3.6-flash`：扫描 PDF 使用通用多模态 JSON 协议和 qwen3.6-flash。
- 如需恢复原解析方式，可设置 `DOCUMENT_PARSE_ENGINE=markitdown`。
- `.doc/.docx/.docm/.ppt/.pptx/.pptm` 的统一 PDF 路由只影响解析入库；数据库仍保存原文件，切换为 `legacy` 不需要迁移或重新上传。
- `.ofd` 文件会先通过 `easyofd` 转成 PDF，再进入 MarkItDown 的 PDF 解析、切片和入库流程。
- 扫描 PDF 会渲染页面并交给 qwen3.6-flash 识别；可读 PDF 不调用模型。

### 3.2 安装依赖

推荐使用项目虚拟环境：

```bash
cd /path/to/open-qa/backend
uv sync
```

如果服务器要求使用系统 Python，不创建项目 `.venv`：

```bash
cd /path/to/open-qa/backend
uv pip install --system -e .
```

### 3.3 数据库迁移

```bash
cd /path/to/open-qa/backend
uv run alembic upgrade head
```

如果使用系统 Python 环境：

```bash
cd /path/to/open-qa/backend
alembic upgrade head
```

### 3.4 启动后端

开发或简单部署：

```bash
cd /path/to/open-qa/backend
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

系统 Python 环境：

```bash
cd /path/to/open-qa/backend
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

建议生产使用 systemd 托管。示例：

```ini
[Unit]
Description=Open QA Backend
After=network.target

[Service]
WorkingDirectory=/path/to/open-qa/backend
EnvironmentFile=/path/to/open-qa/backend/.env
ExecStart=/path/to/open-qa/backend/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

> 当前文档解析队列是进程内队列，生产环境建议先使用单实例/单 worker 部署。多实例部署需要改成 Redis/Celery 或数据库任务队列，避免重复解析。

## 4. 前端配置

### 4.1 创建环境变量

```bash
cd /path/to/open-qa/frontend
cp .env.example .env.production
```

推荐同域部署：

```env
VITE_API_BASE_URL=/api
VITE_DEV_API_PROXY_TARGET=http://127.0.0.1:8000
```

如果前端必须直连后端 IP：

```env
VITE_API_BASE_URL=http://后端IP:8000/api
VITE_DEV_API_PROXY_TARGET=http://后端IP:8000
```

说明：

- `VITE_API_BASE_URL`：前端所有后端请求的统一配置项，构建时写入产物。
- `VITE_DEV_API_PROXY_TARGET`：只影响 `npm run dev` 的 Vite 代理，不影响生产构建。
- 修改 `.env.production` 后必须重新 `npm run build`。

### 4.2 安装依赖和构建

```bash
cd /path/to/open-qa/frontend
npm install
npm run build
```

构建产物位于：

```text
frontend/dist
```

如果部署机器上出现 `vite: not found`：

```bash
cd /path/to/open-qa/frontend
npm install
```

如果出现 `vite: Permission denied`：

```bash
chmod +x node_modules/.bin/vite
```

更稳妥的方式是在目标机器重新安装依赖：

```bash
rm -rf node_modules
npm install
```

## 5. Nginx 配置

推荐前后端同域部署，避免 CORS 问题。示例：

```nginx
server {
    listen 80;
    server_name your-domain.com;

    root /path/to/open-qa/frontend/dist;
    index index.html;

    location / {
        try_files $uri $uri/ /index.html;
    }

    location /api/ {
        proxy_pass http://127.0.0.1:8000/api/;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        proxy_buffering off;
        proxy_read_timeout 3600s;
        proxy_send_timeout 3600s;
    }
}
```

检查并重载：

```bash
nginx -t
nginx -s reload
```

如果前端直连后端不同域名或不同端口，需要后端 CORS 放行线上前端地址。当前 `backend/app/main.py` 中 CORS 默认只允许：

```python
allow_origins=["http://localhost:5173"]
```

线上建议仍用 Nginx 同域代理 `/api`，避免改 CORS。

## 6. 验证

### 6.1 后端健康检查

```bash
curl http://127.0.0.1:8000/api/health
```

预期：

```json
{"status":"ok"}
```

### 6.2 MinIO 检查

```bash
curl http://127.0.0.1:9000/minio/health/live
```

### 6.3 前端检查

浏览器访问：

```text
http://your-domain.com
```

登录默认账号目前在代码中：

```text
admin / zcy123456
public / public123456
```

### 6.4 功能回归

建议按顺序检查：

1. 登录后台。
2. 创建知识库。
3. 上传 Markdown/TXT/PDF 文件。
4. 点击解析，观察状态从 `uploaded` 变为 `parsing`、`chunking`、`completed`。
5. 打开切片抽屉，确认有切片内容。
6. 在对话页选择知识库提问。
7. 检查 MinIO bucket `open-qa` 下是否生成原文件和图片对象。

## 7. 常见问题

### 7.1 前端请求仍然打到旧后端

检查：

```bash
cat frontend/.env.production
```

确认：

```env
VITE_API_BASE_URL=/api
```

或：

```env
VITE_API_BASE_URL=http://后端IP:8000/api
```

修改后重新构建：

```bash
cd frontend
npm run build
```

### 7.2 页面能打开但接口 404

通常是 Nginx `/api/` 代理没配好。确认：

```bash
curl http://your-domain.com/api/health
```

如果后端直接可访问但域名 `/api/health` 不可访问，检查 Nginx `location /api/`。

### 7.3 SSE 流式接口中断

Nginx 需要关闭代理缓冲，并拉长超时：

```nginx
proxy_buffering off;
proxy_read_timeout 3600s;
proxy_send_timeout 3600s;
```

### 7.4 MinIO 图片在前端打不开

检查：

- `MINIO_PUBLIC_BASE_URL` 是否是浏览器可访问地址。
- bucket `open-qa` 是否设置匿名下载。
- Nginx/防火墙是否放行 MinIO 端口，或是否提供了 MinIO 代理地址。

### 7.5 MarkItDown 解析 PDF 缺少图片 OCR

MarkItDown 的 PDF converter 主要抽文本和表格，不会自动把 PDF 内嵌图片逐页送给多模态模型。若流程图/截图文字必须保留：

- 增加 PDF 页面渲染 + 多模态 OCR 的补充链路。
- 或在文档源侧提供可抽取文本的 PDF/Word/Markdown 版本。

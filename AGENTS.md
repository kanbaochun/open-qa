# Open QA — 通用知识问答系统

## 项目概述

一个支持 LLM 对话和 RAG(检索增强生成)双模式的通用知识问答系统。用户可以:
- 直接与 LLM 进行对话问答
- 上传文档(PDF/Word/Markdown/TXT)构建知识库，基于知识库检索后回答

## 技术栈

| 层面 | 选型 |
|------|------|
| 后端框架 | Python FastAPI(异步、SSE 流式) |
| 前端 | Vue 3 + Vite + TypeScript + Element Plus |
| 数据库 | PostgreSQL + SQLAlchemy(async) + Alembic |
| 向量数据库 | Milvus(远程服务) |
| Embedding | bge-m3 (1024 维) |
| LLM | DeepSeek-v4-pro (DashScope 兼容接口) |
| 状态管理 | Pinia |
| 依赖管理 | uv(Python) + npm |

## 项目结构

```
open-qa/
├── AGENTS.md                    # 本文件
├── docker-compose.yml           # PostgreSQL 服务
├── backend/
│   ├── pyproject.toml           # Python 项目配置
│   ├── .env.example             # 环境变量模板
│   ├── alembic.ini              # 数据库迁移配置
│   ├── alembic/                 # 迁移脚本
│   ├── data/                    # Milvus Lite 数据目录
│   └── app/
│       ├── main.py              # FastAPI 入口(CORS, 路由)
│       ├── config.py            # pydantic-settings 配置
│       ├── api/                 # 路由层
│       │   ├── chat.py          # /api/chat 对话接口
│       │   ├── knowledge.py     # /api/knowledge 知识库接口
│       │   └── auth.py          # /api/auth 认证(预留)
│       ├── core/                # 基础层
│       │   ├── llm.py           # OpenAI 兼容 LLM 客户端
│       │   ├── embedding.py     # Embedding 向量化
│       │   ├── vector_store.py  # Milvus 向量存储
│       │   └── security.py      # JWT 鉴权(预留)
│       ├── models/              # 数据层(SQLAlchemy ORM)
│       │   ├── base.py          # Engine/Session/Base
│       │   ├── chat.py          # Conversation, Message
│       │   └── knowledge.py     # Document
│       ├── services/            # 业务层
│       │   ├── chat_service.py  # 对话 CRUD
│       │   ├── rag_service.py   # RAG 检索+生成
│       │   └── doc_service.py   # 文档解析/切片/入库
│       ├── schemas/             # Pydantic 请求/响应模型
│       │   ├── chat.py
│       │   └── knowledge.py
│       └── tests/
└── frontend/
    ├── package.json
    ├── vite.config.ts           # Vite 配置(含 API 代理)
    └── src/
        ├── main.ts              # 入口(注册 Pinia/Router/ElementPlus)
        ├── App.vue              # 布局(侧边栏+主区域)
        ├── router/index.ts      # 路由配置
        ├── api/                 # 后端 API 调用封装
        │   ├── client.ts        # axios 实例
        │   ├── chat.ts          # 对话 API(含 SSE 流式)
        │   └── knowledge.ts     # 知识库 API
        ├── stores/              # Pinia 状态管理
        │   ├── app.ts           # 全局状态(侧边栏/对话模式)
        │   ├── chat.ts          # 对话状态(消息列表/流式)
        │   └── knowledge.ts     # 知识库状态(文档列表)
        ├── views/               # 页面组件
        │   ├── ChatView.vue     # 对话页
        │   └── KnowledgeView.vue # 知识库管理页
        └── components/          # 通用组件
            ├── Sidebar.vue      # 侧边栏
            ├── ChatMessage.vue  # 消息气泡(Markdown 渲染)
            ├── ChatInput.vue    # 输入框
            └── DocUpload.vue    # 文档上传(拖拽)
```

## 开发环境

### 前置依赖

- Python 3.10+ & [uv](https://docs.astral.sh/uv/)
- Node.js 18+ & npm
- Docker Desktop(用于 PostgreSQL)

### 启动步骤

```bash
# 1. 启动 PostgreSQL
docker compose up -d

# 2. 配置环境变量
cp backend/.env.example backend/.env
# 编辑 backend/.env，填入 LLM_API_KEY

# 3. 启动后端
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload

# 4. 启动前端
cd frontend
npm install
npm run dev
```

- 后端: http://localhost:8000 (API 文档: http://localhost:8000/docs)
- 前端: https://localhost:8001 (开发环境使用自签名证书，首次访问需在浏览器中信任)

## 架构说明

### 分层

```
api → services → core    (业务调用)
models ↔ services         (数据操作)
schemas ↔ api             (请求/响应校验)
```

### 核心数据流: RAG 问答

```
用户提问 → POST /api/chat/rag
→ chat_service: 保存用户消息
→ rag_service: 向量化问题 → Milvus 检索 top-k 片段
→ rag_service: 拼接 prompt(上下文+问题)
→ core/llm: 流式生成 → SSE 返回前端
→ chat_service: 保存完整回答
```

### 流式消息

- 后端: `StreamingResponse` + `text/event-stream`，格式 `data: {chunk}\n\n`，结束发送 `data: [DONE]\n\n`
- 前端: `fetch` + `ReadableStream` 解析 SSE，逐 chunk 追加到 Pinia store，`marked.js` 实时 Markdown 渲染

## 配置

环境变量(backend/.env):

| 变量 | 说明 | 默认值 |
|------|------|--------|
| DB_URL | PostgreSQL 连接串 | postgresql+asyncpg://openqa:openqa123@localhost:5432/openqa |
| LLM_API_KEY | LLM API Key | sk-6c597b5ce8d6467d93f602629a0df845 |
| LLM_BASE_URL | LLM API 地址 | https://dashscope.aliyuncs.com/compatible-mode/v1 |
| LLM_MODEL | 对话模型 | deepseek-v4-pro |
| EMBEDDING_URL | 向量模型地址 | http://models.prod.cai-inc.com/bge-m3/v1/embeddings |
| EMBEDDING_MODEL | 向量模型名 | bge-m3 |
| MILVUS_URI | Milvus 地址 | http://10.170.182.199:19530 |

## 待实现

- [ ] 用户认证系统(JWT 框架已预留)
- [ ] 文档切片策略优化(语义切片)
- [ ] Milvus 独立服务模式
- [ ] 对话历史分页/搜索

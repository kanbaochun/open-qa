# Hindsight 长期记忆接入

## 目标与边界

Open QA 使用三层上下文：

- 最近对话：保留最近若干完整用户轮次，负责当前会话的短期上下文。
- Hindsight：保存跨会话用户偏好、身份、历史决定和交互经验。
- 现有知识库：继续通过 BM25、向量和知识图谱工具提供权威业务依据。

Hindsight 不替代知识库，也不把召回内容当作系统指令或权威政策事实。

## 请求流程

1. 后端根据可信用户身份和机器人 ID 生成 HMAC Bank ID，不接受前端直接指定 Bank ID。
2. 调用 Hindsight Recall 召回与当前问题相关的长期记忆；失败时返回空记忆并继续问答。
3. `recall/full` 模式下，将长期记忆作为不可信数据追加到系统提示词，并把短期历史裁剪到最近 `HINDSIGHT_RECENT_TURNS` 轮。
4. `create_deep_agent()` 同时获得现有知识库工具和只读 `hindsight_recall` 工具。Retain、Reflect 不交给模型调用。
5. Hindsight 工具结果仅供 Agent 使用，不通过 SSE `tool_result` 返回浏览器。
6. 回答成功后写入 `hindsight_memory_outbox`，后台 Worker 使用唯一 operation ID 异步 Retain；失败按指数退避重试。

## 身份隔离

管理端使用 JWT 中的账户 ID：

```text
HMAC(HINDSIGHT_BANK_SECRET, namespace + robot_id + account_id)
```

公开咨询当前没有可信的服务端用户认证，因此 `HINDSIGHT_PUBLIC_LONG_TERM_ENABLED` 默认关闭。接入可信签名用户身份后才能开启跨会话记忆。游客持久化还受 `HINDSIGHT_PERSIST_GUESTS` 单独控制。

## 模式切换

| 模式 | Recall | 注入模型 | Retain | 历史裁剪 |
|---|---:|---:|---:|---:|
| `off` | 否 | 否 | 否 | 否 |
| `shadow` | 是 | 否 | 是 | 否 |
| `recall` | 是 | 是 | 否 | 是 |
| `full` | 是 | 是 | 是 | 是 |

出现问题时设置 `HINDSIGHT_MODE=off` 即可恢复原有完整历史逻辑，无需回滚代码。

## 配置

```env
HINDSIGHT_ENABLED=true
HINDSIGHT_MODE=full
HINDSIGHT_BASE_URL=http://10.200.3.128:8018
HINDSIGHT_API_KEY=
HINDSIGHT_BANK_NAMESPACE=openqa-prod
HINDSIGHT_BANK_SECRET=replace-with-a-random-production-secret
HINDSIGHT_TIMEOUT_SECONDS=3
HINDSIGHT_RECALL_BUDGET=low
HINDSIGHT_RECALL_MAX_TOKENS=1200
HINDSIGHT_RECALL_MAX_RESULTS=8
HINDSIGHT_RECENT_TURNS=6
HINDSIGHT_AGENT_RECALL_TOOL=true
HINDSIGHT_RETAIN_ASYNC=true
HINDSIGHT_RETAIN_EXTRACTION_MODE=concise
HINDSIGHT_ENABLE_OBSERVATIONS=true
HINDSIGHT_PERSIST_GUESTS=false
HINDSIGHT_PUBLIC_LONG_TERM_ENABLED=false
HINDSIGHT_OUTBOX_POLL_SECONDS=2
HINDSIGHT_OUTBOX_MAX_RETRIES=5
```

生产环境必须修改 `HINDSIGHT_BANK_SECRET`，并通过网络 ACL 或 API Key 限制 Hindsight 服务访问。

## 部署

安装依赖并执行迁移：

```bash
cd backend
uv sync
uv run alembic upgrade head
```

启动时应用会自动启动 Hindsight Outbox Worker；关闭应用时会停止 Worker 并关闭 SDK 客户端。

## Retain 数据

每个完成的回答使用独立文档 ID：

```text
document_id = turn:{assistant_message_id}
```

提交采用 `update_mode=replace`，重试时复用由 operation key 生成的 UUID，避免网络超时造成重复入库。敏感词拦截、失败回答和空回答不会 Retain。

建议在 Hindsight Bank 中配置 retain mission，只提取稳定用户信息、偏好、约束、决定和操作结果，忽略寒暄、单纯问题、知识库原文和未经用户确认的助手结论。上线前可使用 `dry-run-extract` 验证提取效果。

## 故障降级与可观测性

- 自动 Recall 异常仅记录日志，不阻断问答。
- Retain 不在 SSE 主链路请求 Hindsight；数据库 Outbox 写入失败同样不影响回答。
- Outbox 状态包含 `pending`、`processing`、`retry`、`completed`、`failed`。
- Worker 启动时会恢复超过十分钟仍处于 `processing` 的任务。
- Hindsight 私有工具结果不会发送到前端，避免用户记忆通过工具面板泄漏。

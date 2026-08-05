结论：按当前 Alembic 迁移头 `e4a7c1b9d2f6`，Hindsight 在每个目标 PostgreSQL schema 中建立：

- 21 张 Hindsight 自有基础表
- 1 张 Alembic 管理表 `alembic_version`
- 1 个物化视图 `memory_units_bm25`
- 不包括 pgvector、VectorChord 等扩展可能建立的内部对象

仓库用测试将迁移后的真实表集合与 [`BACKUP_TABLES`](/Users/zcy/code/2026/hindsight/hindsight-api-slim/hindsight_api/admin/cli.py:50) 比对，因此表清单可信度较高。`bank_stats_cache` 是测试中明确排除备份、但实际存在的派生缓存表。[验证逻辑](/Users/zcy/code/2026/hindsight/hindsight-api-slim/tests/test_admin_backup_restore.py:68)

## 一、记忆核心表

### 1. `banks`：记忆库

| 字段 | 含义 |
|---|---|
| `bank_id TEXT` PK | 用户可见的记忆库 ID |
| `internal_id UUID` UNIQUE | 内部稳定 ID，主要用于生成数据库索引名 |
| `name TEXT` | 可选显示名称 |
| `disposition JSONB` | 性格倾向：`skepticism`、`literalism`、`empathy` |
| `mission TEXT` | 记忆库的任务、背景或角色说明，取代旧 `background` |
| `config JSONB` | 该 bank 的配置覆盖项，如 LLM、检索、保留策略 |
| `last_consolidated_at TIMESTAMPTZ` | 最近一次知识整合时间 |
| `mission_changed_at TIMESTAMPTZ` | mission 最近变更时间 |
| `created_at`, `updated_at TIMESTAMPTZ` | 创建、更新时间 |

它是配置与生命周期根节点，但并不是所有包含 `bank_id` 的表都有物理外键指向它。

### 2. `documents`：原始输入文档

| 字段 | 含义 |
|---|---|
| `id TEXT` + `bank_id TEXT` PK | 文档 ID，在 bank 内唯一 |
| `original_text TEXT` | 原始完整文本 |
| `content_hash TEXT` | 内容哈希，用于变更判断 |
| `retain_params JSONB` | retain 时使用的参数快照 |
| `tags VARCHAR[]` | 文档标签 |
| `file_storage_key TEXT` | 对应上传文件的存储键；没有物理 FK |
| `file_original_name TEXT` | 原始文件名 |
| `file_content_type TEXT` | MIME 类型 |
| `created_at`, `updated_at` | 创建、更新时间 |

旧的 `metadata` 字段已经删除。

### 3. `chunks`：文档分块

| 字段 | 含义 |
|---|---|
| `chunk_id TEXT` PK | 分块 ID |
| `document_id TEXT`, `bank_id TEXT` | 所属文档 |
| `chunk_index INTEGER` | 文档内顺序 |
| `chunk_text TEXT` | 分块文本 |
| `content_hash TEXT` | 分块内容哈希，用于 delta retain |
| `created_at TIMESTAMPTZ` | 创建时间 |

`(document_id, bank_id)` → `documents(id, bank_id)`，删除文档时级联删除。

### 4. `memory_units`：在线记忆事实

这是检索、图关系和知识整合的中心表。

| 字段 | 含义 |
|---|---|
| `id UUID` PK | 记忆单元 ID |
| `bank_id TEXT` | 所属 bank，逻辑关联，无 banks FK |
| `document_id TEXT` | 来源文档 |
| `chunk_id TEXT` | 来源分块 |
| `text TEXT` | 提取后的事实文本 |
| `context TEXT` | 辅助上下文 |
| `embedding vector(N)` | 向量；默认 384 维，启动时可按 embedding 模型调整 |
| `search_vector` | 全文/BM25 检索字段，类型依 text-search 后端而异 |
| `text_signals TEXT` | 实体名等反规范化检索信号 |
| `event_date TIMESTAMPTZ` | 旧版兼容/回退事件时间，目前可空 |
| `occurred_start`, `occurred_end` | 事实实际发生的时间范围 |
| `mentioned_at` | 事实被提及的时间 |
| `fact_type TEXT` | `world`、`experience` 或 `observation` |
| `metadata JSONB` | 用户自定义元数据 |
| `tags VARCHAR[]` | 标签 |
| `observation_scopes JSONB` | observation 的标签组合/可见范围 |
| `proof_count INTEGER` | 支撑 observation 的事实数量 |
| `source_memory_ids UUID[]` | 被整合进 observation 的来源事实 ID；数组，不是 FK |
| `consolidated_at` | 事实完成整合的时间 |
| `consolidation_failed_at` | 整合永久失败的时间 |
| `edited_at` | 最近一次用户手工编辑时间 |
| `created_at`, `updated_at` | 创建、更新时间 |

关系：

- `(document_id, bank_id)` → `documents`，`ON DELETE CASCADE`
- `chunk_id` → `chunks.chunk_id`，`ON DELETE CASCADE`
- 删除本行会级联清理实体关联和图边

最初建表定义可见于[初始迁移](/Users/zcy/code/2026/hindsight/hindsight-api-slim/hindsight_api/alembic/versions/5a366d414dce_initial_schema.py:265)。

### 5. `invalidated_memory_units`：已失效记忆归档

它与当前 `memory_units` 大致同构，但：

- 不包含 `embedding`
- 不包含 `search_vector`
- 包含其余事实字段，包括 `edited_at`、时间、标签、来源、整合状态等
- 额外包含：

| 字段 | 含义 |
|---|---|
| `invalidation_reason TEXT` | 失效原因 |
| `invalidated_at TIMESTAMPTZ` | 移入归档的时间 |
| `entity_ids UUID[]` | 当时的实体关联快照，便于恢复 |
| `causal_links JSONB` | 因果关系快照，便于恢复 |

它仍通过 `(document_id, bank_id)` 关联 `documents` 并级联删除。该设计把无效事实直接移出在线检索表，避免每次查询都增加状态过滤。[迁移说明](/Users/zcy/code/2026/hindsight/hindsight-api-slim/hindsight_api/alembic/versions/c9a1b2d3e4f5_add_invalidated_memory_units.py:54)

## 二、实体与记忆图

### 6. `entities`

| 字段 | 含义 |
|---|---|
| `id UUID` PK | 实体 ID |
| `canonical_name TEXT` | 规范化名称 |
| `bank_id TEXT` | 所属 bank |
| `metadata JSONB` | 实体附加信息 |
| `first_seen`, `last_seen` | 首次、最近出现时间 |
| `mention_count INTEGER` | 被提及次数 |

`(bank_id, lower(canonical_name))` 唯一，实现 bank 内大小写不敏感实体归一化。

### 7. `unit_entities`

记忆和实体的多对多中间表：

| 字段 | 含义 |
|---|---|
| `unit_id UUID` PK/FK | `memory_units.id` |
| `entity_id UUID` PK/FK | `entities.id` |

两端都是 `ON DELETE CASCADE`。

### 8. `entity_cooccurrences`

实体共同出现的物化统计：

| 字段 | 含义 |
|---|---|
| `entity_id_1`, `entity_id_2 UUID` PK/FK | 一对实体 |
| `cooccurrence_count INTEGER` | 共同出现次数 |
| `last_cooccurred TIMESTAMPTZ` | 最近一次共同出现的事实时间 |

约束 `entity_id_1 < entity_id_2`，避免 `(A,B)` 和 `(B,A)` 重复。

### 9. `memory_links`

记忆单元之间的图边：

| 字段 | 含义 |
|---|---|
| `from_unit_id UUID` FK | 起点记忆 |
| `to_unit_id UUID` FK | 终点记忆 |
| `bank_id TEXT` | 冗余 bank ID，加速 bank 过滤 |
| `link_type TEXT` | `temporal`、`semantic`、`causes`、`caused_by`、`enables`、`prevents` 等 |
| `entity_id UUID` FK，可空 | 历史 entity-link 兼容字段；新实体边不再写入此表 |
| `weight FLOAT` | 边权重，范围 0～1 |
| `created_at` | 创建时间 |

两个 unit 外键均级联删除。表没有普通单列 PK，而是用唯一索引约束边的组合身份。

## 三、Observation 与 Mental Model

### 10. `observation_history`

| 字段 | 含义 |
|---|---|
| `id BIGINT IDENTITY` PK | 历史记录 ID |
| `observation_id UUID` | observation 的 memory unit ID |
| `bank_id TEXT` | 所属 bank |
| `content JSONB` | 修改前的文本、标签、时间、来源 ID 等快照 |
| `changed_at TIMESTAMPTZ` | 变更时间 |

当前没有物理 FK 指向 `memory_units`，因为 observation 可能由其他存储后端持有；应用层负责清理。

### 11. `mental_models`

用户固定的、可持续刷新的综合知识文档。

| 字段 | 含义 |
|---|---|
| `bank_id TEXT` + `id TEXT` PK | bank 内自定义 mental model ID |
| `name VARCHAR(256)` | 名称 |
| `source_query TEXT` | 定义该模型主题的查询 |
| `content TEXT` | 渲染后的 Markdown 内容 |
| `structured_content JSONB` | delta refresh 使用的结构化文档 |
| `reflect_response JSONB` | 完整 reflect 响应、依据和 trace |
| `embedding vector(N)` | 内容向量 |
| `search_vector` | 全文/BM25 搜索字段 |
| `tags VARCHAR[]` | 作用域标签 |
| `max_tokens INTEGER` | 刷新生成上限，默认 2048 |
| `trigger JSONB` | 自动刷新条件 |
| `last_refreshed_at` | 最近刷新时间 |
| `last_refreshed_source_query` | 最近刷新实际使用的查询，用于判断能否 delta refresh |
| `created_at` | 创建时间 |
| `subtype VARCHAR(32)` | `structural`、`emergent`、`pinned`、`learned` |
| `description TEXT` | 描述；pinned 模型通常填占位内容 |
| `entity_id UUID` | 兼容旧 v4 结构，当前无物理实体 FK |
| `observations JSONB` | 兼容旧 v4 的 observation 内容 |
| `links VARCHAR[]` | 兼容旧 v4 链接 |
| `last_updated` | 旧 v4 更新时间字段 |

后六个字段由兼容性修复迁移补齐，[可见这里](/Users/zcy/code/2026/hindsight/hindsight-api-slim/hindsight_api/alembic/versions/86f7a033d372_repair_mental_models_subtype_at_head.py:72)。

`bank_id` → `banks.bank_id ON DELETE CASCADE`。

### 12. `mental_model_history`

| 字段 | 含义 |
|---|---|
| `id BIGINT IDENTITY` PK | 版本记录 ID |
| `mental_model_id VARCHAR(64)` | Mental Model ID |
| `bank_id TEXT` | 所属 bank |
| `content JSONB` | 旧 `content` 和旧 `reflect_response` 快照 |
| `changed_at` | 变更时间 |

`(mental_model_id, bank_id)` → `mental_models(id, bank_id) ON DELETE CASCADE`。

两张历史表取代了无限增长的单行 JSONB history 数组。[历史拆表迁移](/Users/zcy/code/2026/hindsight/hindsight-api-slim/hindsight_api/alembic/versions/a7b8c9d0e1f2_split_history_into_own_tables.py:60)

### 13. `knowledge_pages`

Mental Model 的文件夹/页面树：

| 字段 | 含义 |
|---|---|
| `id VARCHAR(64)` PK | 节点 ID |
| `bank_id TEXT` | 所属 bank |
| `parent_id VARCHAR(64)` | 父节点，自关联 |
| `kind VARCHAR(16)` | `folder` 或 `page` |
| `name TEXT` | 节点名称 |
| `mental_model_id VARCHAR(64)` | 页面内容对应的 Mental Model；文件夹为空 |
| `sort_order INTEGER` | 同级排序 |
| `managed BOOLEAN` | 是否由系统/客户端管理 |
| `created_at`, `updated_at` | 创建、更新时间 |

三个级联外键：bank、父节点、mental model。[建表迁移](/Users/zcy/code/2026/hindsight/hindsight-api-slim/hindsight_api/alembic/versions/a9b8c7d6e5f4_add_knowledge_pages.py:46)

### 14. `directives`

| 字段 | 含义 |
|---|---|
| `id UUID` PK | 指令 ID |
| `bank_id TEXT` FK | 所属 bank |
| `name TEXT` | 名称 |
| `content TEXT` | 必须遵循的规则内容 |
| `priority INTEGER` | 优先级 |
| `is_active BOOLEAN` | 是否启用 |
| `tags VARCHAR[]` | 指令作用域 |
| `created_at`, `updated_at` | 创建、更新时间 |

删除 bank 时级联删除。

## 四、任务、文件和运维表

### 15. `async_operations`

| 字段 | 含义 |
|---|---|
| `operation_id UUID` PK | 异步任务 ID |
| `bank_id TEXT` FK | 所属 bank |
| `operation_type TEXT` | retain、consolidation、webhook delivery 等任务类型 |
| `status TEXT` | `pending`、`processing`、`completed`、`failed`、`cancelled` |
| `worker_id TEXT` | 领取任务的 worker |
| `claimed_at` | 领取时间 |
| `retry_count INTEGER` | 重试次数 |
| `next_retry_at` | 下次可重试时间 |
| `task_payload JSONB` | worker 执行参数 |
| `result_metadata JSONB` | 执行结果摘要 |
| `error_message TEXT` | 错误信息 |
| `created_at`, `updated_at`, `completed_at` | 生命周期时间 |

删除 bank 时级联删除。

### 16. `webhooks`

`id UUID` PK、`bank_id TEXT` FK、`url`、`secret`、`event_types TEXT[]`、`enabled`、`http_config JSONB`、`created_at`、`updated_at`。实际投递任务记录在 `async_operations`，没有单独 delivery 表。

### 17. `file_storage`

| 字段 | 含义 |
|---|---|
| `storage_key TEXT` PK | 文件存储键 |
| `data BYTEA` | 文件原始二进制内容 |

`documents.file_storage_key` 仅为逻辑引用，没有物理 FK。

### 18. `audit_log`

`id`、`action`、`transport`、`bank_id`、`started_at`、`ended_at`、`request JSONB`、`response JSONB`、`metadata JSONB`。

它记录 API/MCP 功能调用；`bank_id` 没有 FK，以便保留操作审计或允许无 bank 操作。

### 19. `llm_requests`

每次逻辑 LLM 调用一行：

- 标识与归组：`id`、`bank_id`、`operation`、`scope`
- Trace：`trace_id`、`span_id`、`parent_span_id`
- 模型：`provider`、`model`
- 状态与耗时：`status`、`started_at`、`ended_at`、`duration_ms`
- Token：`input_tokens`、`output_tokens`、`cached_tokens`、`total_tokens`
- 内容：`input JSONB`、`output JSONB`、`error`
- 扩展信息：`llm_info JSONB`、`metadata JSONB`

没有 bank FK，且应用层默认可以关闭 LLM trace。

### 20. `graph_maintenance_queue`

`bank_id TEXT` + `unit_id UUID` 组成 PK，`enqueued_at` 表示入队时间。

它是图关系补链队列，故意没有 memory unit FK：如果 unit 在消费前已删除，worker 检测后跳过。

### 21. `bank_stats_cache`

| 字段 | 含义 |
|---|---|
| `bank_id TEXT` PK | 缓存键 |
| `payload JSONB` | 完整 bank stats 结果 |
| `computed_at TIMESTAMPTZ` | 计算时间，用于 TTL |

这是可重建的跨 worker 缓存，没有 bank FK，也不参与备份。

### 22. `alembic_version`

Alembic 自动维护，核心字段是 `version_num`，记录当前迁移版本；不是业务数据。

## 五、关系总览

```mermaid
flowchart LR
    B["banks"]

    D["documents"] --> C["chunks"]
    D --> MU["memory_units"]
    C --> MU
    D --> IMU["invalidated_memory_units"]

    MU --> UE["unit_entities"]
    UE --> E["entities"]
    E --> EC["entity_cooccurrences"]
    MU --> ML["memory_links"]
    ML --> MU

    B --> MM["mental_models"]
    MM --> MMH["mental_model_history"]
    B --> KP["knowledge_pages"]
    KP --> KP
    MM --> KP

    B --> DIR["directives"]
    B --> AO["async_operations"]
    B --> WH["webhooks"]

    MU -. "逻辑关联" .-> OH["observation_history"]
    D -. "storage_key" .-> FS["file_storage"]
    B -. "无外键" .-> AL["audit_log"]
    B -. "无外键" .-> LR["llm_requests"]
    B -. "无外键" .-> GQ["graph_maintenance_queue"]
    B -. "无外键" .-> BC["bank_stats_cache"]
```

最值得注意的设计点是：

- `bank_id` 经常只是逻辑隔离键，并不总有 FK。
- 在线事实和失效事实分表，避免检索路径上的状态过滤。
- 实体关系和记忆图是派生数据，可以随事实删除而级联清理。
- `source_memory_ids`、`entity_ids` 等 UUID 数组不是外键。
- Observation 历史当前是应用层关系，不再强制依赖 PostgreSQL 中的 `memory_units`。
- Mental Model、Directive、异步任务、Webhook、Knowledge Page 才直接以 `banks` 为物理父表。

分析中运行了 `codegraph status`、ast-grep 结构搜索、Alembic revision 图解析和针对性 `rg`。CodeGraph 已安装但仓库未初始化，因此没有写入 `.codegraph/`，结论来自当前迁移链、运行时 SQL 和 schema 覆盖测试的交叉核对。剩余不确定性主要是：实际部署若尚未升级到当前 head、启用了自定义 TenantExtension，或选择不同全文/向量扩展，字段类型及额外扩展表可能有所不同。
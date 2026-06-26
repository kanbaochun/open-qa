# SAG 技术分析：图谱抽取与动态关联机制

## 1. 结论先行

SAG（SQL-Retrieval Augmented Generation）可以理解为一种“轻图谱 RAG”：它不把文档拆成大量孤立 chunk 后直接向量召回，也不预先构建一个需要全局维护的传统知识图谱，而是把每个 chunk 抽象成一个语义完整的 event，并从 event 中抽取若干 entities。最终落库结构是：

```text
chunk -> event
event -> entities
entity -> events
```

检索时，SAG 先命中 query 相关实体和事件，再通过 `event_entities` 中间表沿“事件-实体-事件”路径做多跳扩展。论文将这种查询时由共享实体动态连接起来的局部结构称为 query-time dynamic hyperedges。也就是说，SAG 的“图谱”不是静态全局图，而是基于 PostgreSQL 表、索引和 join 在查询阶段临时实例化出来的局部图。

对法规/政策问答类系统来说，SAG 的价值在于：法规文档常常需要跨条款、跨文件、跨主体、跨时间范围关联。传统 chunk 向量召回容易只命中相似表述，SAG 则可以通过“事项 + 实体”的结构把法规主体、适用范围、行为、条件、例外、时间、金额、目录、部门等索引出来，再沿共享实体扩展到相关事项。

## 2. SAG 解决的问题

普通 RAG 的基本单位是 chunk。它的问题是：

- chunk 只是文本窗口，不一定是完整事项。
- 向量相似度擅长语义近邻，不擅长结构化约束，例如时间、主体、金额、适用对象。
- 多跳问题需要多个证据块时，单次 top-k 可能只召回其中一跳。
- 如果改用传统知识图谱，实体-关系-实体三元组抽取、消歧、全局重建、增量维护成本又会变高。

SAG 的折中点是：保留数据库可扩展性和增量写入能力，只抽取“事件”和“索引实体”，不尝试维护复杂的全局语义本体。它让 LLM 做语义压缩和实体抽取，让 SQL 做确定性的关联扩展。

README 对这条路线的表述是：

```text
chunk -> event
chunk -> entities
event <-> entities
```

论文摘要进一步说明，SAG 会把每个 chunk 转成一个语义完整 event 和一组 indexing entities，再使用 SQL join 动态连接共享实体的 events，避免预构建全局静态图。

## 3. 数据模型：SAG 的图谱到底是什么

SAG 的核心图数据落在三张表：

### 3.1 `events`：事项节点

`events` 是图里的事件/事项节点。一个 event 不是原文 chunk 的简单复制，而是 LLM 对 chunk 的结构化摘要，包含：

- `title`：事项标题。
- `summary`：简短摘要。
- `content`：融合后的事项内容。
- `category`：事项类别。
- `keywords`：关键词。
- `references`：引用的原文 section id。
- `title_embedding`：标题向量，用于按 query 快速召回候选事件。
- `content_embedding`：内容向量，用于候选事件粗排。
- `chunk_id`：回指原文 chunk，用于最终返回证据片段。

实现依据：`migrations/001_init.sql` 中 `events` 表定义了标题、摘要、内容、关键词、引用、标题向量、内容向量和全文索引字段。

### 3.2 `entities`：实体索引节点

`entities` 是图里的实体节点。实体不只是人名、机构名，也包括 SAG 预设的宽类型：

- person
- organization
- location
- time
- product
- metric
- action
- work
- group
- subject
- tags

这意味着 SAG 的 entity 更接近“检索索引锚点”，不是严格知识图谱里的实体。对政策法规场景，可以把“政府采购”“公开招标”“竞争性磋商”“采购人”“供应商”“财政部门”“预算金额”“2024 年版示范文本”等都作为实体。

实现依据：`src/ai/llm-client.ts` 的 `benchmarkEntityTypes()` 定义了这些实体类型；`entities` 表有 `type`、`name`、`normalized_name`、`description`、`embedding` 等字段，并通过 `(source_id, type, normalized_name)` 做唯一约束。

### 3.3 `event_entities`：事项-实体边

`event_entities` 是 SAG 图谱的关键。它连接 event 和 entity，本质上是一张二部图的边表：

```text
event_1 -- entity_A
event_1 -- entity_B
event_2 -- entity_B
event_2 -- entity_C
```

当两个 event 共享同一个 entity，它们在查询时就可以被动态关联：

```text
event_1 -> entity_B -> event_2
```

`event_entities` 还保存：

- `weight`：边权重，当前写入默认是 `1.0`。
- `description`：实体在该事项中的角色或关系描述。
- `embedding`：关系描述向量，用于给后续关系级检索留接口。

实现依据：入库时 `IngestionService` 对每个 extracted entity 调用 `upsertEntity()`，然后写入 `event_entities`；关系向量来自 `entity.description`，如果为空则退化为 `eventTitle + entityName`。

## 4. 入库流程：图谱抽取如何实现

SAG 的入库链路在 `src/services/ingestion-service.ts` 中实现，主流程是：

```mermaid
flowchart TD
  A["上传 Markdown/TXT 文档"] --> B["chunkMarkdown 切片"]
  B --> C["生成 chunk embedding"]
  B --> D["LLM 从每个 chunk 抽取一个 event 和多个 entities"]
  D --> E["生成 event title/content embedding"]
  D --> F["按 type+name 去重后生成 entity embedding"]
  D --> G["生成 event-entity relation embedding"]
  E --> H["写入 events"]
  F --> I["upsert entities"]
  G --> J["写入 event_entities"]
  H --> K["文档状态 COMPLETED"]
  I --> K
  J --> K
```

### 4.1 文档切片

`ingestDocument()` 先调用 `chunkMarkdown()`，根据运行配置生成 chunks 和 sections。chunk 会写入 `source_chunks`，并生成 chunk embedding。chunk 仍然保留，因为最终回答需要回取原文证据。

### 4.2 每个 chunk 抽取一个 event

SAG 当前实现强制“每个 chunk 最多一个 event”。包装函数 `extractEventsFromChunk()` 会过滤空内容，补齐 title/summary/references/entities，然后 `.slice(0, 1)`。

这点很重要：SAG 不是把一个 chunk 拆成很多小事实三元组，而是要求 LLM 把 chunk 内有效信息融合成一个完整事项。这样 event 的语义更完整，减少传统 KG 的语义碎片化。

### 4.3 LLM 抽取提示词的核心约束

`OpenAICompatibleLlmClient.extractEventsFromChunk()` 使用 JSON 模式调用 OpenAI-compatible LLM。提示词要求返回：

- `items` 最多 1 个。
- 每个 item 是一个融合 event。
- event 必须包含 `title`、`summary`、`content`、`category`、`keywords`、`references`、`entities`、`is_valid`。
- entities 必须使用给定类型。
- entity.description 必须说明该实体在 event 中的具体角色或关系。
- 中文输入必须输出中文字段。

提示词里有几条非常关键的规则：

- mandatory single event：所有有效片段融合成一个 top-level event。
- cross-fragment association：在 chunk 内先解决主体延续、时间延续、因果/递进、对比、别名、引用等局部关联。
- information coverage：有效信息要进入 event，噪声要在 reason 中解释。

也就是说，SAG 的第一层关联发生在抽取阶段：LLM 先把 chunk 内散落片段融合成一个事项，同时把事项中的实体和实体角色说明提出来。

### 4.4 事件、实体、关系分别向量化

抽取结束后，SAG 不只给 chunk 做向量，还会生成三类向量：

- event title embedding：用于 query 到事件标题的召回。
- event content embedding：用于候选事件粗排。
- entity embedding：用实体名称生成，用于标准模式中的实体向量召回。
- relation embedding：用实体在 event 中的 description 生成，当前主要落库，后续可用于关系语义检索。

代码上：

- event 向量输入是 `event.title` 和 `${event.title}\n\n${event.content}`。
- entity 向量输入是 `entity.name`。
- relation 向量输入是 `entity.description || eventTitle + entity.name`。

### 4.5 实体去重与增量写入

实体写入使用 `upsertEntity()`：

```text
unique key = source_id + type + normalized_name
```

因此，同一项目/source 下同类型同名实体会复用同一个 entity id。这个设计直接决定了图谱关联能力：不同 event 只要抽到同一个实体，就能通过同一个 `entity_id` 关联起来。

它也解释了 SAG 为什么适合增量写入：新增文档只需要追加 chunks/events，并 upsert entities，再追加 event_entities 边，不需要重算全局图。

## 5. 查询流程：图谱关联如何实现

SAG 的多跳检索在 `src/services/search-service.ts` 中实现。它提供 `vector` 和 `multi` 两种策略；真正体现 SAG 图谱的是 `multiSearch()`。

### 5.1 极速模式 fast

fast 模式不调用 LLM 抽 query 实体，也不调用 LLM 精排：

1. 对用户 query 生成 embedding。
2. 直接用 query 在 `entities.search_text` 上做全文/BM25 风格匹配，并结合 trigram 相似度和包含关系打分。
3. 通过 `getEventIdsByEntityIds()` 找到这些实体关联的事件。
4. 同时用 query embedding 召回标题相近的 events。
5. 合并 seed events。
6. 沿 event-entity 关系扩展更多 events。
7. 用 event content embedding 粗排。
8. 用 rerank 模型选最终 event。
9. 回取 event 对应 chunk 作为答案上下文。

fast 模式的核心是：用实体全文索引替代 LLM query entity extraction，用 rerank 模型替代 LLM event selection，减少调用成本和延迟。

### 5.2 标准模式 standard

standard 模式更重一些：

1. LLM 从 query 中抽取 named entities。
2. 用实体名称精确/模糊匹配召回 entities。
3. 对每个 query entity 生成向量，再用 entity embedding 召回相似 entities。
4. 通过 `event_entities` 找到实体关联事件。
5. 叠加标题向量召回事件。
6. 多跳扩展。
7. 内容向量粗排。
8. LLM 从候选 events 中选择最终 event。
9. 回取 chunk。

标准模式的优势是 query 结构化更明确；代价是多一次 LLM 抽取和一次 LLM 精排。

### 5.3 事件扩展：动态超边的代码实现

SAG 的“多跳”不是靠图数据库，而是靠 SQL：

```text
seed events
  -> collect event.entityIds
  -> getEventIdsByEntityIds(newEntityIds)
  -> fetch new events with their entityIds
  -> repeat until maxHops/maxHopRetries/targetEvents
```

关键函数：

- `getEventsWithEntityIds(eventIds)`：读取 event，同时聚合它连接的 entity ids。
- `collectNewEntityIds(events, trackedEntities)`：从当前 events 中找还没走过的 entity。
- `getEventIdsByEntityIds(entityIds, sourceIds, excludeEventIds)`：通过 `event_entities` 找连接这些 entity 的其他 events。
- `expandFixedHops()`：固定 hop 数扩展，默认 `maxHops = 1`。
- `expandOneHop()` / `expandDynamic()`：`multi1` / `hopllm` 子策略中分阶段扩展。

它的本质就是二部图 BFS：

```text
第 0 跳：query -> entities/events
第 1 跳：seed event -> new entities -> neighbor events
第 2 跳：neighbor events -> newer entities -> more events
```

这就是论文说的“查询时动态超边”：并没有预先存一条 event-event 边；只有当 query 命中局部 seed events 后，系统才把共享 entity 的事件临时拉成局部关联结构。

### 5.4 候选事件排序与证据回取

扩展会带来候选膨胀，所以 SAG 接着做两级排序：

1. `coarseRankEventsByContent()`：用 query embedding 和 event content embedding 做向量粗排，限制候选规模。
2. rerank：fast 模式用 rerank 模型；standard 模式用 LLM 从候选 event ids 中选择。

最终并不直接把 event content 塞给回答模型，而是调用 `getSectionsForEvents()` 找回 event 对应的原文 chunk。这样 event/entity 图谱负责召回和关联，原文 chunk 负责证据忠实性。

## 6. 图谱展示如何实现

WebUI 的图谱接口本质上就是把 `entities`、`events` 和 `event_entities` 读出来：

1. 先查询当前 source 下所有连接过 event 的 entities，并按关联 event 数排序。
2. 再查询这些 entities 关联的 events。
3. 最后把每个 event 的 `entityIds` 展开成 edges：

```json
{
  "entities": [],
  "events": [],
  "edges": [
    { "entityId": "...", "eventId": "..." }
  ]
}
```

所以 UI 中看到的图谱是一个 event/entity 二部图：

- 实体节点：政策主体、时间、地点、概念、动作、指标等。
- 事项节点：从 chunk 抽取出的完整事项。
- 边：实体出现在事项中，且有一段实体角色说明。

它不是传统 KG 常见的：

```text
实体A --关系R--> 实体B
```

而是：

```text
实体A --参与/索引--> 事项E <--参与/索引-- 实体B
```

关系语义被压在 event 内容和 event-entity description 里，而不是作为单独的一等关系类型。

## 7. 与传统知识图谱 RAG 的差异

| 维度 | 传统 KG RAG | SAG |
| --- | --- | --- |
| 图结构 | 实体-关系-实体三元组 | event/entity 二部图 |
| 关系来源 | 显式关系抽取、消歧、本体维护 | entity 在 event 中的角色说明 + 共享实体动态关联 |
| 构建成本 | 高，需要全局一致性 | 中等，chunk 级抽取，可增量写入 |
| 查询关联 | 图遍历/图查询 | PostgreSQL join + 向量/全文索引 |
| 语义完整性 | 三元组容易碎片化 | event 保留较完整语义 |
| 可维护性 | 图 schema 和关系类型维护复杂 | 表结构简单，依赖标准数据库 |
| 风险 | 关系抽错、实体消歧难 | 同名实体合并可能误连，event 抽取质量影响大 |

SAG 更像“结构化事件索引”，不是强本体知识图谱。

## 8. 对法规问答项目的启发

如果把 SAG 思路迁移到当前法规/政策问答项目，建议不要直接追求完整法律知识图谱，而是优先实现法规场景的 event/entity 结构化索引。

### 8.1 法规 event 可以如何定义

一个 event 可以是：

- 一条政策要求。
- 一个适用条件。
- 一个办理流程。
- 一个禁止/限制规则。
- 一个补贴/税费/采购政策事项。
- 一个文件发布、废止、调整、延长期限事项。
- 一个目录/标准/金额阈值的适用说明。

event 字段建议保留：

- `title`：事项名。
- `summary`：一句话摘要。
- `content`：结构化但忠实的事项描述。
- `legal_basis`：法规条款/文件名/文号。
- `effective_time`：生效/截止/适用年度。
- `references`：原文 chunk/section id。

### 8.2 法规 entity 类型建议

可在 SAG 通用类型基础上增加或映射：

- `law_document`：法规、通知、办法、条例、公告。
- `article`：条、款、项、附件、目录项。
- `authority`：财政部、税务总局、省财政厅等发文/监管主体。
- `subject`：采购人、供应商、公益性组织、中小企业等适用主体。
- `behavior`：公开招标、竞争性磋商、免税资格认定、资金拨付等行为。
- `condition`：金额阈值、资格条件、时间限制。
- `region`：国家、省、市、区县。
- `date`：发布日期、生效日期、截止日期。
- `amount`：预算金额、限额标准、补贴金额。
- `category`：政府采购、税收、会计准则、公共资源交易等主题。

### 8.3 法规多跳关联示例

问题：

```text
未达到公开招标数额标准的政府采购项目，可以适用哪些采购方式？
```

普通向量检索可能只命中文件标题相近的 chunk。SAG 路线会先抽/匹配实体：

```text
政府采购
公开招标数额标准
采购方式
未达到
```

然后通过这些实体找到相关 events：

```text
event_1：未达到公开招标数额标准项目的采购方式适用
event_2：竞争性磋商采购方式管理暂行办法补充说明
event_3：政府采购工程项目法律适用复函
```

如果 `event_1` 中还有“竞争性磋商”“单一来源”“询价”等实体，系统可以继续沿这些实体扩展到其他解释性文件或实施细则。

### 8.4 落地时需要注意的风险

- 实体同名误合并：例如“财政部公告 2020 年第 30 号”和“公告 2020 年第 28 号”不能只按“公告”合并。
- 法规时效性：event 需要保存发布、生效、废止、延长期限等时间字段，否则多跳可能召回过期政策。
- 条款引用必须可追溯：最终回答仍应回到原文 chunk/section，而不是只引用 event 摘要。
- 抽取提示词要约束“不得改写法律效力”：尤其不能把“可以”“应当”“不得”“另有规定除外”等语气弱化。
- 关系扩展要有边界：政策法规里“政府采购”等高频实体会连接大量事项，需要按实体类型、时间、地区、文档层级、主题分类做过滤或降权。

## 9. 一句话架构总结

SAG 的图谱抽取是：LLM 把每个 chunk 融合成一个完整 event，并抽出可索引 entities；系统把 event、entity 和 event-entity 边分别向量化并写入 PostgreSQL。

SAG 的图谱关联是：查询时先召回相关 entities/events，再通过 `event_entities` 表做 SQL 多跳扩展，把共享实体的 events 动态组成局部图，最后用向量粗排和 rerank/LLM 精排选出证据，并回取原文 chunk 生成答案。

## 10. 参考来源

- SAG README-CN：<https://github.com/Zleap-AI/SAG/blob/main/README-CN.md>
- SAG 论文摘要：<https://arxiv.org/abs/2606.15971>
- 本次代码阅读基于 SAG commit：`c369f046e401e37e4d680c2672e0699ffddb2d24`
- 数据表：<https://github.com/Zleap-AI/SAG/blob/c369f046e401e37e4d680c2672e0699ffddb2d24/migrations/001_init.sql>
- 入库服务：<https://github.com/Zleap-AI/SAG/blob/c369f046e401e37e4d680c2672e0699ffddb2d24/src/services/ingestion-service.ts>
- LLM 抽取：<https://github.com/Zleap-AI/SAG/blob/c369f046e401e37e4d680c2672e0699ffddb2d24/src/ai/llm-client.ts>
- 检索服务：<https://github.com/Zleap-AI/SAG/blob/c369f046e401e37e4d680c2672e0699ffddb2d24/src/services/search-service.ts>
- Repository 查询：<https://github.com/Zleap-AI/SAG/blob/c369f046e401e37e4d680c2672e0699ffddb2d24/src/db/repositories.ts>

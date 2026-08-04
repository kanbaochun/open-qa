<template>
  <div class="detail-page">
    <main class="detail-content">
      <header class="detail-header">
        <div class="breadcrumb-row">
          <button type="button" @click="router.push('/knowledge')">
            知识库管理
          </button>
          <span>/</span>
          <strong>{{ currentKb?.name || "知识库详情" }}</strong>
        </div>
        <p>{{ currentKb?.description || "管理该知识库下的文档，上传后可按需配置切片并手动解析。" }}</p>
      </header>

      <section class="knowledge-type-panel">
        <el-tabs v-model="activeKnowledgeTab" class="knowledge-type-tabs" @tab-change="handleKnowledgeTabChange">
          <el-tab-pane label="文件知识" name="files">
            <section class="file-list-banner">
        <div class="file-list-header">
          <div class="file-list-title">
            <h2>文件列表</h2>
            <span>{{ store.documentTotal }} 个文件</span>
          </div>
          <div class="file-list-actions">
            <el-input
              v-model="searchKeyword"
              class="file-search"
              clearable
              :prefix-icon="Search"
              placeholder="搜索全部文件"
              @clear="handleSearch"
              @keyup.enter="handleSearch"
            />
            <el-upload
              v-if="authStore.isAdmin"
              multiple
              :show-file-list="false"
              :auto-upload="true"
              :http-request="handleQueuedUpload"
              accept=".pdf,.doc,.docx,.docm,.ppt,.pptx,.pptm,.ofd,.odt,.ods,.rtf,.wps,.md,.txt,.markdown,.xlsx,.csv,.png,.jpg,.jpeg,.gif,.bmp,.webp,.tif,.tiff"
            >
              <el-button type="primary" :icon="Plus" :loading="store.uploading">
                {{ uploadButtonText }}
              </el-button>
            </el-upload>
            <el-button
              v-if="authStore.isAdmin"
              :icon="EditPen"
              :loading="store.markdownSaving"
              @click="openMarkdownCreateDialog"
            >
              创建知识
            </el-button>
            <el-button
              v-if="authStore.isAdmin"
              :icon="Refresh"
              :loading="store.batchParsing"
              :disabled="batchParseAllDisabled"
              @click="handleParseAll"
            >
              解析全部
            </el-button>
            <el-button
              v-if="authStore.isAdmin"
              :icon="Refresh"
              :loading="store.batchParsing"
              :disabled="selectedParseableDocuments.length === 0"
              @click="handleParseSelected"
            >
              解析选中
            </el-button>
          </div>
        </div>

        <div class="document-status-bar">
          <div
            v-for="item in documentStatusStats"
            :key="item.key"
            class="document-status-item"
            :class="`document-status-${item.key}`"
          >
            <span class="document-status-dot" />
            <span class="document-status-label">{{ item.label }}</span>
            <strong>{{ item.value }}</strong>
          </div>
        </div>

        <el-table
          class="document-table"
          :data="store.documents"
          v-loading="store.documentsLoading"
          style="width: 100%"
          @selection-change="handleSelectionChange"
        >
          <el-table-column
            v-if="authStore.isAdmin"
            type="selection"
            width="48"
            :selectable="isDocumentSelectable"
          />
          <el-table-column
            prop="filename"
            label="名称"
            min-width="320"
            show-overflow-tooltip
          >
            <template #default="{ row }">
              <div class="file-cell">
                <span class="file-type-icon">{{ fileTypeLabel(row.file_type) }}</span>
                <button
                  type="button"
                  class="file-name"
                  :title="row.filename"
                  @click="previewFile(asDocumentItem(row))"
                >
                  {{ row.filename }}
                </button>
              </div>
            </template>
          </el-table-column>
          <el-table-column
            prop="chunk_count"
            label="分块数"
            width="160"
          />
          <el-table-column prop="created_at" label="上传日期" width="220">
            <template #default="{ row }">
              <span class="muted-text">{{ formatTime(row.created_at) }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="status" label="解析状态" width="300">
            <template #default="{ row }">
              <div class="status-cell">
                <span class="status-pill" :class="`status-${row.status}`">
                  {{ statusLabel(row.status) }}
                </span>
                <span
                  v-if="row.status === 'failed' && row.error_message"
                  class="status-error-message"
                  :title="row.error_message"
                >
                  {{ row.error_message }}
                </span>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="动作" width="220" align="left" fixed="right">
            <template #default="{ row }">
              <div class="table-actions">
                <el-tooltip content="解析" placement="top">
                  <el-button
                    v-if="authStore.isAdmin"
                    text
                    circle
                    :disabled="isParseBusy(asDocumentItem(row))"
                    :loading="store.parseSubmittingIds.has(row.id)"
                    @click="handleParseDoc(asDocumentItem(row))"
                  >
                    <el-icon><Refresh /></el-icon>
                  </el-button>
                </el-tooltip>
                <el-tooltip content="查看切片" placement="top">
                  <el-button
                    text
                    circle
                    :disabled="!canViewChunks(asDocumentItem(row))"
                    @click="openChunksDrawer(asDocumentItem(row))"
                  >
                    <el-icon><Tickets /></el-icon>
                  </el-button>
                </el-tooltip>
                <el-tooltip content="删除" placement="top">
                  <el-button
                    v-if="authStore.isAdmin"
                    text
                    circle
                    class="delete-action"
                    @click="handleDeleteDoc(asDocumentItem(row))"
                  >
                    <el-icon><Delete /></el-icon>
                  </el-button>
                </el-tooltip>
                <el-tooltip content="下载" placement="top">
                  <el-button text circle @click="downloadFile(asDocumentItem(row))">
                    <el-icon><Download /></el-icon>
                  </el-button>
                </el-tooltip>
              </div>
            </template>
          </el-table-column>
          <template #empty>
            <div class="table-empty">
              <el-icon :size="42"><Document /></el-icon>
              <h3>{{ searchKeyword ? "没有找到匹配的文件" : "还没有上传文档" }}</h3>
              <p>
                {{
                  searchKeyword
                    ? "请调整搜索关键词后重试。"
                    : authStore.isAdmin
                      ? "上传文档后，可在操作列手动解析并配置切片。"
                      : "该知识库下暂无文档。"
                }}
              </p>
            </div>
          </template>
        </el-table>

        <div v-if="store.documentTotal > 0" class="document-pagination">
          <el-pagination
            v-model:current-page="store.documentPage"
            v-model:page-size="store.documentPageSize"
            background
            layout="total, sizes, prev, pager, next, jumper"
            :page-sizes="[10, 20, 50, 100]"
            :total="store.documentTotal"
            @size-change="handlePageSizeChange"
            @current-change="handlePageChange"
          />
        </div>
            </section>
          </el-tab-pane>

          <el-tab-pane v-if="showFaqKnowledgeTab" label="常见问题" name="faqs">
            <section class="faq-list-banner">
              <div class="file-list-header">
                <div class="file-list-title">
                  <h2>常见问题</h2>
                  <span>{{ store.faqTotal }} 条知识</span>
                </div>
                <div class="file-list-actions">
                  <el-input
                    v-model="faqSearchKeyword"
                    class="file-search"
                    clearable
                    :prefix-icon="Search"
                    placeholder="搜索标题、答案"
                    @clear="handleFaqSearch"
                    @keyup.enter="handleFaqSearch"
                  />
                  <el-button
                    v-if="authStore.isAdmin"
                    @click="downloadFaqTemplate"
                  >
                    下载导入模板
                  </el-button>
                  <el-upload
                    v-if="authStore.isAdmin"
                    :show-file-list="false"
                    :auto-upload="true"
                    :http-request="handleFaqImport"
                    accept=".csv"
                  >
                    <el-button :loading="store.faqImporting">
                      批量导入
                    </el-button>
                  </el-upload>
                  <el-button
                    v-if="authStore.isAdmin"
                    type="primary"
                    :icon="Plus"
                    @click="openFaqDialog()"
                  >
                    新增常见问题
                  </el-button>
                </div>
              </div>

              <el-table
                class="faq-table"
                :data="store.faqs"
                v-loading="store.faqsLoading"
                style="width: 100%"
              >
                <el-table-column prop="title" label="标题" min-width="240" show-overflow-tooltip />
                <el-table-column label="相似问" min-width="280" show-overflow-tooltip>
                  <template #default="{ row }">
                    <span class="muted-text">
                      {{ asFaqItem(row).similar_questions.join("；") || "无" }}
                    </span>
                  </template>
                </el-table-column>
                <el-table-column label="答案" min-width="360" show-overflow-tooltip>
                  <template #default="{ row }">
                    <span>{{ faqAnswerPreview(asFaqItem(row).answer) }}</span>
                  </template>
                </el-table-column>
                <el-table-column prop="updated_at" label="更新时间" width="180">
                  <template #default="{ row }">
                    <span class="muted-text">{{ formatTime(asFaqItem(row).updated_at) }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="动作" width="120" align="left" fixed="right">
                  <template #default="{ row }">
                    <div class="table-actions">
                      <el-tooltip content="编辑" placement="top">
                        <el-button
                          v-if="authStore.isAdmin"
                          text
                          circle
                          @click="openFaqDialog(asFaqItem(row))"
                        >
                          <el-icon><EditPen /></el-icon>
                        </el-button>
                      </el-tooltip>
                      <el-tooltip content="删除" placement="top">
                        <el-button
                          v-if="authStore.isAdmin"
                          text
                          circle
                          class="delete-action"
                          @click="handleDeleteFaq(asFaqItem(row))"
                        >
                          <el-icon><Delete /></el-icon>
                        </el-button>
                      </el-tooltip>
                    </div>
                  </template>
                </el-table-column>
                <template #empty>
                  <div class="table-empty">
                    <el-icon :size="42"><Document /></el-icon>
                    <h3>{{ faqSearchKeyword ? "没有找到匹配的常见问题" : "还没有常见问题知识" }}</h3>
                    <p>{{ authStore.isAdmin ? "新增后可通过标题、答案和相似问参与知识库检索。" : "该知识库下暂无常见问题知识。" }}</p>
                  </div>
                </template>
              </el-table>

              <div v-if="store.faqTotal > 0" class="document-pagination">
                <el-pagination
                  v-model:current-page="store.faqPage"
                  v-model:page-size="store.faqPageSize"
                  background
                  layout="total, sizes, prev, pager, next, jumper"
                  :page-sizes="[10, 20, 50, 100]"
                  :total="store.faqTotal"
                  @size-change="handleFaqPageSizeChange"
                  @current-change="handleFaqPageChange"
                />
              </div>
            </section>
          </el-tab-pane>

          <el-tab-pane v-if="showGraphKnowledgeTab" label="图谱检索" name="graph">
            <section class="graph-workbench">
              <div class="graph-command-bar">
                <div class="graph-stat-group">
                  <div class="graph-stat-chip">
                    <span>实体</span>
                    <strong>{{ graphStatus?.entity_count ?? 0 }}</strong>
                  </div>
                  <div class="graph-stat-chip">
                    <span>事件</span>
                    <strong>{{ graphStatus?.event_count ?? 0 }}</strong>
                  </div>
                  <div class="graph-stat-chip">
                    <span>关系</span>
                    <strong>{{ graphStatus?.edge_count ?? 0 }}</strong>
                  </div>
                  <div class="graph-stat-chip graph-stat-wide">
                    <span>最近构建</span>
                    <strong>{{ graphStatus?.latest_updated_at ? formatTime(graphStatus.latest_updated_at) : "暂无" }}</strong>
                  </div>
                </div>
                <div class="graph-command-actions">
                  <el-button :icon="Refresh" :loading="graphPreviewLoading" @click="loadGraphPreview">
                    刷新预览
                  </el-button>
                  <el-button
                    v-if="authStore.isAdmin"
                    type="primary"
                    :icon="Refresh"
                    :loading="graphBuilding"
                    @click="handleBuildGraph"
                  >
                    构建图谱
                  </el-button>
                </div>
              </div>

              <div v-if="graphBuildLogs.length > 0" class="graph-build-log">
                <div
                  v-for="(log, index) in graphBuildLogs"
                  :key="index"
                  class="graph-build-log-line"
                >
                  {{ log }}
                </div>
              </div>

              <div class="graph-layout">
                <div class="graph-canvas-shell">
                  <div class="graph-canvas-toolbar">
                    <el-input
                      v-model="graphNodeKeyword"
                      class="graph-node-search"
                      clearable
                      :prefix-icon="Search"
                      placeholder="搜索节点"
                    />
                    <div class="graph-canvas-actions">
                      <el-button @click="graphZoom = Math.max(0.7, graphZoom - 0.1)">-</el-button>
                      <span>{{ Math.round(graphZoom * 100) }}%</span>
                      <el-button @click="graphZoom = Math.min(1.5, graphZoom + 0.1)">+</el-button>
                      <el-button @click="resetGraphView">重置</el-button>
                      <el-button @click="expandAllGraph">展开全部</el-button>
                    </div>
                  </div>
                  <div class="graph-legend">
                    <span><i class="legend-entity" />实体索引节点</span>
                    <span><i class="legend-event" />事项节点</span>
                    <span><i class="legend-edge" />实体参与/索引事项</span>
                  </div>

                  <div v-loading="graphPreviewLoading" class="graph-canvas">
                    <svg
                      ref="graphSvgRef"
                      class="graph-svg"
                      :viewBox="`0 0 ${GRAPH_CANVAS_WIDTH} ${GRAPH_CANVAS_HEIGHT}`"
                      role="img"
                      aria-label="知识图谱预览"
                    >
                      <defs>
                        <pattern id="graph-grid" width="22" height="22" patternUnits="userSpaceOnUse">
                          <circle cx="1" cy="1" r="1" fill="#dce6f5" />
                        </pattern>
                        <marker id="graph-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                          <path d="M 0 0 L 10 5 L 0 10 z" fill="#a7b0c0" />
                        </marker>
                      </defs>
                      <rect :width="GRAPH_CANVAS_WIDTH" :height="GRAPH_CANVAS_HEIGHT" fill="url(#graph-grid)" />
                      <g :transform="`translate(${GRAPH_CENTER_X} ${GRAPH_CENTER_Y}) scale(${graphZoom}) translate(-${GRAPH_CENTER_X} -${GRAPH_CENTER_Y})`">
                        <g v-for="edge in graphCanvasEdges" :key="edge.id" class="graph-edge">
                          <path :d="graphEdgePath(edge)" marker-end="url(#graph-arrow)" />
                        </g>
                        <g
                          v-for="node in graphCanvasNodes"
                          :key="node.id"
                          class="graph-node"
                          :class="[
                            `graph-node-${node.type}`,
                            {
                              'graph-node-selected': selectedGraphNodeKey === node.id,
                              'graph-node-dragging': graphDragState?.id === node.id,
                              'graph-node-expanded': node.expanded,
                              'graph-node-root': node.root,
                            },
                          ]"
                          :transform="`translate(${node.x - node.width / 2} ${node.y - node.height / 2})`"
                          role="button"
                          tabindex="0"
                          @pointerdown="startGraphNodeDrag($event, node)"
                          @click="handleGraphNodeClick(node)"
                          @keyup.enter="handleGraphNodeClick(node)"
                        >
                          <title>{{ node.label }}</title>
                          <rect :width="node.width" :height="node.height" rx="7" />
                          <text x="14" :y="node.height / 2 + 1">{{ node.type === "entity" ? "◆" : "▣" }}</text>
                          <text
                            x="34"
                            :y="node.height / 2 - ((node.labelLines.length - 1) * GRAPH_NODE_LINE_HEIGHT) / 2 + 1"
                          >
                            <tspan
                              v-for="(line, lineIndex) in node.labelLines"
                              :key="`${node.id}-line-${lineIndex}`"
                              x="34"
                              :dy="lineIndex === 0 ? 0 : GRAPH_NODE_LINE_HEIGHT"
                            >
                              {{ line }}
                            </tspan>
                          </text>
                        </g>
                      </g>
                    </svg>

                    <div v-if="graphCanvasNodes.length === 0 && !graphPreviewLoading" class="graph-preview-empty">
                      <el-icon :size="42"><Search /></el-icon>
                      <h3>暂无可预览图谱</h3>
                      <p>{{ graphStatus?.schema_ready === false ? "请先执行数据库迁移并构建图谱。" : "构建图谱后可在这里查看实体、事件和关系。" }}</p>
                    </div>

                    <div v-if="graphCanvasNodes.length > 0" class="graph-minimap">
                      <svg :viewBox="`0 0 ${GRAPH_CANVAS_WIDTH} ${GRAPH_CANVAS_HEIGHT}`">
                        <line
                          v-for="edge in graphCanvasEdges"
                          :key="`mini-${edge.id}`"
                          :x1="edge.sourceNode.x"
                          :y1="edge.sourceNode.y"
                          :x2="edge.targetNode.x"
                          :y2="edge.targetNode.y"
                        />
                        <circle
                          v-for="node in graphCanvasNodes"
                          :key="`mini-${node.id}`"
                          :cx="node.x"
                          :cy="node.y"
                          :r="node.type === 'entity' ? 10 : 7"
                          :class="`mini-${node.type}`"
                        />
                      </svg>
                    </div>
                  </div>
                </div>

                <aside class="graph-side-panel">
                  <div v-loading="graphNodeDetailLoading" class="graph-detail-card">
                    <div class="graph-detail-header">
                      <div>
                        <span>知识详情</span>
                        <h3>{{ graphNodeDetailTitle }}</h3>
                      </div>
                      <el-button
                        v-if="selectedGraphNodeKey"
                        text
                        size="small"
                        @click="clearGraphNodeDetail"
                      >
                        清除
                      </el-button>
                    </div>

                    <div v-if="!selectedGraphNodeKey && !graphNodeDetailLoading" class="graph-detail-empty">
                      点击图谱节点查看对应知识。
                    </div>

                    <template v-else-if="graphNodeDetail">
                      <template v-if="graphNodeDetail.type === 'entity'">
                        <div class="graph-detail-meta">
                          <span>{{ graphNodeDetail.entity_type || "subject" }}</span>
                          <span>{{ graphNodeDetail.event_count }} 个关联事项</span>
                        </div>
                        <div
                          v-if="graphNodeDetail.description"
                          class="graph-detail-content graph-markdown-content"
                          v-html="renderGraphMarkdown(graphNodeDetail.description)"
                        />
                        <div class="graph-detail-events">
                          <button
                            v-for="event in graphAlignedDetailEvents"
                            :key="event.id"
                            type="button"
                            class="graph-detail-event-button"
                            :class="{ 'graph-detail-linked': event.inPreview }"
                            :disabled="!event.inPreview"
                            @click="event.inPreview && openGraphNodeFromDetail('event', event.id)"
                          >
                            <strong>{{ event.title }}</strong>
                            <span>{{ event.file_name || `文档 #${event.document_id}` }} · #{{ event.chunk_id + 1 }}</span>
                            <em v-if="event.summary || event.relation">{{ graphPlainText(event.summary || event.relation || "") }}</em>
                            <small v-if="!event.inPreview">未在当前图谱预览中</small>
                          </button>
                        </div>
                      </template>

                      <template v-else>
                        <div class="graph-detail-meta">
                          <span>{{ graphNodeDetail.file_name || `文档 #${graphNodeDetail.document_id}` }}</span>
                          <span>切片 #{{ graphNodeDetail.chunk_id + 1 }}</span>
                        </div>
                        <div
                          v-if="graphNodeDetail.summary"
                          class="graph-detail-content graph-markdown-content"
                          v-html="renderGraphMarkdown(graphNodeDetail.summary)"
                        />
                        <div
                          class="graph-detail-content graph-detail-source graph-markdown-content"
                          v-html="renderGraphMarkdown(graphNodeDetail.content)"
                        />
                        <div class="graph-detail-entities">
                          <button
                            v-for="entity in graphAlignedDetailEntities"
                            :key="entity.id"
                            type="button"
                            :class="{ 'graph-detail-linked': entity.inPreview }"
                            :disabled="!entity.inPreview"
                            @click="entity.inPreview && openGraphNodeFromDetail('entity', entity.id)"
                          >
                            {{ entity.name }}
                          </button>
                        </div>
                        <el-button
                          size="small"
                          class="graph-detail-source-button"
                          @click="openGraphDetailSource(graphNodeDetail)"
                        >
                          查看原文
                        </el-button>
                      </template>
                    </template>
                  </div>

                </aside>
              </div>
            </section>
          </el-tab-pane>
        </el-tabs>
      </section>
    </main>

    <el-dialog
      v-model="showFaqDialog"
      :title="editingFaq ? '编辑常见问题' : '新增常见问题'"
      width="760px"
      class="faq-dialog"
      destroy-on-close
      @closed="resetFaqForm"
    >
      <el-form label-position="top">
        <el-form-item label="标题">
          <el-input v-model="faqForm.title" maxlength="300" placeholder="请输入常见问题标题" />
        </el-form-item>
        <el-form-item label="相似问">
          <div class="similar-question-list">
            <div
              v-for="(_, index) in faqForm.similar_questions"
              :key="index"
              class="similar-question-row"
            >
              <el-input
                v-model="faqForm.similar_questions[index]"
                maxlength="300"
                placeholder="请输入相似问"
              />
              <el-button
                text
                :icon="Delete"
                @click="removeSimilarQuestion(index)"
              />
            </div>
            <el-button :icon="Plus" @click="addSimilarQuestion">新增相似问</el-button>
          </div>
        </el-form-item>
        <el-form-item label="答案">
          <div class="rich-text-wrap">
            <div class="rich-text-toolbar">
              <el-button size="small" @click="formatAnswer('bold')">B</el-button>
              <el-button size="small" @click="formatAnswer('insertUnorderedList')">列表</el-button>
              <el-button size="small" @click="formatAnswer('removeFormat')">清除格式</el-button>
            </div>
            <div
              ref="answerEditorRef"
              class="rich-text-editor"
              contenteditable="true"
              @input="handleAnswerInput"
              @blur="handleAnswerInput"
            />
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showFaqDialog = false">取消</el-button>
        <el-button
          type="primary"
          :loading="store.faqSaving"
          @click="handleSaveFaq"
        >
          保存
        </el-button>
      </template>
    </el-dialog>

    <el-drawer
      v-model="showChunksDrawer"
      :size="drawerSize"
      custom-class="chunks-drawer"
      destroy-on-close
    >
      <template #header>
        <div class="chunks-drawer-header">
          <h2>{{ selectedChunksDoc?.filename || "切片查看" }}</h2>
          <span>{{ store.chunks.length }} 个切片</span>
        </div>
      </template>

      <div class="chunks-toolbar">
        <el-button
          size="small"
          :icon="Document"
          :disabled="!selectedChunksDoc?.has_parsed_markdown"
          :loading="parsedMarkdownLoading"
          @click="previewParsedMarkdown"
        >
          预览 Markdown
        </el-button>
        <el-button
          size="small"
          :icon="Download"
          :disabled="!selectedChunksDoc?.has_parsed_markdown"
          :loading="parsedMarkdownDownloading"
          @click="downloadParsedMarkdown"
        >
          下载 Markdown
        </el-button>
        <el-button
          size="small"
          :icon="Refresh"
          :loading="chunksLoading"
          @click="refreshChunks"
        >
          刷新
        </el-button>
      </div>

      <div v-loading="chunksLoading" class="chunks-list">
        <div v-if="store.chunks.length === 0 && !chunksLoading" class="chunks-empty">
          <el-icon :size="40"><Tickets /></el-icon>
          <h3>暂无切片</h3>
          <p>请先完成文档解析后再查看切片。</p>
        </div>

        <el-collapse
          v-else
          v-model="activeChunkNames"
          class="chunks-collapse"
        >
          <el-collapse-item
            v-for="chunk in store.chunks"
            :key="chunk.id"
            :name="String(chunk.id)"
          >
            <template #title>
              <div class="chunk-collapse-title">
                <div class="chunk-title-meta">
                  <strong>#{{ chunk.chunk_index + 1 }}</strong>
                  <span>{{ chunk.chunk_content.length }} 字符</span>
                </div>
                <el-button
                  v-if="authStore.isAdmin"
                  size="small"
                  text
                  :icon="EditPen"
                  :disabled="editingChunkId === chunk.id"
                  @click.stop="startEditChunk(chunk)"
                >
                  编辑
                </el-button>
              </div>
            </template>
            <div v-if="editingChunkId === chunk.id" class="chunk-edit-panel">
              <el-input
                v-model="editingChunkContent"
                type="textarea"
                :autosize="{ minRows: 12, maxRows: 24 }"
                resize="vertical"
                placeholder="请输入切片内容"
              />
              <div class="chunk-edit-actions">
                <el-button
                  size="small"
                  @click="cancelEditChunk"
                >
                  取消
                </el-button>
                <el-button
                  size="small"
                  type="primary"
                  :loading="savingChunkId === chunk.id"
                  :disabled="!editingChunkContent.trim()"
                  @click="saveChunkEdit(chunk)"
                >
                  保存
                </el-button>
              </div>
            </div>
            <div
              v-else
              class="chunk-markdown-content"
              v-html="renderChunkContent(chunk.chunk_content)"
            />
          </el-collapse-item>
        </el-collapse>
      </div>
    </el-drawer>

    <el-dialog
      v-model="showParsedMarkdownDialog"
      :title="`${parsedMarkdownResult?.filename || selectedChunksDoc?.filename || '文档'} · Markdown 解析结果`"
      width="960px"
      class="parsed-markdown-dialog"
      destroy-on-close
    >
      <div v-if="parsedMarkdownResult" class="parsed-markdown-meta">
        <span>解析器：{{ parsedMarkdownResult.parse_engine || "未知" }}</span>
        <span v-if="parsedMarkdownResult.parse_model">模型：{{ parsedMarkdownResult.parse_model }}</span>
        <span v-if="parsedMarkdownResult.parse_version">版本：{{ parsedMarkdownResult.parse_version }}</span>
        <span v-if="parsedMarkdownResult.parsed_at">解析时间：{{ formatTime(parsedMarkdownResult.parsed_at) }}</span>
      </div>
      <div v-loading="parsedMarkdownLoading" class="parsed-markdown-preview">
        <div
          v-if="parsedMarkdownResult"
          class="chunk-markdown-content"
          v-html="parsedMarkdownHtml"
        />
        <div v-else-if="!parsedMarkdownLoading" class="chunks-empty">
          <el-icon :size="40"><Document /></el-icon>
          <h3>暂无 Markdown 解析结果</h3>
        </div>
      </div>
      <template #footer>
        <el-button @click="showParsedMarkdownDialog = false">关闭</el-button>
        <el-button
          type="primary"
          :icon="Download"
          :disabled="!parsedMarkdownResult"
          :loading="parsedMarkdownDownloading"
          @click="downloadParsedMarkdown"
        >
          下载 Markdown
        </el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="showPreviewDialog"
      :title="selectedPreviewDoc?.filename || '文件预览'"
      width="860px"
      class="preview-dialog"
      destroy-on-close
    >
      <div class="preview-frame-wrap">
        <div v-if="previewLoading" class="preview-loading-overlay">
          <div class="preview-loading-spinner" />
          <strong>正在加载文件预览</strong>
          <span>{{ previewLoadingHint }}</span>
        </div>
        <div v-else-if="previewLoadFailed" class="preview-error-overlay">
          <strong>预览加载失败</strong>
          <span>请稍后重试，或下载原文件查看。</span>
          <el-button
            v-if="selectedPreviewDoc"
            type="primary"
            :icon="Download"
            @click="downloadPreviewSource"
          >
            下载原文件
          </el-button>
        </div>
        <iframe
          v-if="previewUrl"
          class="preview-frame"
          :src="previewUrl"
          :title="selectedPreviewDoc?.filename || '文件预览'"
          @load="handlePreviewLoaded"
          @error="handlePreviewFailed"
        />
      </div>
    </el-dialog>

    <el-dialog
      v-model="showMarkdownCreateDialog"
      title="创建知识"
      width="840px"
      class="markdown-create-dialog"
      destroy-on-close
      @closed="resetMarkdownCreateForm"
    >
      <el-form class="markdown-create-form" label-position="top" @submit.prevent>
        <el-form-item label="知识名称">
          <el-input
            v-model="markdownCreateForm.title"
            maxlength="200"
            show-word-limit
            placeholder="请输入知识名称"
          />
        </el-form-item>
        <el-form-item label="Markdown 内容">
          <el-input
            v-model="markdownCreateForm.content"
            type="textarea"
            :autosize="{ minRows: 16, maxRows: 26 }"
            maxlength="5000000"
            placeholder="# 标题&#10;&#10;在这里直接编写 Markdown 知识内容"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showMarkdownCreateDialog = false">取消</el-button>
        <el-button
          type="primary"
          :loading="store.markdownSaving"
          @click="handleCreateMarkdownKnowledge"
        >
          保存
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, nextTick, onBeforeUnmount, onMounted, reactive, watch } from "vue";
import { useRouter, useRoute } from "vue-router";
import { ElMessage, ElMessageBox } from "element-plus";
import type { UploadRequestOptions } from "element-plus";
import { Marked } from "marked";
import DOMPurify from "dompurify";
import {
  Download,
  Delete,
  Document,
  Tickets,
  Refresh,
  EditPen,
  Search,
  Plus,
} from "@element-plus/icons-vue";
import { useKnowledgeStore } from "@/stores/knowledge";
import { useAuthStore } from "@/stores/auth";
import {
  buildKnowledgeGraph,
  getDocumentDownloadLink,
  getDocumentDownloadProxyUrl,
  getDocumentMarkdownDownloadUrl,
  getDocumentParsedMarkdown,
  getDocumentPreviewUrl,
  getFaqImportTemplateUrl,
  getKnowledgeGraphNodeDetail,
  getKnowledgeGraphPreview,
  getKnowledgeGraphStatus,
  getKnowledgeImagePreviewUrl,
  type ChunkItem,
  type DocumentItem,
  type DocumentMarkdownResult,
  type FaqKnowledgeItem,
  type KnowledgeGraphEntityRef,
  type KnowledgeGraphEventRef,
  type KnowledgeGraphNodeDetail,
  type KnowledgeGraphPreview,
  type KnowledgeGraphPreviewEdge,
  type KnowledgeGraphPreviewNode,
  type KnowledgeGraphStatus,
} from "@/api/knowledge";
import { apiUrl } from "@/config/api";

type GraphCanvasNode = KnowledgeGraphPreviewNode & {
  x: number;
  y: number;
  width: number;
  height: number;
  labelLines: string[];
  expanded: boolean;
  root: boolean;
};

type GraphCanvasEdge = KnowledgeGraphPreviewEdge & {
  sourceNode: GraphCanvasNode;
  targetNode: GraphCanvasNode;
};

type GraphNodePosition = {
  x: number;
  y: number;
};

type GraphDragState = {
  id: string;
  pointerId: number;
  offsetX: number;
  offsetY: number;
  startX: number;
  startY: number;
  moved: boolean;
};

const GRAPH_CANVAS_WIDTH = 1280;
const GRAPH_CANVAS_HEIGHT = 760;
const GRAPH_CENTER_X = GRAPH_CANVAS_WIDTH / 2;
const GRAPH_CENTER_Y = GRAPH_CANVAS_HEIGHT / 2;
const GRAPH_NODE_MIN_HEIGHT = 36;
const GRAPH_NODE_LINE_HEIGHT = 16;
const GRAPH_NODE_VERTICAL_PADDING = 8;
const GRAPH_NODE_ICON_WIDTH = 24;
const GRAPH_NODE_SAFE_GAP = 24;
const GRAPH_ROOT_ENTITY_LIMIT = 8;

const marked = new Marked();
const router = useRouter();
const route = useRoute();
const store = useKnowledgeStore();
const authStore = useAuthStore();

const kbId = computed(() => Number(route.params.id));
const currentKb = computed(() =>
  store.knowledgeBases.find((kb) => kb.id === kbId.value)
);
const searchKeyword = ref("");
const faqSearchKeyword = ref("");
const activeKnowledgeTab = ref("files");
const showFaqKnowledgeTab = false;
const showGraphKnowledgeTab = false;
const graphStatus = ref<KnowledgeGraphStatus | null>(null);
const graphPreview = ref<KnowledgeGraphPreview | null>(null);
const graphPreviewLoading = ref(false);
const graphBuildLogs = ref<string[]>([]);
const graphBuilding = ref(false);
const graphNodeKeyword = ref("");
const graphZoom = ref(1);
const selectedGraphNodeKey = ref("");
const graphNodeDetail = ref<KnowledgeGraphNodeDetail | null>(null);
const graphNodeDetailLoading = ref(false);
const graphSvgRef = ref<SVGSVGElement | null>(null);
const graphNodePositions = ref<Record<string, GraphNodePosition>>({});
const graphDragState = ref<GraphDragState | null>(null);
const suppressNextGraphClick = ref(false);
const expandedGraphEntityKeys = ref<Set<string>>(new Set());
const expandedGraphEventKeys = ref<Set<string>>(new Set());
const selectedDocuments = ref<DocumentItem[]>([]);
const selectedParseableDocuments = computed(() =>
  selectedDocuments.value.filter((doc) => doc.status === "uploaded" || doc.status === "failed")
);
const batchParseAllDisabled = computed(() =>
  store.batchParsing || store.documentTotal === 0
);
const uploadButtonText = computed(() => {
  if (!store.uploading) return "新增文件";
  return `上传 ${store.uploadCompleted}/${store.uploadTotal}`;
});
const showMarkdownCreateDialog = ref(false);
const markdownCreateForm = reactive({
  title: "",
  content: "",
});
const documentStatusStats = computed(() => {
  const counts = store.documentStatusCounts;
  const completed = counts.completed || 0;
  const unfinished = Math.max(0, store.documentTotal - completed);
  return [
    { key: "total", label: "全部", value: store.documentTotal },
    { key: "completed", label: "已完成", value: completed },
    { key: "unfinished", label: "未完成", value: unfinished },
    { key: "uploaded", label: "待解析", value: counts.uploaded || 0 },
    { key: "queued", label: "排队中", value: counts.queued || 0 },
    { key: "parsing", label: "解析中", value: counts.parsing || 0 },
    { key: "chunking", label: "切片中", value: counts.chunking || 0 },
    { key: "failed", label: "失败", value: counts.failed || 0 },
  ];
});
const graphVisibleNodes = computed(() => {
  const nodes = graphPreview.value?.nodes || [];
  const edges = graphPreview.value?.edges || [];
  const keyword = graphNodeKeyword.value.trim().toLowerCase();
  if (keyword) {
    const matchedIds = new Set<string>();
    for (const node of nodes) {
      const matched =
        node.label.toLowerCase().includes(keyword) ||
        (node.summary || "").toLowerCase().includes(keyword) ||
        (node.subtype || "").toLowerCase().includes(keyword);
      if (matched) matchedIds.add(node.id);
    }
    for (const edge of edges) {
      if (matchedIds.has(edge.source)) matchedIds.add(edge.target);
      if (matchedIds.has(edge.target)) matchedIds.add(edge.source);
    }
    return nodes.filter((node) => matchedIds.has(node.id));
  }

  const visibleIds = new Set(graphRootEntityKeys.value);
  for (const entityKey of expandedGraphEntityKeys.value) {
    visibleIds.add(entityKey);
    for (const edge of edges) {
      if (edge.source === entityKey) visibleIds.add(edge.target);
    }
  }
  for (const eventKey of expandedGraphEventKeys.value) {
    visibleIds.add(eventKey);
    for (const edge of edges) {
      if (edge.target === eventKey) visibleIds.add(edge.source);
    }
  }
  if (selectedGraphNodeKey.value && graphPreviewNodeIds.value.has(selectedGraphNodeKey.value)) {
    visibleIds.add(selectedGraphNodeKey.value);
  }
  return nodes.filter((node) => visibleIds.has(node.id));
});
const graphRootEntityKeys = computed(() => {
  return (graphPreview.value?.nodes || [])
    .filter((node) => node.type === "entity")
    .sort(
      (a, b) =>
        (b.count || 0) - (a.count || 0) ||
        (a.subtype || "").localeCompare(b.subtype || "") ||
        a.label.localeCompare(b.label)
    )
    .slice(0, GRAPH_ROOT_ENTITY_LIMIT)
    .map((node) => node.id);
});
const graphVisibleEdges = computed(() => {
  const visibleIds = new Set(graphVisibleNodes.value.map((node) => node.id));
  return (graphPreview.value?.edges || []).filter((edge) => {
    return (
      visibleIds.has(edge.source) &&
      visibleIds.has(edge.target)
    );
  });
});
const graphCanvasNodes = computed<GraphCanvasNode[]>(() => {
  const nodes = graphVisibleNodes.value;
  const layout = buildSafeGraphLayout(nodes, graphVisibleEdges.value);
  return layout.map((node) => {
    const customPosition = graphNodePositions.value[node.id];
    if (!customPosition) return node;
    return {
      ...node,
      x: clampGraphX(customPosition.x, node.width),
      y: clampGraphY(customPosition.y, node.height),
    };
  });
});
const graphCanvasEdges = computed<GraphCanvasEdge[]>(() => {
  const nodeMap = new Map(graphCanvasNodes.value.map((node) => [node.id, node]));
  return graphVisibleEdges.value
    .map((edge) => {
      const eventExpandsEntity =
        expandedGraphEventKeys.value.has(edge.target) &&
        !expandedGraphEntityKeys.value.has(edge.source);
      const sourceNode = nodeMap.get(eventExpandsEntity ? edge.target : edge.source);
      const targetNode = nodeMap.get(eventExpandsEntity ? edge.source : edge.target);
      if (!sourceNode || !targetNode) return null;
      return { ...edge, sourceNode, targetNode };
    })
    .filter((edge): edge is GraphCanvasEdge => Boolean(edge));
});
const graphPreviewNodeIds = computed(() => new Set((graphPreview.value?.nodes || []).map((node) => node.id)));
const graphNodeDetailTitle = computed(() => {
  if (!graphNodeDetail.value) {
    return selectedGraphNodeKey.value ? "加载中" : "未选择节点";
  }
  return graphNodeDetail.value.type === "entity"
    ? graphNodeDetail.value.name
    : graphNodeDetail.value.title;
});
const graphAlignedDetailEvents = computed<Array<KnowledgeGraphEventRef & { inPreview: boolean }>>(() => {
  if (graphNodeDetail.value?.type !== "entity") return [];
  return graphNodeDetail.value.events.map((event) => ({
    ...event,
    inPreview: graphPreviewNodeIds.value.has(graphNodeKey("event", event.id)),
  }));
});
const graphAlignedDetailEntities = computed<Array<KnowledgeGraphEntityRef & { inPreview: boolean }>>(() => {
  if (graphNodeDetail.value?.type !== "event") return [];
  return graphNodeDetail.value.entities.map((entity) => ({
    ...entity,
    inPreview: graphPreviewNodeIds.value.has(graphNodeKey("entity", entity.id)),
  }));
});

onMounted(async () => {
  if (store.knowledgeBases.length === 0) {
    await store.loadKnowledgeBases();
  }
  await store.loadDocuments(kbId.value);
  await store.loadFaqs(kbId.value);
  await loadGraphStatus();
});

onBeforeUnmount(() => {
  window.removeEventListener("pointermove", handleGraphNodeDrag);
  window.removeEventListener("pointerup", stopGraphNodeDrag);
  window.removeEventListener("pointercancel", stopGraphNodeDrag);
});

let searchTimer: ReturnType<typeof setTimeout> | null = null;

watch(searchKeyword, () => {
  if (searchTimer) {
    clearTimeout(searchTimer);
  }
  searchTimer = setTimeout(() => {
    void handleSearch();
  }, 300);
});

let faqSearchTimer: ReturnType<typeof setTimeout> | null = null;

watch(faqSearchKeyword, () => {
  if (faqSearchTimer) {
    clearTimeout(faqSearchTimer);
  }
  faqSearchTimer = setTimeout(() => {
    void handleFaqSearch();
  }, 300);
});

watch(graphVisibleNodes, (nodes) => {
  const visibleIds = new Set(nodes.map((node) => node.id));
  const nextPositions = Object.fromEntries(
    Object.entries(graphNodePositions.value).filter(([id]) => visibleIds.has(id))
  );
  if (Object.keys(nextPositions).length !== Object.keys(graphNodePositions.value).length) {
    graphNodePositions.value = nextPositions;
  }
});

watch(selectedGraphNodeKey, (nodeKey) => {
  if (!nodeKey || !graphPreviewNodeIds.value.has(nodeKey)) return;
  const visibleIds = new Set(graphVisibleNodes.value.map((node) => node.id));
  if (visibleIds.has(nodeKey)) return;
  const [nodeType] = nodeKey.split(":");
  graphNodeKeyword.value = "";
  if (nodeType === "entity") {
    expandedGraphEntityKeys.value = new Set(expandedGraphEntityKeys.value).add(nodeKey);
  } else if (nodeType === "event") {
    expandedGraphEventKeys.value = new Set(expandedGraphEventKeys.value).add(nodeKey);
  }
  graphNodePositions.value = {};
});

function handleKnowledgeTabChange() {
  if (activeKnowledgeTab.value === "faqs") {
    void store.loadFaqs(kbId.value);
  } else if (activeKnowledgeTab.value === "graph") {
    void loadGraphPreview();
  }
}

function graphNodeKey(nodeType: "entity" | "event", nodeId: number | string) {
  return `${nodeType}:${nodeId}`;
}

async function loadGraphStatus() {
  try {
    graphStatus.value = await getKnowledgeGraphStatus(kbId.value);
  } catch {
    graphStatus.value = null;
  }
}

async function loadGraphPreview() {
  graphPreviewLoading.value = true;
  try {
    const preview = await getKnowledgeGraphPreview(kbId.value, 100);
    graphPreview.value = preview;
    graphStatus.value = preview.status;
    initializeGraphExpansion(preview);
    const selectedNodeExists = Boolean(
      selectedGraphNodeKey.value &&
        preview.nodes.some((node) => node.id === selectedGraphNodeKey.value)
    );
    if (selectedGraphNodeKey.value && !selectedNodeExists) {
      clearGraphNodeDetail();
    }
    if (!selectedNodeExists) {
      await loadDefaultGraphNodeDetail(preview);
    }
  } catch {
    graphPreview.value = null;
    clearGraphNodeDetail();
    await loadGraphStatus();
  } finally {
    graphPreviewLoading.value = false;
  }
}

function initializeGraphExpansion(preview: KnowledgeGraphPreview) {
  const nodeIds = new Set(preview.nodes.map((node) => node.id));
  const validExpandedEntities = new Set(
    Array.from(expandedGraphEntityKeys.value).filter((id) => nodeIds.has(id))
  );
  const validExpandedEvents = new Set(
    Array.from(expandedGraphEventKeys.value).filter((id) => nodeIds.has(id))
  );
  if (validExpandedEntities.size === 0) {
    const firstRootEntity = [...preview.nodes]
      .filter((node) => node.type === "entity")
      .sort((a, b) => (b.count || 0) - (a.count || 0) || a.label.localeCompare(b.label))[0];
    if (firstRootEntity) validExpandedEntities.add(firstRootEntity.id);
  }
  expandedGraphEntityKeys.value = validExpandedEntities;
  expandedGraphEventKeys.value = validExpandedEvents;
}

async function loadDefaultGraphNodeDetail(preview: KnowledgeGraphPreview) {
  const firstChunkNode = [...preview.nodes]
    .filter((node) => node.type === "event")
    .sort(
      (a, b) =>
        (a.chunk_id || 0) - (b.chunk_id || 0) ||
        Number(a.raw_id || 0) - Number(b.raw_id || 0) ||
        a.label.localeCompare(b.label)
    )[0];
  if (!firstChunkNode) return;
  const nodeId = Number(firstChunkNode.raw_id);
  if (!Number.isFinite(nodeId)) return;
  graphNodeKeyword.value = "";
  expandedGraphEventKeys.value = new Set(expandedGraphEventKeys.value).add(firstChunkNode.id);
  graphNodePositions.value = {};
  await loadGraphNodeDetail("event", nodeId);
}

function expandAllGraph() {
  const nodes = graphPreview.value?.nodes || [];
  expandedGraphEntityKeys.value = new Set(nodes.filter((node) => node.type === "entity").map((node) => node.id));
  expandedGraphEventKeys.value = new Set(nodes.filter((node) => node.type === "event").map((node) => node.id));
  graphNodePositions.value = {};
}

async function handleBuildGraph() {
  if (!authStore.isAdmin || graphBuilding.value) return;
  graphBuilding.value = true;
  graphBuildLogs.value = [];
  try {
    await buildKnowledgeGraph(kbId.value, {
      onEvent: (event) => {
        if (event.message) {
          const progress = event.total
            ? ` (${event.processed || 0}/${event.total})`
            : "";
          graphBuildLogs.value = [...graphBuildLogs.value.slice(-8), `${event.message}${progress}`];
        }
        if (event.status) {
          graphStatus.value = event.status;
        }
      },
      onError: (error) => {
        graphBuildLogs.value = [...graphBuildLogs.value.slice(-8), error.message];
        ElMessage.error(error.message || "图谱构建失败");
      },
      onDone: () => {
        ElMessage.success("图谱构建完成");
      },
    });
    await loadGraphPreview();
  } catch {
    ElMessage.error("图谱构建失败");
  } finally {
    graphBuilding.value = false;
  }
}

function graphTextVisualWidth(text: string): number {
  return Array.from(text).reduce((sum, char) => {
    if (/[\u4e00-\u9fa5]/.test(char)) return sum + 13;
    if (/[A-Z0-9]/.test(char)) return sum + 8;
    if (/[a-z]/.test(char)) return sum + 7;
    if (/\s/.test(char)) return sum + 4;
    return sum + 7;
  }, 0);
}

function graphLabelVisualUnits(text: string): number {
  return Array.from(text).reduce((sum, char) => {
    if (/[\u4e00-\u9fa5]/.test(char)) return sum + 1;
    if (/[A-Z0-9]/.test(char)) return sum + 0.72;
    if (/[a-z]/.test(char)) return sum + 0.58;
    if (/\s/.test(char)) return sum + 0.35;
    return sum + 0.65;
  }, 0);
}

function graphLabelLines(node: KnowledgeGraphPreviewNode): string[] {
  const label = String(node.label || "").trim();
  if (!label) return [""];
  const maxUnits = node.type === "entity" ? 14 : 18;
  const lines: string[] = [];
  let current = "";
  let currentUnits = 0;
  for (const char of Array.from(label)) {
    const charUnits = graphLabelVisualUnits(char);
    if (current && currentUnits + charUnits > maxUnits) {
      lines.push(current);
      current = char.trimStart();
      currentUnits = graphLabelVisualUnits(current);
    } else {
      current += char;
      currentUnits += charUnits;
    }
  }
  if (current) lines.push(current);
  return lines.length > 0 ? lines : [label];
}

function nodeWidth(node: KnowledgeGraphPreviewNode): number {
  const lines = graphLabelLines(node);
  const textWidth = Math.max(...lines.map(graphTextVisualWidth), 0);
  const minWidth = node.type === "entity" ? 150 : 214;
  return Math.max(minWidth, Math.ceil(textWidth + GRAPH_NODE_ICON_WIDTH + 28));
}

function nodeHeight(node: KnowledgeGraphPreviewNode): number {
  const lines = graphLabelLines(node);
  return Math.max(
    GRAPH_NODE_MIN_HEIGHT,
    GRAPH_NODE_VERTICAL_PADDING * 2 + lines.length * GRAPH_NODE_LINE_HEIGHT
  );
}

function clampGraphX(x: number, width: number): number {
  const margin = width / 2 + 24;
  return Math.max(margin, Math.min(GRAPH_CANVAS_WIDTH - margin, x));
}

function clampGraphY(y: number, height = GRAPH_NODE_MIN_HEIGHT): number {
  const margin = height / 2 + 24;
  return Math.max(margin, Math.min(GRAPH_CANVAS_HEIGHT - margin, y));
}

function initialGraphNodePosition(
  node: KnowledgeGraphPreviewNode,
  index: number,
  total: number,
  connectedCount: number
): GraphNodePosition {
  const angle = -Math.PI / 2 + (Math.PI * 2 * index) / Math.max(total, 1);
  const typeRadius = node.type === "entity" ? 150 : 300;
  const degreeRadius = Math.min(90, connectedCount * 8);
  const radiusX = typeRadius + degreeRadius + (index % 3) * 18;
  const radiusY = node.type === "entity" ? 116 + degreeRadius * 0.36 : 215 + degreeRadius * 0.28;
  return {
    x: GRAPH_CENTER_X + Math.cos(angle) * radiusX,
    y: GRAPH_CENTER_Y + Math.sin(angle) * radiusY,
  };
}

function buildSafeGraphLayout(
  nodes: KnowledgeGraphPreviewNode[],
  edges: KnowledgeGraphPreviewEdge[]
): GraphCanvasNode[] {
  if (nodes.length === 0) return [];

  const visibleIds = new Set(nodes.map((node) => node.id));
  const visibleEdges = edges.filter((edge) => visibleIds.has(edge.source) && visibleIds.has(edge.target));
  const degreeMap = new Map<string, number>();
  for (const edge of visibleEdges) {
    degreeMap.set(edge.source, (degreeMap.get(edge.source) || 0) + 1);
    degreeMap.set(edge.target, (degreeMap.get(edge.target) || 0) + 1);
  }

  const sortedNodes = [...nodes].sort((a, b) => {
    const degreeDiff = (degreeMap.get(b.id) || 0) - (degreeMap.get(a.id) || 0);
    if (degreeDiff !== 0) return degreeDiff;
    if (a.type !== b.type) return a.type === "entity" ? -1 : 1;
    return a.label.localeCompare(b.label);
  });
  const positionMap = new Map<string, GraphNodePosition>();
  sortedNodes.forEach((node, index) => {
    const position = initialGraphNodePosition(node, index, sortedNodes.length, degreeMap.get(node.id) || 0);
    positionMap.set(node.id, {
      x: clampGraphX(position.x, nodeWidth(node)),
      y: clampGraphY(position.y, nodeHeight(node)),
    });
  });

  const nodeMap = new Map(sortedNodes.map((node) => [node.id, node]));
  for (let iteration = 0; iteration < 72; iteration += 1) {
    const deltas = new Map<string, GraphNodePosition>();
    for (const node of sortedNodes) {
      deltas.set(node.id, { x: 0, y: 0 });
    }

    for (let i = 0; i < sortedNodes.length; i += 1) {
      const a = sortedNodes[i];
      const aPosition = positionMap.get(a.id);
      if (!aPosition) continue;
      for (let j = i + 1; j < sortedNodes.length; j += 1) {
        const b = sortedNodes[j];
        const bPosition = positionMap.get(b.id);
        if (!bPosition) continue;
        const dx = bPosition.x - aPosition.x || 0.01;
        const dy = bPosition.y - aPosition.y || 0.01;
        const distance = Math.max(1, Math.hypot(dx, dy));
        const minDistance = (nodeWidth(a) + nodeWidth(b)) / 2 + GRAPH_NODE_SAFE_GAP;
        if (distance >= minDistance) continue;

        const push = (minDistance - distance) * 0.028;
        const pushX = (dx / distance) * push;
        const pushY = (dy / distance) * push;
        const deltaA = deltas.get(a.id);
        const deltaB = deltas.get(b.id);
        if (deltaA && deltaB) {
          deltaA.x -= pushX;
          deltaA.y -= pushY;
          deltaB.x += pushX;
          deltaB.y += pushY;
        }
      }
    }

    for (const edge of visibleEdges) {
      const source = nodeMap.get(edge.source);
      const target = nodeMap.get(edge.target);
      const sourcePosition = positionMap.get(edge.source);
      const targetPosition = positionMap.get(edge.target);
      if (!source || !target || !sourcePosition || !targetPosition) continue;

      const dx = targetPosition.x - sourcePosition.x || 0.01;
      const dy = targetPosition.y - sourcePosition.y || 0.01;
      const distance = Math.max(1, Math.hypot(dx, dy));
      const desired = source.type === target.type ? 260 : 220;
      const pull = (distance - desired) * 0.006;
      const pullX = (dx / distance) * pull;
      const pullY = (dy / distance) * pull;
      const sourceDelta = deltas.get(edge.source);
      const targetDelta = deltas.get(edge.target);
      if (sourceDelta && targetDelta) {
        sourceDelta.x += pullX;
        sourceDelta.y += pullY;
        targetDelta.x -= pullX;
        targetDelta.y -= pullY;
      }
    }

    for (const node of sortedNodes) {
      const position = positionMap.get(node.id);
      const delta = deltas.get(node.id);
      if (!position || !delta) continue;
      const centerPull = node.type === "entity" ? 0.012 : 0.004;
      const nextX = position.x + delta.x + (GRAPH_CENTER_X - position.x) * centerPull;
      const nextY = position.y + delta.y + (GRAPH_CENTER_Y - position.y) * centerPull;
      positionMap.set(node.id, {
        x: clampGraphX(nextX, nodeWidth(node)),
        y: clampGraphY(nextY, nodeHeight(node)),
      });
    }
  }

  const placedNodes: Array<{ id: string; x: number; y: number; width: number; height: number }> = [];
  for (const node of sortedNodes) {
    const desired = positionMap.get(node.id) || { x: GRAPH_CENTER_X, y: GRAPH_CENTER_Y };
    const width = nodeWidth(node);
    const height = nodeHeight(node);
    const candidates: GraphNodePosition[] = [
      {
        x: clampGraphX(desired.x, width),
        y: clampGraphY(desired.y, height),
      },
    ];

    for (let ring = 1; ring <= 18; ring += 1) {
      const angleCount = 10 + ring * 4;
      const radius = ring * 34;
      for (let index = 0; index < angleCount; index += 1) {
        const angle = -Math.PI / 2 + (Math.PI * 2 * index) / angleCount + ring * 0.17;
        candidates.push({
          x: clampGraphX(desired.x + Math.cos(angle) * radius, width),
          y: clampGraphY(desired.y + Math.sin(angle) * radius, height),
        });
      }
    }

    for (
      let y = height / 2 + 24;
      y <= GRAPH_CANVAS_HEIGHT - height / 2 - 24;
      y += height + GRAPH_NODE_SAFE_GAP
    ) {
      for (
        let x = width / 2 + 24;
        x <= GRAPH_CANVAS_WIDTH - width / 2 - 24;
        x += width + GRAPH_NODE_SAFE_GAP
      ) {
        candidates.push({ x, y });
      }
    }

    let bestPosition = candidates[0];
    let bestScore = Number.POSITIVE_INFINITY;
    for (const candidate of candidates) {
      const overlaps = placedNodes.some((placedNode) => {
        return (
          Math.abs(candidate.x - placedNode.x) < (width + placedNode.width) / 2 + GRAPH_NODE_SAFE_GAP &&
          Math.abs(candidate.y - placedNode.y) < (height + placedNode.height) / 2 + GRAPH_NODE_SAFE_GAP
        );
      });
      if (overlaps) continue;
      const desiredDistance = Math.hypot(candidate.x - desired.x, candidate.y - desired.y);
      const centerDistance = Math.hypot(candidate.x - GRAPH_CENTER_X, candidate.y - GRAPH_CENTER_Y);
      const score = desiredDistance + centerDistance * 0.08;
      if (score < bestScore) {
        bestScore = score;
        bestPosition = candidate;
      }
    }

    positionMap.set(node.id, bestPosition);
    placedNodes.push({ id: node.id, x: bestPosition.x, y: bestPosition.y, width, height });
  }

  return nodes.map((node) => {
    const position = positionMap.get(node.id) || { x: GRAPH_CENTER_X, y: GRAPH_CENTER_Y };
    return {
      ...node,
      x: position.x,
      y: position.y,
      width: nodeWidth(node),
      height: nodeHeight(node),
      labelLines: graphLabelLines(node),
      expanded: node.type === "entity"
        ? expandedGraphEntityKeys.value.has(node.id)
        : expandedGraphEventKeys.value.has(node.id),
      root: node.type === "entity" && graphRootEntityKeys.value.includes(node.id),
    };
  });
}

function graphEdgePath(edge: GraphCanvasEdge): string {
  const sx = edge.sourceNode.x;
  const sy = edge.sourceNode.y;
  const tx = edge.targetNode.x;
  const ty = edge.targetNode.y;
  const mx = (sx + tx) / 2;
  return `M ${sx} ${sy} C ${mx} ${sy}, ${mx} ${ty}, ${tx} ${ty}`;
}

function resetGraphView() {
  graphZoom.value = 1;
  graphNodeKeyword.value = "";
  graphNodePositions.value = {};
  expandedGraphEntityKeys.value = new Set();
  expandedGraphEventKeys.value = new Set();
  if (graphPreview.value) {
    initializeGraphExpansion(graphPreview.value);
  }
  clearGraphNodeDetail();
}

function graphPointerToCanvas(event: PointerEvent): GraphNodePosition | null {
  const svg = graphSvgRef.value;
  if (!svg) return null;
  const matrix = svg.getScreenCTM();
  if (!matrix) return null;
  const point = svg.createSVGPoint();
  point.x = event.clientX;
  point.y = event.clientY;
  const viewPoint = point.matrixTransform(matrix.inverse());
  return {
    x: GRAPH_CENTER_X + (viewPoint.x - GRAPH_CENTER_X) / graphZoom.value,
    y: GRAPH_CENTER_Y + (viewPoint.y - GRAPH_CENTER_Y) / graphZoom.value,
  };
}

function enforceGraphNodeSpacing(draggedNodeId: string) {
  const nodes = graphCanvasNodes.value;
  if (!nodes.some((node) => node.id === draggedNodeId)) return;

  const nodeMap = new Map(nodes.map((node) => [node.id, node]));
  const nextPositions: Record<string, GraphNodePosition> = Object.fromEntries(
    nodes.map((node) => [node.id, { x: node.x, y: node.y }])
  );

  for (let iteration = 0; iteration < 48; iteration += 1) {
    let changed = false;
    for (let i = 0; i < nodes.length; i += 1) {
      const a = nodes[i];
      const aPosition = nextPositions[a.id];
      if (!aPosition) continue;
      for (let j = i + 1; j < nodes.length; j += 1) {
        const b = nodes[j];
        const bPosition = nextPositions[b.id];
        if (!bPosition) continue;

        const overlapX = (a.width + b.width) / 2 + GRAPH_NODE_SAFE_GAP - Math.abs(bPosition.x - aPosition.x);
        const overlapY = (a.height + b.height) / 2 + GRAPH_NODE_SAFE_GAP - Math.abs(bPosition.y - aPosition.y);
        if (overlapX <= 0 || overlapY <= 0) continue;

        changed = true;
        const dx = bPosition.x - aPosition.x || (j % 2 === 0 ? 1 : -1);
        const dy = bPosition.y - aPosition.y || (j % 3 === 0 ? 1 : -1);
        const moveX = overlapX < overlapY;
        const direction = moveX ? (dx > 0 ? 1 : -1) : (dy > 0 ? 1 : -1);
        const push = (moveX ? overlapX : overlapY) / (a.id === draggedNodeId || b.id === draggedNodeId ? 1 : 2) + 1;

        if (a.id !== draggedNodeId) {
          if (moveX) {
            aPosition.x = clampGraphX(aPosition.x - direction * push, a.width);
          } else {
            aPosition.y = clampGraphY(aPosition.y - direction * push, a.height);
          }
        }
        if (b.id !== draggedNodeId) {
          if (moveX) {
            bPosition.x = clampGraphX(bPosition.x + direction * push, b.width);
          } else {
            bPosition.y = clampGraphY(bPosition.y + direction * push, b.height);
          }
        }
      }
    }
    if (!changed) break;
  }

  graphNodePositions.value = Object.fromEntries(
    Object.entries(nextPositions).map(([id, position]) => {
      const node = nodeMap.get(id);
      return [
        id,
        {
          x: clampGraphX(position.x, node?.width || 150),
          y: clampGraphY(position.y, node?.height || GRAPH_NODE_MIN_HEIGHT),
        },
      ];
    })
  );
}

function startGraphNodeDrag(event: PointerEvent, node: GraphCanvasNode) {
  if (event.button !== 0) return;
  const point = graphPointerToCanvas(event);
  if (!point) return;
  graphDragState.value = {
    id: node.id,
    pointerId: event.pointerId,
    offsetX: point.x - node.x,
    offsetY: point.y - node.y,
    startX: point.x,
    startY: point.y,
    moved: false,
  };
  window.addEventListener("pointermove", handleGraphNodeDrag);
  window.addEventListener("pointerup", stopGraphNodeDrag);
  window.addEventListener("pointercancel", stopGraphNodeDrag);
}

function handleGraphNodeDrag(event: PointerEvent) {
  const dragState = graphDragState.value;
  if (!dragState || event.pointerId !== dragState.pointerId) return;
  const point = graphPointerToCanvas(event);
  if (!point) return;

  const node = graphCanvasNodes.value.find((candidate) => candidate.id === dragState.id);
  if (!node) return;
  const movedDistance = Math.hypot(point.x - dragState.startX, point.y - dragState.startY);
  if (movedDistance > 4) {
    dragState.moved = true;
  }

  graphNodePositions.value = {
    ...graphNodePositions.value,
    [node.id]: {
      x: clampGraphX(point.x - dragState.offsetX, node.width),
      y: clampGraphY(point.y - dragState.offsetY, node.height),
    },
  };
  enforceGraphNodeSpacing(node.id);
}

function stopGraphNodeDrag(event: PointerEvent) {
  const dragState = graphDragState.value;
  if (dragState && event.pointerId === dragState.pointerId && dragState.moved) {
    suppressNextGraphClick.value = true;
    window.setTimeout(() => {
      suppressNextGraphClick.value = false;
    }, 0);
  }
  graphDragState.value = null;
  window.removeEventListener("pointermove", handleGraphNodeDrag);
  window.removeEventListener("pointerup", stopGraphNodeDrag);
  window.removeEventListener("pointercancel", stopGraphNodeDrag);
}

async function handleGraphNodeClick(node: GraphCanvasNode) {
  if (suppressNextGraphClick.value) {
    suppressNextGraphClick.value = false;
    return;
  }
  toggleGraphNodeExpansion(node);
  await loadGraphNodeDetail(node.type, node.raw_id);
}

function toggleGraphNodeExpansion(node: GraphCanvasNode) {
  if (graphNodeKeyword.value.trim()) return;
  if (node.type === "entity") {
    const next = new Set(expandedGraphEntityKeys.value);
    if (next.has(node.id)) {
      next.delete(node.id);
      const relatedEventIds = new Set(
        (graphPreview.value?.edges || [])
          .filter((edge) => edge.source === node.id)
          .map((edge) => edge.target)
      );
      expandedGraphEventKeys.value = new Set(
        Array.from(expandedGraphEventKeys.value).filter((eventId) => !relatedEventIds.has(eventId))
      );
    } else {
      next.add(node.id);
    }
    expandedGraphEntityKeys.value = next;
    graphNodePositions.value = {};
    return;
  }

  const next = new Set(expandedGraphEventKeys.value);
  if (next.has(node.id)) {
    next.delete(node.id);
  } else {
    next.add(node.id);
  }
  expandedGraphEventKeys.value = next;
  graphNodePositions.value = {};
}

async function loadGraphNodeDetail(nodeType: "entity" | "event", nodeId: number) {
  selectedGraphNodeKey.value = graphNodeKey(nodeType, nodeId);
  graphNodeDetailLoading.value = true;
  try {
    graphNodeDetail.value = await getKnowledgeGraphNodeDetail(kbId.value, nodeType, nodeId);
  } catch {
    graphNodeDetail.value = null;
    selectedGraphNodeKey.value = "";
    ElMessage.error("节点知识详情加载失败");
  } finally {
    graphNodeDetailLoading.value = false;
  }
}

async function openGraphNodeFromDetail(nodeType: "entity" | "event", nodeId: number) {
  const nodeKey = graphNodeKey(nodeType, nodeId);
  graphNodeKeyword.value = "";
  if (nodeType === "entity") {
    expandedGraphEntityKeys.value = new Set(expandedGraphEntityKeys.value).add(nodeKey);
  } else {
    expandedGraphEventKeys.value = new Set(expandedGraphEventKeys.value).add(nodeKey);
  }
  graphNodePositions.value = {};
  await loadGraphNodeDetail(nodeType, nodeId);
}

function clearGraphNodeDetail() {
  selectedGraphNodeKey.value = "";
  graphNodeDetail.value = null;
}

function renderGraphMarkdown(content: string): string {
  const raw = marked.parse(rewriteChunkImageUrls(content || "")) as string;
  return DOMPurify.sanitize(raw, {
    ADD_ATTR: ["target", "rel", "loading"],
  });
}

function graphPlainText(content: string): string {
  const text = (content || "").replace(/[#>*_`|[\]()]/g, " ").replace(/\s+/g, " ").trim();
  return text.length > 120 ? `${text.slice(0, 120)}...` : text;
}

function openGraphDetailSource(detail: KnowledgeGraphNodeDetail) {
  if (detail.type !== "event") return;
  const doc = store.documents.find((candidate) => candidate.id === detail.document_id);
  if (doc) {
    previewFile(doc);
    return;
  }
  window.open(apiUrl(`/knowledge/public/documents/${detail.document_id}/original`), "_blank");
}

async function handleSearch() {
  selectedDocuments.value = [];
  try {
    await store.loadDocuments(
      kbId.value,
      1,
      store.documentPageSize,
      searchKeyword.value
    );
  } catch {
    ElMessage.error("文件列表加载失败");
  }
}

async function handleFaqSearch() {
  try {
    await store.loadFaqs(
      kbId.value,
      1,
      store.faqPageSize,
      faqSearchKeyword.value
    );
  } catch {
    ElMessage.error("常见问题加载失败");
  }
}

async function handleFaqPageChange(page: number) {
  try {
    await store.loadFaqs(kbId.value, page, store.faqPageSize);
  } catch {
    ElMessage.error("常见问题加载失败");
  }
}

async function handleFaqPageSizeChange(pageSize: number) {
  try {
    await store.loadFaqs(kbId.value, 1, pageSize);
  } catch {
    ElMessage.error("常见问题加载失败");
  }
}

async function handlePageChange(page: number) {
  selectedDocuments.value = [];
  try {
    await store.loadDocuments(kbId.value, page, store.documentPageSize);
  } catch {
    ElMessage.error("文件列表加载失败");
  }
}

async function handlePageSizeChange(pageSize: number) {
  selectedDocuments.value = [];
  try {
    await store.loadDocuments(kbId.value, 1, pageSize);
  } catch {
    ElMessage.error("文件列表加载失败");
  }
}

function statusLabel(status: string): string {
  const map: Record<string, string> = {
    uploaded: "待解析",
    uploading: "上传中",
    queued: "排队中",
    processing: "处理中",
    parsing: "解析中",
    chunking: "切片中",
    completed: "成功",
    failed: "失败",
  };
  return map[status] || status;
}

function isParseBusy(doc: DocumentItem): boolean {
  return store.isDocumentParseBusy(doc);
}

function asDocumentItem(row: unknown): DocumentItem {
  return row as DocumentItem;
}

function asFaqItem(row: unknown): FaqKnowledgeItem {
  return row as FaqKnowledgeItem;
}

function faqAnswerPreview(answer: string): string {
  const wrapper = document.createElement("div");
  wrapper.innerHTML = DOMPurify.sanitize(answer || "");
  return (wrapper.textContent || "").replace(/\s+/g, " ").trim() || "无";
}

function canViewChunks(doc: DocumentItem): boolean {
  return (doc.status === "completed" && doc.chunk_count > 0) || doc.has_parsed_markdown;
}

function isDocumentSelectable(row: DocumentItem): boolean {
  return row.status === "uploaded" || row.status === "failed";
}

function handleSelectionChange(rows: DocumentItem[]) {
  selectedDocuments.value = rows;
}

function fileTypeLabel(fileType: string): string {
  return fileType.replace(/^\./, "").toUpperCase() || "文件";
}

function formatTime(iso: string): string {
  const date = new Date(iso);
  const parts = new Intl.DateTimeFormat("en-GB", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).formatToParts(date);
  const partMap = Object.fromEntries(parts.map((part) => [part.type, part.value]));
  return `${partMap.year}年${partMap.month}月${partMap.day}日 ${partMap.hour}:${partMap.minute}:${partMap.second}`;
}

let pendingUploadFiles: File[] = [];
let uploadFlushTimer: ReturnType<typeof setTimeout> | null = null;

function handleQueuedUpload(options: UploadRequestOptions): Promise<void> {
  if (!authStore.isAdmin) return Promise.resolve();
  pendingUploadFiles.push(options.file as File);
  if (uploadFlushTimer) return Promise.resolve();

  uploadFlushTimer = setTimeout(async () => {
    uploadFlushTimer = null;
    const files = pendingUploadFiles;
    pendingUploadFiles = [];
    if (files.length === 0) return;

    try {
      const result = await store.uploadDocumentsBatch(kbId.value, files, 3);
      const success = result.completed - result.failed;
      if (result.failed > 0) {
        ElMessage.warning(`上传完成：成功 ${success} 个，失败 ${result.failed} 个`);
      } else {
        ElMessage.success(`已上传 ${success} 个文件，等待解析`);
      }
    } catch {
      ElMessage.error("批量上传失败");
    }
  }, 0);
  return Promise.resolve();
}

function openMarkdownCreateDialog() {
  if (!authStore.isAdmin) return;
  showMarkdownCreateDialog.value = true;
}

function resetMarkdownCreateForm() {
  markdownCreateForm.title = "";
  markdownCreateForm.content = "";
}

async function handleCreateMarkdownKnowledge() {
  if (!authStore.isAdmin) return;
  const title = markdownCreateForm.title.trim();
  const content = markdownCreateForm.content.trim();
  if (!title) {
    ElMessage.warning("请输入知识名称");
    return;
  }
  if (!content) {
    ElMessage.warning("请输入 Markdown 内容");
    return;
  }

  try {
    await store.createMarkdownDocument(kbId.value, { title, content });
    ElMessage.success("知识已创建，等待解析");
    showMarkdownCreateDialog.value = false;
  } catch {
    ElMessage.error("创建知识失败");
  }
}

async function handleParseDoc(doc: DocumentItem) {
  if (!authStore.isAdmin) return;
  if (isParseBusy(doc)) return;
  try {
    await store.parseDocument(kbId.value, doc.id);
    ElMessage.success("已提交解析");
  } catch {
    ElMessage.error("解析提交失败");
  }
}

async function handleParseAll() {
  if (!authStore.isAdmin || batchParseAllDisabled.value) return;
  try {
    const result = await store.parseDocumentsBatch(kbId.value);
    ElMessage.success(`已提交 ${result.queued} 个解析任务`);
  } catch {
    ElMessage.error("批量解析提交失败");
  }
}

async function handleParseSelected() {
  if (!authStore.isAdmin || selectedParseableDocuments.value.length === 0) return;
  try {
    const ids = selectedParseableDocuments.value.map((doc) => doc.id);
    const result = await store.parseDocumentsBatch(kbId.value, ids);
    ElMessage.success(`已提交 ${result.queued} 个解析任务`);
  } catch {
    ElMessage.error("批量解析提交失败");
  }
}

async function handleDeleteDoc(doc: DocumentItem) {
  if (!authStore.isAdmin) return;
  try {
    await ElMessageBox.confirm(`确定要删除文件"${doc.filename}"吗？`, "确认删除", {
      type: "warning",
      confirmButtonText: "删除",
      cancelButtonText: "取消",
    });
    await store.removeDocument(kbId.value, doc.id);
    ElMessage.success("删除成功");
  } catch {
    // cancelled
  }
}

const showFaqDialog = ref(false);
const editingFaq = ref<FaqKnowledgeItem | null>(null);
const answerEditorRef = ref<HTMLDivElement | null>(null);
const faqForm = reactive({
  title: "",
  answer: "",
  similar_questions: [] as string[],
});

function resetFaqForm() {
  editingFaq.value = null;
  faqForm.title = "";
  faqForm.answer = "";
  faqForm.similar_questions = [];
  if (answerEditorRef.value) {
    answerEditorRef.value.innerHTML = "";
  }
}

async function openFaqDialog(faq?: FaqKnowledgeItem) {
  editingFaq.value = faq || null;
  faqForm.title = faq?.title || "";
  faqForm.answer = faq?.answer || "";
  faqForm.similar_questions = faq ? [...faq.similar_questions] : [""];
  showFaqDialog.value = true;
  await nextTick();
  if (answerEditorRef.value) {
    answerEditorRef.value.innerHTML = DOMPurify.sanitize(faqForm.answer);
  }
}

function handleAnswerInput() {
  faqForm.answer = answerEditorRef.value?.innerHTML || "";
}

function formatAnswer(command: string) {
  answerEditorRef.value?.focus();
  document.execCommand(command);
  handleAnswerInput();
}

function addSimilarQuestion() {
  faqForm.similar_questions.push("");
}

function removeSimilarQuestion(index: number) {
  faqForm.similar_questions.splice(index, 1);
}

async function handleSaveFaq() {
  if (!authStore.isAdmin) return;
  handleAnswerInput();
  const title = faqForm.title.trim();
  const answer = faqForm.answer.trim();
  if (!title) {
    ElMessage.warning("请输入标题");
    return;
  }
  if (!faqAnswerPreview(answer)) {
    ElMessage.warning("请输入答案");
    return;
  }

  const payload = {
    title,
    answer,
    similar_questions: faqForm.similar_questions
      .map((item) => item.trim())
      .filter(Boolean),
  };

  try {
    if (editingFaq.value) {
      await store.updateFaq(kbId.value, editingFaq.value.id, payload);
      ElMessage.success("常见问题已更新");
    } else {
      await store.createFaq(kbId.value, payload);
      ElMessage.success("常见问题已新增");
    }
    showFaqDialog.value = false;
  } catch {
    ElMessage.error("常见问题保存失败");
  }
}

async function handleDeleteFaq(faq: FaqKnowledgeItem) {
  if (!authStore.isAdmin) return;
  try {
    await ElMessageBox.confirm(`确定要删除常见问题"${faq.title}"吗？`, "确认删除", {
      type: "warning",
      confirmButtonText: "删除",
      cancelButtonText: "取消",
    });
    await store.removeFaq(kbId.value, faq.id);
    ElMessage.success("删除成功");
  } catch {
    // cancelled
  }
}

function downloadFaqTemplate() {
  window.open(getFaqImportTemplateUrl(kbId.value), "_blank");
}

async function handleFaqImport(options: UploadRequestOptions): Promise<void> {
  if (!authStore.isAdmin) return;
  const file = options.file as File;
  try {
    const result = await store.importFaqs(kbId.value, file);
    if (result.failed > 0) {
      ElMessage.warning(`导入完成：成功 ${result.imported} 条，失败 ${result.failed} 条`);
      if (result.errors.length > 0) {
        await ElMessageBox.alert(result.errors.join("\n"), "导入失败明细", {
          confirmButtonText: "知道了",
        });
      }
    } else {
      ElMessage.success(`已导入 ${result.imported} 条常见问题`);
    }
  } catch {
    ElMessage.error("常见问题导入失败");
  }
}

async function downloadFile(doc: DocumentItem) {
  try {
    const result = await getDocumentDownloadLink(kbId.value, doc.id);
    const downloadUrl = result.public_url || result.url || doc.minio_url || "";
    const proxyUrl = result.proxy_url
      ? withApiToken(apiUrl(result.proxy_url.replace(/^\/api/, "")))
      : getDocumentDownloadProxyUrl(kbId.value, doc.id);
    const filename = result.filename || doc.filename || "download";
    const blob = await fetchDownloadBlob(downloadUrl, proxyUrl);
    triggerBrowserDownload(blob, filename);
  } catch (error) {
    console.error(error);
    ElMessage.error("文件下载失败，请确认 MinIO 文件地址或后端代理可访问");
  }
}

async function fetchDownloadBlob(downloadUrl: string, proxyUrl: string): Promise<Blob> {
  if (!downloadUrl) {
    return fetchBlobFromUrl(proxyUrl);
  }

  if (shouldUseProxyDownload(downloadUrl)) {
    return fetchBlobFromUrl(proxyUrl);
  }

  try {
    return await fetchBlobFromUrl(downloadUrl);
  } catch (error) {
    console.warn("MinIO direct download failed, retrying with proxy", error);
    return fetchBlobFromUrl(proxyUrl);
  }
}

async function fetchBlobFromUrl(url: string): Promise<Blob> {
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`文件下载失败：${response.status}`);
  }
  return response.blob();
}

function shouldUseProxyDownload(url: string) {
  try {
    const target = new URL(url, window.location.href);
    return window.location.protocol === "https:" && target.protocol === "http:";
  } catch {
    return false;
  }
}

function withApiToken(url: string): string {
  const token = localStorage.getItem("token");
  if (!token) return url;
  const separator = url.includes("?") ? "&" : "?";
  return `${url}${separator}token=${encodeURIComponent(token)}`;
}

function triggerBrowserDownload(blob: Blob, filename: string) {
  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = filename || "download";
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 0);
}

function downloadPreviewSource() {
  if (!selectedPreviewDoc.value) return;
  downloadFile(selectedPreviewDoc.value);
}

function isPreviewableDocument(doc: DocumentItem): boolean {
  const ext = (doc.file_type || doc.filename.split(".").pop() || "").replace(/^\./, "").toLowerCase();
  return ["pdf", "txt", "md", "markdown", "png", "jpg", "jpeg", "gif", "bmp", "webp", "tif", "tiff"].includes(ext);
}

const showPreviewDialog = ref(false);
const selectedPreviewDoc = ref<DocumentItem | null>(null);
const previewLoading = ref(false);
const previewLoadFailed = ref(false);
let previewLoadingTimer: ReturnType<typeof setTimeout> | null = null;
const previewUrl = computed(() =>
  selectedPreviewDoc.value
    ? getDocumentPreviewUrl(kbId.value, selectedPreviewDoc.value)
    : ""
);
const previewLoadingHint = computed(() => {
  const ext = selectedPreviewDoc.value?.file_type?.replace(/^\./, "").toUpperCase();
  if (ext === "PDF") return "正在加载 PDF 文件";
  if (ext === "TXT" || ext === "MD" || ext === "MARKDOWN") return "正在渲染文本内容";
  if (selectedPreviewDoc.value && isPreviewableDocument(selectedPreviewDoc.value)) return "正在加载图片文件";
  return "文件内容加载中";
});

function previewFile(doc: DocumentItem) {
  if (!isPreviewableDocument(doc)) {
    downloadFile(doc);
    return;
  }
  resetPreviewLoadingState();
  selectedPreviewDoc.value = doc;
  showPreviewDialog.value = true;
}

function resetPreviewLoadingState() {
  if (previewLoadingTimer) {
    clearTimeout(previewLoadingTimer);
    previewLoadingTimer = null;
  }
  previewLoading.value = true;
  previewLoadFailed.value = false;
  previewLoadingTimer = setTimeout(() => {
    previewLoading.value = false;
    previewLoadingTimer = null;
  }, 45000);
}

function handlePreviewLoaded() {
  if (previewLoadingTimer) {
    clearTimeout(previewLoadingTimer);
    previewLoadingTimer = null;
  }
  previewLoading.value = false;
  previewLoadFailed.value = false;
}

function handlePreviewFailed() {
  if (previewLoadingTimer) {
    clearTimeout(previewLoadingTimer);
    previewLoadingTimer = null;
  }
  previewLoading.value = false;
  previewLoadFailed.value = true;
}

watch(showPreviewDialog, (visible) => {
  if (!visible && previewLoadingTimer) {
    clearTimeout(previewLoadingTimer);
    previewLoadingTimer = null;
  }
  if (!visible) {
    previewLoading.value = false;
    previewLoadFailed.value = false;
  }
});

const showChunksDrawer = ref(false);
const chunksLoading = ref(false);
const selectedChunksDoc = ref<DocumentItem | null>(null);
const activeChunkNames = ref<string[]>([]);
const drawerSize = computed(() => (window.innerWidth <= 768 ? "100%" : "720px"));
const editingChunkId = ref<number | null>(null);
const editingChunkContent = ref("");
const savingChunkId = ref<number | null>(null);
const showParsedMarkdownDialog = ref(false);
const parsedMarkdownLoading = ref(false);
const parsedMarkdownDownloading = ref(false);
const parsedMarkdownResult = ref<DocumentMarkdownResult | null>(null);
const parsedMarkdownHtml = computed(() =>
  parsedMarkdownResult.value ? renderChunkContent(parsedMarkdownResult.value.content) : ""
);

async function openChunksDrawer(doc: DocumentItem) {
  selectedChunksDoc.value = doc;
  activeChunkNames.value = [];
  parsedMarkdownResult.value = null;
  cancelEditChunk();
  showChunksDrawer.value = true;
  await refreshChunks();
}

async function previewParsedMarkdown() {
  if (!selectedChunksDoc.value?.has_parsed_markdown) return;
  parsedMarkdownLoading.value = true;
  showParsedMarkdownDialog.value = true;
  try {
    parsedMarkdownResult.value = await getDocumentParsedMarkdown(selectedChunksDoc.value.id);
  } catch {
    parsedMarkdownResult.value = null;
    showParsedMarkdownDialog.value = false;
    ElMessage.error("Markdown 解析结果加载失败");
  } finally {
    parsedMarkdownLoading.value = false;
  }
}

function parsedMarkdownDownloadFilename(doc: DocumentItem): string {
  const basename = doc.filename.replace(/\.[^.]+$/, "").trim() || "document";
  return `${basename}-parsed.md`;
}

async function downloadParsedMarkdown() {
  const doc = selectedChunksDoc.value;
  if (!doc?.has_parsed_markdown) return;
  parsedMarkdownDownloading.value = true;
  try {
    const blob = await fetchBlobFromUrl(getDocumentMarkdownDownloadUrl(doc.id));
    triggerBrowserDownload(blob, parsedMarkdownDownloadFilename(doc));
  } catch {
    ElMessage.error("Markdown 解析结果下载失败");
  } finally {
    parsedMarkdownDownloading.value = false;
  }
}

async function refreshChunks() {
  if (!selectedChunksDoc.value) return;
  chunksLoading.value = true;
  try {
    await store.loadChunks(selectedChunksDoc.value.id);
    activeChunkNames.value = [];
    cancelEditChunk();
  } catch {
    ElMessage.error("切片加载失败");
  } finally {
    chunksLoading.value = false;
  }
}

function startEditChunk(chunk: ChunkItem) {
  editingChunkId.value = chunk.id;
  editingChunkContent.value = chunk.chunk_content;
  if (!activeChunkNames.value.includes(String(chunk.id))) {
    activeChunkNames.value = [...activeChunkNames.value, String(chunk.id)];
  }
}

function cancelEditChunk() {
  editingChunkId.value = null;
  editingChunkContent.value = "";
  savingChunkId.value = null;
}

async function saveChunkEdit(chunk: ChunkItem) {
  if (!selectedChunksDoc.value) return;
  const content = editingChunkContent.value;
  if (!content.trim()) {
    ElMessage.warning("切片内容不能为空");
    return;
  }

  savingChunkId.value = chunk.id;
  try {
    await store.updateChunk(selectedChunksDoc.value.id, chunk.id, content);
    cancelEditChunk();
    ElMessage.success("切片已保存");
  } catch {
    ElMessage.error("切片更新失败");
  } finally {
    if (savingChunkId.value === chunk.id) {
      savingChunkId.value = null;
    }
  }
}

function formatJsonChunkContent(content: string): string | null {
  const text = content.trim();
  if (!text || !["{", "["].includes(text[0])) return null;
  try {
    return JSON.stringify(JSON.parse(text), null, 2);
  } catch {
    return null;
  }
}

function renderChunkContent(content: string): string {
  const jsonContent = formatJsonChunkContent(content);
  const source = jsonContent ? `\`\`\`json\n${jsonContent}\n\`\`\`` : rewriteChunkImageUrls(content);
  const raw = marked.parse(source) as string;
  return DOMPurify.sanitize(raw, {
    ADD_ATTR: ["target", "rel", "loading"],
  });
}

function rewriteChunkImageUrls(content: string): string {
  return content.replace(
    /!\[([^\]]*)\]\((https?:\/\/web-sucai-smart-minio\.test\.cai-inc\.com\/open-qa\/[^)\s]+)\)/g,
    (_match, alt: string, url: string) => {
      return `![${alt}](${getKnowledgeImagePreviewUrl(url)})`;
    }
  );
}

</script>

<style scoped>
.detail-page {
  width: 100%;
  height: 100%;
  box-sizing: border-box;
  overflow: hidden;
  background: #f7f8fa;
}

.detail-content {
  width: 100%;
  height: 100%;
  padding: 32px 32px 32px 16px;
  box-sizing: border-box;
  overflow-y: auto;
}

.detail-header {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 0;
  width: 100%;
  min-width: 0;
  margin-bottom: 20px;
  box-sizing: border-box;
}

.breadcrumb-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  color: #9ca3af;
  font-size: 24px;
  line-height: 1.35;
}

.breadcrumb-row button {
  padding: 0;
  border: none;
  background: transparent;
  color: #409eff;
  font: inherit;
  cursor: pointer;
}

.breadcrumb-row button:hover {
  color: #337ecc;
}

.breadcrumb-row strong {
  min-width: 0;
  color: #1f2937;
  font-weight: 600;
  word-break: break-word;
}

.detail-header p {
  margin: 8px 0 0;
  color: #6b7280;
  font-size: 14px;
  line-height: 1.5;
}

.knowledge-type-panel {
  width: 100%;
  min-width: 0;
  box-sizing: border-box;
  border: 1px solid #ebeef5;
  border-radius: 6px;
  background: #fff;
  overflow: hidden;
}

.knowledge-type-tabs :deep(.el-tabs__header) {
  margin: 0;
  padding: 0 16px;
  background: #fff;
}

.knowledge-type-tabs :deep(.el-tabs__nav-wrap::after) {
  height: 1px;
  background: #ebeef5;
}

.knowledge-type-tabs :deep(.el-tabs__content) {
  background: #fff;
}

.file-list-banner,
.faq-list-banner {
  width: 100%;
  min-width: 0;
  box-sizing: border-box;
  background: #fff;
  overflow: hidden;
}

.graph-workbench {
  width: 100%;
  min-width: 0;
  padding: 16px;
  box-sizing: border-box;
  background: #f8fafc;
}

.graph-command-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 12px;
}

.graph-stat-group,
.graph-command-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.graph-stat-chip {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 38px;
  padding: 0 14px;
  border: 1px solid #dbe3ef;
  border-radius: 6px;
  background: #fff;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
  color: #6b7280;
  font-size: 13px;
}

.graph-stat-chip strong {
  color: #1f2937;
  font-size: 15px;
  font-weight: 600;
}

.graph-stat-wide {
  min-width: 220px;
}

.graph-build-log {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin: 12px 0 0;
  padding: 10px 12px;
  border: 1px solid #dcdfe6;
  border-radius: 4px;
  background: #f8fafc;
}

.graph-build-log-line {
  color: #4b5563;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  font-size: 12px;
  line-height: 1.5;
}

.graph-layout {
  display: grid;
  align-items: stretch;
  grid-template-columns: minmax(0, 1fr) 360px;
  gap: 14px;
  min-height: 640px;
}

.graph-canvas-shell {
  min-width: 0;
  overflow: hidden;
  border: 1px solid #dbe3ef;
  border-radius: 8px;
  background: #fff;
}

.graph-canvas-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px;
  border-bottom: 1px solid #e5ecf5;
  background: rgba(255, 255, 255, 0.96);
}

.graph-node-search {
  width: 320px;
}

.graph-canvas-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  color: #64748b;
  font-size: 13px;
}

.graph-canvas-actions .el-button {
  min-width: 34px;
}

.graph-legend {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 14px;
  padding: 0 12px 10px;
  border-bottom: 1px solid #edf2f7;
  background: #fff;
  color: #64748b;
  font-size: 12px;
}

.graph-legend span {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.graph-legend i {
  display: inline-block;
  width: 16px;
  height: 10px;
  border-radius: 4px;
}

.legend-entity {
  border: 1px solid #b889f6;
  background: #f4ebff;
}

.legend-event {
  border: 1px solid #8bc2ff;
  background: #edf6ff;
}

.legend-edge {
  position: relative;
  width: 22px !important;
  height: 1px !important;
  border-radius: 0 !important;
  background: #aeb8c8;
}

.legend-edge::after {
  position: absolute;
  top: -3px;
  right: -1px;
  width: 0;
  height: 0;
  border-top: 4px solid transparent;
  border-bottom: 4px solid transparent;
  border-left: 6px solid #aeb8c8;
  content: "";
}

.graph-canvas {
  position: relative;
  min-height: 660px;
  overflow: hidden;
  background:
    radial-gradient(circle at 50% 48%, rgba(219, 234, 254, 0.55), transparent 36%),
    linear-gradient(180deg, #ffffff 0%, #f8fbff 100%);
}

.graph-svg {
  display: block;
  width: 100%;
  height: 660px;
}

.graph-edge path {
  fill: none;
  stroke: #9aa8ba;
  stroke-linecap: round;
  stroke-width: 1.45;
  opacity: 0.8;
}

.graph-node rect {
  stroke-width: 1.4;
  filter: drop-shadow(0 8px 14px rgba(15, 23, 42, 0.09));
  transition: stroke-width 0.16s ease, filter 0.16s ease, transform 0.16s ease;
}

.graph-node {
  cursor: grab;
  outline: none;
  touch-action: none;
}

.graph-node:hover rect,
.graph-node:focus rect {
  stroke-width: 2.2;
  filter: drop-shadow(0 12px 20px rgba(15, 23, 42, 0.16));
}

.graph-node-selected rect {
  stroke: #f59e0b;
  stroke-width: 2.4;
}

.graph-node-expanded rect {
  stroke: #111827;
  stroke-width: 2;
}

.graph-node-root rect {
  filter: drop-shadow(0 10px 24px rgba(15, 23, 42, 0.14));
}

.graph-node-dragging {
  cursor: grabbing;
}

.graph-node-dragging rect {
  filter: drop-shadow(0 16px 28px rgba(15, 23, 42, 0.22));
}

.graph-node text {
  font-size: 13px;
  font-weight: 600;
  dominant-baseline: middle;
  pointer-events: none;
}

.graph-node-entity rect {
  fill: #f7f0ff;
  stroke: #a978f4;
}

.graph-node-entity text {
  fill: #5b21b6;
}

.graph-node-event rect {
  fill: #edf7ff;
  stroke: #72b7f8;
}

.graph-node-event text {
  fill: #1d4f91;
}

.graph-preview-empty {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  color: #94a3b8;
  pointer-events: none;
}

.graph-preview-empty h3 {
  margin: 0;
  color: #1f2937;
  font-size: 16px;
  font-weight: 600;
}

.graph-preview-empty p {
  margin: 0;
  color: #64748b;
  font-size: 13px;
}

.graph-minimap {
  position: absolute;
  right: 18px;
  bottom: 18px;
  width: 180px;
  height: 118px;
  overflow: hidden;
  border: 1px solid #dbe3ef;
  border-radius: 7px;
  background: rgba(255, 255, 255, 0.9);
  box-shadow: 0 10px 22px rgba(15, 23, 42, 0.08);
}

.graph-minimap svg {
  width: 100%;
  height: 100%;
}

.graph-minimap line {
  stroke: #cbd5e1;
  stroke-width: 3;
}

.graph-minimap circle {
  opacity: 0.9;
}

.mini-entity {
  fill: #8b5cf6;
}

.mini-event {
  fill: #3b82f6;
}

.graph-side-panel {
  display: flex;
  min-width: 0;
  min-height: 0;
  align-self: stretch;
  flex-direction: column;
  gap: 12px;
}

.graph-detail-card {
  display: flex;
  box-sizing: border-box;
  height: 100%;
  min-height: 0;
  flex-direction: column;
  gap: 12px;
  overflow: auto;
  padding: 14px;
  border: 1px solid #dbe3ef;
  border-radius: 8px;
  background: #fff;
}

.graph-detail-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.graph-detail-header span {
  color: #64748b;
  font-size: 12px;
}

.graph-detail-header h3 {
  margin: 4px 0 0;
  color: #111827;
  font-size: 16px;
  font-weight: 700;
  line-height: 1.35;
  word-break: break-word;
}

.graph-detail-empty {
  display: flex;
  min-height: 92px;
  align-items: center;
  justify-content: center;
  border: 1px dashed #cbd5e1;
  border-radius: 7px;
  color: #94a3b8;
  font-size: 13px;
}

.graph-detail-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.graph-detail-meta span {
  max-width: 100%;
  overflow: hidden;
  padding: 4px 8px;
  border: 1px solid #dbe3ef;
  border-radius: 4px;
  background: #f8fafc;
  color: #475569;
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.graph-detail-content {
  margin: 0;
  color: #374151;
  font-size: 13px;
  line-height: 1.65;
  word-break: break-word;
}

.graph-detail-source {
  max-height: 142px;
  overflow: auto;
  padding: 10px;
  border: 1px solid #edf2f7;
  border-radius: 7px;
  background: #fbfdff;
}

.graph-detail-events {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.graph-detail-event-button {
  display: flex;
  width: 100%;
  flex-direction: column;
  gap: 3px;
  padding: 10px;
  border: 1px solid #dbeafe;
  border-radius: 7px;
  background: #f8fbff;
  color: inherit;
  cursor: pointer;
  text-align: left;
}

.graph-detail-event-button:hover {
  border-color: #93c5fd;
  background: #eff6ff;
}

.graph-detail-event-button:disabled {
  cursor: not-allowed;
  opacity: 0.58;
}

.graph-detail-event-button:disabled:hover {
  border-color: #dbeafe;
  background: #f8fbff;
}

.graph-detail-event-button strong {
  color: #1f2937;
  font-size: 13px;
  line-height: 1.4;
}

.graph-detail-event-button span,
.graph-detail-event-button em,
.graph-detail-event-button small {
  overflow: hidden;
  color: #64748b;
  font-size: 12px;
  font-style: normal;
  line-height: 1.45;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.graph-detail-linked {
  border-color: #bfdbfe;
}

.graph-detail-entities {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.graph-detail-entities button {
  max-width: 180px;
  overflow: hidden;
  padding: 5px 9px;
  border: 1px solid #ddd6fe;
  border-radius: 4px;
  background: #f5f3ff;
  color: #5b21b6;
  cursor: pointer;
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.graph-detail-entities button:hover {
  border-color: #a78bfa;
  background: #ede9fe;
}

.graph-detail-entities button:disabled {
  cursor: not-allowed;
  opacity: 0.52;
}

.graph-detail-entities button:disabled:hover {
  border-color: #ddd6fe;
  background: #f5f3ff;
}

.graph-detail-source-button {
  align-self: flex-start;
}

.graph-markdown-content :deep(p) {
  margin: 0 0 8px;
}

.graph-markdown-content :deep(p:last-child) {
  margin-bottom: 0;
}

.graph-markdown-content :deep(ul),
.graph-markdown-content :deep(ol) {
  margin: 6px 0 8px;
  padding-left: 18px;
}

.graph-markdown-content :deep(li) {
  margin: 3px 0;
}

.graph-markdown-content :deep(code) {
  padding: 1px 4px;
  border-radius: 4px;
  background: #eef2f7;
  color: #1f2937;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  font-size: 12px;
}

.graph-markdown-content :deep(pre) {
  overflow-x: auto;
  margin: 8px 0;
  padding: 10px;
  border-radius: 6px;
  background: #0f172a;
  color: #e5e7eb;
  font-size: 12px;
  line-height: 1.55;
}

.graph-markdown-content :deep(pre code) {
  padding: 0;
  background: transparent;
  color: inherit;
}

.graph-markdown-content :deep(a) {
  color: #2563eb;
  text-decoration: none;
}

.graph-markdown-content :deep(a:hover) {
  text-decoration: underline;
}

.file-list-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 12px 16px;
  border-bottom: 1px solid #ebeef5;
}

.file-list-title {
  display: flex;
  align-items: baseline;
  gap: 10px;
  min-width: 0;
}

.file-list-header h2 {
  margin: 0;
  color: #1f2937;
  font-size: 16px;
  font-weight: 600;
}

.file-list-title span {
  color: #909399;
  font-size: 13px;
}

.file-list-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
}

.file-search {
  width: 220px;
}

.document-status-bar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  padding: 10px 16px;
  border-bottom: 1px solid #ebeef5;
  background: #fcfcfd;
}

.document-status-item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 28px;
  padding: 0 10px;
  border: 1px solid #dcdfe6;
  border-radius: 4px;
  background: #fff;
  color: #4b5563;
  font-size: 12px;
  line-height: 1;
}

.document-status-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #9ca3af;
}

.document-status-label {
  color: #6b7280;
}

.document-status-item strong {
  color: #111827;
  font-size: 13px;
  font-weight: 700;
}

.document-status-completed .document-status-dot {
  background: #22c55e;
}

.document-status-unfinished .document-status-dot,
.document-status-uploaded .document-status-dot {
  background: #909399;
}

.document-status-queued .document-status-dot {
  background: #f59e0b;
}

.document-status-parsing .document-status-dot,
.document-status-chunking .document-status-dot {
  background: #409eff;
}

.document-status-failed .document-status-dot {
  background: #f56c6c;
}

.document-table {
  width: 100%;
  overflow-x: auto;
}

.faq-table {
  width: 100%;
  overflow-x: auto;
}

.document-table :deep(.el-table__inner-wrapper),
.document-table :deep(.el-table__body),
.document-table :deep(.el-table__header) {
  min-width: 1280px;
}

.faq-table :deep(.el-table__inner-wrapper),
.faq-table :deep(.el-table__body),
.faq-table :deep(.el-table__header) {
  min-width: 980px;
}

.document-table :deep(.el-table__header th) {
  height: 54px;
  background: #fafafa;
  color: #111827;
  font-size: 14px;
  font-weight: 600;
}

.document-table :deep(.el-table__row) {
  height: 64px;
}

.document-table :deep(.el-table__cell) {
  vertical-align: middle;
  border-bottom-color: #ebeef5;
}

.document-table :deep(.cell) {
  line-height: 22px;
}

.document-pagination {
  display: flex;
  justify-content: flex-end;
  padding: 14px 16px;
  border-top: 1px solid #ebeef5;
}

.file-cell {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.file-type-icon {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  border: 1px solid #2ab56f;
  border-radius: 3px;
  background: #f0fbf5;
  color: #159957;
  font-size: 7px;
  font-weight: 700;
  line-height: 1;
  text-transform: uppercase;
}

.file-name {
  display: block;
  min-width: 0;
  max-width: 100%;
  padding: 0;
  border: none;
  background: transparent;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #409eff;
  font: inherit;
  font-weight: 500;
  cursor: pointer;
  text-align: left;
}

.file-name:hover {
  color: #337ecc;
}

.muted-text {
  display: inline-block;
  min-width: 148px;
  color: #1f2937;
}

.status-pill {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 38px;
  height: 24px;
  padding: 0 8px;
  box-sizing: border-box;
  border: 1px solid #9ec5ff;
  border-radius: 4px;
  background: #ecf5ff;
  color: #1f6fff;
  font-size: 12px;
  line-height: 1;
}

.status-cell {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.status-error-message {
  min-width: 0;
  overflow: hidden;
  color: #f56c6c;
  font-size: 12px;
  line-height: 1.4;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.status-failed {
  border-color: #fab6b6;
  background: #fef0f0;
  color: #f56c6c;
}

.status-uploaded {
  border-color: #dcdfe6;
  background: #f4f4f5;
  color: #606266;
}

.status-parsing,
.status-chunking,
.status-queued,
.status-processing,
.status-uploading {
  border-color: #f3d19e;
  background: #fdf6ec;
  color: #e6a23c;
}

.table-actions {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 8px;
  min-width: 0;
  white-space: nowrap;
}

.table-actions :deep(.el-button) {
  margin-left: 0;
  width: 24px;
  height: 24px;
  color: #1f2937;
}

.table-actions :deep(.el-button:hover) {
  color: #409eff;
  background: #ecf5ff;
}

.table-actions :deep(.el-button.is-disabled) {
  color: #c0c4cc;
  background: transparent;
}

.delete-action {
  color: #1f2937;
}

.delete-action:hover {
  color: #f56c6c;
  background: #fef0f0;
}

.table-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 42px 0;
  color: #9ca3af;
}

.table-empty h3 {
  margin: 0;
  color: #1f2937;
  font-size: 16px;
  font-weight: 600;
}

.table-empty p {
  margin: 0 0 4px;
  color: #6b7280;
  font-size: 13px;
}

.similar-question-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  width: 100%;
}

.similar-question-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 36px;
  gap: 8px;
  align-items: center;
}

.rich-text-wrap {
  width: 100%;
  border: 1px solid #dcdfe6;
  border-radius: 6px;
  overflow: hidden;
  background: #fff;
}

.rich-text-toolbar {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px;
  border-bottom: 1px solid #ebeef5;
  background: #f8fafc;
}

.rich-text-toolbar :deep(.el-button) {
  margin-left: 0;
}

.rich-text-editor {
  min-height: 220px;
  max-height: 360px;
  padding: 12px;
  overflow-y: auto;
  box-sizing: border-box;
  outline: none;
  color: #1f2937;
  line-height: 1.7;
}

.rich-text-editor:focus {
  box-shadow: inset 0 0 0 1px #409eff;
}

.rich-text-editor :deep(p) {
  margin: 0 0 8px;
}

.rich-text-editor :deep(ul),
.rich-text-editor :deep(ol) {
  margin: 0 0 8px;
  padding-left: 22px;
}

.form-control-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}

.separator-field {
  display: flex;
  flex-direction: column;
  gap: 8px;
  width: 100%;
}

.config-hint {
  color: #9ca3af;
  font-size: 12px;
}

.preview-dialog :deep(.el-dialog__body) {
  padding: 0;
}

.markdown-create-form {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.markdown-create-form :deep(.el-textarea__inner) {
  min-height: 360px !important;
  font-family: "SFMono-Regular", Consolas, "Liberation Mono", Menlo, monospace;
  line-height: 1.65;
  resize: vertical;
}

.preview-frame-wrap {
  position: relative;
  height: min(68vh, 680px);
  min-height: 420px;
  background: #f5f7fa;
  overflow: hidden;
}

.preview-frame {
  display: block;
  width: 100%;
  height: 100%;
  border: none;
  background: #fff;
}

.preview-loading-overlay,
.preview-error-overlay {
  position: absolute;
  inset: 0;
  z-index: 2;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 24px;
  background: rgba(248, 250, 252, 0.92);
  color: #4b5563;
  text-align: center;
}

.preview-loading-overlay strong,
.preview-error-overlay strong {
  color: #1f2937;
  font-size: 16px;
  font-weight: 600;
}

.preview-loading-overlay span,
.preview-error-overlay span {
  color: #6b7280;
  font-size: 13px;
}

.preview-loading-spinner {
  width: 34px;
  height: 34px;
  border: 3px solid #dbeafe;
  border-top-color: #409eff;
  border-radius: 50%;
  animation: preview-spin 0.8s linear infinite;
}

@keyframes preview-spin {
  to {
    transform: rotate(360deg);
  }
}

.chunks-drawer-header {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 4px;
}

.chunks-drawer-header h2 {
  margin: 0;
  overflow: hidden;
  color: #1f2937;
  font-size: 16px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.chunks-drawer-header span {
  color: #6b7280;
  font-size: 13px;
}

.chunks-toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: flex-end;
  padding-bottom: 12px;
  border-bottom: 1px solid #e5e7eb;
}

.parsed-markdown-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 18px;
  margin-bottom: 14px;
  padding: 10px 12px;
  border: 1px solid #e5e7eb;
  border-radius: 6px;
  color: #64748b;
  background: #f8fafc;
  font-size: 12px;
}

.parsed-markdown-preview {
  min-height: 240px;
  max-height: 65vh;
  padding: 20px 24px;
  overflow: auto;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: #fff;
}

.chunks-list {
  min-height: 260px;
  padding-top: 14px;
}

.chunks-empty {
  display: flex;
  min-height: 260px;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  color: #9ca3af;
}

.chunks-empty h3 {
  margin: 0;
  color: #1f2937;
  font-size: 16px;
  font-weight: 600;
}

.chunks-empty p {
  margin: 0;
  color: #6b7280;
  font-size: 13px;
}

.chunks-collapse {
  border-top: none;
  border-bottom: none;
}

.chunks-collapse :deep(.el-collapse-item) {
  margin-bottom: 12px;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  overflow: hidden;
  background: #fff;
}

.chunks-collapse :deep(.el-collapse-item__header) {
  height: auto;
  min-height: 48px;
  padding: 0 12px;
  border-bottom-color: #e5e7eb;
  background: #f9fafb;
}

.chunks-collapse :deep(.el-collapse-item__arrow) {
  margin-left: 8px;
}

.chunks-collapse :deep(.el-collapse-item__wrap) {
  border-bottom: none;
}

.chunks-collapse :deep(.el-collapse-item__content) {
  padding: 0;
}

.chunk-collapse-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  width: 100%;
  min-width: 0;
  padding: 8px 0;
}

.chunk-title-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.chunk-title-meta strong {
  color: #1f2937;
  font-size: 14px;
  font-weight: 600;
}

.chunk-title-meta span {
  color: #6b7280;
  font-size: 12px;
}

.chunk-edit-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 14px;
  background: #fff;
}

.chunk-edit-panel :deep(.el-textarea__inner) {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  font-size: 13px;
  line-height: 1.6;
}

.chunk-edit-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}

.chunk-markdown-content {
  max-height: 560px;
  padding: 16px;
  overflow: auto;
  background: #fcfcfd;
  color: #374151;
  font-size: 14px;
  line-height: 1.7;
  word-break: break-word;
}

.chunk-markdown-content :deep(*) {
  max-width: 100%;
}

.chunk-markdown-content :deep(p) {
  margin: 0 0 10px;
}

.chunk-markdown-content :deep(p:last-child) {
  margin-bottom: 0;
}

.chunk-markdown-content :deep(img) {
  display: block;
  max-width: 100%;
  min-height: 96px;
  height: auto;
  margin: 12px 0;
  border: 1px solid #e5e7eb;
  border-radius: 6px;
  background: repeating-linear-gradient(
    45deg,
    #f9fafb,
    #f9fafb 10px,
    #f3f4f6 10px,
    #f3f4f6 20px
  );
  object-fit: contain;
}

.chunk-markdown-content :deep(table) {
  display: block;
  width: max-content;
  max-width: 100%;
  margin: 12px 0;
  overflow-x: auto;
  border-collapse: collapse;
  font-size: 13px;
}

.chunk-markdown-content :deep(th),
.chunk-markdown-content :deep(td) {
  border: 1px solid #dcdfe6;
  padding: 8px 10px;
  text-align: left;
  vertical-align: top;
}

.chunk-markdown-content :deep(th) {
  background: #f5f7fa;
  color: #1f2937;
  font-weight: 600;
}

.chunk-markdown-content :deep(pre) {
  margin: 12px 0;
  padding: 12px;
  overflow: auto;
  border-radius: 6px;
  background: #f3f4f6;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  font-size: 13px;
  line-height: 1.6;
  white-space: pre-wrap;
}

.chunk-markdown-content :deep(code) {
  border-radius: 3px;
  background: #eef0f3;
  padding: 2px 5px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  font-size: 13px;
}

.chunk-markdown-content :deep(pre code) {
  padding: 0;
  background: transparent;
}

.chunk-markdown-content :deep(ul),
.chunk-markdown-content :deep(ol) {
  margin: 8px 0 10px;
  padding-left: 22px;
}

@media (max-width: 768px) {
  .detail-content {
    padding: 16px;
  }

  .file-list-header {
    align-items: stretch;
    flex-direction: column;
  }

  .file-list-actions {
    align-items: stretch;
    flex-direction: column;
  }

  .file-search {
    width: 100%;
  }

  .document-status-bar {
    align-items: stretch;
  }

  .document-status-item {
    flex: 1 1 104px;
    justify-content: space-between;
  }

  .file-list-actions .el-button {
    width: 100%;
  }

  .graph-command-bar,
  .graph-canvas-toolbar {
    align-items: stretch;
    flex-direction: column;
  }

  .graph-layout {
    grid-template-columns: 1fr;
  }

  .graph-stat-chip,
  .graph-stat-wide,
  .graph-node-search,
  .graph-command-actions .el-button {
    width: 100%;
  }

  .graph-canvas {
    min-height: 460px;
  }

  .graph-svg {
    height: 460px;
  }

  .graph-minimap {
    display: none;
  }

  .chunk-markdown-content {
    max-height: 360px;
    font-size: 12px;
  }

  .preview-frame-wrap {
    height: 65vh;
    min-height: 320px;
  }
}
</style>

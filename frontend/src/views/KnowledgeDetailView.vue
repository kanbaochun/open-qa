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
              accept=".pdf,.doc,.docx,.ppt,.pptx,.md,.txt,.markdown"
            >
              <el-button type="primary" :icon="Plus" :loading="store.uploading">
                {{ uploadButtonText }}
              </el-button>
            </el-upload>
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
          <el-table-column prop="status" label="解析状态" width="180">
            <template #default="{ row }">
              <span class="status-pill" :class="`status-${row.status}`">
                {{ statusLabel(row.status) }}
              </span>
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
                <el-tooltip content="切片配置" placement="top">
                  <el-button
                    v-if="authStore.isAdmin"
                    text
                    circle
                    @click="openConfigDialog(asDocumentItem(row))"
                  >
                    <el-icon><Setting /></el-icon>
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

          <el-tab-pane label="常见问题" name="faqs">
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
                  <span>{{ chunk.content.length }} 字符</span>
                </div>
                <el-button
                  size="small"
                  text
                  :icon="CopyDocument"
                  @click.stop="copyChunk(chunk.content)"
                >
                  复制
                </el-button>
              </div>
            </template>
            <div
              class="chunk-markdown-content"
              v-html="renderChunkContent(chunk.content)"
            />
          </el-collapse-item>
        </el-collapse>
      </div>
    </el-drawer>

    <el-dialog
      v-model="showPreviewDialog"
      :title="selectedPreviewDoc?.filename || '文件预览'"
      width="860px"
      class="preview-dialog"
      destroy-on-close
    >
      <div class="preview-frame-wrap">
        <iframe
          v-if="previewUrl"
          class="preview-frame"
          :src="previewUrl"
          :title="selectedPreviewDoc?.filename || '文件预览'"
        />
      </div>
      <template #footer>
        <el-button @click="showPreviewDialog = false">关闭</el-button>
        <el-button
          v-if="selectedPreviewDoc"
          type="primary"
          :icon="Download"
          @click="downloadFile(selectedPreviewDoc)"
        >
          下载
        </el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="showConfigDialog"
      :title="`切片配置 - ${selectedConfigDoc?.filename || ''}`"
      width="520px"
      destroy-on-close
    >
      <el-form label-width="104px">
        <el-form-item label="切片策略">
          <el-select v-model="configForm.chunk_strategy" @change="onStrategyChange">
            <el-option label="按 Markdown 结构切分" value="markdown_structure" />
            <el-option label="LLM 智能切分" value="markdown_llm" />
            <el-option label="固定长度" value="fixed_length" />
            <el-option label="按句子" value="sentence" />
            <el-option label="按段落" value="paragraph" />
            <el-option label="递归分隔" value="recursive" />
          </el-select>
        </el-form-item>

        <el-form-item
          v-if="!['markdown_structure', 'markdown_llm'].includes(configForm.chunk_strategy)"
          label="切片大小"
        >
          <div class="form-control-row">
            <el-input-number
              v-model="configForm.chunk_config.chunk_size"
              :min="100"
              :max="5000"
              :step="100"
            />
            <span class="config-hint">每个切片的最大字符数</span>
          </div>
        </el-form-item>

        <el-form-item
          v-if="configForm.chunk_strategy === 'markdown_structure'"
          label="最大字符"
        >
          <div class="form-control-row">
            <el-input-number
              v-model="configForm.chunk_config.max_chars"
              :min="1000"
              :max="30000"
              :step="1000"
            />
            <span class="config-hint">章节过长时按该长度继续拆分</span>
          </div>
        </el-form-item>

        <el-form-item
          v-if="configForm.chunk_strategy === 'markdown_structure'"
          label="最小字符"
        >
          <div class="form-control-row">
            <el-input-number
              v-model="configForm.chunk_config.min_chars"
              :min="0"
              :max="5000"
              :step="100"
            />
            <span class="config-hint">过短的相邻同级章节会尝试合并</span>
          </div>
        </el-form-item>

        <el-form-item
          v-if="configForm.chunk_strategy === 'markdown_structure'"
          label="标题层级"
        >
          <div class="form-control-row">
            <el-input-number
              v-model="configForm.chunk_config.max_heading_level"
              :min="1"
              :max="3"
              :step="1"
            />
            <span class="config-hint">按一级到三级标题或章/节结构切分</span>
          </div>
        </el-form-item>

        <el-form-item
          v-if="configForm.chunk_strategy === 'markdown_llm'"
          label="批次字符"
        >
          <div class="form-control-row">
            <el-input-number
              v-model="configForm.chunk_config.max_char"
              :min="1000"
              :max="30000"
              :step="1000"
            />
            <span class="config-hint">每次提交给模型的最大字符数</span>
          </div>
        </el-form-item>

        <el-form-item
          v-if="configForm.chunk_strategy === 'markdown_llm'"
          label="重叠行数"
        >
          <div class="form-control-row">
            <el-input-number
              v-model="configForm.chunk_config.overlap_lines"
              :min="0"
              :max="10"
              :step="1"
            />
            <span class="config-hint">相邻批次保留的重叠行数</span>
          </div>
        </el-form-item>

        <el-form-item
          v-if="configForm.chunk_strategy === 'fixed_length'"
          label="重叠长度"
        >
          <div class="form-control-row">
            <el-input-number
              v-model="configForm.chunk_config.chunk_overlap"
              :min="0"
              :max="500"
              :step="10"
            />
            <span class="config-hint">相邻切片保留的重复字符数</span>
          </div>
        </el-form-item>

        <el-form-item
          v-if="configForm.chunk_strategy === 'recursive'"
          label="分隔符"
        >
          <div class="separator-field">
            <el-input
              v-model="separatorInput"
              placeholder="输入分隔符，用英文逗号分隔，如: \\n\\n,\\n,。, "
            />
            <span class="config-hint">按顺序尝试分隔，使用英文逗号分隔</span>
          </div>
        </el-form-item>
      </el-form>

      <template #footer>
        <el-button @click="showConfigDialog = false">取消</el-button>
        <el-button
          type="primary"
          :loading="savingConfig"
          @click="handleSaveConfig"
        >
          保存
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, nextTick, onMounted, reactive, watch } from "vue";
import { useRouter, useRoute } from "vue-router";
import { ElMessage, ElMessageBox } from "element-plus";
import type { UploadRequestOptions } from "element-plus";
import { Marked } from "marked";
import DOMPurify from "dompurify";
import {
  Download,
  Delete,
  Document,
  Setting,
  Tickets,
  Refresh,
  CopyDocument,
  EditPen,
  Search,
  Plus,
} from "@element-plus/icons-vue";
import { useKnowledgeStore } from "@/stores/knowledge";
import { useAuthStore } from "@/stores/auth";
import {
  getDocumentPreviewUrl,
  getFaqImportTemplateUrl,
  getDownloadUrl,
  getKnowledgeImagePreviewUrl,
  type DocumentItem,
  type FaqKnowledgeItem,
} from "@/api/knowledge";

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

onMounted(async () => {
  if (store.knowledgeBases.length === 0) {
    await store.loadKnowledgeBases();
  }
  await store.loadDocuments(kbId.value);
  await store.loadFaqs(kbId.value);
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

function handleKnowledgeTabChange() {
  if (activeKnowledgeTab.value === "faqs") {
    void store.loadFaqs(kbId.value);
  }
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
  return doc.status === "completed" && doc.chunk_count > 0;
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
  return `${partMap.day}/${partMap.month}/${partMap.year} ${partMap.hour}:${partMap.minute}:${partMap.second}`;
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

function downloadFile(doc: DocumentItem) {
  const url = getDownloadUrl(kbId.value, doc.id);
  window.open(url, "_blank");
}

const showPreviewDialog = ref(false);
const selectedPreviewDoc = ref<DocumentItem | null>(null);
const previewUrl = computed(() =>
  selectedPreviewDoc.value
    ? getDocumentPreviewUrl(kbId.value, selectedPreviewDoc.value)
    : ""
);

function previewFile(doc: DocumentItem) {
  selectedPreviewDoc.value = doc;
  showPreviewDialog.value = true;
}

const showChunksDrawer = ref(false);
const chunksLoading = ref(false);
const selectedChunksDoc = ref<DocumentItem | null>(null);
const activeChunkNames = ref<string[]>([]);
const drawerSize = computed(() => (window.innerWidth <= 768 ? "100%" : "720px"));

async function openChunksDrawer(doc: DocumentItem) {
  selectedChunksDoc.value = doc;
  activeChunkNames.value = [];
  showChunksDrawer.value = true;
  await refreshChunks();
}

async function refreshChunks() {
  if (!selectedChunksDoc.value) return;
  chunksLoading.value = true;
  try {
    await store.loadChunks(selectedChunksDoc.value.id);
    activeChunkNames.value = [];
  } catch {
    ElMessage.error("切片加载失败");
  } finally {
    chunksLoading.value = false;
  }
}

async function copyChunk(content: string) {
  try {
    await navigator.clipboard.writeText(content);
    ElMessage.success("已复制");
  } catch {
    ElMessage.error("复制失败");
  }
}

function renderChunkContent(content: string): string {
  const raw = marked.parse(rewriteChunkImageUrls(content)) as string;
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

const showConfigDialog = ref(false);
const savingConfig = ref(false);
const separatorInput = ref("");
const selectedConfigDoc = ref<DocumentItem | null>(null);

const configForm = reactive({
  chunk_strategy: "markdown_llm",
  chunk_config: { max_char: 10000, overlap_lines: 1 } as Record<string, any>,
});

function syncConfigFromDocument(doc: DocumentItem) {
  configForm.chunk_strategy = doc.chunk_strategy;
  configForm.chunk_config = { ...doc.chunk_config };
  if (configForm.chunk_strategy === "recursive") {
    separatorInput.value = formatSeparators(configForm.chunk_config.separators);
  } else {
    separatorInput.value = "";
  }
}

function formatSeparators(separators: string[] | undefined): string {
  if (!Array.isArray(separators)) return "\\n\\n,\\n,。, ,";
  return separators.map((item) => item.replace(/\n/g, "\\n")).join(",");
}

function openConfigDialog(doc: DocumentItem) {
  if (!authStore.isAdmin) return;
  selectedConfigDoc.value = doc;
  syncConfigFromDocument(doc);
  showConfigDialog.value = true;
}

function onStrategyChange() {
  if (configForm.chunk_strategy === "markdown_structure") {
    configForm.chunk_config = {
      max_chars: 8000,
      min_chars: 600,
      max_heading_level: 3,
    };
  } else if (configForm.chunk_strategy === "markdown_llm") {
    configForm.chunk_config = { max_char: 10000, overlap_lines: 1 };
  } else if (configForm.chunk_strategy === "fixed_length") {
    configForm.chunk_config = { chunk_size: 500, chunk_overlap: 50 };
  } else if (configForm.chunk_strategy === "sentence") {
    configForm.chunk_config = { chunk_size: 500 };
  } else if (configForm.chunk_strategy === "paragraph") {
    configForm.chunk_config = { chunk_size: 1000 };
  } else if (configForm.chunk_strategy === "recursive") {
    configForm.chunk_config = {
      chunk_size: 500,
      separators: ["\n\n", "\n", "。", " ", ""],
    };
    separatorInput.value = "\\n\\n,\\n,。, ,";
  }
}

async function handleSaveConfig() {
  if (!authStore.isAdmin) return;
  if (!selectedConfigDoc.value) return;
  const docId = selectedConfigDoc.value.id;
  savingConfig.value = true;
  try {
    const config = { ...configForm.chunk_config };
    if (configForm.chunk_strategy === "recursive" && separatorInput.value) {
      config.separators = separatorInput.value
        .split(",")
        .map((s) => s.trim().replace(/\\n/g, "\n"));
    }
    await store.saveDocumentChunkConfig(
      kbId.value,
      docId,
      configForm.chunk_strategy,
      config
    );
    try {
      await store.parseDocument(kbId.value, docId);
    } catch {
      ElMessage.error("切片配置已保存，但重新解析提交失败");
      return;
    }
    showConfigDialog.value = false;
    ElMessage.success("切片配置已保存，已提交重新解析");
    if (selectedChunksDoc.value?.id === docId) {
      void refreshChunksAfterParseDone(docId);
    }
  } catch (error) {
    const message = error instanceof Error ? error.message : "保存失败";
    ElMessage.error(message || "保存失败");
  } finally {
    savingConfig.value = false;
  }
}

async function refreshChunksAfterParseDone(docId: number) {
  try {
    const doc = await store.waitForDocumentParseDone(kbId.value, docId);
    if (doc?.status === "completed" && selectedChunksDoc.value?.id === docId) {
      await refreshChunks();
    }
  } catch {
    // Keep the parse status polling independent from the drawer refresh.
  }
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

.preview-frame-wrap {
  height: min(68vh, 680px);
  min-height: 420px;
  background: #f5f7fa;
}

.preview-frame {
  display: block;
  width: 100%;
  height: 100%;
  border: none;
  background: #fff;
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
  justify-content: flex-end;
  padding-bottom: 12px;
  border-bottom: 1px solid #e5e7eb;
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

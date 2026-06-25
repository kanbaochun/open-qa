<template>
  <div class="wiki-page">
    <header class="page-header">
      <div>
        <h1>LLM Wiki 管理</h1>
        <p>管理 llm-wiki 生成的 raw、wiki、graph 和 tools 文件。</p>
      </div>
      <div class="header-actions">
        <input ref="uploadInputRef" type="file" hidden @change="handleUpload" />
        <el-button :icon="Refresh" :loading="loading" @click="loadTree">刷新</el-button>
        <el-button :icon="Refresh" :loading="ingesting" @click="openWorkflow('ingest')">Ingest</el-button>
        <el-button :icon="Search" :loading="ingesting" @click="openWorkflow('query')">Query</el-button>
        <el-button :loading="ingesting" @click="openWorkflow('health')">Health</el-button>
        <el-button :loading="ingesting" @click="openWorkflow('lint')">Lint</el-button>
        <el-button :loading="ingesting" @click="openWorkflow('build_graph')">Build Graph</el-button>
        <el-button :loading="ingesting" @click="openWorkflow('graph_report')">Graph Report</el-button>
        <el-button :icon="FolderAdd" @click="openCreateDirectory">新建目录</el-button>
        <el-button :icon="DocumentAdd" @click="openCreateFile">新建文件</el-button>
        <el-button type="primary" :icon="Upload" :disabled="!activeDirectory" @click="uploadInputRef?.click()">上传</el-button>
      </div>
    </header>

    <section class="wiki-shell">
      <aside class="wiki-tree">
        <el-input v-model="keyword" :prefix-icon="Search" clearable placeholder="搜索文件" />
        <div v-if="loading" class="tree-loading">
          <el-icon class="is-loading"><Loading /></el-icon>
          <span>加载中...</span>
        </div>
        <el-tree
          v-else
          class="tree"
          node-key="path"
          :data="filteredTree"
          :props="{ label: 'name', children: 'children' }"
          :default-expanded-keys="expandedKeys"
          highlight-current
          @node-click="handleNodeClick"
        >
          <template #default="{ data }">
            <span class="tree-node" :title="data.path">
              <el-icon><FolderOpened v-if="data.type === 'directory'" /><Document v-else /></el-icon>
              <span>{{ data.name }}</span>
            </span>
          </template>
        </el-tree>
      </aside>

      <main class="wiki-editor">
        <div v-if="!activePath" class="empty-state">
          <el-icon :size="52"><FolderOpened /></el-icon>
          <h2>选择一个文件</h2>
          <p>从左侧文件树中选择文件后查看或编辑内容。</p>
        </div>

        <template v-else>
          <section class="file-head">
            <div>
              <h2>{{ activePath }}</h2>
              <p>
                {{ activeFile ? formatSize(activeFile.size) : "目录" }}
                <template v-if="activeFile"> · 更新于 {{ formatDate(activeFile.modified_at) }}</template>
              </p>
            </div>
            <div class="file-actions">
              <el-segmented v-if="isMarkdown" v-model="mode" :options="modeOptions" />
              <el-button :icon="Delete" type="danger" plain @click="handleDelete">删除</el-button>
              <el-button
                v-if="activeFile?.editable"
                type="primary"
                :icon="Check"
                :loading="saving"
                :disabled="!dirty"
                @click="handleSave"
              >
                保存
              </el-button>
            </div>
          </section>

          <section v-if="ingestLogs.length || ingestOutput" class="ingest-panel">
            <div class="ingest-head">
              <div>
                <h3>解析进度</h3>
                <p>{{ ingesting ? "正在执行摄取工作流" : "最近一次解析结果" }}</p>
              </div>
              <el-button text :disabled="ingesting" @click="clearIngestProgress">清空</el-button>
            </div>
            <ol class="ingest-steps">
              <li v-for="(item, index) in ingestLogs" :key="`${item.type}-${index}`" :class="`log-${item.type}`">
                <strong>{{ item.title }}</strong>
                <pre v-if="item.content">{{ item.content }}</pre>
              </li>
            </ol>
            <div v-if="ingestOutput" class="ingest-output">
              <strong>模型输出</strong>
              <pre>{{ ingestOutput }}</pre>
            </div>
          </section>

          <section v-if="activeFile" class="editor-body">
            <el-alert
              v-if="!activeFile.editable"
              title="该文件不是 UTF-8 文本或体积过大，只能查看元信息。"
              type="warning"
              show-icon
              :closable="false"
            />
            <el-input
              v-else-if="mode === 'edit'"
              v-model="content"
              class="content-editor"
              type="textarea"
              resize="none"
              spellcheck="false"
            />
            <div v-else class="markdown-preview" v-html="renderedContent" />
          </section>

          <section v-else class="empty-state compact">
            <el-icon :size="44"><FolderOpened /></el-icon>
            <span>当前选择的是目录：{{ activePath }}</span>
          </section>
        </template>
      </main>
    </section>

    <el-dialog v-model="createDialogVisible" :title="createType === 'file' ? '新建文件' : '新建目录'" width="420px">
      <el-form label-position="top">
        <el-form-item label="目标路径">
          <el-input v-model="createPath" placeholder="例如：wiki/sources/example.md" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="creating" :disabled="!createPath.trim()" @click="handleCreate">创建</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="workflowDialogVisible" :title="workflowTitle" width="520px">
      <el-form label-position="top">
        <el-form-item v-if="workflowAction === 'ingest'" label="源文件路径">
          <el-input v-model="workflowForm.path" placeholder="raw/example.md" />
        </el-form-item>
        <template v-if="workflowAction === 'query'">
          <el-form-item label="问题">
            <el-input v-model="workflowForm.question" type="textarea" :rows="4" placeholder="输入要查询 Wiki 的问题" />
          </el-form-item>
          <el-form-item label="保存结果">
            <el-switch v-model="workflowForm.save" active-text="保存" inactive-text="不保存" />
          </el-form-item>
          <el-form-item v-if="workflowForm.save" label="保存路径">
            <el-input v-model="workflowForm.save_path" placeholder="syntheses/my-analysis.md，留空则由脚本询问" />
          </el-form-item>
        </template>
        <template v-if="workflowAction === 'health'">
          <el-form-item label="输出选项">
            <el-checkbox v-model="workflowForm.json_output">JSON 输出</el-checkbox>
            <el-checkbox v-model="workflowForm.save">保存到 wiki/health-report.md</el-checkbox>
          </el-form-item>
        </template>
        <template v-if="workflowAction === 'lint'">
          <el-form-item label="输出选项">
            <el-checkbox v-model="workflowForm.save">保存到 wiki/lint-report.md</el-checkbox>
          </el-form-item>
        </template>
        <template v-if="workflowAction === 'build_graph'">
          <el-form-item label="构建选项">
            <el-checkbox v-model="workflowForm.no_infer">跳过语义推断</el-checkbox>
            <el-checkbox v-model="workflowForm.clean">清理缓存后全量重建</el-checkbox>
          </el-form-item>
        </template>
        <template v-if="workflowAction === 'graph_report'">
          <el-form-item label="报告选项">
            <el-switch v-model="workflowForm.save" active-text="保存到 graph/graph-report.md" inactive-text="只输出" />
          </el-form-item>
        </template>
      </el-form>
      <template #footer>
        <el-button @click="workflowDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="ingesting" :disabled="!canRunWorkflow" @click="runDialogWorkflow">执行</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import {
  Check,
  Delete,
  Document,
  DocumentAdd,
  FolderAdd,
  FolderOpened,
  Loading,
  Refresh,
  Search,
  Upload,
} from "@element-plus/icons-vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { Marked } from "marked";
import DOMPurify from "dompurify";
import * as llmWikiApi from "@/api/llmWiki";
import type { LlmWikiFile, LlmWikiNode } from "@/api/llmWiki";

const marked = new Marked();
const modeOptions = [
  { label: "编辑", value: "edit" },
  { label: "预览", value: "preview" },
];

const loading = ref(false);
const saving = ref(false);
const creating = ref(false);
const ingesting = ref(false);
const keyword = ref("");
const tree = ref<LlmWikiNode[]>([]);
const activePath = ref("");
const activeNode = ref<LlmWikiNode | null>(null);
const activeFile = ref<LlmWikiFile | null>(null);
const content = ref("");
const originalContent = ref("");
const mode = ref("edit");
const uploadInputRef = ref<HTMLInputElement | null>(null);
const createDialogVisible = ref(false);
const createType = ref<"file" | "directory">("file");
const createPath = ref("");
const workflowDialogVisible = ref(false);
const workflowAction = ref<llmWikiApi.LlmWikiWorkflowPayload["action"]>("ingest");
const workflowForm = ref({
  path: "",
  question: "",
  save: false,
  save_path: "",
  json_output: false,
  no_infer: false,
  clean: false,
});
const ingestLogs = ref<Array<{ type: "status" | "tool" | "done" | "error"; title: string; content: string }>>([]);
const ingestOutput = ref("");

const expandedKeys = computed(() => tree.value.map((node) => node.path));
const dirty = computed(() => activeFile.value?.editable && content.value !== originalContent.value);
const isMarkdown = computed(() => activeFile.value?.path.toLowerCase().endsWith(".md"));
const workflowTitle = computed(() => {
  const titles = {
    ingest: "摄取源文件",
    query: "查询 Wiki",
    health: "健康检查",
    lint: "内容质量检查",
    build_graph: "构建知识图谱",
    graph_report: "图谱报告",
  };
  return titles[workflowAction.value];
});
const canRunWorkflow = computed(() => {
  if (workflowAction.value === "ingest") return Boolean(workflowForm.value.path.trim());
  if (workflowAction.value === "query") return Boolean(workflowForm.value.question.trim());
  return true;
});
const activeDirectory = computed(() => {
  if (!activeNode.value) return "wiki";
  if (activeNode.value.type === "directory") return activeNode.value.path;
  const parts = activeNode.value.path.split("/");
  parts.pop();
  return parts.join("/") || "wiki";
});
const renderedContent = computed(() => {
  const raw = marked.parse(content.value || "") as string;
  return DOMPurify.sanitize(raw);
});
const filteredTree = computed(() => {
  const kw = keyword.value.trim().toLowerCase();
  if (!kw) return tree.value;
  const filterNode = (node: LlmWikiNode): LlmWikiNode | null => {
    const children = (node.children || []).map(filterNode).filter(Boolean) as LlmWikiNode[];
    if (node.name.toLowerCase().includes(kw) || node.path.toLowerCase().includes(kw) || children.length) {
      return { ...node, children };
    }
    return null;
  };
  return tree.value.map(filterNode).filter(Boolean) as LlmWikiNode[];
});

onMounted(() => {
  loadTree();
});

async function loadTree() {
  loading.value = true;
  try {
    tree.value = await llmWikiApi.getTree();
  } finally {
    loading.value = false;
  }
}

async function handleNodeClick(node: LlmWikiNode) {
  if (dirty.value) {
    try {
      await ElMessageBox.confirm("当前文件有未保存修改，继续切换？", "未保存修改", { type: "warning" });
    } catch {
      return;
    }
  }
  activeNode.value = node;
  activePath.value = node.path;
  mode.value = "edit";
  if (node.type === "file") {
    activeFile.value = await llmWikiApi.getFile(node.path);
    content.value = activeFile.value.content;
    originalContent.value = activeFile.value.content;
  } else {
    activeFile.value = null;
    content.value = "";
    originalContent.value = "";
  }
}

async function handleSave() {
  if (!activeFile.value) return;
  saving.value = true;
  try {
    activeFile.value = await llmWikiApi.saveFile(activeFile.value.path, content.value);
    originalContent.value = activeFile.value.content;
    await loadTree();
    ElMessage.success("文件已保存");
  } finally {
    saving.value = false;
  }
}

function openCreateFile() {
  createType.value = "file";
  createPath.value = `${activeDirectory.value}/new-file.md`;
  createDialogVisible.value = true;
}

function openCreateDirectory() {
  createType.value = "directory";
  createPath.value = `${activeDirectory.value}/new-directory`;
  createDialogVisible.value = true;
}

async function handleCreate() {
  creating.value = true;
  try {
    const path = createPath.value.trim();
    if (createType.value === "file") {
      const file = await llmWikiApi.createFile(path, "");
      await loadTree();
      await handleNodeClick({ ...file, children: null });
    } else {
      await llmWikiApi.createDirectory(path);
      await loadTree();
    }
    createDialogVisible.value = false;
    ElMessage.success("创建成功");
  } finally {
    creating.value = false;
  }
}

async function handleUpload(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  input.value = "";
  if (!file) return;
  await llmWikiApi.uploadFile(activeDirectory.value, file);
  await loadTree();
  ElMessage.success("文件已上传");
}

async function handleDelete() {
  if (!activePath.value) return;
  await ElMessageBox.confirm(`确认删除「${activePath.value}」？`, "删除文件", { type: "warning" });
  await llmWikiApi.deletePath(activePath.value);
  activePath.value = "";
  activeNode.value = null;
  activeFile.value = null;
  content.value = "";
  originalContent.value = "";
  await loadTree();
  ElMessage.success("已删除");
}

function openWorkflow(action: llmWikiApi.LlmWikiWorkflowPayload["action"]) {
  workflowAction.value = action;
  workflowForm.value = {
    path: action === "ingest" && activeFile.value?.path.startsWith("raw/") ? activeFile.value.path : "raw/example.md",
    question: "",
    save: action === "graph_report",
    save_path: "",
    json_output: action === "health",
    no_infer: false,
    clean: false,
  };
  workflowDialogVisible.value = true;
}

async function runDialogWorkflow() {
  const payload: llmWikiApi.LlmWikiWorkflowPayload = {
    action: workflowAction.value,
    path: workflowForm.value.path.trim(),
    question: workflowForm.value.question.trim(),
    save: workflowForm.value.save,
    save_path: workflowForm.value.save_path.trim(),
    json_output: workflowForm.value.json_output,
    no_infer: workflowForm.value.no_infer,
    clean: workflowForm.value.clean,
  };
  workflowDialogVisible.value = false;
  await runWorkflow(payload);
}

async function runWorkflow(payload: llmWikiApi.LlmWikiWorkflowPayload) {
  if (ingesting.value) return;
  ingesting.value = true;
  ingestLogs.value = [];
  ingestOutput.value = "";
  try {
    await llmWikiApi.runWorkflow(payload, {
      onStatus(message) {
        ingestLogs.value.push({ type: "status", title: message || "开始执行", content: "" });
      },
      onToken(chunk) {
        ingestOutput.value += chunk;
      },
      onThinking(chunk) {
        if (!chunk.trim()) return;
        ingestLogs.value.push({ type: "status", title: "思考", content: chunk });
      },
      onToolResult(event) {
        ingestLogs.value.push({
          type: "tool",
          title: `工具：${event.name}`,
          content: event.content,
        });
      },
      onDone(content) {
        if (content && !ingestOutput.value) {
          ingestOutput.value = content;
        }
        ingestLogs.value.push({ type: "done", title: "执行完成", content: "" });
      },
      onError(error) {
        ingestLogs.value.push({ type: "error", title: "解析失败", content: error.message });
        ElMessage.error(error.message);
      },
    });
    await loadTree();
  } finally {
    ingesting.value = false;
  }
}

function clearIngestProgress() {
  ingestLogs.value = [];
  ingestOutput.value = "";
}

function formatDate(value: number) {
  if (!value) return "-";
  return new Date(value * 1000).toLocaleString("zh-CN", {
    timeZone: "Asia/Shanghai",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatSize(value: number) {
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  return `${(value / 1024 / 1024).toFixed(1)} MB`;
}
</script>

<style scoped>
.wiki-page {
  width: 100%;
  height: 100%;
  overflow: hidden;
  box-sizing: border-box;
  padding: 28px;
  background: #f6f8fb;
  color: #1f2937;
}

.page-header,
.header-actions,
.file-head,
.file-actions,
.tree-node {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.page-header {
  margin-bottom: 18px;
}

.page-header h1 {
  margin: 0 0 8px;
  font-size: 26px;
}

.page-header p,
.file-head p,
.empty-state p {
  margin: 0;
  color: #7b8798;
}

.wiki-shell {
  display: grid;
  grid-template-columns: minmax(260px, 320px) minmax(0, 1fr);
  gap: 18px;
  height: calc(100% - 78px);
  min-height: 0;
}

.wiki-tree,
.wiki-editor {
  min-height: 0;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: #ffffff;
}

.wiki-tree {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 14px;
  overflow: hidden;
}

.tree {
  flex: 1;
  overflow: auto;
}

.tree-node {
  justify-content: flex-start;
  min-width: 0;
}

.tree-node span:last-child {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tree-loading,
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  min-height: 220px;
  color: #7b8798;
  text-align: center;
}

.wiki-editor {
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.file-head {
  flex: none;
  padding: 16px 18px;
  border-bottom: 1px solid #e5e7eb;
}

.file-head h2 {
  margin: 0 0 6px;
  font-size: 18px;
  word-break: break-all;
}

.ingest-panel {
  flex: none;
  max-height: 260px;
  overflow: auto;
  padding: 14px 18px;
  border-bottom: 1px solid #e5e7eb;
  background: #f8fafc;
}

.ingest-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}

.ingest-head h3 {
  margin: 0 0 4px;
  font-size: 15px;
}

.ingest-head p {
  margin: 0;
  color: #7b8798;
  font-size: 13px;
}

.ingest-steps {
  display: grid;
  gap: 8px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.ingest-steps li,
.ingest-output {
  border: 1px solid #e5e7eb;
  border-radius: 6px;
  padding: 10px;
  background: #ffffff;
}

.ingest-steps strong,
.ingest-output strong {
  display: block;
  margin-bottom: 6px;
  font-size: 13px;
}

.ingest-steps pre,
.ingest-output pre {
  max-height: 120px;
  overflow: auto;
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  color: #475569;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  font-size: 12px;
  line-height: 1.5;
}

.log-done {
  border-color: #bbf7d0;
}

.log-error {
  border-color: #fecaca;
}

.ingest-output {
  margin-top: 10px;
}

.editor-body {
  flex: 1;
  min-height: 0;
  padding: 16px;
  overflow: auto;
}

.content-editor {
  height: 100%;
}

.content-editor :deep(.el-textarea__inner) {
  height: 100%;
  min-height: 480px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  line-height: 1.6;
}

.markdown-preview {
  max-width: 960px;
  line-height: 1.72;
}

.markdown-preview :deep(h1),
.markdown-preview :deep(h2),
.markdown-preview :deep(h3) {
  margin: 1.2em 0 0.5em;
}

.markdown-preview :deep(pre) {
  overflow: auto;
  padding: 12px;
  border-radius: 6px;
  background: #111827;
  color: #f9fafb;
}

.markdown-preview :deep(code) {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
}

.compact {
  min-height: 180px;
}

@media (max-width: 900px) {
  .wiki-page {
    overflow: auto;
    padding: 18px;
  }

  .page-header,
  .header-actions {
    align-items: stretch;
    flex-direction: column;
  }

  .wiki-shell {
    grid-template-columns: 1fr;
    height: auto;
  }

  .wiki-tree,
  .wiki-editor {
    min-height: 360px;
  }
}
</style>

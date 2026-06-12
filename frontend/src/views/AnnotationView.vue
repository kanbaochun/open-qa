<template>
  <div class="annotation-page">
    <header class="page-header">
      <div class="title-wrap">
        <el-button v-if="selectedTask" :icon="ArrowLeft" text @click="backToTasks()">返回任务列表</el-button>
        <div>
          <h1>{{ selectedTask ? selectedTask.name : pageTitle }}</h1>
          <p>{{ selectedTask ? taskDescription : pageDescription }}</p>
        </div>
      </div>
      <div class="header-actions">
        <template v-if="!selectedTask">
          <el-input-number v-if="mode === 'manual'" v-model="extractCount" :min="1" :max="200" />
          <el-button v-if="mode === 'manual'" :icon="Download" :loading="acting" @click="handleExtract">抽取数据</el-button>
          <el-button v-else :icon="MagicStick" :loading="acting" @click="handleRunAuto">立即自动标注</el-button>
          <el-button :icon="Refresh" :loading="taskLoading" @click="loadTasks">刷新</el-button>
        </template>
        <template v-else>
          <el-button :icon="Refresh" :loading="loading" @click="loadAnnotations">刷新明细</el-button>
        </template>
      </div>
    </header>

    <section v-if="!selectedTask" class="task-panel">
      <el-table v-loading="taskLoading" :data="tasks" height="calc(100vh - 190px)" border>
        <el-table-column prop="name" label="任务名称" min-width="240" show-overflow-tooltip />
        <el-table-column prop="task_id" label="任务ID" min-width="210" show-overflow-tooltip />
        <el-table-column prop="total_count" label="标注数量" width="110" />
        <el-table-column prop="status" label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="taskStatusTag(row.status)">{{ taskStatusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="updated_at" label="更新时间" width="170">
          <template #default="{ row }">{{ formatDate(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="120" fixed="right">
          <template #default="{ row }">
            <el-button text type="primary" @click="openTask(row)">查看明细</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!taskLoading && !tasks.length" description="暂无标注任务" />
    </section>

    <template v-else>
      <section class="toolbar">
        <el-input
          v-model="keyword"
          :prefix-icon="Search"
          clearable
          placeholder="搜索用户ID、服务ID、消息ID、问题或答案"
          @keyup.enter="loadAnnotations"
          @clear="loadAnnotations"
        />
        <el-select v-model="status" placeholder="标注状态" clearable @change="loadAnnotations">
          <el-option label="待标注" value="pending" />
          <el-option label="正确" value="correct" />
          <el-option label="错误" value="error" />
          <el-option label="忽略" value="ignore" />
          <el-option label="无知识" value="new" />
        </el-select>
        <el-button type="primary" @click="loadAnnotations">查询</el-button>
      </section>

      <el-table v-loading="loading" :data="items" height="calc(100vh - 300px)" border>
        <el-table-column prop="updated_at" label="更新时间" width="165">
          <template #default="{ row }">{{ formatDate(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="95">
          <template #default="{ row }">
            <el-tag :type="statusTag(row.status)">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="user_id" label="用户ID" min-width="160" show-overflow-tooltip />
        <el-table-column prop="service_id" label="服务ID" min-width="170" show-overflow-tooltip />
        <el-table-column prop="user_message_id" label="用户消息ID" min-width="210" show-overflow-tooltip />
        <el-table-column prop="assistant_message_id" label="机器人消息ID" min-width="230" show-overflow-tooltip />
        <el-table-column prop="question" label="咨询内容" min-width="260" show-overflow-tooltip />
        <el-table-column prop="answer" label="回复内容" min-width="300" show-overflow-tooltip />
        <el-table-column label="操作" width="100" fixed="right">
          <template #default="{ row }">
            <el-button text type="primary" @click="openEdit(row)">标注</el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="pager">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          layout="total, sizes, prev, pager, next"
          :total="total"
          :page-sizes="[20, 50, 100, 200]"
          @current-change="loadAnnotations"
          @size-change="handleSizeChange"
        />
      </div>
    </template>

    <el-dialog v-model="editVisible" title="标注详情" width="760px">
      <div v-if="current" class="detail">
        <div class="meta-grid">
          <span>任务ID</span><strong>{{ current.task_id }}</strong>
          <span>用户ID</span><strong>{{ current.user_id }}</strong>
          <span>服务ID</span><strong>{{ current.service_id }}</strong>
          <span>用户消息ID</span><strong>{{ current.user_message_id }}</strong>
          <span>机器人消息ID</span><strong>{{ current.assistant_message_id }}</strong>
          <span>标注来源</span><strong>{{ current.mode === "auto" ? "自动标注" : "手工标注" }}</strong>
        </div>
        <h3>咨询内容</h3>
        <p>{{ current.question }}</p>
        <h3>回复内容</h3>
        <p>{{ current.answer || "-" }}</p>
        <el-form label-position="top">
          <el-form-item label="标注状态">
            <el-radio-group v-model="editForm.status">
              <el-radio-button label="correct">正确</el-radio-button>
              <el-radio-button label="error">错误</el-radio-button>
              <el-radio-button label="ignore">忽略</el-radio-button>
              <el-radio-button label="new">新增</el-radio-button>
            </el-radio-group>
          </el-form-item>
          <el-form-item v-if="editForm.status === 'error'" label="正确答案">
            <el-input v-model="editForm.correct_answer" type="textarea" :rows="4" />
          </el-form-item>
          <el-form-item v-if="editForm.status === 'new'" label="新增推荐答案">
            <el-input v-model="editForm.recommended_answer" type="textarea" :rows="4" />
          </el-form-item>
          <el-form-item label="备注">
            <el-input v-model="editForm.note" type="textarea" :rows="3" />
          </el-form-item>
        </el-form>
      </div>
      <template #footer>
        <el-button @click="editVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSave">保存标注</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import { ArrowLeft, Download, MagicStick, Refresh, Search } from "@element-plus/icons-vue";
import { ElMessage } from "element-plus";
import * as annotationApi from "@/api/annotations";
import type { AnnotationItem, AnnotationMode, AnnotationStatus, AnnotationTaskItem } from "@/api/annotations";

const props = defineProps<{ mode: AnnotationMode }>();

const taskLoading = ref(false);
const loading = ref(false);
const acting = ref(false);
const saving = ref(false);
const keyword = ref("");
const status = ref("");
const page = ref(1);
const pageSize = ref(50);
const total = ref(0);
const extractCount = ref(20);
const tasks = ref<AnnotationTaskItem[]>([]);
const selectedTask = ref<AnnotationTaskItem | null>(null);
const items = ref<AnnotationItem[]>([]);
const editVisible = ref(false);
const current = ref<AnnotationItem | null>(null);
const editForm = reactive({
  status: "correct" as AnnotationStatus,
  correct_answer: "",
  recommended_answer: "",
  note: "",
});

const pageTitle = computed(() => props.mode === "auto" ? "自动标注任务" : "手工标注任务");
const pageDescription = computed(() => (
  props.mode === "auto"
    ? "自动标注按天生成任务，每天保留一个任务，可点击进入查看标注明细。"
    : "每次抽取都会生成一个手工标注任务，进入任务后再逐条标注。"
));
const taskDescription = computed(() => {
  if (!selectedTask.value) return "";
  return `${selectedTask.value.mode === "auto" ? "自动标注" : "手工标注"} · ${selectedTask.value.total_count} 条 · ${formatDate(selectedTask.value.updated_at)}`;
});

onMounted(loadTasks);
watch(() => props.mode, () => {
  backToTasks(false);
  loadTasks();
});

async function loadTasks() {
  taskLoading.value = true;
  try {
    const res = await annotationApi.getAnnotationTasks(props.mode);
    tasks.value = res.items;
  } finally {
    taskLoading.value = false;
  }
}

async function selectTaskById(taskId: string) {
  await loadTasks();
  const task = tasks.value.find((item) => item.task_id === taskId);
  if (task) {
    await openTask(task);
  }
}

async function openTask(task: AnnotationTaskItem) {
  selectedTask.value = task;
  page.value = 1;
  status.value = "";
  keyword.value = "";
  await loadAnnotations();
}

function backToTasks(shouldLoad = true) {
  selectedTask.value = null;
  items.value = [];
  total.value = 0;
  page.value = 1;
  status.value = "";
  keyword.value = "";
  if (shouldLoad) loadTasks();
}

async function loadAnnotations() {
  if (!selectedTask.value) return;
  loading.value = true;
  try {
    const res = await annotationApi.getAnnotations({
      mode: props.mode,
      task_id: selectedTask.value.task_id,
      status: status.value,
      keyword: keyword.value.trim(),
      limit: pageSize.value,
      offset: (page.value - 1) * pageSize.value,
    });
    items.value = res.items;
    total.value = res.total;
  } finally {
    loading.value = false;
  }
}

async function handleRunAuto() {
  acting.value = true;
  try {
    const res = await annotationApi.runAutoAnnotation();
    ElMessage.success(`自动标注完成，处理 ${res.processed} 条`);
    await selectTaskById(res.task_id);
  } finally {
    acting.value = false;
  }
}

async function handleExtract() {
  acting.value = true;
  try {
    const res = await annotationApi.extractManualAnnotations(extractCount.value);
    ElMessage.success(`已抽取 ${res.extracted} 条待标注数据`);
    await selectTaskById(res.task_id);
  } finally {
    acting.value = false;
  }
}

function handleSizeChange() {
  page.value = 1;
  loadAnnotations();
}

function openEdit(item: AnnotationItem) {
  current.value = item;
  editForm.status = item.status === "pending" ? "correct" : item.status;
  editForm.correct_answer = item.correct_answer || "";
  editForm.recommended_answer = item.recommended_answer || "";
  editForm.note = item.note || "";
  editVisible.value = true;
}

async function handleSave() {
  if (!current.value) return;
  saving.value = true;
  try {
    const saved = await annotationApi.updateAnnotation(current.value.id, { ...editForm });
    const index = items.value.findIndex((item) => item.id === saved.id);
    if (index >= 0) items.value.splice(index, 1, saved);
    editVisible.value = false;
    ElMessage.success("标注已保存");
  } finally {
    saving.value = false;
  }
}

function statusLabel(value: string) {
  return ({ pending: "待标注", correct: "正确", error: "错误", ignore: "忽略", new: "无知识" } as Record<string, string>)[value] || value;
}

function statusTag(value: string): "success" | "warning" | "info" | "danger" | undefined {
  const map: Record<string, "success" | "warning" | "info" | "danger"> = {
    correct: "success",
    error: "danger",
    ignore: "info",
    new: "warning",
  };
  return map[value];
}

function taskStatusLabel(value: string) {
  return ({ pending: "待处理", running: "处理中", done: "已完成", failed: "失败" } as Record<string, string>)[value] || value;
}

function taskStatusTag(value: string): "success" | "warning" | "info" | "danger" | undefined {
  const map: Record<string, "success" | "warning" | "info" | "danger"> = {
    done: "success",
    running: "warning",
    pending: "info",
    failed: "danger",
  };
  return map[value];
}

function formatDate(value: string) {
  if (!value) return "-";
  return new Date(value).toLocaleString("zh-CN", {
    timeZone: "Asia/Shanghai",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}
</script>

<style scoped>
.annotation-page {
  width: 100%;
  height: 100%;
  overflow: auto;
  box-sizing: border-box;
  padding: 28px;
  background: #f6f8fb;
  color: #1f2937;
}

.page-header,
.header-actions,
.toolbar,
.title-wrap {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
}

.page-header {
  margin-bottom: 18px;
}

.title-wrap {
  justify-content: flex-start;
  min-width: 0;
}

.page-header h1 {
  margin: 0 0 8px;
  font-size: 26px;
}

.page-header p {
  margin: 0;
  color: #7b8798;
}

.task-panel {
  position: relative;
}

.task-panel .el-empty {
  margin-top: 80px;
}

.toolbar {
  justify-content: flex-start;
  margin-bottom: 16px;
}

.toolbar .el-input {
  max-width: 460px;
}

.toolbar .el-select {
  width: 150px;
}

.pager {
  display: flex;
  justify-content: flex-end;
  padding-top: 16px;
}

.detail {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.meta-grid {
  display: grid;
  grid-template-columns: 110px minmax(0, 1fr);
  gap: 10px 14px;
  padding: 14px;
  border-radius: 8px;
  background: #f8fafc;
}

.meta-grid span {
  color: #64748b;
}

.meta-grid strong {
  overflow-wrap: anywhere;
}

.detail h3 {
  margin: 10px 0 0;
}

.detail p {
  margin: 0;
  padding: 14px;
  border-radius: 8px;
  background: #f8fafc;
  color: #334155;
  line-height: 1.7;
  white-space: pre-wrap;
}

@media (max-width: 760px) {
  .annotation-page {
    padding: 18px;
  }

  .page-header,
  .header-actions,
  .toolbar {
    align-items: stretch;
    flex-direction: column;
  }

  .title-wrap {
    align-items: flex-start;
    flex-direction: column;
  }
}
</style>

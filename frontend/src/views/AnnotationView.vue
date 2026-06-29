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
          <template v-else>
            <el-button type="primary" @click="openCreateAutoTask">创建自动标注任务</el-button>
            <el-button @click="openModelConfig">模型配置</el-button>
            <el-button :icon="MagicStick" :loading="acting" @click="handleRunAuto">立即自动标注</el-button>
          </template>
          <el-button :icon="Refresh" :loading="taskLoading" @click="loadTasks">刷新</el-button>
        </template>
        <template v-else>
          <el-button :icon="Refresh" :loading="loading" @click="loadAnnotations">刷新明细</el-button>
          <el-button :icon="Download" :loading="downloading" @click="handleDownload">下载明细</el-button>
        </template>
      </div>
    </header>

    <section v-if="!selectedTask && mode === 'auto'" class="auto-setting-panel">
      <div class="setting-head">
        <div>
          <h2>自动标注概览</h2>
          <p>
            当前状态：
            <el-tag :type="autoSetting.enabled ? 'success' : 'info'">
              {{ autoSetting.enabled ? "已启动" : "未启动" }}
            </el-tag>
            <el-tag v-if="autoSetting.running" type="warning">执行中</el-tag>
          </p>
        </div>
        <div class="setting-actions">
          <el-button type="danger" plain :loading="settingSaving" @click="handleStopAuto">停止</el-button>
        </div>
      </div>
      <div v-loading="settingLoading" class="setting-summary">
        <div><span>执行时间</span><strong>{{ autoSetting.schedule_time || "-" }}</strong></div>
        <div><span>时间周期</span><strong>最近 {{ autoSetting.recent_hours }} 小时</strong></div>
        <div><span>机器人</span><strong>{{ currentRobotName }}</strong></div>
        <div><span>用户类型</span><strong>{{ currentUserTypeLabel }}</strong></div>
        <div><span>模型配置</span><strong>{{ currentModelLabel }}</strong></div>
        <div><span>最近执行</span><strong>{{ formatDate(autoSetting.last_run_at) }}</strong></div>
      </div>
    </section>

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
      <section class="stats-grid">
        <div class="metric-card">
          <span>准确率</span>
          <strong>{{ formatAccuracy(stats.accuracy) }}</strong>
        </div>
        <div class="metric-card">
          <span>总条数</span>
          <strong>{{ stats.total }}</strong>
        </div>
        <div class="metric-card metric-success">
          <span>正确量</span>
          <strong>{{ stats.correct }}</strong>
        </div>
        <div class="metric-card metric-danger">
          <span>错误量</span>
          <strong>{{ stats.error }}</strong>
        </div>
        <div class="metric-card metric-muted">
          <span>忽略量</span>
          <strong>{{ stats.ignore }}</strong>
        </div>
      </section>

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

    <el-dialog v-model="taskSettingVisible" title="创建自动标注任务" width="720px">
      <el-form v-loading="settingLoading" class="setting-form" label-position="top">
        <div class="setting-grid task-setting-grid">
          <el-form-item label="执行时间">
            <el-input v-model="settingForm.schedule_time" placeholder="02:00" maxlength="5" />
          </el-form-item>
          <el-form-item label="每次处理数量">
            <el-input-number v-model="settingForm.limit" :min="1" :max="200" />
          </el-form-item>
          <el-form-item label="时间周期">
            <el-input-number v-model="settingForm.recent_hours" :min="0" :max="720" />
          </el-form-item>
          <el-form-item label="机器人">
            <el-select v-model="settingForm.robot_id" clearable placeholder="全部机器人">
              <el-option v-for="robot in robots" :key="robot.id" :label="robot.name" :value="robot.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="用户类型">
            <el-select v-model="settingForm.user_type" clearable placeholder="全部用户">
              <el-option label="访客" value="guest" />
              <el-option label="登录用户" value="member" />
              <el-option label="管理员" value="admin" />
            </el-select>
          </el-form-item>
        </div>
      </el-form>
      <template #footer>
        <el-button @click="taskSettingVisible = false">取消</el-button>
        <el-button :loading="settingSaving" @click="handleSaveAutoSetting">保存任务</el-button>
        <el-button type="primary" :loading="settingSaving" @click="handleStartAuto">保存并启动</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="modelConfigVisible" title="模型配置" size="640px">
      <el-form v-loading="settingLoading" class="setting-form model-config-form" label-position="top">
        <div class="setting-grid model-setting-grid">
          <el-form-item label="模型接入模式">
            <el-select v-model="settingForm.model_mode">
              <el-option label="当前模型配置" value="system" />
              <el-option label="OpenAI 兼容接口" value="openai_compatible" />
              <el-option label="Anthropic 协议" value="anthropic" />
            </el-select>
          </el-form-item>
          <el-form-item label="模型名称">
            <el-input v-model="settingForm.model_name" placeholder="留空使用当前模型配置" />
          </el-form-item>
          <el-form-item v-if="settingForm.model_mode !== 'system'" label="接口地址">
            <el-input v-model="settingForm.api_base_url" :placeholder="apiBaseUrlPlaceholder" />
          </el-form-item>
          <el-form-item v-if="settingForm.model_mode !== 'system'" label="API Key">
            <el-input
              v-model="settingForm.api_key"
              type="password"
              show-password
              :placeholder="autoSetting.api_key_set ? '已配置，留空则不修改' : '请输入 API Key'"
            />
          </el-form-item>
        </div>
        <el-form-item label="自动标注提示词">
          <el-input
            v-model="settingForm.prompt"
            class="prompt-input"
            type="textarea"
            :rows="14"
            placeholder="可使用 {question}、{answer}、{evidence} 注入问题、回答和检索证据"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <div class="drawer-footer">
          <el-button @click="modelConfigVisible = false">取消</el-button>
          <el-button type="primary" :loading="settingSaving" @click="handleSaveModelConfig">保存模型配置</el-button>
        </div>
      </template>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import { ArrowLeft, Download, MagicStick, Refresh, Search } from "@element-plus/icons-vue";
import { ElMessage } from "element-plus";
import * as annotationApi from "@/api/annotations";
import type {
  AnnotationItem,
  AnnotationMode,
  AutoAnnotationModelMode,
  AnnotationStatus,
  AnnotationTaskItem,
  AutoAnnotationSetting,
} from "@/api/annotations";
import { getRobotConfigCollection, type ConsultPageConfig } from "@/api/consultPage";

const props = defineProps<{ mode: AnnotationMode }>();

const taskLoading = ref(false);
const loading = ref(false);
const acting = ref(false);
const saving = ref(false);
const downloading = ref(false);
const settingLoading = ref(false);
const settingSaving = ref(false);
const keyword = ref("");
const status = ref("");
const page = ref(1);
const pageSize = ref(50);
const total = ref(0);
const stats = ref({
  total: 0,
  correct: 0,
  error: 0,
  ignore: 0,
  pending: 0,
  new: 0,
  accuracy: 0,
});
const extractCount = ref(20);
const tasks = ref<AnnotationTaskItem[]>([]);
const selectedTask = ref<AnnotationTaskItem | null>(null);
const items = ref<AnnotationItem[]>([]);
const robots = ref<ConsultPageConfig[]>([]);
const editVisible = ref(false);
const taskSettingVisible = ref(false);
const modelConfigVisible = ref(false);
const current = ref<AnnotationItem | null>(null);
const autoSetting = ref<AutoAnnotationSetting>({
  id: 0,
  enabled: false,
  running: false,
  schedule_time: "02:00",
  limit: 200,
  recent_hours: 24,
  robot_id: "",
  user_type: "",
  model_mode: "system",
  model_name: "",
  api_base_url: "",
  api_key_set: false,
  prompt: "",
  last_run_at: "",
  last_task_id: "",
  last_result: {},
  created_at: "",
  updated_at: "",
});
const settingForm = reactive({
  schedule_time: "02:00",
  limit: 200,
  recent_hours: 24,
  robot_id: "",
  user_type: "",
  model_mode: "system" as AutoAnnotationModelMode,
  model_name: "",
  api_base_url: "",
  api_key: "",
  prompt: "",
});
const editForm = reactive({
  status: "correct" as AnnotationStatus,
  correct_answer: "",
  recommended_answer: "",
  note: "",
});

const pageTitle = computed(() => props.mode === "auto" ? "自动标注任务" : "手工标注任务");
const pageDescription = computed(() => (
  props.mode === "auto"
    ? "创建自动标注任务后按设定条件执行，可点击任务进入查看标注明细。"
    : "每次抽取都会生成一个手工标注任务，进入任务后再逐条标注。"
));
const taskDescription = computed(() => {
  if (!selectedTask.value) return "";
  return `${selectedTask.value.mode === "auto" ? "自动标注" : "手工标注"} · ${selectedTask.value.total_count} 条 · ${formatDate(selectedTask.value.updated_at)}`;
});
const currentRobotName = computed(() => {
  if (!autoSetting.value.robot_id) return "全部机器人";
  return robots.value.find((robot) => robot.id === autoSetting.value.robot_id)?.name || autoSetting.value.robot_id;
});
const currentUserTypeLabel = computed(() => userTypeLabel(autoSetting.value.user_type));
const currentModelLabel = computed(() => {
  const modeLabel = modelModeLabel(autoSetting.value.model_mode);
  return autoSetting.value.model_name ? `${modeLabel} · ${autoSetting.value.model_name}` : modeLabel;
});
const apiBaseUrlPlaceholder = computed(() => (
  settingForm.model_mode === "anthropic" ? "https://api.anthropic.com" : "https://example.com/v1"
));

onMounted(async () => {
  await loadTasks();
  if (props.mode === "auto") await loadAutoContext();
});
watch(() => props.mode, async () => {
  backToTasks(false);
  await loadTasks();
  if (props.mode === "auto") await loadAutoContext();
});

async function loadAutoContext() {
  await Promise.all([loadAutoSetting(), loadRobots()]);
}

async function loadRobots() {
  try {
    const res = await getRobotConfigCollection();
    robots.value = res.robots;
  } catch {
    robots.value = [];
  }
}

async function loadAutoSetting() {
  settingLoading.value = true;
  try {
    const res = await annotationApi.getAutoAnnotationSetting();
    applyAutoSetting(res);
  } finally {
    settingLoading.value = false;
  }
}

function applyAutoSetting(setting: AutoAnnotationSetting) {
  autoSetting.value = setting;
  settingForm.schedule_time = setting.schedule_time || "02:00";
  settingForm.limit = setting.limit || 200;
  settingForm.recent_hours = setting.recent_hours ?? 24;
  settingForm.robot_id = setting.robot_id || "";
  settingForm.user_type = setting.user_type || "";
  settingForm.model_mode = setting.model_mode || "system";
  settingForm.model_name = setting.model_name || "";
  settingForm.api_base_url = setting.api_base_url || "";
  settingForm.api_key = "";
  settingForm.prompt = setting.prompt || "";
}

async function openCreateAutoTask() {
  await loadAutoContext();
  taskSettingVisible.value = true;
}

async function openModelConfig() {
  await loadAutoContext();
  modelConfigVisible.value = true;
}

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
    resetStats();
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
    stats.value = res.stats;
  } finally {
    loading.value = false;
  }
}

async function handleDownload() {
  if (!selectedTask.value) return;
  downloading.value = true;
  try {
    const blob = await annotationApi.downloadAnnotations({
      mode: props.mode,
      task_id: selectedTask.value.task_id,
      status: status.value,
      keyword: keyword.value.trim(),
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    const modeLabel = props.mode === "auto" ? "自动标注" : "手动标注";
    link.href = url;
    link.download = `${modeLabel}-${selectedTask.value.task_id}-明细.csv`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  } finally {
    downloading.value = false;
  }
}

async function handleRunAuto() {
  acting.value = true;
  try {
    const res = await annotationApi.runAutoAnnotation();
    ElMessage.success(`自动标注完成，处理 ${res.processed} 条`);
    await loadAutoSetting();
    if (res.task_id) await selectTaskById(res.task_id);
  } finally {
    acting.value = false;
  }
}

async function handleSaveAutoSetting() {
  settingSaving.value = true;
  try {
    const saved = await annotationApi.updateAutoAnnotationSetting({ ...settingForm });
    applyAutoSetting(saved);
    taskSettingVisible.value = false;
    ElMessage.success("自动标注设定已保存");
  } finally {
    settingSaving.value = false;
  }
}

async function handleSaveModelConfig() {
  settingSaving.value = true;
  try {
    const saved = await annotationApi.updateAutoAnnotationSetting({ ...settingForm });
    applyAutoSetting(saved);
    modelConfigVisible.value = false;
    ElMessage.success("模型配置已保存");
  } finally {
    settingSaving.value = false;
  }
}

async function handleStartAuto() {
  settingSaving.value = true;
  try {
    await annotationApi.updateAutoAnnotationSetting({ ...settingForm });
    const saved = await annotationApi.startAutoAnnotation();
    applyAutoSetting(saved);
    taskSettingVisible.value = false;
    ElMessage.success("自动标注已启动");
  } finally {
    settingSaving.value = false;
  }
}

async function handleStopAuto() {
  settingSaving.value = true;
  try {
    const saved = await annotationApi.stopAutoAnnotation();
    applyAutoSetting(saved);
    ElMessage.success("自动标注已停止");
  } finally {
    settingSaving.value = false;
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
    await loadAnnotations();
    ElMessage.success("标注已保存");
  } finally {
    saving.value = false;
  }
}

function resetStats() {
  stats.value = {
    total: 0,
    correct: 0,
    error: 0,
    ignore: 0,
    pending: 0,
    new: 0,
    accuracy: 0,
  };
}

function formatAccuracy(value: number) {
  return `${Number(value || 0).toFixed(2)}%`;
}

function statusLabel(value: string) {
  return ({ pending: "待标注", correct: "正确", error: "错误", ignore: "忽略", new: "无知识" } as Record<string, string>)[value] || value;
}

function userTypeLabel(value: string) {
  return ({ guest: "访客", member: "登录用户", admin: "管理员" } as Record<string, string>)[value] || "全部用户";
}

function modelModeLabel(value: string) {
  return ({
    system: "当前模型配置",
    openai_compatible: "OpenAI 兼容接口",
    anthropic: "Anthropic 协议",
  } as Record<string, string>)[value] || "当前模型配置";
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

.auto-setting-panel {
  margin-bottom: 18px;
  padding: 18px;
  border: 1px solid #dbe7f3;
  border-radius: 8px;
  background: #ffffff;
  box-shadow: 0 8px 24px rgb(31 78 121 / 6%);
}

.setting-head,
.setting-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.setting-head {
  margin-bottom: 16px;
}

.setting-head h2 {
  margin: 0 0 6px;
  font-size: 18px;
  color: #17324d;
}

.setting-head p {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0;
  color: #64748b;
}

.setting-form :deep(.el-form-item) {
  margin-bottom: 14px;
}

.setting-summary {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}

.setting-summary div {
  min-width: 0;
  padding: 12px 14px;
  border: 1px solid #e6eef7;
  border-radius: 8px;
  background: #f8fbff;
}

.setting-summary span {
  display: block;
  margin-bottom: 6px;
  color: #64748b;
  font-size: 13px;
}

.setting-summary strong {
  display: block;
  overflow: hidden;
  color: #17324d;
  font-size: 15px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.setting-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0 14px;
}

.task-setting-grid {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.model-setting-grid {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.setting-grid :deep(.el-select),
.setting-grid :deep(.el-input),
.setting-grid :deep(.el-input-number) {
  width: 100%;
}

.prompt-input :deep(textarea) {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  line-height: 1.6;
}

.drawer-footer {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
}

.task-panel .el-empty {
  margin-top: 80px;
}

.toolbar {
  justify-content: flex-start;
  margin-bottom: 16px;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.metric-card {
  min-width: 0;
  padding: 14px 16px;
  border: 1px solid #e6eef7;
  border-radius: 8px;
  background: #ffffff;
}

.metric-card span {
  display: block;
  margin-bottom: 8px;
  color: #64748b;
  font-size: 13px;
}

.metric-card strong {
  display: block;
  color: #17324d;
  font-size: 24px;
  font-weight: 700;
}

.metric-success strong {
  color: #15803d;
}

.metric-danger strong {
  color: #b91c1c;
}

.metric-muted strong {
  color: #64748b;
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
  .toolbar,
  .setting-head,
  .setting-actions {
    align-items: stretch;
    flex-direction: column;
  }

  .title-wrap {
    align-items: flex-start;
    flex-direction: column;
  }

  .setting-grid {
    grid-template-columns: 1fr;
  }

  .setting-summary {
    grid-template-columns: 1fr;
  }

  .stats-grid {
    grid-template-columns: 1fr;
  }
}
</style>

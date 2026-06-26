<template>
  <div class="service-record-page" :class="{ embedded: props.embedded }">
    <header v-if="!props.embedded" class="page-header">
      <div>
        <h1>服务记录</h1>
        <p>查看前台用户咨询时产生的服务记录。</p>
      </div>
      <div class="header-actions">
        <el-button type="danger" plain :loading="clearing" @click="clearRecords">清空记录</el-button>
        <el-button :icon="Refresh" :loading="loading" @click="loadRecords">刷新</el-button>
      </div>
    </header>

    <section class="toolbar">
      <el-input
        v-model="keyword"
        :prefix-icon="Search"
        clearable
        placeholder="搜索机器人、用户、服务、消息、咨询内容或回复内容"
        @keyup.enter="loadRecords"
        @clear="loadRecords"
      />
      <el-select v-model="userType" placeholder="用户类型" clearable @change="loadRecords">
        <el-option label="游客" value="guest" />
        <el-option label="正式用户" value="formal" />
      </el-select>
      <el-button type="primary" @click="loadRecords">查询</el-button>
    </section>

    <el-table
      v-loading="loading"
      :data="records"
      :height="props.embedded ? 'calc(100vh - 330px)' : 'calc(100vh - 250px)'"
      border
    >
      <el-table-column prop="created_at" label="咨询时间" width="170">
        <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
      </el-table-column>
      <el-table-column prop="user_type" label="用户类型" width="110">
        <template #default="{ row }">
          <el-tag :type="row.user_type === 'formal' ? 'success' : 'info'">
            {{ row.user_type === "formal" ? "正式用户" : "游客" }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="robot_name" label="机器人" min-width="180" show-overflow-tooltip>
        <template #default="{ row }">
          <div class="robot-cell">
            <span>{{ displayRobotName(row) }}</span>
            <small v-if="row.robot_id">{{ row.robot_id }}</small>
          </div>
        </template>
      </el-table-column>
      <el-table-column prop="question" label="咨询内容" min-width="260" show-overflow-tooltip />
      <el-table-column prop="answer" label="回复内容" min-width="320" show-overflow-tooltip />
      <el-table-column label="操作" width="90" fixed="right">
        <template #default="{ row }">
          <el-button text type="primary" @click="openDetail(row)">详情</el-button>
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
        @current-change="loadRecords"
        @size-change="handleSizeChange"
      />
    </div>

    <el-dialog v-model="detailVisible" title="服务记录详情" width="720px">
      <div v-if="currentRecord" class="detail">
        <div class="meta-grid">
          <span>用户类型</span><strong>{{ currentRecord.user_type === "formal" ? "正式用户" : "游客" }}</strong>
          <span>机器人</span><strong>{{ displayRobotName(currentRecord) }}</strong>
          <span>机器人ID</span><strong>{{ currentRecord.robot_id || "-" }}</strong>
          <span>用户ID</span><strong>{{ currentRecord.user_id }}</strong>
          <span>服务ID</span><strong>{{ currentRecord.service_id }}</strong>
          <span>用户消息ID</span><strong>{{ currentRecord.user_message_id }}</strong>
          <span>机器人消息ID</span><strong>{{ currentRecord.assistant_message_id }}</strong>
          <span>咨询时间</span><strong>{{ formatDate(currentRecord.created_at) }}</strong>
        </div>
        <h3>咨询内容</h3>
        <p>{{ currentRecord.question }}</p>
        <h3>回复预览</h3>
        <div class="answer-preview markdown-content" v-html="renderedAnswer"></div>
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { Refresh, Search } from "@element-plus/icons-vue";
import { Marked } from "marked";
import DOMPurify from "dompurify";
import * as serviceRecordApi from "@/api/serviceRecords";
import type { ServiceRecordItem } from "@/api/serviceRecords";

const props = withDefaults(defineProps<{ embedded?: boolean }>(), {
  embedded: false,
});
const marked = new Marked();
const loading = ref(false);
const clearing = ref(false);
const keyword = ref("");
const userType = ref("");
const records = ref<ServiceRecordItem[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = ref(50);
const detailVisible = ref(false);
const currentRecord = ref<ServiceRecordItem | null>(null);
const renderedAnswer = computed(() => {
  const content = currentRecord.value?.answer?.trim();
  if (!content) return "-";
  return DOMPurify.sanitize(marked.parse(content) as string);
});

onMounted(() => {
  loadRecords();
});

async function loadRecords() {
  loading.value = true;
  try {
    const res = await serviceRecordApi.getServiceRecords({
      keyword: keyword.value.trim(),
      user_type: userType.value,
      limit: pageSize.value,
      offset: (page.value - 1) * pageSize.value,
    });
    records.value = res.items;
    total.value = res.total;
  } finally {
    loading.value = false;
  }
}

function handleSizeChange() {
  page.value = 1;
  loadRecords();
}

function openDetail(record: ServiceRecordItem) {
  currentRecord.value = record;
  detailVisible.value = true;
}

async function clearRecords() {
  await ElMessageBox.confirm(
    "清空后服务记录页将不再展示这些咨询消息，确认继续？",
    "清空服务记录",
    {
      type: "warning",
      confirmButtonText: "确认清空",
      cancelButtonText: "取消",
    },
  );
  clearing.value = true;
  try {
    const res = await serviceRecordApi.clearServiceRecords();
    records.value = [];
    total.value = 0;
    page.value = 1;
    detailVisible.value = false;
    currentRecord.value = null;
    ElMessage.success(`已清空 ${res.deleted} 条服务记录`);
  } finally {
    clearing.value = false;
  }
}

function displayRobotName(record: ServiceRecordItem) {
  return record.robot_name || (record.robot_id ? `机器人 ${record.robot_id}` : "未识别机器人");
}

function formatDate(value: string) {
  if (!value) return "-";
  return new Date(value).toLocaleString("zh-CN", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}
</script>

<style scoped>
.service-record-page {
  width: 100%;
  height: 100%;
  overflow: auto;
  box-sizing: border-box;
  padding: 28px;
  background: #f6f8fb;
  color: #1f2937;
}

.service-record-page.embedded {
  height: auto;
  overflow: visible;
  padding: 0;
  background: transparent;
}

.page-header,
.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.page-header {
  margin-bottom: 18px;
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.page-header h1 {
  margin: 0 0 8px;
  font-size: 26px;
}

.page-header p {
  margin: 0;
  color: #7b8798;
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

.robot-cell {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 2px;
}

.robot-cell span {
  overflow: hidden;
  color: #111827;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.robot-cell small {
  overflow: hidden;
  color: #94a3b8;
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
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
  grid-template-columns: 92px minmax(0, 1fr);
  gap: 10px 14px;
  padding: 14px;
  border-radius: 8px;
  background: #f8fafc;
}

.meta-grid span {
  color: #64748b;
}

.meta-grid strong {
  min-width: 0;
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

.answer-preview {
  max-height: 360px;
  overflow: auto;
  padding: 16px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  background: #f8fafc;
  color: #334155;
  line-height: 1.72;
}

.markdown-content :deep(*) {
  box-sizing: border-box;
}

.markdown-content :deep(p) {
  margin: 0 0 10px;
}

.markdown-content :deep(p:last-child) {
  margin-bottom: 0;
}

.markdown-content :deep(h1),
.markdown-content :deep(h2),
.markdown-content :deep(h3),
.markdown-content :deep(h4) {
  margin: 14px 0 8px;
  color: #0f172a;
  font-size: 16px;
  line-height: 1.4;
}

.markdown-content :deep(ul),
.markdown-content :deep(ol) {
  margin: 8px 0 10px;
  padding-left: 22px;
}

.markdown-content :deep(li) {
  margin: 4px 0;
}

.markdown-content :deep(a) {
  color: #2563eb;
  text-decoration: none;
}

.markdown-content :deep(a:hover) {
  text-decoration: underline;
}

.markdown-content :deep(blockquote) {
  margin: 10px 0;
  padding: 8px 12px;
  border-left: 3px solid #60a5fa;
  background: #eff6ff;
  color: #475569;
}

.markdown-content :deep(pre) {
  overflow: auto;
  margin: 10px 0;
  padding: 12px;
  border-radius: 8px;
  background: #0f172a;
  color: #e2e8f0;
}

.markdown-content :deep(code) {
  padding: 2px 5px;
  border-radius: 5px;
  background: #e2e8f0;
  color: #0f172a;
  font-family: "SFMono-Regular", Consolas, "Liberation Mono", monospace;
  font-size: 0.92em;
}

.markdown-content :deep(pre code) {
  padding: 0;
  background: transparent;
  color: inherit;
}

.markdown-content :deep(table) {
  width: 100%;
  margin: 10px 0;
  border-collapse: collapse;
  font-size: 14px;
}

.markdown-content :deep(th),
.markdown-content :deep(td) {
  padding: 8px 10px;
  border: 1px solid #cbd5e1;
  text-align: left;
}

.markdown-content :deep(th) {
  background: #e2e8f0;
}

.markdown-content :deep(img) {
  display: block;
  max-width: 100%;
  margin: 10px 0;
  border-radius: 8px;
}

@media (max-width: 760px) {
  .service-record-page {
    padding: 18px;
  }

  .page-header,
  .toolbar {
    align-items: stretch;
    flex-direction: column;
  }

  .toolbar .el-input,
  .toolbar .el-select {
    width: 100%;
    max-width: none;
  }
}
</style>

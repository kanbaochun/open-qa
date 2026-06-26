<template>
  <div class="quality-page" :class="{ embedded: props.embedded }">
    <header v-if="!props.embedded" class="page-header">
      <div>
        <h1>质量数据</h1>
        <p>记录 C 端用户对机器人回答的点赞、点踩反馈。</p>
      </div>
      <el-button :icon="Refresh" :loading="loading" @click="loadFeedbacks">刷新</el-button>
    </header>

    <section class="toolbar">
      <el-input
        v-model="keyword"
        :prefix-icon="Search"
        clearable
        placeholder="搜索机器人、服务ID、消息ID、用户ID、问题或答案"
        @keyup.enter="loadFeedbacks"
        @clear="loadFeedbacks"
      />
      <el-select v-model="feedbackType" placeholder="反馈类型" clearable @change="loadFeedbacks">
        <el-option label="点赞" value="like" />
        <el-option label="点踩" value="dislike" />
      </el-select>
      <el-button type="primary" @click="loadFeedbacks">查询</el-button>
    </section>

    <el-table
      v-loading="loading"
      :data="feedbacks"
      :height="props.embedded ? 'calc(100vh - 330px)' : 'calc(100vh - 250px)'"
      border
    >
      <el-table-column prop="updated_at" label="反馈时间" width="170">
        <template #default="{ row }">{{ formatDate(row.updated_at || row.created_at) }}</template>
      </el-table-column>
      <el-table-column prop="feedback_type" label="反馈" width="100">
        <template #default="{ row }">
          <el-tag :type="row.feedback_type === 'like' ? 'success' : 'danger'">
            {{ row.feedback_type === "like" ? "点赞" : "点踩" }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="robot_name" label="机器人" min-width="150" show-overflow-tooltip>
        <template #default="{ row }">{{ row.robot_name || row.robot_id }}</template>
      </el-table-column>
      <el-table-column prop="robot_id" label="机器人ID" min-width="150" show-overflow-tooltip />
      <el-table-column prop="service_id" label="服务ID" min-width="190" show-overflow-tooltip />
      <el-table-column prop="assistant_message_id" label="机器人消息ID" min-width="230" show-overflow-tooltip />
      <el-table-column prop="user_id" label="用户ID" min-width="180" show-overflow-tooltip />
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
        @current-change="loadFeedbacks"
        @size-change="handleSizeChange"
      />
    </div>

    <el-dialog v-model="detailVisible" title="质量反馈详情" width="760px">
      <div v-if="currentFeedback" class="detail">
        <div class="meta-grid">
          <span>反馈类型</span><strong>{{ currentFeedback.feedback_type === "like" ? "点赞" : "点踩" }}</strong>
          <span>机器人</span><strong>{{ currentFeedback.robot_name || "-" }}</strong>
          <span>机器人ID</span><strong>{{ currentFeedback.robot_id }}</strong>
          <span>服务ID</span><strong>{{ currentFeedback.service_id }}</strong>
          <span>机器人消息ID</span><strong>{{ currentFeedback.assistant_message_id }}</strong>
          <span>用户ID</span><strong>{{ currentFeedback.user_id || "-" }}</strong>
          <span>用户类型</span><strong>{{ currentFeedback.user_type === "formal" ? "正式用户" : "游客" }}</strong>
          <span>反馈时间</span><strong>{{ formatDate(currentFeedback.updated_at || currentFeedback.created_at) }}</strong>
        </div>
        <h3>咨询内容</h3>
        <p>{{ currentFeedback.question || "-" }}</p>
        <h3>回复内容</h3>
        <p>{{ currentFeedback.answer || "-" }}</p>
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { Refresh, Search } from "@element-plus/icons-vue";
import * as qualityApi from "@/api/quality";
import type { QualityFeedbackItem } from "@/api/quality";

const props = withDefaults(defineProps<{ embedded?: boolean }>(), {
  embedded: false,
});
const loading = ref(false);
const keyword = ref("");
const feedbackType = ref("");
const feedbacks = ref<QualityFeedbackItem[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = ref(50);
const detailVisible = ref(false);
const currentFeedback = ref<QualityFeedbackItem | null>(null);

onMounted(() => {
  loadFeedbacks();
});

async function loadFeedbacks() {
  loading.value = true;
  try {
    const res = await qualityApi.getQualityFeedbacks({
      keyword: keyword.value.trim(),
      feedback_type: feedbackType.value,
      limit: pageSize.value,
      offset: (page.value - 1) * pageSize.value,
    });
    feedbacks.value = res.items;
    total.value = res.total;
  } finally {
    loading.value = false;
  }
}

function handleSizeChange() {
  page.value = 1;
  loadFeedbacks();
}

function openDetail(feedback: QualityFeedbackItem) {
  currentFeedback.value = feedback;
  detailVisible.value = true;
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
.quality-page {
  width: 100%;
  height: 100%;
  overflow: auto;
  box-sizing: border-box;
  padding: 28px;
  background: #f6f8fb;
  color: #1f2937;
}

.quality-page.embedded {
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
  grid-template-columns: 108px minmax(0, 1fr);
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

@media (max-width: 760px) {
  .quality-page {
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

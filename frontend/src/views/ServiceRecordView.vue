<template>
  <div class="service-record-page">
    <header class="page-header">
      <div>
        <h1>服务记录</h1>
        <p>查看前台用户咨询时产生的服务记录。</p>
      </div>
      <el-button :icon="Refresh" :loading="loading" @click="loadRecords">刷新</el-button>
    </header>

    <section class="toolbar">
      <el-input
        v-model="keyword"
        :prefix-icon="Search"
        clearable
        placeholder="搜索用户ID、服务ID、消息ID、咨询内容或回复内容"
        @keyup.enter="loadRecords"
        @clear="loadRecords"
      />
      <el-select v-model="userType" placeholder="用户类型" clearable @change="loadRecords">
        <el-option label="游客" value="guest" />
        <el-option label="正式用户" value="formal" />
      </el-select>
      <el-button type="primary" @click="loadRecords">查询</el-button>
    </section>

    <el-table v-loading="loading" :data="records" height="calc(100vh - 250px)" border>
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
      <el-table-column prop="user_id" label="用户ID" min-width="190" show-overflow-tooltip />
      <el-table-column prop="service_id" label="服务ID" min-width="190" show-overflow-tooltip />
      <el-table-column prop="user_message_id" label="用户消息ID" min-width="210" show-overflow-tooltip />
      <el-table-column prop="assistant_message_id" label="机器人消息ID" min-width="230" show-overflow-tooltip />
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
          <span>用户ID</span><strong>{{ currentRecord.user_id }}</strong>
          <span>服务ID</span><strong>{{ currentRecord.service_id }}</strong>
          <span>用户消息ID</span><strong>{{ currentRecord.user_message_id }}</strong>
          <span>机器人消息ID</span><strong>{{ currentRecord.assistant_message_id }}</strong>
          <span>咨询时间</span><strong>{{ formatDate(currentRecord.created_at) }}</strong>
        </div>
        <h3>咨询内容</h3>
        <p>{{ currentRecord.question }}</p>
        <h3>回复内容</h3>
        <p>{{ currentRecord.answer || "-" }}</p>
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { Refresh, Search } from "@element-plus/icons-vue";
import * as serviceRecordApi from "@/api/serviceRecords";
import type { ServiceRecordItem } from "@/api/serviceRecords";

const loading = ref(false);
const keyword = ref("");
const userType = ref("");
const records = ref<ServiceRecordItem[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = ref(50);
const detailVisible = ref(false);
const currentRecord = ref<ServiceRecordItem | null>(null);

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

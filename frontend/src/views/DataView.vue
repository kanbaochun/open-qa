<template>
  <el-config-provider :locale="dataPageLocale">
  <div class="data-page">
    <header class="page-header">
      <div>
        <h1>数据管理</h1>
        <p>统一查看咨询数据、服务记录和质量反馈。</p>
      </div>
    </header>

    <el-tabs v-model="activeDataTab" class="data-tabs" @tab-change="handleDataTabChange">
      <el-tab-pane label="咨询数据" name="analytics">
        <div class="analytics-toolbar">
          <el-segmented v-model="selectedDays" :options="rangeOptions" @change="applyQuickRange" />
          <el-date-picker
            v-model="dateRange"
            type="daterange"
            value-format="YYYY-MM-DD"
            start-placeholder="开始日期"
            end-placeholder="结束日期"
            range-separator="至"
            :clearable="false"
            @change="loadAnalytics"
          />
          <el-select v-model="selectedRobotId" filterable clearable placeholder="全部机器人" @change="loadAnalytics">
            <el-option
              v-for="robot in robots"
              :key="robot.id"
              :label="robot.name || robot.brand.name || robot.id"
              :value="robot.id"
            />
          </el-select>
          <el-button :icon="Refresh" :loading="loading" @click="loadAnalytics">刷新</el-button>
        </div>

        <div v-if="loading && !analytics" class="loading-state">
          <el-icon class="is-loading" :size="24"><Loading /></el-icon>
          <span>数据加载中...</span>
        </div>

        <template v-else-if="analytics">
          <section class="metric-grid">
            <article class="metric-card">
              <span class="metric-label">咨询量</span>
              <strong>{{ analytics.summary.total_consultations }}</strong>
              <small>{{ analytics.range.start_date }} 至 {{ analytics.range.end_date }}</small>
            </article>
            <article class="metric-card">
              <span class="metric-label">结束日咨询</span>
              <strong>{{ analytics.summary.today_consultations }}</strong>
              <small>{{ analytics.range.end_date }} 当日咨询次数</small>
            </article>
            <article class="metric-card">
              <span class="metric-label">平均回复时间</span>
              <strong>{{ formatDuration(analytics.summary.avg_response_ms) }}</strong>
              <small>从提交问题到流式完成</small>
            </article>
            <article class="metric-card">
              <span class="metric-label">成功率</span>
              <strong>{{ analytics.summary.success_rate }}%</strong>
              <small>失败请求会进入异常统计</small>
            </article>
            <article class="metric-card">
              <span class="metric-label">点踩数</span>
              <strong>{{ analytics.summary.dislike_count }}</strong>
              <small>共 {{ analytics.summary.feedback_count }} 条反馈</small>
            </article>
            <article class="metric-card">
              <span class="metric-label">点踩率</span>
              <strong>{{ analytics.summary.dislike_rate }}%</strong>
              <small>点踩数 / 反馈总数</small>
            </article>
          </section>

          <section class="content-grid">
            <article class="panel trend-panel">
              <div class="panel-head">
                <div>
                  <h2>每日咨询趋势</h2>
                  <p>咨询量与平均答案回复时间</p>
                </div>
              </div>

              <div v-if="hasTrendData" class="trend-chart">
                <div class="chart-bars">
                  <div
                    v-for="item in analytics.daily"
                    :key="item.date"
                    class="bar-item"
                  >
                    <div class="bar-track">
                      <span class="bar-value">{{ item.count }}</span>
                      <span
                        class="bar-fill"
                        :style="{ height: `${barHeight(item.count)}%` }"
                      />
                    </div>
                    <span class="bar-label">{{ formatDay(item.date) }}</span>
                  </div>
                </div>
                <svg class="line-chart" viewBox="0 0 1000 240" preserveAspectRatio="none" aria-hidden="true">
                  <polyline
                    :points="linePoints"
                    fill="none"
                    stroke="#6366f1"
                    stroke-width="4"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  />
                  <circle
                    v-for="(point, index) in linePointItems"
                    :key="`${point.x}-${index}`"
                    :cx="point.x"
                    :cy="point.y"
                    r="6"
                    fill="#6366f1"
                  />
                </svg>
              </div>

              <div v-else class="empty-state">
                <el-icon :size="44"><DataLine /></el-icon>
                <span>暂无咨询数据</span>
              </div>
            </article>

            <article class="panel">
              <div class="panel-head">
                <div>
                  <h2>回复时间分布</h2>
                  <p>按答案完成时间区间统计</p>
                </div>
              </div>
              <div class="bucket-list">
                <div
                  v-for="bucket in analytics.response_buckets"
                  :key="bucket.label"
                  class="bucket-row"
                >
                  <span>{{ bucket.label }}</span>
                  <div class="bucket-track">
                    <i :style="{ width: `${bucketWidth(bucket.count)}%` }" />
                  </div>
                  <strong>{{ bucket.count }}</strong>
                </div>
              </div>
            </article>
          </section>

          <section class="panel hot-panel">
            <div class="panel-head">
              <div>
                <h2>热门问题分布</h2>
                <p>按相同问题出现次数排行</p>
              </div>
            </div>

            <div v-if="analytics.hot_questions.length" class="question-list">
              <div
                v-for="(item, index) in analytics.hot_questions"
                :key="`${item.question}-${index}`"
                class="question-row"
              >
                <span class="question-rank">{{ index + 1 }}</span>
                <div class="question-main">
                  <strong>{{ item.question }}</strong>
                  <small>平均回复 {{ formatDuration(item.avg_response_ms) }} · 最近 {{ formatDateTime(item.last_asked_at) }}</small>
                </div>
                <span class="question-count">{{ item.count }} 次</span>
              </div>
            </div>

            <div v-else class="empty-state compact">
              <el-icon :size="40"><PieChart /></el-icon>
              <span>暂无热门问题</span>
            </div>
          </section>

          <section class="content-grid feedback-grid">
            <article class="panel">
              <div class="panel-head">
                <div>
                  <h2>机器人点踩数据</h2>
                  <p>按机器人统计点赞、点踩和点踩率</p>
                </div>
              </div>
              <div v-if="analytics.robot_feedbacks.length" class="feedback-list">
                <div
                  v-for="item in analytics.robot_feedbacks"
                  :key="item.robot_id"
                  class="feedback-row"
                >
                  <div class="feedback-main">
                    <strong>{{ item.robot_name || robotName(item.robot_id) || item.robot_id }}</strong>
                    <small>{{ item.robot_id }}</small>
                  </div>
                  <div class="feedback-counts">
                    <span>点赞 {{ item.like_count }}</span>
                    <span class="danger">点踩 {{ item.dislike_count }}</span>
                    <strong>{{ item.dislike_rate }}%</strong>
                  </div>
                </div>
              </div>
              <div v-else class="empty-state compact">
                <el-icon :size="40"><PieChart /></el-icon>
                <span>暂无机器人反馈数据</span>
              </div>
            </article>

            <article class="panel">
              <div class="panel-head">
                <div>
                  <h2>点踩问题排行</h2>
                  <p>按同一问题被点踩次数排行</p>
                </div>
              </div>
              <div v-if="analytics.disliked_questions.length" class="question-list">
                <div
                  v-for="(item, index) in analytics.disliked_questions"
                  :key="`${item.robot_id}-${item.question}-${index}`"
                  class="question-row"
                >
                  <span class="question-rank danger">{{ index + 1 }}</span>
                  <div class="question-main">
                    <strong>{{ item.question }}</strong>
                    <small>{{ item.robot_name || robotName(item.robot_id) || item.robot_id }} · 最近 {{ formatDateTime(item.last_feedback_at) }}</small>
                  </div>
                  <span class="question-count danger">{{ item.count }} 次</span>
                </div>
              </div>
              <div v-else class="empty-state compact">
                <el-icon :size="40"><PieChart /></el-icon>
                <span>暂无点踩问题</span>
              </div>
            </article>
          </section>
        </template>

        <div v-else class="empty-state page-empty">
          <el-icon :size="52"><DataAnalysis /></el-icon>
          <span>数据暂不可用</span>
          <el-button type="primary" @click="loadAnalytics">重新加载</el-button>
        </div>
      </el-tab-pane>

      <el-tab-pane label="服务记录" name="service-records">
        <ServiceRecordView embedded />
      </el-tab-pane>

      <el-tab-pane label="质量数据" name="quality-data">
        <QualityDataView embedded />
      </el-tab-pane>
    </el-tabs>
  </div>
  </el-config-provider>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import zhCn from "element-plus/es/locale/lang/zh-cn";
import { DataAnalysis, DataLine, Loading, PieChart, Refresh } from "@element-plus/icons-vue";
import * as analyticsApi from "@/api/analytics";
import type { ConsultationAnalytics } from "@/api/analytics";
import { getRobotConfigCollection, type ConsultPageConfig } from "@/api/consultPage";
import QualityDataView from "@/views/QualityDataView.vue";
import ServiceRecordView from "@/views/ServiceRecordView.vue";

const dataPageLocale = {
  ...zhCn,
  el: {
    ...zhCn.el,
    pagination: {
      ...zhCn.el.pagination,
      total: "总计 {total} 条",
      pageClassifier: "页",
    },
  },
};

const rangeOptions = [
  { label: "7 天", value: 7 },
  { label: "14 天", value: 14 },
  { label: "30 天", value: 30 },
];

const DATA_TABS = new Set(["analytics", "service-records", "quality-data"]);
const route = useRoute();
const router = useRouter();
const selectedDays = ref(14);
const dateRange = ref<[string, string]>(defaultDateRange(selectedDays.value));
const selectedRobotId = ref("");
const robots = ref<ConsultPageConfig[]>([]);
const loading = ref(false);
const analytics = ref<ConsultationAnalytics | null>(null);
const activeDataTab = ref(normalizeDataTab(route.query.tab));

const maxDailyCount = computed(() => {
  return Math.max(1, ...(analytics.value?.daily.map((item) => item.count) || [0]));
});

const maxResponseBucket = computed(() => {
  return Math.max(1, ...(analytics.value?.response_buckets.map((item) => item.count) || [0]));
});

const hasTrendData = computed(() => {
  return Boolean(analytics.value?.daily.some((item) => item.count > 0 || item.avg_response_ms > 0));
});

const linePointItems = computed(() => {
  const daily = analytics.value?.daily || [];
  const maxMs = Math.max(1, ...daily.map((item) => item.avg_response_ms));
  if (daily.length === 0) return [];
  return daily.map((item, index) => {
    const x = daily.length === 1 ? 500 : (index / (daily.length - 1)) * 1000;
    const y = 220 - (item.avg_response_ms / maxMs) * 180;
    return { x, y };
  });
});

const linePoints = computed(() => linePointItems.value.map((item) => `${item.x},${item.y}`).join(" "));

onMounted(() => {
  loadRobots();
  loadAnalytics();
});

watch(
  () => route.query.tab,
  (tab) => {
    activeDataTab.value = normalizeDataTab(tab);
  }
);

function normalizeDataTab(tab: unknown) {
  const value = Array.isArray(tab) ? tab[0] : tab;
  return typeof value === "string" && DATA_TABS.has(value) ? value : "analytics";
}

function handleDataTabChange(tab: string | number) {
  const nextTab = String(tab);
  const query = nextTab === "analytics" ? {} : { tab: nextTab };
  router.replace({ path: "/data", query });
}

async function loadRobots() {
  try {
    const collection = await getRobotConfigCollection();
    robots.value = Array.isArray(collection.robots) ? collection.robots : [];
  } catch {
    robots.value = [];
  }
}

async function loadAnalytics() {
  loading.value = true;
  try {
    analytics.value = await analyticsApi.getConsultationAnalytics({
      days: selectedDays.value,
      start_date: dateRange.value?.[0],
      end_date: dateRange.value?.[1],
      robot_id: selectedRobotId.value,
    });
  } finally {
    loading.value = false;
  }
}

function applyQuickRange() {
  dateRange.value = defaultDateRange(selectedDays.value);
  loadAnalytics();
}

function defaultDateRange(days: number): [string, string] {
  const end = new Date();
  const start = new Date();
  start.setDate(end.getDate() - days + 1);
  return [formatDateValue(start), formatDateValue(end)];
}

function formatDateValue(value: Date) {
  const year = value.getFullYear();
  const month = `${value.getMonth() + 1}`.padStart(2, "0");
  const day = `${value.getDate()}`.padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function robotName(robotId: string) {
  const robot = robots.value.find((item) => item.id === robotId);
  return robot?.name || robot?.brand.name || "";
}

function barHeight(count: number) {
  if (!count) return 4;
  return Math.max(8, Math.round((count / maxDailyCount.value) * 100));
}

function bucketWidth(count: number) {
  if (!count) return 0;
  return Math.max(6, Math.round((count / maxResponseBucket.value) * 100));
}

function formatDuration(ms: number) {
  if (!ms) return "0 ms";
  if (ms < 1000) return `${ms} ms`;
  return `${(ms / 1000).toFixed(ms < 10000 ? 1 : 0)} s`;
}

function formatDay(value: string) {
  const [, month, day] = value.split("-");
  return `${month}/${day}`;
}

function formatDateTime(value: string | null) {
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
.data-page {
  width: 100%;
  height: 100%;
  box-sizing: border-box;
  overflow: auto;
  padding: 28px;
  background: #f6f8fb;
  color: #1f2937;
}

.page-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 20px;
  margin-bottom: 24px;
}

.page-header h1 {
  margin: 0 0 8px;
  font-size: 26px;
  font-weight: 700;
}

.page-header p,
.panel-head p {
  margin: 0;
  color: #7b8798;
  font-size: 14px;
}

.data-tabs {
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  background: #fff;
  padding: 0 18px 18px;
}

.data-tabs :deep(.el-tabs__header) {
  margin-bottom: 18px;
}

.analytics-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  justify-content: flex-start;
  margin-bottom: 18px;
}

.analytics-toolbar .el-select {
  width: 180px;
}

.metric-grid {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 16px;
  margin-bottom: 16px;
}

.metric-card,
.panel {
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  background: #fff;
  box-shadow: 0 12px 28px rgba(15, 23, 42, 0.04);
}

.metric-card {
  display: flex;
  min-height: 118px;
  box-sizing: border-box;
  padding: 20px;
  flex-direction: column;
  justify-content: space-between;
}

.metric-label,
.metric-card small {
  color: #7b8798;
  font-size: 13px;
}

.metric-card strong {
  color: #111827;
  font-size: 30px;
  line-height: 1.1;
}

.content-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.45fr) minmax(320px, 0.55fr);
  gap: 16px;
  margin-bottom: 16px;
}

.panel {
  min-height: 320px;
  box-sizing: border-box;
  padding: 22px;
}

.panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 20px;
}

.panel-head h2 {
  margin: 0 0 6px;
  font-size: 20px;
  font-weight: 700;
}

.trend-chart {
  position: relative;
  min-height: 260px;
  padding-top: 8px;
}

.chart-bars {
  position: absolute;
  inset: 10px 0 26px;
  display: flex;
  gap: 10px;
  align-items: end;
}

.bar-item {
  display: flex;
  min-width: 0;
  flex: 1;
  height: 100%;
  flex-direction: column;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
}

.bar-track {
  position: relative;
  width: 100%;
  height: 200px;
  border-radius: 6px;
  background: #f1f5f9;
  overflow: hidden;
}

.bar-value {
  position: absolute;
  top: 8px;
  right: 4px;
  left: 4px;
  z-index: 2;
  color: #1f2937;
  font-size: 12px;
  font-weight: 700;
  line-height: 1;
  text-align: center;
}

.bar-fill {
  position: absolute;
  right: 0;
  bottom: 0;
  left: 0;
  border-radius: 6px 6px 0 0;
  background: linear-gradient(180deg, #93c5fd, #60a5fa);
}

.bar-label {
  color: #94a3b8;
  font-size: 12px;
  white-space: nowrap;
}

.line-chart {
  position: absolute;
  inset: 10px 0 48px;
  width: 100%;
  height: 210px;
  pointer-events: none;
}

.bucket-list {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.bucket-row {
  display: grid;
  grid-template-columns: 72px minmax(0, 1fr) 42px;
  align-items: center;
  gap: 12px;
  color: #4b5563;
  font-size: 14px;
}

.bucket-track {
  height: 12px;
  border-radius: 999px;
  background: #edf2f7;
  overflow: hidden;
}

.bucket-track i {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #34d399, #60a5fa);
}

.bucket-row strong {
  text-align: right;
}

.hot-panel {
  min-height: 280px;
}

.question-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.question-row {
  display: grid;
  grid-template-columns: 34px minmax(0, 1fr) 72px;
  align-items: center;
  gap: 14px;
  padding: 14px;
  border: 1px solid #eef2f7;
  border-radius: 8px;
  background: #fbfdff;
}

.question-rank {
  display: grid;
  width: 28px;
  height: 28px;
  place-items: center;
  border-radius: 8px;
  background: #eef2ff;
  color: #4f46e5;
  font-weight: 700;
}

.question-rank.danger {
  background: #fef2f2;
  color: #dc2626;
}

.question-main {
  min-width: 0;
}

.question-main strong {
  display: block;
  overflow: hidden;
  color: #111827;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.question-main small {
  display: block;
  margin-top: 5px;
  color: #8a96a8;
}

.question-count {
  color: #4b5563;
  font-weight: 700;
  text-align: right;
}

.question-count.danger {
  color: #dc2626;
}

.feedback-grid {
  margin-top: 16px;
  margin-bottom: 0;
}

.feedback-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.feedback-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 14px;
  padding: 14px;
  border: 1px solid #eef2f7;
  border-radius: 8px;
  background: #fbfdff;
}

.feedback-main {
  min-width: 0;
}

.feedback-main strong,
.feedback-main small {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.feedback-main small {
  margin-top: 5px;
  color: #8a96a8;
}

.feedback-counts {
  display: flex;
  align-items: center;
  gap: 12px;
  color: #64748b;
  font-size: 13px;
  white-space: nowrap;
}

.feedback-counts .danger {
  color: #dc2626;
}

.feedback-counts strong {
  min-width: 48px;
  color: #111827;
  text-align: right;
}

.loading-state,
.empty-state {
  display: flex;
  min-height: 260px;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  color: #8a96a8;
}

.empty-state.compact {
  min-height: 160px;
}

.page-empty {
  min-height: calc(100vh - 140px);
}

@media (max-width: 1200px) {
  .metric-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .content-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 720px) {
  .data-page {
    padding: 18px;
  }

  .page-header,
  .analytics-toolbar {
    flex-direction: column;
    align-items: stretch;
  }

  .metric-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .panel,
  .metric-card {
    padding: 18px;
  }

  .question-row {
    grid-template-columns: 30px minmax(0, 1fr);
  }

  .question-count {
    grid-column: 2;
    text-align: left;
  }

  .feedback-row {
    grid-template-columns: 1fr;
  }

  .feedback-counts {
    justify-content: space-between;
  }
}
</style>

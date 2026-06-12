<template>
  <div class="sensitive-page">
    <header class="page-header">
      <div>
        <h1>敏感词管理</h1>
        <p>维护机器人可用于输入拦截的敏感词库。</p>
      </div>
      <div class="header-actions">
        <el-button :icon="Refresh" :loading="loading" @click="loadWordSets">刷新</el-button>
        <el-button type="primary" :icon="Plus" @click="openCreate">新建词库</el-button>
      </div>
    </header>

    <section class="toolbar">
      <el-input v-model="keyword" :prefix-icon="Search" clearable placeholder="搜索词库名称、描述或词条" />
      <el-segmented v-model="statusFilter" :options="statusOptions" />
    </section>

    <div v-if="loading" class="loading-state">
      <el-icon class="is-loading"><Loading /></el-icon>
      <span>敏感词加载中...</span>
    </div>

    <section v-else-if="filteredWordSets.length" class="word-grid">
      <article v-for="item in filteredWordSets" :key="item.id" class="word-card">
        <div class="word-card-head">
          <div>
            <h2>{{ item.name }}</h2>
            <p>{{ item.description || "暂无描述" }}</p>
          </div>
          <el-switch
            :model-value="item.enabled"
            inline-prompt
            active-text="启用"
            inactive-text="停用"
            @change="(value) => toggleWordSet(item, Boolean(value))"
          />
        </div>
        <div class="word-meta">
          <span>{{ item.word_count }} 个词</span>
          <span>更新于 {{ formatDate(item.updated_at) }}</span>
        </div>
        <pre>{{ item.words }}</pre>
        <div class="word-card-foot">
          <el-button text :icon="EditPen" @click="openEdit(item)">编辑</el-button>
          <el-button text type="danger" :icon="Delete" @click="handleDelete(item)">删除</el-button>
        </div>
      </article>
    </section>

    <div v-else class="empty-state">
      <el-icon :size="52"><Warning /></el-icon>
      <h2>暂无敏感词库</h2>
      <p>新建词库后，可在机器人配置中开启并绑定。</p>
      <el-button type="primary" :icon="Plus" @click="openCreate">新建词库</el-button>
    </div>

    <el-drawer v-model="drawerVisible" :title="editingId ? '编辑敏感词库' : '新建敏感词库'" size="560px">
      <el-form label-position="top">
        <el-form-item label="词库名称">
          <el-input v-model="form.name" maxlength="120" placeholder="例如：咨询安全词库" />
        </el-form-item>
        <el-form-item label="词库描述">
          <el-input v-model="form.description" maxlength="500" placeholder="简要说明适用机器人或场景" />
        </el-form-item>
        <el-form-item label="状态">
          <el-switch v-model="form.enabled" active-text="启用" inactive-text="停用" />
        </el-form-item>
        <el-form-item label="敏感词">
          <el-input
            v-model="form.words"
            type="textarea"
            :rows="18"
            placeholder="一行一个敏感词，# 开头的行会被忽略"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="drawerVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" :disabled="!canSave" @click="handleSave">保存</el-button>
      </template>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { Delete, EditPen, Loading, Plus, Refresh, Search, Warning } from "@element-plus/icons-vue";
import { ElMessage, ElMessageBox } from "element-plus";
import * as sensitiveWordsApi from "@/api/sensitiveWords";
import type { SensitiveWordSetItem, SensitiveWordSetPayload } from "@/api/sensitiveWords";

const statusOptions = [
  { label: "全部", value: "all" },
  { label: "启用", value: "enabled" },
  { label: "停用", value: "disabled" },
];

const loading = ref(false);
const saving = ref(false);
const drawerVisible = ref(false);
const editingId = ref<number | null>(null);
const keyword = ref("");
const statusFilter = ref("all");
const wordSets = ref<SensitiveWordSetItem[]>([]);
const form = reactive<SensitiveWordSetPayload>({
  name: "",
  description: "",
  words: "",
  enabled: true,
});

const canSave = computed(() => Boolean(form.name.trim() && form.words.trim()));

const filteredWordSets = computed(() => {
  const kw = keyword.value.trim().toLowerCase();
  return wordSets.value.filter((item) => {
    const statusMatched =
      statusFilter.value === "all" ||
      (statusFilter.value === "enabled" && item.enabled) ||
      (statusFilter.value === "disabled" && !item.enabled);
    if (!statusMatched) return false;
    if (!kw) return true;
    return [item.name, item.description, item.words].some((text) => text.toLowerCase().includes(kw));
  });
});

onMounted(() => {
  loadWordSets();
});

async function loadWordSets() {
  loading.value = true;
  try {
    wordSets.value = await sensitiveWordsApi.getSensitiveWordSets();
  } finally {
    loading.value = false;
  }
}

function resetForm() {
  editingId.value = null;
  form.name = "";
  form.description = "";
  form.words = "";
  form.enabled = true;
}

function openCreate() {
  resetForm();
  drawerVisible.value = true;
}

function openEdit(item: SensitiveWordSetItem) {
  editingId.value = item.id;
  form.name = item.name;
  form.description = item.description;
  form.words = item.words;
  form.enabled = item.enabled;
  drawerVisible.value = true;
}

async function handleSave() {
  if (!canSave.value) return;
  saving.value = true;
  try {
    const payload = {
      name: form.name.trim(),
      description: form.description.trim(),
      words: form.words.trim(),
      enabled: form.enabled,
    };
    const saved = editingId.value
      ? await sensitiveWordsApi.updateSensitiveWordSet(editingId.value, payload)
      : await sensitiveWordsApi.createSensitiveWordSet(payload);
    upsertWordSet(saved);
    drawerVisible.value = false;
    ElMessage.success("敏感词库已保存");
  } finally {
    saving.value = false;
  }
}

async function toggleWordSet(item: SensitiveWordSetItem, enabled: boolean) {
  const saved = await sensitiveWordsApi.updateSensitiveWordSet(item.id, { ...item, enabled });
  upsertWordSet(saved);
}

async function handleDelete(item: SensitiveWordSetItem) {
  await ElMessageBox.confirm(`确认删除敏感词库「${item.name}」？`, "删除敏感词库", {
    type: "warning",
  });
  await sensitiveWordsApi.deleteSensitiveWordSet(item.id);
  wordSets.value = wordSets.value.filter((row) => row.id !== item.id);
  ElMessage.success("敏感词库已删除");
}

function upsertWordSet(item: SensitiveWordSetItem) {
  const index = wordSets.value.findIndex((row) => row.id === item.id);
  if (index >= 0) {
    wordSets.value.splice(index, 1, item);
  } else {
    wordSets.value.unshift(item);
  }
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
.sensitive-page {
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
.word-card-head,
.word-card-foot,
.word-meta {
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

.page-header p,
.word-card p,
.word-meta,
.empty-state p {
  margin: 0;
  color: #7b8798;
}

.toolbar {
  margin-bottom: 18px;
}

.toolbar .el-input {
  max-width: 420px;
}

.word-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
  gap: 16px;
}

.word-card,
.empty-state,
.loading-state {
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  background: #fff;
  box-shadow: 0 12px 28px rgba(15, 23, 42, 0.04);
}

.word-card {
  display: flex;
  min-height: 260px;
  flex-direction: column;
  padding: 20px;
}

.word-card h2 {
  margin: 0 0 8px;
  font-size: 20px;
}

.word-meta {
  justify-content: flex-start;
  margin-top: 14px;
  font-size: 13px;
}

.word-card pre {
  flex: 1;
  max-height: 220px;
  overflow: auto;
  margin: 18px 0;
  padding: 14px;
  border-radius: 8px;
  background: #f8fafc;
  color: #475569;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 13px;
  line-height: 1.6;
  white-space: pre-wrap;
}

.word-card-foot {
  justify-content: flex-end;
  padding-top: 12px;
  border-top: 1px solid #eef2f7;
}

.empty-state,
.loading-state {
  display: flex;
  min-height: 360px;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
}

.empty-state h2 {
  margin: 0;
}

@media (max-width: 760px) {
  .sensitive-page {
    padding: 18px;
  }

  .page-header,
  .header-actions,
  .toolbar {
    align-items: stretch;
    flex-direction: column;
  }

  .toolbar .el-input {
    max-width: none;
  }

  .word-grid {
    grid-template-columns: 1fr;
  }
}
</style>

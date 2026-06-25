<template>
  <div class="skill-page">
    <header class="page-header">
      <div>
        <h1>技能管理</h1>
        <p>上传和维护可供智能问答智能体调用的技能。</p>
      </div>
      <div class="header-actions">
        <input ref="fileInputRef" type="file" accept=".zip,.txt,.md,.markdown,.json" hidden @change="handleUpload" />
        <el-button :icon="Upload" :loading="uploading" @click="fileInputRef?.click()">上传技能</el-button>
        <el-button type="primary" :icon="Plus" @click="openCreate">新建技能</el-button>
      </div>
    </header>

    <section class="skill-toolbar">
      <el-input v-model="keyword" :prefix-icon="Search" clearable placeholder="搜索技能名称、描述或内容" />
      <el-segmented v-model="statusFilter" :options="statusOptions" />
    </section>

    <div v-if="loading" class="loading-state">
      <el-icon class="is-loading"><Loading /></el-icon>
      <span>技能加载中...</span>
    </div>

    <section v-else-if="filteredSkills.length" class="skill-grid">
      <article
        v-for="skill in filteredSkills"
        :key="skill.id"
        class="skill-card"
        tabindex="0"
        role="button"
        @click="openDetail(skill)"
        @keydown.enter="openDetail(skill)"
        @keydown.space.prevent="openDetail(skill)"
      >
        <div class="skill-card-head">
          <div>
            <h2>{{ getSkillTitle(skill) }}</h2>
            <p>{{ getSkillDescription(skill) || "暂无描述" }}</p>
          </div>
        </div>
      </article>
    </section>

    <div v-else class="empty-state">
      <el-icon :size="52"><DataAnalysis /></el-icon>
      <h2>暂无技能</h2>
      <p>上传包含 SKILL.md 的 ZIP 包，或手动新建一个技能。</p>
      <el-button type="primary" :icon="Plus" @click="openCreate">新建技能</el-button>
    </div>

    <el-drawer v-model="drawerVisible" :title="editingId ? '编辑技能' : '新建技能'" size="560px">
      <el-form label-position="top">
        <el-form-item label="技能名称">
          <el-input v-model="form.name" maxlength="120" placeholder="例如：账号找回流程" />
        </el-form-item>
        <el-form-item label="技能描述">
          <el-input v-model="form.description" maxlength="500" placeholder="简要说明这个技能适用的场景" />
        </el-form-item>
        <el-form-item label="状态">
          <el-switch v-model="form.enabled" active-text="启用" inactive-text="停用" />
        </el-form-item>
        <el-form-item label="技能内容">
          <el-input
            v-model="form.content"
            type="textarea"
            :rows="18"
            placeholder="写入可被智能体调用的流程、话术、规则或工具说明"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="drawerVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" :disabled="!canSave" @click="handleSave">保存</el-button>
      </template>
    </el-drawer>

    <el-drawer v-model="detailVisible" title="技能详情" size="640px">
      <template v-if="activeSkill">
        <section class="skill-detail-head">
          <div>
            <h2>{{ activeSkillTitle }}</h2>
            <p>{{ activeSkillDescription || "暂无描述" }}</p>
          </div>
          <el-switch
            :model-value="activeSkill.enabled"
            inline-prompt
            active-text="启用"
            inactive-text="停用"
            @change="(value) => toggleSkill(activeSkill as SkillItem, Boolean(value))"
          />
        </section>
        <dl class="skill-detail-meta">
          <div>
            <dt>创建时间</dt>
            <dd>{{ formatDate(activeSkill.created_at) }}</dd>
          </div>
          <div>
            <dt>更新时间</dt>
            <dd>{{ formatDate(activeSkill.updated_at) }}</dd>
          </div>
        </dl>
        <section class="skill-detail-content">
          <h3>技能内容</h3>
          <div class="skill-markdown" v-html="renderedActiveSkillContent" />
        </section>
      </template>
      <template #footer>
        <el-button @click="detailVisible = false">关闭</el-button>
        <el-button v-if="activeSkill" type="danger" :icon="Delete" @click="handleDeleteFromDetail">删除</el-button>
        <el-button v-if="activeSkill" type="primary" :icon="EditPen" @click="openEditFromDetail">编辑</el-button>
      </template>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { DataAnalysis, Delete, EditPen, Loading, Plus, Search, Upload } from "@element-plus/icons-vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { Marked } from "marked";
import DOMPurify from "dompurify";
import * as skillsApi from "@/api/skills";
import type { SkillItem, SkillPayload } from "@/api/skills";

const marked = new Marked();

const statusOptions = [
  { label: "全部", value: "all" },
  { label: "启用", value: "enabled" },
  { label: "停用", value: "disabled" },
];

const loading = ref(false);
const saving = ref(false);
const uploading = ref(false);
const drawerVisible = ref(false);
const detailVisible = ref(false);
const editingId = ref<number | null>(null);
const keyword = ref("");
const statusFilter = ref("all");
const fileInputRef = ref<HTMLInputElement | null>(null);
const skills = ref<SkillItem[]>([]);
const activeSkill = ref<SkillItem | null>(null);
const form = reactive<SkillPayload>({
  name: "",
  description: "",
  content: "",
  enabled: true,
});

const canSave = computed(() => Boolean(form.name.trim() && form.content.trim()));
const activeSkillParsed = computed(() => activeSkill.value ? parseSkillMarkdown(activeSkill.value) : null);
const activeSkillTitle = computed(() => activeSkillParsed.value?.name || activeSkill.value?.name || "");
const activeSkillDescription = computed(() =>
  activeSkillParsed.value?.description || activeSkill.value?.description || ""
);
const renderedActiveSkillContent = computed(() => {
  const content = activeSkillParsed.value?.body || activeSkill.value?.content || "";
  const raw = marked.parse(content) as string;
  return DOMPurify.sanitize(raw);
});

const filteredSkills = computed(() => {
  const kw = keyword.value.trim().toLowerCase();
  return skills.value.filter((skill) => {
    const statusMatched =
      statusFilter.value === "all" ||
      (statusFilter.value === "enabled" && skill.enabled) ||
      (statusFilter.value === "disabled" && !skill.enabled);
    if (!statusMatched) return false;
    if (!kw) return true;
    return [getSkillTitle(skill), getSkillDescription(skill), skill.content].some((item) =>
      item.toLowerCase().includes(kw)
    );
  });
});

onMounted(() => {
  loadSkills();
});

async function loadSkills() {
  loading.value = true;
  try {
    skills.value = await skillsApi.getSkills();
  } finally {
    loading.value = false;
  }
}

function resetForm() {
  editingId.value = null;
  form.name = "";
  form.description = "";
  form.content = "";
  form.enabled = true;
}

function openCreate() {
  resetForm();
  drawerVisible.value = true;
}

function openEdit(skill: SkillItem) {
  detailVisible.value = false;
  editingId.value = skill.id;
  form.name = getSkillTitle(skill);
  form.description = getSkillDescription(skill);
  form.content = skill.content;
  form.enabled = skill.enabled;
  drawerVisible.value = true;
}

function openDetail(skill: SkillItem) {
  activeSkill.value = skill;
  detailVisible.value = true;
}

function openEditFromDetail() {
  if (!activeSkill.value) return;
  openEdit(activeSkill.value);
}

async function handleSave() {
  if (!canSave.value) return;
  saving.value = true;
  try {
    const payload = { ...form, name: form.name.trim(), content: form.content.trim() };
    const saved = editingId.value
      ? await skillsApi.updateSkill(editingId.value, payload)
      : await skillsApi.createSkill(payload);
    upsertSkill(saved);
    if (activeSkill.value?.id === saved.id) {
      activeSkill.value = saved;
    }
    drawerVisible.value = false;
    ElMessage.success("技能已保存");
  } finally {
    saving.value = false;
  }
}

async function toggleSkill(skill: SkillItem, enabled: boolean) {
  const saved = await skillsApi.updateSkill(skill.id, { ...skill, enabled });
  upsertSkill(saved);
  if (activeSkill.value?.id === saved.id) {
    activeSkill.value = saved;
  }
}

async function handleDelete(skill: SkillItem) {
  await ElMessageBox.confirm(`确认删除技能「${getSkillTitle(skill)}」？`, "删除技能", {
    type: "warning",
  });
  await skillsApi.deleteSkill(skill.id);
  skills.value = skills.value.filter((item) => item.id !== skill.id);
  if (activeSkill.value?.id === skill.id) {
    detailVisible.value = false;
    activeSkill.value = null;
  }
  ElMessage.success("技能已删除");
}

async function handleDeleteFromDetail() {
  if (!activeSkill.value) return;
  await handleDelete(activeSkill.value);
}

async function handleUpload(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  input.value = "";
  if (!file) return;
  uploading.value = true;
  try {
    const saved = await skillsApi.uploadSkill(file);
    upsertSkill(saved);
    ElMessage.success("技能上传成功");
  } finally {
    uploading.value = false;
  }
}

function upsertSkill(skill: SkillItem) {
  const index = skills.value.findIndex((item) => item.id === skill.id);
  if (index >= 0) {
    skills.value.splice(index, 1, skill);
  } else {
    skills.value.unshift(skill);
  }
  if (activeSkill.value?.id === skill.id) {
    activeSkill.value = skill;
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

function getSkillTitle(skill: SkillItem) {
  return parseSkillMarkdown(skill).name || skill.name;
}

function getSkillDescription(skill: SkillItem) {
  return parseSkillMarkdown(skill).description || skill.description;
}

function parseSkillMarkdown(skill: SkillItem) {
  const content = skill.content || "";
  const fallback = {
    name: skill.name || "",
    description: skill.description || "",
    body: content,
  };
  const lines = content.split(/\r?\n/);
  if (lines[0]?.trim() !== "---") {
    return fallback;
  }

  const meta: Record<string, string> = {};
  let endIndex = -1;
  for (let index = 1; index < lines.length; index += 1) {
    const line = lines[index].trim();
    if (line === "---") {
      endIndex = index;
      break;
    }
    const separatorIndex = line.indexOf(":");
    if (separatorIndex <= 0) continue;
    const key = line.slice(0, separatorIndex).trim();
    const value = line.slice(separatorIndex + 1).trim().replace(/^['"]|['"]$/g, "");
    if (key === "name" || key === "description") {
      meta[key] = value;
    }
  }

  if (endIndex < 0) {
    return fallback;
  }

  return {
    name: meta.name || fallback.name,
    description: meta.description || fallback.description,
    body: lines.slice(endIndex + 1).join("\n").trim(),
  };
}
</script>

<style scoped>
.skill-page {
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
.skill-toolbar,
.skill-card-head {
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
.skill-card p,
.empty-state p {
  margin: 0;
  color: #7b8798;
}

.skill-toolbar {
  margin-bottom: 18px;
}

.skill-toolbar .el-input {
  max-width: 420px;
}

.skill-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
  gap: 16px;
}

.skill-card,
.empty-state,
.loading-state {
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  background: #fff;
  box-shadow: 0 12px 28px rgba(15, 23, 42, 0.04);
}

.skill-card {
  display: flex;
  min-height: 132px;
  flex-direction: column;
  padding: 20px;
  cursor: pointer;
  transition: border-color 0.2s ease, box-shadow 0.2s ease, transform 0.2s ease;
}

.skill-card:hover,
.skill-card:focus-visible {
  border-color: #94a3b8;
  box-shadow: 0 16px 34px rgba(15, 23, 42, 0.08);
  outline: none;
  transform: translateY(-1px);
}

.skill-card h2 {
  margin: 0 0 8px;
  font-size: 20px;
}

.skill-card p {
  display: -webkit-box;
  overflow: hidden;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
}

.skill-detail-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding-bottom: 18px;
  border-bottom: 1px solid #eef2f7;
}

.skill-detail-head h2 {
  margin: 0 0 10px;
  font-size: 22px;
}

.skill-detail-head p {
  margin: 0;
  color: #64748b;
  line-height: 1.7;
}

.skill-detail-meta {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  margin: 18px 0;
}

.skill-detail-meta div {
  padding: 12px;
  border: 1px solid #eef2f7;
  border-radius: 8px;
  background: #f8fafc;
}

.skill-detail-meta dt {
  margin-bottom: 6px;
  color: #94a3b8;
  font-size: 12px;
}

.skill-detail-meta dd {
  margin: 0;
  color: #334155;
  font-size: 14px;
}

.skill-detail-content h3 {
  margin: 0 0 10px;
  font-size: 16px;
}

.skill-markdown {
  max-height: calc(100vh - 340px);
  min-height: 260px;
  overflow: auto;
  margin: 0;
  padding: 16px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  background: #ffffff;
  color: #334155;
  font-size: 14px;
  line-height: 1.7;
}

.skill-markdown :deep(*) {
  max-width: 100%;
}

.skill-markdown :deep(h1),
.skill-markdown :deep(h2),
.skill-markdown :deep(h3),
.skill-markdown :deep(h4) {
  margin: 18px 0 10px;
  color: #111827;
  line-height: 1.35;
}

.skill-markdown :deep(h1:first-child),
.skill-markdown :deep(h2:first-child),
.skill-markdown :deep(h3:first-child),
.skill-markdown :deep(h4:first-child),
.skill-markdown :deep(p:first-child) {
  margin-top: 0;
}

.skill-markdown :deep(p) {
  margin: 0 0 10px;
}

.skill-markdown :deep(ul),
.skill-markdown :deep(ol) {
  margin: 8px 0 12px;
  padding-left: 22px;
}

.skill-markdown :deep(li) {
  margin: 4px 0;
}

.skill-markdown :deep(pre) {
  overflow: auto;
  margin: 12px 0;
  padding: 12px;
  border-radius: 8px;
  background: #0f172a;
  color: #e2e8f0;
}

.skill-markdown :deep(code) {
  padding: 2px 5px;
  border-radius: 4px;
  background: #f1f5f9;
  color: #be123c;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 13px;
}

.skill-markdown :deep(pre code) {
  padding: 0;
  background: transparent;
  color: inherit;
}

.skill-markdown :deep(blockquote) {
  margin: 12px 0;
  padding: 8px 12px;
  border-left: 4px solid #cbd5e1;
  background: #f8fafc;
  color: #64748b;
}

.skill-markdown :deep(table) {
  width: 100%;
  margin: 12px 0;
  border-collapse: collapse;
}

.skill-markdown :deep(th),
.skill-markdown :deep(td) {
  padding: 8px 10px;
  border: 1px solid #e2e8f0;
  text-align: left;
}

.skill-markdown :deep(th) {
  background: #f8fafc;
  font-weight: 600;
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
  .skill-page {
    padding: 18px;
  }

  .page-header,
  .header-actions,
  .skill-toolbar {
    align-items: stretch;
    flex-direction: column;
  }

  .skill-toolbar .el-input {
    max-width: none;
  }

  .skill-grid {
    grid-template-columns: 1fr;
  }

  .skill-detail-meta {
    grid-template-columns: 1fr;
  }
}
</style>

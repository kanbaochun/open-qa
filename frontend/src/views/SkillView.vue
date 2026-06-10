<template>
  <div class="skill-page">
    <header class="page-header">
      <div>
        <h1>技能管理</h1>
        <p>上传和维护可供智能问答智能体调用的技能。</p>
      </div>
      <div class="header-actions">
        <input ref="fileInputRef" type="file" accept=".txt,.md,.markdown,.json" hidden @change="handleUpload" />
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
      <article v-for="skill in filteredSkills" :key="skill.id" class="skill-card">
        <div class="skill-card-head">
          <div>
            <h2>{{ skill.name }}</h2>
            <p>{{ skill.description || "暂无描述" }}</p>
          </div>
          <el-switch
            :model-value="skill.enabled"
            inline-prompt
            active-text="启用"
            inactive-text="停用"
            @change="(value) => toggleSkill(skill, Boolean(value))"
          />
        </div>
        <pre>{{ skill.content }}</pre>
        <div class="skill-card-foot">
          <span>更新于 {{ formatDate(skill.updated_at) }}</span>
          <div>
            <el-button text :icon="EditPen" @click="openEdit(skill)">编辑</el-button>
            <el-button text type="danger" :icon="Delete" @click="handleDelete(skill)">删除</el-button>
          </div>
        </div>
      </article>
    </section>

    <div v-else class="empty-state">
      <el-icon :size="52"><DataAnalysis /></el-icon>
      <h2>暂无技能</h2>
      <p>上传 Markdown/TXT/JSON 文件，或手动新建一个技能。</p>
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
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { DataAnalysis, Delete, EditPen, Loading, Plus, Search, Upload } from "@element-plus/icons-vue";
import { ElMessage, ElMessageBox } from "element-plus";
import * as skillsApi from "@/api/skills";
import type { SkillItem, SkillPayload } from "@/api/skills";

const statusOptions = [
  { label: "全部", value: "all" },
  { label: "启用", value: "enabled" },
  { label: "停用", value: "disabled" },
];

const loading = ref(false);
const saving = ref(false);
const uploading = ref(false);
const drawerVisible = ref(false);
const editingId = ref<number | null>(null);
const keyword = ref("");
const statusFilter = ref("all");
const fileInputRef = ref<HTMLInputElement | null>(null);
const skills = ref<SkillItem[]>([]);
const form = reactive<SkillPayload>({
  name: "",
  description: "",
  content: "",
  enabled: true,
});

const canSave = computed(() => Boolean(form.name.trim() && form.content.trim()));

const filteredSkills = computed(() => {
  const kw = keyword.value.trim().toLowerCase();
  return skills.value.filter((skill) => {
    const statusMatched =
      statusFilter.value === "all" ||
      (statusFilter.value === "enabled" && skill.enabled) ||
      (statusFilter.value === "disabled" && !skill.enabled);
    if (!statusMatched) return false;
    if (!kw) return true;
    return [skill.name, skill.description, skill.content].some((item) =>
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
  editingId.value = skill.id;
  form.name = skill.name;
  form.description = skill.description;
  form.content = skill.content;
  form.enabled = skill.enabled;
  drawerVisible.value = true;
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
    drawerVisible.value = false;
    ElMessage.success("技能已保存");
  } finally {
    saving.value = false;
  }
}

async function toggleSkill(skill: SkillItem, enabled: boolean) {
  const saved = await skillsApi.updateSkill(skill.id, { ...skill, enabled });
  upsertSkill(saved);
}

async function handleDelete(skill: SkillItem) {
  await ElMessageBox.confirm(`确认删除技能「${skill.name}」？`, "删除技能", {
    type: "warning",
  });
  await skillsApi.deleteSkill(skill.id);
  skills.value = skills.value.filter((item) => item.id !== skill.id);
  ElMessage.success("技能已删除");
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
.skill-card-head,
.skill-card-foot {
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
.skill-card-foot,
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
  min-height: 260px;
  flex-direction: column;
  padding: 20px;
}

.skill-card h2 {
  margin: 0 0 8px;
  font-size: 20px;
}

.skill-card pre {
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

.skill-card-foot {
  padding-top: 12px;
  border-top: 1px solid #eef2f7;
  font-size: 13px;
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
}
</style>

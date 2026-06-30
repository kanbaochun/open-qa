<template>
  <div class="knowledge-page">
    <header class="page-header">
      <div>
        <h1>知识库管理</h1>
        <p>管理用于检索增强生成的文档集合。</p>
      </div>
      <div class="header-actions">
        <el-input
          v-model="searchKeyword"
          placeholder="搜索名称或描述"
          :prefix-icon="Search"
          clearable
        />
        <el-button
          v-if="authStore.isAdmin"
          :icon="Setting"
          @click="router.push('/knowledge/embedding-config')"
        >
          向量化模型配置
        </el-button>
        <el-button
          v-if="authStore.isAdmin"
          type="primary"
          :icon="Plus"
          @click="showCreateDialog = true"
        >
          新建知识库
        </el-button>
      </div>
    </header>

    <div v-if="store.kbLoading" class="loading-state">
      <el-icon :size="24" class="is-loading"><Loading /></el-icon>
      <span>加载中...</span>
    </div>

    <div v-else-if="store.kbError" class="empty-state">
      <el-icon :size="52" color="#c0c4cc"><Folder /></el-icon>
      <h2>知识库加载失败</h2>
      <p>{{ store.kbError }}</p>
      <el-button type="primary" @click="store.loadKnowledgeBases(true)">
        重试
      </el-button>
    </div>

    <div v-else-if="filteredKnowledgeBases.length === 0" class="empty-state">
      <el-icon :size="52" color="#c0c4cc"><Folder /></el-icon>
      <h2>{{ searchKeyword ? "没有找到匹配的知识库" : "还没有知识库" }}</h2>
      <p>
        {{
          searchKeyword
            ? "尝试更换关键词或清空搜索条件"
            : authStore.isAdmin
              ? "创建知识库后即可上传文档并用于问答检索"
              : "当前没有可查看的知识库"
        }}
      </p>
      <el-button v-if="searchKeyword" text type="primary" @click="searchKeyword = ''">
        清空搜索
      </el-button>
      <el-button
        v-else-if="authStore.isAdmin"
        type="primary"
        :icon="Plus"
        @click="showCreateDialog = true"
      >
        新建知识库
      </el-button>
    </div>

    <div v-else class="kb-grid">
      <KnowledgeCard
        v-for="kb in filteredKnowledgeBases"
        :key="kb.id"
        :kb="kb"
        :can-manage="authStore.isAdmin"
        @click="router.push(`/knowledge/${kb.id}`)"
        @rename="openRenameDialog(kb)"
        @visibility="openVisibilityDialog(kb)"
        @delete="handleDelete(kb)"
      />
    </div>

    <!-- 新建知识库对话框 -->
    <el-dialog v-model="showCreateDialog" title="新建知识库" width="480px">
      <el-form :model="createForm" label-width="80px">
        <el-form-item label="名称">
          <el-input
            v-model="createForm.name"
            placeholder="请输入知识库名称"
            maxlength="200"
          />
        </el-form-item>
        <el-form-item label="描述">
          <el-input
            v-model="createForm.description"
            type="textarea"
            :rows="3"
            placeholder="可选：输入知识库描述"
            maxlength="500"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showCreateDialog = false">取消</el-button>
        <el-button
          type="primary"
          :disabled="!createForm.name.trim()"
          :loading="creating"
          @click="handleCreate"
        >
          创建
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="showRenameDialog" title="编辑知识库" width="480px">
      <el-form label-width="72px">
        <el-form-item label="名称">
          <el-input
            v-model="renameForm.name"
            placeholder="请输入知识库名称"
            maxlength="200"
            @keyup.enter="handleRename"
          />
        </el-form-item>
        <el-form-item label="描述">
          <el-input
            v-model="renameForm.description"
            type="textarea"
            :rows="3"
            placeholder="可选：输入知识库描述"
            maxlength="500"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showRenameDialog = false">取消</el-button>
        <el-button
          type="primary"
          :disabled="!renameForm.name.trim()"
          :loading="renaming"
          @click="handleRename"
        >
          保存
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="showVisibilityDialog" title="可见范围" width="520px">
      <el-form label-width="88px">
        <el-form-item label="当前资源">
          <span class="dialog-resource-name">{{ visibilityTarget?.name || "-" }}</span>
        </el-form-item>
        <el-form-item label="可见范围">
          <el-radio-group v-model="visibilityForm.mode">
            <el-radio value="all">全部账号可见</el-radio>
            <el-radio value="custom">指定账号可见</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="visibilityForm.mode === 'custom'" label="选择账号">
          <el-select
            v-model="visibilityForm.userIds"
            multiple
            filterable
            clearable
            collapse-tags
            collapse-tags-tooltip
            placeholder="请选择可见账号"
            :loading="userOptionsLoading"
            style="width: 100%"
          >
            <el-option
              v-for="user in userOptions"
              :key="user.id"
              :label="user.displayName ? `${user.displayName}（${user.username}）` : user.username"
              :value="user.id"
            />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showVisibilityDialog = false">取消</el-button>
        <el-button
          type="primary"
          :loading="visibilitySaving"
          :disabled="visibilityForm.mode === 'custom' && visibilityForm.userIds.length === 0"
          @click="handleVisibilitySave"
        >
          保存
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from "vue";
import { useRouter } from "vue-router";
import { ElMessageBox, ElMessage } from "element-plus";
import {
  Plus,
  Loading,
  Folder,
  Search,
  Setting,
} from "@element-plus/icons-vue";
import { useKnowledgeStore } from "@/stores/knowledge";
import { useAuthStore } from "@/stores/auth";
import KnowledgeCard from "@/components/KnowledgeCard.vue";
import type { KnowledgeBaseItem } from "@/api/knowledge";
import { getUserOptions, type AdminUser } from "@/api/admin";

const router = useRouter();
const store = useKnowledgeStore();
const authStore = useAuthStore();

const showCreateDialog = ref(false);
const showRenameDialog = ref(false);
const creating = ref(false);
const renaming = ref(false);
const createForm = ref({ name: "", description: "" });
const renameForm = ref({ id: 0, name: "", description: "" });
const searchKeyword = ref("");
const showVisibilityDialog = ref(false);
const visibilitySaving = ref(false);
const userOptionsLoading = ref(false);
const userOptions = ref<AdminUser[]>([]);
const visibilityTarget = ref<KnowledgeBaseItem | null>(null);
const visibilityForm = ref<{ mode: KnowledgeBaseItem["visibility_mode"]; userIds: number[] }>({
  mode: "all",
  userIds: [],
});

const filteredKnowledgeBases = computed(() => {
  const kw = searchKeyword.value.trim().toLowerCase();
  if (!kw) return store.knowledgeBases;
  return store.knowledgeBases.filter(
    (kb) =>
      kb.name.toLowerCase().includes(kw) ||
      (kb.description || "").toLowerCase().includes(kw)
  );
});

onMounted(() => {
  store.loadKnowledgeBases();
});

async function handleCreate() {
  if (!authStore.isAdmin) return;
  if (!createForm.value.name.trim()) return;
  creating.value = true;
  try {
    await store.createKnowledgeBase(
      createForm.value.name.trim(),
      createForm.value.description.trim()
    );
    ElMessage.success("知识库创建成功");
    showCreateDialog.value = false;
    createForm.value = { name: "", description: "" };
  } catch (e) {
    const message = e instanceof Error ? e.message : "创建失败";
    ElMessage.error(message);
  } finally {
    creating.value = false;
  }
}

function openRenameDialog(kb: KnowledgeBaseItem) {
  if (!authStore.isAdmin) return;
  renameForm.value = { id: kb.id, name: kb.name, description: kb.description || "" };
  showRenameDialog.value = true;
}

async function ensureUserOptions() {
  if (userOptions.value.length || userOptionsLoading.value) return;
  userOptionsLoading.value = true;
  try {
    userOptions.value = await getUserOptions();
  } catch (e) {
    const message = e instanceof Error ? e.message : "账号列表加载失败";
    ElMessage.error(message);
  } finally {
    userOptionsLoading.value = false;
  }
}

function openVisibilityDialog(kb: KnowledgeBaseItem) {
  if (!authStore.isAdmin) return;
  visibilityTarget.value = kb;
  visibilityForm.value = {
    mode: kb.visibility_mode || "all",
    userIds: [...(kb.visible_user_ids || [])],
  };
  showVisibilityDialog.value = true;
  ensureUserOptions();
}

async function handleVisibilitySave() {
  if (!authStore.isAdmin || !visibilityTarget.value) return;
  if (visibilityForm.value.mode === "custom" && visibilityForm.value.userIds.length === 0) {
    ElMessage.warning("请选择可见账号");
    return;
  }
  visibilitySaving.value = true;
  try {
    await store.updateKnowledgeBaseVisibility(
      visibilityTarget.value.id,
      visibilityForm.value.mode,
      visibilityForm.value.mode === "custom" ? visibilityForm.value.userIds : []
    );
    ElMessage.success("可见范围已更新");
    showVisibilityDialog.value = false;
  } catch (e) {
    const message = e instanceof Error ? e.message : "可见范围保存失败";
    ElMessage.error(message);
  } finally {
    visibilitySaving.value = false;
  }
}

async function handleRename() {
  if (!authStore.isAdmin) return;
  const name = renameForm.value.name.trim();
  if (!renameForm.value.id || !name) return;
  renaming.value = true;
  try {
    await store.renameKnowledgeBase(
      renameForm.value.id,
      name,
      renameForm.value.description.trim()
    );
    ElMessage.success("知识库已更新");
    showRenameDialog.value = false;
  } catch (e) {
    const message = e instanceof Error ? e.message : "重命名失败";
    ElMessage.error(message);
  } finally {
    renaming.value = false;
  }
}

async function handleDelete(kb: KnowledgeBaseItem) {
  if (!authStore.isAdmin) return;
  try {
    await ElMessageBox.confirm(
      `确定要删除知识库"${kb.name}"吗？该知识库下的所有文档和切片数据将被一并删除。`,
      "确认删除",
      { type: "warning", confirmButtonText: "删除", cancelButtonText: "取消" }
    );
    await store.deleteKnowledgeBase(kb.id);
    ElMessage.success("删除成功");
  } catch {
    // cancelled
  }
}

</script>

<style scoped>
.knowledge-page {
  padding: 32px;
  width: 100%;
  height: 100%;
  box-sizing: border-box;
  overflow-y: auto;
  background: #f7f8fa;
}

.dialog-resource-name {
  color: #1f2937;
  font-weight: 600;
  overflow-wrap: anywhere;
}

.page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  margin-bottom: 20px;
}

.page-header h1 {
  margin: 0;
  color: #1f2937;
  font-size: 24px;
  font-weight: 600;
}

.page-header p {
  margin: 8px 0 0;
  color: #6b7280;
  font-size: 14px;
}

.header-actions {
  display: flex;
  align-items: center;
  flex-shrink: 0;
  gap: 12px;
}

.header-actions .el-input {
  width: 320px;
}

.kb-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  justify-content: start;
  gap: 20px;
}

.loading-state,
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 300px;
  gap: 12px;
  color: #909399;
  border: 1px dashed #d8dde6;
  border-radius: 8px;
  background: #fff;
}

.empty-state h2 {
  margin: 0;
  color: #1f2937;
  font-size: 18px;
  font-weight: 600;
}

.empty-state p {
  margin: 0;
  color: #6b7280;
  font-size: 14px;
}

@media (max-width: 768px) {
  .knowledge-page {
    padding: 16px;
  }

  .page-header {
    align-items: stretch;
    flex-direction: column;
  }

  .header-actions {
    align-items: stretch;
    flex-direction: column;
  }

  .header-actions .el-input,
  .header-actions .el-button {
    width: 100%;
  }

}
</style>

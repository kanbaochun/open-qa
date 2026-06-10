<template>
  <div class="sidebar-container">
    <!-- Logo / Brand -->
    <div class="sidebar-brand">
      <div class="brand-icon">
        <svg width="24" height="24" viewBox="0 0 24 24" fill="none">
          <rect width="24" height="24" rx="6" fill="#6366f1" />
          <path d="M7 8h10M7 12h10M7 16h7" stroke="#fff" stroke-width="2" stroke-linecap="round" />
        </svg>
      </div>
      <span class="brand-name">AI 问答</span>
      <el-button class="collapse-btn" :icon="Fold" text size="small" @click="appStore.toggleSidebar" />
    </div>

    <!-- New Chat Button -->
    <div class="new-chat-section">
      <el-button class="new-chat-btn" @click="handleNewChat">
        <el-icon><ChatDotRound /></el-icon>
        <span>新对话</span>
      </el-button>
    </div>

    <div class="sidebar-divider" />

    <div class="history-section">
      <div class="section-header">
        <span class="section-title">会话记录</span>
      </div>
      <div class="conversation-list">
        <div
          v-for="conv in chatStore.conversations"
          :key="conv.id"
          class="history-item"
          :class="{ active: conv.id === chatStore.currentConversationId }"
          @click="handleSelectConversation(conv.id)"
        >
          <el-icon class="history-icon"><ChatLineSquare /></el-icon>
          <span class="history-title">{{ conv.title || "新对话" }}</span>
          <span class="history-time">{{ formatConvTime(conv.updated_at) }}</span>
          <el-button
            class="history-delete"
            :icon="Delete"
            text
            size="small"
            @click.stop="handleDeleteConversation(conv.id)"
          />
        </div>
        <div v-if="chatStore.conversations.length === 0" class="history-empty">
          暂无会话记录
        </div>
      </div>
    </div>

    <div v-if="authStore.isAdmin" class="sidebar-divider" />

    <!-- Knowledge Base Navigation -->
    <div v-if="authStore.isAdmin" class="section">
      <div
        class="nav-item"
        :class="{ active: route.path.startsWith('/knowledge') }"
        @click="router.push('/knowledge')"
      >
        <el-icon class="item-icon"><FolderOpened /></el-icon>
        <span>知识库管理</span>
      </div>
    </div>

    <div v-if="authStore.isAdmin" class="sidebar-divider" />

    <!-- Consult Page Management Navigation -->
    <div v-if="authStore.isAdmin" class="section">
      <div
        class="nav-item"
        :class="{ active: route.path === '/consult-page' }"
        @click="router.push('/consult-page')"
      >
        <el-icon class="item-icon"><Management /></el-icon>
        <span>咨询页管理</span>
      </div>
    </div>

    <div v-if="authStore.isAdmin" class="sidebar-divider" />

    <!-- Service Records Navigation -->
    <div v-if="authStore.isAdmin" class="section">
      <div
        class="nav-item"
        :class="{ active: route.path === '/service-records' }"
        @click="router.push('/service-records')"
      >
        <el-icon class="item-icon"><Tickets /></el-icon>
        <span>服务记录</span>
      </div>
    </div>

    <div v-if="authStore.isAdmin" class="sidebar-divider" />

    <!-- Data Management Navigation -->
    <div v-if="authStore.isAdmin" class="section">
      <div
        class="nav-item"
        :class="{ active: route.path === '/data' }"
        @click="router.push('/data')"
      >
        <el-icon class="item-icon"><TrendCharts /></el-icon>
        <span>数据管理</span>
      </div>
    </div>

    <div v-if="authStore.isAdmin" class="sidebar-divider" />

    <!-- Skills Navigation -->
    <div v-if="authStore.isAdmin" class="section">
      <div
        class="nav-item"
        :class="{ active: route.path === '/skills' }"
        @click="handleSkillsClick"
      >
        <el-icon class="item-icon"><DataAnalysis /></el-icon>
        <span>技能</span>
      </div>
    </div>

    <div v-if="authStore.isAdmin" class="sidebar-divider" />

    <!-- Annotation Management Navigation -->
    <div v-if="authStore.isAdmin" class="section">
      <div class="section-title annotation-title">
        <el-icon class="item-icon"><CollectionTag /></el-icon>
        <span>标注管理</span>
      </div>
      <div
        class="nav-item sub-item"
        :class="{ active: route.path === '/annotations/auto' }"
        @click="router.push('/annotations/auto')"
      >
        <el-icon class="item-icon"><CircleCheck /></el-icon>
        <span>自动标注</span>
      </div>
      <div
        class="nav-item sub-item"
        :class="{ active: route.path === '/annotations/manual' }"
        @click="router.push('/annotations/manual')"
      >
        <el-icon class="item-icon"><EditPen /></el-icon>
        <span>手工标注</span>
      </div>
    </div>

    <div v-if="authStore.isAdmin" class="sidebar-divider" />

    <!-- User Profile Bottom -->
    <div class="sidebar-footer">
      <div class="user-info">
        <el-avatar :size="28" :icon="UserFilled" />
        <div class="user-meta">
          <span class="user-name">{{ authStore.user?.username || "用户" }}</span>
          <span class="user-role">{{ authStore.isAdmin ? "管理员" : "普通用户" }}</span>
        </div>
      </div>
      <el-tooltip content="退出登录" placement="top">
        <el-button class="settings-btn" :icon="SwitchButton" text size="small" @click="handleLogout" />
      </el-tooltip>
    </div>

    <el-dialog
      v-model="newChatDialogVisible"
      title="新建对话"
      width="360px"
      align-center
    >
      <el-form label-position="top">
        <el-form-item label="知识库">
          <el-select
            v-model="newChatKnowledgeBaseIds"
            clearable
            filterable
            multiple
            collapse-tags
            collapse-tags-tooltip
            placeholder="直接大模型聊天"
            :loading="kbLoading"
            style="width: 100%"
          >
            <el-option
              v-for="kb in knowledgeBases"
              :key="kb.id"
              :label="kb.name"
              :value="kb.id"
            />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="newChatDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="confirmNewChat">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from "vue";
import { storeToRefs } from "pinia";
import { useRouter, useRoute } from "vue-router";
import {
  ChatDotRound,
  ChatLineSquare,
  CircleCheck,
  CollectionTag,
  DataAnalysis,
  Delete,
  EditPen,
  Fold,
  FolderOpened,
  Management,
  SwitchButton,
  Tickets,
  TrendCharts,
  UserFilled,
} from "@element-plus/icons-vue";

import { useAppStore } from "@/stores/app";
import { useChatStore } from "@/stores/chat";
import { useKnowledgeStore } from "@/stores/knowledge";
import { useAuthStore } from "@/stores/auth";
import { ElMessageBox } from "element-plus";

const router = useRouter();
const route = useRoute();
const appStore = useAppStore();
const chatStore = useChatStore();
const knowledgeStore = useKnowledgeStore();
const authStore = useAuthStore();
const { knowledgeBases, kbLoading } = storeToRefs(knowledgeStore);
const newChatDialogVisible = ref(false);
const newChatKnowledgeBaseIds = ref<number[]>([]);

onMounted(() => {
  chatStore.loadConversations();
  knowledgeStore.loadKnowledgeBases();
});

function formatConvTime(dateStr: string) {
  if (!dateStr) return "";
  const d = new Date(dateStr);
  const now = new Date();
  const diff = now.getTime() - d.getTime();
  if (diff < 86400000) {
    return d.toLocaleTimeString("zh-CN", {
      timeZone: "Asia/Shanghai",
      hour: "2-digit",
      minute: "2-digit",
    });
  }
  return d.toLocaleDateString("zh-CN", {
    timeZone: "Asia/Shanghai",
    month: "short",
    day: "numeric",
  });
}

function handleNewChat() {
  appStore.setMode("chat");
  newChatKnowledgeBaseIds.value = [];
  newChatDialogVisible.value = true;
}

function confirmNewChat() {
  chatStore.startNewConversation(newChatKnowledgeBaseIds.value);
  newChatDialogVisible.value = false;
  if (route.path !== "/chat") {
    router.push("/chat");
  }
}

function handleSkillsClick() {
  appStore.setMode("chat");
  if (route.path !== "/skills") {
    router.push("/skills");
  }
}

function handleSelectConversation(id: number) {
  chatStore.selectConversation(id);
  if (route.path !== "/chat") {
    router.push("/chat");
  }
}

async function handleDeleteConversation(id: number) {
  try {
    await ElMessageBox.confirm("删除该对话记录？", "确认", {
      type: "warning",
    });
    chatStore.removeConversation(id);
  } catch {
    // cancelled
  }
}

function handleLogout() {
  authStore.logout();
  router.replace("/login");
}

</script>

<style scoped>
.sidebar-container {
  display: flex;
  flex-direction: column;
  height: 100%;
  color: var(--sidebar-text);
  user-select: none;
}

/* Brand */
.sidebar-brand {
  display: flex;
  align-items: center;
  padding: 16px 16px 12px;
  gap: 8px;
}
.brand-name {
  font-size: 16px;
  font-weight: 600;
  color: #1a1a1a;
  flex: 1;
}
.collapse-btn {
  color: var(--sidebar-text-secondary);
}

/* New Chat */
.new-chat-section {
  padding: 4px 12px 8px;
}
.new-chat-btn {
  width: 100%;
  height: 40px;
  border-radius: 8px;
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  border: none;
  color: #fff;
  font-size: 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
}
.new-chat-btn:hover {
  background: linear-gradient(135deg, #5558e6, #7c4fea);
  color: #fff;
}

/* Divider */
.sidebar-divider {
  height: 1px;
  background: var(--sidebar-border);
  margin: 4px 12px;
}

/* Sections */
.section {
  padding: 4px 0;
}
.section-header,
.nav-item {
  display: flex;
  align-items: center;
  cursor: pointer;
}

.section-header {
  justify-content: space-between;
  padding: 8px 16px;
  font-size: 12px;
  color: var(--sidebar-text-secondary);
  text-transform: uppercase;
  letter-spacing: 0.5px;
}
.section-header:hover {
  color: var(--sidebar-text);
}
.section-title {
  font-weight: 500;
}
.annotation-title {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 20px;
  color: #6b7280;
  font-size: 13px;
}
.nav-item {
  margin: 0 8px;
  padding: 8px 12px;
  border-radius: 8px;
  font-size: 13px;
  gap: 8px;
  transition: background 0.15s;
}
.nav-item.sub-item {
  margin-left: 18px;
  padding-left: 14px;
}
.nav-item:hover {
  background: var(--sidebar-hover);
}
.nav-item.active {
  background: rgba(99, 102, 241, 0.08);
  color: #6366f1;
}
.item-icon {
  font-size: 16px;
  flex-shrink: 0;
}

/* History */
.history-section {
  flex: 0 0 auto;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  max-height: 220px;
}
.history-section .section-header {
  flex-shrink: 0;
}
.conversation-list {
  flex: 0 1 auto;
  overflow-y: auto;
  padding: 0 8px;
}
.history-item {
  display: flex;
  align-items: center;
  padding: 6px 12px;
  border-radius: 8px;
  cursor: pointer;
  font-size: 13px;
  gap: 6px;
  transition: background 0.15s;
}
.history-item:hover {
  background: var(--sidebar-hover);
}
.history-item.active {
  background: rgba(99, 102, 241, 0.06);
  color: #6366f1;
}
.history-icon {
  font-size: 14px;
  flex-shrink: 0;
  color: var(--sidebar-text-secondary);
}
.history-title {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.history-time {
  font-size: 11px;
  color: var(--sidebar-text-secondary);
  flex-shrink: 0;
}
.history-delete {
  color: var(--sidebar-text-secondary);
  opacity: 0;
  flex-shrink: 0;
}
.history-item:hover .history-delete {
  opacity: 1;
}
.history-empty {
  text-align: center;
  color: var(--sidebar-text-secondary);
  font-size: 12px;
  padding: 16px;
}

/* Footer */
.sidebar-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: auto;
  padding: 10px 16px;
  border-top: 1px solid var(--sidebar-border);
  flex-shrink: 0;
}
.user-info {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  font-size: 13px;
  color: var(--sidebar-text);
}
.user-meta {
  display: flex;
  flex-direction: column;
  min-width: 0;
  line-height: 1.25;
}
.user-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-weight: 500;
}
.user-role {
  color: var(--sidebar-text-secondary);
  font-size: 12px;
}
.settings-btn {
  color: var(--sidebar-text-secondary);
}
</style>

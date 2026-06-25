<template>
  <div class="sidebar-container">
    <!-- Logo / Brand -->
    <div class="sidebar-brand">
      <div class="brand-icon">
        <svg width="28" height="28" viewBox="0 0 28 28" fill="none" aria-hidden="true">
          <rect width="28" height="28" rx="8" fill="url(#sidebarLogo)" />
          <path d="M8 10h12M8 15h8" stroke="#EFFFFB" stroke-width="2.4" stroke-linecap="round" />
          <circle cx="21" cy="8" r="3" fill="#10B981" />
          <defs>
            <linearGradient id="sidebarLogo" x1="3" y1="2" x2="25" y2="27" gradientUnits="userSpaceOnUse">
              <stop stop-color="#22D3EE" />
              <stop offset=".55" stop-color="#3B82F6" />
              <stop offset="1" stop-color="#8B5CF6" />
            </linearGradient>
          </defs>
        </svg>
      </div>
      <div class="brand-copy">
        <span class="brand-name">智能问答后台管理</span>
        <span class="brand-subtitle">Knowledge AI Console</span>
      </div>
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

    <!-- Robot Management Navigation -->
    <div v-if="authStore.isAdmin" class="section">
      <div
        class="nav-item"
        :class="{ active: route.path === '/robots' || route.path === '/consult-page' }"
        @click="router.push('/robots')"
      >
        <el-icon class="item-icon"><Management /></el-icon>
        <span>机器人管理</span>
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

    <!-- Quality Data Navigation -->
    <div v-if="authStore.isAdmin" class="section">
      <div
        class="nav-item"
        :class="{ active: route.path === '/quality-data' }"
        @click="router.push('/quality-data')"
      >
        <el-icon class="item-icon"><Star /></el-icon>
        <span>质量数据</span>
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
        <span>技能管理</span>
      </div>
    </div>

    <div v-if="authStore.isAdmin" class="sidebar-divider" />

    <!-- LLM Wiki Navigation -->
    <div v-if="authStore.isAdmin" class="section">
      <div
        class="nav-item"
        :class="{ active: route.path === '/llm-wiki' }"
        @click="router.push('/llm-wiki')"
      >
        <el-icon class="item-icon"><FolderOpened /></el-icon>
        <span>LLM Wiki 管理</span>
      </div>
    </div>

    <div v-if="authStore.isAdmin" class="sidebar-divider" />

    <!-- Sensitive Words Navigation -->
    <div v-if="authStore.isAdmin" class="section">
      <div
        class="nav-item"
        :class="{ active: route.path === '/sensitive-words' }"
        @click="router.push('/sensitive-words')"
      >
        <el-icon class="item-icon"><Warning /></el-icon>
        <span>敏感词</span>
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
        <el-form-item label="测试机器人">
          <el-select
            v-model="newChatRobotId"
            clearable
            filterable
            placeholder="请选择一个机器人"
            :loading="robotsLoading"
            style="width: 100%"
          >
            <el-option
              v-for="robot in enabledRobots"
              :key="robot.id"
              :label="robot.name || robot.brand.name"
              :value="robot.id"
            />
          </el-select>
          <div v-if="!robotsLoading && enabledRobots.length === 0" class="dialog-empty">
            暂无启用机器人，请先在机器人管理中启用。
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="newChatDialogVisible = false">取消</el-button>
        <el-button type="primary" :disabled="!newChatRobotId" @click="confirmNewChat">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, onMounted } from "vue";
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
  Star,
  SwitchButton,
  Tickets,
  TrendCharts,
  UserFilled,
  Warning,
} from "@element-plus/icons-vue";

import { useAppStore } from "@/stores/app";
import { useChatStore } from "@/stores/chat";
import { useAuthStore } from "@/stores/auth";
import { getRobotConfigCollection, type ConsultPageConfig } from "@/api/consultPage";
import { ElMessageBox } from "element-plus";

const router = useRouter();
const route = useRoute();
const appStore = useAppStore();
const chatStore = useChatStore();
const authStore = useAuthStore();
const newChatDialogVisible = ref(false);
const newChatRobotId = ref("");
const robots = ref<ConsultPageConfig[]>([]);
const robotsLoading = ref(false);
const enabledRobots = computed(() => robots.value.filter((robot) => robot.enabled));

onMounted(() => {
  chatStore.loadConversations();
  loadRobots();
});

async function loadRobots() {
  robotsLoading.value = true;
  try {
    const collection = await getRobotConfigCollection();
    robots.value = Array.isArray(collection.robots) ? collection.robots : [];
  } catch {
    robots.value = [];
  } finally {
    robotsLoading.value = false;
  }
}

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
  newChatRobotId.value = "";
  if (robots.value.length === 0) {
    loadRobots();
  }
  newChatDialogVisible.value = true;
}

function confirmNewChat() {
  const robot = enabledRobots.value.find((item) => item.id === newChatRobotId.value);
  if (!robot) return;
  chatStore.startNewConversation(robot);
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
  position: relative;
  display: flex;
  flex-direction: column;
  height: 100%;
  color: var(--sidebar-text);
  user-select: none;
  background:
    linear-gradient(180deg, rgba(13, 27, 48, 0.96), rgba(5, 14, 27, 0.98)),
    radial-gradient(circle at 18% 6%, rgba(34, 211, 238, 0.22), transparent 30%);
}

.sidebar-container::before {
  content: "";
  position: absolute;
  inset: 0;
  pointer-events: none;
  background-image:
    linear-gradient(rgba(148, 163, 184, 0.07) 1px, transparent 1px),
    linear-gradient(90deg, rgba(148, 163, 184, 0.07) 1px, transparent 1px);
  background-size: 24px 24px;
  mask-image: linear-gradient(180deg, #000 0%, transparent 72%);
}

/* Brand */
.sidebar-brand {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  padding: 18px 16px 14px;
  gap: 10px;
}
.brand-icon {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border: 1px solid rgba(34, 211, 238, 0.28);
  border-radius: 12px;
  background: rgba(15, 23, 42, 0.56);
  box-shadow: 0 0 24px rgba(34, 211, 238, 0.18);
}
.brand-copy {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
  gap: 2px;
}
.brand-name {
  overflow: hidden;
  color: #f8fbff;
  font-size: 15px;
  font-weight: 760;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.brand-subtitle {
  color: #84f7e6;
  font-size: 11px;
  letter-spacing: 0.6px;
  text-transform: uppercase;
}
.collapse-btn {
  color: var(--sidebar-text-secondary);
}

/* New Chat */
.new-chat-section {
  position: relative;
  z-index: 1;
  padding: 4px 12px 8px;
}
.new-chat-btn {
  width: 100%;
  height: 42px;
  border-radius: 8px;
  background: linear-gradient(135deg, #10b981, #2563eb 54%, #7c3aed);
  border: 1px solid rgba(125, 211, 252, 0.28);
  color: #fff;
  font-size: 14px;
  font-weight: 650;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  box-shadow: 0 12px 28px rgba(37, 99, 235, 0.24);
}
.new-chat-btn:hover {
  background: linear-gradient(135deg, #14c994, #2f70f0 54%, #8b5cf6);
  color: #fff;
}

/* Divider */
.sidebar-divider {
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(148, 163, 184, 0.24), transparent);
  margin: 4px 12px;
}

/* Sections */
.section {
  position: relative;
  z-index: 1;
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
  color: #9fb1ca;
  font-size: 13px;
}
.nav-item {
  margin: 0 8px;
  padding: 9px 12px;
  border-radius: 8px;
  font-size: 13px;
  gap: 8px;
  color: #d6e2f3;
  border: 1px solid transparent;
  transition: background 0.15s, border-color 0.15s, color 0.15s, transform 0.15s;
}
.nav-item.sub-item {
  margin-left: 18px;
  padding-left: 14px;
}
.nav-item:hover {
  background: var(--sidebar-hover);
  border-color: rgba(34, 211, 238, 0.18);
  color: #f8fbff;
}
.nav-item.active {
  background:
    linear-gradient(90deg, rgba(34, 211, 238, 0.16), rgba(59, 130, 246, 0.12)),
    rgba(15, 23, 42, 0.36);
  border-color: rgba(34, 211, 238, 0.32);
  color: #7dd3fc;
  box-shadow: inset 3px 0 0 #22d3ee;
}
.item-icon {
  font-size: 16px;
  flex-shrink: 0;
}

/* History */
.history-section {
  position: relative;
  z-index: 1;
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
.conversation-list::-webkit-scrollbar {
  width: 6px;
}
.conversation-list::-webkit-scrollbar-thumb {
  border-radius: 999px;
  background: rgba(125, 211, 252, 0.28);
}
.history-item {
  display: flex;
  align-items: center;
  padding: 6px 12px;
  border-radius: 8px;
  cursor: pointer;
  font-size: 13px;
  gap: 6px;
  color: #d6e2f3;
  transition: background 0.15s, color 0.15s;
}
.history-item:hover {
  background: var(--sidebar-hover);
}
.history-item.active {
  background: rgba(59, 130, 246, 0.16);
  color: #7dd3fc;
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
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: auto;
  padding: 10px 16px;
  border-top: 1px solid rgba(148, 163, 184, 0.18);
  background: rgba(3, 10, 22, 0.34);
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

.dialog-empty {
  margin-top: 8px;
  color: #909399;
  font-size: 12px;
  line-height: 1.5;
}
</style>

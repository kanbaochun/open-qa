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

    <!-- Skills Section -->
    <div class="section">
      <div class="section-header" @click="appStore.toggleSkills()">
        <span class="section-title">技能</span>
        <div class="section-actions">
          <el-icon class="section-toggle" :class="{ rotated: !appStore.skillsExpanded }">
            <ArrowDown />
          </el-icon>
        </div>
      </div>
      <div v-show="appStore.skillsExpanded" class="section-items">
        <div
          v-for="skill in appStore.skills"
          :key="skill.id"
          class="section-item"
          :class="{ active: currentSkill === skill.id }"
          @click="handleSkillClick(skill.id)"
        >
          <el-icon class="item-icon"><component :is="skillIcons[skill.icon]" /></el-icon>
          <span>{{ skill.name }}</span>
        </div>
      </div>
    </div>

    <div class="sidebar-divider" />

    <!-- Knowledge Base Section -->
    <div class="section">
      <div class="section-header" @click="appStore.toggleKnowledge()">
        <span class="section-title">知识库管理</span>
        <div class="section-actions">
          <el-icon class="section-toggle" :class="{ rotated: !appStore.knowledgeExpanded }">
            <ArrowDown />
          </el-icon>
        </div>
      </div>
      <div v-show="appStore.knowledgeExpanded" class="section-items">
        <div
          v-for="kb in appStore.knowledgeBases"
          :key="kb.id"
          class="section-item"
          :class="{ active: currentKb === kb.id }"
          @click="handleKbClick(kb.id)"
        >
          <el-icon class="item-icon"><FolderOpened /></el-icon>
          <span>{{ kb.name }}</span>
          <el-tag size="small" class="doc-count">{{ kb.docCount }}个文档</el-tag>
        </div>
      </div>
    </div>

    <div class="sidebar-divider" />

    <!-- Chat History Section -->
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

    <!-- User Profile Bottom -->
    <div class="sidebar-footer">
      <div class="user-info">
        <el-avatar :size="28" :icon="UserFilled" />
        <span class="user-name">用户</span>
      </div>
      <el-button class="settings-btn" :icon="Setting" text size="small" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRouter, useRoute } from "vue-router";
import {
  ArrowDown,
  ChatDotRound,
  ChatLineSquare,
  DataAnalysis,
  Delete,
  Document,
  Fold,
  FolderOpened,
  Setting,
  UserFilled,
} from "@element-plus/icons-vue";

const skillIcons: Record<string, any> = {
  DataAnalysis,
  Document,
};
import { useAppStore } from "@/stores/app";
import { useChatStore } from "@/stores/chat";
import { ElMessageBox } from "element-plus";

const router = useRouter();
const route = useRoute();
const appStore = useAppStore();
const chatStore = useChatStore();

const currentSkill = ref<string | null>(null);
const currentKb = ref<string | null>(null);

onMounted(() => {
  chatStore.loadConversations();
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

async function handleNewChat() {
  currentSkill.value = null;
  currentKb.value = null;
  appStore.setMode("chat");
  await chatStore.createNewConversation();
  if (route.path !== "/chat") {
    router.push("/chat");
  }
}

function handleSkillClick(skillId: string) {
  currentSkill.value = skillId;
  currentKb.value = null;
  if (skillId === "biz-query") {
    appStore.setMode("chat");
  } else if (skillId === "policy-qa") {
    appStore.setMode("rag");
  }
  if (route.path !== "/chat") {
    router.push("/chat");
  }
}

function handleKbClick(kbId: string) {
  currentKb.value = kbId;
  currentSkill.value = null;
  appStore.setMode("rag");
  if (route.path !== "/chat") {
    router.push("/chat");
  }
}

async function handleSelectConversation(id: number) {
  await chatStore.selectConversation(id);
}

async function handleDeleteConversation(id: number) {
  try {
    await ElMessageBox.confirm("删除该对话记录？", "确认", {
      type: "warning",
    });
    await chatStore.removeConversation(id);
  } catch {
    // cancelled
  }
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
.section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 16px;
  cursor: pointer;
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
.section-actions {
  display: flex;
  align-items: center;
  gap: 4px;
}
.section-toggle {
  transition: transform 0.2s;
  font-size: 12px;
}
.section-toggle.rotated {
  transform: rotate(-90deg);
}
.section-items {
  padding: 0 8px;
}
.section-item {
  display: flex;
  align-items: center;
  padding: 8px 12px;
  border-radius: 8px;
  cursor: pointer;
  font-size: 13px;
  gap: 8px;
  transition: background 0.15s;
}
.section-item:hover {
  background: var(--sidebar-hover);
}
.section-item.active {
  background: rgba(99, 102, 241, 0.08);
  color: #6366f1;
}
.item-icon {
  font-size: 16px;
  flex-shrink: 0;
}
.doc-count {
  margin-left: auto;
  font-size: 11px;
  background: rgba(99, 102, 241, 0.08);
  color: #6366f1;
  border: none;
}

/* History */
.history-section {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  min-height: 0;
}
.history-section .section-header {
  flex-shrink: 0;
}
.conversation-list {
  flex: 1;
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
  padding: 10px 16px;
  border-top: 1px solid var(--sidebar-border);
  flex-shrink: 0;
}
.user-info {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--sidebar-text);
}
.settings-btn {
  color: var(--sidebar-text-secondary);
}
</style>
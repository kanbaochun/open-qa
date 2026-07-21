<template>
  <div class="chat-view" :class="{ 'is-chatting': hasContent }">
    <!-- Empty State: Everything Centered -->
    <div v-if="showRobotPicker" class="empty-state robot-picker-state">
      <div class="empty-brand">
        <svg width="48" height="48" viewBox="0 0 64 64" fill="none" aria-hidden="true">
          <rect width="64" height="64" rx="18" fill="#07111F" />
          <path d="M17 20h30v22H17z" fill="#10213A" stroke="url(#chatLogo)" stroke-width="3" />
          <path d="M24 29h17M24 36h10" stroke="#EFFFFB" stroke-width="4" stroke-linecap="round" />
          <circle cx="49" cy="18" r="6" fill="#10B981" />
          <defs>
            <linearGradient id="chatLogo" x1="16" y1="18" x2="49" y2="45" gradientUnits="userSpaceOnUse">
              <stop stop-color="#22D3EE" />
              <stop offset=".58" stop-color="#3B82F6" />
              <stop offset="1" stop-color="#8B5CF6" />
            </linearGradient>
          </defs>
        </svg>
      </div>
      <span class="empty-kicker">智能问答后台管理</span>
      <h1 class="empty-greeting">选择机器人进行测试</h1>
      <p class="empty-subtitle">请选择一个已启用机器人，后台将使用该机器人的知识库配置进行问答测试。</p>
      <el-alert
        v-if="streamError"
        class="chat-error"
        type="error"
        :title="streamError"
        :closable="false"
        show-icon
      />
      <div v-if="robotsLoading" class="robot-loading">机器人加载中...</div>
      <div v-else-if="enabledRobots.length" class="robot-test-grid">
        <button
          v-for="robot in enabledRobots"
          :key="robot.id"
          class="robot-test-card"
          type="button"
          @click="startRobotTest(robot)"
        >
          <span class="robot-test-logo">
            <img v-if="robot.brand.logoUrl" :src="robot.brand.logoUrl" :alt="robot.name" />
            <b v-else>{{ robot.brand.logoText || robot.brand.name.slice(0, 1) || "机" }}</b>
          </span>
          <span class="robot-test-meta">
            <strong>{{ robot.name || robot.brand.name || "未命名机器人" }}</strong>
            <span>{{ robot.brand.subtitle || "暂无副标题" }}</span>
          </span>
          <em>{{ robot.knowledgeBaseIds.length }} 个知识库</em>
        </button>
      </div>
      <div v-else class="robot-empty-panel">
        <strong>暂无启用机器人</strong>
        <span>请先在机器人管理中创建或启用机器人。</span>
      </div>
    </div>

    <!-- Chatting State -->
    <template v-else>
      <div class="robot-test-context" aria-label="当前测试机器人">
        <span class="robot-test-dot" />
        <span class="robot-test-caption">当前测试机器人</span>
        <strong>{{ selectedRobot?.name }}</strong>
        <span v-if="selectedRobot?.subtitle" class="robot-test-subtitle">{{ selectedRobot.subtitle }}</span>
      </div>
      <div class="chat-messages" ref="messagesContainer" @scroll="onScroll">
        <ChatMessage
          v-for="msg in messages"
          :key="msg.id"
          :message="msg"
          :thinking="getThinking(msg.id)"
          :tool-calls="getToolCalls(msg.id)"
          @open-source="openSourceDrawer"
        />
        <!-- Streaming message -->
        <ChatMessage
          v-if="isStreaming && (streamingContent || streamingThinking || toolCalls.length > 0)"
          :message="{ id: 0, conversation_id: 0, role: 'assistant', content: streamingContent, created_at: '' }"
          :streaming="true"
          :thinking="streamingThinking"
          :tool-calls="toolCalls"
          @open-source="openSourceDrawer"
        />
      </div>

      <!-- Scroll to bottom button -->
      <button
        v-if="userScrolledUp && isStreaming"
        class="scroll-to-bottom"
        @click="scrollToBottom"
      >
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <polyline points="6 9 12 15 18 9"></polyline>
        </svg>
        回到底部
      </button>

      <ChatInput
        :disabled="isStreaming"
        :knowledge-base-names="selectedKnowledgeBaseNames"
        @send="onSend"
      />
      <el-alert
        v-if="streamError"
        class="chat-error"
        type="error"
        :title="streamError"
        :closable="false"
        show-icon
      />
    </template>

    <el-drawer
      v-model="sourceDrawerOpen"
      direction="rtl"
      size="min(640px, 100%)"
      destroy-on-close
      class="source-drawer"
    >
      <template #header>
        <div class="source-drawer-header">
          <span>检索资料</span>
          <strong>{{ selectedSource?.title || "资料详情" }}</strong>
        </div>
      </template>
      <div
        v-if="selectedSource?.sourceUrl || selectedSource?.confidenceText"
        class="source-drawer-meta"
      >
        <a
          v-if="selectedSource?.sourceUrl"
          :href="selectedSource.sourceUrl"
          target="_blank"
          rel="noopener noreferrer"
        >
          查看原文
        </a>
        <span v-if="selectedSource?.confidenceText">{{ selectedSource.confidenceText }}</span>
      </div>
      <div
        class="source-drawer-content"
        v-html="renderedSourceContent"
      />
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { storeToRefs } from "pinia";
import { Marked } from "marked";
import DOMPurify from "dompurify";
import { normalizeMarkdownLinks } from "@/utils/markdownLinks";
import { useChatStore } from "@/stores/chat";
import { useKnowledgeStore } from "@/stores/knowledge";
import ChatMessage from "@/components/ChatMessage.vue";
import ChatInput from "@/components/ChatInput.vue";
import type { ToolCallEvent } from "@/api/chat";
import {
  getRobotConfigCollection,
  type ConsultPageConfig,
} from "@/api/consultPage";

const marked = new Marked();
const chatStore = useChatStore();
const knowledgeStore = useKnowledgeStore();
const { messages, selectedKnowledgeBaseIds, selectedRobot, isStreaming, streamingContent, streamingThinking, toolCalls, streamError, messageThinkings, messageToolCalls } = storeToRefs(chatStore);
const { knowledgeBases } = storeToRefs(knowledgeStore);
const robots = ref<ConsultPageConfig[]>([]);
const robotsLoading = ref(false);

const hasContent = computed(() => messages.value.length > 0 || isStreaming.value);
const showRobotPicker = computed(() => !selectedRobot.value && !isStreaming.value);
const enabledRobots = computed(() => robots.value.filter((robot) => robot.enabled));
const selectedKnowledgeBaseNames = computed(() => {
  const selected = new Set(selectedKnowledgeBaseIds.value);
  return knowledgeBases.value
    .filter((kb) => selected.has(kb.id))
    .map((kb) => kb.name);
});
const sourceDrawerOpen = ref(false);
const selectedSource = ref<{
  title: string;
  summary: string;
  content: string;
  sourceUrl?: string;
  confidenceText?: string;
} | null>(null);
const renderedSourceContent = computed(() => {
  if (!selectedSource.value) return "";
  const raw = marked.parse(normalizeMarkdownLinks(selectedSource.value.content)) as string;
  return DOMPurify.sanitize(raw);
});

onMounted(() => {
  knowledgeStore.loadKnowledgeBases();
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

function startRobotTest(robot: ConsultPageConfig) {
  chatStore.startNewConversation(robot);
}

function openSourceDrawer(source: {
  title: string;
  summary: string;
  content: string;
  sourceUrl?: string;
  confidenceText?: string;
}) {
  selectedSource.value = source;
  sourceDrawerOpen.value = true;
}

async function onSend(content: string) {
  await chatStore.sendMessage(content);
}

function getThinking(msgId: number): string | undefined {
  return messageThinkings.value.get(msgId);
}

function getToolCalls(msgId: number): ToolCallEvent[] | undefined {
  return messageToolCalls.value.get(msgId);
}

const messagesContainer = ref<HTMLElement | null>(null);
const userScrolledUp = ref(false);

// 判断是否接近底部（阈值 80px）
function isNearBottom(el: HTMLElement): boolean {
  return el.scrollHeight - el.scrollTop - el.clientHeight < 80;
}

function onScroll() {
  if (!messagesContainer.value) return;
  userScrolledUp.value = !isNearBottom(messagesContainer.value);
}

function scrollToBottom() {
  userScrolledUp.value = false;
  if (messagesContainer.value) {
    messagesContainer.value.scrollTop = messagesContainer.value.scrollHeight;
  }
}

// 新增用户消息时重置滚动状态（自动跟随到底部）
watch(
  () => messages.value.length,
  (newLen, oldLen) => {
    if (newLen > (oldLen ?? 0)) {
      userScrolledUp.value = false;
    }
  }
);

// 智能滚动：只有用户未上滑时才自动跟随
watch(
  () => [messages.value.length, streamingContent.value, streamingThinking.value, toolCalls.value.length],
  async () => {
    await nextTick();
    if (messagesContainer.value && !userScrolledUp.value) {
      messagesContainer.value.scrollTop =
        messagesContainer.value.scrollHeight;
    }
  },
  { deep: true }
);
</script>

<style scoped>
.chat-view {
  position: relative;
  display: flex;
  flex-direction: column;
  height: 100%;
  background:
    radial-gradient(circle at 50% 12%, rgba(34, 211, 238, 0.16), transparent 28%),
    linear-gradient(180deg, rgba(255, 255, 255, 0.76), rgba(247, 251, 255, 0.9));
  overflow: hidden;
}

.chat-view::before {
  content: "";
  position: absolute;
  inset: 20px 24px;
  pointer-events: none;
  border: 1px solid rgba(59, 130, 246, 0.12);
  border-radius: 8px;
  background: linear-gradient(135deg, rgba(255, 255, 255, 0.56), rgba(255, 255, 255, 0.18));
}

/* ---- Empty State ---- */
.empty-state {
  position: relative;
  z-index: 1;
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 40px 20px;
}

.empty-brand {
  display: grid;
  place-items: center;
  width: 72px;
  height: 72px;
  margin-bottom: 12px;
  border: 1px solid rgba(34, 211, 238, 0.22);
  border-radius: 20px;
  background: rgba(255, 255, 255, 0.64);
  box-shadow: 0 18px 50px rgba(37, 99, 235, 0.16);
}

.empty-kicker {
  margin-bottom: 8px;
  color: #2563eb;
  font-size: 13px;
  font-weight: 760;
  letter-spacing: 0.8px;
}

.empty-greeting {
  font-size: 28px;
  font-weight: 760;
  color: #0f172a;
  margin: 0 0 10px;
}

.empty-subtitle {
  max-width: 620px;
  margin: 0 0 26px;
  color: #64748b;
  font-size: 14px;
  line-height: 1.7;
  text-align: center;
}

.chat-error {
  max-width: 800px;
  margin: 0 auto 12px;
}

.center-input {
  width: 100%;
  max-width: 680px;
}

.robot-loading,
.robot-empty-panel {
  display: grid;
  place-items: center;
  width: min(720px, 100%);
  min-height: 140px;
  border: 1px dashed rgba(59, 130, 246, 0.28);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.62);
  color: #64748b;
}

.robot-empty-panel {
  gap: 6px;
}

.robot-empty-panel strong {
  color: #0f172a;
  font-size: 16px;
}

.robot-test-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  width: min(900px, 100%);
  gap: 14px;
}

.robot-test-card {
  display: grid;
  grid-template-columns: 48px minmax(0, 1fr);
  gap: 12px;
  align-items: center;
  min-height: 104px;
  padding: 16px;
  border: 1px solid rgba(59, 130, 246, 0.16);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.78);
  box-shadow: 0 14px 36px rgba(15, 23, 42, 0.08);
  color: #172033;
  cursor: pointer;
  text-align: left;
  transition: transform 0.16s, border-color 0.16s, box-shadow 0.16s;
}

.robot-test-card:hover {
  border-color: rgba(34, 211, 238, 0.52);
  box-shadow: 0 20px 50px rgba(37, 99, 235, 0.13);
  transform: translateY(-2px);
}

.robot-test-logo {
  display: grid;
  place-items: center;
  overflow: hidden;
  border-radius: 8px;
  background: linear-gradient(135deg, #10b981, #2563eb 58%, #7c3aed);
  color: #fff;
  font-weight: 800;
}

.robot-test-logo {
  width: 48px;
  height: 48px;
}

.robot-test-logo img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.robot-test-meta {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 5px;
}

.robot-test-meta strong {
  overflow: hidden;
  font-size: 15px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.robot-test-meta span,
.robot-test-card em {
  color: #64748b;
  font-size: 12px;
  font-style: normal;
}

.robot-test-card em {
  grid-column: 2;
}

/* ---- Chatting State ---- */
.robot-test-context {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  gap: 8px;
  width: min(960px, calc(100% - 48px));
  min-height: 34px;
  margin: 18px auto 0;
  color: #334155;
  font-size: 13px;
  line-height: 1.4;
}

.robot-test-dot {
  width: 8px;
  height: 8px;
  border-radius: 999px;
  background: #10b981;
  box-shadow: 0 0 0 4px rgba(16, 185, 129, 0.12);
}

.robot-test-caption {
  color: #64748b;
  font-weight: 600;
}

.robot-test-context strong {
  color: #0f172a;
  font-size: 15px;
  font-weight: 760;
}

.robot-test-subtitle {
  overflow: hidden;
  color: #64748b;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.robot-test-subtitle::before {
  content: "/";
  margin-right: 8px;
  color: #94a3b8;
}

.chat-messages {
  position: relative;
  z-index: 1;
  flex: 1;
  overflow-y: auto;
  padding: 24px 20px;
  max-width: 840px;
  width: 100%;
  margin: 0 auto;
}

.source-drawer-header {
  display: flex;
  flex-direction: column;
  min-width: 0;
  gap: 4px;
}

.source-drawer-header span {
  color: #909399;
  font-size: 12px;
}

.source-drawer-header strong {
  overflow: hidden;
  color: #1f2937;
  font-size: 15px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.source-drawer-content {
  color: #374151;
  font-size: 14px;
  line-height: 1.75;
  word-break: break-word;
}

.source-drawer-meta {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin: 0 0 14px;
  padding: 10px 12px;
  border: 1px solid #bfdbfe;
  border-radius: 8px;
  background: #eff6ff;
  color: #475569;
  font-size: 13px;
}

.source-drawer-meta a {
  color: #2563eb;
  font-weight: 700;
  text-decoration: none;
}

.source-drawer-meta a:hover {
  text-decoration: underline;
}

.source-drawer-content :deep(*) {
  max-width: 100%;
}

.source-drawer-content :deep(p) {
  margin: 0 0 12px;
}

.source-drawer-content :deep(img) {
  display: block;
  max-width: 100%;
  height: auto;
  margin: 14px 0;
  border: 1px solid #e5e7eb;
  border-radius: 6px;
}

.source-drawer-content :deep(table) {
  display: block;
  width: max-content;
  max-width: 100%;
  margin: 14px 0;
  overflow-x: auto;
  border-collapse: collapse;
}

.source-drawer-content :deep(th),
.source-drawer-content :deep(td) {
  border: 1px solid #dcdfe6;
  padding: 8px 10px;
  text-align: left;
  vertical-align: top;
}

.source-drawer-content :deep(th) {
  background: #f5f7fa;
}

.source-drawer-content :deep(pre) {
  padding: 12px;
  overflow: auto;
  border-radius: 6px;
  background: #f3f4f6;
  white-space: pre-wrap;
}

.source-drawer-content :deep(code) {
  border-radius: 3px;
  background: #eef0f3;
  padding: 2px 5px;
}

.source-drawer-content :deep(pre code) {
  padding: 0;
  background: transparent;
}

/* ---- Scroll to Bottom Button ---- */
.scroll-to-bottom {
  position: fixed;
  bottom: 100px;
  left: 50%;
  transform: translateX(-50%);
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 16px;
  border: none;
  border-radius: 20px;
  background: rgba(99, 102, 241, 0.9);
  color: #ffffff;
  font-size: 13px;
  cursor: pointer;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
  transition: background 0.2s, transform 0.2s;
  z-index: 10;
}

.scroll-to-bottom:hover {
  background: rgba(99, 102, 241, 1);
  transform: translateX(-50%) scale(1.05);
}

.scroll-to-bottom:active {
  transform: translateX(-50%) scale(0.98);
}

.scroll-to-bottom svg {
  flex-shrink: 0;
}
</style>

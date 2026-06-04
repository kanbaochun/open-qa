<template>
  <div class="chat-view" :class="{ 'is-chatting': hasContent }">
    <!-- Empty State: Everything Centered -->
    <div v-if="!hasContent" class="empty-state">
      <div class="empty-brand">
        <svg width="40" height="40" viewBox="0 0 64 64" fill="none">
          <circle cx="32" cy="32" r="32" fill="#e8edff" />
          <path
            d="M20 24a4 4 0 014-4h16a4 4 0 014 4v12a4 4 0 01-4 4H24a4 4 0 01-4-4V24z"
            fill="#6366f1"
          />
          <circle cx="26" cy="32" r="2" fill="#fff" />
          <circle cx="38" cy="32" r="2" fill="#fff" />
          <path d="M26 38h12" stroke="#fff" stroke-width="2" stroke-linecap="round" />
        </svg>
      </div>
      <h1 class="empty-greeting">有什么可以帮你的?</h1>
      <el-alert
        v-if="streamError"
        class="chat-error"
        type="error"
        :title="streamError"
        :closable="false"
        show-icon
      />
      <ChatInput
        class="center-input"
        :disabled="false"
        :knowledge-base-names="selectedKnowledgeBaseNames"
        @send="onSend"
      />
    </div>

    <!-- Chatting State -->
    <template v-else>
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
        class="source-drawer-content"
        v-html="renderedSourceContent"
      />
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";
import { storeToRefs } from "pinia";
import { Marked } from "marked";
import DOMPurify from "dompurify";
import { useChatStore } from "@/stores/chat";
import { useKnowledgeStore } from "@/stores/knowledge";
import ChatMessage from "@/components/ChatMessage.vue";
import ChatInput from "@/components/ChatInput.vue";
import type { ToolCallEvent } from "@/api/chat";

const marked = new Marked();
const chatStore = useChatStore();
const knowledgeStore = useKnowledgeStore();
const { messages, selectedKnowledgeBaseIds, isStreaming, streamingContent, streamingThinking, toolCalls, streamError, messageThinkings, messageToolCalls } = storeToRefs(chatStore);
const { knowledgeBases } = storeToRefs(knowledgeStore);

const hasContent = computed(() => messages.value.length > 0 || isStreaming.value);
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
} | null>(null);
const renderedSourceContent = computed(() => {
  if (!selectedSource.value) return "";
  const raw = marked.parse(selectedSource.value.content) as string;
  return DOMPurify.sanitize(raw);
});

function openSourceDrawer(source: {
  title: string;
  summary: string;
  content: string;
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
  display: flex;
  flex-direction: column;
  height: 100%;
  background: #ffffff;
}

/* ---- Empty State ---- */
.empty-state {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 40px 20px;
}

.empty-brand {
  margin-bottom: 16px;
  opacity: 0.85;
}

.empty-greeting {
  font-size: 24px;
  font-weight: 500;
  color: #1a1a1a;
  margin: 0 0 28px;
}

.chat-error {
  max-width: 800px;
  margin: 0 auto 12px;
}

.center-input {
  width: 100%;
  max-width: 680px;
}

/* ---- Chatting State ---- */
.chat-messages {
  flex: 1;
  overflow-y: auto;
  padding: 24px 40px;
  max-width: 960px;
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

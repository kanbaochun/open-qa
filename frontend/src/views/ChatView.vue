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
      <ChatInput
        class="center-input"
        :disabled="false"
        @send="onSend"
      />
    </div>

    <!-- Chatting State -->
    <template v-else>
      <div class="chat-messages" ref="messagesContainer">
        <ChatMessage
          v-for="msg in messages"
          :key="msg.id"
          :message="msg"
        />
        <ChatMessage
          v-if="isStreaming && streamingContent"
          :message="{ id: 0, conversation_id: 0, role: 'assistant', content: streamingContent, created_at: '' }"
          :streaming="true"
        />
      </div>

      <ChatInput
        :disabled="isStreaming"
        @send="onSend"
      />
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { storeToRefs } from "pinia";
import { useChatStore } from "@/stores/chat";
import { useAppStore } from "@/stores/app";
import ChatMessage from "@/components/ChatMessage.vue";
import ChatInput from "@/components/ChatInput.vue";

const chatStore = useChatStore();
const appStore = useAppStore();
const { messages, isStreaming, streamingContent } = storeToRefs(chatStore);

const hasContent = computed(() => messages.value.length > 0 || isStreaming.value);

onMounted(() => {
  chatStore.loadConversations();
});

async function onSend(content: string) {
  const useRag = appStore.currentMode === "rag";
  await chatStore.sendMessage(content, useRag);
}

const messagesContainer = ref<HTMLElement | null>(null);

watch(
  () => [messages.value.length, streamingContent.value],
  async () => {
    await nextTick();
    if (messagesContainer.value) {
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

.center-input {
  width: 100%;
  max-width: 680px;
}

/* ---- Chatting State ---- */
.chat-messages {
  flex: 1;
  overflow-y: auto;
  padding: 24px 40px;
  max-width: 800px;
  width: 100%;
  margin: 0 auto;
}
</style>
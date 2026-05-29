import { defineStore } from "pinia";
import { ref } from "vue";
import * as chatApi from "@/api/chat";
import type { ChatHistoryMessage, Message, ToolCallEvent } from "@/api/chat";

const STORAGE_KEY = "openqa.chat.conversations";

export interface LocalConversation {
  id: number;
  title: string;
  knowledge_base_ids: number[];
  messages: Message[];
  created_at: string;
  updated_at: string;
}

export const useChatStore = defineStore("chat", () => {
  const conversations = ref<LocalConversation[]>([]);
  const currentConversationId = ref<number | null>(null);
  const messages = ref<Message[]>([]);
  const selectedKnowledgeBaseIds = ref<number[]>([]);
  const streamingContent = ref("");
  const streamingThinking = ref("");
  const isStreaming = ref(false);
  const toolCalls = ref<ToolCallEvent[]>([]);
  const streamError = ref("");

  const messageThinkings = ref<Map<number, string>>(new Map());
  const messageToolCalls = ref<Map<number, ToolCallEvent[]>>(new Map());

  function saveConversations() {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(conversations.value));
  }

  function loadConversations() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      conversations.value = raw ? JSON.parse(raw) : [];
    } catch {
      conversations.value = [];
    }
  }

  function syncCurrentConversation() {
    const conv = conversations.value.find((item) => item.id === currentConversationId.value);
    if (!conv) return;
    conv.messages = [...messages.value];
    conv.knowledge_base_ids = [...selectedKnowledgeBaseIds.value];
    conv.updated_at = new Date().toISOString();
    saveConversations();
  }

  function startNewConversation(knowledgeBaseIds: number[] = []) {
    const now = new Date().toISOString();
    const conv: LocalConversation = {
      id: Date.now(),
      title: "新对话",
      knowledge_base_ids: [...knowledgeBaseIds],
      messages: [],
      created_at: now,
      updated_at: now,
    };
    conversations.value.unshift(conv);
    currentConversationId.value = conv.id;
    selectedKnowledgeBaseIds.value = [...knowledgeBaseIds];
    messages.value = [];
    streamingContent.value = "";
    streamingThinking.value = "";
    toolCalls.value = [];
    streamError.value = "";
    isStreaming.value = false;
    messageThinkings.value = new Map();
    messageToolCalls.value = new Map();
    saveConversations();
  }

  function selectConversation(id: number) {
    const conv = conversations.value.find((item) => item.id === id);
    if (!conv) return;
    currentConversationId.value = conv.id;
    selectedKnowledgeBaseIds.value = [...conv.knowledge_base_ids];
    messages.value = [...conv.messages];
    streamingContent.value = "";
    streamingThinking.value = "";
    toolCalls.value = [];
    streamError.value = "";
    isStreaming.value = false;
    messageThinkings.value = new Map();
    messageToolCalls.value = new Map();
    for (const msg of messages.value) {
      if (msg.thinking) {
        messageThinkings.value.set(msg.id, msg.thinking);
      }
      if (msg.tool_calls && msg.tool_calls.length > 0) {
        messageToolCalls.value.set(msg.id, msg.tool_calls);
      }
    }
  }

  function removeConversation(id: number) {
    conversations.value = conversations.value.filter((item) => item.id !== id);
    if (currentConversationId.value === id) {
      currentConversationId.value = null;
      messages.value = [];
      selectedKnowledgeBaseIds.value = [];
      messageThinkings.value = new Map();
      messageToolCalls.value = new Map();
    }
    saveConversations();
  }

  function buildHistory(): ChatHistoryMessage[] {
    return messages.value
      .filter((msg) => msg.role === "user" || msg.role === "assistant")
      .map((msg) => ({
        role: msg.role as "user" | "assistant",
        content: msg.content,
      }));
  }

  async function sendMessage(content: string) {
    streamError.value = "";
    if (currentConversationId.value === null) {
      startNewConversation([]);
    }

    const history = buildHistory();
    const now = Date.now();
    const userMsg: Message = {
      id: now,
      conversation_id: currentConversationId.value ?? 0,
      role: "user",
      content,
      created_at: new Date().toISOString(),
    };
    messages.value.push(userMsg);
    const conv = conversations.value.find((item) => item.id === currentConversationId.value);
    if (conv && conv.title === "新对话") {
      conv.title = content.length > 50 ? content.slice(0, 50) + "..." : content;
    }
    syncCurrentConversation();
    streamingContent.value = "";
    streamingThinking.value = "";
    toolCalls.value = [];
    isStreaming.value = true;

    try {
      const cbs: chatApi.ChatStreamCallbacks = {
        onToken: (chunk: string) => {
          streamingContent.value += chunk;
        },
        onThinking: (event: chatApi.ThinkingEvent) => {
          streamingThinking.value += event.content;
        },
        onToolResult: (event: ToolCallEvent) => {
          toolCalls.value.push(event);
        },
        onDone: (fullText: string, fullThinking?: string) => {
          const assistantMsg: Message = {
            id: Date.now() + 1,
            conversation_id: currentConversationId.value ?? 0,
            role: "assistant",
            content: fullText,
            thinking: fullThinking || null,
            tool_calls: toolCalls.value.length > 0 ? [...toolCalls.value] : null,
            created_at: new Date().toISOString(),
          };
          messages.value.push(assistantMsg);

          if (fullThinking) {
            messageThinkings.value.set(assistantMsg.id, fullThinking);
          }
          if (toolCalls.value.length > 0) {
            messageToolCalls.value.set(assistantMsg.id, [...toolCalls.value]);
          }

          streamingContent.value = "";
          streamingThinking.value = "";
          toolCalls.value = [];
          isStreaming.value = false;
          syncCurrentConversation();
        },
        onError: (err: Error) => {
          isStreaming.value = false;
          streamingContent.value = "";
          streamingThinking.value = "";
          toolCalls.value = [];
          streamError.value = err.message || "消息发送失败";
          console.error("Stream error:", err);
        },
      };

      await chatApi.streamChat(
        content,
        selectedKnowledgeBaseIds.value,
        history,
        5,
        cbs,
      );
    } catch (err) {
      isStreaming.value = false;
      streamingContent.value = "";
      streamingThinking.value = "";
      toolCalls.value = [];
      streamError.value = err instanceof Error ? err.message : String(err);
      console.error("Stream error:", err);
    }
  }

  return {
    conversations,
    currentConversationId,
    messages,
    selectedKnowledgeBaseIds,
    streamingContent,
    streamingThinking,
    toolCalls,
    streamError,
    isStreaming,
    messageThinkings,
    messageToolCalls,
    loadConversations,
    startNewConversation,
    selectConversation,
    removeConversation,
    sendMessage,
  };
});

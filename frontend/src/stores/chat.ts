import { defineStore } from "pinia";
import { ref } from "vue";
import * as chatApi from "@/api/chat";
import type { ChatHistoryMessage, Message, ToolCallEvent } from "@/api/chat";
import type { ConsultPageConfig } from "@/api/consultPage";

const STORAGE_KEY = "openqa.chat.conversations";

export interface ChatRobotSelection {
  id: string;
  name: string;
  subtitle: string;
  logoText: string;
  logoUrl: string;
  knowledgeBaseIds: number[];
}

export interface LocalConversation {
  id: number;
  title: string;
  robot_id?: string;
  robot_name?: string;
  robot_subtitle?: string;
  robot_logo_text?: string;
  robot_logo_url?: string;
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
  const selectedRobot = ref<ChatRobotSelection | null>(null);
  const streamingContent = ref("");
  const streamingThinking = ref("");
  const streamingMessageId = ref<number | null>(null);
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
      const parsed = raw ? JSON.parse(raw) : [];
      conversations.value = Array.isArray(parsed)
        ? parsed.map((item) => ({
          ...item,
          knowledge_base_ids: Array.isArray(item.knowledge_base_ids) ? item.knowledge_base_ids : [],
        }))
        : [];
    } catch {
      conversations.value = [];
    }
  }

  function toChatRobot(robot: ConsultPageConfig): ChatRobotSelection {
    return {
      id: robot.id,
      name: robot.name || robot.brand.name || "未命名机器人",
      subtitle: robot.brand.subtitle || "",
      logoText: robot.brand.logoText || robot.brand.name?.slice(0, 1) || "机",
      logoUrl: robot.brand.logoUrl || "",
      knowledgeBaseIds: Array.isArray(robot.knowledgeBaseIds) ? [...robot.knowledgeBaseIds] : [],
    };
  }

  function conversationRobot(conv: LocalConversation): ChatRobotSelection | null {
    if (!conv.robot_id) return null;
    return {
      id: conv.robot_id,
      name: conv.robot_name || "未命名机器人",
      subtitle: conv.robot_subtitle || "",
      logoText: conv.robot_logo_text || (conv.robot_name || "机").slice(0, 1),
      logoUrl: conv.robot_logo_url || "",
      knowledgeBaseIds: Array.isArray(conv.knowledge_base_ids) ? [...conv.knowledge_base_ids] : [],
    };
  }

  function syncCurrentConversation() {
    const conv = conversations.value.find((item) => item.id === currentConversationId.value);
    if (!conv) return;
    conv.messages = [...messages.value];
    conv.knowledge_base_ids = [...selectedKnowledgeBaseIds.value];
    conv.robot_id = selectedRobot.value?.id;
    conv.robot_name = selectedRobot.value?.name;
    conv.robot_subtitle = selectedRobot.value?.subtitle;
    conv.robot_logo_text = selectedRobot.value?.logoText;
    conv.robot_logo_url = selectedRobot.value?.logoUrl;
    conv.updated_at = new Date().toISOString();
    saveConversations();
  }

  function startNewConversation(robot: ConsultPageConfig | ChatRobotSelection) {
    const nextRobot = "brand" in robot ? toChatRobot(robot) : robot;
    const now = new Date().toISOString();
    const conv: LocalConversation = {
      id: Date.now(),
      title: "新对话",
      robot_id: nextRobot.id,
      robot_name: nextRobot.name,
      robot_subtitle: nextRobot.subtitle,
      robot_logo_text: nextRobot.logoText,
      robot_logo_url: nextRobot.logoUrl,
      knowledge_base_ids: [...nextRobot.knowledgeBaseIds],
      messages: [],
      created_at: now,
      updated_at: now,
    };
    conversations.value.unshift(conv);
    currentConversationId.value = conv.id;
    selectedRobot.value = nextRobot;
    selectedKnowledgeBaseIds.value = [...nextRobot.knowledgeBaseIds];
    messages.value = [];
    streamingContent.value = "";
    streamingThinking.value = "";
    streamingMessageId.value = null;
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
    selectedRobot.value = conversationRobot(conv);
    selectedKnowledgeBaseIds.value = [...conv.knowledge_base_ids];
    messages.value = [...conv.messages];
    streamingContent.value = "";
    streamingThinking.value = "";
    streamingMessageId.value = null;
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
      selectedRobot.value = null;
      selectedKnowledgeBaseIds.value = [];
      streamingMessageId.value = null;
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
    if (!selectedRobot.value) {
      streamError.value = "请先选择机器人进行测试";
      return;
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
    const assistantMessageId = now + 1;
    messages.value.push({
      id: assistantMessageId,
      conversation_id: currentConversationId.value ?? 0,
      role: "assistant",
      content: "",
      thinking: null,
      tool_calls: null,
      created_at: new Date().toISOString(),
    });
    streamingContent.value = "";
    streamingThinking.value = "";
    streamingMessageId.value = assistantMessageId;
    toolCalls.value = [];
    isStreaming.value = true;

    let pendingContent = "";
    let contentFrame: number | null = null;

    const updateAssistantMessage = (patch: Partial<Message>) => {
      const index = messages.value.findIndex((message) => message.id === assistantMessageId);
      if (index < 0) return;
      messages.value[index] = { ...messages.value[index], ...patch };
    };
    const flushPendingContent = () => {
      contentFrame = null;
      if (!pendingContent) return;
      streamingContent.value += pendingContent;
      pendingContent = "";
      updateAssistantMessage({ content: streamingContent.value });
    };
    const scheduleContentFlush = () => {
      if (contentFrame !== null) return;
      contentFrame = window.requestAnimationFrame(flushPendingContent);
    };
    const cancelContentFlush = () => {
      if (contentFrame !== null) window.cancelAnimationFrame(contentFrame);
      contentFrame = null;
      pendingContent = "";
    };
    const removeAssistantMessage = () => {
      messages.value = messages.value.filter((message) => message.id !== assistantMessageId);
    };

    try {
      const cbs: chatApi.ChatStreamCallbacks = {
        onToken: (chunk: string) => {
          pendingContent += chunk;
          scheduleContentFlush();
        },
        onThinking: (event: chatApi.ThinkingEvent) => {
          streamingThinking.value += event.content;
        },
        onToolResult: (event: ToolCallEvent) => {
          toolCalls.value.push(event);
        },
        onDone: (fullText: string, fullThinking?: string) => {
          if (contentFrame !== null) window.cancelAnimationFrame(contentFrame);
          flushPendingContent();
          const finalContent = fullText || streamingContent.value;
          updateAssistantMessage({
            content: finalContent,
            thinking: fullThinking || null,
            tool_calls: toolCalls.value.length > 0 ? [...toolCalls.value] : null,
          });

          if (fullThinking) {
            messageThinkings.value.set(assistantMessageId, fullThinking);
          }
          if (toolCalls.value.length > 0) {
            messageToolCalls.value.set(assistantMessageId, [...toolCalls.value]);
          }

          streamingContent.value = "";
          streamingThinking.value = "";
          streamingMessageId.value = null;
          toolCalls.value = [];
          isStreaming.value = false;
          syncCurrentConversation();
        },
        onError: (err: Error) => {
          cancelContentFlush();
          removeAssistantMessage();
          isStreaming.value = false;
          streamingContent.value = "";
          streamingThinking.value = "";
          streamingMessageId.value = null;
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
        selectedRobot.value.id,
        selectedRobot.value.name,
      );
    } catch (err) {
      cancelContentFlush();
      removeAssistantMessage();
      isStreaming.value = false;
      streamingContent.value = "";
      streamingThinking.value = "";
      streamingMessageId.value = null;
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
    selectedRobot,
    streamingContent,
    streamingThinking,
    streamingMessageId,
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

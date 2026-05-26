import client from "@/api/client";
import { defineStore } from "pinia";
import { ref } from "vue";
import * as chatApi from "@/api/chat";
import type { Conversation, Message, ToolCallEvent } from "@/api/chat";

export const useChatStore = defineStore("chat", () => {
  const conversations = ref<Conversation[]>([]);
  const currentConversationId = ref<number | null>(null);
  const messages = ref<Message[]>([]);
  const streamingContent = ref("");
  const streamingThinking = ref("");
  const isStreaming = ref(false);
  const toolCalls = ref<ToolCallEvent[]>([]);

  // Persisted per-message data: thinking text and tool calls
  const messageThinkings = ref<Map<number, string>>(new Map());
  const messageToolCalls = ref<Map<number, ToolCallEvent[]>>(new Map());

  async function loadConversations() {
    const res = await chatApi.getConversations();
    conversations.value = res.conversations.sort(
      (a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime()
    );
  }

  async function selectConversation(id: number) {
    currentConversationId.value = id;
    const conv = await chatApi.getConversation(id);
    messages.value = (conv.messages || []).sort(
      (a, b) => new Date(a.created_at).getTime() - new Date(b.created_at).getTime()
    );

    // Restore persisted thinking and tool calls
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

  async function createNewConversation() {
    const conv = await chatApi.createConversation("New Chat");
    conversations.value.unshift(conv);
    currentConversationId.value = conv.id;
    messages.value = [];
  }

  async function removeConversation(id: number) {
    await chatApi.deleteConversation(id);
    conversations.value = conversations.value.filter((c) => c.id !== id);
    if (currentConversationId.value === id) {
      currentConversationId.value = null;
      messages.value = [];
    }
  }

  async function sendMessage(content: string, useRag: boolean) {
    let convId = currentConversationId.value;

    if (!convId) {
      const conv = await chatApi.createConversation("New Chat");
      conversations.value.unshift(conv);
      convId = conv.id;
      currentConversationId.value = convId;
    }

    const userMsg: Message = {
      id: Date.now(),
      conversation_id: convId,
      role: "user",
      content,
      created_at: new Date().toISOString(),
    };
    messages.value.push(userMsg);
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
            conversation_id: convId!,
            role: "assistant",
            content: fullText,
            created_at: new Date().toISOString(),
          };
          messages.value.push(assistantMsg);

          // Persist thinking and tool calls for this message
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

          if (
            conversations.value.find((c) => c.id === convId)?.title ===
            "New Chat"
          ) {
            const title =
              content.length > 50 ? content.slice(0, 50) + "..." : content;
            updateConversationTitle(convId!, title);
          }
        },
        onError: (err: Error) => {
          isStreaming.value = false;
          streamingContent.value = "";
          streamingThinking.value = "";
          console.error("Stream error:", err);
        },
      };

      if (useRag) {
        await chatApi.streamRag(content, convId, 5, cbs);
      } else {
        await chatApi.streamChat(content, convId, cbs);
      }
    } catch (err) {
      isStreaming.value = false;
      streamingContent.value = "";
      streamingThinking.value = "";
      console.error("Stream error:", err);
    }
  }

  async function updateConversationTitle(convId: number, title: string) {
    try {
      await client.patch(`/chat/conversations/${convId}`, { title });
      const conv = conversations.value.find((c) => c.id === convId);
      if (conv) conv.title = title;
    } catch {
      // silently ignore title update failures
    }
  }

  return {
    conversations,
    currentConversationId,
    messages,
    streamingContent,
    streamingThinking,
    toolCalls,
    isStreaming,
    messageThinkings,
    messageToolCalls,
    loadConversations,
    selectConversation,
    createNewConversation,
    removeConversation,
    sendMessage,
  };
});

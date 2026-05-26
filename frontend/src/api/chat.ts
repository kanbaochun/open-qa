import client from "./client";

export interface Conversation {
  id: number;
  title: string | null;
  created_at: string;
  updated_at: string;
  messages: Message[];
}

export interface Message {
  id: number;
  conversation_id: number;
  role: string;
  content: string;
  thinking?: string | null;
  tool_calls?: ToolCallEvent[] | null;
  created_at: string;
}

export interface ConversationListResponse {
  conversations: Conversation[];
  total: number;
}

export interface ToolCallEvent {
  name: string;
  args: Record<string, unknown>;
  content: string;
}

export interface ThinkingEvent {
  content: string;
}

export interface ChatStreamCallbacks {
  onToken: (chunk: string) => void;
  onThinking?: (event: ThinkingEvent) => void;
  onToolResult: (event: ToolCallEvent) => void;
  onDone: (fullText: string, fullThinking?: string) => void;
  onError: (err: Error) => void;
}

export async function createConversation(
  title: string
): Promise<Conversation> {
  const res = await client.post<Conversation>("/chat/conversations", { title });
  return res.data;
}

export async function getConversations(): Promise<ConversationListResponse> {
  const res = await client.get<ConversationListResponse>("/chat/conversations");
  return res.data;
}

export async function getConversation(id: number): Promise<Conversation> {
  const res = await client.get<Conversation>(`/chat/conversations/${id}`);
  return res.data;
}

export async function deleteConversation(id: number): Promise<void> {
  await client.delete(`/chat/conversations/${id}`);
}

export async function getMessages(id: number): Promise<Message[]> {
  const res = await client.get<Message[]>(
    `/chat/conversations/${id}/messages`
  );
  return res.data;
}

function parseSSEStream(
  reader: ReadableStreamDefaultReader<Uint8Array>,
  onToken: (chunk: string) => void,
  onToolResult: (event: ToolCallEvent) => void,
  onDone: (fullText: string, fullThinking?: string) => void,
  onError: (err: Error) => void,
  onThinking?: (event: ThinkingEvent) => void,
): Promise<void> {
  const decoder = new TextDecoder();
  let fullText = "";
  let fullThinking = "";
  let buffer = "";

  /** Process a single SSE event part. Returns true if the stream is done. */
  function processPart(part: string): boolean {
    if (!part.trim()) return false;

    let eventType = "";
    let eventData = "";

    for (const line of part.split("\n")) {
      if (line.startsWith("event: ")) {
        eventType = line.slice(7).trim();
      } else if (line.startsWith("data: ")) {
        eventData = line.slice(6);
      }
    }

    if (!eventType || !eventData) return false;

    try {
      const parsed = JSON.parse(eventData);

      switch (eventType) {
        case "token":
          fullText += parsed.content || "";
          onToken(parsed.content || "");
          return false;
        case "thinking":
          fullThinking += parsed.content || "";
          onThinking?.({ content: parsed.content || "" });
          return false;
        case "tool_result":
          onToolResult({
            name: parsed.name || "unknown",
            args: parsed.args || {},
            content: parsed.content || "",
          });
          return false;
        case "done":
          onDone(fullText || parsed.content || "", fullThinking || parsed.thinking || "");
          return true;
        case "error":
          onError(new Error(parsed.message || "Stream error"));
          return true;
      }
    } catch {
      // skip unparseable events
    }
    return false;
  }

  /** Process buffered data and flush any remaining events. */
  function drainBuffer(): boolean {
    if (!buffer.trim()) return false;
    buffer += "\n\n";
    const parts = buffer.split("\n\n");
    buffer = "";
    for (const part of parts) {
      if (processPart(part)) return true;
    }
    return false;
  }

  async function pump(): Promise<void> {
    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split("\n\n");
        buffer = parts.pop() || "";

        for (const part of parts) {
          if (processPart(part)) return;
        }
      }

      // Flush any remaining data in the buffer
      if (drainBuffer()) return;
      onDone(fullText, fullThinking);
    } catch (err) {
      drainBuffer();
      onError(err instanceof Error ? err : new Error(String(err)));
    }
  }

  return pump();
}

export async function streamChat(
  content: string,
  conversationId: number | null,
  cbs: ChatStreamCallbacks
): Promise<void> {
  const response = await fetch("/api/chat/stream", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: JSON.stringify({ content, conversation_id: conversationId }),
  });

  if (!response.ok) {
    cbs.onError(new Error(`HTTP ${response.status}`));
    return;
  }

  const reader = response.body!.getReader();
  return parseSSEStream(
    reader,
    cbs.onToken,
    cbs.onToolResult,
    cbs.onDone,
    cbs.onError,
    cbs.onThinking,
  );
}

export async function streamRag(
  question: string,
  conversationId: number | null,
  _topK: number,
  cbs: ChatStreamCallbacks
): Promise<void> {
  return streamChat(question, conversationId, cbs);
}
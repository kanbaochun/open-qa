export interface Message {
  id: number;
  conversation_id: number;
  role: string;
  content: string;
  thinking?: string | null;
  tool_calls?: ToolCallEvent[] | null;
  created_at: string;
}

export interface ToolCallEvent {
  name: string;
  args: Record<string, unknown>;
  content: string;
}

export interface ThinkingEvent {
  content: string;
}

export interface ChatHistoryMessage {
  role: "user" | "assistant";
  content: string;
}

export interface ChatStreamCallbacks {
  onToken: (chunk: string) => void;
  onThinking?: (event: ThinkingEvent) => void;
  onToolResult: (event: ToolCallEvent) => void;
  onDone: (fullText: string, fullThinking?: string) => void;
  onError: (err: Error) => void;
}

export interface ChatUserContext {
  userId?: string;
  userType?: "guest" | "formal";
  serviceId?: string;
  userMessageId?: string;
  assistantMessageId?: string;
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

      if (drainBuffer()) return;
      onDone(fullText, fullThinking);
    } catch (err) {
      drainBuffer();
      onError(err instanceof Error ? err : new Error(String(err)));
    }
  }

  return pump();
}

async function readErrorMessage(response: Response): Promise<string> {
  try {
    const data = await response.clone().json();
    if (typeof data?.detail === "string") return data.detail;
    if (typeof data?.message === "string") return data.message;
  } catch {
    // fall through to text body
  }

  try {
    const text = await response.text();
    if (text.trim()) return text;
  } catch {
    // fall through to status message
  }

  return `HTTP ${response.status}`;
}

export async function streamChat(
  content: string,
  knowledgeBaseIds: number[],
  history: ChatHistoryMessage[],
  topK: number,
  cbs: ChatStreamCallbacks
): Promise<void> {
  return streamChatRequest("/api/chat/stream", content, knowledgeBaseIds, history, topK, cbs, true);
}

export async function streamPublicChat(
  content: string,
  knowledgeBaseIds: number[],
  history: ChatHistoryMessage[],
  topK: number,
  cbs: ChatStreamCallbacks,
  userContext: ChatUserContext = {},
): Promise<void> {
  return streamChatRequest("/api/chat/public-stream", content, knowledgeBaseIds, history, topK, cbs, false, userContext);
}

async function streamChatRequest(
  endpoint: string,
  content: string,
  knowledgeBaseIds: number[],
  history: ChatHistoryMessage[],
  topK: number,
  cbs: ChatStreamCallbacks,
  withAuth: boolean,
  userContext: ChatUserContext = {},
): Promise<void> {
  const token = localStorage.getItem("token");
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    Accept: "text/event-stream",
  };
  if (withAuth && token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(endpoint, {
    method: "POST",
    headers,
    body: JSON.stringify({
      content,
      knowledge_base_ids: knowledgeBaseIds,
      history,
      top_k: topK,
      source: withAuth ? "admin" : "consult",
      user_id: userContext.userId,
      user_type: userContext.userType,
      service_id: userContext.serviceId,
      user_message_id: userContext.userMessageId,
      assistant_message_id: userContext.assistantMessageId,
    }),
  });

  if (!response.ok) {
    cbs.onError(new Error(await readErrorMessage(response)));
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

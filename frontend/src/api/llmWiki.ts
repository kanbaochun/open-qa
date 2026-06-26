import client from "./client";
import { apiUrl } from "@/config/api";

export type LlmWikiNodeType = "directory" | "file";

export interface LlmWikiNode {
  name: string;
  path: string;
  type: LlmWikiNodeType;
  size: number;
  modified_at: number;
  editable: boolean;
  children?: LlmWikiNode[] | null;
}

export interface LlmWikiFile {
  name: string;
  path: string;
  type: "file";
  size: number;
  modified_at: number;
  editable: boolean;
  content: string;
}

export interface LlmWikiIngestToolEvent {
  name: string;
  args: Record<string, unknown>;
  content: string;
}

export interface LlmWikiIngestCallbacks {
  onStatus?: (message: string) => void;
  onToken?: (chunk: string) => void;
  onThinking?: (chunk: string) => void;
  onToolResult?: (event: LlmWikiIngestToolEvent) => void;
  onDone?: (content: string) => void;
  onError?: (error: Error) => void;
}

export interface LlmWikiWorkflowPayload {
  action: "ingest" | "query" | "health" | "lint" | "build_graph" | "graph_report";
  path?: string;
  question?: string;
  save?: boolean;
  save_path?: string;
  json_output?: boolean;
  no_infer?: boolean;
  clean?: boolean;
}

export async function getTree(): Promise<LlmWikiNode[]> {
  const res = await client.get<LlmWikiNode[]>("/llm-wiki/tree");
  return res.data;
}

export async function getFile(path: string): Promise<LlmWikiFile> {
  const res = await client.get<LlmWikiFile>("/llm-wiki/files", { params: { path } });
  return res.data;
}

export async function saveFile(path: string, content: string): Promise<LlmWikiFile> {
  const res = await client.put<LlmWikiFile>("/llm-wiki/files", { path, content });
  return res.data;
}

export async function createFile(path: string, content = ""): Promise<LlmWikiFile> {
  const res = await client.post<LlmWikiFile>("/llm-wiki/files", { path, content });
  return res.data;
}

export async function createDirectory(path: string): Promise<LlmWikiNode> {
  const res = await client.post<LlmWikiNode>("/llm-wiki/directories", { path });
  return res.data;
}

export async function uploadFile(directory: string, file: File): Promise<LlmWikiNode> {
  const formData = new FormData();
  formData.append("directory", directory);
  formData.append("file", file);
  const res = await client.post<LlmWikiNode>("/llm-wiki/upload", formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return res.data;
}

export async function deletePath(path: string): Promise<void> {
  await client.delete("/llm-wiki/files", { params: { path } });
}

export async function ingestFile(path: string, callbacks: LlmWikiIngestCallbacks): Promise<void> {
  return runWorkflow({ action: "ingest", path }, callbacks);
}

export async function runWorkflow(payload: LlmWikiWorkflowPayload, callbacks: LlmWikiIngestCallbacks): Promise<void> {
  const token = localStorage.getItem("token");
  const response = await fetch(apiUrl("/llm-wiki/workflow"), {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok || !response.body) {
    callbacks.onError?.(new Error("解析请求失败"));
    return;
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  function processPart(part: string): boolean {
    if (!part.trim()) return false;
    let eventType = "message";
    const dataLines: string[] = [];

    for (const line of part.split("\n")) {
      if (line.startsWith("event: ")) {
        eventType = line.slice(7).trim();
      } else if (line.startsWith("data: ")) {
        dataLines.push(line.slice(6));
      }
    }

    const eventData = dataLines.join("\n");
    if (!eventData) return false;

    try {
      const parsed = JSON.parse(eventData);
      if (eventType === "status") callbacks.onStatus?.(parsed.message || "");
      if (eventType === "token") callbacks.onToken?.(parsed.content || "");
      if (eventType === "thinking") callbacks.onThinking?.(parsed.content || "");
      if (eventType === "tool_result") {
        callbacks.onToolResult?.({
          name: parsed.name || "unknown",
          args: parsed.args || {},
          content: parsed.content || "",
        });
      }
      if (eventType === "done") {
        callbacks.onDone?.(parsed.content || "");
        return true;
      }
      if (eventType === "error") {
        callbacks.onError?.(new Error(parsed.message || "解析失败"));
        return true;
      }
    } catch {
      // Ignore malformed chunks.
    }
    return false;
  }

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
  if (buffer.trim()) processPart(`${buffer}\n\n`);
}

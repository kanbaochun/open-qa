import client from "./client";
import { apiUrl } from "@/config/api";

// ── Types ──────────────────────────────────────────────

export interface KnowledgeBaseItem {
  id: number;
  name: string;
  description: string;
  collection_name: string;
  chunk_strategy: string;
  chunk_config: Record<string, any>;
  visibility_mode: "all" | "custom";
  visible_user_ids: number[];
  created_at: string;
  updated_at: string;
  document_count: number;
}

export interface DocumentItem {
  id: number;
  knowledge_base_id: number;
  filename: string;
  file_type: string;
  minio_object_name?: string | null;
  minio_url?: string | null;
  status: string;
  error_message?: string | null;
  chunk_count: number;
  chunk_strategy: string;
  chunk_config: Record<string, any>;
  has_parsed_markdown: boolean;
  parse_engine?: string | null;
  parse_model?: string | null;
  parse_version?: string | null;
  parsed_at?: string | null;
  created_at: string;
}

export interface DocumentListResponse {
  documents: DocumentItem[];
  total: number;
  page: number;
  page_size: number;
  status_counts: Record<string, number>;
}

export interface DocumentBatchParseResponse {
  documents: DocumentItem[];
  total: number;
  queued: number;
}

export interface DocumentDownloadLinkResponse {
  url: string;
  filename: string;
  public_url?: string | null;
  proxy_url?: string | null;
  expires_in?: number | null;
}

export interface DocumentMarkdownResult {
  document_id: number;
  filename: string;
  content: string;
  parse_engine?: string | null;
  parse_model?: string | null;
  parse_version?: string | null;
  parse_metadata: Record<string, unknown>;
  parsed_at?: string | null;
}

export interface EmbeddingModelConfig {
  protocol: string;
  base_url: string;
  model: string;
  api_key: string;
}

export interface MarkdownDocumentPayload {
  title: string;
  content: string;
}

export interface FaqKnowledgeItem {
  id: number;
  knowledge_base_id: number;
  title: string;
  answer: string;
  similar_questions: string[];
  created_at: string;
  updated_at: string;
}

export interface FaqKnowledgePayload {
  title: string;
  answer: string;
  similar_questions: string[];
}

export interface FaqKnowledgeListResponse {
  faqs: FaqKnowledgeItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface FaqKnowledgeImportResponse {
  total: number;
  imported: number;
  failed: number;
  errors: string[];
}

export interface ChunkItem {
  id: number;
  document_id: number;
  filename: string;
  chunk_index: number;
  total_chunks: number;
  summary: string;
  chunk_content: string;
  search_chunk: string;
  created_at: string;
}

export interface ChunkListResponse {
  chunks: ChunkItem[];
  total: number;
}

export interface KnowledgeGraphStatus {
  knowledge_base_id: number;
  entity_count: number;
  event_count: number;
  edge_count: number;
  latest_updated_at?: string | null;
  enabled: boolean;
  schema_ready?: boolean;
}

export interface KnowledgeGraphPreviewNode {
  id: string;
  raw_id: number;
  type: "entity" | "event";
  label: string;
  subtype?: string;
  summary?: string;
  document_id?: number;
  chunk_id?: number;
  count: number;
}

export interface KnowledgeGraphPreviewEdge {
  id: string;
  source: string;
  target: string;
  label: string;
}

export interface KnowledgeGraphPreview {
  nodes: KnowledgeGraphPreviewNode[];
  edges: KnowledgeGraphPreviewEdge[];
  status: KnowledgeGraphStatus;
}

export interface KnowledgeGraphEventRef {
  id: number;
  title: string;
  summary: string;
  document_id: number;
  chunk_id: number;
  file_name?: string;
  relation?: string;
}

export interface KnowledgeGraphEntityRef {
  id: number;
  name: string;
  type: string;
  description?: string;
  relation?: string;
}

export type KnowledgeGraphNodeDetail =
  | {
      schema_ready?: boolean;
      type: "entity";
      id: number;
      name: string;
      entity_type: string;
      description: string;
      event_count: number;
      events: KnowledgeGraphEventRef[];
    }
  | {
      schema_ready?: boolean;
      type: "event";
      id: number;
      title: string;
      summary: string;
      content: string;
      document_id: number;
      chunk_id: number;
      file_name?: string;
      entities: KnowledgeGraphEntityRef[];
    };

export interface KnowledgeGraphEntityHit {
  id: number;
  name: string;
  type: string;
}

export interface KnowledgeGraphEventHit {
  id: number;
  title: string;
  summary: string;
}

export interface KnowledgeGraphSearchResult {
  fileId: string;
  fileName: string;
  chunkId: string;
  sourceType: string;
  sourceUrl: string;
  confidence: string;
  knowledgeBaseId: string;
  chunk: string;
  score: number;
  event: KnowledgeGraphEventHit;
  entities: KnowledgeGraphEntityHit[];
}

export interface KnowledgeGraphSearchResponse {
  results: KnowledgeGraphSearchResult[];
  trace?: Record<string, any> | null;
}

export interface KnowledgeGraphBuildEvent {
  type: string;
  message?: string;
  processed?: number;
  total?: number;
  status?: KnowledgeGraphStatus;
}

// ── 知识库 CRUD ────────────────────────────────────────

export async function createKnowledgeBase(
  name: string,
  description: string = ""
): Promise<KnowledgeBaseItem> {
  const res = await client.post<KnowledgeBaseItem>("/knowledge/bases", {
    name,
    description,
  });
  return res.data;
}

export async function getKnowledgeBases(): Promise<KnowledgeBaseItem[]> {
  const res = await client.get<KnowledgeBaseItem[]>("/knowledge/bases");
  return res.data;
}

export async function getKnowledgeBase(
  id: number
): Promise<KnowledgeBaseItem> {
  const res = await client.get<KnowledgeBaseItem>(`/knowledge/bases/${id}`);
  return res.data;
}

export async function deleteKnowledgeBase(id: number): Promise<void> {
  await client.delete(`/knowledge/bases/${id}`);
}

export async function renameKnowledgeBase(
  id: number,
  name: string,
  description: string = ""
): Promise<KnowledgeBaseItem> {
  const res = await client.put<KnowledgeBaseItem>(`/knowledge/bases/${id}`, {
    name,
    description,
  });
  return res.data;
}

export async function updateKnowledgeBaseVisibility(
  id: number,
  visibilityMode: "all" | "custom",
  visibleUserIds: number[] = []
): Promise<KnowledgeBaseItem> {
  const res = await client.put<KnowledgeBaseItem>(`/knowledge/bases/${id}/visibility`, {
    visibility_mode: visibilityMode,
    visible_user_ids: visibleUserIds,
  });
  return res.data;
}

export async function getEmbeddingModelConfig(): Promise<EmbeddingModelConfig> {
  const res = await client.get<EmbeddingModelConfig>("/knowledge/embedding-model-config");
  return res.data;
}

export async function updateEmbeddingModelConfig(
  payload: EmbeddingModelConfig
): Promise<EmbeddingModelConfig> {
  const res = await client.put<EmbeddingModelConfig>(
    "/knowledge/embedding-model-config",
    payload
  );
  return res.data;
}

// ── 文档管理 ────────────────────────────────────────────

export async function uploadDocument(
  kbId: number,
  file: File
): Promise<DocumentItem> {
  const formData = new FormData();
  formData.append("file", file);
  const res = await client.post<DocumentItem>(
    `/knowledge/bases/${kbId}/documents`,
    formData,
    {
      headers: { "Content-Type": "multipart/form-data" },
    }
  );
  return res.data;
}

export async function createMarkdownDocument(
  kbId: number,
  payload: MarkdownDocumentPayload
): Promise<DocumentItem> {
  const res = await client.post<DocumentItem>(
    `/knowledge/bases/${kbId}/documents/markdown`,
    payload
  );
  return res.data;
}

export async function getKbDocuments(
  kbId: number,
  page = 1,
  pageSize = 10,
  keyword = "",
  signal?: AbortSignal
): Promise<DocumentListResponse> {
  const res = await client.get<DocumentListResponse>(
    `/knowledge/bases/${kbId}/documents`,
    { params: { page, page_size: pageSize, keyword }, signal }
  );
  return res.data;
}

// ── 常见问题知识 ────────────────────────────────────────

export async function getKbFaqs(
  kbId: number,
  page = 1,
  pageSize = 10,
  keyword = ""
): Promise<FaqKnowledgeListResponse> {
  const res = await client.get<FaqKnowledgeListResponse>(
    `/knowledge/bases/${kbId}/faqs`,
    { params: { page, page_size: pageSize, keyword } }
  );
  return res.data;
}

export async function createKbFaq(
  kbId: number,
  payload: FaqKnowledgePayload
): Promise<FaqKnowledgeItem> {
  const res = await client.post<FaqKnowledgeItem>(
    `/knowledge/bases/${kbId}/faqs`,
    payload
  );
  return res.data;
}

export async function updateKbFaq(
  kbId: number,
  faqId: number,
  payload: FaqKnowledgePayload
): Promise<FaqKnowledgeItem> {
  const res = await client.put<FaqKnowledgeItem>(
    `/knowledge/bases/${kbId}/faqs/${faqId}`,
    payload
  );
  return res.data;
}

export async function deleteKbFaq(
  kbId: number,
  faqId: number
): Promise<void> {
  await client.delete(`/knowledge/bases/${kbId}/faqs/${faqId}`);
}

export function getFaqImportTemplateUrl(kbId: number): string {
  return withToken(apiUrl(`/knowledge/bases/${kbId}/faqs/import-template`));
}

export async function importKbFaqs(
  kbId: number,
  file: File
): Promise<FaqKnowledgeImportResponse> {
  const formData = new FormData();
  formData.append("file", file);
  const res = await client.post<FaqKnowledgeImportResponse>(
    `/knowledge/bases/${kbId}/faqs/import`,
    formData,
    {
      headers: { "Content-Type": "multipart/form-data" },
    }
  );
  return res.data;
}

export async function deleteKbDocument(
  kbId: number,
  docId: number
): Promise<void> {
  await client.delete(`/knowledge/bases/${kbId}/documents/${docId}`);
}

export async function parseDocument(
  kbId: number,
  docId: number
): Promise<DocumentItem> {
  const res = await client.post<DocumentItem>(
    `/knowledge/bases/${kbId}/documents/${docId}/parse`
  );
  return res.data;
}

export async function parseDocumentsBatch(
  kbId: number,
  documentIds?: number[]
): Promise<DocumentBatchParseResponse> {
  const res = await client.post<DocumentBatchParseResponse>(
    `/knowledge/bases/${kbId}/documents/parse-batch`,
    { document_ids: documentIds && documentIds.length > 0 ? documentIds : null }
  );
  return res.data;
}

export async function getDocumentChunks(
  docId: number
): Promise<ChunkListResponse> {
  const res = await client.get<ChunkListResponse>(
    `/knowledge/documents/${docId}/chunks`
  );
  return res.data;
}

export async function getDocumentParsedMarkdown(
  docId: number
): Promise<DocumentMarkdownResult> {
  const res = await client.get<DocumentMarkdownResult>(
    `/knowledge/documents/${docId}/markdown`
  );
  return res.data;
}

export async function updateDocumentChunk(
  docId: number,
  chunkId: number,
  chunkContent: string
): Promise<ChunkItem> {
  const res = await client.put<ChunkItem>(
    `/knowledge/documents/${docId}/chunks/${chunkId}`,
    { chunk_content: chunkContent }
  );
  return res.data;
}

// ── 图谱检索 ────────────────────────────────────────────

export async function getKnowledgeGraphStatus(
  kbId: number
): Promise<KnowledgeGraphStatus> {
  const res = await client.get<KnowledgeGraphStatus>(
    `/knowledge/bases/${kbId}/graph/status`
  );
  return res.data;
}

export async function getKnowledgeGraphPreview(
  kbId: number,
  limit = 80
): Promise<KnowledgeGraphPreview> {
  const res = await client.get<KnowledgeGraphPreview>(
    `/knowledge/bases/${kbId}/graph/preview`,
    { params: { limit } }
  );
  return res.data;
}

export async function getKnowledgeGraphNodeDetail(
  kbId: number,
  nodeType: "entity" | "event",
  nodeId: number
): Promise<KnowledgeGraphNodeDetail> {
  const res = await client.get<KnowledgeGraphNodeDetail>(
    `/knowledge/bases/${kbId}/graph/nodes/${nodeType}/${nodeId}`
  );
  return res.data;
}

export async function searchKnowledgeGraph(
  kbId: number,
  payload: {
    query: string;
    top_k: number;
    max_hops: number;
    return_trace: boolean;
  }
): Promise<KnowledgeGraphSearchResponse> {
  const res = await client.post<KnowledgeGraphSearchResponse>(
    `/knowledge/bases/${kbId}/graph/search`,
    payload
  );
  return res.data;
}

export async function buildKnowledgeGraph(
  kbId: number,
  callbacks: {
    onEvent: (event: KnowledgeGraphBuildEvent) => void;
    onError: (error: Error) => void;
    onDone: () => void;
  }
): Promise<void> {
  const token = localStorage.getItem("token");
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(apiUrl(`/knowledge/bases/${kbId}/graph/build`), {
    method: "POST",
    headers,
  });
  if (!response.ok || !response.body) {
    callbacks.onError(new Error("图谱构建请求失败"));
    return;
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  function processPart(part: string) {
    if (!part.trim()) return;
    let eventType = "";
    const dataLines: string[] = [];
    for (const line of part.split("\n")) {
      if (line.startsWith("event: ")) {
        eventType = line.slice(7).trim();
      } else if (line.startsWith("data: ")) {
        dataLines.push(line.slice(6));
      }
    }
    const raw = dataLines.join("\n");
    if (!raw) return;
    try {
      const parsed = JSON.parse(raw) as KnowledgeGraphBuildEvent;
      parsed.type = parsed.type || eventType || "status";
      if (eventType === "error" || parsed.type === "error") {
        callbacks.onError(new Error(parsed.message || "图谱构建失败"));
        return;
      }
      callbacks.onEvent(parsed);
      if (eventType === "done" || parsed.type === "done") {
        callbacks.onDone();
      }
    } catch {
      // ignore malformed chunks
    }
  }

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop() || "";
    parts.forEach(processPart);
  }
  if (buffer.trim()) processPart(buffer);
}

// ── 下载 / 预览 ────────────────────────────────────────

export async function getDocumentDownloadLink(
  kbId: number,
  docId: number
): Promise<DocumentDownloadLinkResponse> {
  const res = await client.get<DocumentDownloadLinkResponse>(
    `/knowledge/bases/${kbId}/documents/${docId}/download`
  );
  return res.data;
}

export function getPreviewUrl(kbId: number, docId: number): string {
  return withToken(apiUrl(`/knowledge/bases/${kbId}/documents/${docId}/preview`));
}

export function getDocumentDownloadProxyUrl(kbId: number, docId: number): string {
  return withToken(apiUrl(`/knowledge/bases/${kbId}/documents/${docId}/download-proxy`));
}

export function getDocumentMarkdownDownloadUrl(docId: number): string {
  return withToken(apiUrl(`/knowledge/documents/${docId}/markdown/download`));
}

export function getDocumentPreviewUrl(kbId: number, doc: DocumentItem): string {
  return getPreviewUrl(kbId, doc.id);
}

export function getKnowledgeImagePreviewUrl(url: string): string {
  return withToken(apiUrl(`/knowledge/images/preview?url=${encodeURIComponent(url)}`));
}

function withToken(url: string): string {
  const token = localStorage.getItem("token");
  if (!token) return url;
  const separator = url.includes("?") ? "&" : "?";
  return `${url}${separator}token=${encodeURIComponent(token)}`;
}

// ── Health ──────────────────────────────────────────────

export async function getKnowledgeHealth(): Promise<{
  status: string;
  knowledge_base_count: number;
  document_count: number;
}> {
  const res = await client.get<{
    status: string;
    knowledge_base_count: number;
    document_count: number;
  }>("/knowledge/health");
  return res.data;
}

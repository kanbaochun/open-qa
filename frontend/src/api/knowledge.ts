import client from "./client";

// ── Types ──────────────────────────────────────────────

export interface KnowledgeBaseItem {
  id: number;
  name: string;
  description: string;
  collection_name: string;
  chunk_strategy: string;
  chunk_config: Record<string, any>;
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
  chunk_count: number;
  chunk_strategy: string;
  chunk_config: Record<string, any>;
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
  chunk_index: number;
  content: string;
  created_at: string;
}

export interface ChunkListResponse {
  chunks: ChunkItem[];
  total: number;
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
  name: string
): Promise<KnowledgeBaseItem> {
  const res = await client.put<KnowledgeBaseItem>(`/knowledge/bases/${id}`, {
    name,
  });
  return res.data;
}

export async function updateChunkConfig(
  id: number,
  chunk_strategy: string,
  chunk_config: Record<string, any>
): Promise<KnowledgeBaseItem> {
  const res = await client.put<KnowledgeBaseItem>(
    `/knowledge/bases/${id}/chunk-config`,
    { chunk_strategy, chunk_config }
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

export async function getKbDocuments(
  kbId: number,
  page = 1,
  pageSize = 10,
  keyword = ""
): Promise<DocumentListResponse> {
  const res = await client.get<DocumentListResponse>(
    `/knowledge/bases/${kbId}/documents`,
    { params: { page, page_size: pageSize, keyword } }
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
  return withToken(`/api/knowledge/bases/${kbId}/faqs/import-template`);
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

export async function updateDocumentChunkConfig(
  kbId: number,
  docId: number,
  chunk_strategy: string,
  chunk_config: Record<string, any>
): Promise<DocumentItem> {
  const res = await client.put<DocumentItem>(
    `/knowledge/bases/${kbId}/documents/${docId}/chunk-config`,
    { chunk_strategy, chunk_config }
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

// ── 下载 / 预览 ────────────────────────────────────────

export function getDownloadUrl(kbId: number, docId: number): string {
  return withToken(`/api/knowledge/bases/${kbId}/documents/${docId}/download`);
}

export function getPreviewUrl(kbId: number, docId: number): string {
  return withToken(`/api/knowledge/bases/${kbId}/documents/${docId}/preview`);
}

function isDirectTextPreview(doc: DocumentItem): boolean {
  const ext = `.${doc.file_type.replace(/^\./, "").toLowerCase()}`;
  return ext === ".md" || ext === ".markdown" || ext === ".txt";
}

export function getDocumentPreviewUrl(kbId: number, doc: DocumentItem): string {
  if (isDirectTextPreview(doc)) {
    return getPreviewUrl(kbId, doc.id);
  }
  return doc.minio_url || getPreviewUrl(kbId, doc.id);
}

export function getKnowledgeImagePreviewUrl(url: string): string {
  return withToken(`/api/knowledge/images/preview?url=${encodeURIComponent(url)}`);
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

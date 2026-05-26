import client from "./client";

export interface DocumentItem {
  id: number;
  filename: string;
  file_type: string;
  status: string;
  chunk_count: number;
  created_at: string;
}

export interface DocumentListResponse {
  documents: DocumentItem[];
  total: number;
}

export async function uploadDocument(file: File): Promise<DocumentItem> {
  const formData = new FormData();
  formData.append("file", file);
  const res = await client.post<DocumentItem>(
    "/knowledge/documents",
    formData,
    {
      headers: { "Content-Type": "multipart/form-data" },
    }
  );
  return res.data;
}

export async function getDocuments(): Promise<DocumentListResponse> {
  const res = await client.get<DocumentListResponse>("/knowledge/documents");
  return res.data;
}

export async function getDocument(id: number): Promise<DocumentItem> {
  const res = await client.get<DocumentItem>(`/knowledge/documents/${id}`);
  return res.data;
}

export async function deleteDocument(id: number): Promise<void> {
  await client.delete(`/knowledge/documents/${id}`);
}

export async function getKnowledgeHealth(): Promise<{
  status: string;
  document_count: number;
}> {
  const res = await client.get<{ status: string; document_count: number }>(
    "/knowledge/health"
  );
  return res.data;
}
import client from "./client";

export interface SensitiveWordSetItem {
  id: number;
  name: string;
  description: string;
  words: string;
  enabled: boolean;
  word_count: number;
  created_at: string;
  updated_at: string;
}

export interface SensitiveWordSetPayload {
  name: string;
  description: string;
  words: string;
  enabled: boolean;
}

export async function getSensitiveWordSets(): Promise<SensitiveWordSetItem[]> {
  const res = await client.get<SensitiveWordSetItem[]>("/sensitive-words");
  return res.data;
}

export async function createSensitiveWordSet(payload: SensitiveWordSetPayload): Promise<SensitiveWordSetItem> {
  const res = await client.post<SensitiveWordSetItem>("/sensitive-words", payload);
  return res.data;
}

export async function updateSensitiveWordSet(id: number, payload: SensitiveWordSetPayload): Promise<SensitiveWordSetItem> {
  const res = await client.put<SensitiveWordSetItem>(`/sensitive-words/${id}`, payload);
  return res.data;
}

export async function deleteSensitiveWordSet(id: number): Promise<void> {
  await client.delete(`/sensitive-words/${id}`);
}

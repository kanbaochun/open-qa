import client from "./client";

export interface SkillItem {
  id: number;
  name: string;
  description: string;
  content: string;
  enabled: boolean;
  created_at: string;
  updated_at: string;
}

export interface SkillPayload {
  name: string;
  description: string;
  content: string;
  enabled: boolean;
}

export async function getSkills(): Promise<SkillItem[]> {
  const res = await client.get<SkillItem[]>("/skills");
  return res.data;
}

export async function createSkill(payload: SkillPayload): Promise<SkillItem> {
  const res = await client.post<SkillItem>("/skills", payload);
  return res.data;
}

export async function updateSkill(id: number, payload: SkillPayload): Promise<SkillItem> {
  const res = await client.put<SkillItem>(`/skills/${id}`, payload);
  return res.data;
}

export async function deleteSkill(id: number): Promise<void> {
  await client.delete(`/skills/${id}`);
}

export async function uploadSkill(file: File): Promise<SkillItem> {
  const formData = new FormData();
  formData.append("file", file);
  const res = await client.post<SkillItem>("/skills/upload", formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return res.data;
}

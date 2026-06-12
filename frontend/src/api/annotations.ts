import client from "./client";

export type AnnotationStatus = "pending" | "correct" | "error" | "ignore" | "new";
export type AnnotationMode = "auto" | "manual";

export interface AnnotationItem {
  id: number;
  task_id: string;
  service_record_id: number;
  service_id: string;
  user_message_id: string;
  assistant_message_id: string;
  user_id: string;
  user_type: string;
  question: string;
  answer: string;
  mode: AnnotationMode;
  status: AnnotationStatus;
  correct_answer: string;
  recommended_answer: string;
  note: string;
  annotated_by: string;
  created_at: string;
  updated_at: string;
}

export interface AnnotationTaskItem {
  id: number;
  task_id: string;
  task_key: string;
  mode: AnnotationMode;
  name: string;
  status: string;
  total_count: number;
  created_at: string;
  updated_at: string;
}

export interface AnnotationListResponse {
  items: AnnotationItem[];
  total: number;
}

export interface AnnotationTaskListResponse {
  items: AnnotationTaskItem[];
  total: number;
}

export async function getAnnotationTasks(mode: AnnotationMode): Promise<AnnotationTaskListResponse> {
  const res = await client.get<AnnotationTaskListResponse>(`/annotations/tasks/${mode}`);
  return res.data;
}

export async function getAnnotations(params: {
  mode: AnnotationMode;
  task_id: string;
  status?: string;
  keyword?: string;
  limit?: number;
  offset?: number;
}): Promise<AnnotationListResponse> {
  const { mode, ...query } = params;
  const res = await client.get<AnnotationListResponse>(`/annotations/${mode}`, { params: query });
  return res.data;
}

export async function runAutoAnnotation(): Promise<{ processed: number; task_id: string }> {
  const res = await client.post<{ processed: number; task_id: string }>("/annotations/auto/run");
  return res.data;
}

export async function extractManualAnnotations(limit = 20): Promise<{ extracted: number; task_id: string }> {
  const res = await client.post<{ extracted: number; task_id: string }>("/annotations/manual/extract", null, {
    params: { limit },
  });
  return res.data;
}

export async function updateAnnotation(
  id: number,
  payload: {
    status: AnnotationStatus;
    correct_answer?: string;
    recommended_answer?: string;
    note?: string;
  },
): Promise<AnnotationItem> {
  const res = await client.put<AnnotationItem>(`/annotations/${id}`, payload);
  return res.data;
}

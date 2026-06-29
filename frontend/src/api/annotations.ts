import client from "./client";

export type AnnotationStatus = "pending" | "correct" | "error" | "ignore" | "new";
export type AnnotationMode = "auto" | "manual";
export type AutoAnnotationModelMode = "system" | "openai_compatible" | "anthropic";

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
  stats: AnnotationStats;
}

export interface AnnotationStats {
  total: number;
  correct: number;
  error: number;
  ignore: number;
  pending: number;
  new: number;
  accuracy: number;
}

export interface AnnotationTaskListResponse {
  items: AnnotationTaskItem[];
  total: number;
}

export interface AutoAnnotationSetting {
  id: number;
  enabled: boolean;
  running: boolean;
  schedule_time: string;
  limit: number;
  recent_hours: number;
  robot_id: string;
  user_type: string;
  model_mode: AutoAnnotationModelMode;
  model_name: string;
  api_base_url: string;
  api_key_set: boolean;
  prompt: string;
  last_run_at: string;
  last_task_id: string;
  last_result: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface AutoAnnotationSettingPayload {
  schedule_time: string;
  limit: number;
  recent_hours: number;
  robot_id: string;
  user_type: string;
  model_mode: AutoAnnotationModelMode;
  model_name: string;
  api_base_url: string;
  api_key?: string;
  prompt: string;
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

export async function downloadAnnotations(params: {
  mode: AnnotationMode;
  task_id: string;
  status?: string;
  keyword?: string;
}): Promise<Blob> {
  const { mode, ...query } = params;
  const res = await client.get(`/annotations/${mode}/export`, {
    params: query,
    responseType: "blob",
  });
  return res.data;
}

export async function runAutoAnnotation(): Promise<{ processed: number; task_id: string }> {
  const res = await client.post<{ processed: number; task_id: string }>("/annotations/auto/run");
  return res.data;
}

export async function getAutoAnnotationSetting(): Promise<AutoAnnotationSetting> {
  const res = await client.get<AutoAnnotationSetting>("/annotations/auto/setting");
  return res.data;
}

export async function updateAutoAnnotationSetting(
  payload: AutoAnnotationSettingPayload,
): Promise<AutoAnnotationSetting> {
  const res = await client.put<AutoAnnotationSetting>("/annotations/auto/setting", payload);
  return res.data;
}

export async function startAutoAnnotation(): Promise<AutoAnnotationSetting> {
  const res = await client.post<AutoAnnotationSetting>("/annotations/auto/start");
  return res.data;
}

export async function stopAutoAnnotation(): Promise<AutoAnnotationSetting> {
  const res = await client.post<AutoAnnotationSetting>("/annotations/auto/stop");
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

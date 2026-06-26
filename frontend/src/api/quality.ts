import client from "./client";
import { apiUrl } from "@/config/api";

export type QualityFeedbackType = "like" | "dislike";

export interface QualityFeedbackItem {
  id: number;
  robot_id: string;
  robot_name: string;
  service_id: string;
  assistant_message_id: string;
  feedback_type: QualityFeedbackType;
  user_id: string;
  user_type: string;
  question: string;
  answer: string;
  created_at: string;
  updated_at: string;
}

export interface QualityFeedbackListResponse {
  items: QualityFeedbackItem[];
  total: number;
}

export interface SubmitQualityFeedbackPayload {
  robot_id: string;
  robot_name: string;
  service_id: string;
  assistant_message_id: string;
  feedback_type: QualityFeedbackType;
  user_id?: string;
  user_type?: string;
  question?: string;
  answer?: string;
}

export async function submitQualityFeedback(payload: SubmitQualityFeedbackPayload): Promise<QualityFeedbackItem> {
  const res = await fetch(apiUrl("/quality/feedback"), {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(detail || "提交反馈失败");
  }
  return res.json();
}

export async function getQualityFeedbacks(params: {
  keyword?: string;
  feedback_type?: string;
  robot_id?: string;
  limit?: number;
  offset?: number;
} = {}): Promise<QualityFeedbackListResponse> {
  const res = await client.get<QualityFeedbackListResponse>("/quality/feedbacks", { params });
  return res.data;
}

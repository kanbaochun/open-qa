import client from "./client";

export interface AnalyticsRange {
  days: number;
  start_date: string;
  end_date: string;
  robot_id: string;
}

export interface AnalyticsSummary {
  total_consultations: number;
  today_consultations: number;
  avg_response_ms: number;
  max_response_ms: number;
  success_rate: number;
  feedback_count: number;
  like_count: number;
  dislike_count: number;
  dislike_rate: number;
}

export interface DailyConsultation {
  date: string;
  count: number;
  avg_response_ms: number;
  error_count: number;
}

export interface HotQuestion {
  question: string;
  count: number;
  avg_response_ms: number;
  last_asked_at: string | null;
}

export interface DislikedQuestion {
  question: string;
  robot_id: string;
  robot_name: string;
  count: number;
  last_feedback_at: string | null;
}

export interface RobotFeedback {
  robot_id: string;
  robot_name: string;
  total: number;
  like_count: number;
  dislike_count: number;
  dislike_rate: number;
}

export interface ResponseBucket {
  label: string;
  count: number;
}

export interface ConsultationAnalytics {
  range: AnalyticsRange;
  summary: AnalyticsSummary;
  daily: DailyConsultation[];
  hot_questions: HotQuestion[];
  response_buckets: ResponseBucket[];
  disliked_questions: DislikedQuestion[];
  robot_feedbacks: RobotFeedback[];
}

export interface ConsultationAnalyticsParams {
  days?: number;
  start_date?: string;
  end_date?: string;
  robot_id?: string;
}

export async function getConsultationAnalytics(params: ConsultationAnalyticsParams = {}): Promise<ConsultationAnalytics> {
  const res = await client.get<ConsultationAnalytics>("/analytics/consultations", {
    params,
  });
  return res.data;
}

import client from "./client";

export interface ServiceRecordItem {
  id: number;
  service_id: string;
  user_message_id: string;
  assistant_message_id: string;
  user_id: string;
  user_type: "guest" | "formal" | string;
  question: string;
  answer: string;
  created_at: string;
}

export interface ServiceRecordListResponse {
  items: ServiceRecordItem[];
  total: number;
}

export async function getServiceRecords(params: {
  keyword?: string;
  user_type?: string;
  limit?: number;
  offset?: number;
} = {}): Promise<ServiceRecordListResponse> {
  const res = await client.get<ServiceRecordListResponse>("/service-records", { params });
  return res.data;
}

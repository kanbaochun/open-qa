import axios, { type AxiosError, type InternalAxiosRequestConfig } from "axios";
import { ElMessage } from "element-plus";
import { API_BASE_URL } from "@/config/api";

type ApiErrorResponse = {
  detail?: unknown;
  message?: string;
};

function formatErrorDetail(detail: unknown): string | undefined {
  if (!detail) return undefined;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (typeof item === "string") return item;
        if (item && typeof item === "object" && "msg" in item) {
          return String((item as { msg: unknown }).msg);
        }
        return JSON.stringify(item);
      })
      .filter(Boolean)
      .join("; ");
  }
  if (typeof detail === "object") return JSON.stringify(detail);
  return String(detail);
}

const client = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
  headers: { "Content-Type": "application/json" },
});

client.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    const token = localStorage.getItem("token");
    if (token && config.headers) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

client.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiErrorResponse>) => {
    if (axios.isAxiosError(error)) {
      if (error.code === "ERR_CANCELED") {
        return Promise.reject(error);
      }
      const status = error.response?.status;
      const isPublicRoute = window.location.pathname === "/login" || window.location.pathname.startsWith("/consult");
      if (status === 401) {
        localStorage.removeItem("token");
        localStorage.removeItem("openqa.auth.user");
        if (!isPublicRoute) {
          ElMessage.error("登录已失效，请重新登录");
          window.location.href = "/login";
        }
      } else if (error.code === "ECONNABORTED") {
        ElMessage.error("请求超时，后台可能繁忙，请稍后刷新查看状态");
      } else if (!error.response) {
        ElMessage.error("Network error, please check your connection");
      } else {
        const msg =
          formatErrorDetail(error.response.data?.detail) ||
          error.response.data?.message ||
          "Request failed";
        ElMessage.error(msg);
      }
    }
    return Promise.reject(error);
  }
);

export default client;

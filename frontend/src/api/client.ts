import axios, { type AxiosError, type InternalAxiosRequestConfig } from "axios";
import { ElMessage } from "element-plus";

const client = axios.create({
  baseURL: "/api",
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
  (error: AxiosError<{ message?: string }>) => {
    if (axios.isAxiosError(error)) {
      const status = error.response?.status;
      if (status === 401) {
        localStorage.removeItem("token");
        ElMessage.error("Authentication expired, please log in again");
      } else if (!error.response) {
        ElMessage.error("Network error, please check your connection");
      } else {
        const msg = error.response.data?.message || "Request failed";
        ElMessage.error(msg);
      }
    }
    return Promise.reject(error);
  }
);

export default client;
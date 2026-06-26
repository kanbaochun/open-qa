const rawApiBaseUrl = import.meta.env.VITE_API_BASE_URL || "/api";

export const API_BASE_URL = normalizeBaseUrl(rawApiBaseUrl);

function normalizeBaseUrl(url: string): string {
  const trimmed = url.trim() || "/api";
  return trimmed.length > 1 ? trimmed.replace(/\/+$/, "") : trimmed;
}

export function apiUrl(path: string): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${API_BASE_URL}${normalizedPath}`;
}

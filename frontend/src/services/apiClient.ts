import axios, { AxiosError } from "axios";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 10000,
  headers: {
    "Content-Type": "application/json",
  },
});

interface BackendErrorPayload {
  error?: string;
  detail?: unknown;
  message?: string;
}

export function extractApiErrorMessage(err: unknown): string {
  if (axios.isAxiosError(err)) {
    const axiosErr = err as AxiosError<BackendErrorPayload>;
    const payload = axiosErr.response?.data;
    if (payload) {
      if (typeof payload.detail === "string" && payload.detail.trim()) {
        return payload.detail;
      }
      if (Array.isArray(payload.detail) && payload.detail.length > 0) {
        const first = payload.detail[0] as { msg?: string };
        if (first?.msg) return first.msg;
      }
      if (payload.error) return payload.error;
      if (payload.message) return payload.message;
    }
    if (axiosErr.code === "ECONNABORTED") {
      return "Hết thời gian kết nối đến máy chủ.";
    }
    if (!axiosErr.response) {
      return "Không thể kết nối đến Backend API. Vui lòng kiểm tra server.";
    }
    return `Lỗi HTTP ${axiosErr.response.status}`;
  }
  if (err instanceof Error) {
    return err.message;
  }
  return "Đã xảy ra lỗi không xác định.";
}

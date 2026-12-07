import { apiClient } from "./apiClient";
import type {
  AlertItem,
  ApiResponse,
  DeviceEventItem,
  PaginatedResponse,
} from "../types/api";

export interface EventHistoryParams {
  device_code?: string;
  event_type?: string;
  from_date?: string;
  to_date?: string;
  page?: number;
  page_size?: number;
}

export interface AlertHistoryParams {
  device_code?: string;
  alert_type?: string;
  severity?: string;
  from_date?: string;
  to_date?: string;
  page?: number;
  page_size?: number;
}

export const historyService = {
  async getEvents(
    params: EventHistoryParams
  ): Promise<PaginatedResponse<DeviceEventItem>> {
    const res = await apiClient.get<ApiResponse<PaginatedResponse<DeviceEventItem>>>(
      "/history/events",
      { params }
    );
    return res.data.data;
  },

  async getAlerts(
    params: AlertHistoryParams
  ): Promise<PaginatedResponse<AlertItem>> {
    const res = await apiClient.get<ApiResponse<PaginatedResponse<AlertItem>>>(
      "/history/alerts",
      { params }
    );
    return res.data.data;
  },
};

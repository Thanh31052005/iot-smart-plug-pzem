import { apiClient } from "./apiClient";
import type {
  ApiResponse,
  ScheduleItem,
  SchedulePayload,
} from "../types/api";

export const schedulesService = {
  async list(deviceCode = "SMART_PLUG_001"): Promise<ScheduleItem[]> {
    const res = await apiClient.get<ApiResponse<ScheduleItem[]>>("/schedules", {
      params: { device_code: deviceCode },
    });
    return res.data.data;
  },

  async create(payload: SchedulePayload): Promise<ScheduleItem> {
    const res = await apiClient.post<ApiResponse<ScheduleItem>>("/schedules", payload);
    return res.data.data;
  },

  async update(id: number, payload: SchedulePayload): Promise<ScheduleItem> {
    const res = await apiClient.put<ApiResponse<ScheduleItem>>(
      `/schedules/${id}`,
      payload
    );
    return res.data.data;
  },

  async remove(id: number): Promise<void> {
    await apiClient.delete(`/schedules/${id}`);
  },

  async toggle(id: number): Promise<ScheduleItem> {
    const res = await apiClient.patch<ApiResponse<ScheduleItem>>(
      `/schedules/${id}/toggle`
    );
    return res.data.data;
  },
};

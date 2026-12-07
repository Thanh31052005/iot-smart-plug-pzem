import { apiClient } from "./apiClient";
import type {
  ApiResponse,
  DeviceSettings,
  DeviceSettingsUpdate,
} from "../types/api";

export const settingsService = {
  async get(deviceCode = "SMART_PLUG_001"): Promise<DeviceSettings> {
    const res = await apiClient.get<ApiResponse<DeviceSettings>>("/settings", {
      params: { device_code: deviceCode },
    });
    return res.data.data;
  },

  async update(payload: DeviceSettingsUpdate): Promise<DeviceSettings> {
    const res = await apiClient.put<ApiResponse<DeviceSettings>>("/settings", payload);
    return res.data.data;
  },
};

import { apiClient } from "./apiClient";
import type { ApiResponse, DashboardOverview } from "../types/api";

export const dashboardService = {
  async getOverview(deviceCode = "SMART_PLUG_001"): Promise<DashboardOverview> {
    const res = await apiClient.get<ApiResponse<DashboardOverview>>(
      "/dashboard/overview",
      { params: { device_code: deviceCode } }
    );
    return res.data.data;
  },
};

import { apiClient } from "./apiClient";
import type {
  ApiResponse,
  EnergyReport,
  PowerChartResponse,
} from "../types/api";

export const reportsService = {
  async getDaily(date?: string, deviceCode = "SMART_PLUG_001"): Promise<EnergyReport> {
    const res = await apiClient.get<ApiResponse<EnergyReport>>("/reports/daily", {
      params: { date: date || undefined, device_code: deviceCode },
    });
    return res.data.data;
  },

  async getYesterday(deviceCode = "SMART_PLUG_001"): Promise<EnergyReport> {
    const res = await apiClient.get<ApiResponse<EnergyReport>>("/reports/yesterday", {
      params: { device_code: deviceCode },
    });
    return res.data.data;
  },

  async getMonthly(
    year: number,
    month: number,
    deviceCode = "SMART_PLUG_001"
  ): Promise<EnergyReport> {
    const res = await apiClient.get<ApiResponse<EnergyReport>>("/reports/monthly", {
      params: { year, month, device_code: deviceCode },
    });
    return res.data.data;
  },

  async getQuarterly(
    year: number,
    quarter: number,
    deviceCode = "SMART_PLUG_001"
  ): Promise<EnergyReport> {
    const res = await apiClient.get<ApiResponse<EnergyReport>>("/reports/quarterly", {
      params: { year, quarter, device_code: deviceCode },
    });
    return res.data.data;
  },

  async getYearly(year: number, deviceCode = "SMART_PLUG_001"): Promise<EnergyReport> {
    const res = await apiClient.get<ApiResponse<EnergyReport>>("/reports/yearly", {
      params: { year, device_code: deviceCode },
    });
    return res.data.data;
  },

  async getCustom(
    fromDate: string,
    toDate: string,
    deviceCode = "SMART_PLUG_001"
  ): Promise<EnergyReport> {
    const res = await apiClient.get<ApiResponse<EnergyReport>>("/reports/custom", {
      params: { from_date: fromDate, to_date: toDate, device_code: deviceCode },
    });
    return res.data.data;
  },

  async getPowerChart(
    fromDate?: string,
    toDate?: string,
    deviceCode = "SMART_PLUG_001"
  ): Promise<PowerChartResponse> {
    const res = await apiClient.get<ApiResponse<PowerChartResponse>>("/reports/power", {
      params: {
        from_date: fromDate || undefined,
        to_date: toDate || undefined,
        device_code: deviceCode,
      },
    });
    return res.data.data;
  },
};

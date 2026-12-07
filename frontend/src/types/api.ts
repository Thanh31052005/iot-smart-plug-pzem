export interface ApiResponse<T> {
  success: boolean;
  message: string;
  data: T;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface DashboardOverview {
  device_id: number;
  device_code: string;
  device_name: string;
  relay_status: boolean;
  wifi_status: boolean;
  pzem_status: boolean;
  current_voltage: string | null;
  current_current: string | null;
  current_power: string | null;
  last_reading_at: string | null;
  today_date: string;
  today_energy: string;
  today_cost: string;
  today_max_power: string;
  today_usage_seconds: number;
  today_activation_count: number;
}

export interface ReportBreakdownItem {
  label: string;
  period_date: string | null;
  year: number | null;
  month: number | null;
  total_energy: string;
  total_cost: string;
  max_power: string;
  usage_seconds: number;
  activation_count: number;
}

export interface EnergyReport {
  device_id: number;
  device_code: string;
  period_type: string;
  from_date: string;
  to_date: string;
  electricity_price: string;
  total_energy: string;
  total_cost: string;
  max_power: string;
  usage_seconds: number;
  activation_count: number;
  breakdown: ReportBreakdownItem[];
}

export interface PowerPointItem {
  recorded_at: string;
  voltage: string;
  current: string;
  power: string;
  energy: string;
}

export interface PowerChartResponse {
  device_id: number;
  device_code: string;
  from_date: string;
  to_date: string;
  max_power: string;
  avg_power: string;
  points: PowerPointItem[];
}

export type DeviceEventType =
  | "RELAY_ON"
  | "RELAY_OFF"
  | "WIFI_CONNECTED"
  | "WIFI_DISCONNECTED"
  | "PZEM_ERROR"
  | "PZEM_RECOVERED"
  | "SESSION_STARTED"
  | "SESSION_ENDED"
  | "OUTSIDE_SCHEDULE";

export interface DeviceEventItem {
  id: number;
  device_id: number;
  device_code: string;
  event_id: string | null;
  event_type: DeviceEventType | string;
  description: string | null;
  metadata: Record<string, unknown> | null;
  occurred_at: string;
  duplicate: boolean;
}

export type AlertType =
  | "OUTSIDE_SCHEDULE"
  | "POWER_EXCEEDED"
  | "DAILY_BUDGET_EXCEEDED"
  | "PZEM_ERROR"
  | "PZEM_RECOVERED"
  | "WIFI_CONNECTED"
  | "WIFI_DISCONNECTED";

export type AlertSeverity = "INFO" | "WARNING" | "CRITICAL";

export interface AlertItem {
  id: number;
  device_id: number;
  device_code: string;
  event_id: string | null;
  alert_type: AlertType | string;
  severity: AlertSeverity | string;
  message: string;
  value: string | null;
  threshold: string | null;
  occurred_at: string;
  acknowledged: boolean;
  duplicate: boolean;
}

export interface DeviceSettings {
  id: number;
  device_id: number;
  device_code: string;
  max_power: string;
  daily_budget: string;
  electricity_price: string;
  continuous_alert_minutes: number;
  updated_at: string;
}

export interface DeviceSettingsUpdate {
  device_code?: string;
  max_power: number;
  daily_budget: number;
  electricity_price: number;
  continuous_alert_minutes: number;
}

export type DayOfWeek = "MON" | "TUE" | "WED" | "THU" | "FRI" | "SAT" | "SUN";

export interface ScheduleItem {
  id: number;
  device_id: number;
  device_code: string;
  schedule_name: string;
  start_time: string;
  end_time: string;
  days_of_week: DayOfWeek[];
  is_enabled: boolean;
  is_overnight: boolean;
  created_at: string;
  updated_at: string;
}

export interface SchedulePayload {
  device_id: number;
  schedule_name: string;
  start_time: string;
  end_time: string;
  days_of_week: DayOfWeek[];
  is_enabled: boolean;
}

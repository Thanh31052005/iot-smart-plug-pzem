import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  Clock,
  Cpu,
  Flame,
  Gauge,
  Power,
  RefreshCw,
  Wallet,
  Wifi,
  Zap,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { EmptyState, ErrorState, LoadingState } from "../components/StatusStates";
import { extractApiErrorMessage } from "../services/apiClient";
import { dashboardService } from "../services/dashboardService";
import { reportsService } from "../services/reportsService";
import type { DashboardOverview, PowerChartResponse } from "../types/api";
import {
  formatDuration,
  formatNumber,
  formatUtcToLocal,
  formatVnd,
  getVnTodayIso,
} from "../utils/format";

export function OverviewPage() {
  const [overview, setOverview] = useState<DashboardOverview | null>(null);
  const [powerChart, setPowerChart] = useState<PowerChartResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const today = getVnTodayIso();
      const [ov, pw] = await Promise.all([
        dashboardService.getOverview(),
        reportsService.getPowerChart(today, today),
      ]);
      setOverview(ov);
      setPowerChart(pw);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  if (loading) return <LoadingState text="Đang tải dữ liệu tổng quan..." />;
  if (error) return <ErrorState message={error} onRetry={() => void loadData()} />;
  if (!overview) return <EmptyState />;

  const chartData =
    powerChart?.points.map((pt) => ({
      time: formatUtcToLocal(pt.recorded_at).split(",")[0] ?? pt.recorded_at,
      power: Number(pt.power),
      voltage: Number(pt.voltage),
    })) ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-900">Tổng quan thiết bị</h2>
          <p className="text-xs text-slate-500">
            {overview.device_name} ({overview.device_code}) • Cập nhật đo cuối:{" "}
            {formatUtcToLocal(overview.last_reading_at)}
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadData()}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Làm mới
        </button>
      </div>

      {/* Hardware Status Badges */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <StatusCard
          label="Trạng thái Relay"
          active={overview.relay_status}
          activeText="ĐANG BẬT"
          inactiveText="ĐANG TẮT"
          icon={<Power className="h-5 w-5" />}
        />
        <StatusCard
          label="Kết nối Wi-Fi"
          active={overview.wifi_status}
          activeText="ĐÃ KẾT NỐI"
          inactiveText="MẤT KẾT NỐI"
          icon={<Wifi className="h-5 w-5" />}
        />
        <StatusCard
          label="Cảm biến PZEM"
          active={overview.pzem_status}
          activeText="HOẠT ĐỘNG"
          inactiveText="LỖI / OFFLINE"
          icon={<Cpu className="h-5 w-5" />}
        />
      </div>

      {/* Realtime Electrical Readings */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <MetricCard
          title="Điện áp hiện tại"
          value={
            overview.current_voltage !== null
              ? `${formatNumber(overview.current_voltage, 1)} V`
              : "Chưa có dữ liệu"
          }
          icon={<Zap className="h-5 w-5 text-amber-500" />}
        />
        <MetricCard
          title="Dòng điện hiện tại"
          value={
            overview.current_current !== null
              ? `${formatNumber(overview.current_current, 3)} A`
              : "Chưa có dữ liệu"
          }
          icon={<Activity className="h-5 w-5 text-sky-500" />}
        />
        <MetricCard
          title="Công suất hiện tại"
          value={
            overview.current_power !== null
              ? `${formatNumber(overview.current_power, 2)} W`
              : "Chưa có dữ liệu"
          }
          icon={<Gauge className="h-5 w-5 text-blue-600" />}
        />
      </div>

      {/* Today's Summary */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <MetricCard
          title="Điện năng hôm nay"
          value={`${formatNumber(overview.today_energy, 4)} kWh`}
          icon={<Zap className="h-5 w-5 text-emerald-600" />}
        />
        <MetricCard
          title="Tiền điện ước tính"
          value={formatVnd(overview.today_cost)}
          icon={<Wallet className="h-5 w-5 text-indigo-600" />}
        />
        <MetricCard
          title="Công suất lớn nhất"
          value={`${formatNumber(overview.today_max_power, 2)} W`}
          icon={<Flame className="h-5 w-5 text-rose-500" />}
        />
        <MetricCard
          title="Thời gian sử dụng"
          value={formatDuration(overview.today_usage_seconds)}
          icon={<Clock className="h-5 w-5 text-teal-600" />}
        />
        <MetricCard
          title="Số lần bật hôm nay"
          value={`${overview.today_activation_count} lần`}
          icon={<Power className="h-5 w-5 text-violet-600" />}
        />
      </div>

      {/* Power Chart */}
      <div className="rounded-xl border border-slate-200 bg-white p-5">
        <div className="mb-4 flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-800">
            Biểu đồ công suất tiêu thụ hôm nay (W)
          </h3>
          <span className="text-xs text-slate-500">{overview.today_date}</span>
        </div>
        {chartData.length === 0 ? (
          <EmptyState
            title="Chưa có dữ liệu biểu đồ hôm nay"
            description="Khi thiết bị gửi dữ liệu PZEM, biểu đồ công suất sẽ tự động hiển thị tại đây."
          />
        ) : (
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData}>
                <defs>
                  <linearGradient id="powerGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#2563eb" stopOpacity={0.25} />
                    <stop offset="95%" stopColor="#2563eb" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="time" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} unit=" W" />
                <Tooltip />
                <Area
                  type="monotone"
                  dataKey="power"
                  name="Công suất (W)"
                  stroke="#2563eb"
                  fill="url(#powerGrad)"
                  strokeWidth={2}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>
    </div>
  );
}

function StatusCard({
  label,
  active,
  activeText,
  inactiveText,
  icon,
}: {
  label: string;
  active: boolean;
  activeText: string;
  inactiveText: string;
  icon: React.ReactNode;
}) {
  return (
    <div className="flex items-center justify-between rounded-xl border border-slate-200 bg-white p-4">
      <div>
        <p className="text-xs font-medium text-slate-500">{label}</p>
        <span
          className={`mt-1.5 inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${
            active
              ? "bg-emerald-100 text-emerald-700"
              : "bg-slate-100 text-slate-600"
          }`}
        >
          {active ? activeText : inactiveText}
        </span>
      </div>
      <div
        className={`rounded-lg p-2.5 ${
          active ? "bg-emerald-50 text-emerald-600" : "bg-slate-100 text-slate-400"
        }`}
      >
        {icon}
      </div>
    </div>
  );
}

function MetricCard({
  title,
  value,
  icon,
}: {
  title: string;
  value: string;
  icon: React.ReactNode;
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <div className="flex items-center justify-between">
        <p className="text-xs font-medium text-slate-500">{title}</p>
        {icon}
      </div>
      <p className="mt-2 text-lg font-bold text-slate-900">{value}</p>
    </div>
  );
}

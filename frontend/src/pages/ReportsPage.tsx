import { useCallback, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { EmptyState, ErrorState, LoadingState } from "../components/StatusStates";
import { extractApiErrorMessage } from "../services/apiClient";
import { reportsService } from "../services/reportsService";
import type { EnergyReport } from "../types/api";
import {
  formatDuration,
  formatNumber,
  formatVnd,
  getVnTodayIso,
} from "../utils/format";

type ReportMode = "daily" | "yesterday" | "monthly" | "quarterly" | "yearly" | "custom";

export function ReportsPage() {
  const todayIso = getVnTodayIso();
  const [nowYear, nowMonth] = todayIso.split("-").map(Number);

  const [mode, setMode] = useState<ReportMode>("daily");
  const [date, setDate] = useState(todayIso);
  const [year, setYear] = useState(nowYear);
  const [month, setMonth] = useState(nowMonth);
  const [quarter, setQuarter] = useState(Math.ceil(nowMonth / 3));
  const [fromDate, setFromDate] = useState(todayIso);
  const [toDate, setToDate] = useState(todayIso);

  const [report, setReport] = useState<EnergyReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchReport = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      let res: EnergyReport;
      switch (mode) {
        case "daily":
          res = await reportsService.getDaily(date);
          break;
        case "yesterday":
          res = await reportsService.getYesterday();
          break;
        case "monthly":
          res = await reportsService.getMonthly(year, month);
          break;
        case "quarterly":
          res = await reportsService.getQuarterly(year, quarter);
          break;
        case "yearly":
          res = await reportsService.getYearly(year);
          break;
        case "custom":
          res = await reportsService.getCustom(fromDate, toDate);
          break;
      }
      setReport(res);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [mode, date, year, month, quarter, fromDate, toDate]);

  useEffect(() => {
    void fetchReport();
  }, [fetchReport]);

  const chartData =
    report?.breakdown.map((item) => ({
      label: item.label,
      energy: Number(item.total_energy),
      cost: Number(item.total_cost),
    })) ?? [];

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-slate-900">Báo cáo điện năng</h2>
        <p className="text-xs text-slate-500">
          Thống kê điện năng tiêu thụ, chi phí ước tính và công suất theo kỳ
        </p>
      </div>

      {/* Mode Tabs & Filters */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 space-y-4">
        <div className="flex flex-wrap gap-2">
          {(
            [
              ["daily", "Theo ngày"],
              ["yesterday", "Hôm qua"],
              ["monthly", "Theo tháng"],
              ["quarterly", "Theo quý"],
              ["yearly", "Theo năm"],
              ["custom", "Tùy chọn"],
            ] as [ReportMode, string][]
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setMode(key)}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
                mode === key
                  ? "bg-blue-600 text-white"
                  : "bg-slate-100 text-slate-700 hover:bg-slate-200"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-end gap-3">
          {mode === "daily" && (
            <div>
              <label className="block text-xs font-medium text-slate-600">Ngày</label>
              <input
                type="date"
                value={date}
                onChange={(e) => setDate(e.target.value)}
                className="mt-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
              />
            </div>
          )}
          {(mode === "monthly" || mode === "quarterly" || mode === "yearly") && (
            <div>
              <label className="block text-xs font-medium text-slate-600">Năm</label>
              <input
                type="number"
                min={2000}
                max={2100}
                value={year}
                onChange={(e) => setYear(Number(e.target.value))}
                className="mt-1 w-28 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
              />
            </div>
          )}
          {mode === "monthly" && (
            <div>
              <label className="block text-xs font-medium text-slate-600">Tháng</label>
              <select
                value={month}
                onChange={(e) => setMonth(Number(e.target.value))}
                className="mt-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
              >
                {Array.from({ length: 12 }, (_, i) => i + 1).map((m) => (
                  <option key={m} value={m}>
                    Tháng {m}
                  </option>
                ))}
              </select>
            </div>
          )}
          {mode === "quarterly" && (
            <div>
              <label className="block text-xs font-medium text-slate-600">Quý</label>
              <select
                value={quarter}
                onChange={(e) => setQuarter(Number(e.target.value))}
                className="mt-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
              >
                {[1, 2, 3, 4].map((q) => (
                  <option key={q} value={q}>
                    Quý {q}
                  </option>
                ))}
              </select>
            </div>
          )}
          {mode === "custom" && (
            <>
              <div>
                <label className="block text-xs font-medium text-slate-600">Từ ngày</label>
                <input
                  type="date"
                  value={fromDate}
                  onChange={(e) => setFromDate(e.target.value)}
                  className="mt-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600">Đến ngày</label>
                <input
                  type="date"
                  value={toDate}
                  onChange={(e) => setToDate(e.target.value)}
                  className="mt-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
            </>
          )}
        </div>
      </div>

      {loading && <LoadingState text="Đang tổng hợp báo cáo..." />}
      {!loading && error && <ErrorState message={error} onRetry={() => void fetchReport()} />}
      {!loading && !error && !report && <EmptyState />}

      {!loading && !error && report && (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <SummaryBox label="Tổng điện năng" value={`${formatNumber(report.total_energy, 4)} kWh`} />
            <SummaryBox label="Tổng tiền điện" value={formatVnd(report.total_cost)} />
            <SummaryBox label="Công suất lớn nhất" value={`${formatNumber(report.max_power, 2)} W`} />
            <SummaryBox label="Thời gian sử dụng" value={formatDuration(report.usage_seconds)} />
            <SummaryBox label="Số lần bật" value={`${report.activation_count} lần`} />
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-800">
                Biểu đồ điện năng tiêu thụ (kWh)
              </h3>
              <span className="text-xs text-slate-500">
                {report.from_date} → {report.to_date}
              </span>
            </div>
            {chartData.length === 0 ? (
              <EmptyState />
            ) : (
              <div className="h-80 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} unit=" kWh" />
                    <Tooltip />
                    <Bar
                      dataKey="energy"
                      name="Điện năng (kWh)"
                      fill="#2563eb"
                      radius={[4, 4, 0, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}

function SummaryBox({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <p className="text-xs font-medium text-slate-500">{label}</p>
      <p className="mt-1.5 text-lg font-bold text-slate-900">{value}</p>
    </div>
  );
}

import { useCallback, useEffect, useState } from "react";

import { EmptyState, ErrorState, LoadingState } from "../components/StatusStates";
import { extractApiErrorMessage } from "../services/apiClient";
import { historyService } from "../services/historyService";
import type { AlertItem, PaginatedResponse } from "../types/api";
import { formatNumber, formatUtcToLocal, getVnTodayIso } from "../utils/format";
import { PaginationBar } from "./DeviceHistoryPage";

const ALERT_TYPES = [
  "",
  "OUTSIDE_SCHEDULE",
  "POWER_EXCEEDED",
  "DAILY_BUDGET_EXCEEDED",
  "PZEM_ERROR",
  "PZEM_RECOVERED",
  "WIFI_CONNECTED",
  "WIFI_DISCONNECTED",
];

const SEVERITIES = ["", "INFO", "WARNING", "CRITICAL"];

export function AlertHistoryPage() {
  const todayIso = getVnTodayIso();
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState(todayIso);
  const [alertType, setAlertType] = useState("");
  const [severity, setSeverity] = useState("");
  const [page, setPage] = useState(1);

  const [alertsData, setAlertsData] = useState<PaginatedResponse<AlertItem> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAlerts = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await historyService.getAlerts({
        device_code: "SMART_PLUG_001",
        alert_type: alertType || undefined,
        severity: severity || undefined,
        from_date: fromDate ? `${fromDate}T00:00:00+07:00` : undefined,
        to_date: toDate ? `${toDate}T23:59:59+07:00` : undefined,
        page,
        page_size: 15,
      });
      setAlertsData(res);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [fromDate, toDate, alertType, severity, page]);

  useEffect(() => {
    void loadAlerts();
  }, [loadAlerts]);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-slate-900">Lịch sử cảnh báo</h2>
        <p className="text-xs text-slate-500">
          Theo dõi các cảnh báo quá tải, ngân sách, mất kết nối và hoạt động ngoài lịch
        </p>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-200 bg-white p-4">
        <div>
          <label className="block text-xs font-medium text-slate-600">Loại cảnh báo</label>
          <select
            value={alertType}
            onChange={(e) => {
              setAlertType(e.target.value);
              setPage(1);
            }}
            className="mt-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          >
            {ALERT_TYPES.map((t) => (
              <option key={t || "ALL"} value={t}>
                {t || "Tất cả loại"}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-600">Mức độ</label>
          <select
            value={severity}
            onChange={(e) => {
              setSeverity(e.target.value);
              setPage(1);
            }}
            className="mt-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          >
            {SEVERITIES.map((s) => (
              <option key={s || "ALL"} value={s}>
                {s || "Tất cả mức độ"}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-600">Từ ngày</label>
          <input
            type="date"
            value={fromDate}
            onChange={(e) => {
              setFromDate(e.target.value);
              setPage(1);
            }}
            className="mt-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-600">Đến ngày</label>
          <input
            type="date"
            value={toDate}
            onChange={(e) => {
              setToDate(e.target.value);
              setPage(1);
            }}
            className="mt-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          />
        </div>
      </div>

      {loading && <LoadingState text="Đang tải lịch sử cảnh báo..." />}
      {!loading && error && <ErrorState message={error} onRetry={() => void loadAlerts()} />}
      {!loading && !error && (!alertsData || alertsData.items.length === 0) && (
        <EmptyState
          title="Chưa có cảnh báo nào"
          description="Không có cảnh báo phù hợp với bộ lọc hiện tại."
        />
      )}

      {!loading && !error && alertsData && alertsData.items.length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="overflow-x-auto">
            <table className="min-w-full text-left text-xs">
              <thead className="border-b border-slate-200 text-slate-500">
                <tr>
                  <th className="py-2 pr-4">Thời gian</th>
                  <th className="py-2 pr-4">Loại cảnh báo</th>
                  <th className="py-2 pr-4">Mức độ</th>
                  <th className="py-2 pr-4">Nội dung</th>
                  <th className="py-2 pr-4">Giá trị thực tế</th>
                  <th className="py-2">Ngưỡng</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {alertsData.items.map((alert) => (
                  <tr key={alert.id}>
                    <td className="py-2.5 pr-4 whitespace-nowrap">
                      {formatUtcToLocal(alert.occurred_at)}
                    </td>
                    <td className="py-2.5 pr-4 font-semibold text-slate-800">
                      {alert.alert_type}
                    </td>
                    <td className="py-2.5 pr-4">
                      <SeverityBadge severity={alert.severity} />
                    </td>
                    <td className="py-2.5 pr-4 text-slate-700">{alert.message}</td>
                    <td className="py-2.5 pr-4">
                      {alert.value !== null ? formatNumber(alert.value, 2) : "—"}
                    </td>
                    <td className="py-2.5">
                      {alert.threshold !== null ? formatNumber(alert.threshold, 2) : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <PaginationBar
            page={alertsData.page}
            totalPages={Math.max(1, alertsData.total_pages)}
            onPageChange={setPage}
          />
        </div>
      )}
    </div>
  );
}

function SeverityBadge({ severity }: { severity: string }) {
  const styles =
    severity === "CRITICAL"
      ? "bg-red-100 text-red-700"
      : severity === "WARNING"
        ? "bg-amber-100 text-amber-800"
        : "bg-sky-100 text-sky-700";
  return (
    <span className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-semibold ${styles}`}>
      {severity}
    </span>
  );
}

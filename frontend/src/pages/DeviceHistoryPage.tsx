import { useCallback, useEffect, useState } from "react";

import { EmptyState, ErrorState, LoadingState } from "../components/StatusStates";
import { extractApiErrorMessage } from "../services/apiClient";
import { dashboardService } from "../services/dashboardService";
import { historyService } from "../services/historyService";
import { reportsService } from "../services/reportsService";
import type {
  DashboardOverview,
  DeviceEventItem,
  PaginatedResponse,
  PowerPointItem,
} from "../types/api";
import {
  formatNumber,
  formatUtcToLocal,
  getVnTodayIso,
} from "../utils/format";

const EVENT_TYPE_LABELS: Record<string, string> = {
  RELAY_ON: "Ổ cắm đã bật",
  RELAY_OFF: "Ổ cắm đã tắt",
  WIFI_CONNECTED: "Đã kết nối mạng",
  WIFI_DISCONNECTED: "Mất kết nối mạng",
  PZEM_ERROR: "Cảm biến đo điện gặp lỗi",
  PZEM_RECOVERED: "Cảm biến đo điện hoạt động lại",
  SESSION_STARTED: "Bắt đầu phiên sử dụng",
  SESSION_ENDED: "Kết thúc phiên sử dụng",
  OUTSIDE_SCHEDULE: "Hoạt động ngoài lịch đã cài đặt",
};

const EVENT_TYPES = Object.entries(EVENT_TYPE_LABELS);

function getEventDescription(eventType: string) {
  return EVENT_TYPE_LABELS[eventType] ?? "Sự kiện thiết bị";
}

export function DeviceHistoryPage() {
  const todayIso = getVnTodayIso();
  const [fromDate, setFromDate] = useState(todayIso);
  const [toDate, setToDate] = useState(todayIso);
  const [eventType, setEventType] = useState("");
  const [eventPage, setEventPage] = useState(1);
  const [readingPage, setReadingPage] = useState(1);
  const readingPageSize = 10;

  const [overview, setOverview] = useState<DashboardOverview | null>(null);
  const [readings, setReadings] = useState<PowerPointItem[]>([]);
  const [eventsData, setEventsData] = useState<PaginatedResponse<DeviceEventItem> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadHistory = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, pw, ev] = await Promise.all([
        dashboardService.getOverview(),
        reportsService.getPowerChart(fromDate, toDate),
        historyService.getEvents({
          device_code: "SMART_PLUG_001",
          event_type: eventType || undefined,
          from_date: fromDate ? `${fromDate}T00:00:00+07:00` : undefined,
          to_date: toDate ? `${toDate}T23:59:59+07:00` : undefined,
          page: eventPage,
          page_size: 10,
        }),
      ]);
      setOverview(ov);
      setReadings([...pw.points].reverse());
      setEventsData(ev);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [fromDate, toDate, eventType, eventPage]);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  const readingTotalPages = Math.max(1, Math.ceil(readings.length / readingPageSize));
  const pagedReadings = readings.slice(
    (readingPage - 1) * readingPageSize,
    readingPage * readingPageSize
  );

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-slate-900">Lịch sử thiết bị</h2>
        <p className="text-xs text-slate-500">
          Trạng thái phần cứng hiện tại, lịch sử đo điện và sự kiện hoạt động
        </p>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-200 bg-white p-4">
        <div>
          <label className="block text-xs font-medium text-slate-600">Từ ngày</label>
          <input
            type="date"
            value={fromDate}
            onChange={(e) => {
              setFromDate(e.target.value);
              setEventPage(1);
              setReadingPage(1);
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
              setEventPage(1);
              setReadingPage(1);
            }}
            className="mt-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-600">Loại sự kiện</label>
          <select
            value={eventType}
            onChange={(e) => {
              setEventType(e.target.value);
              setEventPage(1);
            }}
            className="mt-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          >
            <option value="">Tất cả sự kiện</option>
            {EVENT_TYPES.map(([code, label]) => (
              <option key={code} value={code}>
                {label}
              </option>
            ))}
          </select>
        </div>
      </div>

      {loading && <LoadingState text="Đang tải lịch sử thiết bị..." />}
      {!loading && error && <ErrorState message={error} onRetry={() => void loadHistory()} />}

      {!loading && !error && overview && (
        <>
          {/* Current Hardware States */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-xs text-slate-500">Trạng thái rơ-le</p>
              <p className="mt-1 text-sm font-bold text-slate-900">
                {overview.relay_status ? "Đang bật" : "Đang tắt"}
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-xs text-slate-500">Trạng thái Wi-Fi</p>
              <p className="mt-1 text-sm font-bold text-slate-900">
                {overview.wifi_status ? "Đã kết nối" : "Mất kết nối"}
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-xs text-slate-500">Cảm biến đo điện</p>
              <p className="mt-1 text-sm font-bold text-slate-900">
                {overview.pzem_status ? "Hoạt động bình thường" : "Đang gặp sự cố"}
              </p>
            </div>
          </div>

          {/* Power Readings Table */}
          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <h3 className="mb-3 text-sm font-semibold text-slate-800">
              Lịch sử dữ liệu đo điện
            </h3>
            <p className="mb-3 text-xs text-slate-500">Số bản ghi: {readings.length}</p>
            {pagedReadings.length === 0 ? (
              <EmptyState title="Không có dữ liệu đo điện" />
            ) : (
              <>
                <div className="overflow-x-auto">
                  <table className="min-w-full text-left text-xs">
                    <thead className="border-b border-slate-200 text-slate-500">
                      <tr>
                        <th className="py-2 pr-4">Thời gian</th>
                        <th className="py-2 pr-4">Điện áp, V</th>
                        <th className="py-2 pr-4">Dòng điện, A</th>
                        <th className="py-2 pr-4">Công suất, W</th>
                        <th className="py-2">Điện năng, kWh</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {pagedReadings.map((r, idx) => (
                        <tr key={`${r.recorded_at}-${idx}`}>
                          <td className="py-2 pr-4">{formatUtcToLocal(r.recorded_at)}</td>
                          <td className="py-2 pr-4">{formatNumber(r.voltage, 2)}</td>
                          <td className="py-2 pr-4">{formatNumber(r.current, 3)}</td>
                          <td className="py-2 pr-4 font-semibold">{formatNumber(r.power, 2)}</td>
                          <td className="py-2">{formatNumber(r.energy, 4)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <PaginationBar
                  page={readingPage}
                  totalPages={readingTotalPages}
                  onPageChange={setReadingPage}
                />
              </>
            )}
          </div>

          {/* Events Table */}
          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <h3 className="mb-3 text-sm font-semibold text-slate-800">
              Sự kiện hoạt động
            </h3>
            <p className="mb-3 text-xs text-slate-500">Số bản ghi: {eventsData?.total ?? 0}</p>
            {!eventsData || eventsData.items.length === 0 ? (
              <EmptyState title="Không có sự kiện nào" />
            ) : (
              <>
                <div className="overflow-x-auto">
                  <table className="min-w-full text-left text-xs">
                    <thead className="border-b border-slate-200 text-slate-500">
                      <tr>
                        <th className="py-2 pr-4">Thời gian</th>
                        <th className="py-2 pr-4">Loại sự kiện</th>
                        <th className="py-2">Mô tả</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {eventsData.items.map((ev) => (
                        <tr key={ev.id}>
                          <td className="py-2 pr-4 whitespace-nowrap">
                            {formatUtcToLocal(ev.occurred_at)}
                          </td>
                          <td className="py-2 pr-4">
                            <span className="rounded bg-slate-100 px-2 py-0.5 font-semibold text-slate-700">
                              {EVENT_TYPE_LABELS[ev.event_type] ?? "Sự kiện thiết bị"}
                            </span>
                          </td>
                          <td className="py-2 text-slate-600">
                            {getEventDescription(ev.event_type)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <PaginationBar
                  page={eventsData.page}
                  totalPages={Math.max(1, eventsData.total_pages)}
                  onPageChange={setEventPage}
                />
              </>
            )}
          </div>
        </>
      )}
    </div>
  );
}

export function PaginationBar({
  page,
  totalPages,
  onPageChange,
}: {
  page: number;
  totalPages: number;
  onPageChange: (nextPage: number) => void;
}) {
  return (
    <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3 text-xs text-slate-600">
      <span>
        Trang {page} / {totalPages}
      </span>
      <div className="flex gap-2">
        <button
          type="button"
          disabled={page <= 1}
          onClick={() => onPageChange(page - 1)}
          className="rounded border border-slate-200 px-3 py-1 disabled:opacity-40"
        >
          Trước
        </button>
        <button
          type="button"
          disabled={page >= totalPages}
          onClick={() => onPageChange(page + 1)}
          className="rounded border border-slate-200 px-3 py-1 disabled:opacity-40"
        >
          Sau
        </button>
      </div>
    </div>
  );
}

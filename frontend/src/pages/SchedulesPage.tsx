import { useCallback, useEffect, useState } from "react";
import { Edit2, Plus, Trash2 } from "lucide-react";

import { EmptyState, ErrorState, LoadingState } from "../components/StatusStates";
import { extractApiErrorMessage } from "../services/apiClient";
import { schedulesService } from "../services/schedulesService";
import type { DayOfWeek, ScheduleItem } from "../types/api";

const ALL_DAYS: { key: DayOfWeek; label: string }[] = [
  { key: "MON", label: "T2" },
  { key: "TUE", label: "T3" },
  { key: "WED", label: "T4" },
  { key: "THU", label: "T5" },
  { key: "FRI", label: "T6" },
  { key: "SAT", label: "T7" },
  { key: "SUN", label: "CN" },
];

export function SchedulesPage() {
  const [schedules, setSchedules] = useState<ScheduleItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; text: string } | null>(
    null
  );

  const [editingId, setEditingId] = useState<number | null>(null);
  const [scheduleName, setScheduleName] = useState("");
  const [startTime, setStartTime] = useState("22:00");
  const [endTime, setEndTime] = useState("06:00");
  const [daysOfWeek, setDaysOfWeek] = useState<DayOfWeek[]>(["MON", "TUE", "WED", "THU", "FRI"]);
  const [isEnabled, setIsEnabled] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  const loadSchedules = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const items = await schedulesService.list();
      setSchedules(items);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSchedules();
  }, [loadSchedules]);

  const resetForm = () => {
    setEditingId(null);
    setScheduleName("");
    setStartTime("22:00");
    setEndTime("06:00");
    setDaysOfWeek(["MON", "TUE", "WED", "THU", "FRI"]);
    setIsEnabled(true);
  };

  const toggleDay = (day: DayOfWeek) => {
    setDaysOfWeek((prev) =>
      prev.includes(day) ? prev.filter((d) => d !== day) : [...prev, day]
    );
  };

  const startEdit = (item: ScheduleItem) => {
    setEditingId(item.id);
    setScheduleName(item.schedule_name);
    setStartTime(item.start_time.slice(0, 5));
    setEndTime(item.end_time.slice(0, 5));
    setDaysOfWeek(item.days_of_week);
    setIsEnabled(item.is_enabled);
    setFeedback(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (daysOfWeek.length === 0) {
      setFeedback({ type: "error", text: "Vui lòng chọn ít nhất một ngày trong tuần." });
      return;
    }
    setSubmitting(true);
    setFeedback(null);
    const payload = {
      device_id: 1,
      schedule_name: scheduleName,
      start_time: startTime.length === 5 ? `${startTime}:00` : startTime,
      end_time: endTime.length === 5 ? `${endTime}:00` : endTime,
      days_of_week: daysOfWeek,
      is_enabled: isEnabled,
    };

    try {
      if (editingId !== null) {
        await schedulesService.update(editingId, payload);
        setFeedback({ type: "success", text: "Đã cập nhật lịch hoạt động." });
      } else {
        await schedulesService.create(payload);
        setFeedback({ type: "success", text: "Đã tạo lịch hoạt động mới." });
      }
      resetForm();
      await loadSchedules();
    } catch (err) {
      setFeedback({ type: "error", text: extractApiErrorMessage(err) });
    } finally {
      setSubmitting(false);
    }
  };

  const handleToggle = async (id: number) => {
    setFeedback(null);
    try {
      await schedulesService.toggle(id);
      await loadSchedules();
    } catch (err) {
      setFeedback({ type: "error", text: extractApiErrorMessage(err) });
    }
  };

  const handleDelete = async (id: number) => {
    setFeedback(null);
    try {
      await schedulesService.remove(id);
      setFeedback({ type: "success", text: "Đã xóa lịch hoạt động." });
      if (editingId === id) resetForm();
      await loadSchedules();
    } catch (err) {
      setFeedback({ type: "error", text: extractApiErrorMessage(err) });
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-slate-900">Quản lý lịch hoạt động</h2>
        <p className="text-xs text-slate-500">
          Lưu trữ khung giờ hoạt động dự kiến cho thiết bị (hỗ trợ lịch qua đêm)
        </p>
      </div>

      {feedback && (
        <div
          className={`rounded-xl border px-4 py-3 text-sm font-medium ${
            feedback.type === "success"
              ? "border-emerald-200 bg-emerald-50 text-emerald-800"
              : "border-red-200 bg-red-50 text-red-800"
          }`}
        >
          {feedback.text}
        </div>
      )}

      {/* Create / Edit Form */}
      <form
        onSubmit={(e) => void handleSubmit(e)}
        className="space-y-4 rounded-xl border border-slate-200 bg-white p-5"
      >
        <h3 className="text-sm font-semibold text-slate-800">
          {editingId !== null ? `Chỉnh sửa lịch #${editingId}` : "Tạo lịch hoạt động mới"}
        </h3>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div>
            <label className="block text-xs font-medium text-slate-600">Tên lịch</label>
            <input
              type="text"
              required
              value={scheduleName}
              onChange={(e) => setScheduleName(e.target.value)}
              placeholder="Ví dụ: Đèn ngủ ban đêm"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600">Giờ bắt đầu</label>
            <input
              type="time"
              required
              value={startTime}
              onChange={(e) => setStartTime(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600">Giờ kết thúc</label>
            <input
              type="time"
              required
              value={endTime}
              onChange={(e) => setEndTime(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
        </div>

        <div>
          <label className="mb-1.5 block text-xs font-medium text-slate-600">
            Ngày trong tuần
          </label>
          <div className="flex flex-wrap gap-2">
            {ALL_DAYS.map((day) => {
              const selected = daysOfWeek.includes(day.key);
              return (
                <button
                  key={day.key}
                  type="button"
                  onClick={() => toggleDay(day.key)}
                  className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
                    selected
                      ? "bg-blue-600 text-white"
                      : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                  }`}
                >
                  {day.label}
                </button>
              );
            })}
          </div>
        </div>

        <div className="flex items-center gap-2">
          <input
            id="schedule-enabled"
            type="checkbox"
            checked={isEnabled}
            onChange={(e) => setIsEnabled(e.target.checked)}
            className="h-4 w-4 rounded border-slate-300 text-blue-600"
          />
          <label htmlFor="schedule-enabled" className="text-xs font-medium text-slate-700">
            Kích hoạt lịch ngay sau khi lưu
          </label>
        </div>

        <div className="flex gap-2">
          <button
            type="submit"
            disabled={submitting}
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
          >
            <Plus className="h-4 w-4" />
            {editingId !== null ? "Cập nhật lịch" : "Thêm lịch"}
          </button>
          {editingId !== null && (
            <button
              type="button"
              onClick={resetForm}
              className="rounded-lg border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              Hủy
            </button>
          )}
        </div>
      </form>

      {/* Schedule List */}
      {loading && <LoadingState text="Đang tải danh sách lịch..." />}
      {!loading && error && <ErrorState message={error} onRetry={() => void loadSchedules()} />}
      {!loading && !error && schedules.length === 0 && (
        <EmptyState
          title="Chưa có lịch hoạt động nào"
          description="Tạo lịch mới ở biểu mẫu phía trên để bắt đầu quản lý khung giờ."
        />
      )}

      {!loading && !error && schedules.length > 0 && (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {schedules.map((item) => (
            <div
              key={item.id}
              className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-4"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h4 className="text-sm font-bold text-slate-900">{item.schedule_name}</h4>
                    <p className="mt-0.5 text-xs text-slate-600">
                      {item.start_time.slice(0, 5)} → {item.end_time.slice(0, 5)}{" "}
                      {item.is_overnight && (
                        <span className="ml-1 rounded bg-indigo-50 px-1.5 py-0.5 text-[10px] font-semibold text-indigo-700">
                          Qua đêm
                        </span>
                      )}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => void handleToggle(item.id)}
                    className={`rounded-full px-2.5 py-1 text-[11px] font-semibold ${
                      item.is_enabled
                        ? "bg-emerald-100 text-emerald-700"
                        : "bg-slate-100 text-slate-600"
                    }`}
                  >
                    {item.is_enabled ? "Đang bật" : "Đã tắt"}
                  </button>
                </div>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {item.days_of_week.map((d) => (
                    <span
                      key={d}
                      className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700"
                    >
                      {d}
                    </span>
                  ))}
                </div>
              </div>

              <div className="mt-4 flex justify-end gap-2 border-t border-slate-100 pt-3">
                <button
                  type="button"
                  onClick={() => startEdit(item)}
                  className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  <Edit2 className="h-3.5 w-3.5" />
                  Sửa
                </button>
                <button
                  type="button"
                  onClick={() => void handleDelete(item.id)}
                  className="inline-flex items-center gap-1 rounded border border-red-200 px-2.5 py-1 text-xs font-medium text-red-600 hover:bg-red-50"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  Xóa
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

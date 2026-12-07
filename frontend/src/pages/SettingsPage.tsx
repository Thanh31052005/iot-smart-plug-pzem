import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, AlertCircle, Save } from "lucide-react";

import { ErrorState, LoadingState } from "../components/StatusStates";
import { extractApiErrorMessage } from "../services/apiClient";
import { settingsService } from "../services/settingsService";

export function SettingsPage() {
  const [maxPower, setMaxPower] = useState("");
  const [dailyBudget, setDailyBudget] = useState("");
  const [electricityPrice, setElectricityPrice] = useState("");
  const [continuousAlertMinutes, setContinuousAlertMinutes] = useState("");

  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<{
    type: "success" | "error";
    text: string;
  } | null>(null);

  const loadSettings = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const data = await settingsService.get();
      setMaxPower(data.max_power);
      setDailyBudget(data.daily_budget);
      setElectricityPrice(data.electricity_price);
      setContinuousAlertMinutes(String(data.continuous_alert_minutes));
    } catch (err) {
      setLoadError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSettings();
  }, [loadSettings]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setFeedback(null);
    try {
      const updated = await settingsService.update({
        device_code: "SMART_PLUG_001",
        max_power: Number(maxPower),
        daily_budget: Number(dailyBudget),
        electricity_price: Number(electricityPrice),
        continuous_alert_minutes: Number(continuousAlertMinutes),
      });
      setMaxPower(updated.max_power);
      setDailyBudget(updated.daily_budget);
      setElectricityPrice(updated.electricity_price);
      setContinuousAlertMinutes(String(updated.continuous_alert_minutes));
      setFeedback({
        type: "success",
        text: "Đã lưu cấu hình thiết bị thành công.",
      });
    } catch (err) {
      setFeedback({
        type: "error",
        text: extractApiErrorMessage(err),
      });
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <LoadingState text="Đang tải cấu hình thiết bị..." />;
  if (loadError) return <ErrorState message={loadError} onRetry={() => void loadSettings()} />;

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h2 className="text-xl font-bold text-slate-900">Quản lý cấu hình</h2>
        <p className="text-xs text-slate-500">
          Cấu hình ngưỡng cảnh báo và đơn giá điện cho thiết bị SMART_PLUG_001
        </p>
      </div>

      {feedback && (
        <div
          className={`flex items-center gap-2 rounded-xl border px-4 py-3 text-sm font-medium ${
            feedback.type === "success"
              ? "border-emerald-200 bg-emerald-50 text-emerald-800"
              : "border-red-200 bg-red-50 text-red-800"
          }`}
        >
          {feedback.type === "success" ? (
            <CheckCircle2 className="h-4 w-4 shrink-0" />
          ) : (
            <AlertCircle className="h-4 w-4 shrink-0" />
          )}
          <span>{feedback.text}</span>
        </div>
      )}

      <form
        onSubmit={(e) => void handleSubmit(e)}
        className="space-y-4 rounded-xl border border-slate-200 bg-white p-6"
      >
        <div>
          <label className="block text-xs font-semibold text-slate-700">
            Công suất tối đa (W)
          </label>
          <input
            type="number"
            step="0.01"
            min="0.01"
            required
            value={maxPower}
            onChange={(e) => setMaxPower(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700">
            Ngân sách điện trong ngày (VND/ngày)
          </label>
          <input
            type="number"
            step="0.01"
            min="0"
            required
            value={dailyBudget}
            onChange={(e) => setDailyBudget(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700">
            Giá điện ước tính (VND/kWh)
          </label>
          <input
            type="number"
            step="0.01"
            min="0"
            required
            value={electricityPrice}
            onChange={(e) => setElectricityPrice(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700">
            Thời gian cảnh báo hoạt động ngoài lịch (phút)
          </label>
          <input
            type="number"
            min="0"
            max="10080"
            required
            value={continuousAlertMinutes}
            onChange={(e) => setContinuousAlertMinutes(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div className="pt-2">
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
          >
            <Save className="h-4 w-4" />
            {saving ? "Đang lưu..." : "Lưu cấu hình"}
          </button>
        </div>
      </form>
    </div>
  );
}

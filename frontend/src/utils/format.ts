export function formatVnd(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "0 ₫";
  const num = Number(value);
  if (Number.isNaN(num)) return "0 ₫";
  return `${new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 0 }).format(num)} ₫`;
}

export function formatNumber(
  value: string | number | null | undefined,
  decimals = 2
): string {
  if (value === null || value === undefined || value === "") return "—";
  const num = Number(value);
  if (Number.isNaN(num)) return "—";
  return num.toFixed(decimals);
}

export function formatDuration(seconds: number): string {
  if (!seconds || seconds <= 0) return "0 phút";
  const hrs = Math.floor(seconds / 3600);
  const mins = Math.floor((seconds % 3600) / 60);
  const secs = seconds % 60;
  if (hrs > 0) return `${hrs}g ${mins}p`;
  if (mins > 0) return `${mins}p ${secs}s`;
  return `${secs}s`;
}

export function formatUtcToLocal(isoUtc: string | null | undefined): string {
  if (!isoUtc) return "—";
  // Backend stores naive UTC strings like "2026-12-07T09:30:00"
  const normalized = isoUtc.endsWith("Z") ? isoUtc : `${isoUtc}Z`;
  const d = new Date(normalized);
  if (Number.isNaN(d.getTime())) return isoUtc;
  return d.toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" });
}

export function getVnTodayIso(): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Ho_Chi_Minh",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
}

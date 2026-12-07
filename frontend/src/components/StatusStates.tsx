import { AlertCircle, Inbox, Loader2 } from "lucide-react";

export function LoadingState({ text = "Đang tải dữ liệu..." }: { text?: string }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-slate-200 bg-white py-12 text-slate-500">
      <Loader2 className="mb-3 h-7 w-7 animate-spin text-blue-600" />
      <p className="text-sm font-medium">{text}</p>
    </div>
  );
}

export function ErrorState({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-red-200 bg-red-50 px-6 py-10 text-center">
      <AlertCircle className="mb-3 h-8 w-8 text-red-600" />
      <p className="text-sm font-medium text-red-800">{message}</p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-4 rounded-lg bg-red-600 px-4 py-2 text-xs font-semibold text-white hover:bg-red-700"
        >
          Thử lại
        </button>
      )}
    </div>
  );
}

export function EmptyState({
  title = "Chưa có dữ liệu",
  description = "Hệ thống chưa ghi nhận bản ghi nào trong khoảng thời gian này.",
}: {
  title?: string;
  description?: string;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-white px-6 py-12 text-center">
      <Inbox className="mb-3 h-8 w-8 text-slate-400" />
      <p className="text-sm font-semibold text-slate-700">{title}</p>
      <p className="mt-1 text-xs text-slate-500">{description}</p>
    </div>
  );
}

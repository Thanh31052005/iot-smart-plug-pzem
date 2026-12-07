from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

VN_TIMEZONE = ZoneInfo("Asia/Ho_Chi_Minh")


def normalize_utc_naive(dt: datetime | None) -> datetime:
    """Convert an aware/naive datetime to naive UTC, defaulting to current UTC time."""
    if dt is None:
        return datetime.now(timezone.utc).replace(tzinfo=None)
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def vn_today() -> date:
    """Return today's date in Asia/Ho_Chi_Minh timezone."""
    return datetime.now(VN_TIMEZONE).date()


def vn_now_utc_naive() -> datetime:
    """Return current UTC time as a naive datetime."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def vn_date_range_to_utc_naive(start_date: date, end_date: date) -> tuple[datetime, datetime]:
    """Convert inclusive local Asia/Ho_Chi_Minh date range to [utc_start, utc_end_exclusive) naive UTC."""
    local_start = datetime.combine(start_date, time.min, tzinfo=VN_TIMEZONE)
    local_end_exclusive = datetime.combine(
        end_date + timedelta(days=1), time.min, tzinfo=VN_TIMEZONE
    )
    utc_start = local_start.astimezone(timezone.utc).replace(tzinfo=None)
    utc_end_exclusive = local_end_exclusive.astimezone(timezone.utc).replace(tzinfo=None)
    return utc_start, utc_end_exclusive


def utc_naive_to_vn_date(dt: datetime) -> date:
    """Convert a naive UTC datetime to local Asia/Ho_Chi_Minh date."""
    return dt.replace(tzinfo=timezone.utc).astimezone(VN_TIMEZONE).date()


def utc_naive_to_vn_datetime(dt: datetime) -> datetime:
    """Convert a naive UTC datetime to timezone-aware Asia/Ho_Chi_Minh datetime."""
    return dt.replace(tzinfo=timezone.utc).astimezone(VN_TIMEZONE)

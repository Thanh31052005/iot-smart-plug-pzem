# API Contract – IoT Smart Plug Dashboard Backend

- **Base URL (Docker local)**: `http://localhost:8000`
- **API Prefix**: `/api/v1`
- **Swagger UI**: `GET /docs`
- **OpenAPI JSON**: `GET /openapi.json`
- **Múi giờ báo cáo**: `Asia/Ho_Chi_Minh` (các mốc ngày lọc/báo cáo được quy đổi sang naive UTC khi lưu và truy vấn MySQL).

---

## 1. Quy tắc xác thực & Bảo mật

| Nhóm API | Cơ chế xác thực | Ghi chú |
| :--- | :--- | :--- |
| **Telegram Bot Ingestion (`POST /telemetry/readings`, `POST /devices/status`, `POST /devices/events`, `POST /alerts`)** | Header `X-API-Key: <TELEGRAM_API_KEY>` | Đọc từ biến môi trường `TELEGRAM_API_KEY` trên server. Thiếu hoặc sai key trả `401 Unauthorized`; nếu server chưa cấu hình `TELEGRAM_API_KEY` trả `503 Service Unavailable`. |
| **React Dashboard / Quản lý / Báo cáo (`GET/PUT /settings`, `/schedules`, `/history/*`, `/dashboard/*`, `/reports/*`)** | Chưa có xác thực người dùng (Public/Internal network) | **Giới hạn bảo mật hiện tại**: Các API phục vụ Dashboard chưa có cơ chế đăng nhập (JWT/Session). Khi triển khai production cần đặt sau reverse proxy / VPN hoặc bổ sung lớp xác thực người dùng. |
| **Health Checks (`GET /health`, `GET /health/db`)** | Không yêu cầu | Dùng cho Docker/giám sát hạ tầng. |

> **Lưu ý bảo mật**: Không hardcode giá trị thật của `TELEGRAM_API_KEY` trong source code hoặc tài liệu. Luôn cấu hình qua file `.env` / biến môi trường.

---

## 2. Format phản hồi chuẩn & Mã lỗi chung

### Phản hồi thành công (`ApiResponse[T]`)
```json
{
  "success": true,
  "message": "...",
  "data": {}
}
```

### Phản hồi lỗi (`401`, `404`, `422`, `500`, `503`)
```json
{
  "success": false,
  "error": "Device not found",
  "detail": "Device 'UNKNOWN' does not exist."
}
```

---

## A. API dành cho Telegram Bot

### A.1. Gửi dữ liệu cảm biến PZEM
- **Method & URL**: `POST /api/v1/telemetry/readings`
- **Mục đích**: Lưu thông số đo điện áp, dòng điện, công suất, điện năng tích lũy vào bảng `power_readings`.
- **Xác thực**: Bắt buộc `X-API-Key`.
- **Headers**:
  - `Content-Type: application/json`
  - `X-API-Key: <TELEGRAM_API_KEY>`
- **Trường bắt buộc**: `device_code`, `voltage` (>= 0), `current` (>= 0), `power` (>= 0), `energy` (>= 0). Trường `recorded_at` tùy chọn (mặc định giờ UTC hiện tại).

**Request JSON:**
```json
{
  "device_code": "SMART_PLUG_001",
  "voltage": 220.5,
  "current": 1.25,
  "power": 275.63,
  "energy": 12.345,
  "recorded_at": "2026-12-07T09:30:00Z"
}
```

**Response JSON (`201 Created`):**
```json
{
  "success": true,
  "message": "Power reading recorded successfully.",
  "data": {
    "id": 1,
    "device_id": 1,
    "device_code": "SMART_PLUG_001",
    "voltage": "220.50",
    "current": "1.250",
    "power": "275.63",
    "energy": "12.3450",
    "recorded_at": "2026-12-07T09:30:00"
  }
}
```
- **Mã HTTP**: `201 Created`, `401 Unauthorized`, `404 Not Found` (thiết bị không tồn tại), `422 Unprocessable Entity`, `503 Service Unavailable`.

---

### A.2. Cập nhật trạng thái thiết bị
- **Method & URL**: `POST /api/v1/devices/status`
- **Mục đích**: Cập nhật `relay_status`, `wifi_status`, `pzem_status` trong bảng `devices`.
- **Xác thực**: Bắt buộc `X-API-Key`.
- **Headers**: `Content-Type: application/json`, `X-API-Key: <TELEGRAM_API_KEY>`
- **Trường bắt buộc**: `device_code`, `relay_status`, `wifi_status`, `pzem_status`. Trường `occurred_at` tùy chọn.

**Request JSON:**
```json
{
  "device_code": "SMART_PLUG_001",
  "relay_status": true,
  "wifi_status": true,
  "pzem_status": true,
  "occurred_at": "2026-12-07T09:30:00Z"
}
```

**Response JSON (`200 OK`):**
```json
{
  "success": true,
  "message": "Device status updated successfully.",
  "data": {
    "id": 1,
    "device_code": "SMART_PLUG_001",
    "device_name": "Smart Plug 001",
    "relay_status": true,
    "wifi_status": true,
    "pzem_status": true,
    "updated_at": "2026-12-07T09:30:00"
  }
}
```
- **Mã HTTP**: `200 OK`, `401 Unauthorized`, `404 Not Found`, `422 Unprocessable Entity`, `503 Service Unavailable`.

---

### A.3. Gửi sự kiện thiết bị (bao gồm bắt đầu / kết thúc phiên tiêu thụ điện)
- **Method & URL**: `POST /api/v1/devices/events`
- **Mục đích**: Lưu sự kiện hoạt động vào `device_events` (bao gồm `SESSION_STARTED`, `SESSION_ENDED`, `RELAY_ON`, `RELAY_OFF`, ...). Hỗ trợ chống ghi trùng qua `(device_id, event_id)`.
  > **Ghi chú kỹ thuật**: Backend hiện tại ghi nhận sự kiện bắt đầu/kết thúc phiên qua endpoint này (`event_type` = `SESSION_STARTED` / `SESSION_ENDED`); chưa có endpoint CRUD riêng cho `device_sessions`.
- **Xác thực**: Bắt buộc `X-API-Key`.
- **Headers**: `Content-Type: application/json`, `X-API-Key: <TELEGRAM_API_KEY>`
- **Trường bắt buộc**: Ít nhất `device_id` hoặc `device_code`, và `event_type` (`RELAY_ON`, `RELAY_OFF`, `WIFI_CONNECTED`, `WIFI_DISCONNECTED`, `PZEM_ERROR`, `PZEM_RECOVERED`, `SESSION_STARTED`, `SESSION_ENDED`, `OUTSIDE_SCHEDULE`). Các trường `description`, `metadata` (JSON), `occurred_at`, `event_id` tùy chọn.

**Request JSON:**
```json
{
  "device_code": "SMART_PLUG_001",
  "event_type": "SESSION_STARTED",
  "description": "Device turned on, session started",
  "metadata": {
    "source": "telegram",
    "chat_id": 123456789
  },
  "occurred_at": "2026-12-07T09:30:00Z",
  "event_id": "tg-evt-001"
}
```

**Response JSON (`201 Created` lần đầu; `200 OK` với `"duplicate": true` nếu trùng `event_id`):**
```json
{
  "success": true,
  "message": "Device event recorded successfully.",
  "data": {
    "id": 1,
    "device_id": 1,
    "device_code": "SMART_PLUG_001",
    "event_id": "tg-evt-001",
    "event_type": "SESSION_STARTED",
    "description": "Device turned on, session started",
    "metadata": {
      "source": "telegram",
      "chat_id": 123456789
    },
    "occurred_at": "2026-12-07T09:30:00",
    "duplicate": false
  }
}
```
- **Mã HTTP**: `201 Created`, `200 OK` (trùng `event_id`), `401 Unauthorized`, `404 Not Found`, `422 Unprocessable Entity`, `503 Service Unavailable`.

---

### A.4. Gửi cảnh báo thiết bị
- **Method & URL**: `POST /api/v1/alerts`
- **Mục đích**: Lưu cảnh báo vào `alert_history` với chống ghi trùng qua `(device_id, event_id)`.
- **Xác thực**: Bắt buộc `X-API-Key`.
- **Headers**: `Content-Type: application/json`, `X-API-Key: <TELEGRAM_API_KEY>`
- **Trường bắt buộc**: Ít nhất `device_id` hoặc `device_code`, `event_id`, `alert_type` (`OUTSIDE_SCHEDULE`, `POWER_EXCEEDED`, `DAILY_BUDGET_EXCEEDED`, `PZEM_ERROR`, `PZEM_RECOVERED`, `WIFI_CONNECTED`, `WIFI_DISCONNECTED`), `severity` (`INFO`, `WARNING`, `CRITICAL`), `message`. Các trường `value`, `threshold`, `occurred_at` tùy chọn.

**Request JSON:**
```json
{
  "device_code": "SMART_PLUG_001",
  "event_id": "alert-evt-001",
  "alert_type": "POWER_EXCEEDED",
  "severity": "CRITICAL",
  "message": "Power exceeded 2500W threshold",
  "value": 2650.5,
  "threshold": 2500.0,
  "occurred_at": "2026-12-07T09:30:00Z"
}
```

**Response JSON (`201 Created` lần đầu; `200 OK` với `"duplicate": true` nếu trùng `event_id`):**
```json
{
  "success": true,
  "message": "Alert recorded successfully.",
  "data": {
    "id": 1,
    "device_id": 1,
    "device_code": "SMART_PLUG_001",
    "event_id": "alert-evt-001",
    "alert_type": "POWER_EXCEEDED",
    "severity": "CRITICAL",
    "message": "Power exceeded 2500W threshold",
    "value": "2650.5000",
    "threshold": "2500.0000",
    "occurred_at": "2026-12-07T09:30:00",
    "acknowledged": false,
    "duplicate": false
  }
}
```
- **Mã HTTP**: `201 Created`, `200 OK` (trùng `event_id`), `401 Unauthorized`, `404 Not Found`, `422 Unprocessable Entity`, `503 Service Unavailable`.

---

## B. API dùng chung cho Telegram Bot & React Dashboard (Cấu hình & Lịch)

### B.1. Đọc cấu hình thiết bị
- **Method & URL**: `GET /api/v1/settings`
- **Query Params**: `device_id` (int, tùy chọn), `device_code` (string, tùy chọn; mặc định `SMART_PLUG_001` nếu bỏ trống cả hai).
- **Xác thực**: Chưa yêu cầu.
- **Response JSON (`200 OK`):**
```json
{
  "success": true,
  "message": "Device settings retrieved successfully.",
  "data": {
    "id": 1,
    "device_id": 1,
    "device_code": "SMART_PLUG_001",
    "max_power": "2500.00",
    "daily_budget": "50000.00",
    "electricity_price": "3000.00",
    "continuous_alert_minutes": 120,
    "updated_at": "2026-12-07T09:30:00"
  }
}
```
- **Mã HTTP**: `200 OK`, `404 Not Found`, `422 Unprocessable Entity`.

### B.2. Cập nhật cấu hình thiết bị
- **Method & URL**: `PUT /api/v1/settings`
- **Headers**: `Content-Type: application/json`
- **Xác thực**: Chưa yêu cầu.
- **Trường bắt buộc**: `max_power` (> 0), `daily_budget` (>= 0), `electricity_price` (>= 0), `continuous_alert_minutes` (0..10080). `device_id` / `device_code` tùy chọn (mặc định `SMART_PLUG_001`).

**Request JSON:**
```json
{
  "device_code": "SMART_PLUG_001",
  "max_power": 2800.0,
  "daily_budget": 60000.0,
  "electricity_price": 3200.0,
  "continuous_alert_minutes": 90
}
```
- **Response JSON (`200 OK`)**: Giống cấu trúc `data` của `GET /api/v1/settings`.
- **Mã HTTP**: `200 OK`, `404 Not Found`, `422 Unprocessable Entity`.

### B.3. Quản lý lịch hoạt động (`/api/v1/schedules`)
- **`GET /api/v1/schedules`**: Lấy danh sách lịch (lọc tùy chọn: `device_id`, `device_code`, `is_enabled`). Trả `200 OK` với `data: ScheduleResponse[]`.
- **`POST /api/v1/schedules`**: Tạo lịch mới (`201 Created`).
  - **Trường bắt buộc**: `device_id`, `schedule_name`, `start_time` (`HH:MM:SS`), `end_time` (`HH:MM:SS`, khác `start_time`, hỗ trợ qua đêm `start_time > end_time`), `days_of_week` (mảng không rỗng gồm `MON`, `TUE`, `WED`, `THU`, `FRI`, `SAT`, `SUN`).
- **`GET /api/v1/schedules/{schedule_id}`**: Chi tiết 1 lịch (`200 OK`, `404 Not Found`).
- **`PUT /api/v1/schedules/{schedule_id}`**: Cập nhật lịch (`200 OK`, `404 Not Found`, `422 Unprocessable Entity`).
- **`DELETE /api/v1/schedules/{schedule_id}`**: Xóa lịch (`200 OK` trả `data: {"id": <schedule_id>}`, `404 Not Found`).
- **`PATCH /api/v1/schedules/{schedule_id}/toggle`**: Bật/tắt lịch. Body tùy chọn `{"is_enabled": true|false}`; nếu không truyền body sẽ tự đảo trạng thái hiện tại (`200 OK`, `404 Not Found`).

**Request JSON mẫu (`POST /api/v1/schedules`):**
```json
{
  "device_id": 1,
  "schedule_name": "Night Lamp",
  "start_time": "22:00:00",
  "end_time": "06:00:00",
  "days_of_week": ["MON", "TUE", "WED", "THU", "FRI"],
  "is_enabled": true
}
```

**Response JSON mẫu (`201 Created`):**
```json
{
  "success": true,
  "message": "Schedule created successfully.",
  "data": {
    "id": 1,
    "device_id": 1,
    "device_code": "SMART_PLUG_001",
    "schedule_name": "Night Lamp",
    "start_time": "22:00:00",
    "end_time": "06:00:00",
    "days_of_week": ["MON", "TUE", "WED", "THU", "FRI"],
    "is_enabled": true,
    "is_overnight": true,
    "created_at": "2026-12-07T09:30:00",
    "updated_at": "2026-12-07T09:30:00"
  }
}
```

---

## C. API dành cho React Dashboard (Tổng quan, Báo cáo & Lịch sử)

### C.1. Tổng quan Dashboard
- **Method & URL**: `GET /api/v1/dashboard/overview`
- **Query Params**: `device_id`, `device_code` (tùy chọn, mặc định `SMART_PLUG_001`).
- **Response JSON (`200 OK`):**
```json
{
  "success": true,
  "message": "Dashboard overview retrieved successfully.",
  "data": {
    "device_id": 1,
    "device_code": "SMART_PLUG_001",
    "device_name": "Smart Plug 001",
    "relay_status": false,
    "wifi_status": false,
    "pzem_status": false,
    "current_voltage": null,
    "current_current": null,
    "current_power": null,
    "last_reading_at": null,
    "today_date": "2026-12-07",
    "today_energy": "0.0000",
    "today_cost": "0.00",
    "today_max_power": "0.00",
    "today_usage_seconds": 0,
    "today_activation_count": 0
  }
}
```

### C.2. Báo cáo điện năng
Tất cả hỗ trợ query params tùy chọn `device_id`, `device_code` và trả về cùng schema `EnergyReportResponse`:
- `GET /api/v1/reports/daily?date=YYYY-MM-DD` (mặc định hôm nay theo `Asia/Ho_Chi_Minh`)
- `GET /api/v1/reports/yesterday`
- `GET /api/v1/reports/monthly?year=2026&month=12` (breakdown theo ngày)
- `GET /api/v1/reports/quarterly?year=2026&quarter=4` (breakdown theo ngày)
- `GET /api/v1/reports/yearly?year=2026` (breakdown theo 12 tháng)
- `GET /api/v1/reports/custom?from_date=YYYY-MM-DD&to_date=YYYY-MM-DD` (bắt buộc `from_date`, `to_date`; tối đa 366 ngày)

**Response JSON mẫu (`GET /api/v1/reports/daily`):**
```json
{
  "success": true,
  "message": "Daily report retrieved successfully.",
  "data": {
    "device_id": 1,
    "device_code": "SMART_PLUG_001",
    "period_type": "daily",
    "from_date": "2026-12-07",
    "to_date": "2026-12-07",
    "electricity_price": "3000.00",
    "total_energy": "0.0000",
    "total_cost": "0.00",
    "max_power": "0.00",
    "usage_seconds": 0,
    "activation_count": 0,
    "breakdown": [
      {
        "label": "2026-12-07",
        "period_date": "2026-12-07",
        "year": null,
        "month": null,
        "total_energy": "0.0000",
        "total_cost": "0.00",
        "max_power": "0.00",
        "usage_seconds": 0,
        "activation_count": 0
      }
    ]
  }
}
```

### C.3. Biểu đồ & Lịch sử đo điện, sự kiện, cảnh báo
- **`GET /api/v1/reports/power?from_date=YYYY-MM-DD&to_date=YYYY-MM-DD`**: Lịch sử đo điện theo chuỗi thời gian (`max_power`, `avg_power`, `points`: `[{recorded_at, voltage, current, power, energy}]`).
- **`GET /api/v1/reports/usage?from_date=YYYY-MM-DD&to_date=YYYY-MM-DD`**: Thời gian sử dụng theo ngày (`total_usage_seconds`, `items`: `[{date, usage_seconds, usage_hours}]`).
- **`GET /api/v1/reports/activations?from_date=YYYY-MM-DD&to_date=YYYY-MM-DD`**: Số lần bật Relay theo ngày (`total_activations`, `items`: `[{date, activation_count}]`).
- **`GET /api/v1/history/alerts`**: Lịch sử cảnh báo phân trang (`device_id`, `device_code`, `alert_type`, `severity`, `from_date`, `to_date`, `page`, `page_size`).
- **`GET /api/v1/history/events`**: Lịch sử sự kiện phân trang (`device_id`, `device_code`, `event_type`, `from_date`, `to_date`, `page`, `page_size`).

**Response JSON mẫu (`GET /api/v1/history/alerts`):**
```json
{
  "success": true,
  "message": "Alert history retrieved successfully.",
  "data": {
    "items": [],
    "total": 0,
    "page": 1,
    "page_size": 20,
    "total_pages": 0
  }
}
```

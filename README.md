# IoT Dashboard Backend

Backend REST API cho dự án ổ cắm điện thông minh IoT, xây dựng bằng **FastAPI**, **SQLAlchemy 2.x (sync)**, **Alembic**, **MySQL 8**, và **Docker Compose**.

## Tài liệu tích hợp

- **API Contract đầy đủ**: [docs/API_CONTRACT.md](docs/API_CONTRACT.md)
- **Hướng dẫn tích hợp (Python & JavaScript)**: [docs/INTEGRATION_GUIDE.md](docs/INTEGRATION_GUIDE.md)

## Công nghệ sử dụng

- Python 3.12
- FastAPI
- MySQL 8.0
- SQLAlchemy 2.x (sync)
- Alembic
- Pydantic v2 & pydantic-settings
- PyMySQL
- Docker & Docker Compose

## Cấu trúc thư mục

```text
.
├── app/
│   ├── api/
│   │   └── v1/
│   │       ├── health.py
│   │       └── router.py
│   ├── core/
│   │   ├── config.py
│   │   ├── exceptions.py
│   │   └── logging.py
│   ├── db/
│   │   ├── base.py
│   │   └── session.py
│   ├── models/
│   ├── repositories/
│   │   └── health.py
│   ├── schemas/
│   │   └── health.py
│   ├── services/
│   │   └── health.py
│   ├── utils/
│   └── main.py
├── alembic/
│   ├── versions/
│   ├── env.py
│   └── script.py.mako
├── tests/
│   └── test_health.py
├── .env.example
├── .gitignore
├── alembic.ini
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── README.md
```

## Hướng dẫn chạy dự án với Docker

### 1. Tạo file `.env`

Sao chép `.env.example` thành `.env` và cập nhật mật khẩu phù hợp:

```bash
cp .env.example .env
```

Trên Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

### 2. Build và khởi động các container

```bash
docker compose up -d --build
```

- Service `mysql` chạy trên port `3306` và lưu dữ liệu vào named volume `iot_dashboard_mysql_data`.
- Service `backend` chỉ khởi động sau khi `mysql` đạt trạng thái `healthy` và chạy trên port `8000`.
- Service `frontend` (React + Vite + Tailwind + Nginx) chạy trên port `5173` (`http://localhost:5173`) và gọi Backend qua `VITE_API_BASE_URL` (mặc định `http://localhost:8000/api/v1`).

### 3. Kiểm tra các endpoint cơ bản

- **Backend health**: `GET http://localhost:8000/api/v1/health`
- **Database health**: `GET http://localhost:8000/api/v1/health/db`
- **Swagger UI**: `GET http://localhost:8000/docs`
- **OpenAPI JSON**: `GET http://localhost:8000/openapi.json`

## Các lệnh Docker cần thiết

```bash
# Kiểm tra cú pháp và cấu hình docker-compose.yml
docker compose config

# Build lại image và khởi động ở chế độ nền
docker compose up -d --build

# Khởi động lại container (giữ nguyên dữ liệu trong MySQL volume)
docker compose restart

# Xem trạng thái và healthcheck của các container
docker compose ps

# Xem logs realtime của tất cả services hoặc riêng backend/mysql
docker compose logs -f
docker compose logs -f backend
docker compose logs -f mysql

# Dừng container nhưng KHÔNG xóa dữ liệu MySQL volume
docker compose down

# Dừng container VÀ XÓA toàn bộ dữ liệu MySQL volume (cẩn thận khi dùng)
docker compose down -v

# Chạy unit tests bên trong container backend
docker compose exec backend pytest -v

# Chạy Alembic migration bên trong container backend
docker compose exec backend alembic upgrade head

# Tạo migration mới khi thêm/sửa models
docker compose exec backend alembic revision --autogenerate -m "mo_ta_migration"
```

## Chạy kiểm thử tự động (Automated Testing)

Toàn bộ kiểm thử (unit tests + E2E integration tests trên Database test cô lập) chạy bằng **một lệnh duy nhất** và **không làm thay đổi dữ liệu MySQL đang chạy**:

```bash
docker compose exec backend pytest -v
```

Hoặc chạy cục bộ (không qua Docker):

```bash
pip install -r requirements.txt
pytest -v
```

## Thiết kế Database & ERD

Hệ thống sử dụng **MySQL 8.0** với **SQLAlchemy 2.x (sync)** và **Alembic** để quản lý schema migration.

### Sơ đồ ERD (Mermaid)

```mermaid
erDiagram
    devices ||--|| device_settings : "1-1 cau hinh"
    devices ||--o{ power_readings : "1-N do dien nang"
    devices ||--o{ schedules : "1-N lich hen gio"
    devices ||--o{ device_sessions : "1-N phien hoat dong"
    devices ||--o{ device_events : "1-N su kien"
    devices ||--o{ alert_history : "1-N canh bao"
    devices ||--o{ daily_statistics : "1-N thong ke ngay"

    devices {
        BIGINT id PK
        VARCHAR_64 device_code UK
        VARCHAR_120 device_name
        BOOLEAN relay_status
        BOOLEAN wifi_status
        BOOLEAN pzem_status
        DATETIME created_at
        DATETIME updated_at
    }

    device_settings {
        BIGINT id PK
        BIGINT device_id FK,UK
        DECIMAL_10_2 max_power
        DECIMAL_12_2 daily_budget
        DECIMAL_10_2 electricity_price
        INT continuous_alert_minutes
        DATETIME updated_at
    }

    power_readings {
        BIGINT id PK
        BIGINT device_id FK
        DECIMAL_7_2 voltage
        DECIMAL_8_3 current
        DECIMAL_10_2 power
        DECIMAL_12_4 energy
        DATETIME recorded_at
    }

    schedules {
        BIGINT id PK
        BIGINT device_id FK
        VARCHAR_120 schedule_name
        TIME start_time
        TIME end_time
        JSON days_of_week
        BOOLEAN is_enabled
        DATETIME created_at
        DATETIME updated_at
    }

    device_sessions {
        BIGINT id PK
        BIGINT device_id FK
        DATETIME started_at
        DATETIME ended_at
        DECIMAL_12_4 start_energy
        DECIMAL_12_4 end_energy
        DECIMAL_12_4 consumed_energy
        INT duration_seconds
    }

    device_events {
        BIGINT id PK
        BIGINT device_id FK
        VARCHAR_64 event_type
        TEXT description
        JSON metadata
        DATETIME occurred_at
    }

    alert_history {
        BIGINT id PK
        BIGINT device_id FK
        VARCHAR_64 alert_type
        VARCHAR_32 severity
        VARCHAR_500 message
        DECIMAL_12_4 value
        DECIMAL_12_4 threshold
        DATETIME occurred_at
        BOOLEAN acknowledged
    }

    daily_statistics {
        BIGINT id PK
        BIGINT device_id FK
        DATE statistic_date
        DECIMAL_12_4 total_energy
        DECIMAL_14_2 total_cost
        DECIMAL_10_2 max_power
        INT usage_seconds
        INT activation_count
    }
```

### Mô tả các bảng và quan hệ

1. **`devices`**: Lưu danh sách ổ cắm thông minh (`device_code` là duy nhất, trạng thái relay/Wi-Fi/PZEM, thời gian tạo/cập nhật). Đây là bảng gốc có quan hệ với 7 bảng còn lại qua `device_id` (`ON DELETE CASCADE`).
2. **`device_settings`** (Quan hệ **1-1** với `devices` qua `device_id` unique): Lưu ngưỡng công suất tối đa (`max_power`), ngân sách ngày (`daily_budget`), đơn giá điện (`electricity_price`), và ngưỡng cảnh báo bật liên tục (`continuous_alert_minutes`).
3. **`power_readings`** (Quan hệ **1-N** với `devices`): Lưu dữ liệu đo theo thời gian thực từ cảm biến PZEM (`voltage`, `current`, `power`, `energy`, `recorded_at`). Có index trên `device_id`, `recorded_at` và `(device_id, recorded_at)`.
4. **`schedules`** (Quan hệ **1-N** với `devices`): Lưu lịch hẹn giờ bật/tắt tự động (`start_time`, `end_time`, `days_of_week` kiểu JSON, `is_enabled`).
5. **`device_sessions`** (Quan hệ **1-N** với `devices`): Ghi nhận từng phiên bật thiết bị liên tục (`started_at`, `ended_at` nullable khi đang chạy, `start_energy`, `end_energy`, `consumed_energy`, `duration_seconds`).
6. **`device_events`** (Quan hệ **1-N** với `devices`): Nhật ký sự kiện hoạt động của thiết bị (`event_type`, `description`, `metadata` JSON, `occurred_at`).
7. **`alert_history`** (Quan hệ **1-N** với `devices`): Lịch sử cảnh báo vượt ngưỡng (`alert_type`, `severity`, `message`, `value`, `threshold`, `occurred_at`, `acknowledged`).
8. **`daily_statistics`** (Quan hệ **1-N** với `devices`): Tổng hợp điện năng, chi phí, công suất cực đại, thời gian sử dụng và số lần bật theo ngày. Có ràng buộc `UNIQUE (device_id, statistic_date)`.

### Dữ liệu khởi tạo mặc định (Seed)

Migration đầu tiên tự động khởi tạo (idempotent, không chèn dữ liệu cảm biến giả):
- Thiết bị mặc định: `device_code = SMART_PLUG_001`, `device_name = Smart Plug 001`.
- Cấu hình mặc định trong `device_settings` cho `SMART_PLUG_001` (`max_power = 2500.00`, `daily_budget = 50000.00`, `electricity_price = 3000.00`, `continuous_alert_minutes = 120`).

## API tiếp nhận dữ liệu IoT (dành cho Telegram Bot)

Các endpoint ghi dữ liệu yêu cầu header xác thực `X-API-Key` khớp với biến môi trường `TELEGRAM_API_KEY`. Có thể thử trực tiếp trên Swagger UI (`/docs`) bằng nút **Authorize**.

### 1. Gửi dữ liệu cảm biến PZEM: `POST /api/v1/telemetry/readings`

**Request:**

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

**Response (`201 Created`):**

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

### 2. Cập nhật trạng thái thiết bị: `POST /api/v1/devices/status`

**Request:**

```json
{
  "device_code": "SMART_PLUG_001",
  "relay_status": true,
  "wifi_status": true,
  "pzem_status": true,
  "occurred_at": "2026-12-07T09:30:00Z"
}
```

**Response (`200 OK`):**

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

### 3. Ghi sự kiện thiết bị (chống trùng theo `event_id`): `POST /api/v1/devices/events`

**Request:**

```json
{
  "device_code": "SMART_PLUG_001",
  "event_type": "RELAY_ON",
  "description": "Relay turned on via Telegram",
  "metadata": {
    "source": "telegram",
    "chat_id": 123456789
  },
  "occurred_at": "2026-12-07T09:30:00Z",
  "event_id": "tg-msg-987654"
}
```

**Response (`201 Created` lần đầu, `200 OK` với `"duplicate": true` nếu trùng `event_id`):**

```json
{
  "success": true,
  "message": "Device event recorded successfully.",
  "data": {
    "id": 1,
    "device_id": 1,
    "device_code": "SMART_PLUG_001",
    "event_id": "tg-msg-987654",
    "event_type": "RELAY_ON",
    "description": "Relay turned on via Telegram",
    "metadata": {
      "source": "telegram",
      "chat_id": 123456789
    },
    "occurred_at": "2026-12-07T09:30:00",
    "duplicate": false
  }
}
```

### 4. Gửi cảnh báo thiết bị: `POST /api/v1/alerts` (yêu cầu `X-API-Key`)

Hỗ trợ các `alert_type`: `OUTSIDE_SCHEDULE`, `POWER_EXCEEDED`, `DAILY_BUDGET_EXCEEDED`, `PZEM_ERROR`, `PZEM_RECOVERED`, `WIFI_CONNECTED`, `WIFI_DISCONNECTED` và `severity`: `INFO`, `WARNING`, `CRITICAL`. Chống ghi trùng theo `(device_id, event_id)`.

**Request:**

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

**Response (`201 Created` lần đầu, `200 OK` với `"duplicate": true` nếu trùng `event_id`):**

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

### 5. Truy vấn lịch sử cảnh báo: `GET /api/v1/history/alerts`

Hỗ trợ query params: `device_id`, `device_code`, `alert_type`, `severity`, `from_date`, `to_date`, `page` (mặc định `1`), `page_size` (mặc định `20`, tối đa `100`). Sắp xếp mới nhất trước.

**Response (`200 OK`):**

```json
{
  "success": true,
  "message": "Alert history retrieved successfully.",
  "data": {
    "items": [
      {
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
    ],
    "total": 1,
    "page": 1,
    "page_size": 20,
    "total_pages": 1
  }
}
```

### 6. Truy vấn lịch sử sự kiện: `GET /api/v1/history/events`

Hỗ trợ query params: `device_id`, `device_code`, `event_type`, `from_date`, `to_date`, `page`, `page_size`. Sắp xếp mới nhất trước.

**Response (`200 OK`):**

```json
{
  "success": true,
  "message": "Device event history retrieved successfully.",
  "data": {
    "items": [
      {
        "id": 1,
        "device_id": 1,
        "device_code": "SMART_PLUG_001",
        "event_id": "tg-msg-987654",
        "event_type": "RELAY_ON",
        "description": "Relay turned on via Telegram",
        "metadata": {
          "source": "telegram",
          "chat_id": 123456789
        },
        "occurred_at": "2026-12-07T09:30:00",
        "duplicate": false
      }
    ],
    "total": 1,
    "page": 1,
    "page_size": 20,
    "total_pages": 1
  }
}
```

### 7. Quản lý cấu hình thiết bị: `GET / PUT /api/v1/settings`

Quản lý ngưỡng công suất (`max_power` > 0, đơn vị W), ngân sách ngày (`daily_budget` >= 0, đơn vị VND/ngày), đơn giá điện (`electricity_price` >= 0, đơn vị VND/kWh) và thời gian cảnh báo liên tục (`continuous_alert_minutes` >= 0). Mặc định áp dụng cho `SMART_PLUG_001` nếu không truyền `device_id` hoặc `device_code`.

**`PUT /api/v1/settings` Request:**

```json
{
  "device_code": "SMART_PLUG_001",
  "max_power": 2500.0,
  "daily_budget": 50000.0,
  "electricity_price": 3000.0,
  "continuous_alert_minutes": 120
}
```

### 8. Quản lý lịch hoạt động: `/api/v1/schedules`

Hỗ trợ `GET /api/v1/schedules`, `POST /api/v1/schedules`, `GET /api/v1/schedules/{id}`, `PUT /api/v1/schedules/{id}`, `DELETE /api/v1/schedules/{id}` và `PATCH /api/v1/schedules/{id}/toggle`. Hỗ trợ lịch qua đêm (`start_time > end_time`, ví dụ `22:00:00` -> `06:00:00`) và danh sách ngày hợp lệ (`MON`, `TUE`, `WED`, `THU`, `FRI`, `SAT`, `SUN`).

**`POST /api/v1/schedules` Request:**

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

### 9. Dashboard & Báo cáo thống kê điện năng

Tất cả các mốc ngày báo cáo sử dụng múi giờ `Asia/Ho_Chi_Minh`. Điện năng tiêu thụ được tính theo chênh lệch các lần đo liên tiếp (xử lý được trường hợp PZEM reset/reboot), không cộng trực tiếp chỉ số tích lũy và tự động đồng bộ idempotent vào `daily_statistics`.

- **`GET /api/v1/dashboard/overview`**: Trạng thái thiết bị, thông số đo mới nhất (`null` nếu chưa có) và tổng hợp hôm nay (`today_energy`, `today_cost`, `today_max_power`, `today_usage_seconds`, `today_activation_count`).
- **`GET /api/v1/reports/daily?date=YYYY-MM-DD`** & **`GET /api/v1/reports/yesterday`**
- **`GET /api/v1/reports/monthly?year=&month=`** (breakdown theo ngày)
- **`GET /api/v1/reports/quarterly?year=&quarter=`** (breakdown theo ngày)
- **`GET /api/v1/reports/yearly?year=`** (breakdown theo 12 tháng)
- **`GET /api/v1/reports/custom?from_date=&to_date=`** (breakdown theo ngày)
- **`GET /api/v1/reports/power?from_date=&to_date=`**: Chuỗi thời gian công suất/điện áp/dòng điện/điện năng.
- **`GET /api/v1/reports/usage?from_date=&to_date=`**: Thời gian sử dụng theo ngày (`usage_seconds`, `usage_hours`).
- **`GET /api/v1/reports/activations?from_date=&to_date=`**: Số lần bật Relay (`RELAY_ON`) theo ngày.

**Mẫu response `GET /api/v1/reports/daily`:**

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

### 10. Hướng dẫn Telegram Bot gọi API (Python `httpx`)

Quản lý ngưỡng công suất (`max_power` > 0, đơn vị W), ngân sách ngày (`daily_budget` >= 0, đơn vị VND/ngày), đơn giá điện (`electricity_price` >= 0, đơn vị VND/kWh) và thời gian cảnh báo liên tục (`continuous_alert_minutes` >= 0). Mặc định áp dụng cho `SMART_PLUG_001` nếu không truyền `device_id` hoặc `device_code`.

**`PUT /api/v1/settings` Request:**

```json
{
  "device_code": "SMART_PLUG_001",
  "max_power": 2500.0,
  "daily_budget": 50000.0,
  "electricity_price": 3000.0,
  "continuous_alert_minutes": 120
}
```

### 8. Quản lý lịch hoạt động: `/api/v1/schedules`

Hỗ trợ `GET /api/v1/schedules`, `POST /api/v1/schedules`, `GET /api/v1/schedules/{id}`, `PUT /api/v1/schedules/{id}`, `DELETE /api/v1/schedules/{id}` và `PATCH /api/v1/schedules/{id}/toggle`. Hỗ trợ lịch qua đêm (`start_time > end_time`, ví dụ `22:00:00` -> `06:00:00`) và danh sách ngày hợp lệ (`MON`, `TUE`, `WED`, `THU`, `FRI`, `SAT`, `SUN`).

**`POST /api/v1/schedules` Request:**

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

### 9. Dashboard & Báo cáo thống kê điện năng

Tất cả các mốc ngày báo cáo sử dụng múi giờ `Asia/Ho_Chi_Minh`. Điện năng tiêu thụ được tính theo chênh lệch các lần đo liên tiếp (xử lý được trường hợp PZEM reset/reboot), không cộng trực tiếp chỉ số tích lũy và tự động đồng bộ idempotent vào `daily_statistics`.

- **`GET /api/v1/dashboard/overview`**: Trạng thái thiết bị, thông số đo mới nhất (`null` nếu chưa có) và tổng hợp hôm nay (`today_energy`, `today_cost`, `today_max_power`, `today_usage_seconds`, `today_activation_count`).
- **`GET /api/v1/reports/daily?date=YYYY-MM-DD`** & **`GET /api/v1/reports/yesterday`**
- **`GET /api/v1/reports/monthly?year=&month=`** (breakdown theo ngày)
- **`GET /api/v1/reports/quarterly?year=&quarter=`** (breakdown theo ngày)
- **`GET /api/v1/reports/yearly?year=`** (breakdown theo 12 tháng)
- **`GET /api/v1/reports/custom?from_date=&to_date=`** (breakdown theo ngày)
- **`GET /api/v1/reports/power?from_date=&to_date=`**: Chuỗi thời gian công suất/điện áp/dòng điện/điện năng.
- **`GET /api/v1/reports/usage?from_date=&to_date=`**: Thời gian sử dụng theo ngày (`usage_seconds`, `usage_hours`).
- **`GET /api/v1/reports/activations?from_date=&to_date=`**: Số lần bật Relay (`RELAY_ON`) theo ngày.

**Mẫu response `GET /api/v1/reports/daily`:**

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

### 10. Hướng dẫn Telegram Bot gọi API (Python `httpx`)

```python
import httpx

BACKEND_URL = "http://localhost:8000/api/v1"
HEADERS = {"X-API-Key": "change_me_telegram_api_key"}

with httpx.Client(timeout=5.0) as client:
    client.post(
        f"{BACKEND_URL}/telemetry/readings",
        headers=HEADERS,
        json={
            "device_code": "SMART_PLUG_001",
            "voltage": 220.5,
            "current": 1.25,
            "power": 275.63,
            "energy": 12.345,
        },
    )
```

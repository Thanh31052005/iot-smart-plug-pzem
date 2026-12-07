# Integration Guide – IoT Smart Plug Backend

Tài liệu hướng dẫn cách ứng dụng bên ngoài (**Telegram Bot** bằng Python và **React Dashboard** bằng JavaScript/TypeScript) gọi REST API của Backend.

---

## 1. Cấu hình biến môi trường

Không hardcode URL hoặc API Key trong source code:

- **Telegram Bot (Python)**:
  - `IOT_BACKEND_URL=http://localhost:8000/api/v1`
  - `TELEGRAM_API_KEY=<giá_trị_khớp_với_backend_.env>`
- **React Dashboard (Vite/CRA)**:
  - `VITE_API_BASE_URL=http://localhost:8000/api/v1`

---

## 2. Tích hợp từ Telegram Bot (Python `requests`)

Các API ghi dữ liệu (`POST /telemetry/readings`, `POST /devices/status`, `POST /devices/events`, `POST /alerts`) **bắt buộc** truyền header `X-API-Key`.

```python
import os
import requests

BASE_URL = os.getenv("IOT_BACKEND_URL", "http://localhost:8000/api/v1")
API_KEY = os.environ["TELEGRAM_API_KEY"]

HEADERS = {
    "Content-Type": "application/json",
    "X-API-Key": API_KEY,
}


def send_power_reading(device_code: str, voltage: float, current: float, power: float, energy: float) -> dict:
    resp = requests.post(
        f"{BASE_URL}/telemetry/readings",
        headers=HEADERS,
        json={
            "device_code": device_code,
            "voltage": voltage,
            "current": current,
            "power": power,
            "energy": energy,
        },
        timeout=5,
    )
    resp.raise_for_status()
    return resp.json()


def update_device_status(device_code: str, relay: bool, wifi: bool, pzem: bool) -> dict:
    resp = requests.post(
        f"{BASE_URL}/devices/status",
        headers=HEADERS,
        json={
            "device_code": device_code,
            "relay_status": relay,
            "wifi_status": wifi,
            "pzem_status": pzem,
        },
        timeout=5,
    )
    resp.raise_for_status()
    return resp.json()


def send_device_event(device_code: str, event_type: str, event_id: str, description: str | None = None) -> dict:
    # Dùng event_id duy nhất để Backend tự động chống ghi trùng khi retry
    resp = requests.post(
        f"{BASE_URL}/devices/events",
        headers=HEADERS,
        json={
            "device_code": device_code,
            "event_type": event_type,
            "description": description,
            "event_id": event_id,
        },
        timeout=5,
    )
    resp.raise_for_status()
    return resp.json()


def send_alert(device_code: str, event_id: str, alert_type: str, severity: str, message: str) -> dict:
    resp = requests.post(
        f"{BASE_URL}/alerts",
        headers=HEADERS,
        json={
            "device_code": device_code,
            "event_id": event_id,
            "alert_type": alert_type,
            "severity": severity,
            "message": message,
        },
        timeout=5,
    )
    resp.raise_for_status()
    return resp.json()
```

### Khuyến nghị khi gọi từ Telegram Bot
1. Luôn đặt `timeout` (ví dụ `5` giây) để tránh treo luồng điều khiển Relay khi Backend tạm thời bận.
2. Luôn truyền `event_id` duy nhất cho `POST /devices/events` và `POST /alerts` để an toàn khi retry mạng.
3. Chỉ đọc `TELEGRAM_API_KEY` từ biến môi trường, không log giá trị header `X-API-Key`.

---

## 3. Tích hợp từ React Dashboard (JavaScript `fetch`)

```javascript
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";

async function apiRequest(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

  const payload = await response.json();
  if (!response.ok || payload.success === false) {
    throw new Error(payload.detail || payload.error || "API request failed");
  }
  return payload.data;
}

// 1. Lấy tổng quan Dashboard
export async function fetchDashboardOverview(deviceCode = "SMART_PLUG_001") {
  return apiRequest(`/dashboard/overview?device_code=${encodeURIComponent(deviceCode)}`);
}

// 2. Lấy báo cáo tháng
export async function fetchMonthlyReport(year, month, deviceCode = "SMART_PLUG_001") {
  return apiRequest(
    `/reports/monthly?year=${year}&month=${month}&device_code=${encodeURIComponent(deviceCode)}`
  );
}

// 3. Lấy lịch sử cảnh báo có phân trang
export async function fetchAlertsHistory({ deviceCode = "SMART_PLUG_001", page = 1, pageSize = 20 } = {}) {
  return apiRequest(
    `/history/alerts?device_code=${encodeURIComponent(deviceCode)}&page=${page}&page_size=${pageSize}`
  );
}

// 4. Cập nhật cấu hình thiết bị
export async function updateSettings(settingsPayload) {
  return apiRequest("/settings", {
    method: "PUT",
    body: JSON.stringify(settingsPayload),
  });
}

// 5. Bật/tắt lịch hoạt động
export async function toggleSchedule(scheduleId) {
  return apiRequest(`/schedules/${scheduleId}/toggle`, {
    method: "PATCH",
  });
}
```

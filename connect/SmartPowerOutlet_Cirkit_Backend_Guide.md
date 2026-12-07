# Smart Power Outlet – Cirkit Simulator + Local FastAPI Backend

This guide connects a Cirkit simulation to a FastAPI backend running in Docker on your Ubuntu laptop.

## Why a tunnel is needed

- In Cirkit, the virtual Wi-Fi network is `CirkitWifi` with an empty password.
- Cirkit can make outbound HTTP/HTTPS requests to public services.
- Your Docker backend at `localhost:8000` and your laptop's private LAN IP are not directly reachable from the cloud/browser simulator.
- A Cloudflare Quick Tunnel gives the local service a temporary public HTTPS URL. The tunnel URL changes when the Quick Tunnel is restarted.
- The provided Nginx gateway exposes only the ESP32 routes required by this firmware and requires `X-API-Key` on every exposed route. It does not publish `/docs`, `/openapi.json`, `/dashboard`, `/reports`, `/history`, or the rest of the API.

## 1. Start your backend

From the directory containing `docker-compose.yml`:

```bash
docker compose up -d --build
docker compose ps
curl -i http://127.0.0.1:8000/api/v1/health
```

The Compose file publishes the backend on host port 8000. Keep the MySQL and backend containers running.

## 2. Use one shared API key in three places

Generate a random key (or reuse the one you already generated):

```bash
openssl rand -hex 32
```

Set the same value in:

1. Backend `.env`:

```env
TELEGRAM_API_KEY=YOUR_RANDOM_KEY
```

2. Firmware `BACKEND_API_KEY`.
3. `iot-backend-ingress.conf`, replacing `PASTE_THE_SAME_TELEGRAM_API_KEY_HERE`.

Restart only the backend after editing `.env`:

```bash
docker compose up -d --force-recreate backend
```

Do not commit `.env`, the firmware with secrets, or the Nginx config containing the key to a public repository.

## 3. Start the restricted Nginx gateway

Copy `iot-backend-ingress.conf` to the same folder from which you will run Docker. Replace the map key placeholder as described above.

Run:

```bash
docker run --rm --name iot-public-ingress \
  -p 127.0.0.1:8081:8081 \
  --add-host=host.docker.internal:host-gateway \
  -v "$PWD/iot-backend-ingress.conf:/etc/nginx/nginx.conf:ro" \
  nginx:alpine
```

Leave this terminal running. This gateway listens only on the laptop loopback address, so it is not directly exposed on your LAN. Cloudflared on the same laptop will connect to it.

The proxy allows these methods/paths:

| Method | Path |
|---|---|
| POST | `/api/v1/telemetry/readings` |
| POST | `/api/v1/devices/status` |
| POST | `/api/v1/devices/events` |
| POST | `/api/v1/alerts` |
| GET, PUT | `/api/v1/settings` |
| GET | `/api/v1/schedules` |

Every allowed path must include the same `X-API-Key`. All other paths return 404; invalid/missing key returns 401. The settings/schedules endpoints are not authenticated by FastAPI in the supplied contract, so this extra Nginx check is important before publishing a tunnel.

Optional local proxy checks from another terminal:

```bash
# Should be 404 (health/docs are intentionally not published)
curl -i http://127.0.0.1:8081/api/v1/health

# Should be 401 without the key
curl -i http://127.0.0.1:8081/api/v1/settings?device_code=SMART_PLUG_001

# Should return a backend response with the key
curl -i -H "X-API-Key: YOUR_RANDOM_KEY" \
  "http://127.0.0.1:8081/api/v1/settings?device_code=SMART_PLUG_001"
```

## 4. Start a Cloudflare Quick Tunnel

Install `cloudflared` using Cloudflare's official instructions, then run in a second terminal:

```bash
cloudflared tunnel --url http://127.0.0.1:8081
```

The terminal prints a URL similar to:

```text
https://some-random-words.trycloudflare.com
```

Copy that URL. Quick Tunnels are temporary, intended for testing/development, and anyone who knows the URL can reach the published service. The Nginx path allow-list and X-API-Key gate above limit what can be reached. Do not use this Quick Tunnel setup as a production deployment.

## 5. Configure the Cirkit sketch

Open `SmartPowerOutlet_Backend.ino` and set:

```cpp
constexpr bool SIMULATION_MODE = true;       // fake PZEM readings
constexpr bool TELEGRAM_ENABLED = true;
constexpr bool BACKEND_ENABLED = true;
constexpr bool USE_CIRKIT_WIFI = true;        // connects to CirkitWifi

static const char CIRKIT_WIFI_SSID[] = "CirkitWifi";
static const char CIRKIT_WIFI_PASSWORD[] = "";

static const char BOT_TOKEN[] = "YOUR_TELEGRAM_BOT_TOKEN";
static const char AUTHORIZED_CHAT_ID[] = "YOUR_TELEGRAM_CHAT_ID";

static const char BACKEND_BASE_URL[] =
    "https://some-random-words.trycloudflare.com/api/v1";
static const char BACKEND_API_KEY[] = "YOUR_RANDOM_KEY";
static const char DEVICE_CODE[] = "SMART_PLUG_001";

constexpr bool BACKEND_TLS_INSECURE_FOR_CIRKIT_TEST = true;
constexpr bool BACKEND_CONFIG_VIA_KEYED_PROXY = true;
```

Replace the sample hostname with the actual Quick Tunnel URL (without a trailing slash before `/api/v1`). Keep the API key identical in `.env`, the sketch and Nginx config.

`BACKEND_TLS_INSECURE_FOR_CIRKIT_TEST=true` is only a temporary simulator convenience: HTTPS encryption is used but the ESP32 does not validate the tunnel certificate. Use a throwaway test API key, do not use this on a physical ESP32, and rotate the test key after the test. For real hardware use proper CA certificate validation or a trusted private/LAN deployment.

## 6. Verify and run

In Cirkit:

1. Select a board supported by the Cirkit simulator (the current Wi-Fi guide documents ESP32-S3 simulation).
2. Open Code, paste the updated firmware, and Verify.
3. Open Simulate and press Play.
4. Look for logs similar to:

```text
[WiFi] Connecting once to CirkitWifi
[WiFi] Connected. IP: ...
[BACKEND] Integration task started.
[BACKEND] Target: https://...trycloudflare.com/api/v1
```

Then check the local backend terminal / database and React dashboard. The firmware sends telemetry every 10 seconds, status every 30 seconds, and event/alert records when applicable. It also reads settings and schedules through the API; those GET/PUT calls carry `X-API-Key`, which Nginx checks before forwarding them.

## 7. Expected limitations

- Cirkit is a simulator. `SIMULATION_MODE=true` sends generated values (230 V, 0.4 A, 92 W when relay is on), not physical PZEM measurements.
- GPIO/relay simulation does not validate a real AC mains circuit.
- A Quick Tunnel URL changes after the tunnel stops/restarts; update `BACKEND_BASE_URL` and recompile the sketch.
- The public HTTPS URL is only for Cirkit test traffic. For a physical ESP32 on the same LAN as Docker, use `USE_CIRKIT_WIFI=false` and `http://<laptop-LAN-IP>:8000/api/v1` for local development. For production use HTTPS with CA verification.
- The current API contract does not include a dashboard-to-device command endpoint. Dashboard settings/schedules can be pulled, but instant ON/OFF from React needs a separate command API or MQTT/WebSocket channel.

/*
 * SMART POWER OUTLET V3 - BACKEND INTEGRATION
 * ESP32 + PZEM-004T V3 + Relay + Physical Button + Telegram Bot
 *
 * Features:
 * - Simulation mode and real PZEM mode
 * - Telegram Reply Keyboard (buttons) + slash-command fallback
 * - Remote relay ON/OFF and status
 * - Daily operating schedule with automatic ON/OFF and out-of-window protection
 * - Automatic power cut-off after sustained over-power condition
 * - Configurable auto-off timer OR manual-off mode with 2-hour reminders
 * - Continuous-use alert after 15 minutes, with configurable reminders
 * - High-power and daily-energy-budget alerts
 * - Sensor fault/recovery and Wi-Fi recovery notifications
 * - Daily / yesterday / monthly / quarterly / yearly reports
 * - Automatic daily/monthly/quarterly/yearly Telegram reports
 * - Alert history and highest-consumption day
 * - Estimated electricity cost using a configurable flat VND/kWh rate
 * - Persistent statistics/settings/history in ESP32 NVS (Preferences)
 * - NTP time in Vietnam UTC+7
 * - HTTPS Telegram Bot API with certificate validation
 * - FastAPI backend integration: telemetry, status, events, alerts
 * - Pull device settings and schedules from backend
 *
 * Libraries:
 * - ESP32 Arduino core 3.x (WiFi, WiFiClientSecure, HTTPClient, Preferences)
 * - ArduinoJson
 * - PZEM004Tv30
 * - TelegramCertificate.h (from Universal-Arduino-Telegram-Bot library package)
 *
 * IMPORTANT:
 * - SIMULATION_MODE=true uses mock readings; it does not measure actual electricity.
 * - TELEGRAM_ENABLED=true sends real Telegram messages over Wi-Fi.
 * - For Cirkit: use CirkitWifi + public HTTPS tunnel to a restricted ingestion proxy.
 * - For physical ESP32: use real Wi-Fi + private LAN backend IP + verified root CA.
 * - The AC mains schematic is not safety-certified. Never test mains on a breadboard.
 */

#include <Arduino.h>
#include <WiFi.h>
#include <esp_system.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <PZEM004Tv30.h>
#include <Preferences.h>
#include <TelegramCertificate.h>
#include <time.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

// =============================================================================
// 1. USER CONFIGURATION
// =============================================================================

// true = simulated 230V / 0.4A / 92W. false = read real PZEM-004T.
constexpr bool SIMULATION_MODE = true;

// Telegram remains real even when electrical measurements are simulated.
constexpr bool TELEGRAM_ENABLED = true;
constexpr bool SIMULATION_AUTO_START = false;
constexpr bool PRINT_SIMULATION_STATUS = true;
constexpr uint32_t SIMULATION_STATUS_INTERVAL_MS = 10000UL;

static const char CIRKIT_WIFI_SSID[] = "CirkitWifi";
static const char CIRKIT_WIFI_PASSWORD[] = "";
static const char REAL_WIFI_SSID[] = "YOUR_WIFI_SSID";
static const char REAL_WIFI_PASSWORD[] = "YOUR_WIFI_PASSWORD";

// Paste your private values here. Do not share these values publicly.
static const char BOT_TOKEN[] = "PASTE_BOT_TOKEN_HERE";
static const char AUTHORIZED_CHAT_ID[] = "PASTE_CHAT_ID_HERE";

// FastAPI backend. IMPORTANT: use the computer LAN IPv4, NOT localhost.
// Example: http://192.168.1.25:8000/api/v1
constexpr bool BACKEND_ENABLED = true;
// Cirkit simulator must use its virtual open Wi-Fi. A physical ESP32 must set this to false.
constexpr bool USE_CIRKIT_WIFI = true;
// Cirkit can reach public HTTPS endpoints, but not your laptop's private localhost/LAN directly.
// Put a restricted HTTPS tunnel URL here (see SmartPowerOutlet_Backend_SETUP.md).
static const char BACKEND_BASE_URL[] = "https://REPLACE_WITH_TRYCLOUDFLARE_HOST/api/v1";
static const char BACKEND_API_KEY[] = "PASTE_TELEGRAM_API_KEY_HERE";
static const char DEVICE_CODE[] = "SMART_PLUG_001";

// SECURITY: the temporary Cirkit tunnel test can skip CA verification only while USE_CIRKIT_WIFI=true.
// Do not use this setting on a physical ESP32. Production firmware must validate the server CA.
constexpr bool BACKEND_TLS_INSECURE_FOR_CIRKIT_TEST = true;
static const char BACKEND_ROOT_CA[] = "PASTE_TRUSTED_ROOT_CA_PEM_FOR_PHYSICAL_ESP32";

// GET/PUT settings and GET schedules are unauthenticated in FastAPI's current contract.
// This firmware sends X-API-Key on them and the supplied Nginx tunnel proxy must enforce it.
constexpr bool BACKEND_CONFIG_VIA_KEYED_PROXY = true;

constexpr uint32_t BACKEND_HTTP_TIMEOUT_MS = 5000UL;
constexpr uint32_t BACKEND_TELEMETRY_INTERVAL_MS = 10000UL;
constexpr uint32_t BACKEND_STATUS_INTERVAL_MS = 30000UL;
constexpr uint32_t BACKEND_SETTINGS_POLL_MS = 60000UL;
constexpr uint32_t BACKEND_SCHEDULES_POLL_MS = 30000UL;
constexpr uint8_t BACKEND_QUEUE_SIZE = 24;
constexpr uint8_t BACKEND_MAX_SCHEDULES = 8;
constexpr uint16_t BACKEND_JSON_CAPACITY = 4096;

constexpr bool SEND_TELEGRAM_BOOT_MESSAGE = true;

// =============================================================================
// 2. GPIO CONFIGURATION
// =============================================================================

constexpr int PIN_PZEM_RX = 16;  // ESP32 RX2 <- PZEM TX through suitable level shifter
constexpr int PIN_PZEM_TX = 17;  // ESP32 TX2 -> PZEM RX through suitable level shifter
constexpr int PIN_RELAY = 26;
constexpr int PIN_BUTTON = 27;   // Button connects GPIO27 to GND
constexpr int PIN_STATUS_LED = 2;
constexpr bool RELAY_ACTIVE_LOW = false;

// =============================================================================
// 3. MONITORING / NETWORK CONFIGURATION
// =============================================================================

constexpr float ACTIVE_POWER_THRESHOLD_W = 5.0f;
constexpr float ACTIVE_CURRENT_THRESHOLD_A = 0.03f;
constexpr uint32_t USAGE_ALERT_MINUTES = 15UL;
constexpr uint32_t LOAD_CONFIRM_MS = 30000UL;
constexpr uint32_t LOAD_STOP_CONFIRM_MS = 30000UL;
constexpr uint32_t MEASURE_INTERVAL_MS = 1500UL;
constexpr uint32_t WIFI_RETRY_MS = 10000UL;
constexpr uint32_t TELEGRAM_POLL_MS = 5000UL;
constexpr uint32_t TELEGRAM_HTTP_TIMEOUT_MS = 7000UL;
constexpr uint32_t TELEGRAM_TLS_HANDSHAKE_TIMEOUT_SECONDS = 10UL;
constexpr uint32_t BUTTON_DEBOUNCE_MS = 35UL;
constexpr uint32_t PERSIST_INTERVAL_MS = 60000UL; // Save important energy state at least every 60 seconds.
constexpr uint32_t POWER_LIMIT_CONFIRM_MS = 3000UL; // Confirm over-power for 3 seconds before cut-off.
constexpr uint32_t MANUAL_OFF_REMINDER_MS = 2UL * 60UL * 60UL * 1000UL; // Remind every 2 hours in manual mode.
constexpr uint32_t USAGE_REPEAT_INTERVAL_MS = 15UL * 60UL * 1000UL;
constexpr uint8_t ALERT_HISTORY_SIZE = 10;
constexpr uint8_t TELEGRAM_QUEUE_SIZE = 12;
constexpr size_t TELEGRAM_TEXT_MAX = 1000;

// Defaults; these can be changed in Telegram Settings and survive reboot.
constexpr float DEFAULT_POWER_LIMIT_W = 1000.0f;
constexpr float DEFAULT_DAILY_ENERGY_LIMIT_KWH = 0.0f;
constexpr float DEFAULT_TARIFF_VND_PER_KWH = 3000.0f; // estimate only, flat rate
constexpr bool DEFAULT_REPEAT_ALERTS = true;

// =============================================================================
// 4. TYPES / GLOBAL STATE
// =============================================================================

struct Readings {
  float voltage = NAN;
  float current = NAN;
  float power = NAN;
  float energy = NAN;
  float frequency = NAN;
  float powerFactor = NAN;
  bool valid = false;
};

struct PeriodStats {
  uint32_t key = 0;          // YYYYMMDD, YYYYMM, YYYYQ, or YYYY
  double energyKWh = 0.0;
  double estimatedCostVnd = 0.0;
  float maxPowerW = 0.0f;
  uint32_t runtimeSeconds = 0;
  uint32_t relayStarts = 0;
  uint32_t alertCount = 0;
};

struct AppSettings {
  float powerLimitW = DEFAULT_POWER_LIMIT_W;
  float dailyEnergyLimitKWh = DEFAULT_DAILY_ENERGY_LIMIT_KWH; // local optional kWh warning
  float dailyBudgetVnd = 50000.0f;                              // backend daily budget, VND/day
  float tariffVndPerKWh = DEFAULT_TARIFF_VND_PER_KWH;
  uint16_t continuousAlertMinutes = 15;
  bool repeatUsageAlerts = DEFAULT_REPEAT_ALERTS;

  // Daily schedule: outlet is allowed ON from start minute up to (but not including) end minute.
  bool scheduleEnabled = false;
  uint16_t scheduleStartMinute = 8U * 60U;
  uint16_t scheduleEndMinute = 22U * 60U;

  // When true, turn OFF after autoOffMinutes. When false, manual OFF is required and
  // the device reminds the user every 2 hours while the relay remains ON.
  bool autoOffEnabled = false;
  uint16_t autoOffMinutes = 60;
};

struct StatsSnapshot {
  PeriodStats day;
  PeriodStats month;
  PeriodStats quarter;
  PeriodStats year;
  PeriodStats previousDay;
  PeriodStats previousMonth;
  PeriodStats previousQuarter;
  PeriodStats previousYear;
  PeriodStats peakDay;
  Readings readings;
  AppSettings settings;
  bool relayOn;
  bool usageActive;
  uint32_t usageElapsedMs;
};

enum KeyboardMode : uint8_t {
  KEYBOARD_MAIN = 0,
  KEYBOARD_SETTINGS = 1,
  KEYBOARD_SCHEDULE = 2,
  KEYBOARD_SHUTOFF = 3
};
enum PendingSetting : uint8_t {
  PENDING_NONE = 0,
  PENDING_POWER_LIMIT,
  PENDING_DAILY_LIMIT,
  PENDING_TARIFF,
  PENDING_SCHEDULE_START,
  PENDING_SCHEDULE_END,
  PENDING_AUTO_OFF_MINUTES
};

struct OutgoingMessage {
  char text[TELEGRAM_TEXT_MAX];
  uint8_t keyboardMode;
};

struct BackendSchedule {
  uint32_t id = 0;
  uint16_t startMinute = 0;
  uint16_t endMinute = 0;
  uint8_t dayMask = 0; // bit 0=Sunday ... bit 6=Saturday
  bool enabled = false;
};

struct BackendWriteItem {
  char path[40];
  char body[1024];
};

Readings currentReadings;
AppSettings appSettings;

PeriodStats dayStats;
PeriodStats monthStats;
PeriodStats quarterStats;
PeriodStats yearStats;
PeriodStats previousDayStats;
PeriodStats previousMonthStats;
PeriodStats previousQuarterStats;
PeriodStats previousYearStats;
PeriodStats peakDayStats;

Preferences preferences;
Preferences telegramOffsetPreferences;
// Telegram Bot API update_id offset; restored from NVS by telegramTask().
int32_t lastTelegramUpdateId = 0;
WiFiClientSecure telegramClient;
PZEM004Tv30 pzem(Serial2, PIN_PZEM_RX, PIN_PZEM_TX);
QueueHandle_t telegramOutbox = nullptr;
QueueHandle_t backendOutbox = nullptr;

BackendSchedule backendSchedules[BACKEND_MAX_SCHEDULES];
uint8_t backendScheduleCount = 0;
bool backendScheduleCacheReady = false;
bool backendScheduleEnforced = false;
volatile bool backendSettingsDirty = false;
uint32_t backendBootId = 0;
uint32_t backendEventSequence = 0;
uint32_t lastBackendStatusMs = 0;
uint32_t lastBackendTelemetryMs = 0;
uint32_t lastBackendSettingsPollMs = 0;
uint32_t lastBackendSchedulesPollMs = 0;
bool backendLastRelayStatus = false;
bool backendLastPzemStatus = false;
bool backendLastWifiStatus = false;
bool backendInitialStatusSent = false;
bool networkStarted = false;

portMUX_TYPE stateMux = portMUX_INITIALIZER_UNLOCKED;

volatile bool relayOn = false;
volatile bool usageActive = false;
volatile uint32_t usageElapsedMs = 0;
volatile bool persistentDirty = false;

uint32_t lastMeasureMs = 0;
uint32_t lastWifiAttemptMs = 0;
bool wifiInitialBeginIssued = false;
uint32_t lastSimulationStatusMs = 0;
uint32_t lastPersistMs = 0;
uint32_t aboveSinceMs = 0;
uint32_t belowSinceMs = 0;
uint32_t sessionStartMs = 0;
uint32_t lastUsageAlertMs = 0;
uint32_t runtimeRemainderMs = 0;
uint32_t lastSensorPollMs = 0;

bool aboveCandidate = false;
bool belowCandidate = false;
bool usageAlertSent = false;
bool highPowerLatched = false;
bool dailyBudgetAlertSent = false;
bool dailyEnergyLimitAlertSent = false;
bool previouslyHadValidReading = false;

// Relay timing / shutdown policy state. The relay always boots OFF.
uint32_t relayOnSinceMs = 0;
time_t relayOnSinceEpoch = 0;
uint32_t autoOffDeadlineMs = 0;
time_t autoOffDeadlineEpoch = 0;
uint32_t lastManualReminderMs = 0;
bool manualReminderSent = false;

// Schedule edge tracking and protective latches.
bool scheduleStateInitialized = false;
bool previousScheduleAllowed = false;
bool outsideScheduleLoadLatched = false;
bool powerLimitCandidate = false;
uint32_t powerLimitSinceMs = 0;
bool sensorErrorLatched = false;
uint32_t sensorBootMs = 0;
bool previousWiFiConnected = false;
bool wifiOutagePending = false;
bool calendarInitialized = false;
bool relayStartedBeforeCalendar = false;

// Energy-meter baselines.
double simulatedEnergyKWh = 0.0;
double lastPzemEnergyKWh = 0.0;
bool pzemBaselineReady = false;

// Automatic report de-duplication keys.
uint32_t dailyReportSentKey = 0;
uint32_t monthlyReportSentKey = 0;
uint32_t quarterlyReportSentKey = 0;
uint32_t yearlyReportSentKey = 0;

// Small persistent ring buffer of recent alerts.
char alertHistory[ALERT_HISTORY_SIZE][128] = {};
uint8_t alertHistoryNext = 0;
uint8_t alertHistoryCount = 0;

// =============================================================================
// 5. FUNCTION DECLARATIONS
// =============================================================================

void setRelay(bool on);
void updateMeasurements();
void updateUsageSession(bool loadActive, uint32_t now);
void updateCalendarKeys();
void checkThresholdAlerts();
void evaluateOperatingSchedule();
void enforceShutdownPolicy();
void handleButton();
void handleMockConsole();
void maintainWiFi();
void persistData(bool force = false);
void telegramTask(void *parameter);
void processTelegramText(const String &chatId, String text);
void processTelegramCommand(const String &chatId, const String &command);
void backendTask(void *parameter);
void backendQueueEvent(const char *eventType, const String &description);
void backendQueueAlert(const char *alertType, const char *severity,
                       const String &message, float value = NAN, float threshold = NAN);
void backendMarkSettingsDirty();

bool telegramConfigurationReady();
bool backendConfigurationReady();
bool systemTimeReady();
bool getLocalTimeSafe(struct tm &timeInfo);
bool telegramHttpRequest(const String &method, const String &endpoint,
                         const String &requestBody, String &responseBody);
bool sendTelegramMessage(const String &chatId, const String &message,
                         KeyboardMode keyboardMode = KEYBOARD_MAIN);
bool pollTelegramUpdates();
bool backendHttpRequest(const String &method, const String &path,
                        const String &requestBody, String &responseBody,
                        bool authenticated);
bool backendFetchSettings();
bool backendFetchSchedules();
bool backendSendTelemetry();
bool backendSendDeviceStatus();
bool backendSendQueuedWrite(const BackendWriteItem &item);
bool isWithinBackendSchedules(const struct tm &timeInfo);
bool enqueueTelegramMessage(const String &message,
                            KeyboardMode keyboardMode = KEYBOARD_MAIN);

String formatValue(float value, uint8_t digits, const char *unit);
String formatCost(double value);
String formatDuration(uint32_t seconds);
String formatDayKey(uint32_t key);
String formatMonthKey(uint32_t key);
String formatQuarterKey(uint32_t key);
String formatYearKey(uint32_t key);
String statusText();
String alertHistoryText();
String settingsText();
String scheduleText();
String shutoffText();
String reportText(const String &title, const String &periodLabel,
                  const PeriodStats &stats, const AppSettings &settings);
String todayReportText();
String yesterdayReportText();
String monthReportText();
String quarterReportText();
String yearReportText();
String topReportText();

StatsSnapshot getStatsSnapshot();
AppSettings getSettingsSnapshot();
Readings getReadingsSnapshot();
bool getRelayState();
bool getUsageState(uint32_t &elapsedMs);
void addAlert(const String &title, const String &detail);
void addEnergyToStats(double deltaKWh, uint32_t elapsedMs,
                      float powerW, bool loadActive);
bool isWithinOperatingSchedule(const AppSettings &settings, const struct tm &timeInfo);
bool requestRelayOn(const String &source, String &reason);
bool parseTimeOfDay(String input, uint16_t &minuteOfDay);
void applyAutoOffTimerFromNow();

// =============================================================================
// 6. THREAD-SAFE SNAPSHOTS / SMALL UTILITIES
// =============================================================================

StatsSnapshot getStatsSnapshot() {
  StatsSnapshot snapshot;
  portENTER_CRITICAL(&stateMux);
  snapshot.day = dayStats;
  snapshot.month = monthStats;
  snapshot.quarter = quarterStats;
  snapshot.year = yearStats;
  snapshot.previousDay = previousDayStats;
  snapshot.previousMonth = previousMonthStats;
  snapshot.previousQuarter = previousQuarterStats;
  snapshot.previousYear = previousYearStats;
  snapshot.peakDay = peakDayStats;
  snapshot.readings = currentReadings;
  snapshot.settings = appSettings;
  snapshot.relayOn = relayOn;
  snapshot.usageActive = usageActive;
  snapshot.usageElapsedMs = usageElapsedMs;
  portEXIT_CRITICAL(&stateMux);
  return snapshot;
}

AppSettings getSettingsSnapshot() {
  AppSettings snapshot;
  portENTER_CRITICAL(&stateMux);
  snapshot = appSettings;
  portEXIT_CRITICAL(&stateMux);
  return snapshot;
}

Readings getReadingsSnapshot() {
  Readings snapshot;
  portENTER_CRITICAL(&stateMux);
  snapshot = currentReadings;
  portEXIT_CRITICAL(&stateMux);
  return snapshot;
}

bool getRelayState() {
  bool value;
  portENTER_CRITICAL(&stateMux);
  value = relayOn;
  portEXIT_CRITICAL(&stateMux);
  return value;
}

bool getUsageState(uint32_t &elapsedMs) {
  bool active;
  portENTER_CRITICAL(&stateMux);
  active = usageActive;
  elapsedMs = usageElapsedMs;
  portEXIT_CRITICAL(&stateMux);
  return active;
}

bool getLocalTimeSafe(struct tm &timeInfo) {
  const time_t now = time(nullptr);
  if (now < 1700000000) return false;
  return localtime_r(&now, &timeInfo) != nullptr;
}

bool systemTimeReady() {
  return time(nullptr) > 1700000000;
}

uint32_t makeDayKey(const struct tm &t) {
  return static_cast<uint32_t>((t.tm_year + 1900) * 10000 +
                               (t.tm_mon + 1) * 100 + t.tm_mday);
}

uint32_t makeMonthKey(const struct tm &t) {
  return static_cast<uint32_t>((t.tm_year + 1900) * 100 + (t.tm_mon + 1));
}

uint32_t makeQuarterKey(const struct tm &t) {
  const uint32_t quarter = static_cast<uint32_t>((t.tm_mon / 3) + 1);
  return static_cast<uint32_t>((t.tm_year + 1900) * 10 + quarter);
}

uint32_t makeYearKey(const struct tm &t) {
  return static_cast<uint32_t>(t.tm_year + 1900);
}

String formatValue(float value, uint8_t digits, const char *unit) {
  if (!isfinite(value)) return String("N/A");
  return String(value, static_cast<unsigned int>(digits)) + unit;
}

String formatCost(double value) {
  if (!isfinite(value) || value < 0.0) value = 0.0;
  return String(value, 0) + " VND";
}

String formatDuration(uint32_t seconds) {
  const uint32_t hours = seconds / 3600UL;
  const uint32_t minutes = (seconds % 3600UL) / 60UL;
  String result = String(hours) + " gio " + String(minutes) + " phut";
  return result;
}

String formatDayKey(uint32_t key) {
  if (key == 0) return "N/A";
  char buffer[16];
  snprintf(buffer, sizeof(buffer), "%04lu-%02lu-%02lu",
           static_cast<unsigned long>(key / 10000UL),
           static_cast<unsigned long>((key / 100UL) % 100UL),
           static_cast<unsigned long>(key % 100UL));
  return String(buffer);
}

String formatMonthKey(uint32_t key) {
  if (key == 0) return "N/A";
  char buffer[12];
  snprintf(buffer, sizeof(buffer), "%04lu-%02lu",
           static_cast<unsigned long>(key / 100UL),
           static_cast<unsigned long>(key % 100UL));
  return String(buffer);
}

String formatQuarterKey(uint32_t key) {
  if (key == 0) return "N/A";
  const uint32_t year = key / 10UL;
  const uint32_t quarter = key % 10UL;
  return "Q" + String(quarter) + "/" + String(year);
}

String formatYearKey(uint32_t key) {
  return key == 0 ? String("N/A") : String(key);
}

String formatClockTime(uint16_t minuteOfDay) {
  char buffer[6];
  snprintf(buffer, sizeof(buffer), "%02u:%02u",
           static_cast<unsigned int>(minuteOfDay / 60U),
           static_cast<unsigned int>(minuteOfDay % 60U));
  return String(buffer);
}

bool parseTimeOfDay(String input, uint16_t &minuteOfDay) {
  input.trim();
  const int separator = input.indexOf(':');
  if (separator < 1 || separator != input.lastIndexOf(':')) return false;
  const String hourText = input.substring(0, separator);
  const String minuteText = input.substring(separator + 1);
  if (hourText.length() < 1 || hourText.length() > 2 || minuteText.length() != 2) return false;
  for (size_t i = 0; i < hourText.length(); ++i) if (!isDigit(hourText[i])) return false;
  for (size_t i = 0; i < minuteText.length(); ++i) if (!isDigit(minuteText[i])) return false;
  const int hour = hourText.toInt();
  const int minute = minuteText.toInt();
  if (hour < 0 || hour > 23 || minute < 0 || minute > 59) return false;
  minuteOfDay = static_cast<uint16_t>(hour * 60 + minute);
  return true;
}

bool isWithinBackendSchedules(const struct tm &timeInfo) {
  BackendSchedule schedules[BACKEND_MAX_SCHEDULES];
  uint8_t count = 0;
  bool enforced = false;
  portENTER_CRITICAL(&stateMux);
  count = backendScheduleCount;
  enforced = backendScheduleEnforced;
  memcpy(schedules, backendSchedules, sizeof(schedules));
  portEXIT_CRITICAL(&stateMux);

  if (!enforced || count == 0) return true;
  const uint16_t nowMinute = static_cast<uint16_t>(timeInfo.tm_hour * 60 + timeInfo.tm_min);
  const uint8_t todayBit = static_cast<uint8_t>(1U << timeInfo.tm_wday);
  const uint8_t yesterday = static_cast<uint8_t>((timeInfo.tm_wday + 6) % 7);
  const uint8_t yesterdayBit = static_cast<uint8_t>(1U << yesterday);

  for (uint8_t i = 0; i < count; ++i) {
    const BackendSchedule &schedule = schedules[i];
    if (!schedule.enabled || schedule.startMinute == schedule.endMinute) continue;
    if (schedule.startMinute < schedule.endMinute) {
      if ((schedule.dayMask & todayBit) != 0 &&
          nowMinute >= schedule.startMinute && nowMinute < schedule.endMinute) return true;
    } else {
      // Overnight schedule: late part belongs to start day; early part belongs to previous day.
      if ((schedule.dayMask & todayBit) != 0 && nowMinute >= schedule.startMinute) return true;
      if ((schedule.dayMask & yesterdayBit) != 0 && nowMinute < schedule.endMinute) return true;
    }
  }
  return false;
}

bool isWithinOperatingSchedule(const AppSettings &settings, const struct tm &timeInfo) {
  bool remoteReady = false;
  bool remoteEnforced = false;
  portENTER_CRITICAL(&stateMux);
  remoteReady = backendScheduleCacheReady;
  remoteEnforced = backendScheduleEnforced;
  portEXIT_CRITICAL(&stateMux);

  if (remoteReady) {
    // A successful empty/disabled backend schedule list means unrestricted operation.
    if (!remoteEnforced) return true;
    return isWithinBackendSchedules(timeInfo);
  }

  if (!settings.scheduleEnabled) return true;
  if (settings.scheduleStartMinute == settings.scheduleEndMinute) return false;
  const uint16_t nowMinute = static_cast<uint16_t>(timeInfo.tm_hour * 60 + timeInfo.tm_min);
  if (settings.scheduleStartMinute < settings.scheduleEndMinute) {
    return nowMinute >= settings.scheduleStartMinute && nowMinute < settings.scheduleEndMinute;
  }
  return nowMinute >= settings.scheduleStartMinute || nowMinute < settings.scheduleEndMinute;
}

bool requestRelayOn(const String &source, String &reason) {
  const AppSettings settings = getSettingsSnapshot();
  bool remoteReady = false;
  bool remoteEnforced = false;
  portENTER_CRITICAL(&stateMux);
  remoteReady = backendScheduleCacheReady;
  remoteEnforced = backendScheduleEnforced;
  portEXIT_CRITICAL(&stateMux);
  const bool scheduleActive = remoteReady ? remoteEnforced : settings.scheduleEnabled;

  if (scheduleActive) {
    struct tm localTime;
    if (!getLocalTimeSafe(localTime)) {
      reason = "Lich hoat dong dang duoc ap dung nhung ESP32 chua dong bo gio NTP. Tam thoi khong cho phep bat de tranh bat sai khung gio.";
      return false;
    }
    if (!isWithinOperatingSchedule(settings, localTime)) {
      if (remoteReady) {
        reason = "Ngoai tat ca khung gio duoc phep theo lich Backend. Lenh bat tu " + source + " da bi tu choi.";
      } else {
        reason = "Ngoai khung gio duoc phep. Lich: " + formatClockTime(settings.scheduleStartMinute) +
                 " - " + formatClockTime(settings.scheduleEndMinute) + ". Lenh bat tu " + source + " da bi tu choi.";
      }
      return false;
    }
  }
  setRelay(true);
  reason = "Da bat o cam.";
  return true;
}

void applyAutoOffTimerFromNow() {
  if (!getRelayState()) return;
  const AppSettings settings = getSettingsSnapshot();
  if (!settings.autoOffEnabled) {
    autoOffDeadlineMs = 0;
    autoOffDeadlineEpoch = 0;
    return;
  }
  autoOffDeadlineMs = millis() + static_cast<uint32_t>(settings.autoOffMinutes) * 60000UL;
  const time_t nowEpoch = time(nullptr);
  autoOffDeadlineEpoch = (nowEpoch > 1700000000)
      ? nowEpoch + static_cast<time_t>(settings.autoOffMinutes) * 60
      : 0;
}

// =============================================================================
// 7. RELAY / TELEGRAM QUEUE
// =============================================================================

void setRelay(bool on) {
  bool changed = false;
  portENTER_CRITICAL(&stateMux);
  if (relayOn != on) {
    relayOn = on;
    changed = true;
    if (on) {
      if (calendarInitialized) {
        dayStats.relayStarts++;
        monthStats.relayStarts++;
        quarterStats.relayStarts++;
        yearStats.relayStarts++;
      } else {
        relayStartedBeforeCalendar = true;
      }
    }
  }
  const uint8_t onLevel = RELAY_ACTIVE_LOW ? LOW : HIGH;
  const uint8_t offLevel = RELAY_ACTIVE_LOW ? HIGH : LOW;
  digitalWrite(PIN_RELAY, on ? onLevel : offLevel);
  digitalWrite(PIN_STATUS_LED, on ? HIGH : LOW);
  portEXIT_CRITICAL(&stateMux);

  if (changed) {
    const uint32_t nowMs = millis();
    if (on) {
      relayOnSinceMs = nowMs;
      powerLimitCandidate = false;
      highPowerLatched = false;
      const time_t nowEpoch = time(nullptr);
      relayOnSinceEpoch = (nowEpoch > 1700000000) ? nowEpoch : 0;
      lastManualReminderMs = nowMs;
      manualReminderSent = false;
      applyAutoOffTimerFromNow();
    } else {
      relayOnSinceMs = 0;
      relayOnSinceEpoch = 0;
      autoOffDeadlineMs = 0;
      autoOffDeadlineEpoch = 0;
      lastManualReminderMs = 0;
      manualReminderSent = false;
    }
    persistentDirty = true;
    backendQueueEvent(on ? "RELAY_ON" : "RELAY_OFF", on ? "Relay switched ON" : "Relay switched OFF");
  }
}

bool enqueueTelegramMessage(const String &message, KeyboardMode keyboardMode) {
  if (!TELEGRAM_ENABLED || telegramOutbox == nullptr) return false;
  OutgoingMessage outgoing{};
  strlcpy(outgoing.text, message.c_str(), sizeof(outgoing.text));
  outgoing.keyboardMode = static_cast<uint8_t>(keyboardMode);
  if (xQueueSend(telegramOutbox, &outgoing, 0) != pdTRUE) {
    Serial.println("[TELEGRAM] Outbox full; message could not be queued.");
    return false;
  }
  return true;
}

// =============================================================================
// 8. STATUS / REPORT GENERATION
// =============================================================================

String statusText() {
  const StatsSnapshot s = getStatsSnapshot();
  String message;
  message.reserve(550);
  message = "SMART POWER OUTLET - TRANG THAI\n\n";
  message += "O cam: "; message += s.relayOn ? "DANG BAT" : "DANG TAT";
  message += "\nDien ap: " + formatValue(s.readings.voltage, 1, " V");
  message += "\nDong dien: " + formatValue(s.readings.current, 3, " A");
  message += "\nCong suat: " + formatValue(s.readings.power, 1, " W");
  message += "\nDien nang dong ho: " + formatValue(s.readings.energy, 3, " kWh");
  message += "\nTan so: " + formatValue(s.readings.frequency, 1, " Hz");
  message += "\nHe so cong suat: " + formatValue(s.readings.powerFactor, 2, "");
  message += "\nSu dung lien tuc: ";
  if (s.usageActive) message += String(s.usageElapsedMs / 60000UL) + " phut";
  else message += "chua xac nhan";
  message += "\nDien nang hom nay: " + String(s.day.energyKWh, 3) + " kWh";
  message += "\nChi phi hom nay: " + formatCost(s.day.estimatedCostVnd);
  message += "\nNgan sach/ngay: " + formatCost(s.settings.dailyBudgetVnd);
  const AppSettings settings = s.settings;
  message += "\nLich hoat dong: ";
  if (!settings.scheduleEnabled) message += "TAT";
  else message += formatClockTime(settings.scheduleStartMinute) + " - " + formatClockTime(settings.scheduleEndMinute);
  message += "\nChe do tat: ";
  message += settings.autoOffEnabled ? ("Tu tat sau " + String(settings.autoOffMinutes) + " phut") : "Tat thu cong (nhac moi 2 gio)";
  if (s.relayOn && settings.autoOffEnabled) {
    if (autoOffDeadlineEpoch > 0 && systemTimeReady()) {
      const time_t remaining = autoOffDeadlineEpoch - time(nullptr);
      message += "\nCon lai den khi tu tat: " + String(remaining > 0 ? static_cast<long>(remaining / 60) : 0) + " phut";
    } else if (autoOffDeadlineMs != 0) {
      const int32_t remainingMs = static_cast<int32_t>(autoOffDeadlineMs - millis());
      message += "\nCon lai den khi tu tat: " + String(remainingMs > 0 ? remainingMs / 60000 : 0) + " phut";
    }
  }
  message += "\nWi-Fi: "; message += WiFi.status() == WL_CONNECTED ? "Connected" : "Disconnected";
  message += "\nCam bien: "; message += s.readings.valid ? "Binh thuong" : "Loi/khong co du lieu";
  message += SIMULATION_MODE ? "\nChe do: GIA LAP" : "\nChe do: PZEM THAT";
  return message;
}

String reportText(const String &title, const String &periodLabel,
                  const PeriodStats &stats, const AppSettings &settings) {
  String message;
  message.reserve(480);
  message = title + "\n";
  message += "Ky: " + periodLabel + "\n\n";
  message += "Dien nang tieu thu: " + String(stats.energyKWh, 3) + " kWh\n";
  message += "Cong suat cao nhat: " + String(stats.maxPowerW, 1) + " W\n";
  message += "Thoi gian co tai: " + formatDuration(stats.runtimeSeconds) + "\n";
  message += "So lan bat o cam: " + String(stats.relayStarts) + "\n";
  message += "So canh bao: " + String(stats.alertCount) + "\n";
  message += "Chi phi uoc tinh: " + formatCost(stats.estimatedCostVnd) + "\n\n";
  message += "Don gia hien tai: " + String(settings.tariffVndPerKWh, 0) + " VND/kWh\n";
  message += "Chi phi duoc cong don theo don gia tai thoi diem ghi nhan. Day la uoc tinh, khong phai hoa don dien bac thang.";
  if (SIMULATION_MODE) message += "\n\n[DU LIEU DIEN DANG GIA LAP]";
  return message;
}

String todayReportText() {
  const StatsSnapshot s = getStatsSnapshot();
  return reportText("BAO CAO DIEN NANG HOM NAY", formatDayKey(s.day.key), s.day, s.settings);
}

String yesterdayReportText() {
  const StatsSnapshot s = getStatsSnapshot();
  struct tm t;
  if (!getLocalTimeSafe(t)) return "Chua dong bo thoi gian NTP.";
  t.tm_mday -= 1;
  mktime(&t);
  const uint32_t expectedKey = makeDayKey(t);
  if (s.previousDay.key != expectedKey) {
    return "Chua co du lieu luu cho ngay hom qua (" + formatDayKey(expectedKey) + ").";
  }
  return reportText("BAO CAO DIEN NANG HOM QUA", formatDayKey(s.previousDay.key),
                    s.previousDay, s.settings);
}

String monthReportText() {
  const StatsSnapshot s = getStatsSnapshot();
  return reportText("BAO CAO DIEN NANG THANG", formatMonthKey(s.month.key),
                    s.month, s.settings);
}

String quarterReportText() {
  const StatsSnapshot s = getStatsSnapshot();
  return reportText("BAO CAO DIEN NANG QUY", formatQuarterKey(s.quarter.key),
                    s.quarter, s.settings);
}

String yearReportText() {
  const StatsSnapshot s = getStatsSnapshot();
  return reportText("BAO CAO DIEN NANG NAM", formatYearKey(s.year.key),
                    s.year, s.settings);
}

String topReportText() {
  const StatsSnapshot s = getStatsSnapshot();
  if (s.peakDay.key == 0) return "Chua co du lieu de xac dinh ngay tieu thu cao nhat.";
  String message = "KY LUC TIEU THU DIEN\n\n";
  message += "Ngay: " + formatDayKey(s.peakDay.key) + "\n";
  message += "Dien nang: " + String(s.peakDay.energyKWh, 3) + " kWh\n";
  message += "Cong suat cao nhat: " + String(s.peakDay.maxPowerW, 1) + " W\n";
  message += "Chi phi uoc tinh: " + formatCost(s.peakDay.estimatedCostVnd);
  if (SIMULATION_MODE) message += "\n\n[DU LIEU GIA LAP]";
  return message;
}

String settingsText() {
  const AppSettings s = getSettingsSnapshot();
  String message = "CAI DAT SMART POWER OUTLET\n\n";
  message += "Nguong qua cong suat (tu ngat): " + String(s.powerLimitW, 1) + " W\n";
  message += "Ngan sach dien/ngay: " + String(s.dailyBudgetVnd, 0) + " VND\n";
  message += "Don gia uoc tinh: " + String(s.tariffVndPerKWh, 0) + " VND/kWh\n";
  message += "Canh bao hoat dong lien tuc: " + String(s.continuousAlertMinutes) + " phut\n";
  message += "Nhac lap lai moi 15 phut: ";
  message += s.repeatUsageAlerts ? "BAT" : "TAT";
  message += "\nLich hoat dong: ";
  message += s.scheduleEnabled ? (formatClockTime(s.scheduleStartMinute) + " - " + formatClockTime(s.scheduleEndMinute)) : "TAT";
  message += "\nChe do tat: ";
  message += s.autoOffEnabled ? ("Tu tat sau " + String(s.autoOffMinutes) + " phut") : "Tat thu cong, nhac moi 2 gio";
  message += "\n\nChon nut de thay doi.";
  return message;
}

String scheduleText() {
  const AppSettings s = getSettingsSnapshot();
  String message = "LICH HOAT DONG HANG NGAY\n\n";
  message += "Trang thai: "; message += s.scheduleEnabled ? "DANG BAT" : "DANG TAT";
  message += "\nGio bat: " + formatClockTime(s.scheduleStartMinute);
  message += "\nGio tat: " + formatClockTime(s.scheduleEndMinute);
  message += "\n\nTrong khung gio nay, o cam duoc phep bat va se tu bat khi buoc vao khung gio. Het khung gio se tu tat.";
  message += "\nNgoai khung gio, lenh bat thu cong bi chan. Neu phat hien dong dien tieu thu ngoai lich, he thong se tu ngat va gui canh bao.";
  message += "\n\nLich qua dem duoc ho tro, vi du 22:00 den 06:00.";
  return message;
}

String shutoffText() {
  const AppSettings s = getSettingsSnapshot();
  String message = "CHE DO TAT O CAM\n\n";
  if (s.autoOffEnabled) {
    message += "Che do hien tai: TU DONG TAT\n";
    message += "Thoi gian: " + String(s.autoOffMinutes) + " phut sau khi bat o cam.";
  } else {
    message += "Che do hien tai: TAT THU CONG\n";
    message += "Neu o cam van ON sau 2 gio, bot se nhac ban tat. Neu van chua tat, bot nhac lai moi 2 gio.";
  }
  message += "\n\nChon mot moc thoi gian hoac nhap so phut tuy chinh.";
  return message;
}

String alertHistoryText() {
  char copied[ALERT_HISTORY_SIZE][128] = {};
  uint8_t count;
  uint8_t next;
  portENTER_CRITICAL(&stateMux);
  count = alertHistoryCount;
  next = alertHistoryNext;
  memcpy(copied, alertHistory, sizeof(copied));
  portEXIT_CRITICAL(&stateMux);

  if (count == 0) return "CHUA CO LICH SU CANH BAO.";
  String message = "LICH SU CANH BAO (10 SU KIEN GAN NHAT)\n\n";
  const uint8_t start = (count < ALERT_HISTORY_SIZE) ? 0 : next;
  for (uint8_t i = 0; i < count; ++i) {
    const uint8_t index = static_cast<uint8_t>((start + i) % ALERT_HISTORY_SIZE);
    message += String(i + 1) + ". " + String(copied[index]) + "\n";
  }
  return message;
}

// =============================================================================
// 9. ALERT HISTORY / ENERGY AGGREGATION
// =============================================================================

String currentTimestamp() {
  struct tm t;
  if (!getLocalTimeSafe(t)) return String("Time not synchronized");
  char buffer[24];
  strftime(buffer, sizeof(buffer), "%Y-%m-%d %H:%M:%S", &t);
  return String(buffer);
}

void addAlert(const String &title, const String &detail) {
  const String timestamp = currentTimestamp();
  const String historyRecord = timestamp + " | " + title;

  portENTER_CRITICAL(&stateMux);
  dayStats.alertCount++;
  monthStats.alertCount++;
  quarterStats.alertCount++;
  yearStats.alertCount++;
  strlcpy(alertHistory[alertHistoryNext], historyRecord.c_str(), sizeof(alertHistory[alertHistoryNext]));
  alertHistoryNext = static_cast<uint8_t>((alertHistoryNext + 1) % ALERT_HISTORY_SIZE);
  if (alertHistoryCount < ALERT_HISTORY_SIZE) alertHistoryCount++;
  portEXIT_CRITICAL(&stateMux);

  persistentDirty = true;
  String message = "CANH BAO SMART POWER OUTLET\n\n";
  message += title + "\n";
  if (detail.length() > 0) message += "\n" + detail + "\n";
  message += "\nThoi gian: " + timestamp;
  if (SIMULATION_MODE) message += "\n\n[DU LIEU DIEN GIA LAP]";
  enqueueTelegramMessage(message, KEYBOARD_MAIN);

  // Map only alert types explicitly supported by the supplied backend contract.
  if (title.indexOf("TU NGAT DO VUOT NGUONG CONG SUAT") >= 0) {
    backendQueueAlert("POWER_EXCEEDED", "CRITICAL", title + ": " + detail);
  } else if (title == "DAILY_BUDGET_EXCEEDED") {
    backendQueueAlert("DAILY_BUDGET_EXCEEDED", "WARNING", detail);
  } else if (title.indexOf("NGOAI KHUNG GIO") >= 0 ||
             title.indexOf("DONG DIEN NGOAI KHUNG GIO") >= 0 ||
             title.indexOf("PHAT HIEN DONG DIEN NGOAI KHUNG GIO") >= 0 ||
             title.indexOf("HET GIO") >= 0 || title.indexOf("HET KHUNG GIO") >= 0) {
    backendQueueAlert("OUTSIDE_SCHEDULE", "CRITICAL", title + ": " + detail);
    backendQueueEvent("OUTSIDE_SCHEDULE", title + ": " + detail);
  } else if (title.indexOf("LOI CAM BIEN PZEM") >= 0) {
    backendQueueAlert("PZEM_ERROR", "WARNING", detail);
    backendQueueEvent("PZEM_ERROR", detail);
  } else if (title.indexOf("CAM BIEN PZEM HOAT DONG TRO LAI") >= 0) {
    backendQueueAlert("PZEM_RECOVERED", "INFO", detail);
    backendQueueEvent("PZEM_RECOVERED", detail);
  } else if (title.indexOf("KET NOI WI-FI DA KHOI PHUC") >= 0) {
    backendQueueAlert("WIFI_CONNECTED", "INFO", detail);
    backendQueueEvent("WIFI_CONNECTED", detail);
  }

  Serial.print("[ALERT] ");
  Serial.println(title);
}

void addEnergyToStats(double deltaKWh, uint32_t elapsedMs,
                      float powerW, bool loadActive) {
  (void)elapsedMs;
  (void)loadActive;
  if (deltaKWh <= 0.0 && powerW <= 0.0f) return;
  const AppSettings currentSettings = getSettingsSnapshot();
  const double costDeltaVnd = deltaKWh > 0.0
                                ? deltaKWh * currentSettings.tariffVndPerKWh
                                : 0.0;

  portENTER_CRITICAL(&stateMux);
  PeriodStats *periods[] = {&dayStats, &monthStats, &quarterStats, &yearStats};
  for (PeriodStats *period : periods) {
    if (deltaKWh > 0.0) {
      period->energyKWh += deltaKWh;
      period->estimatedCostVnd += costDeltaVnd;
    }
    if (powerW > period->maxPowerW) period->maxPowerW = powerW;
  }
  if (dayStats.energyKWh > peakDayStats.energyKWh) peakDayStats = dayStats;
  portEXIT_CRITICAL(&stateMux);

  persistentDirty = true;
}

void updateCalendarKeys() {
  struct tm t;
  if (!getLocalTimeSafe(t)) return;

  const uint32_t dayKey = makeDayKey(t);
  const uint32_t monthKey = makeMonthKey(t);
  const uint32_t quarterKey = makeQuarterKey(t);
  const uint32_t yearKey = makeYearKey(t);
  bool changed = false;

  portENTER_CRITICAL(&stateMux);
  if (!calendarInitialized) {
    // On first NTP sync after boot, roll persisted counters forward if the
    // device was powered off across a day/month/quarter/year boundary.
    if (dayStats.key == 0) {
      dayStats.key = dayKey;
    } else if (dayStats.key != dayKey) {
      previousDayStats = dayStats;
      if (dayStats.energyKWh > peakDayStats.energyKWh) peakDayStats = dayStats;
      dayStats = PeriodStats{};
      dayStats.key = dayKey;
      dailyBudgetAlertSent = false;
      dailyEnergyLimitAlertSent = false;
    }

    if (monthStats.key == 0) monthStats.key = monthKey;
    else if (monthStats.key != monthKey) {
      previousMonthStats = monthStats;
      monthStats = PeriodStats{};
      monthStats.key = monthKey;
    }

    if (quarterStats.key == 0) quarterStats.key = quarterKey;
    else if (quarterStats.key != quarterKey) {
      previousQuarterStats = quarterStats;
      quarterStats = PeriodStats{};
      quarterStats.key = quarterKey;
    }

    if (yearStats.key == 0) yearStats.key = yearKey;
    else if (yearStats.key != yearKey) {
      previousYearStats = yearStats;
      yearStats = PeriodStats{};
      yearStats.key = yearKey;
    }

    // If the outlet was switched ON before NTP became available, assign
    // that transition to the newly identified current period.
    if (relayStartedBeforeCalendar) {
      dayStats.relayStarts++;
      monthStats.relayStarts++;
      quarterStats.relayStarts++;
      yearStats.relayStarts++;
      relayStartedBeforeCalendar = false;
    }
    calendarInitialized = true;
    changed = true;
  } else {
    if (dayStats.key != dayKey) {
      previousDayStats = dayStats;
      if (dayStats.energyKWh > peakDayStats.energyKWh) peakDayStats = dayStats;
      dayStats = PeriodStats{};
      dayStats.key = dayKey;
      dailyBudgetAlertSent = false;
      dailyEnergyLimitAlertSent = false;
      changed = true;
    }
    if (monthStats.key != monthKey) {
      previousMonthStats = monthStats;
      monthStats = PeriodStats{};
      monthStats.key = monthKey;
      changed = true;
    }
    if (quarterStats.key != quarterKey) {
      previousQuarterStats = quarterStats;
      quarterStats = PeriodStats{};
      quarterStats.key = quarterKey;
      changed = true;
    }
    if (yearStats.key != yearKey) {
      previousYearStats = yearStats;
      yearStats = PeriodStats{};
      yearStats.key = yearKey;
      changed = true;
    }
  }
  portEXIT_CRITICAL(&stateMux);

  if (changed) persistentDirty = true;
}

// =============================================================================
// 10. CONTINUOUS USE / THRESHOLD ALERTS
// =============================================================================

void updateUsageSession(bool loadActive, uint32_t now) {
  if (loadActive) {
    belowCandidate = false;
    if (!usageActive) {
      if (!aboveCandidate) {
        aboveCandidate = true;
        aboveSinceMs = now;
      }
      if (now - aboveSinceMs >= LOAD_CONFIRM_MS) {
        const uint32_t sessionStart = aboveSinceMs; // includes the 30s confirmation window
        portENTER_CRITICAL(&stateMux);
        usageActive = true;
        usageElapsedMs = now - sessionStart;
        portEXIT_CRITICAL(&stateMux);
        sessionStartMs = sessionStart;
        usageAlertSent = false;
        lastUsageAlertMs = 0;
        backendQueueEvent("SESSION_STARTED", "Load consumption session started");
        addAlert("Thiet bi bat dau tieu thu dien",
                 "Tai dien da duoc xac nhan lien tuc trong 30 giay.");
      }
    } else {
      const uint32_t elapsed = now - sessionStartMs;
      portENTER_CRITICAL(&stateMux);
      usageElapsedMs = elapsed;
      portEXIT_CRITICAL(&stateMux);
    }
  } else {
    aboveCandidate = false;
    if (usageActive) {
      if (!belowCandidate) {
        belowCandidate = true;
        belowSinceMs = now;
      }
      if (now - belowSinceMs >= LOAD_STOP_CONFIRM_MS) {
        portENTER_CRITICAL(&stateMux);
        usageActive = false;
        usageElapsedMs = 0;
        portEXIT_CRITICAL(&stateMux);
        sessionStartMs = 0;
        usageAlertSent = false;
        lastUsageAlertMs = 0;
        belowCandidate = false;
        backendQueueEvent("SESSION_ENDED", "Load consumption session ended");
        Serial.println("[MONITOR] Load stopped; continuous-use timer reset.");
      }
    }
  }

  uint32_t elapsedMs = 0;
  const bool active = getUsageState(elapsedMs);
  if (!active) return;

  const uint16_t alertMinutes = getSettingsSnapshot().continuousAlertMinutes;
  const uint32_t alertThresholdMs = static_cast<uint32_t>(alertMinutes) * 60000UL;
  const bool firstAlertDue = alertMinutes > 0 && !usageAlertSent && elapsedMs >= alertThresholdMs;
  const bool repeatEnabled = getSettingsSnapshot().repeatUsageAlerts;
  const bool repeatAlertDue = usageAlertSent && repeatEnabled &&
                              (now - lastUsageAlertMs >= USAGE_REPEAT_INTERVAL_MS);
  if (firstAlertDue || repeatAlertDue) {
    usageAlertSent = true;
    lastUsageAlertMs = now;
    const StatsSnapshot s = getStatsSnapshot();
    String detail = "Thoi gian hoat dong lien tuc: " + String(elapsedMs / 60000UL) + " phut\n";
    detail += "Cong suat: " + formatValue(s.readings.power, 1, " W") + "\n";
    detail += "Dong dien: " + formatValue(s.readings.current, 3, " A") + "\n";
    detail += "O cam: "; detail += s.relayOn ? "ON" : "OFF";
    addAlert("Thiet bi da hoat dong lien tuc du " + String(alertMinutes) + " phut", detail);
  }
}

void checkThresholdAlerts() {
  const uint32_t now = millis();
  const StatsSnapshot s = getStatsSnapshot();
  if (!s.readings.valid) return;

  // Power limit is a protective cut-off, not merely a notification.
  if (s.relayOn && s.readings.power >= s.settings.powerLimitW) {
    if (!powerLimitCandidate) {
      powerLimitCandidate = true;
      powerLimitSinceMs = now;
    } else if (!highPowerLatched && now - powerLimitSinceMs >= POWER_LIMIT_CONFIRM_MS) {
      highPowerLatched = true;
      String detail = "Cong suat: " + String(s.readings.power, 1) + " W\n";
      detail += "Nguong tu ngat: " + String(s.settings.powerLimitW, 1) + " W\n";
      detail += "Relay da duoc tat de bao ve tai.";
      setRelay(false);
      addAlert("TU NGAT DO VUOT NGUONG CONG SUAT", detail);
    }
  } else {
    powerLimitCandidate = false;
    if (s.readings.power < s.settings.powerLimitW * 0.90f) highPowerLatched = false;
  }

  // Local kWh warning (legacy Telegram setting), notification only.
  if (!dailyEnergyLimitAlertSent && s.settings.dailyEnergyLimitKWh > 0.0f &&
      s.day.energyKWh >= s.settings.dailyEnergyLimitKWh) {
    dailyEnergyLimitAlertSent = true;
    String detail = "Dien nang hom nay: " + String(s.day.energyKWh, 3) + " kWh\n";
    detail += "Gioi han cuc bo: " + String(s.settings.dailyEnergyLimitKWh, 2) + " kWh";
    addAlert("CANH BAO VUOT GIOI HAN KWH NGAY", detail);
  }

  // Backend daily budget is monetary (VND/day), per API contract.
  if (!dailyBudgetAlertSent && s.settings.dailyBudgetVnd > 0.0f &&
      s.day.estimatedCostVnd >= s.settings.dailyBudgetVnd) {
    dailyBudgetAlertSent = true;
    String detail = "Chi phi uoc tinh hom nay: " + formatCost(s.day.estimatedCostVnd) + "\n";
    detail += "Ngan sach/ngay: " + formatCost(s.settings.dailyBudgetVnd);
    addAlert("DAILY_BUDGET_EXCEEDED", detail);
  }
}

void evaluateOperatingSchedule() {
  const AppSettings settings = getSettingsSnapshot();
  bool remoteReady = false;
  bool remoteEnforced = false;
  portENTER_CRITICAL(&stateMux);
  remoteReady = backendScheduleCacheReady;
  remoteEnforced = backendScheduleEnforced;
  portEXIT_CRITICAL(&stateMux);
  const bool scheduleActive = remoteReady ? remoteEnforced : settings.scheduleEnabled;
  if (!scheduleActive) {
    scheduleStateInitialized = false;
    previousScheduleAllowed = false;
    return;
  }

  struct tm localTime;
  if (!getLocalTimeSafe(localTime)) return;
  if (!remoteReady && settings.scheduleStartMinute == settings.scheduleEndMinute) {
    if (getRelayState()) setRelay(false);
    if (!scheduleStateInitialized) {
      scheduleStateInitialized = true;
      previousScheduleAllowed = false;
      addAlert("LICH HOAT DONG KHONG HOP LE", "Gio bat va gio tat dang trung nhau. Lich bi khoa an toan; hay cau hinh lai HH:MM.");
    }
    return;
  }

  const bool allowedNow = isWithinOperatingSchedule(settings, localTime);
  if (!scheduleStateInitialized) {
    scheduleStateInitialized = true;
    previousScheduleAllowed = allowedNow;
    if (allowedNow && !getRelayState()) {
      setRelay(true);
      addAlert("LICH HOAT DONG BAT O CAM", "Da den khung gio " + formatClockTime(settings.scheduleStartMinute) +
               " - " + formatClockTime(settings.scheduleEndMinute) + ". O cam tu dong BAT.");
    } else if (!allowedNow && getRelayState()) {
      const Readings initialReadings = getReadingsSnapshot();
      const bool hadLoad = initialReadings.valid && initialReadings.power > ACTIVE_POWER_THRESHOLD_W &&
                           initialReadings.current > ACTIVE_CURRENT_THRESHOLD_A;
      setRelay(false);
      outsideScheduleLoadLatched = hadLoad;
      addAlert(hadLoad ? "NGOAI KHUNG GIO - DA TU NGAT TAI" : "LICH HOAT DONG TAT O CAM",
               "Hien tai dang ngoai khung gio cho phep. O cam duoc tu dong TAT.");
    }
  }

  if (allowedNow != previousScheduleAllowed) {
    previousScheduleAllowed = allowedNow;
    if (allowedNow) {
      setRelay(true);
      addAlert("BAT DAU KHUNG GIO HOAT DONG", "O cam tu dong BAT theo lich " +
               formatClockTime(settings.scheduleStartMinute) + " - " +
               formatClockTime(settings.scheduleEndMinute) + ".");
    } else {
      const Readings r = getReadingsSnapshot();
      const bool hadLoad = r.valid && r.power > ACTIVE_POWER_THRESHOLD_W &&
                           r.current > ACTIVE_CURRENT_THRESHOLD_A;
      setRelay(false);
      outsideScheduleLoadLatched = hadLoad;
      addAlert(hadLoad ? "HET GIO - DA TU NGAT TAI DANG TIEU THU" : "HET KHUNG GIO - O CAM DA TAT",
               "O cam da tu dong TAT theo lich hoat dong.");
    }
  }

  // If a manual action or abnormal wiring leaves the outlet drawing current outside
  // its permitted time, cut the relay and report the event once per load episode.
  if (!allowedNow) {
    const Readings r = getReadingsSnapshot();
    const bool loadDetected = r.valid && r.power > ACTIVE_POWER_THRESHOLD_W &&
                              r.current > ACTIVE_CURRENT_THRESHOLD_A;
    if (loadDetected && !outsideScheduleLoadLatched) {
      outsideScheduleLoadLatched = true;
      if (getRelayState()) setRelay(false);
      addAlert("PHAT HIEN DONG DIEN NGOAI KHUNG GIO - DA TU NGAT",
               "Cong suat phat hien: " + String(r.power, 1) + " W. Lich cho phep: " +
               formatClockTime(settings.scheduleStartMinute) + " - " +
               formatClockTime(settings.scheduleEndMinute) + ". Hay kiem tra tai va lich hoat dong.");
    } else if (!loadDetected) {
      outsideScheduleLoadLatched = false;
    }
  } else {
    outsideScheduleLoadLatched = false;
  }
}

void enforceShutdownPolicy() {
  if (!getRelayState() || relayOnSinceMs == 0) return;
  const AppSettings settings = getSettingsSnapshot();
  const uint32_t nowMs = millis();

  if (settings.autoOffEnabled) {
    bool deadlineReached = false;
    if (autoOffDeadlineEpoch > 0 && systemTimeReady()) {
      deadlineReached = time(nullptr) >= autoOffDeadlineEpoch;
    } else if (autoOffDeadlineMs != 0) {
      deadlineReached = static_cast<int32_t>(nowMs - autoOffDeadlineMs) >= 0;
    }
    if (deadlineReached) {
      const uint16_t elapsedMinutes = settings.autoOffMinutes;
      setRelay(false);
      addAlert("O CAM DA TU DONG TAT THEO HEN GIO",
               "Thoi gian hen tat: " + String(elapsedMinutes) + " phut. Relay da duoc ngat.");
    }
    return;
  }

  // Manual mode: remind after 2 hours, then repeat every 2 hours until OFF.
  if (nowMs - relayOnSinceMs >= MANUAL_OFF_REMINDER_MS &&
      (!manualReminderSent || nowMs - lastManualReminderMs >= MANUAL_OFF_REMINDER_MS)) {
    manualReminderSent = true;
    lastManualReminderMs = nowMs;
    const Readings r = getReadingsSnapshot();
    addAlert("NHAC TAT O CAM THU CONG - DA BAT HON 2 GIO",
             "O cam van dang ON. Cong suat hien tai: " + formatValue(r.power, 1, " W") +
             ". Neu khong con su dung, hay bam nut Tat o cam tren Telegram.");
  }
}

// =============================================================================
// 11. MEASUREMENT: SIMULATED OR REAL PZEM
// =============================================================================

void updateMeasurements() {
  const uint32_t now = millis();
  if (now - lastMeasureMs < MEASURE_INTERVAL_MS) return;

  const uint32_t sampleDeltaMs = (lastMeasureMs == 0)
                                   ? MEASURE_INTERVAL_MS
                                   : (now - lastMeasureMs);
  lastMeasureMs = now;

  Readings fresh;
  double energyDeltaKWh = 0.0;
  const bool outletIsOn = getRelayState();

  if (SIMULATION_MODE) {
    fresh.voltage = 230.0f;
    fresh.current = outletIsOn ? 0.400f : 0.0f;
    fresh.power = outletIsOn ? 92.0f : 0.0f;
    fresh.frequency = 50.0f;
    fresh.powerFactor = outletIsOn ? 1.0f : 0.0f;
    fresh.valid = true;

    if (outletIsOn) {
      energyDeltaKWh = static_cast<double>(fresh.power) *
                       static_cast<double>(sampleDeltaMs) / 3600000000.0;
      simulatedEnergyKWh += energyDeltaKWh;
    }
    fresh.energy = static_cast<float>(simulatedEnergyKWh);
  } else {
    fresh.voltage = pzem.voltage();
    fresh.current = pzem.current();
    fresh.power = pzem.power();
    fresh.energy = pzem.energy();
    fresh.frequency = pzem.frequency();
    fresh.powerFactor = pzem.pf();
    fresh.valid = isfinite(fresh.voltage) && isfinite(fresh.current) &&
                  isfinite(fresh.power) && isfinite(fresh.energy) &&
                  isfinite(fresh.frequency) && isfinite(fresh.powerFactor);

    if (fresh.valid) {
      const double meterNow = static_cast<double>(fresh.energy);
      if (!pzemBaselineReady || meterNow < lastPzemEnergyKWh) {
        // First read or PZEM counter reset: establish a new baseline, never add a negative delta.
        lastPzemEnergyKWh = meterNow;
        pzemBaselineReady = true;
      } else {
        energyDeltaKWh = meterNow - lastPzemEnergyKWh;
        lastPzemEnergyKWh = meterNow;
      }
    }
  }

  portENTER_CRITICAL(&stateMux);
  currentReadings = fresh;
  portEXIT_CRITICAL(&stateMux);

  if (!fresh.valid) {
    const bool startupTimeoutReached = (now - sensorBootMs) >= 10000UL;
    if (!sensorErrorLatched && (previouslyHadValidReading || startupTimeoutReached)) {
      addAlert("LOI CAM BIEN PZEM", "Khong doc duoc du lieu dien. Hay kiem tra nguon, day UART va PZEM.");
      sensorErrorLatched = true;
    }
    previouslyHadValidReading = false;
    return;
  }

  if (sensorErrorLatched && !SIMULATION_MODE) {
    addAlert("CAM BIEN PZEM HOAT DONG TRO LAI", "Da doc duoc du lieu dien tro lai.");
  }
  sensorErrorLatched = false;
  previouslyHadValidReading = true;
  lastSensorPollMs = now;

  const bool loadActive = fresh.power > ACTIVE_POWER_THRESHOLD_W &&
                          fresh.current > ACTIVE_CURRENT_THRESHOLD_A;
  addEnergyToStats(energyDeltaKWh, sampleDeltaMs, fresh.power, loadActive);

  if (loadActive) {
    runtimeRemainderMs += sampleDeltaMs;
    if (runtimeRemainderMs >= 1000UL) {
      const uint32_t extraSeconds = runtimeRemainderMs / 1000UL;
      runtimeRemainderMs %= 1000UL;
      portENTER_CRITICAL(&stateMux);
      dayStats.runtimeSeconds += extraSeconds;
      monthStats.runtimeSeconds += extraSeconds;
      quarterStats.runtimeSeconds += extraSeconds;
      yearStats.runtimeSeconds += extraSeconds;
      portEXIT_CRITICAL(&stateMux);
      persistentDirty = true;
    }
  } else {
    runtimeRemainderMs = 0;
  }

  updateUsageSession(loadActive, now);
  checkThresholdAlerts();
}

// =============================================================================
// 12. PREFERENCES / NVS PERSISTENCE
// =============================================================================

void loadPeriodStat(const char *key, PeriodStats &target) {
  if (preferences.getBytesLength(key) == sizeof(PeriodStats)) {
    preferences.getBytes(key, &target, sizeof(PeriodStats));
  }
}

void loadPersistentData() {
  preferences.begin("smartoutlet", false);

  loadPeriodStat("day", dayStats);
  loadPeriodStat("month", monthStats);
  loadPeriodStat("quarter", quarterStats);
  loadPeriodStat("year", yearStats);
  loadPeriodStat("prevDay", previousDayStats);
  loadPeriodStat("prevMon", previousMonthStats);
  loadPeriodStat("prevQtr", previousQuarterStats);
  loadPeriodStat("prevYear", previousYearStats);
  loadPeriodStat("peakDay", peakDayStats);

  appSettings.powerLimitW = preferences.getFloat("powerLimit", DEFAULT_POWER_LIMIT_W);
  appSettings.dailyEnergyLimitKWh = preferences.getFloat("dailyLimit", DEFAULT_DAILY_ENERGY_LIMIT_KWH);
  appSettings.dailyBudgetVnd = preferences.getFloat("dailyBudget", 50000.0f);
  appSettings.continuousAlertMinutes = preferences.getUShort("contAlertMin", 15);
  appSettings.tariffVndPerKWh = preferences.getFloat("tariff", DEFAULT_TARIFF_VND_PER_KWH);
  appSettings.repeatUsageAlerts = preferences.getBool("repeatAlert", DEFAULT_REPEAT_ALERTS);
  appSettings.scheduleEnabled = preferences.getBool("schedOn", false);
  appSettings.scheduleStartMinute = preferences.getUShort("schedStart", 8U * 60U);
  appSettings.scheduleEndMinute = preferences.getUShort("schedEnd", 22U * 60U);
  appSettings.autoOffEnabled = preferences.getBool("autoOffOn", false);
  appSettings.autoOffMinutes = preferences.getUShort("autoOffMin", 60);
  if (appSettings.scheduleStartMinute >= 1440U) appSettings.scheduleStartMinute = 8U * 60U;
  if (appSettings.scheduleEndMinute >= 1440U) appSettings.scheduleEndMinute = 22U * 60U;
  if (appSettings.autoOffMinutes < 1U || appSettings.autoOffMinutes > 1440U) appSettings.autoOffMinutes = 60U;

  simulatedEnergyKWh = preferences.getDouble("simEnergy", 0.0);
  lastPzemEnergyKWh = preferences.getDouble("meterBase", 0.0);
  pzemBaselineReady = preferences.getBool("meterReady", false);
  dailyBudgetAlertSent = preferences.getBool("budgetSent", false);
  dailyEnergyLimitAlertSent = preferences.getBool("energySent", false);

  dailyReportSentKey = preferences.getUInt("dailySent", 0);
  monthlyReportSentKey = preferences.getUInt("monthSent", 0);
  quarterlyReportSentKey = preferences.getUInt("qtrSent", 0);
  yearlyReportSentKey = preferences.getUInt("yearSent", 0);

  alertHistoryNext = preferences.getUChar("alertNext", 0);
  alertHistoryCount = preferences.getUChar("alertCount", 0);
  if (alertHistoryNext >= ALERT_HISTORY_SIZE) alertHistoryNext = 0;
  if (alertHistoryCount > ALERT_HISTORY_SIZE) alertHistoryCount = ALERT_HISTORY_SIZE;
  for (uint8_t i = 0; i < ALERT_HISTORY_SIZE; ++i) {
    const String key = "alert" + String(i);
    const String stored = preferences.getString(key.c_str(), "");
    strlcpy(alertHistory[i], stored.c_str(), sizeof(alertHistory[i]));
  }

  Serial.println("[NVS] Statistics, settings and alert history loaded.");
}

void persistData(bool force) {
  const uint32_t now = millis();
  if (!force) {
    if (!persistentDirty || (now - lastPersistMs < PERSIST_INTERVAL_MS)) return;
  }

  // Clear before snapshot/write: if another task changes settings/relay while
  // this save is in progress, it can set the flag again for the next pass.
  persistentDirty = false;
  StatsSnapshot s = getStatsSnapshot();
  preferences.putBytes("day", &s.day, sizeof(PeriodStats));
  preferences.putBytes("month", &s.month, sizeof(PeriodStats));
  preferences.putBytes("quarter", &s.quarter, sizeof(PeriodStats));
  preferences.putBytes("year", &s.year, sizeof(PeriodStats));
  preferences.putBytes("prevDay", &s.previousDay, sizeof(PeriodStats));
  preferences.putBytes("prevMon", &s.previousMonth, sizeof(PeriodStats));
  preferences.putBytes("prevQtr", &s.previousQuarter, sizeof(PeriodStats));
  preferences.putBytes("prevYear", &s.previousYear, sizeof(PeriodStats));
  preferences.putBytes("peakDay", &s.peakDay, sizeof(PeriodStats));

  preferences.putFloat("powerLimit", s.settings.powerLimitW);
  preferences.putFloat("dailyLimit", s.settings.dailyEnergyLimitKWh);
  preferences.putFloat("dailyBudget", s.settings.dailyBudgetVnd);
  preferences.putUShort("contAlertMin", s.settings.continuousAlertMinutes);
  preferences.putFloat("tariff", s.settings.tariffVndPerKWh);
  preferences.putBool("repeatAlert", s.settings.repeatUsageAlerts);
  preferences.putBool("schedOn", s.settings.scheduleEnabled);
  preferences.putUShort("schedStart", s.settings.scheduleStartMinute);
  preferences.putUShort("schedEnd", s.settings.scheduleEndMinute);
  preferences.putBool("autoOffOn", s.settings.autoOffEnabled);
  preferences.putUShort("autoOffMin", s.settings.autoOffMinutes);
  preferences.putDouble("simEnergy", simulatedEnergyKWh);
  preferences.putDouble("meterBase", lastPzemEnergyKWh);
  preferences.putBool("meterReady", pzemBaselineReady);
  preferences.putBool("budgetSent", dailyBudgetAlertSent);
  preferences.putBool("energySent", dailyEnergyLimitAlertSent);
  preferences.putUInt("dailySent", dailyReportSentKey);
  preferences.putUInt("monthSent", monthlyReportSentKey);
  preferences.putUInt("qtrSent", quarterlyReportSentKey);
  preferences.putUInt("yearSent", yearlyReportSentKey);

  char historyCopy[ALERT_HISTORY_SIZE][128] = {};
  uint8_t nextCopy;
  uint8_t countCopy;
  portENTER_CRITICAL(&stateMux);
  nextCopy = alertHistoryNext;
  countCopy = alertHistoryCount;
  memcpy(historyCopy, alertHistory, sizeof(historyCopy));
  portEXIT_CRITICAL(&stateMux);
  preferences.putUChar("alertNext", nextCopy);
  preferences.putUChar("alertCount", countCopy);
  for (uint8_t i = 0; i < ALERT_HISTORY_SIZE; ++i) {
    const String key = "alert" + String(i);
    preferences.putString(key.c_str(), historyCopy[i]);
  }

  lastPersistMs = now;
  Serial.println("[NVS] Statistics/settings saved.");
}

// =============================================================================
// 13. TELEGRAM KEYBOARDS / HTTPS BOT API
// =============================================================================

const char *activeWiFiSSID() {
  return USE_CIRKIT_WIFI ? CIRKIT_WIFI_SSID : REAL_WIFI_SSID;
}

const char *activeWiFiPassword() {
  return USE_CIRKIT_WIFI ? CIRKIT_WIFI_PASSWORD : REAL_WIFI_PASSWORD;
}

bool wifiConfigurationReady() {
  const String ssid = activeWiFiSSID();
  return ssid.length() > 0 && ssid != "YOUR_WIFI_SSID";
}

bool telegramConfigurationReady() {
  const String token = BOT_TOKEN;
  const String chatId = AUTHORIZED_CHAT_ID;
  const bool tokenReady = token.length() > 20 &&
                          token != "PASTE_BOT_TOKEN_HERE" &&
                          token != "YOUR_BOT_TOKEN";
  const bool chatReady = chatId.length() > 0 &&
                         chatId != "PASTE_CHAT_ID_HERE" &&
                         chatId != "YOUR_CHAT_ID";
  return tokenReady && chatReady;
}

void addTelegramKeyboard(JsonObject markup, KeyboardMode mode) {
  JsonArray keyboard = markup.createNestedArray("keyboard");
  if (mode == KEYBOARD_SETTINGS) {
    JsonArray r1 = keyboard.createNestedArray();
    r1.add("⚡ Đặt ngưỡng tự ngắt");
    r1.add("💳 Đặt ngân sách/ngày");
    JsonArray r2 = keyboard.createNestedArray();
    r2.add("💰 Đặt giá điện");
    JsonArray r3 = keyboard.createNestedArray();
    r3.add("🔔 Bật nhắc lặp lại");
    r3.add("🔕 Tắt nhắc lặp lại");
    JsonArray r4 = keyboard.createNestedArray();
    r4.add("⏰ Lịch hoạt động");
    r4.add("⏱ Chế độ tắt ổ cắm");
    JsonArray r5 = keyboard.createNestedArray();
    r5.add("⬅️ Menu chính");
  } else if (mode == KEYBOARD_SCHEDULE) {
    JsonArray r1 = keyboard.createNestedArray();
    r1.add("✅ Bật lịch");
    r1.add("⏸ Tắt lịch");
    JsonArray r2 = keyboard.createNestedArray();
    r2.add("🟢 Đặt giờ bật");
    r2.add("🔴 Đặt giờ tắt");
    JsonArray r3 = keyboard.createNestedArray();
    r3.add("⬅️ Cài đặt");
    r3.add("🏠 Menu chính");
  } else if (mode == KEYBOARD_SHUTOFF) {
    JsonArray r1 = keyboard.createNestedArray();
    r1.add("⏱ Tự tắt 15 phút");
    r1.add("⏱ Tự tắt 30 phút");
    JsonArray r2 = keyboard.createNestedArray();
    r2.add("⏱ Tự tắt 60 phút");
    r2.add("⏱ Tự tắt 120 phút");
    JsonArray r3 = keyboard.createNestedArray();
    r3.add("⏱ Tự tắt 240 phút");
    r3.add("⌨️ Nhập số phút");
    JsonArray r4 = keyboard.createNestedArray();
    r4.add("✋ Tắt thủ công (nhắc 2 giờ)");
    JsonArray r5 = keyboard.createNestedArray();
    r5.add("⬅️ Cài đặt");
    r5.add("🏠 Menu chính");
  } else {
    JsonArray r1 = keyboard.createNestedArray();
    r1.add("🔌 Bật ổ cắm");
    r1.add("⛔ Tắt ổ cắm");
    JsonArray r2 = keyboard.createNestedArray();
    r2.add("📊 Trạng thái");
    r2.add("⚡ Hôm nay");
    JsonArray r3 = keyboard.createNestedArray();
    r3.add("🕘 Hôm qua");
    r3.add("🗓 Tháng này");
    JsonArray r4 = keyboard.createNestedArray();
    r4.add("📈 Quý này");
    r4.add("📆 Năm nay");
    JsonArray r5 = keyboard.createNestedArray();
    r5.add("🚨 Lịch sử cảnh báo");
    r5.add("🏆 Tiêu thụ cao nhất");
    JsonArray r6 = keyboard.createNestedArray();
    r6.add("⏰ Lịch hoạt động");
    r6.add("⏱ Hẹn giờ tắt");
    JsonArray r7 = keyboard.createNestedArray();
    r7.add("⚙️ Cài đặt");
  }
  markup["resize_keyboard"] = true;
  markup["one_time_keyboard"] = false;
  markup["is_persistent"] = true;
}

bool telegramHttpRequest(const String &method, const String &endpoint,
                         const String &requestBody, String &responseBody) {
  responseBody = "";
  if (WiFi.status() != WL_CONNECTED) return false;

  HTTPClient https;
  const String url = String("https://api.telegram.org/bot") + BOT_TOKEN + "/" + endpoint;
  if (!https.begin(telegramClient, url)) {
    Serial.println("[TELEGRAM] HTTPS begin failed.");
    return false;
  }

  https.setConnectTimeout(TELEGRAM_HTTP_TIMEOUT_MS);
  https.setTimeout(TELEGRAM_HTTP_TIMEOUT_MS);
  https.addHeader("Connection", "close");

  int httpCode = -1;
  if (method == "POST") {
    https.addHeader("Content-Type", "application/json");
    httpCode = https.POST(requestBody);
  } else {
    httpCode = https.GET();
  }

  if (httpCode > 0) responseBody = https.getString();
  else {
    Serial.print("[TELEGRAM] HTTP transport error: ");
    Serial.println(https.errorToString(httpCode));
  }
  https.end();

  if (httpCode != HTTP_CODE_OK) {
    Serial.print("[TELEGRAM] HTTP status: ");
    Serial.println(httpCode);
    return false;
  }
  return true;
}

bool sendTelegramMessage(const String &chatId, const String &message,
                         KeyboardMode keyboardMode) {
  DynamicJsonDocument requestDocument(4096);
  requestDocument["chat_id"] = chatId;
  requestDocument["text"] = message;
  JsonObject markup = requestDocument.createNestedObject("reply_markup");
  addTelegramKeyboard(markup, keyboardMode);

  String requestBody;
  serializeJson(requestDocument, requestBody);
  String responseBody;
  if (!telegramHttpRequest("POST", "sendMessage", requestBody, responseBody)) return false;

  DynamicJsonDocument responseDocument(2048);
  const DeserializationError error = deserializeJson(responseDocument, responseBody);
  if (error) {
    Serial.print("[TELEGRAM] sendMessage JSON parse error: ");
    Serial.println(error.c_str());
    return false;
  }
  const bool apiOk = responseDocument["ok"] | false;
  if (!apiOk) {
    Serial.print("[TELEGRAM] API rejected sendMessage: ");
    Serial.println(responseDocument["description"].as<String>());
  }
  return apiOk;
}

// =============================================================================
// 14. TELEGRAM SETTINGS INPUT / BUTTON HANDLING
// =============================================================================

PendingSetting pendingSetting = PENDING_NONE; // only Telegram task accesses this

void askForSetting(PendingSetting setting, const String &prompt) {
  pendingSetting = setting;
  KeyboardMode mode = KEYBOARD_SETTINGS;
  if (setting == PENDING_SCHEDULE_START || setting == PENDING_SCHEDULE_END) mode = KEYBOARD_SCHEDULE;
  else if (setting == PENDING_AUTO_OFF_MINUTES) mode = KEYBOARD_SHUTOFF;
  sendTelegramMessage(AUTHORIZED_CHAT_ID, prompt, mode);
}

bool parsePositiveNumber(String input, float &value) {
  input.trim();
  input.replace(',', '.');
  if (input.length() == 0) return false;
  char *endPointer = nullptr;
  const double parsed = strtod(input.c_str(), &endPointer);
  if (endPointer == input.c_str() || *endPointer != '\0' || !isfinite(parsed)) return false;
  value = static_cast<float>(parsed);
  return isfinite(value);
}

void processTelegramCommand(const String &chatId, const String &command) {
  if (command == "/start" || command == "/help" || command == "/menu") {
    const String welcome =
      "SMART POWER OUTLET\n\n"
      "Dung cac nut ben duoi de dieu khien, xem bao cao, cai lich va che do tu tat.\n\n"
      "Lenh du phong: /on /off /status /today /yesterday /month /quarter /year /alerts /top /settings /schedule /timer.";
    sendTelegramMessage(chatId, welcome, KEYBOARD_MAIN);
  } else if (command == "/on") {
    String reason;
    requestRelayOn("Telegram", reason);
    sendTelegramMessage(chatId, reason, KEYBOARD_MAIN);
  } else if (command == "/off") {
    setRelay(false);
    sendTelegramMessage(chatId, "Da tat o cam thu cong.", KEYBOARD_MAIN);
  } else if (command == "/status") {
    sendTelegramMessage(chatId, statusText(), KEYBOARD_MAIN);
  } else if (command == "/today") {
    sendTelegramMessage(chatId, todayReportText(), KEYBOARD_MAIN);
  } else if (command == "/yesterday") {
    sendTelegramMessage(chatId, yesterdayReportText(), KEYBOARD_MAIN);
  } else if (command == "/month") {
    sendTelegramMessage(chatId, monthReportText(), KEYBOARD_MAIN);
  } else if (command == "/quarter") {
    sendTelegramMessage(chatId, quarterReportText(), KEYBOARD_MAIN);
  } else if (command == "/year") {
    sendTelegramMessage(chatId, yearReportText(), KEYBOARD_MAIN);
  } else if (command == "/alerts") {
    sendTelegramMessage(chatId, alertHistoryText(), KEYBOARD_MAIN);
  } else if (command == "/top") {
    sendTelegramMessage(chatId, topReportText(), KEYBOARD_MAIN);
  } else if (command == "/settings") {
    sendTelegramMessage(chatId, settingsText(), KEYBOARD_SETTINGS);
  } else if (command == "/schedule") {
    sendTelegramMessage(chatId, scheduleText(), KEYBOARD_SCHEDULE);
  } else if (command == "/timer") {
    sendTelegramMessage(chatId, shutoffText(), KEYBOARD_SHUTOFF);
  } else {
    sendTelegramMessage(chatId, "Lenh khong hop le. Bam nut Menu hoac gui /help.", KEYBOARD_MAIN);
  }
}

void processTelegramText(const String &chatId, String text) {
  text.trim();
  if (text.length() == 0) return;

  if (text == "⬅️ Menu chính" || text == "🏠 Menu chính") {
    pendingSetting = PENDING_NONE;
    sendTelegramMessage(chatId, "Menu chinh.", KEYBOARD_MAIN);
    return;
  }
  if (text == "⬅️ Cài đặt") {
    pendingSetting = PENDING_NONE;
    sendTelegramMessage(chatId, settingsText(), KEYBOARD_SETTINGS);
    return;
  }

  // Pending text input: numeric values or HH:MM.
  if (pendingSetting != PENDING_NONE) {
    if (pendingSetting == PENDING_SCHEDULE_START || pendingSetting == PENDING_SCHEDULE_END) {
      uint16_t minuteOfDay = 0;
      if (!parseTimeOfDay(text, minuteOfDay)) {
        sendTelegramMessage(chatId, "Gio khong hop le. Hay nhap theo dinh dang HH:MM, vi du 08:30.", KEYBOARD_SCHEDULE);
        return;
      }
      AppSettings updated = getSettingsSnapshot();
      if (pendingSetting == PENDING_SCHEDULE_START) updated.scheduleStartMinute = minuteOfDay;
      else updated.scheduleEndMinute = minuteOfDay;
      if (updated.scheduleStartMinute == updated.scheduleEndMinute) {
        sendTelegramMessage(chatId, "Gio bat va gio tat khong duoc trung nhau. Hay nhap lai.", KEYBOARD_SCHEDULE);
        return;
      }
      portENTER_CRITICAL(&stateMux); appSettings = updated; portEXIT_CRITICAL(&stateMux);
      persistentDirty = true;
      scheduleStateInitialized = false;
      pendingSetting = PENDING_NONE;
      sendTelegramMessage(chatId, "Da cap nhat lich: " + formatClockTime(updated.scheduleStartMinute) +
                          " - " + formatClockTime(updated.scheduleEndMinute) + ".", KEYBOARD_SCHEDULE);
      return;
    }

    const KeyboardMode pendingKeyboard = (pendingSetting == PENDING_AUTO_OFF_MINUTES) ? KEYBOARD_SHUTOFF : KEYBOARD_SETTINGS;
    float value = 0.0f;
    if (!parsePositiveNumber(text, value)) {
      sendTelegramMessage(chatId, "Gia tri khong hop le. Hay gui mot so duong, vi du 1000 hoac 2.5.", pendingKeyboard);
      return;
    }

    const bool wasAutoOffInput = (pendingSetting == PENDING_AUTO_OFF_MINUTES);
    AppSettings updated = getSettingsSnapshot();
    String confirmation;
    if (pendingSetting == PENDING_POWER_LIMIT) {
      if (value < 10.0f || value > 30000.0f) {
        sendTelegramMessage(chatId, "Nguong cong suat hop le: 10 den 30000 W. Hay nhap lai.", pendingKeyboard);
        return;
      }
      updated.powerLimitW = value;
      highPowerLatched = false;
      powerLimitCandidate = false;
      confirmation = "Da cap nhat nguong tu ngat cong suat: " + String(value, 1) + " W. Khi vuot nguong lien tuc 3 giay, relay se tu ngat.";
    } else if (pendingSetting == PENDING_DAILY_LIMIT) {
      if (value < 1000.0f || value > 10000000.0f) {
        sendTelegramMessage(chatId, "Ngan sach hop le: 1000 den 10000000 VND/ngay. Hay nhap lai.", pendingKeyboard);
        return;
      }
      updated.dailyBudgetVnd = value;
      dailyBudgetAlertSent = false;
      confirmation = "Da cap nhat ngan sach dien: " + String(value, 0) + " VND/ngay. Muc nay chi gui canh bao, khong tu ngat.";
    } else if (pendingSetting == PENDING_TARIFF) {
      if (value < 100.0f || value > 100000.0f) {
        sendTelegramMessage(chatId, "Don gia hop le: 100 den 100000 VND/kWh. Hay nhap lai.", pendingKeyboard);
        return;
      }
      updated.tariffVndPerKWh = value;
      confirmation = "Da cap nhat don gia uoc tinh: " + String(value, 0) + " VND/kWh.";
    } else if (pendingSetting == PENDING_AUTO_OFF_MINUTES) {
      if (value < 1.0f || value > 1440.0f || floorf(value) != value) {
        sendTelegramMessage(chatId, "Thoi gian tu tat hop le: so nguyen tu 1 den 1440 phut.", KEYBOARD_SHUTOFF);
        return;
      }
      updated.autoOffEnabled = true;
      updated.autoOffMinutes = static_cast<uint16_t>(value);
      confirmation = "Da chon TU DONG TAT sau " + String(updated.autoOffMinutes) + " phut ke tu luc bat o cam.";
    }

    portENTER_CRITICAL(&stateMux); appSettings = updated; portEXIT_CRITICAL(&stateMux);
    persistentDirty = true;
    backendMarkSettingsDirty();
    pendingSetting = PENDING_NONE;
    if (wasAutoOffInput && getRelayState()) applyAutoOffTimerFromNow();
    sendTelegramMessage(chatId, confirmation, wasAutoOffInput ? KEYBOARD_SHUTOFF : KEYBOARD_SETTINGS);
    return;
  }

  if (text.startsWith("/")) {
    const int atPosition = text.indexOf('@');
    if (atPosition >= 0) text = text.substring(0, atPosition);
    processTelegramCommand(chatId, text);
    return;
  }

  // Main menu actions.
  if (text == "🔌 Bật ổ cắm") {
    String reason; requestRelayOn("Telegram", reason);
    sendTelegramMessage(chatId, reason, KEYBOARD_MAIN);
  } else if (text == "⛔ Tắt ổ cắm") {
    setRelay(false);
    sendTelegramMessage(chatId, "Da tat o cam thu cong.", KEYBOARD_MAIN);
  } else if (text == "📊 Trạng thái") {
    sendTelegramMessage(chatId, statusText(), KEYBOARD_MAIN);
  } else if (text == "⚡ Hôm nay") {
    sendTelegramMessage(chatId, todayReportText(), KEYBOARD_MAIN);
  } else if (text == "🕘 Hôm qua") {
    sendTelegramMessage(chatId, yesterdayReportText(), KEYBOARD_MAIN);
  } else if (text == "🗓 Tháng này") {
    sendTelegramMessage(chatId, monthReportText(), KEYBOARD_MAIN);
  } else if (text == "📈 Quý này") {
    sendTelegramMessage(chatId, quarterReportText(), KEYBOARD_MAIN);
  } else if (text == "📆 Năm nay") {
    sendTelegramMessage(chatId, yearReportText(), KEYBOARD_MAIN);
  } else if (text == "🚨 Lịch sử cảnh báo") {
    sendTelegramMessage(chatId, alertHistoryText(), KEYBOARD_MAIN);
  } else if (text == "🏆 Tiêu thụ cao nhất") {
    sendTelegramMessage(chatId, topReportText(), KEYBOARD_MAIN);
  } else if (text == "⚙️ Cài đặt") {
    pendingSetting = PENDING_NONE;
    sendTelegramMessage(chatId, settingsText(), KEYBOARD_SETTINGS);
  } else if (text == "⏰ Lịch hoạt động") {
    pendingSetting = PENDING_NONE;
    sendTelegramMessage(chatId, scheduleText(), KEYBOARD_SCHEDULE);
  } else if (text == "⏱ Hẹn giờ tắt") {
    pendingSetting = PENDING_NONE;
    sendTelegramMessage(chatId, shutoffText(), KEYBOARD_SHUTOFF);
  }
  // Settings menu.
  else if (text == "⚡ Đặt ngưỡng tự ngắt") {
    askForSetting(PENDING_POWER_LIMIT, "Nhap nguong cong suat toi da (W). Vuot nguong lien tuc 3 giay se tu ngat. Vi du: 1000.");
  } else if (text == "💳 Đặt ngân sách/ngày") {
    askForSetting(PENDING_DAILY_LIMIT, "Nhap ngan sach dien moi ngay (VND), vi du: 50000. Muc nay chi gui canh bao, khong tu ngat.");
  } else if (text == "💰 Đặt giá điện") {
    askForSetting(PENDING_TARIFF, "Nhap don gia uoc tinh (VND/kWh), vi du: 3000.");
  } else if (text == "🔔 Bật nhắc lặp lại") {
    AppSettings updated = getSettingsSnapshot(); updated.repeatUsageAlerts = true;
    portENTER_CRITICAL(&stateMux); appSettings = updated; portEXIT_CRITICAL(&stateMux); persistentDirty = true; backendMarkSettingsDirty();
    sendTelegramMessage(chatId, "Da BAT nhac lap lai moi 15 phut sau canh bao dau tien.", KEYBOARD_SETTINGS);
  } else if (text == "🔕 Tắt nhắc lặp lại") {
    AppSettings updated = getSettingsSnapshot(); updated.repeatUsageAlerts = false;
    portENTER_CRITICAL(&stateMux); appSettings = updated; portEXIT_CRITICAL(&stateMux); persistentDirty = true; backendMarkSettingsDirty();
    sendTelegramMessage(chatId, "Da TAT nhac lap lai. Canh bao dau tien van duoc gui.", KEYBOARD_SETTINGS);
  }
  // Schedule settings.
  else if (text == "✅ Bật lịch") {
    AppSettings updated = getSettingsSnapshot();
    if (updated.scheduleStartMinute == updated.scheduleEndMinute) {
      sendTelegramMessage(chatId, "Khong the bat lich vi gio bat va gio tat dang trung nhau.", KEYBOARD_SCHEDULE);
      return;
    }
    updated.scheduleEnabled = true;
    portENTER_CRITICAL(&stateMux); appSettings = updated; portEXIT_CRITICAL(&stateMux);
    persistentDirty = true; scheduleStateInitialized = false;
    sendTelegramMessage(chatId, "Da BAT lich hoat dong: " + formatClockTime(updated.scheduleStartMinute) +
                        " - " + formatClockTime(updated.scheduleEndMinute) + ". Lich se tu bat/tat o cam theo gio Viet Nam.", KEYBOARD_SCHEDULE);
  } else if (text == "⏸ Tắt lịch") {
    AppSettings updated = getSettingsSnapshot(); updated.scheduleEnabled = false;
    portENTER_CRITICAL(&stateMux); appSettings = updated; portEXIT_CRITICAL(&stateMux);
    persistentDirty = true; scheduleStateInitialized = false;
    sendTelegramMessage(chatId, "Da TAT lich. O cam tro lai che do dieu khien thu cong/hen gio tat.", KEYBOARD_SCHEDULE);
  } else if (text == "🟢 Đặt giờ bật") {
    askForSetting(PENDING_SCHEDULE_START, "Nhap gio bat theo dinh dang HH:MM, vi du 08:00.");
  } else if (text == "🔴 Đặt giờ tắt") {
    askForSetting(PENDING_SCHEDULE_END, "Nhap gio tat theo dinh dang HH:MM, vi du 22:00. Ho tro lich qua dem, vi du 22:00 den 06:00.");
  }
  // Shutoff mode and presets.
  else if (text == "✋ Tắt thủ công (nhắc 2 giờ)") {
    AppSettings updated = getSettingsSnapshot(); updated.autoOffEnabled = false;
    portENTER_CRITICAL(&stateMux); appSettings = updated; portEXIT_CRITICAL(&stateMux);
    autoOffDeadlineMs = 0; autoOffDeadlineEpoch = 0;
    if (getRelayState()) { lastManualReminderMs = millis(); manualReminderSent = false; }
    persistentDirty = true;
    sendTelegramMessage(chatId, "Da chon TAT THU CONG. Neu o cam van ON sau 2 gio, bot se nhac; sau do nhac lai moi 2 gio den khi ban tat.", KEYBOARD_SHUTOFF);
  } else if (text == "⌨️ Nhập số phút") {
    askForSetting(PENDING_AUTO_OFF_MINUTES, "Nhap so phut tu tat (1-1440). Vi du 90 = 1 gio 30 phut.");
  } else if (text == "⏱ Tự tắt 15 phút" || text == "⏱ Tự tắt 30 phút" ||
             text == "⏱ Tự tắt 60 phút" || text == "⏱ Tự tắt 120 phút" ||
             text == "⏱ Tự tắt 240 phút") {
    uint16_t minutes = 15;
    if (text == "⏱ Tự tắt 30 phút") minutes = 30;
    else if (text == "⏱ Tự tắt 60 phút") minutes = 60;
    else if (text == "⏱ Tự tắt 120 phút") minutes = 120;
    else if (text == "⏱ Tự tắt 240 phút") minutes = 240;
    AppSettings updated = getSettingsSnapshot(); updated.autoOffEnabled = true; updated.autoOffMinutes = minutes;
    portENTER_CRITICAL(&stateMux); appSettings = updated; portEXIT_CRITICAL(&stateMux);
    if (getRelayState()) applyAutoOffTimerFromNow();
    persistentDirty = true;
    sendTelegramMessage(chatId, "Da chon TU DONG TAT sau " + String(minutes) + " phut ke tu luc bat/tu luc vua cai dat.", KEYBOARD_SHUTOFF);
  } else {
    sendTelegramMessage(chatId, "Khong nhan dien duoc lua chon. Hay bam nut trong menu hoac gui /help.", KEYBOARD_MAIN);
  }
}

// =============================================================================
// 15. TELEGRAM UPDATE POLLING / BACKGROUND TASK
// =============================================================================

bool pollTelegramUpdates() {
  const String endpoint = String("getUpdates?offset=") +
                          String(lastTelegramUpdateId + 1) +
                          "&limit=5&timeout=0&allowed_updates=%5B%22message%22%5D";
  String responseBody;
  if (!telegramHttpRequest("GET", endpoint, "", responseBody)) return false;

  DynamicJsonDocument responseDocument(12288);
  const DeserializationError error = deserializeJson(responseDocument, responseBody);
  if (error) {
    Serial.print("[TELEGRAM] getUpdates JSON parse error: ");
    Serial.println(error.c_str());
    return false;
  }
  if (!(responseDocument["ok"] | false)) {
    Serial.print("[TELEGRAM] getUpdates rejected: ");
    Serial.println(responseDocument["description"].as<String>());
    return false;
  }

  JsonArray updates = responseDocument["result"].as<JsonArray>();
  for (JsonObject update : updates) {
    const long updateId = update["update_id"] | 0L;
    if (updateId > lastTelegramUpdateId) lastTelegramUpdateId = updateId;

    JsonObject message = update["message"].as<JsonObject>();
    if (message.isNull()) continue;
    const String incomingChatId = message["chat"]["id"].as<String>();
    const String text = message["text"].as<String>();

    // Strict allow-list: messages from every other chat are ignored.
    if (incomingChatId != AUTHORIZED_CHAT_ID) {
      Serial.println("[TELEGRAM] Ignored message from unauthorized chat.");
      continue;
    }
    if (text.length() > 0) processTelegramText(incomingChatId, text);
  }

  if (lastTelegramUpdateId > 0) telegramOffsetPreferences.putLong("lastUpdate", lastTelegramUpdateId);
  return true;
}

void telegramTask(void *parameter) {
  (void)parameter;
  telegramOffsetPreferences.begin("smarttg", false);
  lastTelegramUpdateId = telegramOffsetPreferences.getLong("lastUpdate", 0);

  uint32_t lastPollMs = 0;
  uint32_t nextBootAttemptMs = 0;
  bool bootMessageSent = !SEND_TELEGRAM_BOOT_MESSAGE;
  bool tlsReadyLogged = false;

  for (;;) {
    if (WiFi.status() != WL_CONNECTED) {
      vTaskDelay(pdMS_TO_TICKS(500));
      continue;
    }
    if (!systemTimeReady()) {
      vTaskDelay(pdMS_TO_TICKS(500));
      continue;
    }

    if (!tlsReadyLogged) {
      Serial.println("[TELEGRAM] NTP synchronized; TLS is ready.");
      tlsReadyLogged = true;
    }

    const uint32_t now = millis();
    if (!bootMessageSent && now >= nextBootAttemptMs) {
      String bootMessage = "SMART POWER OUTLET ONLINE\n";
      bootMessage += SIMULATION_MODE ? "Measurement: SIMULATION\n" : "Measurement: REAL PZEM\n";
      bootMessage += "Telegram menu buttons are ready.\n";
      bootMessage += "Use the buttons below to control the outlet and view reports.";
      if (sendTelegramMessage(AUTHORIZED_CHAT_ID, bootMessage, KEYBOARD_MAIN)) {
        bootMessageSent = true;
        Serial.println("[TELEGRAM] Startup message sent.");
      } else {
        nextBootAttemptMs = millis() + 30000UL;
      }
      vTaskDelay(pdMS_TO_TICKS(250));
    }

    // Send at most one queued message each pass.
    if (telegramOutbox != nullptr) {
      OutgoingMessage outgoing{};
      if (xQueueReceive(telegramOutbox, &outgoing, 0) == pdTRUE) {
        const bool sent = sendTelegramMessage(
            AUTHORIZED_CHAT_ID,
            String(outgoing.text),
            static_cast<KeyboardMode>(outgoing.keyboardMode));
        if (!sent) {
          // Retry later; return the item to the front so alerts/reports are not lost.
          xQueueSendToFront(telegramOutbox, &outgoing, 0);
          vTaskDelay(pdMS_TO_TICKS(2000));
        } else {
          vTaskDelay(pdMS_TO_TICKS(250));
        }
      }
    }

    if (now - lastPollMs >= TELEGRAM_POLL_MS) {
      lastPollMs = now;
      pollTelegramUpdates();
      vTaskDelay(pdMS_TO_TICKS(250));
    }

    // Explicitly yield: allow IDLE task and Arduino loop to run.
    vTaskDelay(pdMS_TO_TICKS(100));
  }
}

// =============================================================================
// 16. AUTOMATIC DAILY / MONTHLY / QUARTERLY / YEARLY REPORTS
// =============================================================================

uint8_t daysInMonth(int year, int month) {
  static const uint8_t days[] = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
  if (month == 2) {
    const bool leap = ((year % 4 == 0 && year % 100 != 0) || (year % 400 == 0));
    return leap ? 29 : 28;
  }
  return days[month - 1];
}

void checkScheduledReports() {
  if (!TELEGRAM_ENABLED) return;
  struct tm t;
  if (!getLocalTimeSafe(t)) return;
  if (t.tm_hour != 23) return;

  const StatsSnapshot s = getStatsSnapshot();
  const uint32_t dayKey = s.day.key;
  const uint32_t monthKey = s.month.key;
  const uint32_t quarterKey = s.quarter.key;
  const uint32_t yearKey = s.year.key;
  const int year = t.tm_year + 1900;
  const int month = t.tm_mon + 1;
  const bool lastDayOfMonth = t.tm_mday == daysInMonth(year, month);

  if (t.tm_min >= 55 && dailyReportSentKey != dayKey && dayKey != 0) {
    if (enqueueTelegramMessage(todayReportText(), KEYBOARD_MAIN)) {
      dailyReportSentKey = dayKey;
      persistentDirty = true;
    }
  }
  if (t.tm_min >= 56 && lastDayOfMonth && monthlyReportSentKey != monthKey && monthKey != 0) {
    if (enqueueTelegramMessage(monthReportText(), KEYBOARD_MAIN)) {
      monthlyReportSentKey = monthKey;
      persistentDirty = true;
    }
  }
  if (t.tm_min >= 57 && lastDayOfMonth && (month % 3 == 0) &&
      quarterlyReportSentKey != quarterKey && quarterKey != 0) {
    if (enqueueTelegramMessage(quarterReportText(), KEYBOARD_MAIN)) {
      quarterlyReportSentKey = quarterKey;
      persistentDirty = true;
    }
  }
  if (t.tm_min >= 58 && month == 12 && t.tm_mday == 31 &&
      yearlyReportSentKey != yearKey && yearKey != 0) {
    if (enqueueTelegramMessage(yearReportText(), KEYBOARD_MAIN)) {
      yearlyReportSentKey = yearKey;
      persistentDirty = true;
    }
  }
}

// =============================================================================
// 17. PHYSICAL BUTTON / SERIAL TEST COMMANDS / WI-FI
// =============================================================================

void handleButton() {
  static bool lastRawState = HIGH;
  static bool stableState = HIGH;
  static uint32_t lastStateChangeMs = 0;
  const uint32_t now = millis();
  const bool rawState = digitalRead(PIN_BUTTON);

  if (rawState != lastRawState) {
    lastRawState = rawState;
    lastStateChangeMs = now;
  }
  if ((now - lastStateChangeMs) >= BUTTON_DEBOUNCE_MS && rawState != stableState) {
    stableState = rawState;
    if (stableState == LOW) {
      if (getRelayState()) {
        setRelay(false);
      } else {
        String reason;
        if (!requestRelayOn("nut nhan vat ly", reason)) enqueueTelegramMessage(reason, KEYBOARD_MAIN);
      }
      Serial.print("[BUTTON] Outlet ");
      Serial.println(getRelayState() ? "ON" : "OFF");
    }
  }
}

void handleMockConsole() {
  static String line;
  while (Serial.available() > 0) {
    const char c = static_cast<char>(Serial.read());
    if (c == '\r') continue;
    if (c == '\n') {
      line.trim();
      if (line == "/on") { String reason; requestRelayOn("Serial", reason); Serial.println(reason); }
      else if (line == "/off") setRelay(false);
      else if (line == "/status") Serial.println(statusText());
      else if (line == "/today") Serial.println(todayReportText());
      else if (line == "/help") Serial.println("Serial test commands: /on /off /status /today");
      line = "";
    } else if (line.length() < 100) line += c;
  }
}

void maintainWiFi() {
  if (!networkStarted) return;

  const wl_status_t wifiStatus = WiFi.status();
  if (wifiStatus == WL_CONNECTED) return;
  // WL_IDLE_STATUS means the station is still transitioning/associating.
  // Do not interrupt that in-flight connection attempt with another reconnect.
  if (wifiStatus == WL_IDLE_STATUS) return;

  const uint32_t now = millis();
  if (lastWifiAttemptMs != 0 && now - lastWifiAttemptMs < WIFI_RETRY_MS) return;
  lastWifiAttemptMs = now;

  // WiFi.begin() is issued exactly once in setup(). Do not call disconnect()+begin()
  // repeatedly while the station is still associating; that can produce
  // "wifi:sta is connecting, cannot set config" in the Cirkit simulator.
  Serial.print("[WiFi] Reconnect request for ");
  Serial.println(activeWiFiSSID());
  if (wifiInitialBeginIssued) {
    WiFi.reconnect();
  } else {
    WiFi.begin(activeWiFiSSID(), activeWiFiPassword());
    wifiInitialBeginIssued = true;
  }
}

// =============================================================================
// 18. FASTAPI BACKEND INTEGRATION
// =============================================================================

bool backendConfigurationReady() {
  const String base = BACKEND_BASE_URL;
  const String key = BACKEND_API_KEY;
  const bool schemeReady = base.startsWith("http://") || base.startsWith("https://");
  const bool urlReady = schemeReady &&
                        base.indexOf("REPLACE_WITH_TRYCLOUDFLARE_HOST") < 0 &&
                        base.indexOf("192.168.1.100") < 0 &&
                        base.indexOf("YOUR_HOST") < 0 &&
                        base.indexOf("localhost") < 0 &&
                        base.indexOf("127.0.0.1") < 0 &&
                        base.indexOf("0.0.0.0") < 0;
  const bool keyReady = key.length() > 0 &&
                        key != "PASTE_TELEGRAM_API_KEY_HERE" &&
                        key != "change_me_telegram_api_key";
  return urlReady && keyReady && String(DEVICE_CODE).length() > 0;
}

String backendUtcTimestamp() {
  const time_t now = time(nullptr);
  if (now < 1700000000) return String();
  struct tm utc;
  gmtime_r(&now, &utc);
  char buffer[25];
  strftime(buffer, sizeof(buffer), "%Y-%m-%dT%H:%M:%SZ", &utc);
  return String(buffer);
}

String backendNextEventId() {
  uint32_t sequence = 0;
  portENTER_CRITICAL(&stateMux);
  sequence = ++backendEventSequence;
  portEXIT_CRITICAL(&stateMux);

  char buffer[64];
  snprintf(buffer, sizeof(buffer), "%s-%08lX-%lu",
           DEVICE_CODE,
           static_cast<unsigned long>(backendBootId),
           static_cast<unsigned long>(sequence));
  return String(buffer);
}

bool backendQueueJson(const char *path, JsonDocument &document) {
  if (!BACKEND_ENABLED || backendOutbox == nullptr) return false;
  BackendWriteItem item{};
  strlcpy(item.path, path, sizeof(item.path));
  const size_t written = serializeJson(document, item.body, sizeof(item.body));
  if (written == 0 || written >= sizeof(item.body)) {
    Serial.println("[BACKEND] Could not serialize queued JSON payload.");
    return false;
  }
  if (xQueueSend(backendOutbox, &item, 0) != pdTRUE) {
    Serial.println("[BACKEND] Outbox full; event dropped.");
    return false;
  }
  return true;
}

void backendQueueEvent(const char *eventType, const String &description) {
  if (!BACKEND_ENABLED) return;
  StaticJsonDocument<768> doc;
  doc["device_code"] = DEVICE_CODE;
  doc["event_type"] = eventType;
  doc["description"] = description;
  doc["event_id"] = backendNextEventId();
  const String timestamp = backendUtcTimestamp();
  if (timestamp.length()) doc["occurred_at"] = timestamp;
  JsonObject metadata = doc.createNestedObject("metadata");
  metadata["source"] = "esp32";
  metadata["simulation"] = SIMULATION_MODE;
  backendQueueJson("/devices/events", doc);
}

void backendQueueAlert(const char *alertType, const char *severity,
                       const String &message, float value, float threshold) {
  if (!BACKEND_ENABLED) return;
  StaticJsonDocument<768> doc;
  doc["device_code"] = DEVICE_CODE;
  doc["event_id"] = backendNextEventId();
  doc["alert_type"] = alertType;
  doc["severity"] = severity;
  doc["message"] = message;
  if (isfinite(value)) doc["value"] = value;
  if (isfinite(threshold)) doc["threshold"] = threshold;
  const String timestamp = backendUtcTimestamp();
  if (timestamp.length()) doc["occurred_at"] = timestamp;
  backendQueueJson("/alerts", doc);
}

void backendMarkSettingsDirty() {
  if (BACKEND_CONFIG_VIA_KEYED_PROXY) backendSettingsDirty = true;
}

bool backendHttpRequest(const String &method, const String &path,
                        const String &requestBody, String &responseBody,
                        bool authenticated) {
  if (WiFi.status() != WL_CONNECTED || !backendConfigurationReady()) return false;
  WiFiClient plainClient;
  WiFiClientSecure secureClient;
  HTTPClient http;
  http.setTimeout(BACKEND_HTTP_TIMEOUT_MS);
  http.setConnectTimeout(BACKEND_HTTP_TIMEOUT_MS);
  http.setReuse(false);
  String base = BACKEND_BASE_URL;
  while (base.endsWith("/")) base.remove(base.length() - 1);
  String route = path;
  if (!route.startsWith("/")) route = "/" + route;
  const String url = base + route;

  bool beginOk = false;
  if (url.startsWith("https://")) {
    if (USE_CIRKIT_WIFI && BACKEND_TLS_INSECURE_FOR_CIRKIT_TEST) {
      // TEST ONLY: TLS encryption remains active, but the remote server certificate is not verified.
      // Use a temporary API key and rotate it after testing. Never enable on physical hardware.
      secureClient.setInsecure();
    } else {
      if (String(BACKEND_ROOT_CA).indexOf("PASTE_TRUSTED_ROOT_CA") >= 0) {
        Serial.println("[BACKEND] HTTPS blocked: configure BACKEND_ROOT_CA for certificate verification.");
        return false;
      }
      secureClient.setCACert(BACKEND_ROOT_CA);
    }
    secureClient.setTimeout(BACKEND_HTTP_TIMEOUT_MS);
    beginOk = http.begin(secureClient, url);
  } else {
    beginOk = http.begin(plainClient, url);
  }

  if (!beginOk) {
    Serial.println("[BACKEND] HTTP client begin failed.");
    return false;
  }
  http.addHeader("Accept", "application/json");
  if (method == "POST" || method == "PUT" || method == "PATCH") {
    http.addHeader("Content-Type", "application/json");
  }
  if (authenticated) http.addHeader("X-API-Key", BACKEND_API_KEY);

  int httpCode = -1;
  if (method == "GET") httpCode = http.GET();
  else if (method == "POST") httpCode = http.POST(requestBody);
  else if (method == "PUT") httpCode = http.PUT(requestBody);
  else {
    http.end();
    return false;
  }

  responseBody = (httpCode > 0) ? http.getString() : String();
  const bool success = httpCode >= 200 && httpCode < 300;
  if (!success) {
    Serial.printf("[BACKEND] %s %s failed, HTTP=%d\n", method.c_str(), route.c_str(), httpCode);
    if (responseBody.length() > 0) Serial.println(responseBody.substring(0, 300));
  }
  http.end();
  return success;
}

float backendJsonFloat(JsonVariantConst value, float fallback) {
  if (value.is<float>() || value.is<double>() || value.is<int>() || value.is<long>()) {
    return value.as<float>();
  }
  if (value.is<const char *>()) {
    const char *text = value.as<const char *>();
    if (text != nullptr && text[0] != '\0') return String(text).toFloat();
  }
  return fallback;
}

bool backendFetchSettings() {
  String response;
  const String path = String("/settings?device_code=") + DEVICE_CODE;
  if (!backendHttpRequest("GET", path, "", response, true)) return false;

  DynamicJsonDocument doc(BACKEND_JSON_CAPACITY);
  if (deserializeJson(doc, response) || !(doc["success"] | false) || doc["data"].isNull()) {
    Serial.println("[BACKEND] Invalid settings response.");
    return false;
  }

  JsonObjectConst data = doc["data"].as<JsonObjectConst>();
  AppSettings updated = getSettingsSnapshot();
  updated.powerLimitW = backendJsonFloat(data["max_power"], updated.powerLimitW);
  updated.dailyBudgetVnd = backendJsonFloat(data["daily_budget"], updated.dailyBudgetVnd);
  updated.tariffVndPerKWh = backendJsonFloat(data["electricity_price"], updated.tariffVndPerKWh);
  const int continuousMinutes = data["continuous_alert_minutes"] | updated.continuousAlertMinutes;
  if (continuousMinutes >= 0 && continuousMinutes <= 10080) {
    updated.continuousAlertMinutes = static_cast<uint16_t>(continuousMinutes);
  }
  if (updated.powerLimitW > 0.0f && updated.dailyBudgetVnd >= 0.0f &&
      updated.tariffVndPerKWh >= 0.0f) {
    portENTER_CRITICAL(&stateMux);
    appSettings = updated;
    portEXIT_CRITICAL(&stateMux);
    persistentDirty = true;
    Serial.printf("[BACKEND] Settings synced: max_power=%.2fW, daily_budget=%.2fVND, tariff=%.2f, continuous=%umin\n",
                  updated.powerLimitW, updated.dailyBudgetVnd,
                  updated.tariffVndPerKWh, updated.continuousAlertMinutes);
    return true;
  }
  Serial.println("[BACKEND] Settings values outside accepted range.");
  return false;
}

int backendDayIndex(const String &day) {
  if (day == "SUN") return 0;
  if (day == "MON") return 1;
  if (day == "TUE") return 2;
  if (day == "WED") return 3;
  if (day == "THU") return 4;
  if (day == "FRI") return 5;
  if (day == "SAT") return 6;
  return -1;
}

bool backendParseTime(const String &value, uint16_t &minutes) {
  if (value.length() < 5) return false;
  const int hour = value.substring(0, 2).toInt();
  const int minute = value.substring(3, 5).toInt();
  if (hour < 0 || hour > 23 || minute < 0 || minute > 59 || value[2] != ':') return false;
  minutes = static_cast<uint16_t>(hour * 60 + minute);
  return true;
}

bool backendFetchSchedules() {
  String response;
  const String path = String("/schedules?device_code=") + DEVICE_CODE;
  if (!backendHttpRequest("GET", path, "", response, true)) return false;

  DynamicJsonDocument doc(BACKEND_JSON_CAPACITY);
  if (deserializeJson(doc, response) || !(doc["success"] | false) || !doc["data"].is<JsonArray>()) {
    Serial.println("[BACKEND] Invalid schedules response; keep previous schedule cache.");
    return false;
  }

  BackendSchedule nextSchedules[BACKEND_MAX_SCHEDULES] = {};
  uint8_t count = 0;
  bool anyEnabled = false;
  JsonArrayConst items = doc["data"].as<JsonArrayConst>();
  for (JsonObjectConst item : items) {
    if (count >= BACKEND_MAX_SCHEDULES) break;
    BackendSchedule schedule;
    schedule.id = item["id"] | 0UL;
    schedule.enabled = item["is_enabled"] | false;
    const String start = item["start_time"] | "";
    const String end = item["end_time"] | "";
    if (!backendParseTime(start, schedule.startMinute) ||
        !backendParseTime(end, schedule.endMinute) ||
        schedule.startMinute == schedule.endMinute) continue;

    JsonArrayConst days = item["days_of_week"].as<JsonArrayConst>();
    for (JsonVariantConst dayValue : days) {
      const int index = backendDayIndex(dayValue.as<String>());
      if (index >= 0) schedule.dayMask |= static_cast<uint8_t>(1U << index);
    }
    if (schedule.dayMask == 0) continue;
    if (schedule.enabled) anyEnabled = true;
    nextSchedules[count++] = schedule;
  }

  portENTER_CRITICAL(&stateMux);
  memcpy(backendSchedules, nextSchedules, sizeof(backendSchedules));
  backendScheduleCount = count;
  backendScheduleEnforced = anyEnabled;
  backendScheduleCacheReady = (count > 0);
  portEXIT_CRITICAL(&stateMux);
  scheduleStateInitialized = false;
  Serial.printf("[BACKEND] Schedule cache updated: %u schedules, enforcement=%s\n",
                count, anyEnabled ? "ON" : "OFF");
  return true;
}

bool backendSendTelemetry() {
  const Readings r = getReadingsSnapshot();
  if (!r.valid) return false;
  StaticJsonDocument<512> doc;
  doc["device_code"] = DEVICE_CODE;
  doc["voltage"] = r.voltage;
  doc["current"] = r.current;
  doc["power"] = r.power;
  doc["energy"] = r.energy;
  const String timestamp = backendUtcTimestamp();
  if (timestamp.length()) doc["recorded_at"] = timestamp;
  String body;
  serializeJson(doc, body);
  String response;
  return backendHttpRequest("POST", "/telemetry/readings", body, response, true);
}

bool backendSendDeviceStatus() {
  StaticJsonDocument<384> doc;
  doc["device_code"] = DEVICE_CODE;
  doc["relay_status"] = getRelayState();
  doc["wifi_status"] = (WiFi.status() == WL_CONNECTED);
  doc["pzem_status"] = getReadingsSnapshot().valid;
  const String timestamp = backendUtcTimestamp();
  if (timestamp.length()) doc["occurred_at"] = timestamp;
  String body;
  serializeJson(doc, body);
  String response;
  return backendHttpRequest("POST", "/devices/status", body, response, true);
}

bool backendSendQueuedWrite(const BackendWriteItem &item) {
  String response;
  return backendHttpRequest("POST", String(item.path), String(item.body), response, true);
}

void backendUploadSettings() {
  const AppSettings settings = getSettingsSnapshot();
  StaticJsonDocument<512> doc;
  doc["device_code"] = DEVICE_CODE;
  doc["max_power"] = settings.powerLimitW;
  doc["daily_budget"] = settings.dailyBudgetVnd;
  doc["electricity_price"] = settings.tariffVndPerKWh;
  doc["continuous_alert_minutes"] = settings.continuousAlertMinutes;
  String body;
  serializeJson(doc, body);
  String response;
  if (backendHttpRequest("PUT", "/settings", body, response, true)) {
    backendSettingsDirty = false;
    Serial.println("[BACKEND] Local settings uploaded.");
  }
}

void backendTask(void *parameter) {
  (void)parameter;
  uint32_t lastQueueRetryMs = 0;
  Serial.println("[BACKEND] Integration task started.");

  for (;;) {
    if (!BACKEND_ENABLED || !backendConfigurationReady()) {
      vTaskDelay(pdMS_TO_TICKS(2000));
      continue;
    }
    if (WiFi.status() != WL_CONNECTED) {
      vTaskDelay(pdMS_TO_TICKS(500));
      continue;
    }

    const uint32_t now = millis();
    // Settings/schedules are protected at the Nginx tunnel proxy using X-API-Key.
    // FastAPI itself currently does not enforce this header on these routes.
    if (BACKEND_CONFIG_VIA_KEYED_PROXY) {
      if (now - lastBackendSettingsPollMs >= BACKEND_SETTINGS_POLL_MS) {
        lastBackendSettingsPollMs = now;
        backendFetchSettings();
        vTaskDelay(pdMS_TO_TICKS(150));
      }
      if (now - lastBackendSchedulesPollMs >= BACKEND_SCHEDULES_POLL_MS) {
        lastBackendSchedulesPollMs = now;
        backendFetchSchedules();
        vTaskDelay(pdMS_TO_TICKS(150));
      }
      if (backendSettingsDirty) {
        backendUploadSettings();
        vTaskDelay(pdMS_TO_TICKS(150));
      }
    }
    if (now - lastBackendTelemetryMs >= BACKEND_TELEMETRY_INTERVAL_MS) {
      lastBackendTelemetryMs = now;
      if (!backendSendTelemetry()) Serial.println("[BACKEND] Telemetry POST failed; next sample will retry.");
      vTaskDelay(pdMS_TO_TICKS(150));
    }
    if (!backendInitialStatusSent || now - lastBackendStatusMs >= BACKEND_STATUS_INTERVAL_MS) {
      lastBackendStatusMs = now;
      if (backendSendDeviceStatus()) backendInitialStatusSent = true;
      vTaskDelay(pdMS_TO_TICKS(150));
    }

    if (backendOutbox != nullptr) {
      BackendWriteItem item{};
      if (xQueueReceive(backendOutbox, &item, 0) == pdTRUE) {
        if (!backendSendQueuedWrite(item)) {
          // Events/alerts carry a stable event_id; requeueing is safe and deduplicated by backend.
          if (xQueueSendToFront(backendOutbox, &item, 0) != pdTRUE) {
            Serial.println("[BACKEND] Retry queue full; unsent event was lost.");
          }
          lastQueueRetryMs = millis();
          vTaskDelay(pdMS_TO_TICKS(1500));
        } else {
          vTaskDelay(pdMS_TO_TICKS(150));
        }
      }
    }

    // Status is also refreshed after state transitions, but never spin continuously.
    if (millis() - lastQueueRetryMs > 100UL) vTaskDelay(pdMS_TO_TICKS(100));
  }
}

// =============================================================================
// 18. SETUP / MAIN LOOP
// =============================================================================

void setup() {
  const uint8_t relayOffLevel = RELAY_ACTIVE_LOW ? HIGH : LOW;
  digitalWrite(PIN_RELAY, relayOffLevel);
  pinMode(PIN_RELAY, OUTPUT);
  pinMode(PIN_STATUS_LED, OUTPUT);
  pinMode(PIN_BUTTON, INPUT_PULLUP);
  digitalWrite(PIN_STATUS_LED, LOW);

  Serial.begin(115200);
  delay(150);
  Serial.println();
  Serial.println("===============================================");
  Serial.println(" SMART POWER OUTLET V3 - BACKEND INTEGRATION");
  Serial.println("===============================================");

  loadPersistentData();
  sensorBootMs = millis();
  telegramOutbox = xQueueCreate(TELEGRAM_QUEUE_SIZE, sizeof(OutgoingMessage));
  backendOutbox = xQueueCreate(BACKEND_QUEUE_SIZE, sizeof(BackendWriteItem));
  backendBootId = esp_random();
  if (telegramOutbox == nullptr) Serial.println("[ERROR] Could not create Telegram outbox queue.");
  if (backendOutbox == nullptr) Serial.println("[ERROR] Could not create backend outbox queue.");

  Serial2.begin(9600, SERIAL_8N1, PIN_PZEM_RX, PIN_PZEM_TX);
  Serial.print("Measurement mode: ");
  Serial.println(SIMULATION_MODE ? "SIMULATION" : "REAL PZEM-004T");
  Serial.print("Telegram enabled: ");
  Serial.println(TELEGRAM_ENABLED ? "YES" : "NO");

  if (SIMULATION_MODE) {
    Serial.println("[SIM] Mock values: 230V, 0.400A, 92W when relay is ON.");
    if (SIMULATION_AUTO_START) {
      setRelay(true);
      Serial.println("[SIM] Auto-start: outlet ON.");
    }
  }

  const bool wifiReady = wifiConfigurationReady();
  const bool telegramReady = TELEGRAM_ENABLED && telegramConfigurationReady() && wifiReady;
  const bool backendReady = BACKEND_ENABLED && backendConfigurationReady() && wifiReady;
  if (!wifiReady) {
    Serial.println("[CONFIG] Set CIRKIT_WIFI_SSID for Cirkit or REAL_WIFI_SSID / REAL_WIFI_PASSWORD for hardware.");
  }
  if (TELEGRAM_ENABLED && !telegramReady) {
    Serial.println("[CONFIG] Telegram token/chat ID missing; Telegram task will not start.");
  }
  if (BACKEND_ENABLED && !backendReady) {
    Serial.println("[CONFIG] Backend URL/API key missing or still placeholder; backend task will not start.");
    Serial.println("[CONFIG] For Cirkit, set BACKEND_BASE_URL to the public HTTPS tunnel URL (not localhost/private LAN).");
  }

  if (telegramReady || backendReady) {
    networkStarted = true;
    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(true);
    Serial.print("[WiFi] Connecting once to ");
    Serial.println(activeWiFiSSID());
    WiFi.begin(activeWiFiSSID(), activeWiFiPassword());
    wifiInitialBeginIssued = true;
    lastWifiAttemptMs = millis();
    configTime(7 * 3600, 0, "pool.ntp.org", "time.google.com", "time.nist.gov");
  }

  if (telegramReady) {
    telegramClient.setCACert(TELEGRAM_CERTIFICATE_ROOT);
    telegramClient.setTimeout(TELEGRAM_HTTP_TIMEOUT_MS);
    telegramClient.setHandshakeTimeout(TELEGRAM_TLS_HANDSHAKE_TIMEOUT_SECONDS);
    const BaseType_t taskResult = xTaskCreatePinnedToCore(
        telegramTask, "telegramTask", 14336, nullptr, 1, nullptr, 1);
    if (taskResult == pdPASS) Serial.println("[TELEGRAM] Task started on CPU 1.");
    else Serial.println("[TELEGRAM] ERROR: task creation failed.");
  }

  if (backendReady) {
    const uint32_t backendNow = millis();
    lastBackendSettingsPollMs = backendNow - BACKEND_SETTINGS_POLL_MS;
    lastBackendSchedulesPollMs = backendNow - BACKEND_SCHEDULES_POLL_MS;
    lastBackendTelemetryMs = backendNow - BACKEND_TELEMETRY_INTERVAL_MS;
    const BaseType_t backendTaskResult = xTaskCreate(
        backendTask, "backendTask", 12288, nullptr, 1, nullptr);
    if (backendTaskResult == pdPASS) Serial.println("[BACKEND] Task started.");
    else Serial.println("[BACKEND] ERROR: task creation failed.");
  }

  if (BACKEND_ENABLED) {
    Serial.print("[BACKEND] Target: ");
    Serial.println(BACKEND_BASE_URL);
    Serial.print("[BACKEND] Public ingestion-only mode: ");
    Serial.println(BACKEND_CONFIG_VIA_KEYED_PROXY ? "ON (Nginx X-API-Key gate required)" : "OFF");
  }
  if (SIMULATION_MODE) Serial.println("[SIM] Serial fallback: /on /off /status /today /help");
  Serial.println("[SYSTEM] Boot complete.");
  Serial.println("[SAFETY] Relay starts OFF. Schedule and auto-off policies are evaluated after NTP sync.");
}

void loop() {
  updateCalendarKeys();
  evaluateOperatingSchedule();
  enforceShutdownPolicy();

  if (networkStarted) {
    maintainWiFi();
    const bool connected = WiFi.status() == WL_CONNECTED;
    if (connected && !previousWiFiConnected) {
      Serial.print("[WiFi] Connected. IP: ");
      Serial.println(WiFi.localIP());
      if (wifiOutagePending) {
        addAlert("KET NOI WI-FI DA KHOI PHUC", "ESP32 da ket noi lai voi mang Wi-Fi.");
        wifiOutagePending = false;
      } else {
        backendQueueEvent("WIFI_CONNECTED", "ESP32 connected to Wi-Fi");
        backendQueueAlert("WIFI_CONNECTED", "INFO", "ESP32 connected to Wi-Fi");
      }
      backendInitialStatusSent = false;
    } else if (!connected && previousWiFiConnected) {
      Serial.println("[WiFi] Connection lost; waiting for reconnection.");
      wifiOutagePending = true;
      backendQueueEvent("WIFI_DISCONNECTED", "ESP32 lost Wi-Fi connection");
      backendQueueAlert("WIFI_DISCONNECTED", "WARNING", "ESP32 lost Wi-Fi connection");
    }
    previousWiFiConnected = connected;
  }

  if (SIMULATION_MODE) handleMockConsole();
  handleButton();
  updateMeasurements();
  checkScheduledReports();
  persistData(false);

  if (SIMULATION_MODE && PRINT_SIMULATION_STATUS &&
      millis() - lastSimulationStatusMs >= SIMULATION_STATUS_INTERVAL_MS) {
    lastSimulationStatusMs = millis();
    Serial.println();
    Serial.println("========== SIMULATION STATUS ==========");
    Serial.println(statusText());
    Serial.println("=======================================");
  }

  delay(1);
}

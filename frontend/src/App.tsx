import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { Layout } from "./components/Layout";
import { AlertHistoryPage } from "./pages/AlertHistoryPage";
import { DeviceHistoryPage } from "./pages/DeviceHistoryPage";
import { OverviewPage } from "./pages/OverviewPage";
import { ReportsPage } from "./pages/ReportsPage";
import { SchedulesPage } from "./pages/SchedulesPage";
import { SettingsPage } from "./pages/SettingsPage";

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/history/devices" element={<DeviceHistoryPage />} />
          <Route path="/history/alerts" element={<AlertHistoryPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/schedules" element={<SchedulesPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

export default App;

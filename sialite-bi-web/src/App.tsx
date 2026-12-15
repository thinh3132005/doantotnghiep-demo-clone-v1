import AppLayout from "@/components/layout/app-layout";
import { SIASkeletonDashboard } from "@/components/shared/sia-ui";
import AuthLayout from "@/pages/others/auth/layout";
import SignIn from "@/pages/others/auth/sign-in";
import { lazy, Suspense, useEffect } from "react";
import { Navigate, Route, Routes } from "react-router";

const loadDashboards = () => import("@/pages/sia/dashboards-pages");
const loadPlanningAI = () => import("@/pages/sia/planning-ai-pages");
const loadAlertsAdmin = () =>
  import("@/pages/sia/alerts-assistant-admin-pages");
const loadAccountPage = () => import("@/pages/sia/account-page");
const loadReports = () => import("@/pages/smartbi/genai-admin-pages");
const loadMainPages = () => import("@/pages/main/pages");

const SIAHomePage = lazy(() =>
  loadDashboards().then((m) => ({ default: m.SIAHomePage })),
);
const SIASalesPage = lazy(() =>
  loadDashboards().then((m) => ({ default: m.SIASalesPage })),
);
const SIAInventoryPage = lazy(() =>
  loadDashboards().then((m) => ({ default: m.SIAInventoryPage })),
);
const SIAForecastPage = lazy(() =>
  loadPlanningAI().then((m) => ({ default: m.SIAForecastPage })),
);
const SIAReplenishmentPage = lazy(() =>
  loadPlanningAI().then((m) => ({ default: m.SIAReplenishmentPage })),
);
const SIAABCXYZPage = lazy(() =>
  loadPlanningAI().then((m) => ({ default: m.SIAABCXYZPage })),
);
const SIAAlertsPage = lazy(() => import("@/pages/sia/alerts-page"));
const SIAAssistantPage = lazy(() =>
  loadAlertsAdmin().then((m) => ({ default: m.SIAAssistantPage })),
);
const SIAAdminSettingsPage = lazy(() =>
  loadAlertsAdmin().then((m) => ({ default: m.SIAAdminSettingsPage })),
);
const SIADataManagementPage = lazy(() =>
  loadAlertsAdmin().then((m) => ({ default: m.SIADataManagementPage })),
);
const SmartReportsPage = lazy(() =>
  loadReports().then((m) => ({ default: m.SmartReportsPage })),
);
const SIAAccountPage = lazy(() =>
  loadAccountPage().then((m) => ({ default: m.SIAAccountPage })),
);
const Error404Page = lazy(() =>
  loadMainPages().then((m) => ({ default: m.Error404Page })),
);

export default function App() {
  // Preload lazy route modules in background after initial paint so tab clicks never wait on JS chunks
  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadDashboards();
      void loadPlanningAI();
      void loadAlertsAdmin();
      void loadAccountPage();
      void loadReports();
    }, 80);
    return () => window.clearTimeout(timer);
  }, []);

  return (
    <Suspense fallback={<SIASkeletonDashboard />}>
      <Routes>
        {/* MartVi Insight 11 Screens Workspace (SCR-02 .. SCR-11) */}
        <Route element={<AppLayout />}>
          {/* SCR-02: Trang chủ */}
          <Route index element={<SIAHomePage />} />
          <Route path="/dashboard" element={<Navigate to="/" replace />} />

          {/* SCR-03 & SCR-04: Dashboard Bán hàng & Tồn kho */}
          <Route path="/sales" element={<SIASalesPage />} />
          <Route
            path="/analytics/sales"
            element={<Navigate to="/sales" replace />}
          />
          <Route path="/inventory" element={<SIAInventoryPage />} />
          <Route
            path="/analytics/inventory"
            element={<Navigate to="/inventory" replace />}
          />

          {/* SCR-06, SCR-08: Đề xuất Đặt hàng & ABC/XYZ */}
          <Route path="/forecast" element={<SIAForecastPage />} />
          <Route path="/replenishment" element={<SIAReplenishmentPage />} />
          <Route path="/abc-xyz" element={<SIAABCXYZPage />} />
          <Route
            path="/analytics/combined"
            element={<Navigate to="/abc-xyz" replace />}
          />

          {/* SCR-07 & SCR-09: Bất thường & Cảnh báo, Trợ lý AI */}
          <Route path="/alerts" element={<SIAAlertsPage />} />
          <Route
            path="/notifications"
            element={<Navigate to="/alerts" replace />}
          />
          <Route
            path="/ai/anomalies"
            element={<Navigate to="/alerts" replace />}
          />
          <Route path="/assistant" element={<SIAAssistantPage />} />
          <Route
            path="/ai/assistant"
            element={<Navigate to="/assistant" replace />}
          />

          {/* Báo cáo tổng hợp & Xuất PDF/Excel */}
          <Route path="/reports" element={<SmartReportsPage />} />

          {/* Hồ sơ & Quản lý Tài khoản cá nhân */}
          <Route path="/account" element={<SIAAccountPage />} />
          <Route path="/profile" element={<Navigate to="/account" replace />} />

          {/* SCR-10 & SCR-11: Quản trị & Quản lý Dữ liệu (Admin R01) */}
          <Route path="/admin/settings" element={<SIAAdminSettingsPage />} />
          <Route
            path="/settings/users"
            element={<Navigate to="/admin/settings" replace />}
          />
          <Route path="/admin/data" element={<SIADataManagementPage />} />
          <Route
            path="/settings/data-sources"
            element={<Navigate to="/admin/data" replace />}
          />
        </Route>

        {/* SCR-01: Đăng nhập */}
        <Route element={<AuthLayout />}>
          <Route path="/signin" element={<SignIn />} />
          <Route path="/login" element={<Navigate to="/signin" replace />} />
        </Route>

        {/* 404 */}
        <Route path="*" element={<Error404Page />} />
      </Routes>
    </Suspense>
  );
}

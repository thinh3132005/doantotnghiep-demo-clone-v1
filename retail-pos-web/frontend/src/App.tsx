import { ShiftsPage } from "./pages/ShiftsPage";
import { useCallback, useEffect, useState } from "react";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { I18nProvider } from "./i18n/I18nContext";
import { ToastProvider } from "./components/Toast";
import { PullToRefreshOverlay } from "./components/PullToRefresh";
import { Layout, PAGE_PATHS, getAllowedPages, type PageKey } from "./components/Layout";
import { LoginPage } from "./pages/LoginPage";
import { RegisterPage } from "./pages/RegisterPage";
import { DashboardPage } from "./pages/DashboardPage";
import { PosPage } from "./pages/PosPage";
import { ProductsPage } from "./pages/ProductsPage";
import { InventoryPage } from "./pages/InventoryPage";
import { InvoicesPage } from "./pages/InvoicesPage";
import { PartnersPage } from "./pages/PartnersPage";
import { ReportsPage } from "./pages/ReportsPage";
import { StaffPage } from "./pages/StaffPage";
import { isStaffUser } from "./utils/format";
import { isNativeApp } from "./api/client";

function normalizePath(pathname: string): string {
  const clean = pathname.replace(/\/+$/, "");
  return clean === "" ? "/" : clean;
}

function pathToPage(pathname: string): PageKey | null {
  const p = normalizePath(pathname).toLowerCase();
  if (p === "/details" || p === "/dashboard") return "dashboard";
  if (p === "/pos") return "pos";
  if (p === "/products") return "products";
  if (p === "/inventory") return "inventory";
  if (p === "/invoices") return "invoices";
  if (p === "/partners") return "partners";
  if (p === "/reports") return "reports";
  if (p === "/shifts") return "shifts";
  if (p === "/staff") return "staff";
  return null;
}

function pathToAuthRoute(pathname: string): "login" | "register" {
  return normalizePath(pathname).toLowerCase() === "/register" ? "register" : "login";
}

function AppContent() {
  const { user, loading, logout } = useAuth();
  const [page, setPage] = useState<PageKey>(() => pathToPage(window.location.pathname) ?? "dashboard");
  const [authRoute, setAuthRoute] = useState<"login" | "register">(() =>
    pathToAuthRoute(window.location.pathname)
  );

  // Sync URL with auth state (never stay stuck on /login after sign-in, and redirect back to /login after sign-out)
  useEffect(() => {
    if (loading) return;
    const curr = normalizePath(window.location.pathname);

    if (!user) {
      if (curr !== "/login" && curr !== "/register") {
        window.history.replaceState({}, "", "/login");
        setAuthRoute("login");
      } else {
        setAuthRoute(pathToAuthRoute(curr));
      }
      return;
    }

    const allowed = getAllowedPages(user);
    if (!allowed.length) {
      window.history.replaceState({}, "", "/no-access");
      return;
    }
    const defaultPage: PageKey =
      isNativeApp() && allowed.includes("pos") ? "pos" : allowed[0];
    const matched = pathToPage(curr);
    if (matched && allowed.includes(matched)) {
      setPage(matched);
      const canonical = PAGE_PATHS[matched];
      if (curr !== canonical) {
        window.history.replaceState({}, "", canonical);
      }
    } else {
      setPage(defaultPage);
      window.history.replaceState({}, "", PAGE_PATHS[defaultPage]);
    }
  }, [user, loading]);

  // Handle Browser Back / Forward buttons
  useEffect(() => {
    const onPop = () => {
      const curr = normalizePath(window.location.pathname);
      if (!user) {
        setAuthRoute(pathToAuthRoute(curr));
        return;
      }
      const allowed = getAllowedPages(user);
      if (!allowed.length) return;
      const defaultPage: PageKey = allowed[0];
      const matched = pathToPage(curr);
      if (matched && allowed.includes(matched)) {
        setPage(matched);
      } else {
        setPage(defaultPage);
        window.history.replaceState({}, "", PAGE_PATHS[defaultPage]);
      }
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, [user]);

  const navigateAuth = useCallback((target: "login" | "register") => {
    const path = target === "register" ? "/register" : "/login";
    if (normalizePath(window.location.pathname) !== path) {
      window.history.pushState({}, "", path);
    }
    setAuthRoute(target);
  }, []);

  const navigatePage = useCallback(
    (target: PageKey) => {
      const allowed = getAllowedPages(user);
      if (!allowed.length) return;
      const resolved = allowed.includes(target) ? target : allowed[0];
      const path = PAGE_PATHS[resolved];
      if (normalizePath(window.location.pathname) !== path) {
        window.history.pushState({}, "", path);
      }
      setPage(resolved);
      window.scrollTo({ top: 0, behavior: "instant" as ScrollBehavior });
    },
    [user]
  );

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 text-slate-500 text-sm">
        Đang tải hệ thống RetailPro...
      </div>
    );
  }

  if (!user) {
    if (authRoute === "register") {
      return <RegisterPage onGoLogin={() => navigateAuth("login")} />;
    }
    return <LoginPage onGoRegister={() => navigateAuth("register")} />;
  }

  const staffMode = isStaffUser(user);
  const allowedPages = getAllowedPages(user);
  if (!allowedPages.length) return (
    <main className="min-h-screen grid place-items-center bg-slate-50 p-6">
      <section className="max-w-md rounded-2xl bg-white p-6 shadow-sm space-y-3">
        <h1 className="text-xl font-bold">Chưa có quyền sử dụng</h1>
        <p>Liên hệ chủ cửa hàng để kiểm tra quyền của tài khoản {user.username}. Trang sẽ tự cập nhật khi được cấp quyền.</p>
        <button onClick={logout} className="bg-teal-700 text-white px-4 py-2 rounded-lg">Đăng xuất</button>
      </section>
    </main>
  );
  const safePage: PageKey = allowedPages.includes(page) ? page : allowedPages[0];

  return (
    <Layout activePage={safePage} onNavigate={navigatePage}>
      {safePage === "dashboard" && !staffMode && <DashboardPage onNavigate={navigatePage} />}
      {safePage === "pos" && <PosPage />}
      {safePage === "products" && !staffMode && <ProductsPage />}
      {safePage === "inventory" && !staffMode && <InventoryPage />}
      {safePage === "invoices" && <InvoicesPage />}
      {safePage === "partners" && <PartnersPage />}
      {safePage === "reports" && !staffMode && <ReportsPage />}
      {safePage === "shifts" && <ShiftsPage />}
      {safePage === "staff" && !staffMode && <StaffPage />}
    </Layout>
  );
}

export default function App() {
  return (
    <I18nProvider>
      <AuthProvider>
        <ToastProvider>
          <PullToRefreshOverlay />
          <AppContent />
        </ToastProvider>
      </AuthProvider>
    </I18nProvider>
  );
}

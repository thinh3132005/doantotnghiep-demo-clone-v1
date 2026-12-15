import AppHeader from "@/components/layout/app-layout/header";
import AppSidebar from "@/components/layout/app-layout/sidebar";
import LiveNotificationToast from "@/components/shared/header/live-notification-toast";
import { ScrollToTop } from "@/components/shared/scroll-to-top";
import { SidebarInset, SidebarProvider } from "@/components/ui/sidebar";
import { useSmartBI } from "@/contexts";
import { SIAAssistantDrawer } from "@/pages/sia/alerts-assistant-admin-pages";
import React from "react";
import { Navigate, Outlet } from "react-router";

export default function AppLayout({
  children,
}: {
  children?: React.ReactNode;
}) {
  const { session, sessionLoading } = useSmartBI();

  if (sessionLoading) {
    return (
      <div className="flex min-h-svh items-center justify-center bg-gray-50 dark:bg-gray-900">
        <div className="flex flex-col items-center gap-3 text-center">
          <div className="size-10 animate-spin rounded-full border-4 border-brand-500 border-t-transparent" />
          <p className="text-sm font-medium text-gray-600 dark:text-gray-300">
            Đang kiểm tra phiên đăng nhập MartVi Insight…
          </p>
        </div>
      </div>
    );
  }

  if (!session?.authenticated) {
    return <Navigate to="/signin" replace />;
  }

  return (
    <SidebarProvider>
      <AppSidebar />

      <SidebarInset>
        <AppHeader />

        <div className="sia-workspace mx-auto w-full max-w-[1600px] min-w-0 flex-1 px-4 pt-4 pb-4 sm:px-5 lg:px-6">
          {children ?? <Outlet />}
        </div>
      </SidebarInset>

      <SIAAssistantDrawer />
      <LiveNotificationToast />
      <ScrollToTop />
    </SidebarProvider>
  );
}

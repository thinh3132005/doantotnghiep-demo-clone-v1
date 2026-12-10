import {
  apiGet,
  apiPost,
  buildQueryString,
  clearApiCache,
  prefetchApi,
  type FilterState,
  type QuickNotificationItem,
  type SessionPayload,
  type SIADashboardPayload,
  type WorkspacePayload,
} from "@/services/smartbi-api";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";

interface NotificationPollPayload {
  unread_alert_count: number;
  quick_alerts: QuickNotificationItem[];
}

interface SmartBIContextValue {
  session: SessionPayload | null;
  sessionLoading: boolean;
  isAdmin: boolean;
  canManageData: boolean;
  hideCostProfit: boolean;
  filters: FilterState;
  setFilters: (next: FilterState) => void;
  resetFilters: () => void;
  siaData: SIADashboardPayload | null;
  siaLoading: boolean;
  siaError: string;
  workspace: WorkspacePayload | null;
  workspaceLoading: boolean;
  workspaceError: string;
  refreshWorkspace: () => void;
  signIn: (
    username: string,
    password: string,
    portal?: "store_manager" | "system_admin",
  ) => Promise<void>;
  signOut: () => Promise<void>;
  quickQuestion: string;
  setQuickQuestion: (q: string) => void;
  chatDrawerOpen: boolean;
  setChatDrawerOpen: (open: boolean) => void;
  notifications: QuickNotificationItem[];
  unreadAlertCount: number;
  liveToasts: QuickNotificationItem[];
  markAllNotificationsRead: () => Promise<void>;
  markNotificationRead: (id: number) => Promise<void>;
  markNotificationUnread: (id: number) => Promise<void>;
  reportNotificationIssue: (
    id: number,
    reason: string,
    note?: string,
  ) => Promise<string>;
  dismissToast: (id: number) => void;
}

const EMPTY_FILTERS: FilterState = {
  preset: "30d",
  location: "",
  category: "",
  source_kind: "",
  start_date: "",
  end_date: "",
};

const SmartBIContext = createContext<SmartBIContextValue | undefined>(
  undefined,
);

export function SmartBIProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<SessionPayload | null>(null);
  const [sessionLoading, setSessionLoading] = useState(true);
  const [filters, setFiltersRaw] = useState<FilterState>(EMPTY_FILTERS);
  const setFilters = useCallback((next: FilterState) => {
    if (next.start_date && next.end_date && next.start_date > next.end_date) {
      setFiltersRaw({
        ...next,
        preset: "30d",
        start_date: "",
        end_date: "",
      });
      return;
    }
    setFiltersRaw(next);
  }, []);
  const [siaData, setSiaData] = useState<SIADashboardPayload | null>(null);
  const [siaLoading, setSiaLoading] = useState(false);
  const [siaError, setSiaError] = useState("");
  const [workspace, setWorkspace] = useState<WorkspacePayload | null>(null);
  const [workspaceLoading, setWorkspaceLoading] = useState(false);
  const [workspaceError, setWorkspaceError] = useState("");
  const [refreshCounter, setRefreshCounter] = useState(0);
  const [quickQuestion, setQuickQuestion] = useState("");
  const [chatDrawerOpen, setChatDrawerOpen] = useState(false);

  const [notifications, setNotifications] = useState<QuickNotificationItem[]>(
    [],
  );
  const [unreadAlertCount, setUnreadAlertCount] = useState(0);
  const [liveToasts, setLiveToasts] = useState<QuickNotificationItem[]>([]);
  const baselineInitializedRef = useRef(false);
  const maxSeenAlertIdRef = useRef<number>(0);

  const ingestIncomingNotifications = useCallback(
    (items: QuickNotificationItem[], unreadCount: number) => {
      setNotifications(items);
      setUnreadAlertCount(unreadCount);

      const highestId = items.reduce(
        (acc, it) => (it.id > acc ? it.id : acc),
        maxSeenAlertIdRef.current,
      );

      if (!baselineInitializedRef.current) {
        baselineInitializedRef.current = true;
        maxSeenAlertIdRef.current = highestId;
        return;
      }

      if (highestId > maxSeenAlertIdRef.current) {
        const freshItems = items
          .filter(
            (it) => it.id > maxSeenAlertIdRef.current && it.status === "NEW",
          )
          .slice(0, 2);
        maxSeenAlertIdRef.current = highestId;
        if (freshItems.length > 0) {
          setLiveToasts((prev) => {
            const existingIds = new Set(prev.map((p) => p.id));
            const merged = [
              ...freshItems.filter((f) => !existingIds.has(f.id)),
              ...prev,
            ];
            return merged.slice(0, 2);
          });
        }
      }
    },
    [],
  );

  useEffect(() => {
    const controller = new AbortController();
    apiGet<SessionPayload>("/api/admin/session/", controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setSession(data);
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setSession({
            authenticated: false,
            username: null,
            csrf_token: "",
            profiles: [],
            areas: [],
          });
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setSessionLoading(false);
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!session?.authenticated) {
      setSiaData(null);
      setWorkspace(null);
      setNotifications([]);
      setUnreadAlertCount(0);
      setLiveToasts([]);
      baselineInitializedRef.current = false;
      maxSeenAlertIdRef.current = 0;
      return;
    }
    const controller = new AbortController();
    setSiaLoading(true);
    setSiaError("");

    const query = buildQueryString({
      preset: filters.preset === "custom" ? "" : filters.preset,
      location: filters.location,
      category: filters.category,
      source_kind: filters.source_kind,
      start_date: filters.start_date,
      end_date: filters.end_date,
    });

    apiGet<SIADashboardPayload>(
      `/api/sia/dashboard/?${query}`,
      controller.signal,
    )
      .then((siaRes) => {
        if (!controller.signal.aborted) {
          setSiaData(siaRes);
          ingestIncomingNotifications(
            siaRes.quick_alerts || [],
            siaRes.unread_alert_count || 0,
          );
          const defaultLoc =
            filters.location || siaRes.meta.locations[0]?.code || "CH01";
          const warmTimer = window.setTimeout(() => {
            if (session.can_view_forecast) {
              prefetchApi(
                `/api/sia/forecast/?${buildQueryString({ sku: "SP001", location: defaultLoc })}`,
              );
            }
            if (session.can_edit_proposals || session.can_approve_proposals) {
              prefetchApi(`/api/sia/replenishment/?`);
            }
            if (session.can_view_abc_xyz) {
              prefetchApi(
                `/api/sia/abc-xyz/?${buildQueryString({ location: filters.location })}`,
              );
            }
            prefetchApi(
              `/api/sia/alerts/?${buildQueryString({ location: filters.location })}`,
            );
          }, 120);
          controller.signal.addEventListener("abort", () =>
            window.clearTimeout(warmTimer),
          );
        }
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) {
          const msg =
            err instanceof Error
              ? err.message
              : "Không tải được dữ liệu phân tích từ máy chủ.";
          setSiaError(msg);
          setWorkspaceError(msg);
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setSiaLoading(false);
          setWorkspaceLoading(false);
        }
      });

    return () => controller.abort();
  }, [
    session?.authenticated,
    session?.can_view_forecast,
    session?.can_edit_proposals,
    session?.can_approve_proposals,
    session?.can_view_abc_xyz,
    filters,
    refreshCounter,
    ingestIncomingNotifications,
  ]);

  // Real-time background polling for notifications + live dashboard KPIs/charts/inventory
  useEffect(() => {
    if (!session?.authenticated) return;

    const hasInvalidDates = Boolean(
      filters.start_date &&
        filters.end_date &&
        filters.start_date > filters.end_date,
    );
    const query = buildQueryString({
      preset:
        hasInvalidDates || filters.preset !== "custom"
          ? filters.preset === "custom"
            ? "30d"
            : filters.preset
          : "",
      location: filters.location,
      category: filters.category,
      source_kind: filters.source_kind,
      start_date: hasInvalidDates ? "" : filters.start_date,
      end_date: hasInvalidDates ? "" : filters.end_date,
    });

    let inflight = false;

    const pollLive = () => {
      if (document.visibilityState !== "visible" || inflight) return;
      inflight = true;
      const pathname = window.location.pathname || "";
      const skipDashboardPoll =
        pathname.startsWith("/admin") || pathname.startsWith("/account");
      const tasks: Promise<unknown>[] = [
        apiGet<NotificationPollPayload>(
          "/api/sia/notifications/poll/",
          undefined,
          {
            bypassCache: true,
          },
        ).then((res) => {
          ingestIncomingNotifications(
            res.quick_alerts || [],
            res.unread_alert_count || 0,
          );
        }),
      ];
      if (!skipDashboardPoll) {
        tasks.push(
          apiGet<SIADashboardPayload>(`/api/sia/dashboard/?${query}`, undefined, {
            bypassCache: true,
          }).then((siaRes) => {
            setSiaData(siaRes);
            ingestIncomingNotifications(
              siaRes.quick_alerts || [],
              siaRes.unread_alert_count || 0,
            );
          }),
        );
      }
      Promise.allSettled(tasks).finally(() => {
        inflight = false;
      });
    };

    const intervalId = window.setInterval(pollLive, 8000);
    const onFocusOrVisible = () => {
      if (document.visibilityState === "visible") {
        pollLive();
      }
    };
    document.addEventListener("visibilitychange", onFocusOrVisible);
    window.addEventListener("focus", onFocusOrVisible);

    return () => {
      window.clearInterval(intervalId);
      document.removeEventListener("visibilitychange", onFocusOrVisible);
      window.removeEventListener("focus", onFocusOrVisible);
    };
  }, [session?.authenticated, filters, ingestIncomingNotifications]);

  const dismissToast = useCallback((id: number) => {
    setLiveToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const markAllNotificationsRead = useCallback(async () => {
    if (!session?.csrf_token) return;
    setUnreadAlertCount(0);
    setNotifications((prev) =>
      prev.map((it) => (it.status === "NEW" ? { ...it, status: "SEEN" } : it)),
    );
    setLiveToasts([]);
    try {
      await apiPost("/api/sia/alerts/", session.csrf_token, {
        action: "mark_all_read",
      });
    } catch {
      // Keep UI responsive; next poll reconciles if network failed
    }
  }, [session?.csrf_token]);

  const markNotificationRead = useCallback(
    async (id: number) => {
      if (!session?.csrf_token) return;
      const target = notifications.find((it) => it.id === id);
      if (target && target.status === "NEW") {
        setNotifications((prev) =>
          prev.map((it) => (it.id === id ? { ...it, status: "SEEN" } : it)),
        );
        setUnreadAlertCount((c) => Math.max(0, c - 1));
      }
      setLiveToasts((prev) => prev.filter((it) => it.id !== id));
      try {
        await apiPost("/api/sia/alerts/", session.csrf_token, {
          action: "alert_status",
          id,
          status: "SEEN",
        });
      } catch {
        // Reconciled on next poll
      }
    },
    [session?.csrf_token, notifications],
  );

  const markNotificationUnread = useCallback(
    async (id: number) => {
      if (!session?.csrf_token) return;
      const target = notifications.find((it) => it.id === id);
      if (target && target.status !== "NEW") {
        setNotifications((prev) =>
          prev.map((it) => (it.id === id ? { ...it, status: "NEW" } : it)),
        );
        setUnreadAlertCount((c) => c + 1);
      }
      try {
        await apiPost("/api/sia/alerts/", session.csrf_token, {
          action: "alert_status",
          id,
          status: "NEW",
        });
      } catch {
        // Reconciled on next poll
      }
    },
    [session?.csrf_token, notifications],
  );

  const reportNotificationIssue = useCallback(
    async (id: number, reason: string, note = "") => {
      if (!session?.csrf_token) {
        return "Phiên làm việc chưa sẵn sàng.";
      }
      const res = await apiPost<{ status: string; message?: string }>(
        "/api/sia/alerts/",
        session.csrf_token,
        {
          action: "report_issue",
          id,
          reason,
          note,
        },
      );
      return (
        res.message ||
        "Đã gửi báo cáo sự cố tới Đội ngũ phụ trách hệ thống."
      );
    },
    [session?.csrf_token],
  );

  const signIn = useCallback(
    async (
      username: string,
      password: string,
      portal?: "store_manager" | "system_admin",
    ) => {
      let token = session?.csrf_token || "";
      if (!token) {
        const fresh = await apiGet<SessionPayload>("/api/admin/session/");
        token = fresh.csrf_token;
      }
      baselineInitializedRef.current = false;
      maxSeenAlertIdRef.current = 0;
      const nextSession = await apiPost<SessionPayload>(
        "/api/admin/login/",
        token,
        { username, password, portal },
      );
      setFilters(EMPTY_FILTERS);
      setSession(nextSession);
    },
    [session?.csrf_token],
  );

  const signOut = useCallback(async () => {
    if (!session?.csrf_token) return;
    const nextSession = await apiPost<SessionPayload>(
      "/api/admin/logout/",
      session.csrf_token,
      {},
    );
    setSession(nextSession);
    setSiaData(null);
    setWorkspace(null);
    setNotifications([]);
    setUnreadAlertCount(0);
    setLiveToasts([]);
  }, [session?.csrf_token]);

  const resetFilters = useCallback(() => {
    setFilters(EMPTY_FILTERS);
  }, []);

  const refreshWorkspace = useCallback(() => {
    clearApiCache();
    setRefreshCounter((c) => c + 1);
  }, []);

  const isAdmin = Boolean(
    session?.can_manage_system ||
      session?.sia_role === "ADMIN" ||
      session?.profiles.includes("ADMINISTRATION"),
  );
  const canManageData = Boolean(session?.analytics_manage_access || isAdmin);
  const hideCostProfit = Boolean(session?.hide_cost_profit);

  return (
    <SmartBIContext.Provider
      value={{
        session,
        sessionLoading,
        isAdmin,
        canManageData,
        hideCostProfit,
        filters,
        setFilters,
        resetFilters,
        siaData,
        siaLoading,
        siaError,
        workspace,
        workspaceLoading,
        workspaceError,
        refreshWorkspace,
        signIn,
        signOut,
        quickQuestion,
        setQuickQuestion,
        chatDrawerOpen,
        setChatDrawerOpen,
        notifications,
        unreadAlertCount,
        liveToasts,
        markAllNotificationsRead,
        markNotificationRead,
        markNotificationUnread,
        reportNotificationIssue,
        dismissToast,
      }}
    >
      {children}
    </SmartBIContext.Provider>
  );
}

export const useSmartBI = () => {
  const ctx = useContext(SmartBIContext);
  if (!ctx) {
    throw new Error("useSmartBI must be used inside SmartBIProvider");
  }
  return ctx;
};

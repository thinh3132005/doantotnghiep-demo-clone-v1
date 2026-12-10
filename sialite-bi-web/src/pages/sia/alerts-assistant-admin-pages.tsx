import { PageMeta } from "@/components/shared/page-meta";
import {
  ExcelExportLink,
  SIAKpiCard,
  SIAPageHeader,
  SIAPaginatedSection,
  SIAPanel,
  SIASelect,
  SIASkeletonDashboard,
  ThumbIcon,
} from "@/components/shared/sia-ui";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useSmartBI } from "@/contexts";
import { useLocale } from "@/i18n";
import { EyeCloseIcon, EyeIcon, XIcon } from "@/icons";
import {
  SmartBIDynamicChart,
  SmartBIWaterfallChart,
} from "@/pages/smartbi/chart-widgets";
import {
  apiGet,
  apiPost,
  apiUpload,
  buildQueryString,
  formatActivityActionLabel,
  formatDataCellValue,
  formatDataColumnLabel,
  formatFullDate,
  formatPct,
  formatSyncSourceLabel,
  formatSyncStatusLabel,
  formatViEnum,
  isNumericDataColumn,
  peekApiCache,
  type ChartSpec,
  type SyncLogRow,
} from "@/services/smartbi-api";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type ChangeEvent,
  type FormEvent,
} from "react";
import { Link, Navigate, useLocation, useSearchParams } from "react-router";

interface AlertsAnomaliesPayload {
  ai_badge: string;
  evaluation: {
    planted_events: number;
    detected_ground_truth: number;
    recall_pct: number;
    precision_pct: number;
    reviewed_true: number;
    reviewed_false: number;
  };
  anomalies: {
    id: number;
    date: string;
    location_code: string;
    category_name: string;
    anomaly_kind: "BUSINESS" | "DATA_QUALITY";
    severity: string;
    actual_value: number | null;
    expected_value: number;
    deviation_pct: number;
    feedback: string;
    explanation: string;
  }[];
  alerts: {
    id: number;
    alert_type: string;
    severity: string;
    location_code: string;
    sku: string;
    title: string;
    message: string;
    current_stock: number | null;
    rop: number | null;
    in_transit_qty: number | null;
    days_until_stockout: number | null;
    status: string;
    created_at: string;
  }[];
  waterfall: {
    steps?: {
      label: string;
      type: "total" | "increase" | "decrease";
      start: number;
      end: number;
      delta: number;
    }[];
  };
  preferences: {
    receive_low_stock_alert: boolean;
    receive_anomaly_alert: boolean;
  };
}

/**
 * SCR-07: Bất thường & Cảnh báo (M07 & M10, UC-08, Mục 13.4)
 */
export function SIAAlertsPage() {
  const { session, filters, hideCostProfit, refreshWorkspace } = useSmartBI();
  const alertsUrl = `/api/sia/alerts/?${buildQueryString({ location: filters.location })}`;
  const initialAlerts = peekApiCache<AlertsAnomaliesPayload>(alertsUrl);
  const [data, setData] = useState<AlertsAnomaliesPayload | null>(initialAlerts);
  const [tab, setTab] = useState<"alerts" | "anomalies">("alerts");
  const [lowStockPref, setLowStockPref] = useState(
    initialAlerts?.preferences.receive_low_stock_alert ?? true,
  );
  const [anomPref, setAnomPref] = useState(
    initialAlerts?.preferences.receive_anomaly_alert ?? true,
  );
  const [notice, setNotice] = useState("");

  const loadAll = useCallback(() => {
    apiGet<AlertsAnomaliesPayload>(alertsUrl)
      .then((res) => {
        setData(res);
        setLowStockPref(res.preferences.receive_low_stock_alert);
        setAnomPref(res.preferences.receive_anomaly_alert);
      })
      .catch(() => {});
  }, [alertsUrl]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const markAlert = async (id: number, status: string) => {
    if (!session?.csrf_token) return;
    await apiPost("/api/sia/alerts/", session.csrf_token, {
      action: "alert_status",
      id,
      status,
    });
    loadAll();
    refreshWorkspace();
  };

  const markAnomaly = async (
    id: number,
    feedback: "TRUE_POSITIVE" | "FALSE_POSITIVE",
  ) => {
    if (!session?.csrf_token) return;
    await apiPost("/api/sia/alerts/", session.csrf_token, {
      action: "anomaly_feedback",
      id,
      feedback,
    });
    loadAll();
  };

  const handleSavePrefs = async (e: FormEvent) => {
    e.preventDefault();
    if (!session?.csrf_token) return;
    await apiPost("/api/sia/alerts/", session.csrf_token, {
      action: "update_prefs",
      receive_low_stock_alert: lowStockPref,
      receive_anomaly_alert: anomPref,
    });
    setNotice("Đã lưu tùy chọn nhận cảnh báo cá nhân.");
  };

  return (
    <>
      <PageMeta
        title="Bất thường & Cảnh báo | SIA-Lite"
        description="Phát hiện bất thường kinh doanh & dữ liệu, đánh giá Precision/Recall và xử lý cảnh báo tồn kho"
      />
      <SIAPageHeader
        title="Cảnh báo vận hành"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-lg border border-slate-200/90 bg-slate-100/80 p-0.5 dark:border-slate-700/80 dark:bg-slate-900">
              <button
                type="button"
                onClick={() => setTab("alerts")}
                className={`rounded-md px-3 py-1.5 text-xs font-semibold tabular-nums transition ${
                  tab === "alerts"
                    ? "bg-white text-slate-900 shadow-xs dark:bg-slate-800 dark:text-white"
                    : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
                }`}
              >
                Cảnh báo tồn ({data?.alerts.length || 0})
              </button>
              <button
                type="button"
                onClick={() => setTab("anomalies")}
                className={`rounded-md px-3 py-1.5 text-xs font-semibold tabular-nums transition ${
                  tab === "anomalies"
                    ? "bg-white text-slate-900 shadow-xs dark:bg-slate-800 dark:text-white"
                    : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
                }`}
              >
                Sự kiện bất thường ({data?.anomalies.length || 0})
              </button>
            </div>
          </div>
        }
      />

      {notice && (
        <div className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50/80 p-3.5 text-xs font-medium text-emerald-800 dark:border-emerald-500/30 dark:bg-emerald-500/12 dark:text-emerald-200">
          {notice}
        </div>
      )}

      {!data && <SIASkeletonDashboard />}

      {data && (
        <div className="space-y-5">
          {/* Section 13.4 Recall & Precision Metrics + ALR-05 Preferences */}
          <div className="grid grid-cols-12 gap-5">
            <div className="col-span-12 grid auto-rows-fr grid-cols-1 gap-4 @sm:grid-cols-3 @5xl:col-span-7">
              <SIAKpiCard
                label="Tỷ lệ phát hiện · Recall"
                value={formatPct(data.evaluation.recall_pct)}
                badge={
                  <Badge color="success" size="sm">
                    Đạt chuẩn ≥ 80%
                  </Badge>
                }
                subtext={`Phát hiện ${data.evaluation.detected_ground_truth}/${data.evaluation.planted_events} sự kiện kiểm thử`}
              />
              <SIAKpiCard
                label="Độ chuẩn xác · Precision"
                value={formatPct(data.evaluation.precision_pct)}
                subtext={`Đúng: ${data.evaluation.reviewed_true} · Báo sai: ${data.evaluation.reviewed_false}`}
              />
              <SIAKpiCard
                label="Cơ chế chống lặp cảnh báo"
                value="Tự động khử trùng"
                subtext="Tự chuyển Đã giải quyết khi tồn vượt trên ROP"
              />
            </div>

            <form
              onSubmit={(e) => void handleSavePrefs(e)}
              className="col-span-12 flex flex-col justify-between rounded-xl border border-slate-200/90 bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)] sm:p-5 @5xl:col-span-5 dark:border-slate-800/90 dark:bg-[#131C2E]"
            >
              <div>
                <h4 className="text-xs font-semibold text-slate-900 dark:text-white">
                  Tùy chọn Nhận Cảnh báo Vận hành
                </h4>
                <div className="mt-2.5 flex flex-wrap items-center gap-4 text-xs text-slate-700 dark:text-slate-300">
                  <label className="flex cursor-pointer items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={lowStockPref}
                      onChange={(e) => setLowStockPref(e.target.checked)}
                      className="rounded border-slate-300 text-brand-600 focus:ring-brand-500"
                    />
                    <span>Sắp hết hàng / Hết hàng</span>
                  </label>
                  <label className="flex cursor-pointer items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={anomPref}
                      onChange={(e) => setAnomPref(e.target.checked)}
                      className="rounded border-slate-300 text-brand-600 focus:ring-brand-500"
                    />
                    <span>Bất thường mức Cao</span>
                  </label>
                </div>
              </div>
              <div className="mt-3 flex justify-end">
                <Button type="submit" size="sm" className="h-9 px-4">
                  Lưu tùy chọn
                </Button>
              </div>
            </form>
          </div>

          {tab === "alerts" ? (
            <SIAPanel
              title="Luồng Xử lý Cảnh báo Tồn kho"
              subtitle="Theo dõi trạng thái từ Phát sinh → Đã xem → Đã xử lý hoặc đánh dấu Cảnh báo sai"
            >
              <SIAPaginatedSection rows={data.alerts} pageSize={10}>
                {(pageAlerts) => (
                  <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
                    <table className="w-full text-xs">
                      <thead>
                        <tr className="border-b border-slate-200 text-slate-600 dark:border-slate-800">
                          <th className="text-start">Mức độ</th>
                          <th className="text-start">Cửa hàng / SKU</th>
                          <th className="text-start">Nội dung cảnh báo</th>
                          <th className="text-end">Dự kiến hết</th>
                          <th className="text-center">Trạng thái</th>
                          <th className="text-end">Thao tác</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                        {pageAlerts.map((al) => (
                          <tr key={al.id}>
                            <td className="whitespace-nowrap">
                              <Badge
                                size="sm"
                                color={
                                  al.severity === "HIGH" ? "error" : "warning"
                                }
                              >
                                {al.severity === "HIGH" ? "Cao" : "Trung bình"}
                              </Badge>
                            </td>
                            <td className="font-mono font-semibold whitespace-nowrap">
                              {al.location_code} {al.sku ? `· ${al.sku}` : ""}
                            </td>
                            <td className="min-w-64">
                              <strong className="block">{al.title}</strong>
                              <span className="text-slate-500 dark:text-slate-300">
                                {al.message}
                              </span>
                            </td>
                            <td className="text-end whitespace-nowrap tabular-nums">
                              {al.days_until_stockout !== null
                                ? `${al.days_until_stockout} ngày`
                                : "—"}
                            </td>
                            <td className="text-center whitespace-nowrap">
                              <Badge
                                size="sm"
                                color={
                                  al.status === "HANDLED" ||
                                  al.status === "RESOLVED"
                                    ? "success"
                                    : al.status === "FALSE_ALARM"
                                      ? "light"
                                      : "warning"
                                }
                              >
                                {al.status === "NEW"
                                  ? "Mới phát sinh"
                                  : al.status === "SEEN"
                                    ? "Đã xem"
                                    : al.status === "HANDLED"
                                      ? "Đã xử lý"
                                      : al.status === "FALSE_ALARM"
                                        ? "Cảnh báo sai"
                                        : "Đã giải quyết"}
                              </Badge>
                            </td>
                            <td className="text-end whitespace-nowrap">
                              <div className="inline-flex gap-1.5">
                                {al.status === "NEW" && (
                                  <Button
                                    type="button"
                                    variant="outline"
                                    size="sm"
                                    className="h-7 px-2.5 text-[11px] whitespace-nowrap"
                                    onClick={() => void markAlert(al.id, "SEEN")}
                                  >
                                    Đã xem
                                  </Button>
                                )}
                                <Button
                                  type="button"
                                  size="sm"
                                  className="h-7 px-2.5 text-[11px] whitespace-nowrap"
                                  onClick={() => void markAlert(al.id, "HANDLED")}
                                >
                                  Đã xử lý
                                </Button>
                                <Button
                                  type="button"
                                  variant="outline"
                                  size="sm"
                                  className="h-7 px-2.5 text-[11px] whitespace-nowrap"
                                  onClick={() =>
                                    void markAlert(al.id, "FALSE_ALARM")
                                  }
                                >
                                  Báo sai
                                </Button>
                              </div>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </SIAPaginatedSection>
            </SIAPanel>
          ) : (
            <div className="space-y-5">
              {/* AD-04 Waterfall */}
              {!hideCostProfit && data.waterfall?.steps && (
                <SIAPanel
                  title="Biểu đồ Thác nước Đóng góp Biến động Doanh thu"
                  subtitle="Phân rã mức tăng giảm doanh thu giữa hai kỳ theo từng ngành hàng"
                >
                  <SmartBIWaterfallChart steps={data.waterfall.steps} />
                </SIAPanel>
              )}

              {/* AD-01..AD-03 Anomaly Table */}
              <SIAPanel
                title="Sự kiện Bất thường Kinh doanh & Nghi lỗi Dữ liệu"
                subtitle="Xác nhận thực tế Đúng hoặc Cảnh báo sai để hiệu chuẩn độ chính xác Precision"
              >
                <SIAPaginatedSection rows={data.anomalies} pageSize={10}>
                  {(pageAnomalies) => (
                    <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
                      <table className="w-full text-xs">
                        <thead>
                          <tr className="border-b border-slate-200 text-slate-600 dark:border-slate-800">
                            <th className="text-start">Ngày</th>
                            <th className="text-start">Cửa hàng</th>
                            <th className="text-start">Phân loại</th>
                            <th className="text-end">Mức lệch</th>
                            <th className="text-start">Giải thích</th>
                            <th className="text-end">Xác nhận thực tế</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                          {pageAnomalies.map((a) => (
                            <tr key={a.id}>
                              <td className="font-semibold whitespace-nowrap tabular-nums">
                                {formatFullDate(a.date)}
                              </td>
                              <td className="font-mono font-semibold whitespace-nowrap">
                                {formatViEnum(a.location_code)}
                              </td>
                              <td className="whitespace-nowrap">
                                <Badge
                                  size="sm"
                                  color={
                                    a.anomaly_kind === "DATA_QUALITY"
                                      ? "error"
                                      : "info"
                                  }
                                >
                                  {a.anomaly_kind === "DATA_QUALITY"
                                    ? "Nghi lỗi dữ liệu"
                                    : "Bất thường KD"}
                                </Badge>
                              </td>
                              <td className="text-end font-bold whitespace-nowrap tabular-nums">
                                {formatPct(a.deviation_pct, true)} ·{" "}
                                {formatViEnum(a.severity)}
                              </td>
                              <td className="min-w-60">{a.explanation}</td>
                              <td className="text-end whitespace-nowrap">
                                <div className="inline-flex gap-1.5">
                                  <Button
                                    type="button"
                                    size="sm"
                                    variant={
                                      a.feedback === "TRUE_POSITIVE"
                                        ? "default"
                                        : "outline"
                                    }
                                    className="h-7 px-2.5 text-[11px] whitespace-nowrap"
                                    onClick={() =>
                                      void markAnomaly(a.id, "TRUE_POSITIVE")
                                    }
                                  >
                                    Đúng
                                  </Button>
                                  <Button
                                    type="button"
                                    size="sm"
                                    variant={
                                      a.feedback === "FALSE_POSITIVE"
                                        ? "destructive"
                                        : "outline"
                                    }
                                    className="h-7 px-2.5 text-[11px] whitespace-nowrap"
                                    onClick={() =>
                                      void markAnomaly(a.id, "FALSE_POSITIVE")
                                    }
                                  >
                                    Cảnh báo sai
                                  </Button>
                                </div>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </SIAPaginatedSection>
              </SIAPanel>
            </div>
          )}
        </div>
      )}
    </>
  );
}

interface ChatTurn {
  log_id: number;
  question: string;
  ai_badge: string;
  blocked: boolean;
  answer: string;
  sql: string;
  understood: Record<string, string>;
  rows: Record<string, unknown>[];
  chart_spec: ChartSpec | null;
  rating?: number;
  showSql?: boolean;
}

const PROMPT_GROUPS = [
  {
    id: "revenue",
    title: "Doanh thu & Tăng trưởng",
    accent: "text-teal-700 bg-teal-50 border-teal-200 dark:text-teal-300 dark:bg-teal-500/15 dark:border-teal-500/30",
    dot: "bg-teal-500",
    prompts: [
      "Doanh thu thuần hôm qua?",
      "DT tháng này so với cùng kỳ năm ngoái?",
      "doanh thu nganh do uong tuan truoc",
    ],
  },
  {
    id: "products",
    title: "Sản phẩm & Cửa hàng",
    accent: "text-sky-700 bg-sky-50 border-sky-200 dark:text-sky-300 dark:bg-sky-500/15 dark:border-sky-500/30",
    dot: "bg-sky-500",
    prompts: [
      "Top 10 sản phẩm bán chạy tháng này",
      "Còn cửa hàng CH02 thì sao?",
    ],
  },
  {
    id: "inventory",
    title: "Cảnh báo Tồn kho",
    accent: "text-amber-700 bg-amber-50 border-amber-200 dark:text-amber-300 dark:bg-amber-500/15 dark:border-amber-500/30",
    dot: "bg-amber-500",
    prompts: [
      "Bao nhiêu SKU nhóm A đang hết hàng hoặc sắp hết hàng?",
      "SKU nào không bán được trong 90 ngày?",
    ],
  },
  {
    id: "planning",
    title: "Kế hoạch Đặt hàng",
    accent: "text-violet-700 bg-violet-50 border-violet-200 dark:text-violet-300 dark:bg-violet-500/15 dark:border-violet-500/30",
    dot: "bg-violet-500",
    prompts: [
      "Tuần này cần đặt những mặt hàng nào từ nhà cung cấp NCC01?",
    ],
  },
];

const COMPACT_PROMPTS = [
  "Doanh thu thuần hôm qua?",
  "Top 10 sản phẩm bán chạy tháng này",
  "Bao nhiêu SKU nhóm A đang hết hàng hoặc sắp hết hàng?",
  "SKU nào không bán được trong 90 ngày?",
];

interface SharedChatState {
  turns: ChatTurn[];
  convContext: Record<string, unknown>;
}

const SHARED_CHAT_BY_USER = new Map<string, SharedChatState>();

function loadSharedChat(username: string): SharedChatState {
  const key = username || "anonymous";
  const inMem = SHARED_CHAT_BY_USER.get(key);
  if (inMem) return inMem;
  try {
    const raw = sessionStorage.getItem(`sialite_chat_${key}`);
    if (raw) {
      const parsed = JSON.parse(raw) as SharedChatState;
      if (Array.isArray(parsed.turns)) {
        const state: SharedChatState = {
          turns: parsed.turns,
          convContext: parsed.convContext || {},
        };
        SHARED_CHAT_BY_USER.set(key, state);
        return state;
      }
    }
  } catch {
    // Ignore storage errors
  }
  const empty: SharedChatState = { turns: [], convContext: {} };
  SHARED_CHAT_BY_USER.set(key, empty);
  return empty;
}

function saveSharedChat(username: string, state: SharedChatState) {
  const key = username || "anonymous";
  SHARED_CHAT_BY_USER.set(key, state);
  try {
    sessionStorage.setItem(`sialite_chat_${key}`, JSON.stringify(state));
  } catch {
    // Ignore quota errors
  }
}

function AssistantChatCore({ compact = false }: { compact?: boolean }) {
  const { session, quickQuestion, setQuickQuestion } = useSmartBI();
  const locale = useLocale();
  const userKey = session?.username || "anonymous";
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<ChatTurn[]>(() => loadSharedChat(userKey).turns);
  const [convContext, setConvContext] = useState<Record<string, unknown>>(
    () => loadSharedChat(userKey).convContext,
  );
  const [busy, setBusy] = useState(false);
  const [pendingQuestion, setPendingQuestion] = useState("");
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const saved = loadSharedChat(userKey);
    setTurns(saved.turns);
    setConvContext(saved.convContext);
  }, [userKey]);

  useEffect(() => {
    saveSharedChat(userKey, { turns, convContext });
  }, [userKey, turns, convContext]);

  const sendAsk = useCallback(
    async (qText: string) => {
      const trimmed = qText.trim();
      if (!trimmed || !session?.csrf_token) return;
      setBusy(true);
      setPendingQuestion(trimmed);
      try {
        const res = await apiPost<ChatTurn & { context: Record<string, unknown> }>(
          "/api/sia/assistant/",
          session.csrf_token,
          {
            action: "ask",
            question: trimmed,
            context: convContext,
            lang: locale,
          },
        );
        const nextCtx = res.context || {};
        setConvContext(nextCtx);
        setTurns((prev) => {
          const next = [
            ...prev.slice(-19),
            { ...res, question: res.question || trimmed },
          ];
          saveSharedChat(userKey, { turns: next, convContext: nextCtx });
          return next;
        });
      } finally {
        setBusy(false);
        setPendingQuestion("");
      }
    },
    [session?.csrf_token, convContext, userKey, locale],
  );

  useEffect(() => {
    if (turns.length > 0 || busy) {
      bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
    }
  }, [turns.length, busy]);

  useEffect(() => {
    if (quickQuestion) {
      const q = quickQuestion;
      setQuickQuestion("");
      setQuestion("");
      void sendAsk(q);
    }
  }, [quickQuestion, setQuickQuestion, sendAsk]);

  const composerBlock = (
    <div className="sticky bottom-3 z-20 space-y-2 pt-2">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (!question.trim() || busy) return;
          const q = question;
          setQuestion("");
          void sendAsk(q);
        }}
        className="flex items-center gap-2 rounded-full border border-slate-200/90 bg-white/95 py-1.5 ps-3 pe-1.5 shadow-[0_8px_28px_-6px_rgba(15,23,42,0.16)] backdrop-blur-md transition-all duration-200 focus-within:border-teal-500/70 focus-within:ring-4 focus-within:ring-teal-500/15 dark:border-slate-700/80 dark:bg-[#131C2E]/95 dark:shadow-[0_10px_32px_-8px_rgba(0,0,0,0.65)] dark:focus-within:border-teal-400/60 dark:focus-within:ring-teal-400/15"
      >
        <div className="flex size-9 shrink-0 items-center justify-center rounded-full bg-teal-50 text-teal-600 dark:bg-teal-500/15 dark:text-teal-300">
          <svg viewBox="0 0 24 24" fill="none" className="size-4.5" stroke="currentColor" strokeWidth="2">
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="m21 21-4.35-4.35m0 0A7.5 7.5 0 1 0 6.05 6.05a7.5 7.5 0 0 0 10.6 10.6Z"
            />
          </svg>
        </div>
        <input
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Hỏi bất cứ điều gì về doanh thu, tồn kho, top sản phẩm, đề xuất đặt hàng..."
          className="h-10 min-w-0 flex-1 appearance-none border-0 bg-transparent px-1.5 text-sm text-slate-900 shadow-none ring-0 placeholder:text-slate-400 focus:border-0 focus:ring-0 focus:outline-none dark:text-white dark:placeholder:text-slate-400"
        />
        {turns.length > 0 && !compact && (
          <button
            type="button"
            onClick={() => {
              setTurns([]);
              setConvContext({});
            }}
            className="hidden h-9 shrink-0 rounded-full px-3.5 text-xs font-medium text-slate-500 transition hover:bg-slate-100 hover:text-slate-800 sm:inline-flex sm:items-center dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-200"
          >
            Cuộc hỏi mới
          </button>
        )}
        <button
          type="submit"
          disabled={busy || !question.trim()}
          className="inline-flex h-10 shrink-0 items-center gap-1.5 rounded-full bg-teal-600 px-5 text-xs font-semibold text-white shadow-xs transition hover:bg-teal-700 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-teal-600 dark:hover:bg-teal-500"
        >
          <span>{busy ? "Đang tìm…" : "Hỏi ngay"}</span>
          {!busy && (
            <svg viewBox="0 0 20 20" fill="currentColor" className="size-3.5">
              <path
                fillRule="evenodd"
                d="M3 10a.75.75 0 0 1 .75-.75h10.638L10.23 5.29a.75.75 0 1 1 1.04-1.08l5.5 5.25a.75.75 0 0 1 0 1.08l-5.5 5.25a.75.75 0 1 1-1.04-1.08l4.158-3.96H3.75A.75.75 0 0 1 3 10Z"
                clipRule="evenodd"
              />
            </svg>
          )}
        </button>
      </form>
      {!compact && (
        <div className="flex flex-wrap items-center justify-between gap-2 px-4 text-[11px] text-slate-500 dark:text-slate-400">
          <span>Hỗ trợ tiếng Việt có dấu, không dấu hoặc viết tắt (DT, LN, SL, CH01, NCC01…)</span>
          <span className="inline-flex items-center gap-1.5 font-medium text-teal-700 dark:text-teal-400">
            <span className="size-1.5 rounded-full bg-emerald-500" />
            Truy vấn chỉ đọc an toàn theo phân quyền cửa hàng (RLS)
          </span>
        </div>
      )}
    </div>
  );

  return (
    <div
      className={`flex flex-col justify-between gap-5 ${
        compact ? "min-h-full" : "min-h-[calc(100vh-215px)]"
      }`}
    >
      <div className="flex-1 space-y-5">
        {/* Compact quick chips */}
        {compact && turns.length === 0 && (
          <div className="flex flex-wrap gap-1.5">
            {COMPACT_PROMPTS.map((p) => (
              <button
                key={p}
                type="button"
                disabled={busy}
                onClick={() => void sendAsk(p)}
                className="rounded-lg border border-slate-200/90 bg-white px-2.5 py-1.5 text-left text-[11px] font-medium text-slate-700 transition hover:border-teal-500 hover:bg-teal-50/40 hover:text-teal-800 dark:border-slate-800 dark:bg-[#131C2E] dark:text-slate-300"
              >
                {p}
              </button>
            ))}
          </div>
        )}

      {/* Rich Categorized Welcome State (Full Page, Empty) */}
      {!compact && turns.length === 0 && !busy && (
        <div className="space-y-4">
          <div className="rounded-2xl border border-slate-200/80 bg-white p-6 dark:border-slate-800 dark:bg-[#131C2E]">
            <h3 className="text-base font-bold text-slate-900 dark:text-white">
              Chọn nhanh một câu hỏi mẫu theo chủ đề bên dưới
            </h3>
            <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
              Mỗi câu trả lời đều kèm giải thích ngắn gọn bằng tiếng Việt, biểu đồ trực quan, bảng số liệu chi tiết và câu lệnh SQL minh bạch.
            </p>
            <div className="mt-4 grid grid-cols-1 gap-3.5 md:grid-cols-2">
              {PROMPT_GROUPS.map((grp) => (
                <div
                  key={grp.id}
                  className="rounded-xl border border-slate-200/80 bg-white/90 p-4 shadow-[0_1px_3px_rgba(15,23,42,0.03)] dark:border-slate-800 dark:bg-[#0F172A]/80"
                >
                  <div className="mb-2.5 flex items-center gap-2">
                    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${grp.accent}`}>
                      <span className={`size-1.5 rounded-full ${grp.dot}`} />
                      {grp.title}
                    </span>
                  </div>
                  <div className="space-y-1.5">
                    {grp.prompts.map((p) => (
                      <button
                        key={p}
                        type="button"
                        onClick={() => void sendAsk(p)}
                        className="group flex w-full items-center justify-between gap-2 rounded-lg border border-transparent bg-slate-50/90 px-3 py-2 text-left text-xs font-medium text-slate-700 transition hover:border-teal-300 hover:bg-teal-50/50 hover:text-teal-900 dark:bg-slate-800/60 dark:text-slate-200 dark:hover:border-teal-500/40 dark:hover:bg-teal-500/10"
                      >
                        <span>{p}</span>
                        <span className="shrink-0 text-slate-400 transition group-hover:translate-x-0.5 group-hover:text-teal-600">
                          →
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Conversation Turns */}
      <div className="space-y-5">
        {turns.map((t) => (
          <div key={t.log_id} className="space-y-3">
            {/* User question bubble */}
            <div className="flex justify-end">
              <div className="max-w-[85%] rounded-2xl rounded-tr-sm bg-teal-700 px-4 py-2.5 text-sm font-medium text-white shadow-xs">
                {t.question}
              </div>
            </div>

            {/* AI Answer Bubble (clean, no AI slop metadata pills) */}
            <div className="max-w-[95%] rounded-2xl rounded-tl-sm border border-slate-200/90 bg-white px-4 py-3.5 shadow-[0_2px_10px_rgba(15,23,42,0.04)] dark:border-slate-800/90 dark:bg-[#131C2E]">
              {/* Main Answer Text */}
              <p className="whitespace-pre-line text-sm leading-relaxed text-slate-800 dark:text-slate-100">
                {t.answer}
              </p>

              {/* Smooth Recharts Visualization */}
              {t.chart_spec && !compact && t.chart_spec.data.length > 1 && (
                <div className="mt-3.5 rounded-xl border border-slate-200/80 bg-slate-50/40 p-4 dark:border-slate-800 dark:bg-slate-900/40">
                  <SmartBIDynamicChart spec={t.chart_spec} />
                </div>
              )}

              {/* Data Table */}
              {t.rows.length > 0 && (
                <div className="mt-3.5">
                  <SIAPaginatedSection rows={t.rows} pageSize={10}>
                    {(pageRows, startIndex) => (
                      <div className="overflow-x-auto rounded-xl border border-slate-200/80 dark:border-slate-800">
                        <table className="w-full text-xs">
                          <thead className="bg-slate-50/95 dark:bg-slate-900/95">
                            <tr className="border-b border-slate-200 dark:border-slate-800">
                              {Object.keys(t.rows[0]).map((col) => {
                                const isNum = isNumericDataColumn(
                                  col,
                                  t.rows[0][col],
                                );
                                return (
                                  <th
                                    key={col}
                                    className={`px-3 py-2 font-semibold text-slate-600 dark:text-slate-300 ${isNum ? "text-end" : "text-start"}`}
                                  >
                                    {formatDataColumnLabel(col)}
                                  </th>
                                );
                              })}
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                            {pageRows.map((r, rIdx) => (
                              <tr
                                key={startIndex + rIdx}
                                className="transition hover:bg-slate-50/80 dark:hover:bg-slate-800/40"
                              >
                                {Object.entries(r).map(([col, val], cIdx) => {
                                  const isNum = isNumericDataColumn(
                                    col,
                                    val ?? t.rows[0][col],
                                  );
                                  return (
                                    <td
                                      key={cIdx}
                                      className={`px-3 py-2 tabular-nums ${
                                        isNum
                                          ? "text-end font-semibold text-slate-900 whitespace-nowrap dark:text-white"
                                          : "text-start text-slate-700 dark:text-slate-200"
                                      }`}
                                    >
                                      {formatDataCellValue(col, val)}
                                    </td>
                                  );
                                })}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </SIAPaginatedSection>
                </div>
              )}
            </div>
          </div>
        ))}
      </div>

      {/* Pending / Thinking Bubble at the bottom */}
      {busy && pendingQuestion && (
        <div className="space-y-3">
          <div className="flex justify-end">
            <div className="max-w-[82%] rounded-2xl rounded-tr-sm bg-teal-700 px-4 py-2.5 text-sm font-medium text-white shadow-xs">
              {pendingQuestion}
            </div>
          </div>
          <div className="flex items-center gap-3 rounded-2xl border border-slate-200/90 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-[#131C2E]">
            <div className="flex size-8 items-center justify-center rounded-xl bg-teal-50 text-teal-700 dark:bg-teal-500/15 dark:text-teal-300">
              <span className="size-2.5 animate-ping rounded-full bg-teal-600" />
            </div>
            <div className="text-xs font-medium text-slate-600 dark:text-slate-300">
              Đang trả lời…
            </div>
          </div>
        </div>
      )}
      <div ref={bottomRef} />
      </div>

      {/* Bottom Sticky Chat Composer */}
      {composerBlock}
    </div>
  );
}

/**
 * SCR-09 (Trang đầy đủ): Trợ lý Hỏi đáp AI Tiếng Việt
 */
export function SIAAssistantPage() {
  return (
    <>
      <PageMeta
        title="Tra cứu số liệu AI | SIA-Lite"
        description="Tra cứu số liệu bán hàng và tồn kho bằng câu hỏi tiếng Việt"
      />
      <SIAPageHeader
        title="Trợ lý Tra cứu Số liệu AI"
        subtitle="Đặt câu hỏi trực tiếp bằng tiếng Việt để tra cứu doanh thu, tồn kho, biểu đồ và nhận tư vấn vận hành."
      />
      <AssistantChatCore />
    </>
  );
}

/**
 * SCR-09 (Bong bóng chat nổi góc dưới bên phải): Floating AI Chat Widget
 */
export function SIAAssistantDrawer() {
  const { chatDrawerOpen, setChatDrawerOpen } = useSmartBI();
  const { pathname } = useLocation();

  if (pathname === "/assistant" || pathname === "/ai/assistant") {
    return null;
  }

  return (
    <>
      {/* Cửa sổ chat nổi ngay trên bong bóng */}
      {chatDrawerOpen && (
        <div className="fixed right-5 bottom-22 z-99999 flex h-[600px] max-h-[calc(100vh-7.5rem)] w-[430px] max-w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-2xl border border-slate-200/90 bg-white shadow-2xl shadow-slate-950/20 dark:border-slate-700/80 dark:bg-[#0F172A]">
          <div className="flex shrink-0 items-center justify-between border-b border-teal-800 bg-teal-700 px-4 py-3 text-white dark:border-slate-800">
            <div className="flex items-center gap-2.5">
              <div className="flex size-8 items-center justify-center rounded-full bg-white/15">
                <svg
                  className="size-4 text-white"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth={2}
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    d="M8 10h.01M12 10h.01M16 10h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z"
                  />
                </svg>
              </div>
              <div>
                <h3 className="text-sm font-bold leading-tight text-white">
                  Hỏi đáp dữ liệu SIA-Lite
                </h3>
                <p className="text-[11px] text-teal-100">
                  Tra cứu nhanh doanh thu, tồn kho &amp; vận hành
                </p>
              </div>
            </div>
            <div className="flex items-center gap-1">
              <Link
                to="/assistant"
                onClick={() => setChatDrawerOpen(false)}
                title="Mở toàn màn hình"
                className="rounded-lg px-2 py-1 text-[11px] font-semibold text-teal-50 transition-colors hover:bg-white/15 hover:text-white"
              >
                Mở rộng ↗
              </Link>
              <button
                type="button"
                aria-label="Đóng khung trợ lý AI"
                onClick={() => setChatDrawerOpen(false)}
                className="flex size-7 items-center justify-center rounded-lg text-teal-50 transition-colors hover:bg-white/15 hover:text-white"
              >
                <XIcon className="size-4" />
              </button>
            </div>
          </div>

          <div className="custom-scrollbar min-h-0 flex-1 overflow-y-auto bg-slate-50/60 p-3.5 dark:bg-[#0B1220]">
            <AssistantChatCore compact />
          </div>
        </div>
      )}

      {/* Bong bóng chat nhỏ cố định góc dưới bên phải */}
      <div className="group fixed right-5 bottom-5 z-99999 flex items-center gap-2.5">
        {!chatDrawerOpen && (
          <span className="pointer-events-none hidden translate-x-1 rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 opacity-0 shadow-md transition-all duration-200 group-hover:translate-x-0 group-hover:opacity-100 sm:inline-block dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200">
            Hỏi đáp dữ liệu
          </span>
        )}
        <button
          type="button"
          onClick={() => setChatDrawerOpen(!chatDrawerOpen)}
          aria-label={chatDrawerOpen ? "Đóng hộp hỏi đáp dữ liệu" : "Mở hộp hỏi đáp dữ liệu"}
          title={chatDrawerOpen ? "Đóng hộp hỏi đáp dữ liệu" : "Hỏi đáp dữ liệu"}
          className="relative flex size-13 items-center justify-center rounded-full bg-teal-700 text-white shadow-lg shadow-slate-900/20 ring-2 ring-white transition-colors hover:bg-teal-800 active:scale-95 dark:ring-slate-900"
        >
          {chatDrawerOpen ? (
            <XIcon className="size-5" />
          ) : (
            <svg
              className="size-5"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth={2}
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M8 10h.01M12 10h.01M16 10h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z"
              />
            </svg>
          )}
        </button>
      </div>
    </>
  );
}

interface AdminPayload {
  users: {
    id: number;
    username: string;
    full_name?: string;
    email?: string;
    phone?: string;
    department?: string;
    created_at?: string;
    is_active: boolean;
    role: string;
    role_label: string;
    stores: string[];
  }[];
  roles: { code: string; label: string }[];
  locations: { code: string; name: string }[];
  params: {
    service_level_a: number;
    service_level_b: number;
    service_level_c: number;
    abc_a_pct: number;
    abc_b_pct: number;
    xyz_x_cv: number;
    xyz_y_cv: number;
    dead_stock_days: number;
    slow_moving_doh: number;
    order_cycle_days: number;
    anomaly_min_amount: number;
    smtp_host: string;
    smtp_port: number;
    smtp_user: string;
    smtp_password: string;
  };
  activity_logs: {
    id: number;
    actor: string;
    action_type: string;
    target_summary: string;
    detail: string;
    created_at: string;
  }[];
  chat_logs: {
    id: number;
    username: string;
    question: string;
    generated_sql: string;
    was_blocked: boolean;
    row_count: number;
    rating: number;
    created_at: string;
  }[];
}

/**
 * SCR-10: Quản trị Hệ thống (M01: ADM-02, ADM-06, ADM-07)
 */
export function SIAAdminSettingsPage() {
  const { isAdmin, session, refreshWorkspace } = useSmartBI();
  const [tab, setTab] = useState<"users" | "params" | "logs">("users");
  const initialAdmin = peekApiCache<AdminPayload>("/api/sia/admin/");
  const [data, setData] = useState<AdminPayload | null>(initialAdmin);
  const [uname, setUname] = useState("");
  const [uFullName, setUFullName] = useState("");
  const [uEmail, setUEmail] = useState("");
  const [pwd, setPwd] = useState("");
  const [confirmPwd, setConfirmPwd] = useState("");
  const [showPwd, setShowPwd] = useState(false);
  const [showConfirmPwd, setShowConfirmPwd] = useState(false);
  const [showSmtpPwd, setShowSmtpPwd] = useState(false);
  const [uRole, setURole] = useState("STORE_MANAGER");
  const [uStores, setUStores] = useState<string[]>(["CH01"]);
  const [uActive, setUActive] = useState(true);
  const [paramsForm, setParamsForm] = useState<AdminPayload["params"] | null>(
    initialAdmin?.params ?? null,
  );
  const [notice, setNotice] = useState("");
  const [err, setErr] = useState("");

  const loadAdmin = useCallback(() => {
    apiGet<AdminPayload>("/api/sia/admin/")
      .then((res) => {
        setData(res);
        setParamsForm(res.params);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (isAdmin) loadAdmin();
  }, [isAdmin, loadAdmin]);

  if (!isAdmin) return <Navigate to="/" replace />;

  const handleSaveUser = async (e: FormEvent) => {
    e.preventDefault();
    if (!session?.csrf_token) return;
    setErr("");
    setNotice("");
    const trimmedPwd = pwd.trim();
    const trimmedConfirm = confirmPwd.trim();
    if (trimmedPwd || trimmedConfirm) {
      if (trimmedPwd.length < 6) {
        setErr("Mật khẩu mới phải có ít nhất 6 ký tự.");
        return;
      }
      if (trimmedPwd !== trimmedConfirm) {
        setErr("Xác nhận mật khẩu mới không khớp.");
        return;
      }
    }
    try {
      await apiPost("/api/sia/admin/", session.csrf_token, {
        action: "save_user",
        username: uname,
        full_name: uFullName,
        email: uEmail,
        password: trimmedPwd,
        confirm_password: trimmedConfirm,
        role: uRole,
        stores: uStores,
        is_active: uActive,
      });
      setNotice(`Đã lưu tài khoản & phân quyền cửa hàng cho ${uname}.`);
      setPwd("");
      setConfirmPwd("");
      loadAdmin();
    } catch (eObj: unknown) {
      setErr(eObj instanceof Error ? eObj.message : "Lưu người dùng thất bại.");
    }
  };

  const handleSaveParams = async (e: FormEvent) => {
    e.preventDefault();
    if (!session?.csrf_token || !paramsForm) return;
    setErr("");
    setNotice("");
    try {
      await apiPost("/api/sia/admin/", session.csrf_token, {
        action: "save_params",
        ...paramsForm,
      });
      setNotice(
        "Đã cập nhật tham số hệ thống và tính toán lại toàn bộ SS, ROP, ABC/XYZ & Cảnh báo.",
      );
      loadAdmin();
      refreshWorkspace();
    } catch (eObj: unknown) {
      setErr(eObj instanceof Error ? eObj.message : "Lưu tham số thất bại.");
    }
  };

  const toggleStore = (code: string) => {
    setUStores((prev) =>
      prev.includes(code) ? prev.filter((c) => c !== code) : [...prev, code],
    );
  };

  return (
    <>
      <PageMeta
        title="Quản trị Người dùng, Tham số & Nhật ký | SIA-Lite"
        description="Quản lý 4 vai trò người dùng, danh sách cửa hàng RLS, cấu hình tham số SS/ROP/Dead-stock và xem log hệ thống"
      />
      <SIAPageHeader
        title="Quản trị Người dùng, Tham số & Nhật ký"
        subtitle="Cấp vai trò, khóa hoặc mở tài khoản, gán cửa hàng RLS và tinh chỉnh tham số nghiệp vụ toàn hệ thống."
        actions={
          <div className="inline-flex rounded-lg border border-slate-200/90 bg-slate-100/80 p-0.5 dark:border-slate-700/80 dark:bg-slate-900">
            <button
              type="button"
              onClick={() => setTab("users")}
              className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                tab === "users"
                  ? "bg-white text-slate-900 shadow-xs dark:bg-slate-800 dark:text-white"
                  : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
              }`}
            >
              Người dùng & RLS
            </button>
            <button
              type="button"
              onClick={() => setTab("params")}
              className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                tab === "params"
                  ? "bg-white text-slate-900 shadow-xs dark:bg-slate-800 dark:text-white"
                  : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
              }`}
            >
              Tham số Nghiệp vụ
            </button>
            <button
              type="button"
              onClick={() => setTab("logs")}
              className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                tab === "logs"
                  ? "bg-white text-slate-900 shadow-xs dark:bg-slate-800 dark:text-white"
                  : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
              }`}
            >
              Nhật ký & Log AI
            </button>
          </div>
        }
      />

      {notice && (
        <div className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50/80 p-3.5 text-xs font-medium text-emerald-800 dark:border-emerald-500/30 dark:bg-emerald-500/12 dark:text-emerald-200">
          {notice}
        </div>
      )}
      {err && (
        <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50/80 p-3.5 text-xs font-medium text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/12 dark:text-rose-300">
          {err}
        </div>
      )}

      {!data && <SIASkeletonDashboard />}

      {data && tab === "users" && (
        <div className="grid grid-cols-12 gap-5">
          <SIAPanel
            title="Tạo mới hoặc Cập nhật Tài khoản"
            subtitle="Thiết lập vai trò và cửa hàng được phép xem"
            className="col-span-12 @5xl:col-span-5"
          >
            <form
              onSubmit={(e) => void handleSaveUser(e)}
              className="space-y-3.5"
            >
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                    Tên đăng nhập
                  </label>
                  <input
                    type="text"
                    required
                    value={uname}
                    onChange={(e) => setUname(e.target.value)}
                    placeholder="VD: cuahang_minhanh"
                    className="h-10 w-full rounded-lg border border-slate-200 bg-slate-50/70 px-3 text-xs focus:border-brand-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                    Họ và tên nhân sự
                  </label>
                  <input
                    type="text"
                    value={uFullName}
                    onChange={(e) => setUFullName(e.target.value)}
                    placeholder="VD: Nguyễn Văn B"
                    className="h-10 w-full rounded-lg border border-slate-200 bg-slate-50/70 px-3 text-xs focus:border-brand-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                  />
                </div>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                  Email công vụ
                </label>
                <input
                  type="email"
                  value={uEmail}
                  onChange={(e) => setUEmail(e.target.value)}
                  placeholder="VD: ten.cuahang@gmail.com"
                  className="h-10 w-full rounded-lg border border-slate-200 bg-slate-50/70 px-3 text-xs focus:border-brand-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                />
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label
                    htmlFor="admin-user-new-pwd"
                    className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200"
                  >
                    Mật khẩu mới
                  </label>
                  <div className="relative">
                    <input
                      id="admin-user-new-pwd"
                      type={showPwd ? "text" : "password"}
                      autoComplete="new-password"
                      value={pwd}
                      onChange={(e) => setPwd(e.target.value)}
                      placeholder="Để trống nếu giữ nguyên"
                      className="h-10 w-full rounded-lg border border-slate-200 bg-slate-50/70 ps-3 pe-10 text-xs focus:border-brand-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPwd((v) => !v)}
                      aria-label={
                        showPwd ? "Ẩn mật khẩu mới" : "Hiện mật khẩu mới"
                      }
                      className="absolute inset-y-0 end-2 my-auto flex size-7 items-center justify-center rounded text-slate-500 transition hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200"
                    >
                      {showPwd ? (
                        <EyeIcon className="size-4" />
                      ) : (
                        <EyeCloseIcon className="size-4" />
                      )}
                    </button>
                  </div>
                </div>
                <div>
                  <label
                    htmlFor="admin-user-confirm-pwd"
                    className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200"
                  >
                    Xác nhận mật khẩu mới
                  </label>
                  <div className="relative">
                    <input
                      id="admin-user-confirm-pwd"
                      type={showConfirmPwd ? "text" : "password"}
                      autoComplete="new-password"
                      value={confirmPwd}
                      onChange={(e) => setConfirmPwd(e.target.value)}
                      placeholder="Nhập lại mật khẩu mới"
                      className={`h-10 w-full rounded-lg border bg-slate-50/70 ps-3 pe-10 text-xs focus:bg-white focus:outline-none dark:bg-slate-900 dark:text-white ${
                        confirmPwd && pwd !== confirmPwd
                          ? "border-rose-400 focus:border-rose-500 dark:border-rose-500/70"
                          : "border-slate-200 focus:border-brand-500 dark:border-slate-700"
                      }`}
                    />
                    <button
                      type="button"
                      onClick={() => setShowConfirmPwd((v) => !v)}
                      aria-label={
                        showConfirmPwd
                          ? "Ẩn xác nhận mật khẩu mới"
                          : "Hiện xác nhận mật khẩu mới"
                      }
                      className="absolute inset-y-0 end-2 my-auto flex size-7 items-center justify-center rounded text-slate-500 transition hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200"
                    >
                      {showConfirmPwd ? (
                        <EyeIcon className="size-4" />
                      ) : (
                        <EyeCloseIcon className="size-4" />
                      )}
                    </button>
                  </div>
                </div>
              </div>
              {confirmPwd && pwd !== confirmPwd && (
                <p className="-mt-1.5 text-[11px] font-medium text-rose-600 dark:text-rose-400">
                  Xác nhận mật khẩu mới chưa khớp với mật khẩu mới.
                </p>
              )}
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                  Vai trò SIA-Lite
                </label>
                <SIASelect
                  value={uRole}
                  aria-label="Chọn vai trò SIA-Lite"
                  onChange={(e) => setURole(e.target.value)}
                  className="h-10 w-full rounded-lg border border-slate-200 bg-slate-50/70 px-3 text-xs focus:bg-white dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                >
                  {data.roles.map((r) => (
                    <option key={r.code} value={r.code}>
                      {r.label}
                    </option>
                  ))}
                </SIASelect>
              </div>
              {uRole === "STORE_MANAGER" && (
                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                    Danh sách Cửa hàng được phép xem
                  </label>
                  <div className="flex flex-wrap gap-2">
                    {data.locations.map((loc) => (
                      <label
                        key={loc.code}
                        className="flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-200 px-2.5 py-1 text-xs dark:border-slate-700"
                      >
                        <input
                          type="checkbox"
                          checked={uStores.includes(loc.code)}
                          onChange={() => toggleStore(loc.code)}
                        />
                        <span className="font-mono">{loc.code}</span>
                      </label>
                    ))}
                  </div>
                </div>
              )}
              <label className="flex cursor-pointer items-center gap-2 text-xs font-medium text-slate-700 dark:text-slate-300">
                <input
                  type="checkbox"
                  checked={uActive}
                  onChange={(e) => setUActive(e.target.checked)}
                />
                <span>Cho phép đăng nhập và hoạt động</span>
              </label>
              <Button type="submit" className="w-full">
                Lưu Tài khoản & Phân quyền
              </Button>
            </form>
          </SIAPanel>

          <SIAPanel
            title="Danh sách Người dùng Nội bộ"
            subtitle="Nhấp vào một dòng để nạp thông tin lên biểu mẫu chỉnh sửa"
            className="col-span-12 @5xl:col-span-7"
          >
            <SIAPaginatedSection rows={data.users} pageSize={10}>
              {(pageUsers) => (
                <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="border-b border-slate-200 text-slate-600 dark:border-slate-800">
                        <th className="px-3 py-2.5 text-start">
                          Nhân sự & Tài khoản
                        </th>
                        <th className="px-3 py-2.5 text-start">Vai trò</th>
                        <th className="px-3 py-2.5 text-start">
                          Cửa hàng được xem
                        </th>
                        <th className="px-3 py-2.5 text-center">Trạng thái</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                      {pageUsers.map((u) => (
                        <tr
                          key={u.id}
                          onClick={() => {
                            setUname(u.username);
                            setUFullName(u.full_name || "");
                            setUEmail(u.email || "");
                            setPwd("");
                            setConfirmPwd("");
                            setURole(u.role);
                            setUStores(u.stores);
                            setUActive(u.is_active);
                          }}
                          className="cursor-pointer transition-colors hover:bg-slate-50 dark:hover:bg-slate-800/40"
                        >
                          <td className="px-3 py-2.5">
                            <div className="font-semibold text-slate-900 dark:text-white">
                              {u.full_name || u.username}
                            </div>
                            <div className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
                              <span className="font-mono">{u.username}</span>
                              {u.email ? ` · ${u.email}` : ""}
                            </div>
                          </td>
                          <td className="px-3 py-2.5">{u.role_label}</td>
                          <td className="px-3 py-2.5 font-mono">
                            {u.role === "ADMIN"
                              ? "Toàn hệ thống"
                              : u.stores.join(", ") || "Chưa gán"}
                          </td>
                          <td className="px-3 py-2.5 text-center">
                            <Badge
                              color={u.is_active ? "success" : "error"}
                              size="sm"
                            >
                              {u.is_active ? "Hoạt động" : "Đã khóa"}
                            </Badge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </SIAPaginatedSection>
          </SIAPanel>
        </div>
      )}

      {paramsForm && tab === "params" && (
        <SIAPanel
          title="Tham số Vận hành Tồn kho & Phát hiện Bất thường"
          subtitle="Mọi thay đổi sẽ tự động tính toán lại Tồn an toàn SS, Điểm đặt hàng lại ROP và ma trận ABC/XYZ"
        >
          <form
            onSubmit={(e) => void handleSaveParams(e)}
            className="grid grid-cols-1 gap-4 sm:grid-cols-3"
          >
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                Mức phục vụ Nhóm A (%)
              </label>
              <input
                type="number"
                step="0.5"
                value={paramsForm.service_level_a}
                onChange={(e) =>
                  setParamsForm({
                    ...paramsForm,
                    service_level_a: Number(e.target.value),
                  })
                }
                className="h-10 w-full rounded-lg border border-slate-200 bg-slate-50/70 px-3 text-xs tabular-nums focus:border-brand-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                Mức phục vụ Nhóm B (%)
              </label>
              <input
                type="number"
                step="0.5"
                value={paramsForm.service_level_b}
                onChange={(e) =>
                  setParamsForm({
                    ...paramsForm,
                    service_level_b: Number(e.target.value),
                  })
                }
                className="h-10 w-full rounded-lg border border-slate-200 bg-slate-50/70 px-3 text-xs tabular-nums focus:border-brand-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                Mức phục vụ Nhóm C (%)
              </label>
              <input
                type="number"
                step="0.5"
                value={paramsForm.service_level_c}
                onChange={(e) =>
                  setParamsForm({
                    ...paramsForm,
                    service_level_c: Number(e.target.value),
                  })
                }
                className="h-10 w-full rounded-lg border border-slate-200 bg-slate-50/70 px-3 text-xs tabular-nums focus:border-brand-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                Ngưỡng Dead Stock (ngày không bán)
              </label>
              <input
                type="number"
                value={paramsForm.dead_stock_days}
                onChange={(e) =>
                  setParamsForm({
                    ...paramsForm,
                    dead_stock_days: Number(e.target.value),
                  })
                }
                className="h-10 w-full rounded-lg border border-slate-200 bg-slate-50/70 px-3 text-xs tabular-nums focus:border-brand-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                Ngưỡng Chậm luân chuyển DOH (ngày)
              </label>
              <input
                type="number"
                value={paramsForm.slow_moving_doh}
                onChange={(e) =>
                  setParamsForm({
                    ...paramsForm,
                    slow_moving_doh: Number(e.target.value),
                  })
                }
                className="h-10 w-full rounded-lg border border-slate-200 bg-slate-50/70 px-3 text-xs tabular-nums focus:border-brand-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                Giá trị lệch Bất thường tối thiểu (VNĐ)
              </label>
              <input
                type="number"
                value={paramsForm.anomaly_min_amount}
                onChange={(e) =>
                  setParamsForm({
                    ...paramsForm,
                    anomaly_min_amount: Number(e.target.value),
                  })
                }
                className="h-10 w-full rounded-lg border border-slate-200 bg-slate-50/70 px-3 text-xs tabular-nums focus:border-brand-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                Email gửi mã xác thực 6 số (Gmail / SMTP)
              </label>
              <input
                type="email"
                value={paramsForm.smtp_user || ""}
                onChange={(e) =>
                  setParamsForm({
                    ...paramsForm,
                    smtp_user: e.target.value,
                  })
                }
                placeholder="VD: ten.ban@gmail.com"
                className="h-10 w-full rounded-lg border border-slate-200 bg-slate-50/70 px-3 text-xs focus:border-brand-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
              />
            </div>
            <div>
              <label
                htmlFor="admin-smtp-pwd"
                className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200"
              >
                Mật khẩu ứng dụng Email (App Password 16 ký tự)
              </label>
              <div className="relative">
                <input
                  id="admin-smtp-pwd"
                  type={showSmtpPwd ? "text" : "password"}
                  value={paramsForm.smtp_password || ""}
                  onChange={(e) =>
                    setParamsForm({
                      ...paramsForm,
                      smtp_password: e.target.value,
                    })
                  }
                  placeholder="Nhập App Password Gmail"
                  className="h-10 w-full rounded-lg border border-slate-200 bg-slate-50/70 ps-3 pe-10 font-mono text-xs focus:border-brand-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                />
                <button
                  type="button"
                  onClick={() => setShowSmtpPwd((v) => !v)}
                  aria-label={
                    showSmtpPwd
                      ? "Ẩn mật khẩu ứng dụng Email"
                      : "Hiện mật khẩu ứng dụng Email"
                  }
                  className="absolute inset-y-0 end-2 my-auto flex size-7 items-center justify-center rounded text-slate-500 transition hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200"
                >
                  {showSmtpPwd ? (
                    <EyeIcon className="size-4" />
                  ) : (
                    <EyeCloseIcon className="size-4" />
                  )}
                </button>
              </div>
            </div>
            <div className="flex items-end">
              <Button type="submit" className="h-10 w-full">
                Lưu Tham số & Cấu hình Email
              </Button>
            </div>
          </form>
        </SIAPanel>
      )}

      {data && tab === "logs" && (
        <div className="space-y-6">
          <SIAPanel
            title="Nhật ký Hoạt động Hệ thống"
            subtitle="Theo dõi đăng nhập, phê duyệt đặt hàng, xuất dữ liệu và thay đổi cấu hình"
          >
            <SIAPaginatedSection rows={data.activity_logs} pageSize={10}>
              {(pageActLogs) => (
                <div className="overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="border-b border-slate-200 text-slate-600 dark:border-slate-800">
                        <th className="px-3 py-2.5 text-start">Thời gian</th>
                        <th className="px-3 py-2.5 text-start">
                          Người thực hiện
                        </th>
                        <th className="px-3 py-2.5 text-start">
                          Loại hành động
                        </th>
                        <th className="px-3 py-2.5 text-start">Đối tượng</th>
                        <th className="px-3 py-2.5 text-start">Chi tiết</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                      {pageActLogs.map((lg) => (
                        <tr key={lg.id}>
                          <td className="px-3 py-2.5 tabular-nums">
                            {lg.created_at}
                          </td>
                          <td className="px-3 py-2.5 font-mono font-semibold">
                            {lg.actor}
                          </td>
                          <td className="px-3 py-2.5">
                            <Badge color="info" size="sm">
                              {formatActivityActionLabel(lg.action_type)}
                            </Badge>
                          </td>
                          <td className="px-3 py-2.5">{lg.target_summary}</td>
                          <td className="px-3 py-2.5">{lg.detail}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </SIAPaginatedSection>
          </SIAPanel>

          <SIAPanel
            title="Nhật ký Câu hỏi & Truy vấn Trợ lý AI"
            subtitle="Kiểm toán câu hỏi tự nhiên, câu lệnh SQL sinh ra và phản hồi của người dùng"
          >
            <SIAPaginatedSection rows={data.chat_logs} pageSize={10}>
              {(pageChatLogs) => (
                <div className="overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="border-b border-slate-200 text-slate-600 dark:border-slate-800">
                        <th className="px-3 py-2.5 text-start">Thời gian</th>
                        <th className="px-3 py-2.5 text-start">Người hỏi</th>
                        <th className="px-3 py-2.5 text-start">Câu hỏi</th>
                        <th className="px-3 py-2.5 text-center">Trạng thái</th>
                        <th className="px-3 py-2.5 text-center">Đánh giá</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                      {pageChatLogs.map((cl) => (
                        <tr key={cl.id}>
                          <td className="px-3 py-2.5 tabular-nums">
                            {cl.created_at}
                          </td>
                          <td className="px-3 py-2.5 font-mono font-semibold">
                            {cl.username}
                          </td>
                          <td className="px-3 py-2.5">{cl.question}</td>
                          <td className="px-3 py-2.5 text-center">
                            <Badge
                              color={cl.was_blocked ? "error" : "success"}
                              size="sm"
                            >
                              {cl.was_blocked
                                ? "Đã chặn an toàn"
                                : `${cl.row_count} dòng`}
                            </Badge>
                          </td>
                          <td className="px-3 py-2.5 text-center">
                            {cl.rating === 1 ? (
                              <span className="inline-flex items-center gap-1 font-medium text-emerald-600 dark:text-emerald-400">
                                <ThumbIcon up /> Hữu ích
                              </span>
                            ) : cl.rating === -1 ? (
                              <span className="inline-flex items-center gap-1 font-medium text-rose-600 dark:text-rose-400">
                                <ThumbIcon up={false} /> Chưa chuẩn
                              </span>
                            ) : (
                              "—"
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </SIAPaginatedSection>
          </SIAPanel>
        </div>
      )}
    </>
  );
}

interface BackendOverviewPayload {
  service_name: string;
  framework: string;
  database_engine: string;
  llm_mode: string;
  swagger_url: string;
  health_url: string;
  tables: { table_name: string; label: string; row_count: number }[];
  sql_views: string[];
  integration: {
    standalone_mode: boolean;
    sales_api_url: string;
    inventory_api_url: string;
    shared_db_configured: boolean;
    webhook_url: string;
    webhook_header: string;
    webhook_secret: string;
    sample_payload: Record<string, unknown>;
  };
}

/**
 * SCR-11: Quản lý Dữ liệu & Backend Tích hợp (M02: DI-01..DI-05 + Cross-Topic Connector)
 */
export function SIADataManagementPage() {
  const { isAdmin, session, refreshWorkspace } = useSmartBI();
  const [searchParams, setSearchParams] = useSearchParams();
  const tabParam = searchParams.get("tab");
  const activeTab =
    tabParam === "integration" || tabParam === "backend"
      ? "integration"
      : "data";
  const [logs, setLogs] = useState<SyncLogRow[]>([]);
  const [beInfo, setBeInfo] = useState<BackendOverviewPayload | null>(null);
  const [excelPath, setExcelPath] = useState(
    "C:\\datn\\datn-retail-management-system\\SIA_Lite_Du_Lieu_Ban_Hang_Ton_Kho.xlsx",
  );
  const [csvMode, setCsvMode] = useState<"csv_sales" | "csv_inventory">(
    "csv_sales",
  );
  const [csvText, setCsvText] = useState(
    "date,store_code,sku,quantity_sold,unit_price,discount_amount,unit_cost,orders_count\n2026-12-05,CH01,SP001,32,36000,0,25500,12",
  );
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const loadLogs = useCallback(() => {
    apiGet<{ sync_logs: SyncLogRow[]; excel_file_path?: string }>(
      "/api/analytics/data-sync/",
    )
      .then((res) => {
        setLogs(res.sync_logs);
        if (res.excel_file_path) setExcelPath(res.excel_file_path);
      })
      .catch(() => {});
    apiGet<BackendOverviewPayload>("/api/integrations/overview/")
      .then(setBeInfo)
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (isAdmin) loadLogs();
  }, [isAdmin, loadLogs]);

  if (!isAdmin) return <Navigate to="/" replace />;

  const runDataAction = async (
    endpoint: string,
    body: Record<string, unknown>,
    successMsg: string,
  ) => {
    if (!session?.csrf_token) return;
    setBusy(true);
    setMsg("");
    setErr("");
    try {
      await apiPost(endpoint, session.csrf_token, body);
      setMsg(successMsg);
      refreshWorkspace();
      loadLogs();
    } catch (eObj: unknown) {
      setErr(eObj instanceof Error ? eObj.message : "Xử lý dữ liệu thất bại.");
    } finally {
      setBusy(false);
    }
  };

  const handleExcelUpload = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !session?.csrf_token) return;
    setBusy(true);
    setMsg("");
    setErr("");
    try {
      const fd = new FormData();
      fd.append("mode", "excel_upload");
      fd.append("file", file);
      const res = await apiUpload<{ summary: Record<string, unknown> }>(
        "/api/analytics/data-sync/",
        session.csrf_token,
        fd,
      );
      const s = res.summary;
      setMsg(
        `Nạp File Excel hoàn tất: ${Number(s.sales_rows || 0)} dòng bán hàng, ${Number(s.inventory_rows || 0)} dòng tồn kho (${Number(s.records_rejected || 0)} lỗi).`,
      );
      refreshWorkspace();
      loadLogs();
    } catch (eObj: unknown) {
      setErr(eObj instanceof Error ? eObj.message : "Tải File Excel thất bại.");
    } finally {
      setBusy(false);
      e.target.value = "";
    }
  };

  return (
    <>
      <PageMeta
        title="Dữ liệu & Tích hợp Hệ thống | SIA-Lite"
        description="Quản lý nạp dữ liệu CSV/Excel, giám sát kho dữ liệu phân tích Data Mart và cấu hình tích hợp hệ thống POS / Quản lý Kho"
      />
      <SIAPageHeader
        title="Quản lý Dữ liệu & Tích hợp Hệ thống"
        subtitle="Nạp lô dữ liệu CSV/Excel, giám sát kho dữ liệu phân tích (Data Mart) và cấu hình kết nối với hệ thống Bán hàng (POS) & Quản lý Kho (WMS)."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-lg border border-slate-200/90 bg-slate-100/80 p-0.5 dark:border-slate-700/80 dark:bg-slate-900">
              <button
                type="button"
                onClick={() => setSearchParams({})}
                className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                  activeTab === "data"
                    ? "bg-white text-slate-900 shadow-xs dark:bg-slate-800 dark:text-white"
                    : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
                }`}
              >
                Nạp Excel & CSV
              </button>
              <button
                type="button"
                onClick={() => setSearchParams({ tab: "integration" })}
                className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                  activeTab === "integration"
                    ? "bg-white text-slate-900 shadow-xs dark:bg-slate-800 dark:text-white"
                    : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
                }`}
              >
                CSDL & Kết nối POS / Kho
              </button>
            </div>
            {activeTab === "data" ? (
              <>
                <ExcelExportLink
                  href="/api/sia/admin/?template=sales_csv"
                  label="Mẫu CSV Bán hàng"
                />
                <ExcelExportLink
                  href="/api/sia/admin/?template=inventory_csv"
                  label="Mẫu CSV Tồn kho"
                />
                <Button
                  type="button"
                  size="sm"
                  disabled={busy}
                  onClick={() =>
                    void runDataAction(
                      "/api/sia/admin/",
                      { action: "seed_sialite", days: 400 },
                      "Đã khởi tạo mới toàn bộ Dataset SIA-Lite 400 ngày (5 cửa hàng × 20 SKU).",
                    )
                  }
                >
                  Khởi tạo Dataset 400 ngày
                </Button>
              </>
            ) : (
              <a
                href={beInfo?.swagger_url || "http://127.0.0.1:8000/docs"}
                target="_blank"
                rel="noreferrer"
                className="inline-flex h-9 items-center rounded-lg border border-slate-200 bg-white px-3.5 text-xs font-semibold text-slate-700 transition hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              >
                Tài liệu OpenAPI ↗
              </a>
            )}
          </div>
        }
      />

      {msg && (
        <div className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50/80 p-3.5 text-xs font-medium text-emerald-800 dark:border-emerald-500/30 dark:bg-emerald-500/12 dark:text-emerald-200">
          {msg}
        </div>
      )}
      {err && (
        <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50/80 p-3.5 text-xs font-medium text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/12 dark:text-rose-300">
          {err}
        </div>
      )}

      {activeTab === "integration" ? (
        <div className="space-y-5">
          {/* Hợp đồng tích hợp 3 phân hệ theo Đặc tả thống nhất v0.74 */}
          <SIAPanel
            title="Hợp đồng tích hợp 3 web nội bộ (Đặc tả v0.74)"
            subtitle="Đối chiếu ranh giới dữ liệu giữa Bán hàng tại quầy (5174), Quản lý Kho và Web Phân tích (5173) — Phân tích chỉ đọc, không ghi ngược sổ tồn."
          >
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
              <div className="rounded-xl border border-teal-200/80 bg-teal-50/50 p-3.5 dark:border-teal-500/30 dark:bg-teal-500/10">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-bold text-teal-900 dark:text-teal-200">
                    1. Bán hàng tại quầy (5174)
                  </span>
                  <Badge color="success" size="sm">Đang đồng bộ</Badge>
                </div>
                <p className="mt-1.5 text-[11px] leading-relaxed text-slate-600 dark:text-slate-300">
                  Tiền mặt &amp; chuyển khoản đã kiểm tra (FR-17), chống ghi lặp theo{" "}
                  <code className="font-mono">event_id</code> (FR-07), tách riêng bán hoàn tất và hồ sơ trả hàng / hoàn tiền (FR-08, FR-22).
                </p>
                <div className="mt-2 font-mono text-[10px] text-teal-800 dark:text-teal-300">
                  GET /api/integration/v074/completed-sales
                </div>
              </div>

              <div className="rounded-xl border border-indigo-200/80 bg-indigo-50/50 p-3.5 dark:border-indigo-500/30 dark:bg-indigo-500/10">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-bold text-indigo-900 dark:text-indigo-200">
                    2. Quản lý Kho (Inventory)
                  </span>
                  <Badge color="info" size="sm">Chuẩn v0.74</Badge>
                </div>
                <p className="mt-1.5 text-[11px] leading-relaxed text-slate-600 dark:text-slate-300">
                  Sẵn sàng tiếp nhận 5 mặt đọc chỉ-đọc: <code className="font-mono">stock/</code>,{" "}
                  <code className="font-mono">ledger/</code>, <code className="font-mono">forecasts/</code>,{" "}
                  <code className="font-mono">expiry-alerts/</code>, <code className="font-mono">transfers/</code>.
                </p>
                <div className="mt-2 font-mono text-[10px] text-indigo-800 dark:text-indigo-300">
                  GET /api/inventory/analytics-read/*
                </div>
              </div>

              <div className="rounded-xl border border-slate-200/90 bg-slate-50/70 p-3.5 dark:border-slate-700/80 dark:bg-slate-800/50">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-bold text-slate-900 dark:text-white">
                    3. Phân tích nội bộ (5173)
                  </span>
                  <Badge color="success" size="sm">Chỉ đọc (FR-23)</Badge>
                </div>
                <p className="mt-1.5 text-[11px] leading-relaxed text-slate-600 dark:text-slate-300">
                  Tổng hợp KPI bán hàng – tồn kho, kiểm định dự báo, phân nhóm ABC/XYZ, cảnh báo vận hành và Trợ lý AI theo đúng phạm vi cửa hàng.
                </p>
                <div className="mt-2 font-mono text-[10px] text-slate-600 dark:text-slate-300">
                  POST /api/admin/sync-store-event/
                </div>
              </div>
            </div>
          </SIAPanel>

          <div className="grid auto-rows-fr grid-cols-1 gap-4 @sm:grid-cols-2 @5xl:grid-cols-4">
            <SIAKpiCard
              label="Dịch vụ xử lý phân tích"
              value="Trực tuyến"
              badge={
                <Badge color="success" size="sm">
                  Hoạt động ổn định
                </Badge>
              }
              subtext="FastAPI · SQLAlchemy 2.0"
            />
            <SIAKpiCard
              label="Kho dữ liệu phân tích"
              value={
                beInfo?.database_engine.includes("PostgreSQL")
                  ? "PostgreSQL 17"
                  : "SQLite WAL"
              }
              subtext={
                beInfo?.database_engine || "Data Mart Bán hàng & Tồn kho"
              }
            />
            <SIAKpiCard
              label="Tầng ngữ nghĩa bảo mật"
              value={`${beInfo?.sql_views.length || 5} SQL Views`}
              subtext="Kiểm duyệt cú pháp sqlglot & Phân quyền dòng dữ liệu"
            />
            <SIAKpiCard
              label="Phương thức đồng bộ"
              value={
                beInfo?.integration.standalone_mode !== false
                  ? "Độc lập"
                  : "Đồng bộ tự động"
              }
              badge={
                <Badge color="info" size="sm">
                  Sẵn sàng tích hợp
                </Badge>
              }
              subtext="Hỗ trợ REST API, Webhook & CSDL chung"
            />
          </div>

          <div className="grid grid-cols-12 gap-5">
            <SIAPanel
              className="col-span-12 @5xl:col-span-6"
              title="Thống kê Kho Dữ liệu Phân tích (Data Mart)"
              subtitle="Số lượng bản ghi thực tế theo từng bảng danh mục (Dimension) và bảng sự kiện (Fact)"
            >
              <SIAPaginatedSection rows={beInfo?.tables || []} pageSize={10}>
                {(pageTables) => (
                  <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
                    <table>
                      <thead>
                        <tr>
                          <th className="text-start">Tên bảng vật lý</th>
                          <th className="text-start">Vai trò dữ liệu</th>
                          <th className="text-end">Số bản ghi</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                        {pageTables.map((tb) => (
                          <tr key={tb.table_name}>
                            <td className="font-mono text-xs font-semibold whitespace-nowrap">
                              {tb.table_name}
                            </td>
                            <td>{tb.label}</td>
                            <td className="text-end font-semibold whitespace-nowrap tabular-nums">
                              {tb.row_count.toLocaleString("vi-VN")}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </SIAPaginatedSection>

              <div className="mt-4">
                <span className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
                  Danh mục 5 SQL Views chỉ đọc phục vụ Dashboard & Truy vấn tự nhiên:
                </span>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {(beInfo?.sql_views || []).map((v) => (
                    <span
                      key={v}
                      className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 font-mono text-[11px] font-semibold text-brand-600 dark:border-slate-700 dark:bg-slate-800 dark:text-brand-400"
                    >
                      {v}
                    </span>
                  ))}
                </div>
              </div>
            </SIAPanel>

            <SIAPanel
              className="col-span-12 @5xl:col-span-6"
              title="Cấu hình Kết nối Hệ thống Bán hàng (POS) & Kho (WMS)"
              subtitle="Chuẩn giao tiếp nhận phát sinh đơn hàng và biến động tồn kho từ các phân hệ vận hành"
              action={
                <Button
                  type="button"
                  size="sm"
                  disabled={busy}
                  onClick={() =>
                    void runDataAction(
                      "/api/integrations/test-push/",
                      {},
                      "Đã kiểm tra truyền nhận thành công bản ghi Bán hàng (POS) & Tồn kho (WMS) qua cổng Webhook!",
                    )
                  }
                >
                  Kiểm tra cổng Webhook
                </Button>
              }
            >
              <div className="space-y-3 text-xs">
                <div className="rounded-lg border border-slate-200/80 bg-slate-50/70 p-3 dark:border-slate-800 dark:bg-slate-900/60">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-slate-700 dark:text-slate-200">
                      1. Điểm cuối nhận sự kiện thời gian thực (Webhook POST):
                    </span>
                    <code className="rounded bg-white px-2 py-0.5 font-mono text-[11px] text-brand-600 dark:bg-slate-800 dark:text-brand-400">
                      {beInfo?.integration.webhook_url ||
                        "http://127.0.0.1:8000/api/integrations/webhook/"}
                    </code>
                  </div>
                  <p className="mt-1.5 text-slate-500 dark:text-slate-400">
                    Khóa xác thực Header:{" "}
                    <code className="font-mono font-semibold text-slate-800 dark:text-slate-200">
                      {beInfo?.integration.webhook_header ||
                        "X-SIA-Webhook-Secret"}
                      :{" "}
                      {beInfo?.integration.webhook_secret ||
                        "sialite-shared-webhook-2026"}
                    </code>
                  </p>
                </div>

                <div className="rounded-lg border border-slate-200/80 bg-slate-50/70 p-3 dark:border-slate-800 dark:bg-slate-900/60">
                  <span className="block font-semibold text-slate-700 dark:text-slate-200">
                    2. Nguồn đồng bộ định kỳ từ phân hệ vận hành (REST API):
                  </span>
                  <p className="mt-1 text-slate-500 dark:text-slate-400">
                    Phân hệ Bán hàng (POS):{" "}
                    <strong className="font-mono text-slate-800 dark:text-slate-200">
                      {beInfo?.integration.sales_api_url}
                    </strong>
                  </p>
                  <p className="mt-0.5 text-slate-500 dark:text-slate-400">
                    Phân hệ Quản lý Kho (WMS):{" "}
                    <strong className="font-mono text-slate-800 dark:text-slate-200">
                      {beInfo?.integration.inventory_api_url}
                    </strong>
                  </p>
                </div>

                <div>
                  <span className="mb-1.5 block font-semibold text-slate-700 dark:text-slate-200">
                    Cấu trúc dữ liệu JSON tiêu chuẩn:
                  </span>
                  <pre className="max-h-48 overflow-auto rounded-xl border border-slate-800 bg-slate-950 p-3 font-mono text-[11px] text-emerald-300">
                    {JSON.stringify(
                      beInfo?.integration.sample_payload || {},
                      null,
                      2,
                    )}
                  </pre>
                </div>
              </div>
            </SIAPanel>
          </div>
        </div>
      ) : (
        <>

      {/* Excel Two-Way Sync Box */}
      <div className="mb-6 rounded-xl border border-indigo-200/90 bg-indigo-50/40 p-5 sm:p-6 dark:border-indigo-500/25 dark:bg-indigo-500/8">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="min-w-0 flex-1">
            <h3 className="text-[15px] font-semibold text-slate-900 dark:text-white">
              Đồng bộ Tệp Excel Số lượng Hàng hóa & Sổ Tồn kho Vận hành
            </h3>
            <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">
              Đường dẫn tệp Excel chuẩn:{" "}
              <strong className="break-all font-mono text-[11.5px]">
                {excelPath}
              </strong>
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              size="sm"
              disabled={busy}
              onClick={() =>
                void runDataAction(
                  "/api/analytics/data-sync/",
                  { mode: "sync_project_excel" },
                  "Đã đọc và nạp thành công dữ liệu từ File Excel chuẩn.",
                )
              }
            >
              Đọc từ File Excel dự án
            </Button>
            <label className="inline-flex h-9 cursor-pointer items-center rounded-lg border border-slate-200 bg-white px-3.5 text-xs font-semibold text-slate-700 shadow-[0_1px_2px_rgba(15,23,42,0.04)] transition hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100">
              Tải lên File Excel .xlsx
              <input
                type="file"
                accept=".xlsx"
                className="hidden"
                disabled={busy}
                onChange={(e) => void handleExcelUpload(e)}
              />
            </label>
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={busy}
              onClick={() =>
                void runDataAction(
                  "/api/analytics/data-sync/",
                  { mode: "sync_operational" },
                  "Đã đồng bộ tồn kho vận hành từ phân hệ Kho.",
                )
              }
            >
              Đồng bộ Sổ tồn Kho
            </Button>
          </div>
        </div>
      </div>

      {/* CSV Validation & Idempotent Import */}
      <SIAPanel
        title="Kiểm tra Định dạng & Nạp Dữ liệu CSV"
        subtitle="Tự động kiểm tra cột bắt buộc và chống trùng lặp khi nạp lại cùng bản ghi"
        className="mb-6"
        action={
          <div className="flex flex-wrap gap-2">
            <SIASelect
              value={csvMode}
              aria-label="Chọn loại dữ liệu CSV"
              onChange={(e) =>
                setCsvMode(e.target.value as "csv_sales" | "csv_inventory")
              }
              className="h-9 rounded-lg border border-slate-200 bg-slate-50/70 px-3 text-xs font-medium dark:border-slate-700 dark:bg-slate-900 dark:text-white"
            >
              <option value="csv_sales">Dữ liệu Bán hàng</option>
              <option value="csv_inventory">Dữ liệu Tồn kho cuối ngày</option>
            </SIASelect>
            <Button
              type="button"
              size="sm"
              disabled={busy}
              onClick={() =>
                void runDataAction(
                  "/api/analytics/data-sync/",
                  { mode: csvMode, csv_text: csvText },
                  "Đã kiểm tra định dạng và nạp dữ liệu CSV hoàn tất.",
                )
              }
            >
              Kiểm tra & Nạp CSV
            </Button>
          </div>
        }
      >
        <p className="mb-2 text-xs text-slate-500 dark:text-slate-400">
          {csvMode === "csv_sales"
            ? "Thứ tự cột: Ngày bán (date), Mã cửa hàng (store_code), Mã SP (sku), Số lượng bán (quantity_sold), Đơn giá (unit_price), Chiết khấu (discount_amount), Giá vốn (unit_cost), Số đơn (orders_count)."
            : "Thứ tự cột: Ngày chốt (date), Mã cửa hàng (location_code), Mã SP (sku), Tồn đầu (opening_stock), SL nhập (quantity_in), SL xuất (quantity_out), Tồn cuối (closing_stock), Giá vốn (unit_cost), SL cận hạn (expiring_soon_qty)."}
        </p>
        <textarea
          rows={4}
          value={csvText}
          onChange={(e) => setCsvText(e.target.value)}
          className="w-full rounded-xl border border-slate-200 bg-slate-50 p-3 font-mono text-xs text-slate-800 focus:border-brand-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
        />
      </SIAPanel>

      {/* DI-04 Import History */}
      <SIAPanel
        title="Lịch sử Các lần Nạp & Kiểm định Dữ liệu"
        subtitle="Thống kê số dòng cập nhật thành công và số dòng bị từ chối do sai định dạng"
      >
        <SIAPaginatedSection rows={logs} pageSize={10}>
          {(pageSyncLogs) => (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-600 dark:border-slate-800">
                    <th className="px-3 py-2.5 text-start">Thời gian</th>
                    <th className="px-3 py-2.5 text-start">Nguồn nạp</th>
                    <th className="px-3 py-2.5 text-start">Người nạp</th>
                    <th className="px-3 py-2.5 text-end">Thành công / Lỗi</th>
                    <th className="px-3 py-2.5 text-center">Trạng thái</th>
                    <th className="px-3 py-2.5 text-start">
                      Chi tiết kiểm tra
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                  {pageSyncLogs.map((lg) => (
                    <tr key={lg.id}>
                      <td className="px-3 py-2.5 whitespace-nowrap tabular-nums">
                        {new Date(lg.started_at).toLocaleString("vi-VN", {
                          timeZone: "Asia/Ho_Chi_Minh",
                          hour: "2-digit",
                          minute: "2-digit",
                          day: "2-digit",
                          month: "2-digit",
                          year: "numeric",
                          hour12: false,
                        })}
                      </td>
                      <td className="px-3 py-2.5 font-semibold">
                        {formatSyncSourceLabel(lg.source_name)}
                      </td>
                      <td className="px-3 py-2.5">
                        {lg.actor__username || "Hệ thống"}
                      </td>
                      <td className="px-3 py-2.5 text-end font-semibold tabular-nums">
                        {lg.records_upserted} /{" "}
                        <span className="text-rose-500">
                          {lg.records_rejected}
                        </span>
                      </td>
                      <td className="px-3 py-2.5 text-center">
                        <Badge
                          color={
                            lg.records_rejected === 0 ? "success" : "warning"
                          }
                          size="sm"
                        >
                          {formatSyncStatusLabel(lg.status)}
                        </Badge>
                      </td>
                      <td className="px-3 py-2.5">
                        {(lg.notes || []).join("; ")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </SIAPaginatedSection>
      </SIAPanel>
        </>
      )}
    </>
  );
}

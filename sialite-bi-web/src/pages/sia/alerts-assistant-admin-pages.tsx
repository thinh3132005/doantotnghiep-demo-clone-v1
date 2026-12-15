import { businessText } from "@/services/business-text";
import { PageMeta } from "@/components/shared/page-meta";
import {
  ExcelExportLink,
  SIAKpiCard,
  SIAPageHeader,
  SIAPaginatedSection,
  SIAPanel,
  SIASection,
  SIASectionTabs,
  SIASelect,
  SIASkeletonDashboard,
  ThumbIcon,
} from "@/components/shared/sia-ui";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { useSmartBI } from "@/contexts";
import { useLocale, useTranslations } from "@/i18n";
import { EyeCloseIcon, EyeIcon, XIcon } from "@/icons";
import { SmartBIDynamicChart } from "@/pages/smartbi/chart-widgets";
import {
  apiGet,
  apiPost,
  apiUpload,
  formatActivityActionLabel,
  formatDataCellValue,
  formatDataColumnLabel,
  formatSyncSourceLabel,
  formatSyncStatusLabel,
  formatVnd,
  isNumericDataColumn,
  peekApiCache,
  type ChartSpec,
  type SyncLogRow,
} from "@/services/smartbi-api";
import {
  Fragment,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
  type FormEvent,
} from "react";
import { Link, Navigate, useLocation, useSearchParams } from "react-router";
import { AssistantExcelDownload } from "./assistant-excel-download";

interface ChatTurn {
  log_id: number;
  context?: Record<string, unknown>;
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

const paths = {
  chat: "M21 11.5c0 4.7-4 8.5-9 8.5a10 10 0 0 1-4.1-.9L3 21l1.4-4.9A8 8 0 0 1 3 11.5C3 6.8 7 3 12 3s9 3.8 9 8.5ZM8.5 13.5v-2m3.5 2V8m3.5 5.5v-4",
  sales: "M3 18 10 11l4 4 7-9M14 6h7v7",
  box: "m12 2 9 5v10l-9 5-9-5V7zM3 7l9 5 9-5M12 12v10M7.5 4.5l9 5",
  stock: "M3 21V8l9-5 9 5v13H3Zm4 0V11h10v10M7 14h10M7 17h10",
  clock: "M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v5l3 2",
  plus: "M5 12h14M12 5v14",
  arrow: "M6 18 18 6M6 6h12v12",
  send: "M12 20V4m-7 7 7-7 7 7",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0Zm-2 5 6 6",
};
function Glyph({
  name,
  className = "size-5",
}: {
  name: keyof typeof paths;
  className?: string;
}) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      className={className + " shrink-0"}
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={paths[name]} />
    </svg>
  );
}
const suggestions = [
  ["sales", "Doanh thu thuần tháng này là bao nhiêu?"],
  ["box", "10 sản phẩm bán chạy nhất tháng này"],
  ["stock", "Mặt hàng nào sắp hết hàng?"],
  ["clock", "Mặt hàng nào không bán được trong 90 ngày?"],
] as const;

interface Thread {
  key: string;
  title: string;
  updated: string;
  count: number;
}
const historyUrl = "/api/sia/assistant/history/";
function newKey() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (n) =>
    n.toString(16).padStart(2, "0"),
  ).join("");
}

function AssistantChatCore({ compact = false }: { compact?: boolean }) {
  const { session } = useSmartBI();
  return session?.username ? (
    <Conversation
      key={session.username}
      compact={compact}
      username={session.username}
    />
  ) : null;
}

function Conversation({
  compact,
  username,
}: {
  compact: boolean;
  username: string;
}) {
  const {
    session,
    filters,
    setChatDrawerOpen,
    quickQuestion,
    setQuickQuestion,
  } = useSmartBI();
  const locale = useLocale();
  const tr = useTranslations("siaHistory");
  const storageKey = "sia_active_conversation_" + username;
  const [initial] = useState(() => {
    try {
      return sessionStorage.getItem(storageKey);
    } catch {
      return null;
    }
  });
  const [key, setKey] = useState(() => initial || newKey());
  const [feedback, setFeedback] = useState("");
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [threads, setThreads] = useState<Thread[]>([]);
  const [showHistory, toggleHistory] = useState(false);
  const [search, setSearch] = useState("");
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(!!initial);
  const [error, setError] = useState(false);
  const [historyError, setHistoryError] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const [pendingQuestion, setPendingQuestion] = useState("");
  const messages = useRef<HTMLDivElement | null>(null);
  const latestAnswerRef = useRef<HTMLDivElement | null>(null);
  const input = useRef<HTMLTextAreaElement | null>(null);
  const remember = useCallback(
    (id: string) => {
      try {
        if (id) sessionStorage.setItem(storageKey, id);
        else sessionStorage.removeItem(storageKey);
      } catch {
        /* History is still accessible from the server. */
      }
    },
    [storageKey],
  );

  useEffect(() => {
    const controller = new AbortController();
    apiGet<{ threads: Thread[] }>(historyUrl, controller.signal, {
      bypassCache: true,
    })
      .then((data) => {
        if (!controller.signal.aborted) {
          setThreads(data.threads);
          setHistoryError(false);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setHistoryError(true);
      });
    return () => controller.abort();
  }, [refresh]);

  const restore = useCallback(
    async (id: string, signal?: AbortSignal) => {
      setLoading(true);
      setError(false);
      try {
        const res = await apiGet<{ turns: ChatTurn[] }>(
          historyUrl + "?key=" + encodeURIComponent(id),
          signal,
          { bypassCache: true },
        );
        if (signal?.aborted) return;
        setKey(id);
        setTurns(res.turns);
        setQuestion("");
        remember(id);
        toggleHistory(false);
      } catch {
        if (!signal?.aborted) setError(true);
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [remember],
  );
  useEffect(() => {
    const controller = new AbortController();
    if (initial) void restore(initial, controller.signal);
    return () => controller.abort();
  }, [initial, restore]);

  function startNew() {
    remember("");
    setTurns([]);
    setKey(newKey());
    setQuestion("");
    setError(false);
    toggleHistory(false);
    setSearch("");
    requestAnimationFrame(() => input.current?.focus());
  }

  const sendAsk = useCallback(
    async (qText: string, context = turns.at(-1)?.context ?? {}) => {
      const trimmed = qText.trim();
      if (!trimmed || !session?.csrf_token || busy || loading) return;
      setBusy(true);
      setPendingQuestion(trimmed);
      setError(false);
      try {
        const res = await apiPost<ChatTurn>(
          "/api/sia/assistant/",
          session.csrf_token,
          {
            action: "ask",
            source_kind: filters.source_kind,
            location: filters.location,
            question: trimmed,
            conversation_key: key,
            context,
            lang: locale,
          },
        );
        setTurns((prev) => [
          ...prev,
          { ...res, question: res.question || trimmed },
        ]);
        remember(key);
        setRefresh((n) => n + 1);
        setSearch("");
      } catch {
        setError(true);
        setQuestion(trimmed);
      } finally {
        setBusy(false);
        setPendingQuestion("");
      }
    },
    [
      session?.csrf_token,
      filters.source_kind,
      filters.location,
      key,
      turns,
      locale,
      busy,
      loading,
      remember,
    ],
  );

  const locked = busy || loading;
  const matches = threads.filter((thread) =>
    thread.title
      .toLocaleLowerCase()
      .includes(search.trim().toLocaleLowerCase()),
  );
  const latestId = turns.at(-1)?.log_id;
  useEffect(() => {
    const view = messages.current;
    if (view)
      view.scrollTop = busy
        ? view.scrollHeight
        : Math.max(0, (latestAnswerRef.current?.offsetTop ?? 0) - 16);
  }, [latestId, busy]);

  useEffect(() => {
    if (quickQuestion && !locked) {
      const q = quickQuestion;
      setQuickQuestion("");
      setQuestion("");
      void sendAsk(q);
    }
  }, [quickQuestion, setQuickQuestion, sendAsk, locked]);

  const action =
    "inline-flex items-center justify-center gap-1.5 rounded-lg p-2 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-50";
  return (
    <section
      aria-label="Trợ lý MartVi"
      className={
        "flex min-w-0 flex-col overflow-hidden rounded-2xl bg-white text-slate-900 dark:bg-[#131C2E] dark:text-slate-100 " +
        (compact
          ? "h-full"
          : "h-[calc(100dvh-89px)] min-h-80 border border-slate-200 lg:h-[calc(100dvh-101px)] dark:border-slate-800")
      }
    >
      <header
        className={
          "flex shrink-0 items-center gap-1 border-b border-slate-200 px-3 py-2 dark:border-slate-800 " +
          (compact ? "" : "sm:px-5 sm:py-3")
        }
      >
        <div className="mr-auto flex min-w-0 items-center gap-2 font-semibold">
          <Glyph
            name="chat"
            className="size-7 text-teal-700 dark:text-teal-400"
          />
          <h1 className="truncate text-sm sm:text-base">Trợ lý MartVi</h1>
        </div>
        <button
          className={action + (compact ? "" : " xl:hidden")}
          aria-label={showHistory ? "Quay lại trò chuyện" : tr("history")}
          title={tr("history")}
          aria-expanded={showHistory}
          onClick={() => toggleHistory(!showHistory)}
        >
          {showHistory ? <XIcon className="size-5" /> : <Glyph name="clock" />}
        </button>
        <button
          className={
            action + " text-sm font-medium text-teal-700 dark:text-teal-300"
          }
          disabled={locked}
          onClick={startNew}
          title={tr("new")}
          aria-label={tr("new")}
        >
          <Glyph name="plus" />
          {!compact && <span className="hidden sm:inline">{tr("new")}</span>}
        </button>
        {compact && (
          <>
            <Link
              className={action}
              title="Mở toàn màn hình"
              aria-label="Mở toàn màn hình"
              to="/assistant"
              onClick={() => setChatDrawerOpen(false)}
            >
              <Glyph name="arrow" />
            </Link>
            <button
              className={action}
              aria-label="Đóng khung trợ lý AI"
              onClick={() => setChatDrawerOpen(false)}
            >
              <XIcon className="size-5" />
            </button>
          </>
        )}
      </header>
      <div className="flex min-h-0 flex-1">
        <aside
          className={
            "w-full shrink-0 flex-col gap-3 bg-slate-50 p-4 dark:bg-slate-950/25 " +
            (showHistory ? "flex " : "hidden ") +
            (compact
              ? ""
              : "xl:flex xl:w-64 xl:border-r xl:border-slate-200 dark:xl:border-slate-800")
          }
        >
          <h2 className="flex items-center gap-2 text-sm font-semibold">
            <Glyph name="clock" className="size-4" />
            {tr("history")}
          </h2>
          <label className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 focus-within:border-teal-600 dark:border-slate-700 dark:bg-slate-900">
            <Glyph name="search" className="size-4 text-slate-500" />
            <input
              type="search"
              placeholder="Tìm cuộc trò chuyện"
              aria-label={tr("search")}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full min-w-0 border-0 bg-transparent px-0 py-2.5 text-sm outline-none focus:ring-0"
            />
          </label>
          <div className="min-h-0 space-y-1 overflow-y-auto">
            {historyError ? (
              <Button
                variant="outline"
                size="sm"
                onClick={() => setRefresh((n) => n + 1)}
              >
                {tr("retry")}
              </Button>
            ) : matches.length ? (
              matches.map((thread) => (
                <button
                  type="button"
                  key={thread.key}
                  disabled={locked}
                  aria-current={key === thread.key ? "true" : undefined}
                  className={
                    "block w-full rounded-lg px-3 py-2.5 text-start text-xs disabled:opacity-60 " +
                    (key === thread.key
                      ? "bg-teal-50 text-teal-800 dark:bg-teal-900/40 dark:text-teal-200"
                      : "hover:bg-slate-100 dark:hover:bg-slate-800")
                  }
                  onClick={() => void restore(thread.key)}
                >
                  <span className="line-clamp-2 font-medium break-words">
                    {thread.title}
                  </span>
                  <span className="mt-1 block text-[11px] text-slate-500 dark:text-slate-400">
                    {thread.updated} · {tr("count", { n: thread.count })}
                  </span>
                </button>
              ))
            ) : (
              <p className="p-2 text-xs text-slate-500">
                {tr(search ? "none" : "empty")}
              </p>
            )}
          </div>
        </aside>
        <div
          className={
            "min-w-0 flex-1 flex-col " +
            (showHistory ? (compact ? "hidden" : "hidden xl:flex") : "flex")
          }
        >
          <div
            ref={messages}
            className="relative flex min-h-0 flex-1 flex-col overflow-y-auto overscroll-contain px-4 py-4 [overflow-wrap:anywhere]"
          >
            {loading ? (
              <span role="status" className="m-auto text-sm">
                {tr("loading")}
              </span>
            ) : (
              !turns.length &&
              !busy && (
                <div className="m-auto w-full max-w-lg py-2">
                  <div className="mb-5 text-center">
                    <Glyph
                      name="chat"
                      className={
                        "mx-auto mb-3 text-teal-700 dark:text-teal-400 " +
                        (compact ? "size-10" : "size-12 sm:size-14")
                      }
                    />
                    <h2
                      className={
                        compact
                          ? "text-xl font-semibold"
                          : "text-xl font-semibold tracking-tight sm:text-[28px] sm:leading-9"
                      }
                    >
                      Bạn muốn xem số liệu gì?
                    </h2>
                    <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
                      Chọn gợi ý hoặc nhập câu hỏi bên dưới.
                    </p>
                  </div>
                  <div className="divide-y divide-slate-200 dark:divide-slate-700">
                    {suggestions.map(([icon, q]) => (
                      <button
                        key={icon}
                        onClick={() => void sendAsk(q)}
                        className="group flex w-full items-center gap-3 px-2 py-3.5 text-left text-sm font-medium hover:bg-teal-50 hover:text-teal-800 dark:hover:bg-teal-950 dark:hover:text-teal-200"
                      >
                        <Glyph
                          name={icon}
                          className="size-5 text-teal-700 dark:text-teal-400"
                        />
                        {q}
                        <Glyph
                          name="arrow"
                          className="ml-auto size-4 text-slate-400 group-hover:text-teal-600"
                        />
                      </button>
                    ))}
                  </div>
                </div>
              )
            )}
            <div className="mx-auto w-full max-w-4xl">
              {/* Conversation Turns */}
              <div className="space-y-4">
                {turns.map((t, index) => (
                  <div
                    key={t.log_id}
                    ref={t.log_id === latestId ? latestAnswerRef : null}
                    className={
                      compact
                        ? "scroll-mt-3 space-y-3"
                        : "scroll-mt-20 space-y-3"
                    }
                  >
                    {/* User question bubble */}
                    <div className="flex justify-end">
                      <div className="max-w-[85%] rounded-2xl rounded-tr-sm bg-teal-700 px-4 py-2.5 text-sm font-medium text-white shadow-xs">
                        {t.question}
                      </div>
                    </div>

                    <div className="pt-1 pb-4">
                      <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-teal-700 dark:text-teal-300">
                        <Glyph name="chat" />
                        MartVi
                      </div>
                      {/* Main Answer Text */}
                      <p className="text-sm leading-relaxed whitespace-pre-line text-slate-800 dark:text-slate-100">
                        {businessText(t.answer)
                          .replace(/\b(\d{4})-(\d{2})-(\d{2})\b/g, "$3/$2/$1")
                          .replace(/\*\*|`/g, "")}
                      </p>
                      {!t.blocked && t.log_id && (
                        <div className="mt-2 flex flex-wrap items-center gap-3 text-xs">
                          <button
                            type="button"
                            onClick={async () => {
                              try {
                                if (navigator.clipboard)
                                  await navigator.clipboard.writeText(t.answer);
                                else {
                                  const node =
                                    document.createElement("textarea");
                                  node.value = t.answer;
                                  document.body.append(node);
                                  node.select();
                                  const ok = document.execCommand("copy");
                                  node.remove();
                                  if (!ok) throw Error();
                                }
                                setFeedback(t.log_id + "|Đã sao chép");
                              } catch {
                                setFeedback(t.log_id + "|Không thể sao chép");
                              }
                            }}
                          >
                            Sao chép
                          </button>
                          {[1, -1].map((rating) => (
                            <button
                              key={rating}
                              type="button"
                              aria-label={
                                rating === 1 ? "Hữu ích" : "Chưa hữu ích"
                              }
                              onClick={async () => {
                                try {
                                  await apiPost(
                                    "/api/sia/assistant/",
                                    session?.csrf_token ?? "",
                                    {
                                      action: "rate",
                                      log_id: t.log_id,
                                      rating,
                                    },
                                  );
                                  setFeedback(
                                    t.log_id + "|Đã ghi nhận đánh giá",
                                  );
                                } catch {
                                  setFeedback(
                                    t.log_id + "|Không thể lưu đánh giá",
                                  );
                                }
                              }}
                            >
                              {rating === 1 ? "👍" : "👎"}
                            </button>
                          ))}
                          {feedback.startsWith(t.log_id + "|") && (
                            <span role="status">{feedback.split("|")[1]}</span>
                          )}
                        </div>
                      )}
                      {!t.blocked && t.rows.length > 0 && (
                        <details className="mt-2 text-xs">
                          <summary className="cursor-pointer font-semibold">
                            Nguồn và cách tính
                          </summary>
                          {Object.entries(t.understood ?? {}).map(([k, v]) => (
                            <p key={k}>
                              {k.replaceAll("_", " ")} · {String(v)}
                            </p>
                          ))}
                          {t.sql && (
                            <pre className="mt-2 max-w-full break-all whitespace-pre-wrap">
                              {t.sql}
                            </pre>
                          )}
                        </details>
                      )}
                      {!t.blocked && t.rows.length > 0 && (
                        <AssistantExcelDownload
                          logId={t.log_id}
                          asking={busy}
                          onRefresh={() =>
                            sendAsk(t.question, turns[index - 1]?.context ?? {})
                          }
                        />
                      )}

                      {/* Smooth Recharts Visualization */}
                      {t.chart_spec &&
                        !compact &&
                        t.chart_spec.data.length > 1 && (
                          <div className="mt-3.5 rounded-xl border border-slate-200/80 bg-slate-50/40 p-4 dark:border-slate-800 dark:bg-slate-900/40">
                            <SmartBIDynamicChart spec={t.chart_spec} />
                          </div>
                        )}

                      {/* Data Table */}
                      {t.rows.length > 0 && (
                        <div className="mt-3.5">
                          <SIAPaginatedSection rows={t.rows}>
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
                                            {col === "sku" &&
                                            /\bma\s+san\s+pham\b/i.test(
                                              t.question
                                                .normalize("NFD")
                                                .replace(
                                                  /[\u0300-\u036f]/g,
                                                  "",
                                                ),
                                            )
                                              ? "Mã sản phẩm"
                                              : formatDataColumnLabel(col)}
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
                                        {Object.entries(r).map(
                                          ([col, val], cIdx) => {
                                            const isNum = isNumericDataColumn(
                                              col,
                                              val ?? t.rows[0][col],
                                            );
                                            return (
                                              <td
                                                key={cIdx}
                                                className={`px-3 py-2 tabular-nums ${
                                                  isNum
                                                    ? "text-end font-semibold whitespace-nowrap text-slate-900 dark:text-white"
                                                    : "text-start text-slate-700 dark:text-slate-200"
                                                }`}
                                              >
                                                {formatDataCellValue(col, val)}
                                              </td>
                                            );
                                          },
                                        )}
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
            </div>
          </div>
          <div className="mx-auto w-full max-w-4xl px-3 pt-2 pb-3">
            {error && (
              <p role="alert" className="mb-2 text-sm text-red-600">
                {tr("error")}
              </p>
            )}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (locked || !question.trim()) return;
                void sendAsk(question);
                setQuestion("");
              }}
              className="flex items-end gap-2 rounded-2xl border border-slate-300 p-2 pl-4 focus-within:border-teal-600 focus-within:ring-2 focus-within:ring-teal-500/15 dark:border-slate-600 dark:bg-slate-900"
            >
              <textarea
                ref={input}
                rows={1}
                aria-label="Câu hỏi"
                placeholder="Hỏi về doanh thu, tồn kho…"
                className="[field-sizing:content] max-h-32 min-w-0 flex-1 resize-none border-0 bg-transparent px-0 py-2 text-base leading-6 outline-none focus:ring-0 sm:text-sm sm:leading-6"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                readOnly={locked}
                onKeyDown={(e) => {
                  if (
                    e.key === "Enter" &&
                    !e.shiftKey &&
                    !e.nativeEvent.isComposing
                  ) {
                    e.preventDefault();
                    e.currentTarget.form?.requestSubmit();
                  }
                }}
              />
              <button
                type="submit"
                aria-label="Gửi câu hỏi"
                disabled={locked || !question.trim()}
                className="grid size-10 place-items-center rounded-xl bg-teal-700 text-white hover:bg-teal-800 disabled:opacity-50"
              >
                <Glyph name="send" />
              </button>
            </form>
            {!compact && (
              <p className="mt-2 text-center text-xs text-slate-500 dark:text-slate-400">
                Chỉ hiển thị dữ liệu của cửa hàng bạn được phép xem.
              </p>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
export function SIAAssistantPage() {
  return (
    <>
      <PageMeta
        title="Tra cứu số liệu | MartVi Insight"
        description="Tra cứu số liệu bán hàng và tồn kho bằng câu hỏi tiếng Việt"
      />
      <AssistantChatCore />
    </>
  );
}
export function SIAAssistantDrawer() {
  const { chatDrawerOpen, setChatDrawerOpen } = useSmartBI();
  const { pathname } = useLocation();
  if (/^\/(ai\/)?assistant\/?$/.test(pathname)) return null;
  return chatDrawerOpen ? (
    <div
      role="dialog"
      aria-label="Trợ lý AI"
      className="fixed right-2 bottom-2 z-99999 h-[min(650px,calc(100dvh-5rem))] w-[min(430px,calc(100vw-1rem))] rounded-2xl shadow-2xl ring-1 ring-slate-500/20 sm:right-5 sm:bottom-5"
    >
      <AssistantChatCore compact />
    </div>
  ) : (
    <button
      type="button"
      title="Mở trợ lý AI"
      aria-label="Mở trợ lý AI"
      onClick={() => setChatDrawerOpen(true)}
      className="fixed right-3 bottom-3 z-40 grid size-12 place-items-center rounded-full border-2 border-white bg-teal-700 text-white shadow-lg transition-colors hover:bg-teal-800 sm:right-5 sm:bottom-5 sm:size-14 dark:border-slate-700"
    >
      <Glyph name="chat" className="size-7" />
    </button>
  );
}

interface AdminUserRow {
  is_archived: boolean;
  owner_id?: number | null;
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
}

interface AdminParamsForm {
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
  smtp_has_password?: boolean;
  smtp_configured?: boolean;
}

interface AdminPayload {
  current_username?: string;
  summary?: {
    total_users: number;
    active_users: number;
    total_stores: number;
    smtp_configured: boolean;
    total_activity_logs: number;
    total_chat_logs: number;
    blocked_chat_count: number;
  };
  users: AdminUserRow[];
  roles: { code: string; label: string }[];
  locations: { code: string; name: string }[];
  params: AdminParamsForm;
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

const DEFAULT_INVENTORY_PARAMS = {
  service_level_a: 98,
  service_level_b: 95,
  service_level_c: 90,
  abc_a_pct: 80,
  abc_b_pct: 95,
  xyz_x_cv: 0.5,
  xyz_y_cv: 1.0,
  dead_stock_days: 90,
  slow_moving_doh: 60,
  order_cycle_days: 7,
  anomaly_min_amount: 1500000,
};

/**
 * SCR-10: Quản trị Hệ thống (M01: ADM-02, ADM-06, ADM-07)
 */
export function SIAAdminSettingsPage() {
  const tUsers = useTranslations("siaAdminUsers");
  const { isAdmin, session, refreshWorkspace } = useSmartBI();
  const [tab, setTab] = useState<"users" | "params" | "logs">("users");
  const [initialAdmin] = useState(() =>
    peekApiCache<AdminPayload>("/api/sia/admin/"),
  );
  const [data, setData] = useState<AdminPayload | null>(initialAdmin);
  const [loadingAdmin, setLoadingAdmin] = useState(!initialAdmin);
  const [loadError, setLoadError] = useState("");

  // User form state (create vs edit mode)
  const [userDialogOpen, setUserDialogOpen] = useState(false);
  const [editingUserId, setEditingUserId] = useState<number | null>(null);
  const [uname, setUname] = useState("");
  const [uFullName, setUFullName] = useState("");
  const [uEmail, setUEmail] = useState("");
  const [uPhone, setUPhone] = useState("");
  const [uDepartment, setUDepartment] = useState("");
  const [pwd, setPwd] = useState("");
  const [confirmPwd, setConfirmPwd] = useState("");
  const [showPwd, setShowPwd] = useState(false);
  const [showConfirmPwd, setShowConfirmPwd] = useState(false);
  const [ownerId, setOwnerId] = useState("");
  const [uRole, setURole] = useState("PLANNER");
  const [uStores, setUStores] = useState<string[]>(["CH01"]);
  const [uActive, setUActive] = useState(true);
  const [userList, setUserList] = useState<
    "all" | "active" | "inactive" | "archived"
  >("all");
  const [lastToggle, setLastToggle] = useState<{
    id: number;
    revision: number;
  } | null>(null);
  const changedRow = useRef<HTMLTableRowElement | null>(null);
  useEffect(() => {
    if (lastToggle) changedRow.current?.scrollIntoView({ block: "nearest" });
  }, [lastToggle]);
  const [roleFilter, setRoleFilter] = useState("ALL");
  const [savingUser, setSavingUser] = useState(false);
  const [busyUserId, setBusyUserId] = useState<number | null>(null);
  const [confirmArchiveId, setConfirmArchiveId] = useState<number | null>(null);

  // Params & SMTP state
  const [paramsForm, setParamsForm] = useState<AdminParamsForm | null>(
    initialAdmin?.params ? { ...initialAdmin.params, smtp_password: "" } : null,
  );
  const [showSmtpPwd, setShowSmtpPwd] = useState(false);
  const [savingParams, setSavingParams] = useState(false);
  const [testEmailTo, setTestEmailTo] = useState("");
  const [testingSmtp, setTestingSmtp] = useState(false);

  // Logs filter & SQL audit state
  const [logActionFilter, setLogActionFilter] = useState("ALL");
  const [logActorFilter, setLogActorFilter] = useState("ALL");
  const [chatStatusFilter, setChatStatusFilter] = useState<
    "ALL" | "OK" | "BLOCKED"
  >("ALL");
  const [chatRatingFilter, setChatRatingFilter] = useState<
    "ALL" | "UP" | "DOWN" | "NONE"
  >("ALL");
  const [expandedSqlId, setExpandedSqlId] = useState<number | null>(null);
  const [copiedSqlId, setCopiedSqlId] = useState<number | null>(null);

  const [notice, setNotice] = useState("");
  const [err, setErr] = useState("");

  const loadAdmin = useCallback(async (opts?: { silent?: boolean }) => {
    if (!opts?.silent) setLoadingAdmin(true);
    setLoadError("");
    try {
      const res = await apiGet<AdminPayload>("/api/sia/admin/", undefined, {
        bypassCache: true,
      });
      setData(res);
      setParamsForm({ ...res.params, smtp_password: "" });
      setTestEmailTo((prev) => prev || res.params.smtp_user || "");
    } catch (eObj: unknown) {
      const msg =
        eObj instanceof Error
          ? eObj.message
          : "Không tải được dữ liệu quản trị hệ thống.";
      setLoadError(msg);
    } finally {
      setLoadingAdmin(false);
    }
  }, []);

  useEffect(() => {
    if (isAdmin) {
      void loadAdmin({ silent: Boolean(initialAdmin) });
    }
  }, [isAdmin, loadAdmin, initialAdmin]);

  const currentUsername = data?.current_username || session?.username || "";

  const userLists = useMemo(() => {
    const groups: Record<typeof userList, AdminUserRow[]> = {
      all: [],
      active: [],
      inactive: [],
      archived: [],
    };
    for (const u of data?.users ?? []) {
      if (!u.is_archived) groups.all.push(u);
      if (u.is_archived) groups.archived.push(u);
      else if (u.is_active && (u.role !== "PLANNER" || u.owner_id))
        groups.active.push(u);
      else groups.inactive.push(u);
    }
    const recent = new Map<string, number>();
    for (const log of data?.activity_logs ?? []) {
      if (log.action_type === "TOGGLE_USER_STATUS")
        recent.set(
          log.target_summary,
          Math.max(log.id, recent.get(log.target_summary) ?? 0),
        );
    }
    const rank = (u: AdminUserRow) =>
      u.id === lastToggle?.id
        ? Number.MAX_SAFE_INTEGER
        : (recent.get(u.username) ?? 0);
    for (const list of [groups.all, groups.active, groups.inactive])
      list.sort((a, b) => rank(b) - rank(a));
    return groups;
  }, [data, lastToggle]);
  const listedUsers = userLists[userList];
  const switchList = (next: typeof userList) => {
    setUserList(next);
    setRoleFilter("ALL");
    setConfirmArchiveId(null);
  };
  const filteredUsers = useMemo(() => {
    return roleFilter === "ALL"
      ? listedUsers
      : listedUsers.filter((u) => u.role === roleFilter);
  }, [listedUsers, roleFilter]);

  const activityActionOptions = useMemo(() => {
    if (!data) return [];
    const seen = new Set<string>();
    data.activity_logs.forEach((lg) => {
      if (lg.action_type) seen.add(lg.action_type);
    });
    return Array.from(seen).sort();
  }, [data]);

  const activityActorOptions = useMemo(() => {
    if (!data) return [];
    const seen = new Set<string>();
    data.activity_logs.forEach((lg) => {
      if (lg.actor) seen.add(lg.actor);
    });
    return Array.from(seen).sort();
  }, [data]);

  const filteredActivityLogs = useMemo(() => {
    if (!data) return [];
    return data.activity_logs.filter((lg) => {
      if (logActionFilter !== "ALL" && lg.action_type !== logActionFilter) {
        return false;
      }
      if (logActorFilter !== "ALL" && lg.actor !== logActorFilter) {
        return false;
      }
      return true;
    });
  }, [data, logActionFilter, logActorFilter]);

  const filteredChatLogs = useMemo(() => {
    if (!data) return [];
    return data.chat_logs.filter((cl) => {
      if (chatStatusFilter === "BLOCKED" && !cl.was_blocked) return false;
      if (chatStatusFilter === "OK" && cl.was_blocked) return false;
      if (chatRatingFilter === "UP" && cl.rating !== 1) return false;
      if (chatRatingFilter === "DOWN" && cl.rating !== -1) return false;
      if (chatRatingFilter === "NONE" && cl.rating !== 0) return false;
      return true;
    });
  }, [data, chatStatusFilter, chatRatingFilter]);

  if (!isAdmin) return <Navigate to="/" replace />;

  const resetUserForm = () => {
    setEditingUserId(null);
    setUname("");
    setUFullName("");
    setUEmail("");
    setUPhone("");
    setUDepartment("");
    setPwd("");
    setConfirmPwd("");
    setShowPwd(false);
    setShowConfirmPwd(false);
    setOwnerId("");
    setURole("PLANNER");
    setUStores(data?.locations[0] ? [data.locations[0].code] : ["CH01"]);
    setUActive(true);
    setConfirmArchiveId(null);
    setErr("");
  };

  const selectUserForEdit = (u: AdminUserRow) => {
    setUserDialogOpen(true);
    setEditingUserId(u.id);
    setUname(u.username);
    setUFullName(u.full_name || "");
    setUEmail(u.email || "");
    setUPhone(u.phone || "");
    setUDepartment(u.department || "");
    setPwd("");
    setConfirmPwd("");
    setShowPwd(false);
    setShowConfirmPwd(false);
    setOwnerId(u.owner_id ? String(u.owner_id) : "");
    setURole(u.role);
    setUStores(u.stores.length > 0 ? u.stores : []);
    setUActive(u.is_archived || u.is_active);
    setConfirmArchiveId(null);
    setErr("");
    setNotice("");
  };

  const isEditingSelf = Boolean(
    editingUserId !== null &&
    currentUsername &&
    uname.trim().toLowerCase() === currentUsername.toLowerCase(),
  );

  const handleSaveUser = async (e: FormEvent) => {
    e.preventDefault();
    if (!session?.csrf_token) return;
    setErr("");
    setNotice("");

    const cleanUname = uname.trim().toLowerCase();
    const cleanEmail = uEmail.trim().toLowerCase();
    const trimmedPwd = pwd.trim();
    const trimmedConfirm = confirmPwd.trim();

    if (!cleanUname) {
      setErr("Vui lòng nhập tên đăng nhập.");
      return;
    }
    if (editingUserId === null && !/^[a-z0-9_.-]{3,60}$/.test(cleanUname)) {
      setErr(
        "Tên đăng nhập phải dài 3–60 ký tự, chỉ gồm chữ thường không dấu, số và ký tự _ . -",
      );
      return;
    }
    if (
      !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(cleanEmail) ||
      (["MANAGER", "PLANNER"].includes(uRole) &&
        !cleanEmail.endsWith("@gmail.com"))
    ) {
      setErr("Nhập email hợp lệ. Tài khoản trang bán hàng cần dùng Gmail.");
      return;
    }
    if (editingUserId === null && !trimmedPwd) {
      setErr("Vui lòng nhập mật khẩu (tối thiểu 8 ký tự) cho tài khoản mới.");
      return;
    }
    if (trimmedPwd || trimmedConfirm) {
      if (trimmedPwd.length < 8) {
        setErr("Mật khẩu phải có ít nhất 8 ký tự.");
        return;
      }
      if (trimmedPwd !== trimmedConfirm) {
        setErr("Xác nhận mật khẩu chưa khớp với mật khẩu đã nhập.");
        return;
      }
    }
    if (uRole === "PLANNER" && !ownerId) {
      setErr("Hãy chọn chủ cửa hàng cho nhân viên.");
      return;
    }
    if (uRole === "STORE_MANAGER" && uStores.length === 0) {
      setErr("Vui lòng chọn ít nhất 1 cửa hàng được phép xem cho vai trò này.");
      return;
    }

    setSavingUser(true);
    try {
      const res = await apiPost<{
        status: string;
        created?: boolean;
        username?: string;
      }>("/api/sia/admin/", session.csrf_token, {
        action: "save_user",
        user_id: editingUserId,
        username: cleanUname,
        full_name: uFullName.trim(),
        email: cleanEmail,
        phone: uPhone.trim(),
        department: uDepartment.trim(),
        password: trimmedPwd,
        confirm_password: trimmedConfirm,
        role: uRole,
        owner_id: uRole === "PLANNER" && ownerId ? Number(ownerId) : null,
        stores: uRole === "ADMIN" ? [] : uStores,
        is_active: uActive,
      });
      setNotice(
        res.created
          ? `Đã tạo mới tài khoản ${res.username || cleanUname} và cấp quyền cửa hàng thành công.`
          : `Đã cập nhật tài khoản & phân quyền cửa hàng cho ${res.username || cleanUname}.`,
      );
      setPwd("");
      setConfirmPwd("");
      setUserDialogOpen(false);
      switchList("all");
      resetUserForm();
      await loadAdmin({ silent: true });
    } catch (eObj: unknown) {
      setErr(eObj instanceof Error ? eObj.message : "Lưu người dùng thất bại.");
    } finally {
      setSavingUser(false);
    }
  };

  const handleToggleUserActive = async (u: AdminUserRow) => {
    if (!session?.csrf_token) return;
    setErr("");
    setNotice("");
    setBusyUserId(u.id);
    try {
      const res = await apiPost<{
        status: string;
        username: string;
        is_active: boolean;
      }>("/api/sia/admin/", session.csrf_token, {
        action: "toggle_user_active",
        user_id: u.id,
        is_active: !u.is_active,
      });
      setNotice(
        res.is_active
          ? `Đã mở khóa tài khoản ${res.username}.`
          : `Đã khóa tài khoản ${res.username}.`,
      );
      if (editingUserId === u.id) setUActive(res.is_active);
      setData(
        (previous) =>
          previous && {
            ...previous,
            users: previous.users.map((row) =>
              row.id === u.id ? { ...row, is_active: res.is_active } : row,
            ),
          },
      );
      setUserList("all");
      setConfirmArchiveId(null);
      setLastToggle((prev) => ({
        id: u.id,
        revision: (prev?.revision ?? 0) + 1,
      }));
      await loadAdmin({ silent: true });
    } catch (eObj: unknown) {
      setErr(
        eObj instanceof Error
          ? eObj.message
          : "Không thay đổi được trạng thái tài khoản.",
      );
    } finally {
      setBusyUserId(null);
    }
  };

  const handleArchiveUser = async (u: AdminUserRow) => {
    if (!session?.csrf_token) return;
    setErr("");
    setNotice("");
    setBusyUserId(u.id);
    try {
      await apiPost("/api/sia/admin/", session.csrf_token, {
        action: "delete_user",
        user_id: u.id,
      });
      setNotice(`Đã lưu trữ và khóa tài khoản ${u.username}.`);
      if (editingUserId === u.id) {
        resetUserForm();
      }
      setConfirmArchiveId(null);
      await loadAdmin({ silent: true });
    } catch (eObj: unknown) {
      setErr(
        eObj instanceof Error ? eObj.message : "Không thể lưu trữ tài khoản.",
      );
    } finally {
      setBusyUserId(null);
    }
  };

  const handleSaveParams = async (e: FormEvent) => {
    e.preventDefault();
    if (!session?.csrf_token || !paramsForm) return;
    setErr("");
    setNotice("");

    const {
      service_level_a,
      service_level_b,
      service_level_c,
      abc_a_pct,
      abc_b_pct,
      xyz_x_cv,
      xyz_y_cv,
      dead_stock_days,
      slow_moving_doh,
      order_cycle_days,
      anomaly_min_amount,
      smtp_port,
    } = paramsForm;

    if (
      service_level_a < 50 ||
      service_level_a > 99.9 ||
      service_level_b < 50 ||
      service_level_b > 99.9 ||
      service_level_c < 50 ||
      service_level_c > 99.9
    ) {
      setErr("Mức phục vụ các nhóm A, B, C phải nằm trong khoảng 50% – 99.9%.");
      return;
    }
    if (!(
      service_level_a >= service_level_b && service_level_b >= service_level_c
    )) {
      setErr("Mức phục vụ phải theo thứ tự: Nhóm A ≥ Nhóm B ≥ Nhóm C.");
      return;
    }
    if (!(abc_a_pct >= 10 && abc_a_pct < abc_b_pct && abc_b_pct <= 99.5)) {
      setErr(
        "Tỷ lệ doanh thu tích lũy phải thỏa mãn 10% ≤ Nhóm A < Nhóm B ≤ 99.5%.",
      );
      return;
    }
    if (!(xyz_x_cv >= 0.05 && xyz_x_cv < xyz_y_cv && xyz_y_cv <= 5)) {
      setErr(
        "Mức biến động nhu cầu phải thỏa mãn 0.05 ≤ Nhóm X < Nhóm Y ≤ 5.0.",
      );
      return;
    }
    if (dead_stock_days < 7 || dead_stock_days > 730) {
      setErr("Số ngày không bán được hàng phải trong khoảng 7 – 730 ngày.");
      return;
    }
    if (slow_moving_doh < 7 || slow_moving_doh > 730) {
      setErr(
        "Số ngày đủ bán để xếp vào nhóm bán chậm phải trong khoảng 7 – 730 ngày.",
      );
      return;
    }
    if (order_cycle_days < 1 || order_cycle_days > 90) {
      setErr("Chu kỳ đặt hàng phải trong khoảng 1 – 90 ngày.");
      return;
    }
    if (anomaly_min_amount < 0) {
      setErr("Giá trị lệch bất thường tối thiểu không được âm.");
      return;
    }
    if (smtp_port < 1 || smtp_port > 65535) {
      setErr("Cổng gửi thư phải trong khoảng 1 – 65535.");
      return;
    }

    setSavingParams(true);
    try {
      const res = await apiPost<{
        status: string;
        rebuilt?: { proposals: number; anomalies: number; alerts: number };
      }>("/api/sia/admin/", session.csrf_token, {
        action: "save_params",
        service_level_a,
        service_level_b,
        service_level_c,
        abc_a_pct,
        abc_b_pct,
        xyz_x_cv,
        xyz_y_cv,
        dead_stock_days,
        slow_moving_doh,
        order_cycle_days,
        anomaly_min_amount,
        smtp_host: paramsForm.smtp_host,
        smtp_port: paramsForm.smtp_port,
        smtp_user: paramsForm.smtp_user,
        smtp_password: paramsForm.smtp_password,
      });
      const stats = res.rebuilt
        ? ` (${res.rebuilt.proposals} đề xuất đặt hàng, ${res.rebuilt.anomalies} bất thường, ${res.rebuilt.alerts} cảnh báo đã đồng bộ).`
        : ".";
      setNotice(
        `Đã cập nhật tham số nghiệp vụ, cấu hình Email và tính toán lại toàn bộ mức dự phòng, ngưỡng đặt hàng và nhóm hàng${stats}`,
      );
      await loadAdmin({ silent: true });
      refreshWorkspace();
    } catch (eObj: unknown) {
      setErr(eObj instanceof Error ? eObj.message : "Lưu tham số thất bại.");
    } finally {
      setSavingParams(false);
    }
  };

  const handleTestSmtp = async () => {
    if (!session?.csrf_token) return;
    setErr("");
    setNotice("");
    const target = (
      testEmailTo ||
      session.email ||
      paramsForm?.smtp_user ||
      ""
    ).trim();
    if (!target || !target.includes("@")) {
      setErr("Vui lòng nhập địa chỉ Email nhận kiểm tra hợp lệ.");
      return;
    }
    setTestingSmtp(true);
    try {
      const res = await apiPost<{ status: string; to_email: string }>(
        "/api/sia/admin/",
        session.csrf_token,
        {
          action: "test_smtp",
          to_email: target,
        },
      );
      setNotice(
        `Đã gửi email kiểm tra gửi thư thành công tới ${res.to_email}. Vui lòng kiểm tra hộp thư đến.`,
      );
      await loadAdmin({ silent: true });
    } catch (eObj: unknown) {
      setErr(
        eObj instanceof Error
          ? eObj.message
          : "Gửi email kiểm tra gửi thư thất bại.",
      );
    } finally {
      setTestingSmtp(false);
    }
  };

  const toggleStore = (code: string) => {
    setUStores((prev) =>
      prev.includes(code) ? prev.filter((c) => c !== code) : [...prev, code],
    );
  };

  const handleCopySql = async (id: number, sql: string) => {
    try {
      await navigator.clipboard.writeText(sql);
      setCopiedSqlId(id);
      window.setTimeout(() => {
        setCopiedSqlId((cur) => (cur === id ? null : cur));
      }, 1800);
    } catch {
      // Ignore clipboard failures in restricted contexts
    }
  };

  const switchTab = (next: "users" | "params" | "logs") => {
    setTab(next);
    setErr("");
    setNotice("");
  };

  const inputClass =
    "h-10 w-full rounded-lg border border-slate-200 bg-slate-50/70 px-3 text-xs text-slate-900 placeholder:text-slate-400 focus:border-brand-500 focus:bg-white focus:outline-none disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-500 dark:border-slate-700 dark:bg-slate-900 dark:text-white dark:disabled:bg-slate-800/70 dark:disabled:text-slate-400";

  return (
    <>
      <PageMeta
        title="Quản trị Người dùng, Tham số & Nhật ký | MartVi Insight"
        description="Quản lý 4 vai trò người dùng, danh sách cửa hàng, cấu hình tham số tồn kho và phân nhóm hàng và xem nhật ký hệ thống"
      />
      <SIAPageHeader
        title="Quản trị Người dùng, Tham số & Nhật ký"
        subtitle="Cấp vai trò, khóa hoặc mở tài khoản, phân quyền cửa hàng, tinh chỉnh tham số tồn kho và kiểm toán nhật ký hệ thống."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-lg border border-slate-200/90 bg-slate-100/80 p-0.5 dark:border-slate-700/80 dark:bg-slate-900">
              <button
                type="button"
                onClick={() => switchTab("users")}
                className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                  tab === "users"
                    ? "bg-white text-slate-900 shadow-xs dark:bg-slate-800 dark:text-white"
                    : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
                }`}
              >
                Người dùng và phân quyền
              </button>
              <button
                type="button"
                onClick={() => switchTab("params")}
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
                onClick={() => switchTab("logs")}
                className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                  tab === "logs"
                    ? "bg-white text-slate-900 shadow-xs dark:bg-slate-800 dark:text-white"
                    : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
                }`}
              >
                Nhật ký hoạt động
              </button>
            </div>
            <Button
              type="button"
              variant="outline"
              size="xs"
              disabled={loadingAdmin}
              onClick={() => void loadAdmin()}
            >
              {loadingAdmin ? "Đang tải..." : "Làm mới"}
            </Button>
          </div>
        }
      />

      {notice && (
        <div className="mb-4 flex items-start justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50/90 p-3.5 text-xs font-medium text-emerald-800 dark:border-emerald-500/30 dark:bg-emerald-500/12 dark:text-emerald-200">
          <span>{notice}</span>
          <button
            type="button"
            onClick={() => setNotice("")}
            aria-label="Đóng thông báo"
            className="shrink-0 rounded p-0.5 text-emerald-700 hover:bg-emerald-100 dark:text-emerald-300 dark:hover:bg-emerald-500/20"
          >
            <XIcon className="size-3.5" />
          </button>
        </div>
      )}
      {err && !userDialogOpen && (
        <div className="mb-4 flex items-start justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50/90 p-3.5 text-xs font-medium text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/12 dark:text-rose-300">
          <span>{err}</span>
          <button
            type="button"
            onClick={() => setErr("")}
            aria-label="Đóng cảnh báo"
            className="shrink-0 rounded p-0.5 text-rose-600 hover:bg-rose-100 dark:text-rose-300 dark:hover:bg-rose-500/20"
          >
            <XIcon className="size-3.5" />
          </button>
        </div>
      )}

      {!data && loadError && (
        <SIAPanel title="Không thể tải dữ liệu Quản trị">
          <div className="flex flex-col items-start gap-3 py-2 text-xs text-slate-600 dark:text-slate-300">
            <p>{loadError}</p>
            <Button type="button" size="sm" onClick={() => void loadAdmin()}>
              Thử tải lại
            </Button>
          </div>
        </SIAPanel>
      )}

      {!data && !loadError && <SIASkeletonDashboard />}

      {data && tab === "users" && (
        <div className="sia-metrics mb-4 @3xl:grid-cols-4">
          <SIAKpiCard
            label="Tài khoản hoạt động"
            value={`${data.summary?.active_users ?? data.users.filter((u) => u.is_active).length} / ${data.summary?.total_users ?? data.users.length}`}
            subtext="Tài khoản nội bộ MartVi Insight"
          />
          <SIAKpiCard
            label="Cửa hàng được cấp quyền"
            value={`${data.summary?.total_stores ?? data.locations.length} điểm`}
            subtext="Phạm vi phân quyền dữ liệu"
          />
          <SIAKpiCard
            label="Email gửi mã xác nhận"
            value={
              data.params.smtp_configured || data.summary?.smtp_configured
                ? "Sẵn sàng"
                : "Chưa cấu hình"
            }
            subtext={data.params.smtp_user || "Chưa nhập tài khoản gửi"}
          />
          <SIAKpiCard
            label="Lượt tra cứu số liệu"
            value={`${data.summary?.total_activity_logs ?? data.activity_logs.length} / ${data.summary?.total_chat_logs ?? data.chat_logs.length}`}
            subtext={`${data.summary?.blocked_chat_count ?? data.chat_logs.filter((c) => c.was_blocked).length} truy vấn bị chặn an toàn`}
          />
        </div>
      )}

      {data && tab === "users" && (
        <Dialog
          open={userDialogOpen}
          onOpenChange={(open) => {
            if (savingUser) return;
            setUserDialogOpen(open);
            if (!open) resetUserForm();
          }}
        >
          <DialogContent
            className="max-h-[calc(100dvh-2rem)] overflow-y-auto sm:max-w-2xl"
            showCloseButton={false}
          >
            <DialogHeader className="pe-10">
              <DialogTitle className="break-words">
                {editingUserId !== null
                  ? tUsers("editTitle", { username: uname })
                  : tUsers("create")}
              </DialogTitle>
              <DialogDescription>
                {editingUserId !== null
                  ? tUsers("editDescription")
                  : tUsers("createDescription")}
              </DialogDescription>
            </DialogHeader>
            <DialogClose
              disabled={savingUser}
              render={
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  className="absolute inset-e-3 top-3"
                  aria-label={tUsers("close")}
                >
                  <XIcon className="size-4" />
                </Button>
              }
            />
            {err && (
              <div
                role="alert"
                className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300"
              >
                {err}
              </div>
            )}
            <form
              noValidate
              onSubmit={(e) => void handleSaveUser(e)}
              className="space-y-3.5"
            >
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                    Tên đăng nhập <span className="text-rose-500">*</span>
                  </label>
                  <input
                    type="text"
                    disabled={editingUserId !== null}
                    value={uname}
                    onChange={(e) => setUname(e.target.value)}
                    placeholder="Ví dụ: cuahang_minhanh"
                    className={inputClass}
                  />
                  {editingUserId !== null && (
                    <p className="mt-1 text-[11px] text-slate-400">
                      Tên đăng nhập cố định khi chỉnh sửa.
                    </p>
                  )}
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                    Họ và tên nhân sự
                  </label>
                  <input
                    type="text"
                    value={uFullName}
                    onChange={(e) => setUFullName(e.target.value)}
                    placeholder="Ví dụ: Nguyễn Văn B"
                    className={inputClass}
                  />
                </div>
              </div>

              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                  Email công vụ <span className="text-rose-500">*</span>
                </label>
                <input
                  type="email"
                  value={uEmail}
                  onChange={(e) => setUEmail(e.target.value)}
                  placeholder="Ví dụ: ten.cuahang@gmail.com"
                  className={inputClass}
                />
                <p className="mt-1 text-[11px] text-slate-400">
                  Người dùng dùng địa chỉ email này để đăng nhập và nhận mã xác
                  nhận.
                </p>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                    Số điện thoại
                  </label>
                  <input
                    type="text"
                    value={uPhone}
                    onChange={(e) => setUPhone(e.target.value)}
                    placeholder="Ví dụ: 0901234567"
                    className={inputClass}
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                    Bộ phận / Phòng ban
                  </label>
                  <input
                    type="text"
                    value={uDepartment}
                    onChange={(e) => setUDepartment(e.target.value)}
                    placeholder="Ví dụ: Khối Vận hành"
                    className={inputClass}
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label
                    htmlFor="admin-user-new-pwd"
                    className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200"
                  >
                    {editingUserId !== null ? "Mật khẩu mới" : "Mật khẩu"}{" "}
                    {editingUserId === null && (
                      <span className="text-rose-500">*</span>
                    )}
                  </label>
                  <div className="relative">
                    <input
                      id="admin-user-new-pwd"
                      type={showPwd ? "text" : "password"}
                      autoComplete="new-password"
                      value={pwd}
                      onChange={(e) => setPwd(e.target.value)}
                      placeholder={
                        editingUserId !== null
                          ? "Để trống nếu giữ nguyên"
                          : "Tối thiểu 8 ký tự"
                      }
                      className={`${inputClass} pe-10`}
                    />
                    <button
                      type="button"
                      onClick={() => setShowPwd((v) => !v)}
                      aria-label={showPwd ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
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
                    Xác nhận mật khẩu{" "}
                    {editingUserId === null && (
                      <span className="text-rose-500">*</span>
                    )}
                  </label>
                  <div className="relative">
                    <input
                      id="admin-user-confirm-pwd"
                      type={showConfirmPwd ? "text" : "password"}
                      autoComplete="new-password"
                      value={confirmPwd}
                      onChange={(e) => setConfirmPwd(e.target.value)}
                      placeholder="Nhập lại mật khẩu"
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
                          ? "Ẩn xác nhận mật khẩu"
                          : "Hiện xác nhận mật khẩu"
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
                  Xác nhận mật khẩu chưa khớp với mật khẩu đã nhập.
                </p>
              )}

              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                  Vai trò MartVi Insight
                </label>
                <SIASelect
                  value={uRole}
                  disabled={isEditingSelf}
                  aria-label="Chọn vai trò MartVi Insight"
                  onChange={(e) => {
                    setURole(e.target.value);
                    setOwnerId("");
                  }}
                  className={inputClass}
                >
                  {data.roles.map((r) => (
                    <option key={r.code} value={r.code}>
                      {r.label}
                    </option>
                  ))}
                </SIASelect>
              </div>

              {uRole === "PLANNER" ? (
                <div className="space-y-2">
                  <label
                    className="text-sm font-medium"
                    htmlFor="planner-owner"
                  >
                    Chủ cửa hàng phụ trách *
                  </label>
                  <select
                    id="planner-owner"
                    required
                    className={inputClass}
                    value={ownerId}
                    onChange={(e) => setOwnerId(e.target.value)}
                  >
                    <option value="">Chọn chủ cửa hàng</option>
                    {data.users
                      .filter(
                        (o) =>
                          o.role === "MANAGER" &&
                          o.is_active &&
                          o.id !== editingUserId,
                      )
                      .map((o) => (
                        <option key={o.id} value={o.id}>
                          {o.full_name} ({o.username})
                        </option>
                      ))}
                  </select>
                  <p className="text-xs text-slate-500 dark:text-slate-300">
                    Nhân viên kế hoạch chỉ đăng nhập ở mục Nhân viên trên trang
                    bán hàng và làm việc tại cửa hàng đã chọn.
                  </p>
                </div>
              ) : uRole === "MANAGER" ? (
                <p className="text-sm">
                  Chỉ đăng nhập ở mục Chủ cửa hàng trên trang bán hàng. Tài
                  khoản quản lý cửa hàng và nhân viên của mình.
                </p>
              ) : uRole === "ADMIN" ? (
                <div className="rounded-lg border border-indigo-200/80 bg-indigo-50/60 px-3 py-2.5 text-xs text-indigo-800 dark:border-indigo-500/30 dark:bg-indigo-500/10 dark:text-indigo-200">
                  Vai trò <strong>Quản trị hệ thống</strong> chỉ đăng nhập
                  MartVi Insight và có quyền truy cập dữ liệu toàn bộ{" "}
                  <strong>{data.locations.length} cửa hàng</strong> trong hệ
                  thống.
                </div>
              ) : (
                <div>
                  <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                    <label className="text-xs font-semibold text-slate-700 dark:text-slate-200">
                      Cửa hàng được phép xem{" "}
                      <span className="font-normal text-slate-400">
                        ({uStores.length}/{data.locations.length})
                      </span>
                    </label>
                    <div className="flex items-center gap-2 text-[11px]">
                      <button
                        type="button"
                        onClick={() =>
                          setUStores(data.locations.map((l) => l.code))
                        }
                        className="font-medium text-brand-600 hover:underline dark:text-brand-400"
                      >
                        Chọn tất cả
                      </button>
                      <span className="text-slate-300 dark:text-slate-600">
                        |
                      </span>
                      <button
                        type="button"
                        onClick={() => setUStores([])}
                        className="font-medium text-slate-500 hover:underline dark:text-slate-400"
                      >
                        Bỏ chọn
                      </button>
                    </div>
                  </div>
                  <div className="flex max-h-40 flex-wrap gap-2 overflow-y-auto rounded-lg border border-slate-200/80 bg-slate-50/50 p-2.5 dark:border-slate-700/80 dark:bg-slate-900/50">
                    {data.locations.map((loc) => {
                      const checked = uStores.includes(loc.code);
                      return (
                        <label
                          key={loc.code}
                          title={loc.name}
                          className={`flex cursor-pointer items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs transition ${
                            checked
                              ? "border-brand-400 bg-brand-50 text-brand-700 dark:border-brand-500/60 dark:bg-brand-500/15 dark:text-brand-200"
                              : "border-slate-200 bg-white text-slate-700 hover:border-slate-300 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300"
                          }`}
                        >
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() => toggleStore(loc.code)}
                          />
                          <span className="font-mono font-medium">
                            {loc.code}
                          </span>
                        </label>
                      );
                    })}
                  </div>
                </div>
              )}

              <label
                className={`flex items-center gap-2 text-xs font-medium ${
                  isEditingSelf
                    ? "cursor-not-allowed text-slate-400"
                    : "cursor-pointer text-slate-700 dark:text-slate-300"
                }`}
              >
                <input
                  type="checkbox"
                  disabled={isEditingSelf}
                  checked={uActive}
                  onChange={(e) => setUActive(e.target.checked)}
                />
                <span>
                  Cho phép đăng nhập và hoạt động
                  {isEditingSelf ? " (Tài khoản đang đăng nhập)" : ""}
                </span>
              </label>

              <div className="flex items-center gap-2 pt-1">
                <Button type="submit" disabled={savingUser} className="flex-1">
                  {savingUser
                    ? "Đang lưu..."
                    : editingUserId !== null
                      ? "Cập nhật Tài khoản & Phân quyền"
                      : "Tạo Tài khoản & Cấp quyền"}
                </Button>
                <DialogClose
                  disabled={savingUser}
                  render={<Button type="button" variant="outline" />}
                >
                  {tUsers("cancel")}
                </DialogClose>
              </div>
            </form>
          </DialogContent>

          <SIAPanel
            title={
              userList === "archived"
                ? "Danh sách tài khoản lưu trữ"
                : tUsers("title")
            }
            subtitle={
              userList === "archived"
                ? "Tài khoản đã lưu trữ không thể đăng nhập. Chọn Khôi phục để kiểm tra quyền trước khi lưu."
                : tUsers("listDescription")
            }
            className="w-full"
            action={
              <div className="ms-auto flex max-w-full flex-wrap items-center justify-end gap-2">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() =>
                    switchList(userList === "archived" ? "all" : "archived")
                  }
                >
                  {userList === "archived"
                    ? "Quay lại danh sách người dùng"
                    : "Danh sách tài khoản lưu trữ"}
                </Button>
                <DialogTrigger
                  onClick={resetUserForm}
                  render={<Button type="button" className="shrink-0" />}
                >
                  {tUsers("create")}
                </DialogTrigger>
              </div>
            }
          >
            <SIAPaginatedSection
              key={userList + (lastToggle?.revision ?? 0)}
              rows={filteredUsers}
              hideSinglePage
              searchThreshold={0}
              searchPlaceholder="Tìm theo họ tên, tên đăng nhập, email, cửa hàng…"
              toolbarExtra={
                <div className="flex max-w-full flex-wrap items-center gap-2">
                  {userList !== "archived" && (
                    <SIASelect
                      aria-label="Trạng thái tài khoản"
                      value={userList}
                      onChange={(e) =>
                        switchList(
                          e.target.value === "all"
                            ? "all"
                            : e.target.value === "active"
                              ? "active"
                              : "inactive",
                        )
                      }
                    >
                      <option value="all">
                        Tất cả trạng thái ({userLists.all.length})
                      </option>
                      <option value="active">
                        Đang hoạt động ({userLists.active.length})
                      </option>
                      <option value="inactive">
                        Chưa hoạt động ({userLists.inactive.length})
                      </option>
                    </SIASelect>
                  )}
                  <SIASelect
                    value={roleFilter}
                    aria-label="Lọc theo vai trò"
                    onChange={(e) => setRoleFilter(e.target.value)}
                    className="h-8 rounded-lg border border-slate-200 bg-white px-2.5 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
                  >
                    <option value="ALL">
                      Tất cả vai trò ({listedUsers.length})
                    </option>
                    {data.roles.map((r) => (
                      <option key={r.code} value={r.code}>
                        {r.label}
                      </option>
                    ))}
                  </SIASelect>
                </div>
              }
            >
              {(pageUsers) =>
                !pageUsers.length ? (
                  <p
                    role="status"
                    className="py-8 text-center text-sm text-slate-600 dark:text-slate-300"
                  >
                    {roleFilter !== "ALL"
                      ? "Không có tài khoản thuộc vai trò này."
                      : userList === "archived"
                        ? "Chưa có tài khoản nào được lưu trữ."
                        : "Không có tài khoản trong danh sách này."}
                  </p>
                ) : (
                  <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
                    <table className="sia-users w-full text-xs">
                      <thead className="sr-only @3xl:not-sr-only">
                        <tr className="border-b border-slate-200 bg-slate-50/70 text-slate-600 dark:border-slate-800 dark:bg-slate-900/50 dark:text-slate-300">
                          <th className="px-2 py-2.5 text-start">
                            Nhân sự & Tài khoản
                          </th>
                          <th className="px-2 py-2.5 text-start">
                            Vai trò & Cửa hàng
                          </th>
                          <th className="px-2 py-2.5 text-center">
                            Trạng thái
                          </th>
                          <th className="py-2.5 ps-2 pe-8 text-end">
                            Thao tác
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                        {pageUsers.map((u) => {
                          const isSelf =
                            currentUsername.toLowerCase() ===
                            u.username.toLowerCase();
                          const isSelected = editingUserId === u.id;
                          const isBusy = busyUserId === u.id;
                          return (
                            <tr
                              key={u.id}
                              ref={
                                lastToggle?.id === u.id ? changedRow : undefined
                              }
                              onClick={() => selectUserForEdit(u)}
                              className={`grid cursor-pointer grid-cols-[minmax(0,1fr)_auto] items-center gap-2 py-3 transition-colors @3xl:table-row ${
                                isSelected
                                  ? "bg-brand-50/70 dark:bg-brand-500/15"
                                  : "hover:bg-slate-50 dark:hover:bg-slate-800/40"
                              }`}
                            >
                              <td className="min-w-0 px-2 @3xl:max-w-xs @3xl:py-2.5">
                                <div className="flex items-center gap-1 font-semibold text-slate-900 dark:text-white">
                                  <span className="wrap-anywhere @3xl:truncate">
                                    {u.full_name || u.username}
                                  </span>
                                  {isSelf && (
                                    <Badge color="info" size="sm">
                                      Bạn
                                    </Badge>
                                  )}
                                </div>
                                <div
                                  className="mt-0.5 text-xs wrap-anywhere text-slate-500 @3xl:truncate dark:text-slate-400"
                                  title={`${u.username}${u.email ? ` · ${u.email}` : ""}`}
                                >
                                  <span className="font-mono">
                                    {u.username}
                                  </span>
                                  {u.email ? ` · ${u.email}` : ""}
                                </div>
                              </td>
                              <td className="col-span-full min-w-0 px-2 @3xl:py-2.5">
                                <div className="font-medium text-slate-800 dark:text-slate-100">
                                  {u.role_label}
                                </div>
                                <div className="mt-1">
                                  {u.role === "ADMIN" ? (
                                    <span className="text-[11px] font-medium text-indigo-600 dark:text-indigo-400">
                                      Toàn hệ thống
                                    </span>
                                  ) : u.role === "PLANNER" ? (
                                    <span className="text-xs">
                                      {u.owner_id
                                        ? "Nhân viên của " +
                                          (data.users.find(
                                            (o) => o.id === u.owner_id,
                                          )?.username ?? "—")
                                        : "Chờ chọn chủ cửa hàng"}
                                    </span>
                                  ) : u.role === "MANAGER" ? (
                                    <span className="text-xs">
                                      Trang bán hàng · Chủ cửa hàng
                                    </span>
                                  ) : u.stores.length > 0 ? (
                                    <div className="flex flex-wrap gap-1">
                                      {u.stores.slice(0, 2).map((code) => (
                                        <span
                                          key={code}
                                          className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10.5px] text-slate-700 dark:bg-slate-800 dark:text-slate-200"
                                        >
                                          {code}
                                        </span>
                                      ))}
                                      {u.stores.length > 2 && (
                                        <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10.5px] font-medium text-slate-500 dark:bg-slate-800 dark:text-slate-300">
                                          +{u.stores.length - 2}
                                        </span>
                                      )}
                                    </div>
                                  ) : (
                                    <span className="text-[11px] text-rose-500">
                                      Chưa gán
                                    </span>
                                  )}
                                </div>
                              </td>
                              <td className="col-start-2 row-start-1 px-2 text-center whitespace-nowrap @3xl:py-2.5">
                                <Badge
                                  color={u.is_active ? "success" : "error"}
                                  size="sm"
                                >
                                  {u.is_archived
                                    ? "Đã lưu trữ"
                                    : !u.is_active
                                      ? "Đã khóa"
                                      : u.role === "PLANNER" && !u.owner_id
                                        ? "Chưa thể đăng nhập"
                                        : "Hoạt động"}
                                </Badge>
                              </td>
                              <td
                                className="col-span-full px-2 text-start whitespace-nowrap @3xl:py-2.5 @3xl:pe-8 @3xl:text-end"
                                onClick={(e) => e.stopPropagation()}
                              >
                                <div className="inline-flex items-center gap-2 [&>button]:min-h-10 [&>button]:min-w-14 @3xl:[&>button]:min-h-8">
                                  <button
                                    type="button"
                                    onClick={() => selectUserForEdit(u)}
                                    className="rounded-md border border-slate-200 bg-white px-2 py-1 text-[11px] font-medium text-slate-700 transition hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
                                  >
                                    {u.is_archived ? "Khôi phục" : "Sửa"}
                                  </button>
                                  {!isSelf && !u.is_archived && (
                                    <button
                                      type="button"
                                      disabled={isBusy}
                                      onClick={() =>
                                        void handleToggleUserActive(u)
                                      }
                                      className="rounded-md border border-slate-200 bg-white px-2 py-1 text-[11px] font-medium text-amber-700 transition hover:bg-amber-50 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-amber-300 dark:hover:bg-amber-500/10"
                                    >
                                      {u.is_active ? "Khóa" : "Mở khóa"}
                                    </button>
                                  )}
                                  {!isSelf &&
                                    !u.is_archived &&
                                    (confirmArchiveId === u.id ? (
                                      <div className="inline-flex items-center gap-2 [&>button]:min-h-10 [&>button]:min-w-14 @3xl:[&>button]:min-h-8">
                                        <button
                                          type="button"
                                          disabled={isBusy}
                                          onClick={() =>
                                            void handleArchiveUser(u)
                                          }
                                          className="rounded-md bg-rose-600 px-2 py-1 text-[11px] font-semibold text-white transition hover:bg-rose-700 disabled:opacity-50"
                                        >
                                          Xác nhận lưu trữ
                                        </button>
                                        <button
                                          type="button"
                                          onClick={() =>
                                            setConfirmArchiveId(null)
                                          }
                                          className="rounded-md border border-slate-200 px-1.5 py-1 text-[11px] text-slate-500 hover:bg-slate-50 dark:border-slate-700"
                                        >
                                          Hủy
                                        </button>
                                      </div>
                                    ) : (
                                      <button
                                        type="button"
                                        disabled={isBusy}
                                        onClick={() =>
                                          setConfirmArchiveId(u.id)
                                        }
                                        className="rounded-md border border-rose-200 bg-white px-2 py-1 text-[11px] font-medium text-rose-600 transition hover:bg-rose-50 disabled:opacity-50 dark:border-rose-500/30 dark:bg-slate-800 dark:text-rose-400 dark:hover:bg-rose-500/10"
                                      >
                                        Lưu trữ
                                      </button>
                                    ))}
                                </div>
                                {confirmArchiveId === u.id && (
                                  <p
                                    role="status"
                                    className="mt-2 max-w-64 text-xs whitespace-normal text-slate-600 dark:text-slate-300"
                                  >
                                    Tài khoản sẽ bị khóa và đăng xuất. Hệ thống
                                    vẫn giữ hồ sơ và lịch sử.
                                  </p>
                                )}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )
              }
            </SIAPaginatedSection>
          </SIAPanel>
        </Dialog>
      )}

      {paramsForm && tab === "params" && (
        <form onSubmit={(e) => void handleSaveParams(e)} className="space-y-3">
          <SIASectionTabs>
            <SIASection value="inventory" label="inventoryParameters">
              <SIAPanel
                title="1. Thiết lập tồn dự phòng, mức đặt thêm và nhóm hàng"
                subtitle="Thay đổi các ngưỡng dưới đây sẽ tự động tính toán lại tồn dự phòng, mức cần đặt thêm, đề xuất đặt hàng, nhóm hàng và cảnh báo tồn kho."
                action={
                  <Button
                    type="button"
                    variant="outline"
                    size="xs"
                    onClick={() =>
                      setParamsForm({
                        ...paramsForm,
                        ...DEFAULT_INVENTORY_PARAMS,
                      })
                    }
                  >
                    Khôi phục mặc định
                  </Button>
                }
              >
                <div className="space-y-3">
                  <div>
                    <h4 className="mb-2 text-xs font-semibold tracking-wide text-slate-500 uppercase dark:text-slate-400">
                      Tỷ lệ đáp ứng nhu cầu và chu kỳ đặt hàng
                    </h4>
                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                      <div>
                        <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                          Mức phục vụ Nhóm A (%)
                        </label>
                        <input
                          type="number"
                          min={50}
                          max={99.9}
                          step="0.5"
                          value={paramsForm.service_level_a}
                          onChange={(e) =>
                            setParamsForm({
                              ...paramsForm,
                              service_level_a: Number(e.target.value),
                            })
                          }
                          className={`${inputClass} tabular-nums`}
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                          Mức phục vụ Nhóm B (%)
                        </label>
                        <input
                          type="number"
                          min={50}
                          max={99.9}
                          step="0.5"
                          value={paramsForm.service_level_b}
                          onChange={(e) =>
                            setParamsForm({
                              ...paramsForm,
                              service_level_b: Number(e.target.value),
                            })
                          }
                          className={`${inputClass} tabular-nums`}
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                          Mức phục vụ Nhóm C (%)
                        </label>
                        <input
                          type="number"
                          min={50}
                          max={99.9}
                          step="0.5"
                          value={paramsForm.service_level_c}
                          onChange={(e) =>
                            setParamsForm({
                              ...paramsForm,
                              service_level_c: Number(e.target.value),
                            })
                          }
                          className={`${inputClass} tabular-nums`}
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                          Chu kỳ đặt hàng (ngày)
                        </label>
                        <input
                          type="number"
                          min={1}
                          max={90}
                          step="1"
                          value={paramsForm.order_cycle_days}
                          onChange={(e) =>
                            setParamsForm({
                              ...paramsForm,
                              order_cycle_days: Number(e.target.value),
                            })
                          }
                          className={`${inputClass} tabular-nums`}
                        />
                      </div>
                    </div>
                  </div>

                  <div className="border-t border-slate-100 pt-3 dark:border-slate-800">
                    <h4 className="mb-2 text-xs font-semibold tracking-wide text-slate-500 uppercase dark:text-slate-400">
                      Phân nhóm theo doanh thu và mức biến động nhu cầu
                    </h4>
                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                      <div>
                        <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                          Tỷ lệ doanh thu tích lũy — Nhóm A (%)
                        </label>
                        <input
                          type="number"
                          min={10}
                          max={95}
                          step="1"
                          value={paramsForm.abc_a_pct}
                          onChange={(e) =>
                            setParamsForm({
                              ...paramsForm,
                              abc_a_pct: Number(e.target.value),
                            })
                          }
                          className={`${inputClass} tabular-nums`}
                        />
                        <p className="mt-1 text-[11px] text-slate-400">
                          Mặc định 80% doanh thu tích lũy
                        </p>
                      </div>
                      <div>
                        <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                          Tỷ lệ doanh thu tích lũy — Nhóm B (%)
                        </label>
                        <input
                          type="number"
                          min={20}
                          max={99.5}
                          step="0.5"
                          value={paramsForm.abc_b_pct}
                          onChange={(e) =>
                            setParamsForm({
                              ...paramsForm,
                              abc_b_pct: Number(e.target.value),
                            })
                          }
                          className={`${inputClass} tabular-nums`}
                        />
                        <p className="mt-1 text-[11px] text-slate-400">
                          Phần còn lại (&gt; {paramsForm.abc_b_pct}%) là Nhóm C
                        </p>
                      </div>
                      <div>
                        <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                          Độ biến động nhu cầu — Nhóm X
                        </label>
                        <input
                          type="number"
                          min={0.05}
                          max={4.5}
                          step="0.05"
                          value={paramsForm.xyz_x_cv}
                          onChange={(e) =>
                            setParamsForm({
                              ...paramsForm,
                              xyz_x_cv: Number(e.target.value),
                            })
                          }
                          className={`${inputClass} tabular-nums`}
                        />
                        <p className="mt-1 text-[11px] text-slate-400">
                          Nhu cầu ổn định khi hệ số không quá{" "}
                          {paramsForm.xyz_x_cv}
                        </p>
                      </div>
                      <div>
                        <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                          Độ biến động nhu cầu — Nhóm Y
                        </label>
                        <input
                          type="number"
                          min={0.1}
                          max={5}
                          step="0.05"
                          value={paramsForm.xyz_y_cv}
                          onChange={(e) =>
                            setParamsForm({
                              ...paramsForm,
                              xyz_y_cv: Number(e.target.value),
                            })
                          }
                          className={`${inputClass} tabular-nums`}
                        />
                        <p className="mt-1 text-[11px] text-slate-400">
                          Biến động cao (&gt; {paramsForm.xyz_y_cv}) là Nhóm Z
                        </p>
                      </div>
                    </div>
                  </div>

                  <div className="border-t border-slate-100 pt-3 dark:border-slate-800">
                    <h4 className="mb-2 text-xs font-semibold tracking-wide text-slate-500 uppercase dark:text-slate-400">
                      Cảnh báo Tồn kho chậm & Phát hiện Bất thường
                    </h4>
                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                      <div>
                        <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                          Số ngày không bán được hàng
                        </label>
                        <input
                          type="number"
                          min={7}
                          max={730}
                          step="1"
                          value={paramsForm.dead_stock_days}
                          onChange={(e) =>
                            setParamsForm({
                              ...paramsForm,
                              dead_stock_days: Number(e.target.value),
                            })
                          }
                          className={`${inputClass} tabular-nums`}
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                          Số ngày đủ bán để xếp vào nhóm bán chậm
                        </label>
                        <input
                          type="number"
                          min={7}
                          max={730}
                          step="1"
                          value={paramsForm.slow_moving_doh}
                          onChange={(e) =>
                            setParamsForm({
                              ...paramsForm,
                              slow_moving_doh: Number(e.target.value),
                            })
                          }
                          className={`${inputClass} tabular-nums`}
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                          Giá trị lệch Bất thường tối thiểu (VNĐ)
                        </label>
                        <input
                          type="number"
                          min={0}
                          max={1000000000}
                          step="50000"
                          value={paramsForm.anomaly_min_amount}
                          onChange={(e) =>
                            setParamsForm({
                              ...paramsForm,
                              anomaly_min_amount: Number(e.target.value),
                            })
                          }
                          className={`${inputClass} tabular-nums`}
                        />
                        <p className="mt-1 text-[11px] font-medium text-slate-500 tabular-nums dark:text-slate-400">
                          Hiển thị: {formatVnd(paramsForm.anomaly_min_amount)}
                        </p>
                      </div>
                    </div>
                  </div>
                </div>
              </SIAPanel>
            </SIASection>
            <SIASection value="email" label="emailSettings">
              <SIAPanel
                title="2. Máy chủ gửi mã xác nhận qua email"
                subtitle="Dùng để gửi mã xác nhận quên mật khẩu và xác nhận đổi email. Mật khẩu ứng dụng được bảo vệ và không hiển thị lại sau khi lưu."
                action={
                  <Badge
                    color={paramsForm.smtp_configured ? "success" : "warning"}
                    size="sm"
                  >
                    {paramsForm.smtp_configured
                      ? "Đã thiết lập máy chủ gửi thư"
                      : "Chưa thiết lập máy chủ gửi thư"}
                  </Badge>
                }
              >
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                      Địa chỉ máy chủ gửi thư
                    </label>
                    <input
                      type="text"
                      value={paramsForm.smtp_host || "smtp.gmail.com"}
                      onChange={(e) =>
                        setParamsForm({
                          ...paramsForm,
                          smtp_host: e.target.value,
                        })
                      }
                      placeholder="smtp.gmail.com"
                      className={inputClass}
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                      Cổng gửi thư
                    </label>
                    <input
                      type="number"
                      min={1}
                      max={65535}
                      value={paramsForm.smtp_port || 587}
                      onChange={(e) =>
                        setParamsForm({
                          ...paramsForm,
                          smtp_port: Number(e.target.value),
                        })
                      }
                      className={`${inputClass} tabular-nums`}
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                      Địa chỉ gửi mã xác nhận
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
                      placeholder="Ví dụ: ten.ban@gmail.com"
                      className={inputClass}
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="admin-smtp-pwd"
                      className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200"
                    >
                      Mật khẩu ứng dụng
                    </label>
                    <div className="relative">
                      <input
                        id="admin-smtp-pwd"
                        type={showSmtpPwd ? "text" : "password"}
                        autoComplete="new-password"
                        value={paramsForm.smtp_password || ""}
                        onChange={(e) =>
                          setParamsForm({
                            ...paramsForm,
                            smtp_password: e.target.value,
                          })
                        }
                        placeholder={
                          paramsForm.smtp_has_password
                            ? "Đã lưu — để trống nếu giữ nguyên"
                            : "Nhập mật khẩu ứng dụng 16 ký tự"
                        }
                        className={`${inputClass} pe-10 font-mono`}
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
                </div>

                <div className="mt-4 flex flex-col gap-3 border-t border-slate-100 pt-4 sm:flex-row sm:items-end sm:justify-between dark:border-slate-800">
                  <div className="flex flex-1 flex-col gap-2 sm:max-w-md sm:flex-row sm:items-end">
                    <div className="flex-1">
                      <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                        Địa chỉ nhận thư kiểm tra
                      </label>
                      <input
                        type="email"
                        value={testEmailTo}
                        onChange={(e) => setTestEmailTo(e.target.value)}
                        placeholder="Ví dụ: admin@gmail.com"
                        className={inputClass}
                      />
                    </div>
                    <Button
                      type="button"
                      variant="outline"
                      disabled={testingSmtp}
                      onClick={() => void handleTestSmtp()}
                      className="h-10 shrink-0"
                    >
                      {testingSmtp ? "Đang gửi..." : "Gửi email kiểm tra"}
                    </Button>
                  </div>
                </div>
              </SIAPanel>
            </SIASection>
          </SIASectionTabs>
          <div className="flex justify-end pe-14">
            <Button
              type="submit"
              disabled={savingParams}
              className="h-auto min-h-10 max-w-full whitespace-normal sm:min-w-[260px]"
            >
              {savingParams
                ? "Đang lưu & tính toán lại..."
                : "Lưu Tham số & Cấu hình Email"}
            </Button>
          </div>
        </form>
      )}

      {data && tab === "logs" && (
        <div className="space-y-4">
          <SIASectionTabs>
            <SIASection value="activity" label="systemLogs">
              <SIAPanel
                title="Nhật ký Hoạt động Hệ thống"
                action={
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      const rows = [
                        [
                          "Thời điểm",
                          "Tài khoản",
                          "Hành động",
                          "Đối tượng",
                          "Chi tiết",
                        ],
                        ...filteredActivityLogs.map((x) => [
                          x.created_at,
                          x.actor,
                          x.action_type,
                          x.target_summary,
                          x.detail,
                        ]),
                      ];
                      void import("write-excel-file")
                        .then(({ default: writeXlsxFile }) =>
                          writeXlsxFile(
                            rows.map((row, index) =>
                              row.map((v) => ({
                                value: String(v ?? ""),
                                type: String,
                                wrap: true,
                                ...(index === 0
                                  ? {
                                      fontWeight: "bold" as const,
                                      backgroundColor: "#DDEFEF",
                                    }
                                  : {}),
                              })),
                            ),
                            {
                              columns: [24, 24, 26, 38, 68].map((width) => ({
                                width,
                              })),
                              stickyRowsCount: 1,
                              sheet: "Nhật ký",
                              fileName: "MartVi_Insight_Nhat_ky.xlsx",
                            },
                          ),
                        )
                        .catch(() =>
                          window.alert(
                            "Không tạo được tệp Excel. Vui lòng thử lại.",
                          ),
                        );
                    }}
                  >
                    Xuất {filteredActivityLogs.length} dòng Excel
                  </Button>
                }
                subtitle="Theo dõi đăng nhập, phê duyệt đặt hàng, phân quyền tài khoản và thay đổi cấu hình"
              >
                <SIAPaginatedSection
                  rows={filteredActivityLogs}
                  hideSinglePage
                  searchThreshold={0}
                  searchPlaceholder="Tìm theo người thực hiện, đối tượng, nội dung chi tiết…"
                  toolbarExtra={
                    <>
                      <SIASelect
                        value={logActionFilter}
                        aria-label="Lọc loại hành động"
                        onChange={(e) => setLogActionFilter(e.target.value)}
                        className="h-8 rounded-lg border border-slate-200 bg-white px-2.5 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
                      >
                        <option value="ALL">Tất cả hành động</option>
                        {activityActionOptions.map((act) => (
                          <option key={act} value={act}>
                            {formatActivityActionLabel(act)}
                          </option>
                        ))}
                      </SIASelect>
                      <SIASelect
                        value={logActorFilter}
                        aria-label="Lọc người thực hiện"
                        onChange={(e) => setLogActorFilter(e.target.value)}
                        className="h-8 rounded-lg border border-slate-200 bg-white px-2.5 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
                      >
                        <option value="ALL">Tất cả tài khoản</option>
                        {activityActorOptions.map((actor) => (
                          <option key={actor} value={actor}>
                            {actor}
                          </option>
                        ))}
                      </SIASelect>
                    </>
                  }
                >
                  {(pageActLogs) =>
                    pageActLogs.length === 0 ? (
                      <div className="rounded-xl border border-dashed border-slate-200 py-8 text-center text-xs text-slate-400 dark:border-slate-800">
                        Không có bản ghi nhật ký hoạt động nào khớp bộ lọc hiện
                        tại.
                      </div>
                    ) : (
                      <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
                        <table className="w-full min-w-[680px] text-xs">
                          <thead>
                            <tr className="border-b border-slate-200 bg-slate-50/70 text-slate-600 dark:border-slate-800 dark:bg-slate-900/50 dark:text-slate-300">
                              <th className="px-3 py-2.5 text-start">
                                Thời gian
                              </th>
                              <th className="px-3 py-2.5 text-start">
                                Người thực hiện
                              </th>
                              <th className="px-3 py-2.5 text-start">
                                Loại hành động
                              </th>
                              <th className="px-3 py-2.5 text-start">
                                Đối tượng
                              </th>
                              <th className="px-3 py-2.5 text-start">
                                Chi tiết
                              </th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                            {pageActLogs.map((lg) => (
                              <tr
                                key={lg.id}
                                className="hover:bg-slate-50/70 dark:hover:bg-slate-800/30"
                              >
                                <td className="px-3 py-2.5 whitespace-nowrap tabular-nums">
                                  {lg.created_at}
                                </td>
                                <td className="px-3 py-2.5 font-mono font-semibold whitespace-nowrap">
                                  {lg.actor}
                                </td>
                                <td className="px-3 py-2.5 whitespace-nowrap">
                                  <Badge color="info" size="sm">
                                    {formatActivityActionLabel(lg.action_type)}
                                  </Badge>
                                </td>
                                <td className="px-3 py-2.5">
                                  {lg.target_summary}
                                </td>
                                <td className="px-3 py-2.5 text-slate-600 dark:text-slate-300">
                                  {businessText(lg.detail)}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )
                  }
                </SIAPaginatedSection>
              </SIAPanel>
            </SIASection>
            <SIASection value="ai" label="aiLogs">
              <SIAPanel
                title="Nhật ký câu hỏi và trả lời"
                subtitle="Xem câu hỏi, cách lấy số liệu và đánh giá của người dùng"
              >
                <SIAPaginatedSection
                  rows={filteredChatLogs}
                  hideSinglePage
                  searchThreshold={0}
                  searchPlaceholder="Tìm theo người hỏi, câu hỏi hoặc lệnh tra cứu…"
                  toolbarExtra={
                    <>
                      <SIASelect
                        value={chatStatusFilter}
                        aria-label="Lọc trạng thái tra cứu"
                        onChange={(e) =>
                          setChatStatusFilter(
                            e.target.value as "ALL" | "OK" | "BLOCKED",
                          )
                        }
                        className="h-8 rounded-lg border border-slate-200 bg-white px-2.5 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
                      >
                        <option value="ALL">Tất cả trạng thái</option>
                        <option value="OK">Hợp lệ</option>
                        <option value="BLOCKED">Đã chặn an toàn</option>
                      </SIASelect>
                      <SIASelect
                        value={chatRatingFilter}
                        aria-label="Lọc đánh giá phản hồi"
                        onChange={(e) =>
                          setChatRatingFilter(
                            e.target.value as "ALL" | "UP" | "DOWN" | "NONE",
                          )
                        }
                        className="h-8 rounded-lg border border-slate-200 bg-white px-2.5 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
                      >
                        <option value="ALL">Tất cả đánh giá</option>
                        <option value="UP">Hữu ích</option>
                        <option value="DOWN">Chưa chuẩn</option>
                        <option value="NONE">Chưa đánh giá</option>
                      </SIASelect>
                    </>
                  }
                >
                  {(pageChatLogs) =>
                    pageChatLogs.length === 0 ? (
                      <div className="rounded-xl border border-dashed border-slate-200 py-8 text-center text-xs text-slate-400 dark:border-slate-800">
                        Không có bản ghi câu hỏi trợ lý tra cứu nào khớp bộ lọc
                        hiện tại.
                      </div>
                    ) : (
                      <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
                        <table className="w-full min-w-[720px] text-xs">
                          <thead>
                            <tr className="border-b border-slate-200 bg-slate-50/70 text-slate-600 dark:border-slate-800 dark:bg-slate-900/50 dark:text-slate-300">
                              <th className="px-3 py-2.5 text-start">
                                Thời gian
                              </th>
                              <th className="px-3 py-2.5 text-start">
                                Người hỏi
                              </th>
                              <th className="px-3 py-2.5 text-start">
                                Câu hỏi
                              </th>
                              <th className="px-3 py-2.5 text-center">
                                Trạng thái
                              </th>
                              <th className="px-3 py-2.5 text-center">
                                Đánh giá
                              </th>
                              <th className="px-3 py-2.5 text-end">
                                Lệnh tra cứu
                              </th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                            {pageChatLogs.map((cl) => {
                              const hasSql = Boolean(cl.generated_sql?.trim());
                              const isOpen = expandedSqlId === cl.id;
                              return (
                                <Fragment key={cl.id}>
                                  <tr className="hover:bg-slate-50/70 dark:hover:bg-slate-800/30">
                                    <td className="px-3 py-2.5 whitespace-nowrap tabular-nums">
                                      {cl.created_at}
                                    </td>
                                    <td className="px-3 py-2.5 font-mono font-semibold whitespace-nowrap">
                                      {cl.username}
                                    </td>
                                    <td className="px-3 py-2.5">
                                      {cl.question}
                                    </td>
                                    <td className="px-3 py-2.5 text-center whitespace-nowrap">
                                      <Badge
                                        color={
                                          cl.was_blocked ? "error" : "success"
                                        }
                                        size="sm"
                                      >
                                        {cl.was_blocked
                                          ? "Đã chặn an toàn"
                                          : `${cl.row_count} dòng`}
                                      </Badge>
                                    </td>
                                    <td className="px-3 py-2.5 text-center whitespace-nowrap">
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
                                    <td className="px-3 py-2.5 text-end whitespace-nowrap">
                                      {hasSql ? (
                                        <button
                                          type="button"
                                          onClick={() =>
                                            setExpandedSqlId(
                                              isOpen ? null : cl.id,
                                            )
                                          }
                                          className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-brand-600 transition hover:bg-brand-50 dark:border-slate-700 dark:bg-slate-800 dark:text-brand-400 dark:hover:bg-brand-500/15"
                                        >
                                          {isOpen ? "Ẩn lệnh" : "Xem lệnh"}
                                        </button>
                                      ) : (
                                        <span className="text-[11px] text-slate-400">
                                          Không có lệnh
                                        </span>
                                      )}
                                    </td>
                                  </tr>
                                  {isOpen && hasSql && (
                                    <tr className="bg-slate-50/80 dark:bg-slate-900/60">
                                      <td colSpan={6} className="px-4 py-3">
                                        <div className="mb-2 flex items-center justify-between gap-2">
                                          <span className="text-[11px] font-semibold tracking-wide text-slate-500 uppercase dark:text-slate-400">
                                            Lệnh chỉ đọc dữ liệu trong phạm vi
                                            được phép
                                          </span>
                                          <button
                                            type="button"
                                            onClick={() =>
                                              void handleCopySql(
                                                cl.id,
                                                cl.generated_sql,
                                              )
                                            }
                                            className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 transition hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
                                          >
                                            {copiedSqlId === cl.id
                                              ? "Đã sao chép"
                                              : "Sao chép lệnh"}
                                          </button>
                                        </div>
                                        <pre className="max-h-52 overflow-y-auto rounded-lg bg-slate-900 p-3 font-mono text-[11.5px] leading-relaxed break-words whitespace-pre-wrap text-emerald-300">
                                          {cl.generated_sql}
                                        </pre>
                                      </td>
                                    </tr>
                                  )}
                                </Fragment>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                    )
                  }
                </SIAPaginatedSection>
              </SIAPanel>
            </SIASection>
          </SIASectionTabs>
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
  const excelPath = "Tệp Excel mặc định của hệ thống";
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const loadLogs = useCallback(() => {
    apiGet<{ sync_logs: SyncLogRow[]; excel_file_path?: string }>(
      "/api/analytics/data-sync/",
    )
      .then((res) => {
        setLogs(res.sync_logs);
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
      if (!/\.xlsx$/i.test(file.name))
        throw new Error("Vui lòng chọn tệp Excel (.xlsx).");
      fd.append("file", file);
      fd.append("preview", "1");
      const { summary } = await apiUpload<{
        summary: {
          created: number;
          updated: number;
          records_rejected: number;
          notes: string[];
          examples: string[];
        };
      }>("/api/analytics/data-sync/", session.csrf_token, fd);
      if (summary.records_rejected || (!summary.created && !summary.updated))
        throw new Error(
          summary.notes.slice(0, 3).join(" ") ||
            "Không có dòng dữ liệu hợp lệ.",
        );
      if (
        !window.confirm(
          [
            "Thêm " +
              summary.created +
              " dòng và cập nhật " +
              summary.updated +
              " dòng.",
            ...summary.examples,
            "Bạn muốn nạp dữ liệu này?",
          ].join("\n"),
        )
      )
        return;
      fd.delete("preview");
      const res = await apiUpload<{ summary: Record<string, unknown> }>(
        "/api/analytics/data-sync/",
        session.csrf_token,
        fd,
      );
      const s = res.summary;
      setMsg(
        `Nạp tệp Excel hoàn tất: ${Number(s.sales_rows || 0)} dòng bán hàng, ${Number(s.inventory_rows || 0)} dòng tồn kho (${Number(s.records_rejected || 0)} lỗi).`,
      );
      refreshWorkspace();
      loadLogs();
    } catch (eObj: unknown) {
      setErr(eObj instanceof Error ? eObj.message : "Tải tệp Excel thất bại.");
    } finally {
      setBusy(false);
      e.target.value = "";
    }
  };

  return (
    <>
      <PageMeta
        title="Dữ liệu & Tích hợp Hệ thống | MartVi Insight"
        description="Nhập dữ liệu, theo dõi kho dữ liệu và kết nối hệ thống bán hàng"
      />
      <SIAPageHeader
        title="Quản lý Dữ liệu & Tích hợp Hệ thống"
        subtitle="Nhập dữ liệu từ tệp Excel (.xlsx), kiểm tra kết quả và kết nối với hệ thống bán hàng và kho."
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
                Nạp Excel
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
                Kết nối bán hàng và kho
              </button>
            </div>
            {activeTab === "data" ? (
              <>
                <ExcelExportLink
                  href="/api/sia/admin/?template=sales_xlsx"
                  label="Mẫu Excel Bán hàng"
                />
                <ExcelExportLink
                  href="/api/sia/admin/?template=inventory_xlsx"
                  label="Mẫu Excel Tồn kho"
                />
                <Button
                  type="button"
                  size="sm"
                  disabled={busy}
                  onClick={() =>
                    void runDataAction(
                      "/api/sia/admin/",
                      { action: "seed_sialite", days: 400 },
                      "Đã khởi tạo mới toàn bộ bộ dữ liệu mẫu 400 ngày (5 cửa hàng × 20 mặt hàng).",
                    )
                  }
                >
                  Tạo dữ liệu mẫu 400 ngày
                </Button>
              </>
            ) : null}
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
        <div className="space-y-4">
          {/* Hợp đồng tích hợp 3 phân hệ theo Đặc tả thống nhất v0.74 */}
          <SIASectionTabs>
            <SIASection value="contract" label="integrationContract">
              <SIAPanel
                title="Cách ba hệ thống trao đổi dữ liệu"
                subtitle="Đối chiếu ranh giới dữ liệu giữa Bán hàng tại quầy, Quản lý Kho và Web Phân tích (MartVi Insight) — Phân tích chỉ đọc, không ghi ngược sổ tồn."
              >
                <div className="grid grid-cols-1 gap-4 @3xl:grid-cols-3">
                  <div className="rounded-xl border border-teal-200/80 bg-teal-50/50 p-3.5 dark:border-teal-500/30 dark:bg-teal-500/10">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-teal-900 dark:text-teal-200">
                        1. Bán hàng tại quầy
                      </span>
                      <Badge color="success" size="sm">
                        Đang đồng bộ
                      </Badge>
                    </div>
                    <p className="mt-1.5 text-[11px] leading-relaxed text-slate-600 dark:text-slate-300">
                      Tiền mặt &amp; chuyển khoản đã kiểm tra, chống ghi lặp
                      theo <code className="font-mono">event_id</code>, tách
                      riêng bán hoàn tất và hồ sơ trả hàng / hoàn tiền.
                    </p>
                    <div className="mt-2 font-mono text-[10px] text-teal-800 dark:text-teal-300">
                      GET /api/integration/v074/completed-sales
                    </div>
                  </div>

                  <div className="rounded-xl border border-indigo-200/80 bg-indigo-50/50 p-3.5 dark:border-indigo-500/30 dark:bg-indigo-500/10">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-indigo-900 dark:text-indigo-200">
                        2. Quản lý Kho Trung Tâm
                      </span>
                      <Badge color="info" size="sm">
                        Đang kết nối
                      </Badge>
                    </div>
                    <p className="mt-1.5 text-[11px] leading-relaxed text-slate-600 dark:text-slate-300">
                      Cho phép xem tồn kho, sổ kho, dự báo, cảnh báo hạn sử dụng
                      và phiếu điều chuyển.
                    </p>
                    <div className="mt-2 font-mono text-[10px] text-indigo-800 dark:text-indigo-300">
                      GET /api/inventory/analytics-read/*
                    </div>
                  </div>

                  <div className="rounded-xl border border-slate-200/90 bg-slate-50/70 p-3.5 dark:border-slate-700/80 dark:bg-slate-800/50">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-slate-900 dark:text-white">
                        3. Phân tích nội bộ (MartVi Insight)
                      </span>
                      <Badge color="success" size="sm">
                        Nhận sự kiện
                      </Badge>
                    </div>
                    <p className="mt-1.5 text-[11px] leading-relaxed text-slate-600 dark:text-slate-300">
                      Tổng hợp chỉ số bán hàng – tồn kho, phân nhóm hàng, cảnh
                      báo vận hành và trợ lý tra cứu theo đúng phạm vi cửa hàng.
                    </p>
                    <div className="mt-2 font-mono text-[10px] text-slate-600 dark:text-slate-300">
                      POST /api/admin/sync-store-event/
                    </div>
                  </div>
                </div>
              </SIAPanel>

              <div className="sia-metrics @3xl:grid-cols-4">
                <SIAKpiCard
                  label="Dịch vụ xử lý phân tích"
                  value="Trực tuyến"
                  badge={
                    <Badge color="success" size="sm">
                      Hoạt động ổn định
                    </Badge>
                  }
                  subtext="Xử lý dữ liệu bán hàng và tồn kho"
                />
                <SIAKpiCard
                  label="Kho dữ liệu phân tích"
                  value="Dữ liệu bán hàng và tồn kho"
                />
                <SIAKpiCard
                  label="Bảng dữ liệu dùng để tra cứu"
                  value={`${beInfo?.sql_views.length || 5} bảng chỉ đọc`}
                  subtext="Chỉ cho phép xem dữ liệu thuộc phạm vi được cấp"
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
                  subtext="Đồng bộ định kỳ hoặc ngay khi dữ liệu thay đổi"
                />
              </div>
            </SIASection>
            <SIASection value="datamart" label="dataMart">
              <SIAPanel
                className="col-span-12 @5xl:col-span-6"
                title="Thống kê Kho Dữ liệu Phân tích"
                subtitle="Số lượng bản ghi thực tế theo từng bảng danh mục và bảng sự kiện"
              >
                <SIAPaginatedSection rows={beInfo?.tables || []}>
                  {(pageTables) => (
                    <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
                      <table>
                        <thead>
                          <tr>
                            <th className="text-start">
                              Tên bảng trong hệ thống
                            </th>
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
                              <td>{businessText(tb.label)}</td>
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
                    Các bảng dữ liệu chỉ đọc phục vụ báo cáo và tra cứu tự
                    nhiên:
                  </span>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {(beInfo?.sql_views || []).map((v) => (
                      <span
                        key={v}
                        className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 font-mono text-[11px] font-semibold text-brand-600 dark:border-slate-700 dark:bg-slate-800 dark:text-brand-400"
                      >
                        {businessText(v)}
                      </span>
                    ))}
                  </div>
                </div>
              </SIAPanel>
            </SIASection>
            <SIASection value="connections" label="databaseConnections">
              <SIAPanel
                className="col-span-12 @5xl:col-span-6"
                title="Cấu hình Kết nối Hệ thống Bán hàng & Kho"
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
                        "Đã kiểm tra truyền nhận thành công bản ghi Bán hàng & Tồn kho qua kết nối tức thời!",
                      )
                    }
                  >
                    Kiểm tra kết nối tức thời
                  </Button>
                }
              >
                <div className="space-y-3 text-xs">
                  <div className="rounded-lg border border-slate-200/80 bg-slate-50/70 p-3 dark:border-slate-800 dark:bg-slate-900/60">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-slate-700 dark:text-slate-200">
                        1. Địa chỉ nhận cập nhật tức thời:
                      </span>
                      <code className="rounded bg-white px-2 py-0.5 font-mono text-[11px] text-brand-600 dark:bg-slate-800 dark:text-brand-400">
                        {beInfo?.integration.webhook_url &&
                        !beInfo.integration.webhook_url.includes("127.0.0.1")
                          ? beInfo.integration.webhook_url
                          : `${window.location.origin}/api/integrations/webhook/`}
                      </code>
                    </div>
                    <p className="mt-1.5 text-slate-500 dark:text-slate-400">
                      Xác thực được quản lý trên máy chủ.
                    </p>
                  </div>

                  <div className="rounded-lg border border-slate-200/80 bg-slate-50/70 p-3 dark:border-slate-800 dark:bg-slate-900/60">
                    <span className="block font-semibold text-slate-700 dark:text-slate-200">
                      2. Nguồn dữ liệu bán hàng và kho:
                    </span>
                    <p className="mt-1 text-slate-500 dark:text-slate-400">
                      Phân hệ Bán hàng:{" "}
                      <strong className="font-mono text-slate-800 dark:text-slate-200">
                        {businessText(beInfo?.integration.sales_api_url)}
                      </strong>
                    </p>
                    <p className="mt-0.5 text-slate-500 dark:text-slate-400">
                      Phân hệ Quản lý Kho:{" "}
                      <strong className="font-mono text-slate-800 dark:text-slate-200">
                        {businessText(beInfo?.integration.inventory_api_url)}
                      </strong>
                    </p>
                  </div>

                  <details>
                    <summary className="cursor-pointer font-semibold">
                      Xem mẫu dữ liệu cho kỹ thuật viên (JSON)
                    </summary>
                    <pre className="max-h-48 overflow-auto rounded-xl border border-slate-800 bg-slate-950 p-3 font-mono text-[11px] text-emerald-300">
                      {JSON.stringify(
                        beInfo?.integration.sample_payload || {},
                        null,
                        2,
                      )}
                    </pre>
                  </details>
                </div>
              </SIAPanel>
            </SIASection>
          </SIASectionTabs>
        </div>
      ) : (
        <>
          {/* Excel Two-Way Sync Box */}
          <SIASectionTabs>
            <SIASection value="excel" label="excelSync">
              <div className="mb-6 rounded-xl border border-indigo-200/90 bg-indigo-50/40 p-5 sm:p-6 dark:border-indigo-500/25 dark:bg-indigo-500/8">
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div className="min-w-0 flex-1">
                    <h3 className="text-[15px] font-semibold text-slate-900 dark:text-white">
                      Đồng bộ Tệp Excel Số lượng Hàng hóa & Sổ Tồn kho Vận hành
                    </h3>
                    <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">
                      Đường dẫn tệp Excel chuẩn:{" "}
                      <strong className="font-mono text-[11.5px] break-all">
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
                          "Đã đọc và nạp thành công dữ liệu từ tệp Excel chuẩn.",
                        )
                      }
                    >
                      Đọc từ tệp Excel dự án
                    </Button>
                    <label className="inline-flex h-9 cursor-pointer items-center rounded-lg border border-slate-200 bg-white px-3.5 text-xs font-semibold text-slate-700 shadow-[0_1px_2px_rgba(15,23,42,0.04)] transition hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100">
                      Tải lên tệp Excel .xlsx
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
                          "Đã đối soát hóa đơn, trả hàng và tồn kho.",
                        )
                      }
                    >
                      Đồng bộ bán hàng và kho
                    </Button>
                  </div>
                </div>
              </div>
            </SIASection>
            <SIASection value="history" label="importHistory">
              <SIAPanel
                title="Lịch sử Các lần Nạp & Kiểm định Dữ liệu"
                subtitle="Thống kê số dòng cập nhật thành công và số dòng bị từ chối do sai định dạng"
              >
                <SIAPaginatedSection rows={logs}>
                  {(pageSyncLogs) => (
                    <div className="overflow-x-auto">
                      <table className="w-full text-xs">
                        <thead>
                          <tr className="border-b border-slate-200 text-slate-600 dark:border-slate-800">
                            <th className="px-3 py-2.5 text-start">
                              Thời gian
                            </th>
                            <th className="px-3 py-2.5 text-start">
                              Nguồn nạp
                            </th>
                            <th className="px-3 py-2.5 text-start">
                              Người nạp
                            </th>
                            <th className="px-3 py-2.5 text-end">
                              Thành công / Lỗi
                            </th>
                            <th className="px-3 py-2.5 text-center">
                              Trạng thái
                            </th>
                            <th className="px-3 py-2.5 text-start">
                              Chi tiết kiểm tra
                            </th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                          {pageSyncLogs.map((lg) => (
                            <tr key={lg.id}>
                              <td className="px-3 py-2.5 whitespace-nowrap tabular-nums">
                                {new Date(lg.started_at).toLocaleString(
                                  "vi-VN",
                                  {
                                    timeZone: "Asia/Ho_Chi_Minh",
                                    hour: "2-digit",
                                    minute: "2-digit",
                                    day: "2-digit",
                                    month: "2-digit",
                                    year: "numeric",
                                    hour12: false,
                                  },
                                )}
                              </td>
                              <td className="px-3 py-2.5 font-semibold">
                                {formatSyncSourceLabel(lg.source_name)}
                                {lg.can_undo && (
                                  <Button
                                    type="button"
                                    size="xs"
                                    variant="outline"
                                    disabled={busy}
                                    onClick={() => {
                                      if (
                                        window.confirm(
                                          "Hoàn tác " +
                                            lg.records_upserted +
                                            " dòng của lần nạp này? Dữ liệu sẽ trở về trước khi nạp.",
                                        )
                                      )
                                        void runDataAction(
                                          "/api/analytics/data-sync/",
                                          {
                                            mode: "undo_import",
                                            log_id: lg.id,
                                          },
                                          "Đã hoàn tác lần nạp dữ liệu.",
                                        );
                                    }}
                                  >
                                    Hoàn tác
                                  </Button>
                                )}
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
                                    lg.records_rejected === 0
                                      ? "success"
                                      : "warning"
                                  }
                                  size="sm"
                                >
                                  {lg.status === "REVERTED"
                                    ? "Đã hoàn tác"
                                    : formatSyncStatusLabel(lg.status)}
                                </Badge>
                              </td>
                              <td className="px-3 py-2.5">
                                {businessText((lg.notes || []).join(". "))}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </SIAPaginatedSection>
              </SIAPanel>
            </SIASection>
          </SIASectionTabs>
        </>
      )}
    </>
  );
}

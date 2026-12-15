import { businessText } from "@/services/business-text";
import { PageMeta } from "@/components/shared/page-meta";
import {
  ExcelExportLink,
  SIAPageHeader,
  SIAPaginatedSection,
  SIAPanel,
  SIASelect,
  SIASkeletonDashboard,
} from "@/components/shared/sia-ui";
import SmartBIFilterBar from "@/components/shared/smartbi-filter-bar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tabs, TabsList, TabsContent, TabsTrigger } from "@/components/ui/tabs";
import { useTranslations } from "@/i18n";
import { ReportSheet, type ReportSheets } from "./report-sheets";
import { useSmartBI } from "@/contexts";
import {
  apiDelete,
  apiGet,
  apiPost,
  apiUpload,
  buildExportFilename,
  buildQueryString,
  formatFullDate,
  formatNum,
  formatPct,
  formatViEnum,
  formatVnd,
  type AIInsightsPayload,
  type AssistantResponse,
  type ReportPayload,
  type SavedChartItem,
  type SyncLogRow,
} from "@/services/smartbi-api";
import { useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import { Navigate } from "react-router";
import { SmartBIDynamicChart } from "./chart-widgets";

const SUGGESTED_QUESTIONS = [
  "Tổng quan doanh thu và lợi nhuận gộp kỳ này theo ngày",
  "Cơ cấu doanh thu theo danh mục bằng biểu đồ tròn",
  "So sánh doanh thu và lợi nhuận giữa các cửa hàng biểu đồ cột",
  "Phân tích ma trận tồn kho, GMROI và các mặt hàng bán chậm tồn cao",
  "Dự báo doanh thu 30 ngày tới",
  "Có điểm bất thường nào đáng chú ý không?",
  "Phân cụm sản phẩm K-Means theo hiệu quả bán – tồn",
  "Vì sao doanh thu biến động so với kỳ trước theo biểu đồ thác nước?",
];

function formatRunMetrics(metrics: Record<string, number | null>): string {
  const parts: string[] = [];
  if (metrics.wape_pct !== undefined && metrics.wape_pct !== null) {
    parts.push(`WAPE: ${formatPct(metrics.wape_pct)}`);
  }
  if (metrics.rmse !== undefined && metrics.rmse !== null) {
    parts.push(`RMSE: ${formatVnd(metrics.rmse, true)}`);
  }
  if (metrics.mae !== undefined && metrics.mae !== null) {
    parts.push(`MAE: ${formatVnd(metrics.mae, true)}`);
  }
  if (metrics.silhouette !== undefined && metrics.silhouette !== null) {
    parts.push(`Silhouette: ${formatNum(metrics.silhouette, 4)}`);
  }
  if (metrics.davies_bouldin !== undefined && metrics.davies_bouldin !== null) {
    parts.push(`Davies–Bouldin: ${formatNum(metrics.davies_bouldin, 4)}`);
  }
  return parts.join(" · ") || "Đã lưu kết quả";
}

export function AIAssistantPage() {
  const { session, filters, workspace, quickQuestion, setQuickQuestion } =
    useSmartBI();
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<AssistantResponse | null>(null);
  const [savedCharts, setSavedCharts] = useState<SavedChartItem[]>([]);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    apiGet<{ results: SavedChartItem[] }>(
      "/api/analytics/saved-charts/",
      controller.signal,
    )
      .then((res) => {
        if (!controller.signal.aborted) setSavedCharts(res.results);
      })
      .catch(() => {});
    return () => controller.abort();
  }, []);

  const runAsk = async (prompt: string) => {
    const cleaned = prompt.trim();
    if (!cleaned || !session?.csrf_token) return;
    setBusy(true);
    setNotice("");
    try {
      const res = await apiPost<AssistantResponse>(
        "/api/analytics/assistant/",
        session.csrf_token,
        { question: cleaned, filters },
      );
      setResult(res);
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (quickQuestion) {
      const q = quickQuestion;
      setQuickQuestion("");
      setQuestion(q);
      void runAsk(q);
    }
  }, [quickQuestion]);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void runAsk(question);
  };

  const handleSaveChart = async () => {
    if (!result?.chart_spec || !session?.csrf_token) return;
    const saved = await apiPost<SavedChartItem>(
      "/api/analytics/saved-charts/",
      session.csrf_token,
      {
        title: result.chart_spec.title,
        question,
        chart_spec: result.chart_spec,
        source_kind: workspace?.filters.source_kind || "synthetic",
        period_label: workspace?.filters.period_label || "",
      },
    );
    setSavedCharts((prev) => [saved, ...prev]);
    setNotice("Đã lưu biểu đồ vào bộ sưu tập cá nhân.");
  };

  const handleDeleteChart = async (id: number) => {
    if (!session?.csrf_token) return;
    await apiDelete(
      `/api/analytics/saved-charts/?id=${id}`,
      session.csrf_token,
    );
    setSavedCharts((prev) => prev.filter((item) => item.id !== id));
  };

  return (
    <>
      <PageMeta
        title="Trợ lý Dữ liệu AI & Tự động Tạo Biểu đồ | SmartBI AI"
        description="Hỏi đáp dữ liệu tiếng Việt và tự động tạo biểu đồ trực quan"
      />
      <div className="mb-5">
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
          Trợ lý Dữ liệu AI & Tự động Tạo Biểu đồ
        </h1>
        <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
          Đặt câu hỏi bằng tiếng Việt để truy xuất số liệu, tự động lựa chọn
          loại biểu đồ phù hợp và kiểm soát an toàn quyền truy cập dữ liệu.
        </p>
      </div>

      <SmartBIFilterBar />

      <div className="rounded-2xl border border-gray-200 bg-white p-6 dark:border-gray-800 dark:bg-white/3">
        <p className="mb-3 text-xs font-semibold text-gray-500 dark:text-gray-400">
          Chủ đề gợi ý nhanh:
        </p>
        <div className="mb-5 flex flex-wrap gap-2">
          {SUGGESTED_QUESTIONS.map((q) => (
            <button
              key={q}
              type="button"
              onClick={() => {
                setQuestion(q);
                void runAsk(q);
              }}
              className="rounded-full border border-gray-200 bg-gray-50 px-3.5 py-1.5 text-xs font-medium text-gray-700 transition hover:border-brand-400 hover:bg-brand-50 hover:text-brand-600 dark:border-gray-700 dark:bg-white/5 dark:text-gray-300"
            >
              {q}
            </button>
          ))}
        </div>

        <form
          onSubmit={handleSubmit}
          className="flex flex-col gap-3 sm:flex-row"
        >
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Nhập câu hỏi phân tích bằng tiếng Việt…"
            className="h-11 flex-1 rounded-xl border border-gray-300 bg-transparent px-4 text-sm text-gray-900 focus:border-brand-500 focus:outline-none dark:border-gray-700 dark:text-white"
          />
          <Button type="submit" className="h-11 px-6" disabled={busy}>
            {busy ? "Đang phân tích…" : "Phân tích & Vẽ biểu đồ"}
          </Button>
        </form>

        {notice && (
          <p className="mt-3 text-xs font-semibold text-emerald-600 dark:text-emerald-400">
            {notice}
          </p>
        )}

        {result && (
          <div
            className={`mt-5 rounded-2xl border p-5 ${
              result.refused
                ? "border-red-200 bg-red-50 text-red-800 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-200"
                : "border-brand-200 bg-brand-50/50 text-gray-800 dark:border-brand-500/30 dark:bg-brand-500/10 dark:text-gray-100"
            }`}
          >
            {result.period && (
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs text-gray-500 dark:text-gray-400">
                <span>Phân tích tự động đã kiểm chứng số liệu</span>
                <span>
                  {result.period} · {result.source_label}
                </span>
              </div>
            )}
            <p className="text-sm leading-relaxed">
              {result.answer.replace(/\*\*/g, "").replace(/\*/g, "")}
            </p>
          </div>
        )}

        {result?.chart_spec && (
          <div className="mt-5 rounded-2xl border border-gray-200 bg-white p-5 dark:border-gray-800 dark:bg-gray-900/50">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-base font-semibold text-gray-900 dark:text-white">
                  {result.chart_spec.title}
                </h3>
                <p className="text-xs text-gray-500">
                  Biểu đồ trực quan tự động theo truy vấn
                </p>
              </div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => void handleSaveChart()}
              >
                + Lưu biểu đồ
              </Button>
            </div>
            <SmartBIDynamicChart spec={result.chart_spec} />
          </div>
        )}
      </div>

      <div className="mt-6 rounded-2xl border border-gray-200 bg-white p-6 dark:border-gray-800 dark:bg-white/3">
        <h3 className="mb-4 text-base font-semibold text-gray-900 dark:text-white">
          Bộ sưu tập Biểu đồ Đã lưu · {savedCharts.length} biểu đồ
        </h3>
        {savedCharts.length === 0 ? (
          <p className="py-6 text-center text-xs text-gray-500">
            Chưa có biểu đồ nào trong bộ sưu tập. Bạn có thể đặt câu hỏi ở trên
            và chọn Lưu biểu đồ để theo dõi thường xuyên.
          </p>
        ) : (
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
            {savedCharts.map((sc) => (
              <div
                key={sc.id}
                className="rounded-xl border border-gray-200 p-4 dark:border-gray-800"
              >
                <div className="mb-3 flex items-start justify-between gap-2">
                  <div>
                    <h4 className="text-sm font-semibold text-gray-900 dark:text-white">
                      {sc.title}
                    </h4>
                    <p className="text-xs text-gray-500">
                      {sc.question || sc.period_label}
                    </p>
                  </div>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => void handleDeleteChart(sc.id)}
                  >
                    Xóa
                  </Button>
                </div>
                <SmartBIDynamicChart spec={sc.chart_spec} />
              </div>
            ))}
          </div>
        )}
      </div>
    </>
  );
}

type OnlineReport = ReportPayload & { sheets: ReportSheets };
const sheetNames = ["sku", "sales", "inventory"] as const;

export function SmartReportsPage() {
  const { filters, session, siaData } = useSmartBI();
  const t = useTranslations("siaReports");
  const [tab, setTab] = useState("sku");
  const exportQuery = buildQueryString({
    preset: filters.preset === "custom" ? "" : filters.preset,
    location: filters.location,
    category: filters.category,
    source_kind: filters.source_kind,
    start_date: filters.start_date,
    end_date: filters.end_date,
    section: "report",
  });
  const reportUrl = `/api/analytics/reports/?${exportQuery}&preview=1`;
  const [attempt, setAttempt] = useState(0);
  const requestKey = JSON.stringify([
    reportUrl,
    siaData?.meta.revision,
    session?.username,
    session?.hide_cost_profit,
    session?.permitted_store_codes,
    attempt,
  ]);
  const [result, setResult] = useState<{
    key: string;
    data: OnlineReport | null;
  }>();
  const report = result?.key === requestKey ? result.data : undefined;

  const fileOpts = {
    startDate: report?.filters.start_date || filters.start_date,
    endDate: report?.filters.end_date || filters.end_date,
    location: filters.location,
  };
  const xlsxFile = buildExportFilename(
    "MartVi_Insight_Bao_Cao_Tong_Hop",
    fileOpts,
    "xlsx",
  );
  useEffect(() => {
    const controller = new AbortController();
    apiGet<OnlineReport>(reportUrl, controller.signal, { bypassCache: true })
      .then((res) => {
        if (!controller.signal.aborted)
          setResult({ key: requestKey, data: res?.sheets ? res : null });
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setResult({ key: requestKey, data: null });
      });
    return () => controller.abort();
  }, [reportUrl, requestKey]);

  return (
    <>
      <PageMeta
        title={`${t("title")} | MartVi Insight`}
        description={t("description")}
      />
      <SIAPageHeader
        title={t("title")}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <ExcelExportLink
              href={`/api/analytics/reports/?${exportQuery}&export=xlsx`}
              downloadName={xlsxFile}
              label={t("excel")}
            />
          </div>
        }
      />

      <SmartBIFilterBar />

      <Tabs
        value={tab}
        onValueChange={(next) => setTab(String(next))}
        className="min-w-0 gap-3"
      >
        <TabsList
          aria-label={t("tabs")}
          className="sticky top-14 z-10 grid w-full scroll-mt-16 grid-cols-2 group-data-[orientation=horizontal]/tabs:h-auto sm:static sm:inline-flex sm:w-fit"
        >
          {[...sheetNames, "analysis"].map((name) => (
            <TabsTrigger key={name} value={name} className="text-xs">
              {t(name)}
            </TabsTrigger>
          ))}
        </TabsList>
        {report === undefined && <SIASkeletonDashboard />}
        {report === null && (
          <SIAPanel>
            <div
              role="alert"
              className="flex flex-wrap items-center justify-center gap-3 py-5 text-sm text-slate-700 dark:text-slate-200"
            >
              {t("failed")}
              <Button
                variant="outline"
                size="sm"
                onClick={() => setAttempt((n) => n + 1)}
              >
                {t("retry")}
              </Button>
            </div>
          </SIAPanel>
        )}
        {sheetNames.map((name) => (
          <TabsContent key={name} value={name} className="min-w-0">
            {report && (
              <ReportSheet
                key={requestKey}
                sheets={report.sheets}
                sheet={name}
                hideCosts={session?.hide_cost_profit ?? true}
                period={`${formatFullDate(report.filters.start_date)} – ${formatFullDate(report.filters.end_date)}`}
              />
            )}
          </TabsContent>
        ))}
        <TabsContent value="analysis" className="min-w-0">
          {report && (
            <div className="sia-aligned-grid grid grid-cols-12 gap-4">
              <SIAPanel
                className="col-span-12 @5xl:col-span-6"
                title={report.report.title}
                subtitle={report.report.disclaimer}
              >
                <div className="divide-y divide-slate-200/80 dark:divide-slate-800">
                  {report.report.sections.map((sec) => (
                    <div
                      key={businessText(sec.heading)}
                      className="py-4 first:pt-0 last:pb-0"
                    >
                      <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
                        {businessText(sec.heading)}
                      </h3>
                      <p className="mt-1.5 text-xs leading-relaxed text-slate-600 dark:text-slate-300">
                        {businessText(sec.body)}
                      </p>
                    </div>
                  ))}
                </div>
              </SIAPanel>

              <SIAPanel
                title={t("recommendations")}
                className="col-span-12 @5xl:col-span-6"
              >
                <SIAPaginatedSection rows={report.report.recommendations}>
                  {(pageRecs) => (
                    <div className="divide-y divide-slate-200/80 dark:divide-slate-800">
                      {pageRecs.map((rec, idx) => (
                        <div key={idx} className="py-4 first:pt-0 last:pb-0">
                          <Badge color="warning" size="sm">
                            {formatViEnum(rec.priority)} · {rec.category}
                          </Badge>
                          <h4 className="mt-2 text-sm font-semibold text-slate-900 dark:text-white">
                            {businessText(rec.title)}
                          </h4>
                          <p className="mt-1.5 text-xs leading-relaxed text-slate-600 dark:text-slate-300">
                            <strong className="text-slate-800 dark:text-slate-100">
                              {t("evidence")}
                            </strong>{" "}
                            {businessText(rec.evidence)}
                          </p>
                          <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">
                            {businessText(rec.boundary_note)}
                          </p>
                        </div>
                      ))}
                    </div>
                  )}
                </SIAPaginatedSection>
              </SIAPanel>
            </div>
          )}
        </TabsContent>
      </Tabs>
    </>
  );
}

export function NotificationsCenterPage() {
  const { workspace } = useSmartBI();
  const list = workspace?.recent_anomalies || [];

  return (
    <>
      <PageMeta
        title="Trung tâm Cảnh báo Bất thường | SmartBI AI"
        description="Theo dõi các cảnh báo biến động bất thường doanh thu, hoàn trả và tồn kho"
      />
      <div className="mb-5">
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
          Trung tâm Thông báo & Cảnh báo
        </h1>
        <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
          Tổng hợp các điểm biến động bất thường cần nhà quản lý rà soát trong
          phạm vi được phân quyền.
        </p>
      </div>
      <SmartBIFilterBar />
      <div className="rounded-2xl border border-gray-200 bg-white p-6 dark:border-gray-800 dark:bg-white/3">
        {list.length === 0 ? (
          <p className="py-10 text-center text-sm text-gray-500">
            Không có cảnh báo bất thường trong kỳ lọc hiện tại.
          </p>
        ) : (
          <div className="space-y-3">
            {list.map((a, idx) => (
              <div
                key={idx}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-gray-100 p-4 dark:border-gray-800"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <strong className="text-sm text-gray-900 dark:text-white">
                      Ngày {formatFullDate(a.date)}
                    </strong>
                    <Badge
                      size="sm"
                      color={
                        a.severity === "high"
                          ? "error"
                          : a.severity === "medium"
                            ? "warning"
                            : "info"
                      }
                    >
                      Điểm {a.anomaly_score.toFixed(3)}
                    </Badge>
                  </div>
                  <p className="mt-1 text-xs text-gray-600 dark:text-gray-300">
                    {a.explanation}
                  </p>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </>
  );
}

export function DataSourcesPage() {
  const { isAdmin, session, refreshWorkspace } = useSmartBI();
  const [logs, setLogs] = useState<SyncLogRow[]>([]);
  const [excelPath, setExcelPath] = useState(
    "C:\\datn\\datn-retail-management-system\\SmartBI_Du_Lieu_So_Luong_Hang_Hoa.xlsx",
  );

  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const loadLogs = () => {
    apiGet<{ sync_logs: SyncLogRow[]; excel_file_path?: string }>(
      "/api/analytics/data-sync/",
    )
      .then((res) => {
        setLogs(res.sync_logs);
        if (res.excel_file_path) setExcelPath(res.excel_file_path);
      })
      .catch(() => {});
  };

  useEffect(() => {
    if (isAdmin) loadLogs();
  }, [isAdmin]);

  if (!isAdmin) return <Navigate to="/" replace />;

  const runSync = async (mode: string, extra: Record<string, unknown> = {}) => {
    if (!session?.csrf_token) return;
    setBusy(true);
    setMsg("");
    setErr("");
    try {
      const res = await apiPost<{ summary: Record<string, unknown> }>(
        "/api/analytics/data-sync/",
        session.csrf_token,
        { mode, ...extra },
      );
      const s = res.summary;
      if (mode === "seed_demo") {
        setMsg(
          `Đã khởi tạo thành công ${Number(s.sales_rows || 0)} dòng dữ liệu bán hàng và ${Number(s.inventory_rows || 0)} bản ghi tồn kho.`,
        );
      } else if (mode === "sync_operational") {
        setMsg(
          `Đã đồng bộ ${Number(s.upserted || 0)} bản ghi tồn kho vận hành trong ngày.`,
        );
      } else if (mode === "sync_project_excel") {
        setMsg(
          `Đã nạp trực tiếp từ File Excel thành công: ${Number(s.sales_rows || 0)} dòng bán hàng và ${Number(s.inventory_rows || 0)} bản ghi tồn kho.`,
        );
      } else if (mode === "export_project_excel") {
        setMsg(
          `Đã xuất và cập nhật biểu đồ số lượng hàng vào File Excel tại ${excelPath}.`,
        );
      } else {
        setMsg(
          `Nhập dữ liệu hoàn tất: ${Number(s.records_upserted || 0)} dòng hợp lệ, ${Number(s.records_rejected || 0)} dòng lỗi đã tách riêng.`,
        );
      }
      refreshWorkspace();
      loadLogs();
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Lỗi đồng bộ dữ liệu.");
    } finally {
      setBusy(false);
    }
  };

  const handleExcelFileUpload = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !session?.csrf_token) return;
    setBusy(true);
    setMsg("");
    setErr("");
    try {
      const formData = new FormData();
      formData.append("mode", "excel_upload");
      formData.append("file", file);
      const res = await apiUpload<{ summary: Record<string, unknown> }>(
        "/api/analytics/data-sync/",
        session.csrf_token,
        formData,
      );
      const s = res.summary;
      setMsg(
        `Đã tải lên và đọc File Excel thành công: ${Number(s.sales_rows || 0)} dòng bán hàng, ${Number(s.inventory_rows || 0)} dòng tồn kho.`,
      );
      refreshWorkspace();
      loadLogs();
    } catch (errObj: unknown) {
      setErr(
        errObj instanceof Error ? errObj.message : "Tải File Excel thất bại.",
      );
    } finally {
      setBusy(false);
      e.target.value = "";
    }
  };

  return (
    <>
      <PageMeta
        title="Quản trị Nguồn & Chất lượng Dữ liệu | SmartBI AI"
        description="Quản trị đồng bộ dữ liệu, nhập Excel chống trùng lặp và kiểm tra chất lượng dữ liệu"
      />
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
            Quản trị Nguồn & Chất lượng Dữ liệu
          </h1>
          <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
            Đồng bộ chống trùng bản ghi khi chạy lại; các dòng sai định dạng
            hoặc lệch mã sản phẩm được tách vào hàng chờ kiểm tra.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            size="sm"
            disabled={busy}
            onClick={() => void runSync("seed_demo", { days: 90 })}
          >
            Làm mới Dữ liệu mẫu 90 ngày
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={busy}
            onClick={() => void runSync("sync_operational")}
          >
            Đồng bộ từ Sổ tồn Kho
          </Button>
        </div>
      </div>

      {msg && (
        <div className="mb-4 rounded-xl bg-emerald-50 p-3.5 text-xs text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-200">
          {msg}
        </div>
      )}
      {err && (
        <div className="mb-4 rounded-xl bg-red-50 p-3.5 text-xs text-red-700 dark:bg-red-500/15 dark:text-red-200">
          {err}
        </div>
      )}

      <div className="mb-6 rounded-2xl border border-emerald-200 bg-emerald-50/50 p-6 dark:border-emerald-500/25 dark:bg-emerald-500/5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0 flex-1">
            <h3 className="text-base font-semibold text-gray-900 dark:text-white">
              Nguồn Dữ liệu & Trực quan Số lượng Hàng trên File Excel
            </h3>
            <p className="mt-1 text-xs text-gray-600 dark:text-gray-300">
              Đường dẫn tệp chuẩn trong dự án:{" "}
              <strong className="font-mono break-all text-gray-900 dark:text-white">
                {excelPath}
              </strong>
            </p>
            <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
              Bạn có thể mở tệp Excel này để xem sẵn biểu đồ số lượng hàng hóa,
              chỉnh sửa số lượng bán hoặc tồn kho rồi bấm đọc lại để cập nhật
              toàn bộ biểu đồ trên Web.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              size="sm"
              disabled={busy}
              onClick={() => void runSync("sync_project_excel")}
            >
              Đọc dữ liệu từ File Excel
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={busy}
              onClick={() => void runSync("export_project_excel")}
            >
              Ghi cập nhật ra File Excel
            </Button>
            <label className="inline-flex h-9 cursor-pointer items-center rounded-lg border border-gray-300 bg-white px-3 text-xs font-semibold text-gray-700 hover:bg-gray-50 dark:border-gray-700 dark:bg-gray-800 dark:text-gray-200">
              Tải File Excel từ máy
              <input
                type="file"
                accept=".xlsx"
                className="hidden"
                disabled={busy}
                onChange={(e) => void handleExcelFileUpload(e)}
              />
            </label>
          </div>
        </div>
      </div>

      <div className="rounded-2xl border border-gray-200 bg-white p-6 dark:border-gray-800 dark:bg-white/3">
        <h3 className="mb-4 text-base font-semibold text-gray-900 dark:text-white">
          Nhật ký Đồng bộ & Đối soát Chất lượng Dữ liệu
        </h3>
        <SIAPaginatedSection rows={logs}>
          {(pageLogs) => (
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-gray-800 dark:text-white">
                <thead>
                  <tr className="border-b border-gray-200 text-gray-600 dark:border-gray-800 dark:text-white">
                    <th className="py-2.5 text-start">Thời điểm</th>
                    <th className="py-2.5 text-start">Nguồn dữ liệu</th>
                    <th className="py-2.5 text-end">Đã đọc</th>
                    <th className="py-2.5 text-end">Hợp lệ</th>
                    <th className="py-2.5 text-end">Bản ghi lỗi</th>
                    <th className="py-2.5 ps-4 text-start">
                      Trạng thái & Ghi chú
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
                  {pageLogs.map((log) => (
                    <tr key={log.id}>
                      <td className="py-3 dark:text-white">
                        {new Date(log.started_at).toLocaleString("vi-VN")}
                      </td>
                      <td className="py-3 font-semibold text-gray-900 dark:text-white">
                        {log.source_name}
                      </td>
                      <td className="py-3 text-end dark:text-white">
                        {log.records_read}
                      </td>
                      <td className="py-3 text-end font-semibold text-emerald-600 dark:text-white">
                        {log.records_upserted}
                      </td>
                      <td className="py-3 text-end font-semibold text-red-600 dark:text-white">
                        {log.records_rejected}
                      </td>
                      <td className="py-3 ps-4 text-gray-700 dark:text-white">
                        <strong>{log.status}</strong> —{" "}
                        {(log.notes || []).join(" ")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </SIAPaginatedSection>
      </div>
    </>
  );
}

export function ModelRegistryPage() {
  const { isAdmin } = useSmartBI();
  const [payload, setPayload] = useState<AIInsightsPayload | null>(null);
  const [busy, setBusy] = useState(false);

  const loadModels = (logRun = false) => {
    setBusy(true);
    void apiGet<AIInsightsPayload>(
      `/api/analytics/ai-insights/?horizon=30${logRun ? "&log_run=1" : ""}`,
    )
      .then(setPayload)
      .catch(() => {})
      .finally(() => setBusy(false));
  };

  useEffect(() => {
    if (isAdmin) loadModels(false);
  }, [isAdmin]);

  if (!isAdmin) return <Navigate to="/" replace />;

  return (
    <>
      <PageMeta
        title="Quản lý Mô hình AI & Phiên bản | SmartBI AI"
        description="Theo dõi phiên bản, tham số huấn luyện và chỉ số đánh giá các mô hình ML"
      />
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
            Quản lý Mô hình AI & Phiên bản
          </h1>
          <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
            Lưu vết phiên bản mô hình, nguồn dữ liệu và kết quả đánh giá chất
            lượng dự báo cũng như phân cụm.
          </p>
        </div>
        <Button
          type="button"
          size="sm"
          disabled={busy}
          onClick={() => loadModels(true)}
        >
          {busy
            ? "Đang đánh giá & ghi nhận…"
            : "Chấm điểm & Lưu phiên chạy mới"}
        </Button>
      </div>

      <div className="rounded-2xl border border-gray-200 bg-white p-6 dark:border-gray-800 dark:bg-white/3">
        <SIAPaginatedSection rows={payload?.model_runs || []}>
          {(pageRuns) => (
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-gray-800 dark:text-white">
                <thead>
                  <tr className="border-b border-gray-200 text-gray-600 dark:border-gray-800 dark:text-white">
                    <th className="py-2.5 text-start">Mã lần chạy</th>
                    <th className="py-2.5 text-start">Bài toán</th>
                    <th className="py-2.5 text-start">Mô hình & Phiên bản</th>
                    <th className="py-2.5 text-start">Nguồn dữ liệu</th>
                    <th className="py-2.5 text-start">Chỉ số đánh giá</th>
                    <th className="py-2.5 text-start">Thời điểm ghi nhận</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
                  {pageRuns.map((run) => (
                    <tr key={run.id}>
                      <td className="py-3 font-mono dark:text-white">
                        #{run.id}
                      </td>
                      <td className="py-3 font-semibold uppercase dark:text-white">
                        {run.task_type === "forecast" ? "Dự báo" : "Phân cụm"}
                      </td>
                      <td className="py-3 font-semibold text-gray-900 dark:text-white">
                        {run.model_name} · {run.model_version}
                      </td>
                      <td className="py-3 dark:text-white">
                        {run.source_kind}
                      </td>
                      <td className="py-3 font-medium text-brand-600 dark:text-white">
                        {formatRunMetrics(run.metrics)}
                      </td>
                      <td className="py-3 dark:text-white">
                        {new Date(run.created_at).toLocaleString("vi-VN")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </SIAPaginatedSection>
      </div>
    </>
  );
}

interface AccessLookupPayload {
  subject: {
    username: string;
    active: boolean;
    profiles: { code: string; label: string; actions: string[] }[];
    locations: { code: string; name: string }[];
  };
  options: {
    profiles: { code: string; label: string }[];
    actions: { code: string; label: string }[];
    locations: { code: string; name: string }[];
  };
}

export function AccessControlPage() {
  const { isAdmin, session } = useSmartBI();
  const [targetUser, setTargetUser] = useState("smartbi_manager");
  const [lookup, setLookup] = useState<AccessLookupPayload | null>(null);
  const [operation, setOperation] = useState<"grant" | "revoke">("grant");
  const [kind, setKind] = useState<"profile" | "action" | "location">("action");
  const [profile, setProfile] = useState("MANAGEMENT");
  const [actionCode, setActionCode] = useState("analytics.chain_view");
  const [locationCode, setLocationCode] = useState("SBI-LOC-Q1");
  const [reason, setReason] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const fetchSubject = (uname: string) => {
    setError("");
    apiGet<AccessLookupPayload>(
      `/api/admin/access/?username=${encodeURIComponent(uname.trim())}`,
    )
      .then(setLookup)
      .catch((e: unknown) =>
        setError(
          e instanceof Error ? e.message : "Không tra cứu được tài khoản.",
        ),
      );
  };

  useEffect(() => {
    if (isAdmin) fetchSubject("smartbi_manager");
  }, [isAdmin]);

  if (!isAdmin) return <Navigate to="/" replace />;

  const handleChangeGrant = async (e: FormEvent) => {
    e.preventDefault();
    if (!session?.csrf_token) return;
    setError("");
    setNotice("");
    try {
      const updated = await apiPost<AccessLookupPayload>(
        "/api/admin/access/",
        session.csrf_token,
        {
          username: targetUser.trim(),
          operation,
          kind,
          profile,
          action_code: actionCode,
          location_code: locationCode,
          reason,
        },
      );
      setLookup(updated);
      setNotice(
        "Đã cập nhật phân quyền và lưu vào nhật ký kiểm toán hệ thống.",
      );
      setReason("");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Cập nhật quyền thất bại.");
    }
  };

  return (
    <>
      <PageMeta
        title="Quản trị Tài khoản & Phân quyền | SmartBI AI"
        description="Quản trị viên cấp và thu hồi vai trò cùng phạm vi điểm tồn"
      />
      <div className="mb-5">
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
          Quản trị Tài khoản & Phân quyền Truy cập
        </h1>
        <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
          Quản lý vai trò và phạm vi cửa hàng của từng nhân sự nội bộ; mọi thay
          đổi đều lưu vết kiểm toán.
        </p>
      </div>

      {error && (
        <div className="mb-4 rounded-xl bg-red-50 p-3.5 text-xs text-red-700">
          {error}
        </div>
      )}
      {notice && (
        <div className="mb-4 rounded-xl bg-emerald-50 p-3.5 text-xs text-emerald-800">
          {notice}
        </div>
      )}

      <div className="grid grid-cols-12 gap-6">
        <div className="col-span-12 rounded-2xl border border-gray-200 bg-white p-6 xl:col-span-6 dark:border-gray-800 dark:bg-white/3">
          <div className="mb-4 flex gap-2">
            <input
              type="text"
              value={targetUser}
              onChange={(e) => setTargetUser(e.target.value)}
              placeholder="Nhập tên tài khoản cần tra cứu"
              className="h-10 flex-1 rounded-xl border border-gray-200 bg-transparent px-3 text-xs dark:border-gray-700"
            />
            <Button
              type="button"
              size="sm"
              onClick={() => fetchSubject(targetUser)}
            >
              Tra cứu quyền
            </Button>
          </div>

          {lookup && (
            <div className="space-y-4 text-xs">
              <div>
                <h4 className="font-bold text-gray-900 dark:text-white">
                  Vai trò & Quyền thao tác của {lookup.subject.username}
                </h4>
                <ul className="mt-2 space-y-2">
                  {lookup.subject.profiles.map((p) => (
                    <li
                      key={p.code}
                      className="rounded-xl border border-gray-100 p-3 dark:border-gray-800"
                    >
                      <strong>
                        {p.label} · {p.code}
                      </strong>
                      <p className="mt-1 text-gray-500 dark:text-gray-300">
                        Quyền:{" "}
                        {p.actions.join(", ") || "Chưa gán quyền thao tác"}
                      </p>
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <h4 className="font-bold text-gray-900 dark:text-white">
                  Phạm vi điểm tồn được giao
                </h4>
                <p className="mt-1 text-gray-600 dark:text-gray-300">
                  {lookup.subject.locations
                    .map((l) => `${l.code} — ${l.name}`)
                    .join(" · ") || "Chưa gán điểm tồn"}
                </p>
              </div>
            </div>
          )}
        </div>

        <form
          onSubmit={(e) => void handleChangeGrant(e)}
          className="col-span-12 space-y-3 rounded-2xl border border-gray-200 bg-white p-6 xl:col-span-6 dark:border-gray-800 dark:bg-white/3"
        >
          <h3 className="text-base font-semibold text-gray-900 dark:text-white">
            Cấp hoặc Thu hồi Quyền Truy cập
          </h3>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs font-semibold">
                Thao tác
              </label>
              <SIASelect
                value={operation}
                aria-label="Chọn thao tác phân quyền"
                onChange={(e) =>
                  setOperation(e.target.value as "grant" | "revoke")
                }
                className="h-10 w-full rounded-xl border border-gray-200 bg-transparent px-3 text-xs dark:border-gray-700 dark:bg-gray-900"
              >
                <option value="grant">Cấp quyền mới</option>
                <option value="revoke">Thu hồi quyền</option>
              </SIASelect>
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold">
                Nhóm quyền
              </label>
              <SIASelect
                value={kind}
                aria-label="Chọn nhóm quyền"
                onChange={(e) =>
                  setKind(e.target.value as "profile" | "action" | "location")
                }
                className="h-10 w-full rounded-xl border border-gray-200 bg-transparent px-3 text-xs dark:border-gray-700 dark:bg-gray-900"
              >
                <option value="action">Quyền thao tác chức năng</option>
                <option value="profile">Hồ sơ vai trò</option>
                <option value="location">Phạm vi cửa hàng / kho</option>
              </SIASelect>
            </div>
          </div>

          {kind !== "location" && (
            <div>
              <label className="mb-1 block text-xs font-semibold">
                Hồ sơ vai trò
              </label>
              <SIASelect
                value={profile}
                aria-label="Chọn hồ sơ vai trò"
                onChange={(e) => setProfile(e.target.value)}
                className="h-10 w-full rounded-xl border border-gray-200 bg-transparent px-3 text-xs dark:border-gray-700 dark:bg-gray-900"
              >
                {(lookup?.options.profiles || []).map((p) => (
                  <option key={p.code} value={p.code}>
                    {p.label} · {p.code}
                  </option>
                ))}
              </SIASelect>
            </div>
          )}

          {kind === "action" && (
            <div>
              <label className="mb-1 block text-xs font-semibold">
                Quyền thao tác
              </label>
              <SIASelect
                value={actionCode}
                aria-label="Chọn quyền thao tác"
                onChange={(e) => setActionCode(e.target.value)}
                className="h-10 w-full rounded-xl border border-gray-200 bg-transparent px-3 text-xs dark:border-gray-700 dark:bg-gray-900"
              >
                {(lookup?.options.actions || []).map((a) => (
                  <option key={a.code} value={a.code}>
                    {a.label.replace(/\s*\([^)]*\)/g, "")}
                  </option>
                ))}
              </SIASelect>
            </div>
          )}

          {kind === "location" && (
            <div>
              <label className="mb-1 block text-xs font-semibold">
                Điểm tồn / Cửa hàng
              </label>
              <SIASelect
                value={locationCode}
                aria-label="Chọn điểm tồn hoặc cửa hàng"
                onChange={(e) => setLocationCode(e.target.value)}
                className="h-10 w-full rounded-xl border border-gray-200 bg-transparent px-3 text-xs dark:border-gray-700 dark:bg-gray-900"
              >
                {(lookup?.options.locations || []).map((l) => (
                  <option key={l.code} value={l.code}>
                    {l.code} — {l.name}
                  </option>
                ))}
              </SIASelect>
            </div>
          )}

          <div>
            <label className="mb-1 block text-xs font-semibold">
              Lý do cập nhật
            </label>
            <input
              type="text"
              required
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Nhập nội dung lý do lưu nhật ký kiểm toán"
              className="h-10 w-full rounded-xl border border-gray-200 bg-transparent px-3 text-xs dark:border-gray-700"
            />
          </div>

          <Button type="submit" size="sm" className="h-10">
            Lưu thay đổi phân quyền
          </Button>
        </form>
      </div>
    </>
  );
}

export function ProfileSessionPage() {
  const { session, isAdmin, workspace } = useSmartBI();

  return (
    <>
      <PageMeta
        title="Thông tin Phiên làm việc | SmartBI AI"
        description="Thông tin tài khoản đăng nhập, vai trò phân quyền và phạm vi truy cập dữ liệu"
      />
      <div className="mb-5">
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
          Thông tin Phiên đăng nhập & Quyền Truy cập
        </h1>
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <div className="rounded-2xl border border-gray-200 bg-white p-6 dark:border-gray-800 dark:bg-white/3">
          <h3 className="text-base font-semibold text-gray-900 dark:text-white">
            Tài khoản hiện tại
          </h3>
          <dl className="mt-4 space-y-3 text-sm">
            <div className="flex justify-between border-b border-gray-100 pb-2 dark:border-gray-800">
              <dt className="text-gray-500 dark:text-gray-400">Tài khoản:</dt>
              <dd className="font-bold text-gray-900 dark:text-white">
                {session?.username}
              </dd>
            </div>
            <div className="flex justify-between border-b border-gray-100 pb-2 dark:border-gray-800">
              <dt className="text-gray-500 dark:text-gray-400">
                Vai trò hệ thống:
              </dt>
              <dd>
                <Badge color={isAdmin ? "success" : "info"} size="sm">
                  {isAdmin
                    ? "Quản trị viên hệ thống"
                    : "Quản lý phân tích kinh doanh"}
                </Badge>
              </dd>
            </div>
            <div className="flex justify-between border-b border-gray-100 pb-2 dark:border-gray-800">
              <dt className="text-gray-500 dark:text-gray-400">
                Mã hồ sơ phân quyền:
              </dt>
              <dd className="font-mono text-xs dark:text-white">
                {(session?.profiles || []).join(", ")}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-gray-500 dark:text-gray-400">
                Số điểm bán được phép truy cập:
              </dt>
              <dd className="font-semibold dark:text-white">
                {workspace?.filters.options.locations.length ?? 0} điểm
              </dd>
            </div>
          </dl>
        </div>

        <div className="rounded-2xl border border-gray-200 bg-white p-6 dark:border-gray-800 dark:bg-white/3">
          <h3 className="text-base font-semibold text-gray-900 dark:text-white">
            Phạm vi Hệ thống SmartBI AI
          </h3>
          <ul className="mt-4 list-disc space-y-2 ps-5 text-xs leading-relaxed text-gray-600 dark:text-gray-300">
            <li>
              Tổng hợp dữ liệu đa chiều Bán hàng – Tồn kho, theo dõi hiệu quả
              vốn, dự báo xu hướng kinh doanh, phát hiện bất thường, phân cụm
              danh mục và trợ lý tạo biểu đồ bằng tiếng Việt.
            </li>
            <li>
              Hoạt động theo cơ chế phân tích độc lập chỉ đọc dữ liệu, đảm bảo
              an toàn tuyệt đối cho sổ giao dịch tồn kho và dữ liệu đơn hàng vận
              hành.
            </li>
          </ul>
        </div>
      </div>
    </>
  );
}

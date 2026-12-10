import { PageMeta } from "@/components/shared/page-meta";
import {
  ExcelExportLink,
  SIAKpiCard,
  SIAPageHeader,
  SIAPaginatedSection,
  SIAPanel,
  SIASelect,
  SIASkeletonDashboard,
} from "@/components/shared/sia-ui";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useSmartBI } from "@/contexts";
import { SmartBIBarChart, SmartBIForecastChart } from "@/pages/smartbi/chart-widgets";
import {
  apiGet,
  apiPost,
  buildExportFilename,
  buildQueryString,
  formatFullDate,
  formatNum,
  formatPct,
  formatViEnum,
  formatVnd,
  peekApiCache,
} from "@/services/smartbi-api";
import { Fragment, useCallback, useEffect, useState, type FormEvent } from "react";
import { Navigate } from "react-router";

interface ForecastWeekRow {
  week_start: string;
  p10: number;
  original_p50: number;
  p50: number;
  p90: number;
  is_overridden: boolean;
  override_reason: string;
  override_by: string;
  is_holiday_week: boolean;
}

interface ForecastPagePayload {
  ai_badge: string;
  selected_sku: string;
  selected_product_name: string;
  selected_location: string;
  skus: { sku: string; name: string; abc_xyz: string }[];
  locations: { code: string; name: string }[];
  can_adjust: boolean;
  forecast_bundle: {
    status: string;
    message?: string;
    selected_model: string;
    selected_model_label: string;
    improvement_vs_baseline_pct: number;
    interpolated_stockout_weeks: number;
    features_used: string[];
    history: {
      week_start: string;
      actual_qty: number;
      cleaned_qty: number;
      interpolated_stockout: boolean;
    }[];
    forecast: ForecastWeekRow[];
    model_comparison: {
      model_code: string;
      model_label: string;
      backtest_weeks: number;
      mae: number;
      wape_pct: number;
      bias_pct: number;
    }[];
    shap_explanation: { factor: string; impact_pct: number }[];
    shap_summary_text: string;
  };
  abc_accuracy: {
    abc_class: string;
    sample_sku: string;
    ai_wape_pct: number;
    baseline_wape_pct: number;
    bias_pct: number;
  }[];
}

/**
 * SCR-05: Dự báo nhu cầu 8 tuần (M05: FC-01..FC-09 & Mục 13.1)
 */
export function SIAForecastPage() {
  const { session, refreshWorkspace } = useSmartBI();
  const [sku, setSku] = useState("SP001");
  const [location, setLocation] = useState("CH01");
  const forecastUrl = `/api/sia/forecast/?${buildQueryString({ sku, location })}`;
  const [data, setData] = useState<ForecastPagePayload | null>(() =>
    peekApiCache<ForecastPagePayload>(forecastUrl),
  );
  const [loading, setLoading] = useState(false);

  // Planner Override state
  const [editingWeek, setEditingWeek] = useState<ForecastWeekRow | null>(null);
  const [adjMode, setAdjMode] = useState<"abs" | "pct">("abs");
  const [adjVal, setAdjVal] = useState("");
  const [adjReason, setAdjReason] = useState("");
  const [notice, setNotice] = useState("");
  const [err, setErr] = useState("");

  const loadForecast = useCallback(() => {
    const cached = peekApiCache<ForecastPagePayload>(forecastUrl);
    if (cached) {
      setData(cached);
      setLoading(false);
      return;
    }
    setLoading(true);
    apiGet<ForecastPagePayload>(forecastUrl)
      .then(setData)
      .catch((e: unknown) =>
        setErr(e instanceof Error ? e.message : "Không tải được dự báo."),
      )
      .finally(() => setLoading(false));
  }, [forecastUrl]);

  useEffect(() => {
    loadForecast();
  }, [loadForecast]);

  if (session?.sia_role === "STORE_MANAGER") {
    return <Navigate to="/" replace />;
  }

  const handleSaveOverride = async (e: FormEvent) => {
    e.preventDefault();
    if (!editingWeek || !session?.csrf_token) return;
    setErr("");
    setNotice("");
    try {
      await apiPost("/api/sia/forecast/", session.csrf_token, {
        sku,
        location,
        week_start: editingWeek.week_start,
        original_qty: editingWeek.original_p50,
        mode: adjMode,
        value: Number(adjVal),
        reason: adjReason,
      });
      setNotice(
        `Đã lưu điều chỉnh dự báo tuần ${editingWeek.week_start} và tự động cập nhật lại Đề xuất đặt hàng.`,
      );
      setEditingWeek(null);
      setAdjReason("");
      loadForecast();
      refreshWorkspace();
    } catch (eObj: unknown) {
      setErr(eObj instanceof Error ? eObj.message : "Lưu điều chỉnh thất bại.");
    }
  };

  const fb = data?.forecast_bundle;

  return (
    <>
      <PageMeta
        title="Dự báo Nhu cầu 8 Tuần & SHAP | SIA-Lite"
        description="Dự báo nhu cầu theo SKU × Cửa hàng × Tuần cho 8 tuần tới, P10–P50–P90, giải thích SHAP và đối chứng WAPE/Bias"
      />
      <SIAPageHeader
        title="Dự báo nhu cầu 8 tuần"
        actions={
          data ? (
            <div className="flex flex-wrap gap-2">
              <SIASelect
                value={location}
                onChange={(e) => setLocation(e.target.value)}
                searchable
                searchPlaceholder="Tìm cửa hàng theo mã hoặc tên…"
                aria-label="Chọn cửa hàng dự báo"
                className="h-9 min-w-[260px] rounded-lg border border-slate-200 bg-white px-3 text-xs font-semibold text-slate-800 shadow-[0_1px_2px_rgba(15,23,42,0.04)] transition dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              >
                {data.locations.map((loc) => (
                  <option key={loc.code} value={loc.code}>
                    {loc.code} — {loc.name}
                  </option>
                ))}
              </SIASelect>
              <SIASelect
                value={sku}
                onChange={(e) => setSku(e.target.value)}
                searchable
                searchPlaceholder="Tìm sản phẩm theo mã SKU hoặc tên…"
                aria-label="Chọn mã SKU dự báo"
                className="h-9 min-w-[280px] rounded-lg border border-slate-200 bg-white px-3 text-xs font-semibold text-slate-800 shadow-[0_1px_2px_rgba(15,23,42,0.04)] transition dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              >
                {data.skus.map((s) => (
                  <option key={s.sku} value={s.sku}>
                    {s.sku} — {s.name} [{s.abc_xyz}]
                  </option>
                ))}
              </SIASelect>
            </div>
          ) : undefined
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

      {loading && !data && <SIASkeletonDashboard />}

      {data && fb && fb.status === "READY" && (
        <div className="space-y-6">
          {/* Summary Metrics */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <SIAKpiCard
              label="Tổng cầu dự báo P50 trong 8 tuần tới"
              value={formatNum(
                fb.forecast.reduce((acc, r) => acc + r.p50, 0),
                0,
                " đơn vị",
              )}
              subtext={`Mô hình tối ưu: ${fb.selected_model_label}`}
            />

            <SIAKpiCard
              label="Độ chính xác Backtest 13 tuần · WAPE & Bias"
              value={`WAPE ${formatPct(fb.model_comparison[0]?.wape_pct)}`}
              badge={
                <Badge color="success" size="sm">
                  +{fb.improvement_vs_baseline_pct}% so với TB 4 tuần
                </Badge>
              }
              subtext={`Độ lệch Bias: ${formatPct(fb.model_comparison[0]?.bias_pct, true)}`}
            />

            <div className="flex flex-col justify-between rounded-xl border border-slate-200/90 bg-white p-4 dark:border-slate-800/90 dark:bg-[#131C2E]">
              <span className="text-xs font-medium text-slate-500 dark:text-slate-400">
                Nhận định biến động nhu cầu
              </span>
              <p className="mt-2 text-xs leading-relaxed font-semibold text-slate-800 dark:text-white">
                {fb.shap_summary_text || "Đóng góp cân bằng theo mùa vụ tuần"}
              </p>
              <p className="mt-2 border-t border-slate-100 pt-2 text-[11.5px] tabular-nums text-slate-500 dark:border-slate-800/80 dark:text-slate-400">
                Đã hiệu chỉnh {fb.interpolated_stockout_weeks} tuần cạn kho khi
                ước lượng
              </p>
            </div>
          </div>

          {/* Forecast P10 - P50 - P90 Chart */}
          <SIAPanel
            title="Lịch sử bán 26 tuần & dự báo 8 tuần tới"
            subtitle="Khoảng dự báo thấp P10, trung vị P50 và cao P90 theo đơn vị hàng"
          >
            <SmartBIForecastChart
              isCurrency={false}
              history={fb.history.map((h) => ({
                date: h.week_start,
                actual: h.actual_qty,
              }))}
              forecast={fb.forecast.map((f) => ({
                date: f.week_start,
                predicted: f.p50,
                lower_bound: f.p10,
                upper_bound: f.p90,
              }))}
            />
          </SIAPanel>

          {/* Attribution + 4-Model Backtest Comparison */}
          <div className="grid grid-cols-12 gap-5">
            <SIAPanel
              title="Các yếu tố tác động đến dự báo"
              className="col-span-12 @5xl:col-span-5"
            >
              <div className="space-y-3">
                {fb.shap_explanation.map((sh) => {
                  const pos = sh.impact_pct >= 0;
                  const w = Math.min(100, Math.abs(sh.impact_pct) * 3.2 + 8);
                  return (
                    <div key={sh.factor}>
                      <div className="mb-1 flex justify-between text-xs">
                        <span className="font-medium text-slate-700 dark:text-slate-200">
                          {sh.factor}
                        </span>
                        <strong
                          className={`tabular-nums ${
                            pos
                              ? "text-emerald-600 dark:text-emerald-400"
                              : "text-rose-500 dark:text-rose-400"
                          }`}
                        >
                          {pos ? "+" : ""}
                          {sh.impact_pct}%
                        </strong>
                      </div>
                      <div className="h-2 w-full rounded-full bg-slate-100 dark:bg-slate-800">
                        <div
                          className={`h-2 rounded-full ${
                            pos ? "bg-emerald-500" : "bg-rose-500"
                          }`}
                          style={{ width: `${w}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
              <div className="mt-5 border-t border-slate-100 pt-3 text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">
                <strong className="block text-slate-700 dark:text-slate-200">
                  Đặc trưng huấn luyện LightGBM:
                </strong>
                <ul className="mt-1.5 list-inside list-disc space-y-1">
                  {fb.features_used.map((f) => (
                    <li key={f}>{f}</li>
                  ))}
                </ul>
              </div>
            </SIAPanel>

            <SIAPanel
              title="Đối chứng Độ chính xác Backtest Cuốn chiếu 13 Tuần"
              subtitle="So sánh sai số MAE, WAPE và độ lệch Bias giữa 4 phương pháp"
              className="col-span-12 @5xl:col-span-7"
            >
              <SIAPaginatedSection rows={fb.model_comparison} pageSize={10}>
                {(pageModels, startIdx) => (
                  <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
                    <table className="w-full text-xs">
                      <thead>
                        <tr className="border-b border-slate-200 text-slate-600 dark:border-slate-800">
                          <th className="text-start">Phương pháp dự báo</th>
                          <th className="text-end">Số tuần</th>
                          <th className="text-end">MAE</th>
                          <th className="text-end">WAPE</th>
                          <th className="text-end">Bias</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                        {pageModels.map((m, idx) => (
                          <tr key={m.model_code}>
                            <td className="min-w-44 font-semibold">
                              <span className="me-1.5">{m.model_label}</span>
                              {startIdx + idx === 0 && (
                                <Badge color="success" size="sm">
                                  Tối ưu nhất
                                </Badge>
                              )}
                            </td>
                            <td className="text-end whitespace-nowrap tabular-nums">
                              {m.backtest_weeks} tuần
                            </td>
                            <td className="text-end whitespace-nowrap tabular-nums">
                              {formatNum(m.mae, 1)}
                            </td>
                            <td className="text-end font-bold whitespace-nowrap tabular-nums text-brand-600 dark:text-brand-400">
                              {formatPct(m.wape_pct)}
                            </td>
                            <td className="text-end whitespace-nowrap tabular-nums">
                              {formatPct(m.bias_pct, true)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </SIAPaginatedSection>

              {data.abc_accuracy.length > 0 && (
                <div className="mt-5 border-t border-slate-100 pt-4 dark:border-slate-800">
                  <h4 className="mb-2 text-xs font-semibold text-slate-800 dark:text-white">
                    Độ chính xác WAPE theo Phân nhóm ABC
                  </h4>
                  <SmartBIBarChart
                    data={
                      data.abc_accuracy as unknown as Record<string, unknown>[]
                    }
                    xKey="abc_class"
                    isCurrency={false}
                    height={190}
                    series={[
                      {
                        key: "ai_wape_pct",
                        name: "WAPE Mô hình SIA-Lite (%)",
                        color: "#4F46E5",
                      },
                      {
                        key: "baseline_wape_pct",
                        name: "WAPE Baseline TB 4 tuần (%)",
                        color: "#94A3B8",
                      },
                    ]}
                  />
                </div>
              )}
            </SIAPanel>
          </div>

          {/* FC-07: Weekly Forecast Table + Planner Override */}
          <SIAPanel
            title="Chi tiết Dự báo 8 Tuần tới & Điều chỉnh Kế hoạch"
            subtitle="Lưu đồng thời bản gốc của máy và bản điều chỉnh tay; bản điều chỉnh được ưu tiên dùng để tính Đề xuất đặt hàng"
          >
            {editingWeek && (
              <form
                onSubmit={(e) => void handleSaveOverride(e)}
                className="mb-5 grid grid-cols-1 gap-3 rounded-xl border border-indigo-200/90 bg-indigo-50/50 p-4 sm:grid-cols-4 dark:border-indigo-500/30 dark:bg-indigo-500/10"
              >
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                    Tuần bắt đầu {editingWeek.week_start}
                  </label>
                  <SIASelect
                    value={adjMode}
                    aria-label="Chế độ điều chỉnh dự báo"
                    onChange={(e) =>
                      setAdjMode(e.target.value as "abs" | "pct")
                    }
                    className="h-9 w-full rounded-lg border border-slate-200 bg-white px-2.5 text-xs dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                  >
                    <option value="abs">Nhập số lượng tuyệt đối</option>
                    <option value="pct">Điều chỉnh theo tỷ lệ %</option>
                  </SIASelect>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                    {adjMode === "abs"
                      ? "Số lượng mới"
                      : "Tỷ lệ tăng hoặc giảm %"}
                  </label>
                  <input
                    type="number"
                    step="0.1"
                    required
                    value={adjVal}
                    onChange={(e) => setAdjVal(e.target.value)}
                    className="h-9 w-full rounded-lg border border-slate-200 bg-white px-3 text-xs tabular-nums dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                    Lý do điều chỉnh
                  </label>
                  <input
                    type="text"
                    required
                    placeholder="VD: Chạy khuyến mãi cuối tuần tại CH01"
                    value={adjReason}
                    onChange={(e) => setAdjReason(e.target.value)}
                    className="h-9 w-full rounded-lg border border-slate-200 bg-white px-3 text-xs dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                  />
                </div>
                <div className="flex items-end gap-2">
                  <Button type="submit" size="sm" className="h-9 flex-1">
                    Lưu điều chỉnh
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className="h-9"
                    onClick={() => setEditingWeek(null)}
                  >
                    Hủy
                  </Button>
                </div>
              </form>
            )}

            <SIAPaginatedSection rows={fb.forecast} pageSize={10}>
              {(pageForecast) => (
                <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="border-b border-slate-200 text-slate-600 dark:border-slate-800">
                        <th className="text-start">Tuần bắt đầu</th>
                        <th className="text-end">P10 Thấp</th>
                        <th className="text-end">Dự báo gốc P50</th>
                        <th className="text-end">Dự báo áp dụng</th>
                        <th className="text-end">P90 Cao</th>
                        <th className="text-start">Ghi chú / Lý do</th>
                        {data.can_adjust && (
                          <th className="text-end">Thao tác</th>
                        )}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                      {pageForecast.map((row) => (
                        <tr key={row.week_start}>
                          <td className="font-semibold whitespace-nowrap tabular-nums">
                            <span className="me-1.5">
                              {formatFullDate(row.week_start)}
                            </span>
                            {row.is_holiday_week && (
                              <Badge color="warning" size="sm">
                                Tuần lễ
                              </Badge>
                            )}
                          </td>
                          <td className="text-end whitespace-nowrap tabular-nums">
                            {formatNum(row.p10, 1)}
                          </td>
                          <td className="text-end whitespace-nowrap tabular-nums">
                            {formatNum(row.original_p50, 1)}
                          </td>
                          <td className="text-end font-bold whitespace-nowrap tabular-nums text-brand-600 dark:text-brand-400">
                            <span className="me-1.5">{formatNum(row.p50, 1)}</span>
                            {row.is_overridden && (
                              <Badge color="warning" size="sm">
                                Đã điều chỉnh
                              </Badge>
                            )}
                          </td>
                          <td className="text-end whitespace-nowrap tabular-nums">
                            {formatNum(row.p90, 1)}
                          </td>
                          <td className="min-w-44">
                            {row.override_reason || "Theo mô hình tự động"}
                          </td>
                          {data.can_adjust && (
                            <td className="text-end whitespace-nowrap">
                              <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                className="h-7 px-2.5 text-[11px]"
                                onClick={() => {
                                  setEditingWeek(row);
                                  setAdjMode("abs");
                                  setAdjVal(String(row.p50));
                                  setAdjReason(row.override_reason || "");
                                }}
                              >
                                Điều chỉnh
                              </Button>
                            </td>
                          )}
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

interface ProposalItem {
  id: number;
  code: string;
  location_code: string;
  location_name: string;
  sku: string;
  product_name: string;
  supplier_code: string;
  supplier_name: string;
  abc_xyz: string;
  service_level_pct: number;
  current_stock: number;
  in_transit_qty: number;
  avg_daily_demand: number;
  lead_time_days: number;
  safety_stock: number;
  rop: number;
  target_stock: number;
  raw_needed_qty: number;
  moq: number;
  pack_size: number;
  suggested_qty: number;
  adjusted_qty: number | null;
  final_qty: number;
  unit_cost: number;
  total_value: number;
  expected_arrival_date: string | null;
  urgency: string;
  rounding_note: string;
  formula_note: string;
  planner_reason: string;
  extreme_change_flag: boolean;
  status: string;
  status_label: string;
  manager_reason: string;
  history: { at: string; actor: string; note: string }[];
}

interface ReplenishmentPayload {
  ai_badge: string;
  capabilities: {
    can_edit_proposals: boolean;
    can_approve_proposals: boolean;
  };
  summary: {
    total_lines: number;
    total_value: number;
    draft_count: number;
    pending_count: number;
    approved_count: number;
    rejected_count: number;
  };
  suppliers: { code: string; name: string }[];
  proposals: ProposalItem[];
  policy_simulation: {
    evaluation_weeks: number;
    manual_baseline: {
      stockout_rate_pct: number;
      avg_inventory_value: number;
      estimated_lost_revenue: number;
    };
    sia_lite_policy: {
      stockout_rate_pct: number;
      avg_inventory_value: number;
      estimated_lost_revenue: number;
    };
    stockout_reduction_pct_pt: number;
    lost_revenue_saved: number;
    disclaimer: string;
  };
}

/**
 * SCR-06: Đề xuất Đặt hàng & Luồng Phê duyệt 1 cấp (M06: RP-01..RP-06, UC-05, Mục 13.2)
 */
export function SIAReplenishmentPage() {
  const { session, filters, siaData, refreshWorkspace } = useSmartBI();
  const [supplierFilter, setSupplierFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const replUrl = `/api/sia/replenishment/?${buildQueryString({
    supplier: supplierFilter,
    status: statusFilter,
  })}`;
  const [data, setData] = useState<ReplenishmentPayload | null>(() =>
    peekApiCache<ReplenishmentPayload>(replUrl),
  );
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [editItem, setEditItem] = useState<ProposalItem | null>(null);
  const [editQty, setEditQty] = useState("");
  const [editReason, setEditReason] = useState("");
  const [rejectReason, setRejectReason] = useState("");
  const [showRejectBox, setShowRejectBox] = useState(false);
  const [notice, setNotice] = useState("");
  const [err, setErr] = useState("");

  const loadData = useCallback(() => {
    const cached = peekApiCache<ReplenishmentPayload>(replUrl);
    if (cached) {
      setData(cached);
      return;
    }
    apiGet<ReplenishmentPayload>(replUrl)
      .then(setData)
      .catch((e: unknown) =>
        setErr(e instanceof Error ? e.message : "Lỗi tải đề xuất đặt hàng."),
      );
  }, [replUrl]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  if (session?.sia_role === "STORE_MANAGER") {
    return <Navigate to="/" replace />;
  }

  const handleSaveQty = async (e: FormEvent) => {
    e.preventDefault();
    if (!editItem || !session?.csrf_token) return;
    setErr("");
    setNotice("");
    try {
      const res = await apiPost<{
        final_qty: number;
        rounding_note: string;
        extreme_change_flag: boolean;
      }>("/api/sia/replenishment/", session.csrf_token, {
        action: "adjust_qty",
        id: editItem.id,
        qty: Number(editQty),
        reason: editReason,
      });
      setNotice(
        `Đã cập nhật ${editItem.sku} (${editItem.location_code}): SL chốt = ${res.final_qty} đv (${res.rounding_note}).`,
      );
      setEditItem(null);
      setEditReason("");
      loadData();
    } catch (eObj: unknown) {
      setErr(eObj instanceof Error ? eObj.message : "Cập nhật thất bại.");
    }
  };

  const runWorkflow = async (
    action: "submit_approval" | "approve" | "reject",
    reason = "",
  ) => {
    if (!session?.csrf_token) return;
    setErr("");
    setNotice("");
    try {
      const res = await apiPost<{
        submitted_count?: number;
        updated_count?: number;
      }>("/api/sia/replenishment/", session.csrf_token, {
        action,
        reason,
      });
      const cnt = res.submitted_count ?? res.updated_count ?? 0;
      setNotice(
        action === "submit_approval"
          ? `Đã gửi ${cnt} dòng đề xuất sang trạng thái Chờ Quản lý phê duyệt.`
          : action === "approve"
            ? `Đã phê duyệt thành công ${cnt} dòng đề xuất đặt hàng.`
            : `Đã từ chối ${cnt} dòng đề xuất kèm lý do phản hồi cho Nhân viên kế hoạch.`,
      );
      setShowRejectBox(false);
      setRejectReason("");
      loadData();
      refreshWorkspace();
    } catch (eObj: unknown) {
      setErr(eObj instanceof Error ? eObj.message : "Thao tác thất bại.");
    }
  };

  const effStart = filters.start_date || siaData?.meta.start_date || "";
  const effEnd = filters.end_date || siaData?.meta.end_date || "";
  const exportPoHref = `/api/sia/replenishment/?${buildQueryString({
    preset: filters.preset === "custom" ? "" : filters.preset,
    location: filters.location,
    supplier: supplierFilter,
    status: statusFilter,
    start_date: effStart,
    end_date: effEnd,
    export: "xlsx",
  })}`;
  const exportPoFile = buildExportFilename(
    "SIA_Lite_De_Xuat_Dat_Hang_NCC",
    {
      startDate: effStart,
      endDate: effEnd,
      location: filters.location,
      supplier: supplierFilter,
    },
    "xlsx",
  );

  return (
    <>
      <PageMeta
        title="Đề xuất Đặt hàng & Phê duyệt | SIA-Lite"
        description="Tính Tồn kho an toàn SS, Điểm đặt hàng lại ROP, làm tròn MOQ & bội số đóng gói, luồng duyệt 1 cấp"
      />
      <SIAPageHeader
        title="Đề xuất đặt hàng"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {data?.capabilities.can_edit_proposals && (
              <Button
                type="button"
                size="sm"
                onClick={() => void runWorkflow("submit_approval")}
              >
                Gửi duyệt Nháp ({data.summary.draft_count})
              </Button>
            )}
            {data?.capabilities.can_approve_proposals &&
              data.summary.pending_count > 0 && (
                <>
                  <Button
                    type="button"
                    size="sm"
                    onClick={() => void runWorkflow("approve")}
                  >
                    Phê duyệt ({data.summary.pending_count})
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => setShowRejectBox((v) => !v)}
                  >
                    Từ chối kèm lý do
                  </Button>
                </>
              )}
            <ExcelExportLink
              href={exportPoHref}
              downloadName={exportPoFile}
              label="Xuất Excel Đơn hàng NCC"
            />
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

      {showRejectBox && (
        <div className="mb-5 flex flex-wrap items-center gap-2 rounded-xl border border-rose-200 bg-rose-50/70 p-4 dark:border-rose-500/30 dark:bg-rose-500/10">
          <input
            type="text"
            value={rejectReason}
            onChange={(e) => setRejectReason(e.target.value)}
            placeholder="Nhập lý do từ chối để Nhân viên kế hoạch rà soát lại..."
            className="h-9 min-w-64 flex-1 rounded-lg border border-rose-200 bg-white px-3 text-xs dark:border-slate-700 dark:bg-slate-900 dark:text-white"
          />
          <Button
            type="button"
            variant="destructive"
            size="sm"
            onClick={() => void runWorkflow("reject", rejectReason)}
          >
            Xác nhận Từ chối
          </Button>
        </div>
      )}

      {!data && !err && <SIASkeletonDashboard />}

      {data && (
        <div className="space-y-6">
          {/* Summary + Filters */}
          <div className="grid auto-rows-fr grid-cols-1 gap-4 @sm:grid-cols-2 @5xl:grid-cols-4">
            <SIAKpiCard
              label="Tổng giá trị đề xuất đặt hàng"
              value={formatVnd(data.summary.total_value, true)}
              subtext={`${data.summary.total_lines} dòng sản phẩm cần bổ sung`}
            />
            <div className="flex flex-col justify-between rounded-xl border border-slate-200/90 bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)] dark:border-slate-800/90 dark:bg-[#131C2E]">
              <span className="text-xs font-medium text-slate-500 dark:text-slate-400">
                Luồng trạng thái phê duyệt
              </span>
              <div className="mt-2.5 flex flex-wrap gap-1.5">
                <Badge color="light" size="sm">
                  Nháp: {data.summary.draft_count}
                </Badge>
                <Badge color="warning" size="sm">
                  Chờ duyệt: {data.summary.pending_count}
                </Badge>
                <Badge color="success" size="sm">
                  Đã duyệt: {data.summary.approved_count}
                </Badge>
              </div>
              <span className="mt-2.5 border-t border-slate-100 pt-2 text-[11.5px] tabular-nums text-slate-500 dark:border-slate-800/80 dark:text-slate-400">
                Từ chối: {data.summary.rejected_count} dòng
              </span>
            </div>
            <div className="flex flex-col justify-between rounded-xl border border-slate-200/90 bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)] dark:border-slate-800/90 dark:bg-[#131C2E]">
              <label className="block text-xs font-medium text-slate-500 dark:text-slate-400">
                Lọc theo Nhà cung cấp
              </label>
              <SIASelect
                value={supplierFilter}
                aria-label="Lọc theo Nhà cung cấp"
                onChange={(e) => setSupplierFilter(e.target.value)}
                className="mt-2 h-9 w-full rounded-lg border border-slate-200 bg-slate-50/70 px-3 text-xs font-medium text-slate-800 focus:bg-white dark:border-slate-700 dark:bg-slate-900 dark:text-white"
              >
                <option value="">Tất cả Nhà cung cấp</option>
                {data.suppliers.map((s) => (
                  <option key={s.code} value={s.code}>
                    {s.code} — {s.name}
                  </option>
                ))}
              </SIASelect>
            </div>
            <div className="flex flex-col justify-between rounded-xl border border-slate-200/90 bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)] dark:border-slate-800/90 dark:bg-[#131C2E]">
              <label className="block text-xs font-medium text-slate-500 dark:text-slate-400">
                Lọc theo Trạng thái duyệt
              </label>
              <SIASelect
                value={statusFilter}
                aria-label="Lọc theo Trạng thái duyệt"
                onChange={(e) => setStatusFilter(e.target.value)}
                className="mt-2 h-9 w-full rounded-lg border border-slate-200 bg-slate-50/70 px-3 text-xs font-medium text-slate-800 focus:bg-white dark:border-slate-700 dark:bg-slate-900 dark:text-white"
              >
                <option value="">Tất cả trạng thái</option>
                <option value="DRAFT">Nháp</option>
                <option value="PENDING">Chờ duyệt</option>
                <option value="APPROVED">Đã duyệt</option>
                <option value="REJECTED">Từ chối</option>
              </SIASelect>
            </div>
          </div>

          {/* Planner Quantity Edit Box */}
          {editItem && (
            <form
              onSubmit={(e) => void handleSaveQty(e)}
              className="grid grid-cols-1 gap-3 rounded-xl border border-indigo-200/90 bg-indigo-50/50 p-4 sm:grid-cols-4 dark:border-indigo-500/30 dark:bg-indigo-500/10"
            >
              <div>
                <span className="block text-xs font-bold text-slate-900 dark:text-white">
                  {editItem.sku} tại {editItem.location_code}
                </span>
                <span className="text-[11px] tabular-nums text-slate-500 dark:text-slate-400">
                  Đề xuất gốc: {editItem.suggested_qty} · MOQ {editItem.moq} ·
                  Bội số {editItem.pack_size}
                </span>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                  Số lượng muốn đặt
                </label>
                <input
                  type="number"
                  min={0}
                  required
                  value={editQty}
                  onChange={(e) => setEditQty(e.target.value)}
                  className="h-9 w-full rounded-lg border border-slate-200 bg-white px-3 text-xs tabular-nums dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                  Lý do điều chỉnh
                </label>
                <input
                  type="text"
                  required
                  value={editReason}
                  onChange={(e) => setEditReason(e.target.value)}
                  placeholder="Nhập lý do điều chỉnh số lượng..."
                  className="h-9 w-full rounded-lg border border-slate-200 bg-white px-3 text-xs dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                />
              </div>
              <div className="flex items-end gap-2">
                <Button type="submit" size="sm" className="h-9 flex-1">
                  Làm tròn & Lưu
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className="h-9"
                  onClick={() => setEditItem(null)}
                >
                  Đóng
                </Button>
              </div>
            </form>
          )}

          {/* Proposals Table */}
          <SIAPanel
            title="Danh sách Đề xuất Đặt hàng"
            subtitle="Nhấp vào từng dòng để xem giải trình công thức SS, ROP, MOQ và lịch sử phê duyệt"
          >
            <SIAPaginatedSection rows={data.proposals} pageSize={10}>
              {(pageProposals) => (
                <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="border-b border-slate-200 text-slate-600 dark:border-slate-800">
                        <th className="text-start">CH · NCC</th>
                        <th className="text-start">Mã SKU & Sản phẩm</th>
                        <th className="text-end">Tồn + Đang về</th>
                        <th className="text-end">SS / ROP</th>
                        <th className="text-end">SL chốt đặt</th>
                        <th className="text-end">Thành tiền</th>
                        <th className="text-center">Khẩn cấp</th>
                        <th className="text-center">Trạng thái</th>
                        {data.capabilities.can_edit_proposals && (
                          <th className="text-end">Sửa</th>
                        )}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                      {pageProposals.map((rp) => (
                    <Fragment key={rp.id}>
                      <tr
                        onClick={() =>
                          setExpandedId(expandedId === rp.id ? null : rp.id)
                        }
                        className="cursor-pointer transition-colors hover:bg-slate-50 dark:hover:bg-slate-800/40"
                      >
                        <td className="font-mono text-[11px] font-semibold whitespace-nowrap">
                          {rp.location_code} · {rp.supplier_code}
                        </td>
                        <td className="max-w-[180px] text-[11.5px]">
                          <strong className="font-mono">{rp.sku}</strong> —{" "}
                          <span className="me-1">{rp.product_name}</span>
                          <Badge color="light" size="sm">
                            {rp.abc_xyz}
                          </Badge>
                        </td>
                        <td className="text-end whitespace-nowrap tabular-nums">
                          {formatNum(rp.current_stock, 0)} +{" "}
                          {formatNum(rp.in_transit_qty, 0)}
                        </td>
                        <td className="text-end whitespace-nowrap tabular-nums">
                          {formatNum(rp.safety_stock, 0)} /{" "}
                          <strong>{formatNum(rp.rop, 0)}</strong>
                        </td>
                        <td className="text-end font-bold whitespace-nowrap tabular-nums text-brand-600 dark:text-brand-400">
                          {formatNum(rp.final_qty, 0)}
                          {rp.extreme_change_flag && (
                            <span className="ms-1 text-[10px] text-rose-500">
                              Lệch lớn
                            </span>
                          )}
                        </td>
                        <td className="text-end font-semibold whitespace-nowrap tabular-nums">
                          {formatVnd(rp.total_value, true)}
                        </td>
                        <td className="text-center whitespace-nowrap">
                          <Badge
                            size="sm"
                            color={
                              rp.urgency === "CRITICAL" || rp.urgency === "HIGH"
                                ? "error"
                                : rp.urgency === "MEDIUM"
                                  ? "warning"
                                  : "info"
                            }
                          >
                            {formatViEnum(rp.urgency)}
                          </Badge>
                        </td>
                        <td className="text-center whitespace-nowrap">
                          <Badge
                            size="sm"
                            color={
                              rp.status === "APPROVED"
                                ? "success"
                                : rp.status === "PENDING"
                                  ? "warning"
                                  : rp.status === "REJECTED"
                                    ? "error"
                                    : "light"
                            }
                          >
                            {rp.status_label}
                          </Badge>
                        </td>
                        {data.capabilities.can_edit_proposals && (
                          <td
                            className="text-end whitespace-nowrap"
                            onClick={(ev) => ev.stopPropagation()}
                          >
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              className="h-7 px-2.5 text-[11px]"
                              onClick={() => {
                                setEditItem(rp);
                                setEditQty(String(rp.final_qty));
                                setEditReason(rp.planner_reason || "");
                              }}
                            >
                              Sửa SL
                            </Button>
                          </td>
                        )}
                      </tr>
                      {expandedId === rp.id && (
                        <tr className="bg-slate-50/90 dark:bg-slate-800/35">
                          <td colSpan={9} className="p-4 text-xs">
                            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                              <div>
                                <strong className="text-slate-900 dark:text-white">
                                  Giải trình công thức tính toán:
                                </strong>
                                <p className="mt-1 leading-relaxed text-slate-600 dark:text-slate-300">
                                  {rp.formula_note}
                                </p>
                                <p className="mt-1.5 font-semibold tabular-nums text-brand-600 dark:text-brand-400">
                                  Cần thô: {formatNum(rp.raw_needed_qty, 0)} ·{" "}
                                  Quy tắc đóng gói: {rp.rounding_note} · MOQ{" "}
                                  {rp.moq} · Bội số {rp.pack_size} · Ngày về dự
                                  kiến{" "}
                                  {formatFullDate(rp.expected_arrival_date)}
                                </p>
                              </div>
                              <div>
                                <strong className="text-slate-900 dark:text-white">
                                  Lịch sử thay đổi & phê duyệt:
                                </strong>
                                <ul className="mt-1 space-y-1 text-slate-600 dark:text-slate-300">
                                  {rp.history.map((h, i) => (
                                    <li key={i}>
                                      <span className="font-mono text-[11px] opacity-80">
                                        {h.at}
                                      </span>{" "}
                                      <strong>{h.actor}:</strong> {h.note}
                                    </li>
                                  ))}
                                </ul>
                              </div>
                            </div>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  ))}
                    </tbody>
                  </table>
                </div>
              )}
            </SIAPaginatedSection>
          </SIAPanel>

          {/* Section 13.2: 13-Week Policy Counterfactual Simulation */}
          <SIAPanel
            title="Mô phỏng Kiểm chứng Hiệu quả Chính sách Đặt hàng 13 Tuần"
            subtitle={data.policy_simulation.disclaimer}
          >
            <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
              <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-4 dark:border-slate-700/80 dark:bg-slate-800/40">
                <span className="text-xs font-semibold text-slate-500 dark:text-slate-400">
                  Chính sách Thủ công · Trung bình 4 tuần
                </span>
                <p className="mt-2.5 text-sm tabular-nums text-slate-800 dark:text-slate-100">
                  Tỷ lệ hết hàng:{" "}
                  <strong>
                    {formatPct(
                      data.policy_simulation.manual_baseline.stockout_rate_pct,
                    )}
                  </strong>
                </p>
                <p className="mt-1 text-sm tabular-nums text-slate-800 dark:text-slate-100">
                  Tồn bình quân:{" "}
                  <strong>
                    {formatVnd(
                      data.policy_simulation.manual_baseline
                        .avg_inventory_value,
                      true,
                    )}
                  </strong>
                </p>
                <p className="mt-1 text-sm tabular-nums text-rose-600 dark:text-rose-400">
                  Doanh thu mất ước tính:{" "}
                  <strong>
                    {formatVnd(
                      data.policy_simulation.manual_baseline
                        .estimated_lost_revenue,
                      true,
                    )}
                  </strong>
                </p>
              </div>

              <div className="rounded-xl border border-emerald-200/90 bg-emerald-50/50 p-4 dark:border-emerald-500/30 dark:bg-emerald-500/10">
                <span className="text-xs font-semibold text-emerald-700 dark:text-emerald-300">
                  Chính sách Đề xuất Tự động SIA-Lite
                </span>
                <p className="mt-2.5 text-sm tabular-nums text-slate-800 dark:text-slate-100">
                  Tỷ lệ hết hàng:{" "}
                  <strong className="text-emerald-700 dark:text-emerald-300">
                    {formatPct(
                      data.policy_simulation.sia_lite_policy.stockout_rate_pct,
                    )}
                  </strong>
                </p>
                <p className="mt-1 text-sm tabular-nums text-slate-800 dark:text-slate-100">
                  Tồn bình quân:{" "}
                  <strong>
                    {formatVnd(
                      data.policy_simulation.sia_lite_policy
                        .avg_inventory_value,
                      true,
                    )}
                  </strong>
                </p>
                <p className="mt-1 text-sm tabular-nums text-emerald-700 dark:text-emerald-300">
                  Doanh thu mất ước tính:{" "}
                  <strong>
                    {formatVnd(
                      data.policy_simulation.sia_lite_policy
                        .estimated_lost_revenue,
                      true,
                    )}
                  </strong>
                </p>
              </div>

              <div className="flex flex-col justify-center rounded-xl border border-indigo-200/90 bg-indigo-50/50 p-4 dark:border-indigo-500/30 dark:bg-indigo-500/10">
                <span className="text-xs font-semibold text-indigo-700 dark:text-indigo-300">
                  Mức cải thiện đạt được
                </span>
                <h4 className="mt-1.5 text-xl font-bold tabular-nums text-indigo-600 dark:text-indigo-300">
                  Giảm {data.policy_simulation.stockout_reduction_pct_pt} điểm %
                  hết hàng
                </h4>
                <p className="mt-1.5 text-xs tabular-nums text-slate-600 dark:text-slate-300">
                  Giảm thất thoát doanh thu ước tính:{" "}
                  <strong className="text-slate-900 dark:text-white">
                    {formatVnd(data.policy_simulation.lost_revenue_saved, true)}
                  </strong>
                </p>
              </div>
            </div>
          </SIAPanel>
        </div>
      )}
    </>
  );
}

interface ABCXYZPayload {
  ai_badge: string;
  matrix_cells: {
    cell: string;
    abc: string;
    xyz: string;
    sku_count: number;
    revenue_share_pct: number;
    inventory_share_pct: number;
    sample_skus: string[];
    policy: string;
    tone: "success" | "info" | "warning" | "light" | "error";
  }[];
  items: {
    sku: string;
    product_name: string;
    category: string;
    abc_class: string;
    xyz_class: string;
    abc_xyz: string;
    cv: number;
    net_revenue: number;
    revenue_share_pct: number;
    cumulative_share_pct: number;
    ending_units: number;
    ending_inventory_value: number;
    policy_recommendation: string;
  }[];
}

/**
 * SCR-08: Phân loại Ma trận 9 ô ABC/XYZ (M08: SEG-01, SEG-02)
 */
export function SIAABCXYZPage() {
  const { session, filters } = useSmartBI();
  const abcUrl = `/api/sia/abc-xyz/?${buildQueryString({ location: filters.location })}`;
  const [data, setData] = useState<ABCXYZPayload | null>(() =>
    peekApiCache<ABCXYZPayload>(abcUrl),
  );
  const [selectedCell, setSelectedCell] = useState("");

  useEffect(() => {
    const cached = peekApiCache<ABCXYZPayload>(abcUrl);
    if (cached) {
      setData(cached);
      return;
    }
    apiGet<ABCXYZPayload>(abcUrl)
      .then(setData)
      .catch(() => {});
  }, [abcUrl]);

  if (session?.sia_role === "STORE_MANAGER") {
    return <Navigate to="/" replace />;
  }

  const filteredItems =
    data?.items.filter((x) => !selectedCell || x.abc_xyz === selectedCell) ||
    [];

  return (
    <>
      <PageMeta
        title="Phân loại Ma trận ABC/XYZ | SIA-Lite"
        description="Ma trận 9 ô kết hợp giá trị doanh thu ABC và độ biến động nhu cầu XYZ kèm chính sách tồn kho"
      />
      <SIAPageHeader title="Phân nhóm hàng hóa ABC / XYZ" />

      {!data && <SIASkeletonDashboard />}

      {data && (
        <div className="space-y-6">
          {/* 9-Box Grid */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            {data.matrix_cells.map((cell) => {
              const active = selectedCell === cell.cell;
              return (
                <button
                  key={cell.cell}
                  type="button"
                  onClick={() => setSelectedCell(active ? "" : cell.cell)}
                  className={`rounded-xl border p-5 text-start shadow-[0_1px_2px_rgba(15,23,42,0.04)] transition ${
                    active
                      ? "border-brand-500 bg-indigo-50/50 ring-2 ring-brand-500/20 dark:border-brand-400 dark:bg-indigo-500/12"
                      : "border-slate-200/90 bg-white hover:border-slate-300 dark:border-slate-800/90 dark:bg-[#131C2E] dark:hover:border-slate-700"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-lg font-bold tracking-tight text-slate-900 dark:text-white">
                      Nhóm {cell.cell}
                    </span>
                    <Badge color={cell.tone} size="sm">
                      {cell.sku_count} SKU · {cell.revenue_share_pct}% DT
                    </Badge>
                  </div>
                  <p className="mt-2.5 text-xs leading-relaxed text-slate-600 dark:text-slate-300">
                    {cell.policy}
                  </p>
                  <p className="mt-2.5 border-t border-slate-100 pt-2 text-[11px] tabular-nums text-slate-400 dark:border-slate-800/80">
                    Tỷ trọng vốn tồn: {cell.inventory_share_pct}% ·{" "}
                    {cell.sample_skus.join(", ") || "Không có SKU"}
                  </p>
                </button>
              );
            })}
          </div>

          <SIAPanel
            title={`Chi tiết Phân loại từng SKU${selectedCell ? ` — Đang lọc ô ${selectedCell}` : ""}`}
            action={
              selectedCell ? (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setSelectedCell("")}
                >
                  Bỏ lọc ô {selectedCell}
                </Button>
              ) : undefined
            }
          >
            <SIAPaginatedSection rows={filteredItems} pageSize={10}>
              {(pageAbcItems) => (
                <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="border-b border-slate-200 text-slate-600 dark:border-slate-800">
                        <th className="text-start">Mã SKU</th>
                        <th className="text-start">Sản phẩm</th>
                        <th className="text-start">Ngành hàng</th>
                        <th className="text-center">Ô ABC/XYZ</th>
                        <th className="text-end">Hệ số CV</th>
                        <th className="text-end">Doanh thu thuần</th>
                        <th className="text-end">Tích lũy %</th>
                        <th className="text-start">Gợi ý Chính sách</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                      {pageAbcItems.map((item) => (
                        <tr key={item.sku}>
                          <td className="font-mono font-semibold whitespace-nowrap">
                            {item.sku}
                          </td>
                          <td className="max-w-[180px] font-medium">
                            {item.product_name}
                          </td>
                          <td className="whitespace-nowrap">{item.category}</td>
                          <td className="text-center whitespace-nowrap">
                            <Badge color="info" size="sm">
                              {item.abc_xyz}
                            </Badge>
                          </td>
                          <td className="text-end whitespace-nowrap tabular-nums">
                            {item.cv.toFixed(2)}
                          </td>
                          <td className="text-end font-semibold whitespace-nowrap tabular-nums">
                            {formatVnd(item.net_revenue, true)}
                          </td>
                          <td className="text-end whitespace-nowrap tabular-nums">
                            {formatPct(item.cumulative_share_pct)}
                          </td>
                          <td className="max-w-[260px] text-[11.5px] leading-snug">{item.policy_recommendation}</td>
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

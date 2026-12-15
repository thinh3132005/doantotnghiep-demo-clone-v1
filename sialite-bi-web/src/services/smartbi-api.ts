export interface SessionPayload {
  authenticated: boolean;
  username: string | null;
  full_name?: string;
  email?: string;
  phone?: string;
  department?: string;
  csrf_token: string;
  profiles: string[];
  areas: string[];
  analytics_access?: boolean;
  analytics_manage_access?: boolean;
  stock_access?: boolean;
  sia_role?: "ADMIN" | "MANAGER" | "PLANNER" | "STORE_MANAGER" | null;
  sia_role_label?: string;
  hide_cost_profit?: boolean;
  can_view_forecast?: boolean;
  can_adjust_forecast?: boolean;
  can_edit_proposals?: boolean;
  can_approve_proposals?: boolean;
  can_view_abc_xyz?: boolean;
  can_use_assistant?: boolean;
  can_manage_system?: boolean;
  permitted_store_codes?: string[];
}

export interface FilterState {
  preset?: string;
  location: string;
  category: string;
  source_kind: string;
  start_date: string;
  end_date: string;
}

export interface SIADashboardPayload {
  meta: {
    last_updated_label: string;
    revision?: string;
    source_kind: string;
    source_label: string;
    start_date: string;
    end_date: string;
    period_days: number;
    selected_location: string;
    category: string;
    drill_category: string;
    locations: { code: string; name: string }[];
    categories: string[];
    source_kinds: { code: string; label: string }[];
  };
  capabilities: {
    sia_role: string;
    sia_role_label: string;
    hide_cost_profit: boolean;
    can_view_forecast: boolean;
    can_adjust_forecast: boolean;
    can_edit_proposals: boolean;
    can_approve_proposals: boolean;
    can_view_abc_xyz: boolean;
    can_use_assistant: boolean;
    can_manage_system: boolean;
    permitted_store_codes: string[];
  };
  quality?: {
    days: number;
    current: number;
    previous: number;
    comparable: boolean;
    daily_comparison?: {
      stores: string[];
      current_days: number;
      previous_days: number;
      current_avg: number;
      previous_avg: number;
      change: number;
    } | null;
    returns: number;
    gap_count: number;
    inventory_gaps: string[];
  };
  expiry: {
    rows: {
      store: string;
      sku: string;
      product: string;
      snapshot: string;
      unit: string;
      qty: number;
      code: string | null;
      expiry: string | null;
      days: number | null;
    }[];
    soon: number;
    expired: number;
    untracked: number;
  };
  sales_kpis: {
    basket_size: number | null;
    discount_amount: number;
    net_revenue: number;
    net_revenue_pop_pct: number | null;
    net_revenue_yoy_pct: number | null;
    orders_count: number;
    orders_pop_pct: number | null;
    orders_yoy_pct: number | null;
    aov: number | null;
    aov_pop_pct: number | null;
    units_sold: number;
    units_pop_pct: number | null;
    gross_profit: number | null;
    gross_profit_pop_pct: number | null;
    gross_profit_yoy_pct: number | null;
    gross_margin_pct: number | null;
    cogs: number | null;
  };
  inventory_kpis: {
    ending_inventory_value: number | null;
    avg_inventory_value: number | null;
    ending_inventory_units: number;
    skus_in_stock: number;
    inventory_turnover: number | null;
    doh: number | null;
    stockout_rate_pct: number | null;
    stockout_pairs: number;
    stock_pairs: number;
    low_stock_count: number;
    dead_stock_count: number;
  };
  trend_series: {
    period: string;
    net_revenue: number;
    yoy_revenue: number | null;
    units_sold: number;
    inventory_value: number | null;
    inventory_units: number | null;
  }[];
  by_store: {
    location_code: string;
    location_name: string;
    net_revenue: number;
    gross_profit: number | null;
    orders: number;
    units_sold: number;
    closing_stock: number;
    inventory_value: number | null;
    growth_pct: number | null;
  }[];
  by_category: {
    category: string;
    net_revenue: number;
    gross_profit: number | null;
    units_sold: number;
    closing_stock: number;
    inventory_value: number | null;
  }[];
  sku_table: {
    sku: string;
    product_name: string;
    category: string;
    abc_xyz: string;
    net_revenue: number;
    gross_profit: number | null;
    gross_margin_pct: number | null;
    units_sold: number;
    closing_stock: number;
    inventory_value: number | null;
    doh: number | null;
    growth_pct: number | null;
  }[];
  top_skus: SIADashboardPayload["sku_table"];
  bottom_skus: SIADashboardPayload["sku_table"];
  top_stores: SIADashboardPayload["by_store"];
  heatmap: {
    months: string[];
    rows: {
      weekday: string;
      cells: { month: string; net_revenue: number }[];
    }[];
  };
  low_stock_skus: {
    location_code: string;
    sku: string;
    product_name: string;
    abc_xyz: string;
    current_stock: number;
    in_transit_qty: number;
    rop: number;
    safety_stock: number;
    days_until_stockout: number | null;
    suggested_qty: number;
    urgency: string;
  }[];
  dead_and_slow_stock: {
    sku: string;
    product_name: string;
    category: string;
    abc_xyz: string;
    closing_stock: number;
    inventory_value: number | null;
    doh: number | null;
    classification: string;
    is_dead_stock: boolean;
  }[];
  inventory_aging: {
    bucket: string;
    sku_count: number;
    units: number;
    value: number | null;
  }[];
  unread_alert_count: number;
  quick_alerts: {
    id: number;
    alert_type: string;
    severity: string;
    title: string;
    message: string;
    status: string;
    days_until_stockout: number | null;
    time_hm?: string;
    created_at: string;
    created_at_iso?: string;
  }[];
}

export type QuickNotificationItem = SIADashboardPayload["quick_alerts"][number];

export interface FilterMetadata {
  selected_location: string;
  category: string;
  source_kind: string;
  source_label: string;
  start_date: string;
  end_date: string;
  period_days: number;
  period_label: string;
  data_min_date: string | null;
  data_max_date: string | null;
  has_data: boolean;
  can_manage_data: boolean;
  options: {
    locations: { code: string; name: string }[];
    stores: { store_code: string; location_code: string; name: string }[];
    categories: string[];
    source_kinds: { code: string; label: string }[];
  };
}

export interface KpiSummary {
  period_days: number;
  latest_snapshot_date: string | null;
  gross_revenue: number;
  discount_amount: number;
  net_revenue: number;
  cogs: number;
  gross_profit: number;
  gross_margin_pct: number | null;
  valid_orders: number;
  units_sold: number;
  return_units: number;
  aov: number | null;
  return_rate_pct: number | null;
  ending_inventory_value: number;
  ending_inventory_units: number;
  avg_inventory_value: number;
  expiring_soon_units: number;
  inventory_turnover: number | null;
  dio: number | null;
  gmroi: number | null;
  sell_through_pct: number | null;
  stockout_rate_pct: number | null;
  revenue_growth_pct: number | null;
  profit_growth_pct: number | null;
  orders_growth_pct: number | null;
}

export interface DailyTrendRow {
  date: string;
  net_revenue: number;
  gross_profit: number;
  orders_count: number;
  units_sold: number;
  inventory_value: number;
  return_rate_pct: number | null;
  stockout_rate_pct: number | null;
}

export interface CategoryBreakdownRow {
  category: string;
  net_revenue: number;
  gross_profit: number;
  gross_margin_pct: number | null;
  units_sold: number;
  discount_amount: number;
  ending_inventory_value: number;
  ending_inventory_units?: number;
  expiring_soon_units?: number;
  revenue_share_pct: number | null;
  cumulative_share_pct: number | null;
  abc_class: string;
}

export interface StoreBreakdownRow {
  store_code: string;
  location_code: string;
  location_name: string;
  net_revenue: number;
  gross_profit: number;
  gross_margin_pct: number | null;
  orders_count: number;
  units_sold: number;
  ending_inventory_value: number;
  ending_inventory_units?: number;
}

export interface SkuMatrixItem {
  sku: string;
  product_name: string;
  category: string;
  units_sold: number;
  daily_units_sold: number;
  return_units: number;
  received_units?: number;
  net_revenue: number;
  cogs: number;
  gross_profit: number;
  gross_margin_pct: number | null;
  ending_inventory_units: number;
  ending_inventory_value: number;
  avg_inventory_value: number;
  expiring_soon_units: number;
  inventory_turnover: number | null;
  dio: number | null;
  gmroi: number | null;
  sell_through_pct: number | null;
  revenue_share_pct: number | null;
  cumulative_share_pct: number | null;
  abc_class: string;
  quadrant?: string;
  quadrant_label?: string;
}

export interface AnomalyItem {
  date: string;
  metric_name: string;
  actual_value: number;
  expected_value: number;
  anomaly_score: number;
  z_score: number;
  flagged_by_zscore: boolean;
  severity: "high" | "medium" | "low";
  explanation: string;
}

export interface WorkspacePayload {
  filters: FilterMetadata;
  kpis: KpiSummary;
  daily_trend: DailyTrendRow[];
  by_category: CategoryBreakdownRow[];
  by_store: StoreBreakdownRow[];
  sku_performance: SkuMatrixItem[];
  matrix: {
    velocity_threshold: number;
    inventory_threshold: number;
    quadrant_counts: Record<string, number>;
    items: SkuMatrixItem[];
  };
  recent_anomalies: AnomalyItem[];
  forecast_preview: {
    status: string;
    selected_model_label?: string;
    horizon_totals?: Record<string, number>;
    forecast: {
      date: string;
      predicted: number;
      lower_bound: number;
      upper_bound: number;
    }[];
  };
}

export interface AIInsightsPayload {
  filters: FilterMetadata;
  forecast: {
    status: string;
    message?: string;
    value_key?: string;
    observed_days: number;
    cutoff_date?: string;
    horizon: number;
    selected_model?: string;
    selected_model_label?: string;
    best_model?: string;
    residual_std?: number;
    horizon_totals?: Record<string, number>;
    model_comparison: {
      model_code: string;
      model_label: string;
      holdout_days: number;
      mae: number | null;
      rmse: number | null;
      wape_pct: number | null;
    }[];
    history: { date: string; actual: number }[];
    forecast: {
      date: string;
      predicted: number;
      lower_bound: number;
      upper_bound: number;
    }[];
    feature_attributions: {
      feature: string;
      impact: number;
      direction: "positive" | "negative";
    }[];
    seasonality: {
      overall_daily_mean: number;
      weekday_profile: {
        weekday: string;
        average: number;
        seasonal_index_pct: number | null;
      }[];
      change_points: { date: string; shift_pct: number; direction: string }[];
    } | null;
  };
  anomalies: {
    status: string;
    total_days: number;
    anomalies: AnomalyItem[];
    series_with_bounds: {
      date: string;
      actual_revenue: number;
      expected_revenue: number;
      anomaly_score: number;
      is_anomaly: boolean;
    }[];
    baseline_comparison: {
      isolation_forest_count: number;
      zscore_iqr_count?: number;
      overlap_count: number;
      agreement_pct?: number | null;
    };
  };
  clusters: {
    status: string;
    message?: string;
    selected_k: number;
    best_k?: number;
    silhouette_score?: number;
    davies_bouldin_index?: number;
    k_evaluations: { k: number; silhouette: number; davies_bouldin: number }[];
    clusters: {
      cluster_id: number;
      cluster_name: string;
      sku_count: number;
      strategy_hint: string;
      centroid: {
        net_revenue: number;
        gross_margin_pct: number;
        avg_inventory_value: number;
        inventory_turnover: number;
        gmroi: number;
        sell_through_pct: number;
      };
    }[];
    items: (SkuMatrixItem & {
      cluster_id: number;
      cluster_name: string;
      pca_x: number;
      pca_y: number;
    })[];
  };
  variance: {
    dimension: string;
    previous_total: number;
    current_total: number;
    total_delta: number;
    total_growth_pct: number | null;
    sum_contributions_check: number;
    drivers: {
      volume_effect: number;
      price_mix_effect: number;
      discount_effect: number;
    };
    contributions: {
      name: string;
      previous_value: number;
      current_value: number;
      delta: number;
      growth_pct: number | null;
      share_of_abs_delta_pct: number | null;
    }[];
    waterfall: {
      label: string;
      type: "total" | "increase" | "decrease";
      start: number;
      end: number;
      delta: number;
    }[];
    methodology_note: string;
  };
  model_runs: {
    id: number;
    task_type: string;
    model_name: string;
    model_version: string;
    source_kind: string;
    scope_summary: string;
    metrics: Record<string, number | null>;
    created_at: string;
  }[];
}

export interface ChartSpec {
  chart_type:
    "line" | "forecast_line" | "bar" | "donut" | "scatter" | "waterfall";
  title: string;
  unit?: string;
  x_key?: string;
  value_key?: string;
  x_label?: string;
  y_label?: string;
  series?: { key: string; name: string }[];
  data: Record<string, unknown>[];
}

export interface AssistantResponse {
  refused: boolean;
  tool_used: string | null;
  period?: string;
  source_label?: string;
  answer: string;
  chart_spec: ChartSpec | null;
  table: Record<string, unknown>[];
}

export interface SavedChartItem {
  id: number;
  title: string;
  question: string;
  chart_type: string;
  chart_spec: ChartSpec;
  source_kind: string;
  period_label: string;
  created_at: string;
}

export interface ReportPayload {
  filters: FilterMetadata;
  kpis: KpiSummary;
  report: {
    title: string;
    period_label: string;
    source_label: string;
    disclaimer: string;
    sections: { heading: string; body: string }[];
    recommendations: {
      priority: string;
      category: string;
      title: string;
      evidence: string;
      boundary_note: string;
    }[];
  };
}

export interface SyncLogRow {
  can_undo?: boolean;
  id: number;
  source_name: string;
  source_kind: string;
  actor__username: string | null;
  started_at: string;
  records_read: number;
  records_upserted: number;
  records_rejected: number;
  status: string;
  notes: string[];
}

export function buildQueryString(
  params: Record<string, string | undefined>,
): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v) sp.set(k, v);
  }
  return sp.toString();
}

const API_CACHE_TTL_MS = 60_000;
const apiResponseCache = new Map<
  string,
  { data: unknown; expiresAt: number }
>();
const inflightGetMap = new Map<string, Promise<unknown>>();

const shouldBypassGetCache = (url: string) =>
  (url.startsWith("/api/analytics/reports/") && url.includes("preview=1")) ||
  url.startsWith("/api/admin/session/") ||
  url.startsWith("/api/sia/notifications/poll/");

export function peekApiCache<T>(url: string): T | null {
  const entry = apiResponseCache.get(url);
  if (!entry) return null;
  if (Date.now() > entry.expiresAt) {
    apiResponseCache.delete(url);
    return null;
  }
  return entry.data as T;
}

export function clearApiCache(): void {
  apiResponseCache.clear();
  inflightGetMap.clear();
}

export function prefetchApi(url: string): void {
  if (shouldBypassGetCache(url) || peekApiCache(url) !== null) return;
  void apiGet(url).catch(() => {});
}

export function prefetchRouteData(path: string, location = ""): void {
  switch (path) {
    case "/replenishment":
      prefetchApi(`/api/sia/replenishment/?`);
      break;
    case "/abc-xyz":
      prefetchApi(`/api/sia/abc-xyz/?${buildQueryString({ location })}`);
      break;
    case "/alerts":
      prefetchApi(`/api/sia/alerts/?${buildQueryString({ location })}`);
      break;
    case "/admin/settings":
      prefetchApi("/api/sia/admin/");
      break;
    case "/admin/data":
      prefetchApi("/api/analytics/data-sync/");
      break;
    case "/account":
      prefetchApi("/api/admin/account/");
      break;
    default:
      break;
  }
}

export async function apiGet<T>(
  url: string,
  signal?: AbortSignal,
  options?: { bypassCache?: boolean },
): Promise<T> {
  const bypass = options?.bypassCache || shouldBypassGetCache(url);
  if (!bypass) {
    const cached = peekApiCache<T>(url);
    if (cached !== null) {
      return cached;
    }
    if (!signal) {
      const existing = inflightGetMap.get(url);
      if (existing) {
        return existing as Promise<T>;
      }
    }
  }

  const runner = (async () => {
    const response = await fetch(url, { credentials: "same-origin", signal });
    const payload = (await response.json().catch(() => null)) as {
      detail?: string;
    } | null;
    if (!response.ok) {
      throw new Error(
        payload?.detail || `Yêu cầu thất bại (${response.status}).`,
      );
    }
    if (!shouldBypassGetCache(url)) {
      apiResponseCache.set(url, {
        data: payload,
        expiresAt: Date.now() + API_CACHE_TTL_MS,
      });
    }
    return payload as T;
  })();

  if (!bypass && !signal) {
    inflightGetMap.set(url, runner);
    runner.finally(() => inflightGetMap.delete(url)).catch(() => {});
  }

  return runner;
}

export async function apiPost<T>(
  url: string,
  csrfToken: string,
  body: Record<string, unknown>,
): Promise<T> {
  const response = await fetch(url, {
    method: "POST",
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": csrfToken,
    },
    body: JSON.stringify(body),
  });
  const payload = (await response.json().catch(() => null)) as {
    detail?: string;
  } | null;
  if (!response.ok) {
    throw new Error(
      payload?.detail || `Thao tác thất bại (${response.status}).`,
    );
  }
  clearApiCache();
  return payload as T;
}

export async function apiUpload<T>(
  url: string,
  csrfToken: string,
  formData: FormData,
): Promise<T> {
  const response = await fetch(url, {
    method: "POST",
    credentials: "same-origin",
    headers: {
      "X-CSRFToken": csrfToken,
    },
    body: formData,
  });
  const payload = (await response.json().catch(() => null)) as {
    detail?: string;
  } | null;
  if (!response.ok) {
    throw new Error(
      payload?.detail || `Tải file thất bại (${response.status}).`,
    );
  }
  clearApiCache();
  return payload as T;
}

export async function apiDelete(url: string, csrfToken: string): Promise<void> {
  const response = await fetch(url, {
    method: "DELETE",
    credentials: "same-origin",
    headers: { "X-CSRFToken": csrfToken },
  });
  if (!response.ok) {
    const payload = (await response.json().catch(() => null)) as {
      detail?: string;
    } | null;
    throw new Error(payload?.detail || `Xóa thất bại (${response.status}).`);
  }
  clearApiCache();
}

export function formatVnd(
  value: number | null | undefined,
  _compact = false,
): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "N/A";
  }
  const rounded = Math.round(value);
  const sign = rounded < 0 ? "-" : "";
  const formatted = Math.abs(rounded)
    .toString()
    .replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return `${sign}${formatted} VNĐ`;
}

export function formatPct(
  value: number | null | undefined,
  signed = false,
): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "N/A";
  }
  const prefix = signed && value > 0 ? "+" : "";
  return `${prefix}${value.toFixed(1)}%`;
}

export function formatNum(
  value: number | null | undefined,
  digits = 2,
  suffix = "",
): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "N/A";
  }
  return `${value.toLocaleString("vi-VN", { maximumFractionDigits: digits })}${suffix}`;
}

export function formatShortDate(iso: string): string {
  if (!iso) return "";
  const p = iso.slice(0, 10).split("-");
  return p.length === 3 ? `${p[2]}/${p[1]}` : iso;
}

export function formatFullDate(iso: string | null | undefined): string {
  if (!iso) return "N/A";
  const p = iso.slice(0, 10).split("-");
  return p.length === 3 ? `${p[2]}/${p[1]}/${p[0]}` : iso;
}

export function buildExportFilename(
  prefix: string,
  opts: {
    startDate?: string | null;
    endDate?: string | null;
    location?: string | null;
    supplier?: string | null;
  },
  ext: "xlsx",
): string {
  const fmtDash = (iso?: string | null) => {
    if (!iso) return "";
    const p = iso.slice(0, 10).split("-");
    return p.length === 3 ? `${p[2]}-${p[1]}-${p[0]}` : "";
  };
  const sup = (opts.supplier || "").trim().toUpperCase();
  const loc = (opts.location || "").trim().toUpperCase();
  const s = fmtDash(opts.startDate);
  const e = fmtDash(opts.endDate);
  const supPart = sup ? `_${sup}` : "";
  const locPart = loc ? `_${loc}` : "";
  const datePart = s && e ? `_tu_${s}_den_${e}` : "";
  return `${prefix}${supPart}${locPart}${datePart}.${ext}`;
}

const VI_COLUMN_LABELS: Record<string, string> = {
  // Thời gian
  sale_date: "Ngày bán",
  snapshot_date: "Ngày chốt tồn",
  event_date: "Ngày phát sinh",
  cycle_date: "Ngày chu kỳ",
  date: "Ngày",
  week_start: "Tuần bắt đầu",
  month: "Tháng",
  year: "Năm",
  period: "Kỳ dữ liệu",
  expected_arrival_date: "Ngày hàng về dự kiến",
  created_at: "Thời gian",
  ngay_ban: "Ngày bán",
  ngay: "Ngày",
  thang: "Tháng",

  // Chiều phân tích (Cửa hàng, Sản phẩm, Nhà cung cấp)
  store_code: "Mã cửa hàng",
  location_code: "Mã cửa hàng",
  ma_cua_hang: "Mã cửa hàng",
  store_name: "Tên cửa hàng",
  location_name: "Tên cửa hàng",
  ten_cua_hang: "Tên cửa hàng",
  location_id: "Mã kho",
  product_id: "Mã sản phẩm",
  sku: "Mã hàng",
  ma_san_pham: "Mã hàng",
  product_name: "Tên sản phẩm",
  ten_san_pham: "Tên sản phẩm",
  category: "Ngành hàng",
  category_name: "Ngành hàng",
  nganh_hang: "Ngành hàng",
  abc_class: "Nhóm theo doanh thu",
  xyz_class: "Nhóm XYZ",
  abc_xyz: "Nhóm hàng",
  supplier_code: "Mã nhà cung cấp",
  supplier_name: "Nhà cung cấp",
  proposal_code: "Mã đề xuất",
  source_kind: "Nguồn dữ liệu",

  // Chỉ số Bán hàng & Tài chính
  net_revenue: "Doanh thu thuần",
  doanh_thu_thuan: "Doanh thu thuần",
  tong_doanh_thu: "Tổng doanh thu",
  doanh_thu: "Doanh thu",
  total_revenue: "Tổng doanh thu",
  avg_revenue: "Doanh thu bình quân",
  current_net_revenue: "Doanh thu kỳ này",
  yoy_net_revenue: "Doanh thu cùng kỳ năm trước",
  gross_revenue: "Doanh thu gộp",
  discount_amount: "Chiết khấu",
  cogs: "Giá vốn hàng bán",
  gia_von: "Giá vốn hàng bán",
  gross_profit: "Lợi nhuận gộp",
  loi_nhuan_gop: "Lợi nhuận gộp",
  tong_loi_nhuan: "Tổng lợi nhuận",
  total_profit: "Tổng lợi nhuận",
  gross_margin_pct: "Biên lợi nhuận (%)",
  ty_le_loi_nhuan: "Biên lợi nhuận (%)",
  orders_count: "Số đơn hàng",
  orders: "Số đơn hàng",
  total_orders: "Tổng số đơn",
  so_don_hang: "Số đơn hàng",
  quantity_sold: "Số lượng bán",
  units_sold: "Số lượng bán",
  total_qty: "Tổng số lượng",
  so_luong_ban: "Số lượng bán",
  return_quantity: "Số lượng hoàn trả",
  aov: "Giá trị đơn trung bình",
  unit_price: "Đơn giá bán",
  default_unit_price: "Giá bán niêm yết",

  // Chỉ số Tồn kho & Đặt hàng
  opening_stock: "Tồn đầu kỳ",
  quantity_in: "Số lượng nhập kho",
  quantity_out: "Số lượng xuất kho",
  closing_stock: "Tồn cuối kỳ",
  current_stock: "Tồn hiện tại",
  total_units: "Tổng lượng tồn",
  so_luong_ton: "Số lượng tồn",
  in_transit_qty: "Hàng đang về",
  unit_cost: "Giá vốn đơn vị",
  default_unit_cost: "Giá vốn chuẩn",
  inventory_value: "Giá trị tồn kho",
  gia_tri_ton_kho: "Giá trị tồn kho",
  expiring_soon_qty: "Số lượng cận hạn",
  stockout_flag: "Hết hàng",
  safety_stock: "Tồn an toàn",
  rop: "Mức cần đặt thêm",
  target_stock: "Tồn mục tiêu",
  raw_needed_qty: "Nhu cầu đặt thô",
  suggested_qty: "Số lượng đề xuất",
  adjusted_qty: "Số lượng điều chỉnh",
  final_qty: "Số lượng chốt đặt",
  total_value: "Thành tiền đặt hàng",
  thanh_tien: "Thành tiền",
  lead_time_days: "Thời gian giao (ngày)",
  moq: "Đặt tối thiểu",
  pack_size: "Quy cách đóng gói",
  doh: "Số ngày đủ bán",
  urgency: "Mức khẩn cấp",
  status: "Trạng thái",

  // Bất thường & Thống kê chung
  anomaly_kind: "Loại bất thường",
  severity: "Mức độ",
  actual_value: "Giá trị thực tế",
  expected_value: "Mức kỳ vọng",
  deviation_pct: "Độ lệch (%)",
  feedback: "Xác nhận",
  explanation: "Giải thích chi tiết",
  count: "Số lượng bản ghi",
  row_count: "Số dòng",
  sku_count: "Số mặt hàng",
  total: "Tổng cộng",
};

const VI_ENUM_VALUES: Record<string, string> = {
  CRITICAL: "Khẩn cấp",
  HIGH: "Cao",
  MEDIUM: "Trung bình",
  LOW: "Thấp",
  DRAFT: "Nháp",
  PENDING: "Chờ duyệt",
  APPROVED: "Đã duyệt",
  REJECTED: "Từ chối",
  NEW: "Mới phát sinh",
  SEEN: "Đã xem",
  HANDLED: "Đã xử lý",
  RESOLVED: "Hệ thống đã đóng",
  FALSE_ALARM: "Cảnh báo sai",
  BUSINESS: "Bất thường kinh doanh",
  DATA_QUALITY: "Nghi lỗi dữ liệu",
  SECURITY: "Bảo mật tài khoản",
  STOCKOUT: "Hết hàng",
  LOW_STOCK: "Sắp hết hàng",
  ORDER: "Đơn đặt hàng",
  SHIPMENT: "Gửi hàng & Kho",
  TRUE_POSITIVE: "Đúng thực tế",
  FALSE_POSITIVE: "Cảnh báo sai",
  UNREVIEWED: "Chưa xác nhận",
  ALL: "Toàn chuỗi",
  pos_live: "Bán hàng và tồn kho thực tế",
  synthetic: "Dữ liệu mẫu 400 ngày",
  csv_import: "Dữ liệu Excel",
  operational: "Sổ kho vận hành",
  P1: "Ưu tiên 1",
  P2: "Ưu tiên 2",
  P3: "Ưu tiên 3",
};

const VI_UNDERSTOOD_KEYS: Record<string, string> = {
  chỉ_số: "Chỉ số",
  metric: "Chỉ số",
  thời_gian: "Thời gian",
  time_range: "Thời gian",
  period: "Kỳ dữ liệu",
  phạm_vi_cửa_hàng: "Phạm vi cửa hàng",
  store_scope: "Phạm vi cửa hàng",
  ngành_hàng: "Ngành hàng",
  category: "Ngành hàng",
  giả_định: "Giả định",
  assumption: "Giả định",
  trạng_thái: "Trạng thái",
  status: "Trạng thái",
  cửa_hàng_yêu_cầu: "Cửa hàng yêu cầu",
  phạm_vi_rls: "Phạm vi phân quyền",
  phạm_vi_được_cấp: "Cửa hàng được cấp",
  kiểm_tra_sql: "Kiểm tra an toàn",
};

const VI_ACTIVITY_ACTIONS: Record<string, string> = {
  AI_QUERY: "Tra cứu số liệu",
  LOGIN: "Đăng nhập",
  LOGOUT: "Đăng xuất",
  PASSWORD_RESET_REQUEST: "Yêu cầu cấp lại mật khẩu",
  UPDATE_PROFILE: "Cập nhật hồ sơ cá nhân",
  CHANGE_EMAIL: "Đổi email xác thực",
  CHANGE_PASSWORD: "Đổi mật khẩu",
  SAVE_USER: "Cập nhật tài khoản",
  TOGGLE_USER_STATUS: "Khóa / Mở tài khoản",
  DELETE_USER: "Xóa tài khoản",
  SAVE_PARAMS: "Cập nhật tham số",
  TEST_SMTP: "Kiểm tra gửi Email",
  SEED_DATASET: "Khởi tạo dữ liệu",
  FORECAST_OVERRIDE: "Điều chỉnh dự báo",
  REPLENISHMENT_EDIT: "Điều chỉnh đặt hàng",
  REPLENISHMENT_SUBMIT: "Gửi duyệt đặt hàng",
  REPLENISHMENT_APPROVE: "Phê duyệt đặt hàng",
  REPLENISHMENT_REJECT: "Từ chối đặt hàng",
  EXPORT_REPORT: "Xuất báo cáo",
  DATA_IMPORT: "Nạp dữ liệu",
  REPORT_ALERT_ISSUE: "Báo cáo sự cố thông báo",
};

const VI_SYNC_SOURCES: Record<string, string> = {
  synthetic_sialite_400d: "Bộ dữ liệu chuẩn 400 ngày",
  synthetic_demo: "Bộ dữ liệu mẫu hệ thống",
  excel_upload: "Tải lên tệp Excel",
  project_excel: "Tệp Excel dự án",
  operational_sync: "Đồng bộ sổ tồn kho",
  operational_rest_api: "Đồng bộ bán hàng và kho",
  operational_shared_db: "Đồng bộ dữ liệu vận hành",
  webhook_push: "Nhận cập nhật bán hàng và kho",
  webhook_test_push: "Kiểm tra kết nối tức thời",
  UNDO_CSV: "Hoàn tác nhập dữ liệu",
  csv_sales: "Nhập dữ liệu bán hàng",
  csv_inventory: "Nhập dữ liệu tồn kho",
};

const VI_SYNC_STATUSES: Record<string, string> = {
  completed: "Hoàn tất",
  COMPLETED: "Hoàn tất",
  SUCCESS: "Thành công",
  success: "Thành công",
  PARTIAL: "Có dòng lỗi",
  partial: "Có dòng lỗi",
  FAILED: "Thất bại",
  failed: "Thất bại",
};

export function formatDataColumnLabel(col: string): string {
  const key = (col || "").trim();
  if (!key) return "";
  const lower = key.toLowerCase();
  if (VI_COLUMN_LABELS[lower]) return VI_COLUMN_LABELS[lower];
  const spaced = key.replace(/_/g, " ").trim();
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

export function formatViEnum(val: string | null | undefined): string {
  if (!val) return "—";
  const trimmed = val.trim();
  return (
    VI_ENUM_VALUES[trimmed] || VI_ENUM_VALUES[trimmed.toUpperCase()] || trimmed
  );
}

export function formatUnderstoodKey(key: string): string {
  const lower = (key || "").trim().toLowerCase();
  if (VI_UNDERSTOOD_KEYS[lower]) return VI_UNDERSTOOD_KEYS[lower];
  const spaced = key.replace(/_/g, " ").trim();
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

export function formatActivityActionLabel(code: string): string {
  const key = (code || "").trim().toUpperCase();
  return VI_ACTIVITY_ACTIONS[key] || formatDataColumnLabel(code);
}

export function formatSyncSourceLabel(code: string): string {
  const key = (code || "").trim();
  return VI_SYNC_SOURCES[key] || VI_SYNC_SOURCES[key.toLowerCase()] || key;
}

export function formatSyncStatusLabel(code: string): string {
  const key = (code || "").trim();
  return VI_SYNC_STATUSES[key] || formatViEnum(key);
}

export function isCurrencyColumn(col: string, val?: unknown): boolean {
  const lower = (col || "").toLowerCase();
  if (
    /(revenue|profit|cogs|cost|price|discount|inventory_value|total_value|aov|doanh_thu|loi_nhuan|gia_von|gia_tri|thanh_tien)/.test(
      lower,
    )
  ) {
    return true;
  }
  if (
    (lower === "actual_value" || lower === "expected_value") &&
    typeof val === "number" &&
    Math.abs(val) >= 1000
  ) {
    return true;
  }
  return false;
}

export function isPercentColumn(col: string): boolean {
  const lower = (col || "").toLowerCase();
  return /(_pct|margin|rate|ty_le|bien_)/.test(lower);
}

export function isNumericDataColumn(col: string, sampleVal: unknown): boolean {
  if (typeof sampleVal === "number") return true;
  const lower = (col || "").toLowerCase();
  return (
    isCurrencyColumn(lower) ||
    isPercentColumn(lower) ||
    /(qty|quantity|orders|stock|units|rop|moq|pack_size|days|doh|count|so_luong|so_don)/.test(
      lower,
    )
  );
}

export function formatDataCellValue(col: string, val: unknown): string {
  if (val === null || val === undefined || val === "") return "—";
  if (typeof val === "boolean") return val ? "Có" : "Không";
  if (typeof val === "number") {
    if (isPercentColumn(col)) return formatPct(val);
    if (isCurrencyColumn(col, val)) return formatVnd(val);
    return formatNum(val, Number.isInteger(val) ? 0 : 2);
  }
  const str = String(val).trim();
  if (/^\d{4}-\d{2}-\d{2}$/.test(str)) {
    return formatFullDate(str);
  }
  if (VI_ENUM_VALUES[str] || VI_ENUM_VALUES[str.toUpperCase()]) {
    return formatViEnum(str);
  }
  const maybeNum = Number(str);
  if (str !== "" && Number.isFinite(maybeNum) && !/^(0\d|[A-Za-z])/.test(str)) {
    if (isPercentColumn(col)) return formatPct(maybeNum);
    if (isCurrencyColumn(col, maybeNum)) return formatVnd(maybeNum);
    return formatNum(maybeNum, Number.isInteger(maybeNum) ? 0 : 2);
  }
  return str;
}

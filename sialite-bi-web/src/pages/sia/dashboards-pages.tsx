import { PageMeta } from "@/components/shared/page-meta";
import {
  ExcelExportLink,
  SIAKpiCard,
  SIAPageHeader,
  SIAPaginatedSection,
  SIAPanel,
  SIASelect,
  SIASkeletonDashboard,
  SIATrendPill,
} from "@/components/shared/sia-ui";
import SmartBIFilterBar from "@/components/shared/smartbi-filter-bar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useSmartBI } from "@/contexts";
import {
  SmartBIBarChart,
  SmartBIDonutChart,
  SmartBITrendChart,
} from "@/pages/smartbi/chart-widgets";
import {
  apiGet,
  buildExportFilename,
  buildQueryString,
  formatNum,
  formatPct,
  formatVnd,
  peekApiCache,
  type SIADashboardPayload,
} from "@/services/smartbi-api";
import { useEffect, useState } from "react";
import { Link } from "react-router";

/**
 * SCR-02: Trang chủ SIA-Lite
 */
export function SIAHomePage() {
  const { siaData, siaLoading, siaError, hideCostProfit, filters } =
    useSmartBI();
  const s = siaData?.sales_kpis;
  const inv = siaData?.inventory_kpis;

  const effStart = filters.start_date || siaData?.meta.start_date || "";
  const effEnd = filters.end_date || siaData?.meta.end_date || "";
  const excelHref = `/api/analytics/reports/?${buildQueryString({
    preset: filters.preset === "custom" ? "" : filters.preset,
    location: filters.location,
    category: filters.category,
    source_kind: filters.source_kind,
    start_date: effStart,
    end_date: effEnd,
    section: "overview",
    export: "xlsx",
  })}`;
  const excelFile = buildExportFilename(
    "SIA_Lite_Tong_Quan",
    { startDate: effStart, endDate: effEnd, location: filters.location },
    "xlsx",
  );

  return (
    <>
      <PageMeta
        title="Tổng quan | SIA-Lite"
        description="Tổng quan doanh thu, đơn hàng, tồn kho và cảnh báo vận hành"
      />
      <SIAPageHeader
        title="Tổng quan"
        actions={
          <ExcelExportLink
            href={excelHref}
            downloadName={excelFile}
            label="Xuất Excel"
          />
        }
      />

      <SmartBIFilterBar />

      {siaError && (
        <div
          role="alert"
          className="mb-5 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300"
        >
          {siaError}
        </div>
      )}

      {siaLoading && !siaData && <SIASkeletonDashboard />}

      {siaData && s && inv && (
        <div className="space-y-5">
          <div className="grid auto-rows-fr grid-cols-1 gap-4 @sm:grid-cols-2 @3xl:grid-cols-3 @6xl:grid-cols-5">
            <SIAKpiCard
              label="Doanh thu thuần"
              value={formatVnd(s.net_revenue, true)}
              badge={<SIATrendPill value={s.net_revenue_pop_pct} />}
              subtext={
                <>
                  Cùng kỳ năm trước:{" "}
                  <strong className="text-slate-700 dark:text-slate-200">
                    {s.net_revenue_yoy_pct !== null
                      ? formatPct(s.net_revenue_yoy_pct, true)
                      : "—"}
                  </strong>
                </>
              }
            />

            <SIAKpiCard
              label="Số đơn hoàn tất"
              value={s.orders_count.toLocaleString("vi-VN")}
              badge={<SIATrendPill value={s.orders_pop_pct} />}
              subtext={
                <>
                  Sản lượng:{" "}
                  <strong className="text-slate-700 dark:text-slate-200">
                    {formatNum(s.units_sold, 0)} đv
                  </strong>
                </>
              }
            />

            <SIAKpiCard
              label="Giá trị đơn trung bình"
              value={formatVnd(s.aov, true)}
              badge={<SIATrendPill value={s.aov_pop_pct} />}
              subtext="Trên mỗi đơn hoàn tất"
            />

            {!hideCostProfit ? (
              <SIAKpiCard
                label="Biên lợi nhuận gộp"
                value={formatPct(s.gross_margin_pct)}
                badge={<SIATrendPill value={s.gross_profit_pop_pct} />}
                subtext={
                  <>
                    Lợi nhuận gộp:{" "}
                    <strong className="text-slate-700 dark:text-slate-200">
                      {formatVnd(s.gross_profit, true)}
                    </strong>
                  </>
                }
              />
            ) : (
              <SIAKpiCard
                label="Tổng lượng tồn kho"
                value={`${formatNum(inv.ending_inventory_units, 0)} đv`}
                badge={
                  <Badge color="info" size="sm">
                    {inv.skus_in_stock} SKU
                  </Badge>
                }
                subtext={`Đủ bán: ${formatNum(inv.doh, 1, " ngày")}`}
              />
            )}

            <SIAKpiCard
              label="Tỷ lệ hết hàng"
              value={formatPct(inv.stockout_rate_pct)}
              badge={
                <Badge
                  color={inv.low_stock_count > 0 ? "warning" : "success"}
                  size="sm"
                >
                  {inv.low_stock_count} mã dưới ngưỡng đặt
                </Badge>
              }
              subtext={`Tồn đọng lâu ngày: ${inv.dead_stock_count} mã`}
            />
          </div>

          <SIAPanel
            title="Doanh thu thuần so với cùng kỳ năm trước"
            action={
              <Link
                to="/sales"
                className="text-xs font-semibold text-brand-600 hover:underline dark:text-indigo-400"
              >
                Chi tiết bán hàng →
              </Link>
            }
          >
            <SmartBITrendChart
              data={
                siaData.trend_series as unknown as Record<string, unknown>[]
              }
              xKey="period"
              series={[
                {
                  key: "net_revenue",
                  name: "Doanh thu thuần kỳ này",
                  color: "#4F46E5",
                },
                {
                  key: "yoy_revenue",
                  name: "Cùng kỳ năm trước",
                  color: "#94A3B8",
                },
              ]}
            />
          </SIAPanel>

          <div className="grid grid-cols-12 gap-5">
            <SIAPanel
              className="col-span-12 @5xl:col-span-7"
              title="Danh sách Sản phẩm Doanh thu cao nhất"
              action={
                <Link
                  to="/sales"
                  className="text-xs font-semibold text-brand-500 hover:text-brand-600 dark:text-indigo-400"
                >
                  Xem phân tích Bán hàng →
                </Link>
              }
            >
              <SIAPaginatedSection rows={siaData.sku_table} pageSize={10}>
                {(pageSkus) => (
                  <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
                    <table>
                      <thead>
                        <tr>
                          <th className="text-start">Mã SKU</th>
                          <th className="text-start">Tên sản phẩm</th>
                          <th className="text-center">ABC/XYZ</th>
                          <th className="text-end">SL bán</th>
                          <th className="text-end">Doanh thu thuần</th>
                          <th className="text-end">Tăng trưởng</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                        {pageSkus.map((item) => (
                          <tr key={item.sku}>
                            <td className="font-mono text-xs font-semibold whitespace-nowrap">
                              {item.sku}
                            </td>
                            <td className="min-w-44 font-medium">
                              {item.product_name}
                            </td>
                            <td className="text-center whitespace-nowrap">
                              <Badge color="info" size="sm">
                                {item.abc_xyz}
                              </Badge>
                            </td>
                            <td className="text-end whitespace-nowrap">
                              {formatNum(item.units_sold, 0)}
                            </td>
                            <td className="text-end font-semibold whitespace-nowrap">
                              {formatVnd(item.net_revenue, true)}
                            </td>
                            <td className="text-end whitespace-nowrap">
                              <SIATrendPill value={item.growth_pct} />
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </SIAPaginatedSection>
            </SIAPanel>

            <SIAPanel
              className="col-span-12 @5xl:col-span-5"
              title="Cảnh báo cần xử lý"
              subtitle={`${inv.low_stock_count} mặt hàng chạm ngưỡng đặt lại · ${siaData.unread_alert_count} mới`}
              action={
                <Link
                  to="/alerts"
                  className="text-xs font-semibold text-brand-600 hover:underline dark:text-indigo-400"
                >
                  Xem tất cả →
                </Link>
              }
            >
              <SIAPaginatedSection rows={siaData.quick_alerts} pageSize={10}>
                {(pageAlerts) => (
                  <div className="divide-y divide-slate-100 dark:divide-slate-800">
                    {pageAlerts.map((al) => (
                      <div key={al.id} className="py-3 first:pt-0 last:pb-0">
                        <div className="flex items-center justify-between gap-2">
                          <strong className="text-xs font-semibold text-slate-900 dark:text-white">
                            {al.title}
                          </strong>
                          <Badge
                            size="sm"
                            color={al.severity === "HIGH" ? "error" : "warning"}
                          >
                            {al.severity === "HIGH" ? "Cao" : "Trung bình"}
                          </Badge>
                        </div>
                        <p className="mt-1 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
                          {al.message}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </SIAPaginatedSection>
            </SIAPanel>
          </div>
        </div>
      )}
    </>
  );
}

/**
 * SCR-03: Dashboard Bán hàng (M03)
 */
export function SIASalesPage() {
  const { filters, hideCostProfit, siaData } = useSmartBI();
  const [granularity, setGranularity] = useState<"day" | "week" | "month">(
    "day",
  );
  const [topN, setTopN] = useState<5 | 10 | 20>(10);
  const [rankMode, setRankMode] = useState<"top" | "bottom">("top");
  const [drillCategory, setDrillCategory] = useState("");
  const isDefaultQuery =
    granularity === "day" && topN === 10 && drillCategory === "";

  const salesUrl = `/api/sia/dashboard/?${buildQueryString({
    preset: filters.preset === "custom" ? "" : filters.preset,
    location: filters.location,
    category: filters.category,
    source_kind: filters.source_kind,
    start_date: filters.start_date,
    end_date: filters.end_date,
    granularity,
    top_n: String(topN),
    drill_category: drillCategory,
  })}`;

  const [customData, setCustomData] = useState<SIADashboardPayload | null>(() =>
    peekApiCache<SIADashboardPayload>(salesUrl),
  );

  useEffect(() => {
    if (isDefaultQuery) return;
    const cached = peekApiCache<SIADashboardPayload>(salesUrl);
    if (cached) {
      setCustomData(cached);
      return;
    }
    const controller = new AbortController();
    apiGet<SIADashboardPayload>(salesUrl, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) setCustomData(res);
      })
      .catch(() => {});
    return () => controller.abort();
  }, [isDefaultQuery, salesUrl]);

  const data = isDefaultQuery ? siaData : (customData ?? siaData);

  const s = data?.sales_kpis;
  const effStart = filters.start_date || data?.meta.start_date || "";
  const effEnd = filters.end_date || data?.meta.end_date || "";
  const exportHref = `/api/analytics/reports/?${buildQueryString({
    preset: filters.preset === "custom" ? "" : filters.preset,
    location: filters.location,
    category: drillCategory || filters.category,
    source_kind: filters.source_kind,
    start_date: effStart,
    end_date: effEnd,
    section: "sales",
    export: "xlsx",
  })}`;
  const exportFile = buildExportFilename(
    "SIA_Lite_Ban_Hang",
    { startDate: effStart, endDate: effEnd, location: filters.location },
    "xlsx",
  );

  const rankedSkus =
    rankMode === "top" ? data?.top_skus || [] : data?.bottom_skus || [];

  return (
    <>
      <PageMeta
        title="Bán hàng | SIA-Lite"
        description="Phân tích doanh thu thuần, cùng kỳ năm trước, cơ cấu ngành hàng và hiệu suất mặt hàng"
      />
      <SIAPageHeader
        title="Bán hàng"
        actions={
          <ExcelExportLink
            href={exportHref}
            downloadName={exportFile}
            label="Xuất Excel"
          />
        }
      />

      <SmartBIFilterBar />

      {!data && <SIASkeletonDashboard />}

      {data && s && (
        <div className="space-y-5">
          <div
            className={`grid auto-rows-fr grid-cols-1 gap-4 @sm:grid-cols-2 ${
              hideCostProfit
                ? "@5xl:grid-cols-4"
                : "@2xl:grid-cols-3 @7xl:grid-cols-6"
            }`}
          >
            <SIAKpiCard
              label="Doanh thu thuần"
              value={formatVnd(s.net_revenue, true)}
              badge={<SIATrendPill value={s.net_revenue_pop_pct} />}
              subtext={
                <>
                  Cùng kỳ:{" "}
                  <strong>
                    {s.net_revenue_yoy_pct !== null
                      ? formatPct(s.net_revenue_yoy_pct, true)
                      : "—"}
                  </strong>
                </>
              }
            />

            <SIAKpiCard
              label="Số đơn hoàn tất"
              value={s.orders_count.toLocaleString("vi-VN")}
              badge={<SIATrendPill value={s.orders_pop_pct} />}
              subtext={
                <>
                  Cùng kỳ:{" "}
                  <strong>
                    {s.orders_yoy_pct !== null
                      ? formatPct(s.orders_yoy_pct, true)
                      : "—"}
                  </strong>
                </>
              }
            />

            <SIAKpiCard
              label="Giá trị đơn trung bình"
              value={formatVnd(s.aov, true)}
              badge={<SIATrendPill value={s.aov_pop_pct} />}
              subtext="Doanh thu thuần / Số đơn"
            />

            <SIAKpiCard
              label="Sản lượng bán"
              value={`${formatNum(s.units_sold, 0)} đv`}
              badge={<SIATrendPill value={s.units_pop_pct} />}
              subtext="Tổng đơn vị xuất bán"
            />

            {!hideCostProfit && (
              <>
                <SIAKpiCard
                  label="Lợi nhuận gộp"
                  value={formatVnd(s.gross_profit, true)}
                  badge={<SIATrendPill value={s.gross_profit_pop_pct} />}
                  subtext={
                    <>
                      Cùng kỳ:{" "}
                      <strong>
                        {s.gross_profit_yoy_pct !== null
                          ? formatPct(s.gross_profit_yoy_pct, true)
                          : "—"}
                      </strong>
                    </>
                  }
                />

                <SIAKpiCard
                  label="Biên lợi nhuận gộp"
                  value={formatPct(s.gross_margin_pct)}
                  subtext={`Giá vốn: ${formatVnd(s.cogs, true)}`}
                />
              </>
            )}
          </div>

          <SIAPanel
            title="Diễn biến doanh thu thuần"
            action={
              <div className="inline-flex rounded-lg bg-slate-100 p-0.5 dark:bg-slate-800">
                {(
                  [
                    ["day", "Theo Ngày"],
                    ["week", "Theo Tuần"],
                    ["month", "Theo Tháng"],
                  ] as const
                ).map(([code, lbl]) => (
                  <button
                    key={code}
                    type="button"
                    onClick={() => setGranularity(code)}
                    className={`rounded-md px-3 py-1 text-xs font-semibold transition ${
                      granularity === code
                        ? "bg-white text-brand-600 shadow-xs dark:bg-brand-500 dark:text-white"
                        : "text-slate-600 hover:text-slate-900 dark:text-slate-300"
                    }`}
                  >
                    {lbl}
                  </button>
                ))}
              </div>
            }
          >
            <SmartBITrendChart
              data={data.trend_series as unknown as Record<string, unknown>[]}
              xKey="period"
              series={[
                {
                  key: "net_revenue",
                  name: "Doanh thu thuần kỳ này",
                  color: "#4F46E5",
                },
                {
                  key: "yoy_revenue",
                  name: "Cùng kỳ năm trước",
                  color: "#10B981",
                },
              ]}
            />
          </SIAPanel>

          <div className="grid grid-cols-12 gap-5">
            <SIAPanel
              className="col-span-12 @5xl:col-span-5"
              title="Doanh thu thuần theo Cửa hàng"
            >
              <SmartBIBarChart
                data={data.by_store as unknown as Record<string, unknown>[]}
                xKey="location_code"
                series={
                  hideCostProfit
                    ? [
                        {
                          key: "net_revenue",
                          name: "Doanh thu thuần",
                          color: "#4F46E5",
                        },
                      ]
                    : [
                        {
                          key: "net_revenue",
                          name: "Doanh thu thuần",
                          color: "#4F46E5",
                        },
                        {
                          key: "gross_profit",
                          name: "Lợi nhuận gộp",
                          color: "#10B981",
                        },
                      ]
                }
              />
            </SIAPanel>

            <SIAPanel
              className="col-span-12 @5xl:col-span-7"
              title="Phân tích Drill-down: Ngành hàng → Sản phẩm SKU"
              action={
                drillCategory ? (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className="h-7 px-2.5 text-xs"
                    onClick={() => setDrillCategory("")}
                  >
                    ← Quay lại Ngành hàng
                  </Button>
                ) : undefined
              }
            >
              <div className="mb-3 flex items-center gap-1.5 text-xs">
                <button
                  type="button"
                  onClick={() => setDrillCategory("")}
                  className={`font-semibold ${
                    drillCategory
                      ? "text-brand-500 hover:underline dark:text-indigo-400"
                      : "text-slate-600 dark:text-slate-300"
                  }`}
                >
                  Tất cả Ngành hàng
                </button>
                {drillCategory && (
                  <>
                    <span className="text-slate-400">/</span>
                    <span className="font-bold text-slate-900 dark:text-white">
                      {drillCategory}
                    </span>
                  </>
                )}
              </div>

              {!drillCategory ? (
                <div className="grid grid-cols-1 items-center gap-4 @xl:grid-cols-2">
                  <SmartBIDonutChart
                    data={
                      data.by_category as unknown as Record<string, unknown>[]
                    }
                    labelKey="category"
                    valueKey="net_revenue"
                    height={275}
                  />
                  <div className="space-y-2">
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      Nhấp vào một ngành hàng để đi sâu xem chi tiết SKU:
                    </p>
                    {data.by_category.map((cat) => (
                      <button
                        key={cat.category}
                        type="button"
                        onClick={() => setDrillCategory(cat.category)}
                        className="flex w-full items-center justify-between gap-2 rounded-lg border border-slate-200/80 bg-slate-50/70 px-3.5 py-2.5 text-xs transition hover:border-brand-400 hover:bg-indigo-50/40 dark:border-slate-800 dark:bg-slate-900/50"
                      >
                        <span className="truncate font-semibold text-slate-900 dark:text-white">
                          {cat.category}
                        </span>
                        <span className="shrink-0 font-bold whitespace-nowrap tabular-nums text-brand-600 dark:text-indigo-400">
                          {formatVnd(cat.net_revenue, true)} →
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <SIAPaginatedSection rows={data.sku_table} pageSize={10}>
                  {(pageDrillSkus) => (
                    <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
                      <table>
                        <thead>
                          <tr>
                            <th className="text-start">Mã SKU</th>
                            <th className="text-start">Sản phẩm</th>
                            <th className="text-end">SL bán</th>
                            <th className="text-end">Doanh thu thuần</th>
                            {!hideCostProfit && (
                              <th className="text-end">Biên LN</th>
                            )}
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                          {pageDrillSkus.map((row) => (
                            <tr key={row.sku}>
                              <td className="font-mono text-xs font-semibold whitespace-nowrap">
                                {row.sku}
                              </td>
                              <td className="min-w-44 font-medium">
                                {row.product_name}
                              </td>
                              <td className="text-end whitespace-nowrap">
                                {formatNum(row.units_sold, 0)}
                              </td>
                              <td className="text-end font-semibold whitespace-nowrap">
                                {formatVnd(row.net_revenue)}
                              </td>
                              {!hideCostProfit && (
                                <td className="text-end whitespace-nowrap">
                                  {formatPct(row.gross_margin_pct)}
                                </td>
                              )}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </SIAPaginatedSection>
              )}
            </SIAPanel>
          </div>

          <SIAPanel
            title={`Xếp hạng ${rankMode === "top" ? "Top cao nhất" : "Nhóm thấp nhất"} (${topN} sản phẩm)`}
            action={
              <div className="flex flex-wrap gap-2">
                <SIASelect
                  value={rankMode}
                  onChange={(e) =>
                    setRankMode(e.target.value as "top" | "bottom")
                  }
                  aria-label="Chế độ xếp hạng sản phẩm"
                  className="h-8 rounded-lg border border-slate-200 bg-slate-50 px-2.5 text-xs font-medium text-slate-800 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                >
                  <option value="top">Cao nhất</option>
                  <option value="bottom">Thấp nhất</option>
                </SIASelect>
                <SIASelect
                  value={topN}
                  onChange={(e) =>
                    setTopN(Number(e.target.value) as 5 | 10 | 20)
                  }
                  aria-label="Số lượng mặt hàng xếp hạng"
                  className="h-8 rounded-lg border border-slate-200 bg-slate-50 px-2.5 text-xs font-medium text-slate-800 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                >
                  <option value={5}>5 mặt hàng</option>
                  <option value={10}>10 mặt hàng</option>
                  <option value={20}>20 mặt hàng</option>
                </SIASelect>
              </div>
            }
          >
            <SIAPaginatedSection rows={rankedSkus} pageSize={10}>
              {(pageRankedSkus) => (
                <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
                  <table>
                    <thead>
                      <tr>
                        <th className="text-start">SKU</th>
                        <th className="text-start">Tên sản phẩm</th>
                        <th className="text-start">Ngành hàng</th>
                        <th className="text-end">SL bán</th>
                        <th className="text-end">Doanh thu thuần</th>
                        {!hideCostProfit && (
                          <th className="text-end">Lợi nhuận gộp</th>
                        )}
                        <th className="text-end">So kỳ trước</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                      {pageRankedSkus.map((item) => (
                        <tr key={item.sku}>
                          <td className="font-mono text-xs font-semibold whitespace-nowrap">
                            {item.sku}
                          </td>
                          <td className="min-w-48 font-medium">
                            {item.product_name}
                          </td>
                          <td className="whitespace-nowrap">{item.category}</td>
                          <td className="text-end whitespace-nowrap">
                            {formatNum(item.units_sold, 0)}
                          </td>
                          <td className="text-end font-semibold whitespace-nowrap">
                            {formatVnd(item.net_revenue, true)}
                          </td>
                          {!hideCostProfit && (
                            <td className="text-end whitespace-nowrap">
                              {formatVnd(item.gross_profit, true)}
                            </td>
                          )}
                          <td className="text-end whitespace-nowrap">
                            <SIATrendPill value={item.growth_pct} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </SIAPaginatedSection>
          </SIAPanel>

          <SIAPanel
            title="Bản đồ nhiệt Doanh thu: Thứ trong tuần × Tháng"
            subtitle="Nhận diện quy luật sức mua tăng mạnh vào Thứ 7 và Chủ nhật"
          >
            <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
              <table>
                <thead>
                  <tr>
                    <th className="text-start">Thứ</th>
                    {data.heatmap.months.map((m) => (
                      <th key={m} className="text-end">
                        {m}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                  {data.heatmap.rows.map((row) => {
                    const maxCell = Math.max(
                      1,
                      ...row.cells.map((c) => c.net_revenue),
                    );
                    return (
                      <tr key={row.weekday}>
                        <td className="font-semibold whitespace-nowrap">
                          {row.weekday}
                        </td>
                        {row.cells.map((c) => {
                          const ratio = c.net_revenue / maxCell;
                          const bg =
                            ratio > 0.85
                              ? "bg-indigo-500/20 font-bold"
                              : ratio > 0.6
                                ? "bg-indigo-500/10"
                                : "bg-transparent";
                          return (
                            <td
                              key={c.month}
                              className={`px-2.5 py-2 text-end whitespace-nowrap ${bg}`}
                            >
                              {formatVnd(c.net_revenue, true)}
                            </td>
                          );
                        })}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </SIAPanel>
        </div>
      )}
    </>
  );
}

/**
 * SCR-04: Dashboard Tồn kho (M04)
 */
export function SIAInventoryPage() {
  const { siaData, siaLoading, hideCostProfit, filters } = useSmartBI();
  const inv = siaData?.inventory_kpis;
  const effStart = filters.start_date || siaData?.meta.start_date || "";
  const effEnd = filters.end_date || siaData?.meta.end_date || "";

  const excelHref = `/api/analytics/reports/?${buildQueryString({
    preset: filters.preset === "custom" ? "" : filters.preset,
    location: filters.location,
    category: filters.category,
    source_kind: filters.source_kind,
    start_date: effStart,
    end_date: effEnd,
    section: "inventory",
    export: "xlsx",
  })}`;
  const excelFile = buildExportFilename(
    "SIA_Lite_Ton_Kho",
    { startDate: effStart, endDate: effEnd, location: filters.location },
    "xlsx",
  );

  return (
    <>
      <PageMeta
        title="Tồn kho | SIA-Lite"
        description="Theo dõi giá trị tồn, vòng quay kho, số ngày đủ bán và mặt hàng tồn đọng"
      />
      <SIAPageHeader
        title="Tồn kho"
        actions={
          <ExcelExportLink
            href={excelHref}
            downloadName={excelFile}
            label="Xuất Excel"
          />
        }
      />

      <SmartBIFilterBar />

      {siaLoading && !siaData && <SIASkeletonDashboard />}

      {siaData && inv && (
        <div className="space-y-5">
          <div className="grid auto-rows-fr grid-cols-1 gap-4 @sm:grid-cols-2 @3xl:grid-cols-3 @6xl:grid-cols-5">
            {!hideCostProfit ? (
              <SIAKpiCard
                label="Giá trị tồn cuối kỳ"
                value={formatVnd(inv.ending_inventory_value, true)}
                subtext={`Bình quân kỳ: ${formatVnd(inv.avg_inventory_value, true)}`}
              />
            ) : (
              <SIAKpiCard
                label="Tổng lượng tồn kho"
                value={`${formatNum(inv.ending_inventory_units, 0)} đv`}
                subtext="Tồn thực tế tại cửa hàng"
              />
            )}

            <SIAKpiCard
              label="Mặt hàng đang còn tồn"
              value={`${inv.skus_in_stock} SKU`}
              subtext={`Tổng ${formatNum(inv.ending_inventory_units, 0)} đơn vị`}
            />

            <SIAKpiCard
              label="Vòng quay kho"
              value={formatNum(inv.inventory_turnover, 2, " vòng")}
              subtext="Giá vốn / Tồn bình quân"
            />

            <SIAKpiCard
              label="Số ngày đủ bán"
              value={formatNum(inv.doh, 1, " ngày")}
              subtext="Theo sức mua bình quân ngày"
            />

            <SIAKpiCard
              label="Tỷ lệ hết hàng"
              value={formatPct(inv.stockout_rate_pct)}
              badge={
                <Badge
                  color={inv.low_stock_count > 0 ? "warning" : "success"}
                  size="sm"
                >
                  {inv.low_stock_count} dòng cần nhập
                </Badge>
              }
              subtext="Tỷ lệ mã chạm tồn 0"
            />
          </div>

          <div className="grid grid-cols-12 gap-5">
            <SIAPanel
              className="col-span-12 @5xl:col-span-8"
              title="Xu hướng Số lượng Tồn kho so với Sản lượng Bán ra theo Thời gian"
            >
              <SmartBITrendChart
                data={
                  siaData.trend_series as unknown as Record<string, unknown>[]
                }
                xKey="period"
                isCurrency={false}
                series={[
                  {
                    key: "inventory_units",
                    name: "Lượng tồn cuối ngày",
                    color: "#F59E0B",
                  },
                  {
                    key: "units_sold",
                    name: "Sản lượng bán trong ngày",
                    color: "#4F46E5",
                  },
                ]}
              />
            </SIAPanel>

            <SIAPanel
              className="col-span-12 @5xl:col-span-4"
              title="Phân tích Tuổi tồn kho"
              subtitle="Phân nhóm theo độ phủ ngày tồn DOH"
            >
              <SmartBIBarChart
                data={
                  siaData.inventory_aging as unknown as Record<
                    string,
                    unknown
                  >[]
                }
                xKey="bucket"
                isCurrency={false}
                height={215}
                series={[
                  {
                    key: "units",
                    name: "Số lượng tồn",
                    color: "#4F46E5",
                  },
                ]}
              />
              <div className="mt-3 space-y-1.5 text-xs tabular-nums">
                {siaData.inventory_aging.map((b) => (
                  <div
                    key={b.bucket}
                    className="flex items-center justify-between gap-2 text-slate-600 dark:text-slate-300"
                  >
                    <span className="truncate">
                      {b.bucket} · {b.sku_count} SKU
                    </span>
                    <strong className="shrink-0 whitespace-nowrap text-slate-900 dark:text-white">
                      {formatNum(b.units, 0)} đv
                      {!hideCostProfit && b.value !== null
                        ? ` · ${formatVnd(b.value, true)}`
                        : ""}
                    </strong>
                  </div>
                ))}
              </div>
            </SIAPanel>
          </div>

          <SIAPanel
            title="Danh sách Mặt hàng Đang hết hàng & Sắp hết hàng (Tồn ≤ ROP)"
            subtitle="Cảnh báo sớm kèm số ngày dự kiến cạn kệ để lập đề xuất bổ sung kịp thời"
            action={
              !hideCostProfit ? (
                <Link
                  to="/replenishment"
                  className="text-xs font-semibold text-brand-500 hover:text-brand-600 dark:text-indigo-400"
                >
                  Chuyển sang Đề xuất Đặt hàng →
                </Link>
              ) : undefined
            }
          >
            <SIAPaginatedSection rows={siaData.low_stock_skus} pageSize={10}>
              {(pageLowStock) => (
                <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
                  <table>
                    <thead>
                      <tr>
                        <th className="text-start">CH</th>
                        <th className="text-start">Mã SKU</th>
                        <th className="text-start">Sản phẩm</th>
                        <th className="text-center">Nhóm</th>
                        <th className="text-end">Tồn hiện tại</th>
                        <th className="text-end">Đang về</th>
                        <th className="text-end">ROP</th>
                        <th className="text-end">Đủ bán</th>
                        <th className="text-end">SL đề xuất</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                      {pageLowStock.length === 0 ? (
                        <tr>
                          <td
                            colSpan={9}
                            className="py-8 text-center text-slate-500"
                          >
                            Tất cả mặt hàng hiện duy trì tồn kho trên ngưỡng an toàn
                            ROP.
                          </td>
                        </tr>
                      ) : (
                        pageLowStock.map((item) => (
                          <tr key={`${item.location_code}-${item.sku}`}>
                            <td className="font-mono text-xs font-semibold whitespace-nowrap">
                              {item.location_code}
                            </td>
                            <td className="font-mono text-xs font-semibold whitespace-nowrap">
                              {item.sku}
                            </td>
                            <td className="min-w-36 font-medium">
                              {item.product_name}
                            </td>
                            <td className="text-center whitespace-nowrap">
                              <Badge color="info" size="sm">
                                {item.abc_xyz}
                              </Badge>
                            </td>
                            <td className="text-end font-bold whitespace-nowrap text-rose-600 dark:text-rose-400">
                              {formatNum(item.current_stock, 0)}
                            </td>
                            <td className="text-end whitespace-nowrap">
                              {formatNum(item.in_transit_qty, 0)}
                            </td>
                            <td className="text-end font-semibold whitespace-nowrap">
                              {formatNum(item.rop, 0)}
                            </td>
                            <td className="text-end whitespace-nowrap">
                              <Badge
                                size="sm"
                                color={
                                  item.days_until_stockout <= 2
                                    ? "error"
                                    : "warning"
                                }
                              >
                                {formatNum(item.days_until_stockout, 1)} ngày
                              </Badge>
                            </td>
                            <td className="text-end font-bold whitespace-nowrap text-brand-600 dark:text-indigo-400">
                              {formatNum(item.suggested_qty, 0)}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              )}
            </SIAPaginatedSection>
          </SIAPanel>

          <SIAPanel
            title="Hàng tồn đọng & chậm luân chuyển"
            subtitle="Không phát sinh doanh số trong 90 ngày hoặc số ngày tồn vượt ngưỡng cấu hình"
          >
            <SIAPaginatedSection
              rows={siaData.dead_and_slow_stock}
              pageSize={10}
            >
              {(pageDeadStock) => (
                <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
                  <table>
                    <thead>
                      <tr>
                        <th className="text-start">Mã SKU</th>
                        <th className="text-start">Tên sản phẩm</th>
                        <th className="text-start">Ngành hàng</th>
                        <th className="text-center">ABC/XYZ</th>
                        <th className="text-end">Số lượng tồn</th>
                        {!hideCostProfit && (
                          <th className="text-end">Giá trị vốn đọng</th>
                        )}
                        <th className="text-end">DOH</th>
                        <th className="text-start">Tình trạng</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                      {pageDeadStock.length === 0 ? (
                        <tr>
                          <td
                            colSpan={hideCostProfit ? 7 : 8}
                            className="py-8 text-center text-xs text-slate-400"
                          >
                            Hiện không có mặt hàng tồn đọng hoặc chậm luân chuyển vượt ngưỡng cấu hình.
                          </td>
                        </tr>
                      ) : (
                        pageDeadStock.map((row) => (
                        <tr key={row.sku}>
                          <td className="font-mono text-xs font-semibold whitespace-nowrap">
                            {row.sku}
                          </td>
                          <td className="min-w-48 font-medium">
                            {row.product_name}
                          </td>
                          <td className="whitespace-nowrap">{row.category}</td>
                          <td className="text-center whitespace-nowrap">
                            {row.abc_xyz}
                          </td>
                          <td className="text-end font-semibold whitespace-nowrap">
                            {formatNum(row.closing_stock, 0)}
                          </td>
                          {!hideCostProfit && (
                            <td className="text-end font-semibold whitespace-nowrap">
                              {formatVnd(row.inventory_value)}
                            </td>
                          )}
                          <td className="text-end whitespace-nowrap">
                            {row.doh >= 999 ? "> 90 ngày" : `${row.doh} ngày`}
                          </td>
                          <td className="whitespace-nowrap">
                            <Badge
                              color={row.is_dead_stock ? "error" : "warning"}
                              size="sm"
                            >
                              {row.classification}
                            </Badge>
                          </td>
                        </tr>
                        ))
                      )}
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

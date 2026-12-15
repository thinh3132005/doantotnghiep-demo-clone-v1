import { describeNotification } from "@/services/business-text";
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
  formatViEnum,
  formatPct,
  formatVnd,
  peekApiCache,
  type SIADashboardPayload,
} from "@/services/smartbi-api";
import { useEffect, useState } from "react";
import { Link } from "react-router";

function DataNotes({ data }: { data?: SIADashboardPayload | null }) {
  const q = data?.quality;
  if (!q || !data) return null;
  const dateLabel = (value: string) => value.split("-").reverse().join("/");
  return (
    <details className="group/quality mb-4 rounded-xl border border-slate-200 bg-white text-xs leading-5 text-slate-700 dark:border-slate-800 dark:bg-[#131C2E] dark:text-slate-200">
      <summary className="cursor-pointer rounded-xl px-4 py-3 focus-visible:outline-2 focus-visible:outline-brand-500">
        <strong>
          {dateLabel(data.meta.start_date)} – {dateLabel(data.meta.end_date)}
        </strong>{" "}
        · Có dữ liệu bán hàng {q.current}/{q.days} ngày
        {!q.comparable && " · Chưa đủ dữ liệu so sánh"}
        {q.gap_count > 0 && (
          <strong className="text-amber-800 dark:text-amber-300">
            {" "}
            · Cần đối soát {q.gap_count} dòng tồn kho
          </strong>
        )}
        {data.expiry && (data.expiry.soon > 0 || data.expiry.expired > 0) && (
          <strong className="text-amber-800 dark:text-amber-300">
            {" "}
            · Cần kiểm tra hạn dùng
          </strong>
        )}
        <span className="ms-2 inline-block font-medium text-brand-700 group-open/quality:hidden dark:text-brand-300">
          Xem chi tiết
        </span>
        <span className="ms-2 hidden font-medium text-brand-700 group-open/quality:inline dark:text-brand-300">
          Thu gọn
        </span>
      </summary>
      <div className="space-y-2 border-t border-slate-200 px-4 py-3 dark:border-slate-700">
        <p>
          Kỳ trước có dữ liệu {q.previous}/{q.days} ngày.
        </p>
        {!q.comparable && (
          <p>
            Chưa đủ dữ liệu theo ngày tại các cửa hàng để so sánh tăng trưởng
            với kỳ trước.
          </p>
        )}
        {q.daily_comparison && (
          <p>
            Doanh thu bình quân ngày tại {q.daily_comparison.stores.join(", ")}{" "}
            đạt <strong>{formatVnd(q.daily_comparison.current_avg)}</strong> (
            {q.daily_comparison.current_days} ngày), so với{" "}
            {formatVnd(q.daily_comparison.previous_avg)} (
            {q.daily_comparison.previous_days} ngày) kỳ trước, thay đổi{" "}
            {formatPct(q.daily_comparison.change, true)}. Chỉ tính ngày có dữ
            liệu ở tất cả cửa hàng nêu trên.
          </p>
        )}
        <p>
          Chiết khấu {formatVnd(data.sales_kpis.discount_amount)} · Bình quân{" "}
          {formatNum(data.sales_kpis.basket_size, 2)} sản phẩm/đơn ·{" "}
          {data.inventory_kpis.dead_stock_count} mã cần rà soát sức bán.
        </p>
        {data.expiry && (data.expiry.soon > 0 || data.expiry.expired > 0) && (
          <Link
            className="font-medium text-amber-800 underline dark:text-amber-300"
            to="/inventory"
          >
            Kiểm tra hàng cận hạn hoặc đã quá hạn trong mục Tồn kho
          </Link>
        )}
        {q.returns > 0 && (
          <p>
            Số lượng bán tính trước khi trả hàng. Đã ghi nhận{" "}
            {formatNum(q.returns)} sản phẩm trả lại. Với tệp nhập, tiền hoàn ước
            tính theo giá sau chiết khấu. Dữ liệu từ quầy giữ doanh thu do hệ
            thống bán hàng gửi.
          </p>
        )}
        {q.gap_count > 0 && (
          <p className="font-medium text-amber-800 dark:text-amber-300">
            Cần đối soát {q.gap_count} dòng tồn kho. Chênh lệch so với tồn đầu +
            nhập − xuất gồm {q.inventory_gaps.join(", ")}
            {q.gap_count > 4 ? "…" : ""}. Báo cáo giữ tồn cuối theo nguồn.
          </p>
        )}
      </div>
    </details>
  );
}

/**
 * SCR-02: Trang chủ MartVi Insight
 */
export function SIAHomePage() {
  const {
    siaData,
    siaLoading,
    siaError,
    hideCostProfit,
    filters,
    notifications,
    unreadAlertCount,
  } = useSmartBI();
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
    "MartVi_Insight_Tong_Quan",
    { startDate: effStart, endDate: effEnd, location: filters.location },
    "xlsx",
  );

  return (
    <>
      <PageMeta
        title="Tổng quan | MartVi Insight"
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
      <DataNotes data={siaData} />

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
        <div className="space-y-4">
          <div className="sia-metrics sia-five">
            <SIAKpiCard
              label="Doanh thu thuần"
              value={formatVnd(s.net_revenue, true)}
              badge={
                <SIATrendPill
                  prefix="So kỳ trước"
                  value={s.net_revenue_pop_pct}
                />
              }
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
              badge={
                <SIATrendPill prefix="So kỳ trước" value={s.orders_pop_pct} />
              }
              subtext={
                <>
                  Sản lượng:{" "}
                  <strong className="text-slate-700 dark:text-slate-200">
                    {formatNum(s.units_sold, 0)} đơn vị
                  </strong>
                </>
              }
            />

            <SIAKpiCard
              label="Giá trị đơn trung bình"
              value={formatVnd(s.aov, true)}
              badge={
                <SIATrendPill prefix="So kỳ trước" value={s.aov_pop_pct} />
              }
              subtext="Trên mỗi đơn hoàn tất"
            />

            {!hideCostProfit ? (
              <SIAKpiCard
                label="Biên lợi nhuận gộp"
                value={formatPct(s.gross_margin_pct)}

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
                value={`${formatNum(inv.ending_inventory_units, 0)} đơn vị`}
                badge={
                  <Badge color="info" size="sm">
                    {inv.skus_in_stock} mặt hàng
                  </Badge>
                }
                subtext={`Đủ bán: ${formatNum(inv.doh, 1, " ngày")}`}
              />
            )}

            <SIAKpiCard
              label="Hết hàng theo điểm bán"
              value={formatPct(inv.stockout_rate_pct)}
              badge={
                <Badge
                  color={inv.low_stock_count > 0 ? "warning" : "success"}
                  size="sm"
                >
                  {inv.low_stock_count} mục cần bổ sung
                </Badge>
              }
              subtext={`${inv.stockout_pairs}/${inv.stock_pairs} cặp mặt hàng và cửa hàng có tồn cuối bằng 0`}
            />
          </div>

          <SIASectionTabs>
            <SIASection value="trend" label="revenue">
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
            </SIASection>
            <SIASection value="products" label="products">
              <SIAPanel
                className="w-full"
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
                <SIAPaginatedSection rows={siaData.sku_table}>
                  {(pageSkus) => (
                    <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
                      <table>
                        <thead>
                          <tr>
                            <th className="text-start">Mã hàng</th>
                            <th className="text-start">Tên sản phẩm</th>
                            <th className="text-center">Nhóm hàng</th>
                            <th className="text-end">Số lượng bán</th>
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
            </SIASection>
            <SIASection value="alerts" label="quickAlerts">
              <SIAPanel
                className="w-full"
                title="Cảnh báo và thông báo gần đây"
                subtitle={`${unreadAlertCount} thông báo chưa đọc · Chọn “Xem tất cả” để xử lý cảnh báo tồn kho`}
                action={
                  <Link
                    to="/alerts"
                    className="text-xs font-semibold text-brand-600 hover:underline dark:text-indigo-400"
                  >
                    Xem tất cả →
                  </Link>
                }
              >
                <SIAPaginatedSection
                  rows={notifications.map((item) =>
                    describeNotification(item, siaData.meta.locations),
                  )}
                >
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
                              color={al.status === "NEW" ? "info" : "gray"}
                            >
                              {al.status === "NEW"
                                ? "Chưa xem"
                                : formatViEnum(al.status)}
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
            </SIASection>
          </SIASectionTabs>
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
    revision: siaData?.meta.revision || "",
  })}`;

  const [customData, setCustomData] = useState<SIADashboardPayload | null>(() =>
    peekApiCache<SIADashboardPayload>(salesUrl),
  );

  useEffect(() => {
    if (isDefaultQuery) return;
    setCustomData(null);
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
    "MartVi_Insight_Ban_Hang",
    { startDate: effStart, endDate: effEnd, location: filters.location },
    "xlsx",
  );

  const rankedSkus =
    rankMode === "top" ? data?.top_skus || [] : data?.bottom_skus || [];

  return (
    <>
      <PageMeta
        title="Bán hàng | MartVi Insight"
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
      <DataNotes data={data} />

      {!data && <SIASkeletonDashboard />}

      {data && s && (
        <div className="space-y-4">
          <div
            className={`sia-metrics ${
              hideCostProfit
                ? "@3xl:grid-cols-4"
                : "@2xl:grid-cols-3 @[60rem]:grid-cols-6"
            }`}
          >
            <SIAKpiCard
              label="Doanh thu thuần"
              value={formatVnd(s.net_revenue, true)}
              badge={
                <SIATrendPill
                  prefix="So kỳ trước"
                  value={s.net_revenue_pop_pct}
                />
              }
              subtext={
                <>
                  Cùng kỳ năm trước:{" "}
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
              badge={
                <SIATrendPill prefix="So kỳ trước" value={s.orders_pop_pct} />
              }
              subtext={
                <>
                  Cùng kỳ năm trước:{" "}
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
              badge={
                <SIATrendPill prefix="So kỳ trước" value={s.aov_pop_pct} />
              }
              subtext="Doanh thu thuần / Số đơn"
            />

            <SIAKpiCard
              label="Sản lượng bán"
              value={`${formatNum(s.units_sold, 0)} đơn vị`}
              badge={
                <SIATrendPill prefix="So kỳ trước" value={s.units_pop_pct} />
              }
              subtext="Tổng đơn vị xuất bán"
            />

            {!hideCostProfit && (
              <>
                <SIAKpiCard
                  label="Lợi nhuận gộp"
                  value={formatVnd(s.gross_profit, true)}
                  badge={
                    <SIATrendPill
                      prefix="So kỳ trước"
                      value={s.gross_profit_pop_pct}
                    />
                  }
                  subtext={
                    <>
                      Cùng kỳ năm trước:{" "}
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

          <SIASectionTabs>
            <SIASection value="trend" label="revenue">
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
                  data={
                    data.trend_series as unknown as Record<string, unknown>[]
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
                      color: "#10B981",
                    },
                  ]}
                />
              </SIAPanel>
            </SIASection>
            <SIASection value="breakdown" label="salesBreakdown">
              <div className="sia-aligned-grid grid grid-cols-12 gap-4">
                <SIAPanel
                  className="col-span-12 @4xl:col-span-6"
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
                  className="col-span-12 @4xl:col-span-6"
                  title="Doanh thu từng mặt hàng theo ngành hàng"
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
                    <div className="grid grid-cols-1 items-start gap-3 @xl:grid-cols-2">
                      <SmartBIDonutChart
                        data={
                          data.by_category as unknown as Record<
                            string,
                            unknown
                          >[]
                        }
                        labelKey="category"
                        valueKey="net_revenue"
                        height={210}
                        showLegend={false}
                      />
                      <SIAPaginatedSection
                        rows={data.by_category}
                        searchable={false}
                      >
                        {(pageCategories) => (
                          <div className="space-y-2">
                            <p className="text-xs text-slate-500 dark:text-slate-400">
                              Chọn ngành hàng để xem chi tiết từng sản phẩm
                            </p>
                            {pageCategories.map((cat) => (
                              <button
                                key={cat.category}
                                type="button"
                                onClick={() => setDrillCategory(cat.category)}
                                className="flex w-full items-center justify-between gap-2 rounded-lg border border-slate-200/80 bg-slate-50/70 px-2.5 py-2 text-xs transition hover:border-brand-400 hover:bg-indigo-50/40 dark:border-slate-800 dark:bg-slate-900/50"
                              >
                                <span className="truncate font-semibold text-slate-900 dark:text-white">
                                  {cat.category}
                                </span>
                                <span className="shrink-0 font-bold whitespace-nowrap text-brand-600 tabular-nums dark:text-indigo-400">
                                  {formatVnd(cat.net_revenue, true)} →
                                </span>
                              </button>
                            ))}
                          </div>
                        )}
                      </SIAPaginatedSection>
                    </div>
                  ) : (
                    <SIAPaginatedSection
                      key={drillCategory}
                      rows={data.sku_table.filter(
                        (item) => item.category === drillCategory,
                      )}
                    >
                      {(pageDrillSkus) => (
                        <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
                          <table>
                            <thead>
                              <tr>
                                <th className="text-start">Mã hàng</th>
                                <th className="text-start">Sản phẩm</th>
                                <th className="text-end">Số lượng bán</th>
                                <th className="text-end">Doanh thu thuần</th>
                                {!hideCostProfit && (
                                  <th className="text-end">Biên lợi nhuận</th>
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
            </SIASection>
            <SIASection value="ranking" label="ranking">
              <SIAPanel
                title={`Xếp hạng ${rankMode === "top" ? "cao nhất" : "Nhóm thấp nhất"} (${topN} sản phẩm)`}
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
                <SIAPaginatedSection rows={rankedSkus}>
                  {(pageRankedSkus) => (
                    <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
                      <table>
                        <thead>
                          <tr>
                            <th className="text-start">Mã hàng</th>
                            <th className="text-start">Tên sản phẩm</th>
                            <th className="text-start">Ngành hàng</th>
                            <th className="text-end">Số lượng bán</th>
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
                              <td className="whitespace-nowrap">
                                {item.category}
                              </td>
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
            </SIASection>
            <SIASection value="heatmap" label="heatmap">
              <SIAPanel
                title="Bản đồ nhiệt Doanh thu: Thứ trong tuần × Tháng"
                subtitle="Doanh thu theo thứ và tháng trong kỳ đã chọn"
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
                          <tr
                            key={
                              row.weekday === "CN" ? "Chủ nhật" : row.weekday
                            }
                          >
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
            </SIASection>
          </SIASectionTabs>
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
    "MartVi_Insight_Ton_Kho",
    { startDate: effStart, endDate: effEnd, location: filters.location },
    "xlsx",
  );

  return (
    <>
      <PageMeta
        title="Tồn kho | MartVi Insight"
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
      <DataNotes data={siaData} />

      {siaLoading && !siaData && <SIASkeletonDashboard />}

      {siaData && inv && (
        <div className="space-y-4">
          <div className="sia-metrics sia-five">
            {!hideCostProfit ? (
              <SIAKpiCard
                label="Giá trị tồn cuối kỳ"
                value={formatVnd(inv.ending_inventory_value, true)}
                subtext={`Bình quân kỳ: ${formatVnd(inv.avg_inventory_value, true)}`}
              />
            ) : (
              <SIAKpiCard
                label="Tổng lượng tồn kho"
                value={`${formatNum(inv.ending_inventory_units, 0)} đơn vị`}
                subtext="Tồn thực tế tại cửa hàng"
              />
            )}

            <SIAKpiCard
              label="Mặt hàng đang còn tồn"
              value={`${inv.skus_in_stock} mặt hàng`}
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
              label="Hết hàng theo điểm bán"
              value={formatPct(inv.stockout_rate_pct)}
              badge={
                <Badge
                  color={inv.low_stock_count > 0 ? "warning" : "success"}
                  size="sm"
                >
                  {inv.low_stock_count} mục cần bổ sung
                </Badge>
              }
              subtext={`${inv.stockout_pairs}/${inv.stock_pairs} cặp mặt hàng và cửa hàng có tồn cuối bằng 0`}
            />
          </div>

          {siaData.expiry && (
            <details className="rounded-xl border border-slate-200 bg-white p-4 text-sm dark:border-slate-800 dark:bg-slate-900">
              <summary className="cursor-pointer font-semibold">
                Lô hàng và hạn sử dụng · {siaData.expiry.rows.length} dòng có
                thông tin · {siaData.expiry.untracked} mặt hàng tại điểm bán
                chưa rõ lô
              </summary>
              <p className="my-3 text-xs leading-5">
                Đối chiếu theo ngày cuối kỳ. Tách riêng hàng quá hạn và ưu tiên
                xuất lô còn dùng được có hạn gần nhất. Số ngày đủ bán không phải
                hạn sử dụng. Dòng chưa có ngày dựa vào số lượng cận hạn do cửa
                hàng cung cấp.
              </p>
              {!siaData.expiry.rows.length ? (
                <p>
                  Chưa có dữ liệu lô. Khi nhập tồn kho, bổ sung cột lots và
                  unit_name.
                </p>
              ) : (
                <SIAPaginatedSection rows={siaData.expiry.rows}>
                  {(rows) => (
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead>
                          <tr>
                            <th>Cửa hàng · Ngày chốt</th>
                            <th>Sản phẩm</th>
                            <th>Mã lô</th>
                            <th>Hạn dùng</th>
                            <th>Số lượng</th>
                            <th>Xử lý</th>
                          </tr>
                        </thead>
                        <tbody>
                          {rows.map((r) => (
                            <tr
                              key={r.store + "-" + r.sku + "-" + r.code}
                              className="border-t border-slate-200 dark:border-slate-800"
                            >
                              <td className="py-3">
                                {r.store} ·{" "}
                                {r.snapshot.split("-").reverse().join("/")}
                              </td>
                              <td>
                                {r.sku} · {r.product}
                              </td>
                              <td>{r.code ?? "Chưa rõ"}</td>
                              <td>
                                {r.expiry?.split("-").reverse().join("/") ??
                                  "Chưa rõ"}
                              </td>
                              <td>
                                {r.qty} {r.unit}
                              </td>
                              <td
                                className={
                                  r.days != null && r.days < 0
                                    ? "font-semibold text-rose-600"
                                    : "font-medium"
                                }
                              >
                                {r.days == null
                                  ? "Kiểm tra nhãn lô"
                                  : r.days < 0
                                    ? "Quá hạn · Tách riêng"
                                    : r.days === 0
                                      ? "Đến hạn hôm nay"
                                      : r.days <= 30
                                        ? "Ưu tiên xuất · còn " +
                                          r.days +
                                          " ngày"
                                        : "Còn " + r.days + " ngày"}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </SIAPaginatedSection>
              )}
            </details>
          )}
          <SIASectionTabs>
            <SIASection value="trend" label="inventoryTrend">
              <div className="sia-aligned-grid grid grid-cols-12 gap-4">
                <SIAPanel
                  className="col-span-12 @4xl:col-span-8"
                  title="Tồn kho và lượng bán theo thời gian"
                  subtitle={
                    siaData.trend_series.some(
                      (point) => point.inventory_units == null,
                    )
                      ? "Khoảng trống trên đường tồn kho là thời gian chưa có số liệu. Số 0 nghĩa là đã ghi nhận hết hàng."
                      : "Tồn kho tính theo số dư gần nhất đã ghi nhận."
                  }
                >
                  <SmartBITrendChart
                    data={
                      siaData.trend_series as unknown as Record<
                        string,
                        unknown
                      >[]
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
                  className="col-span-12 @4xl:col-span-4"
                  title="Số ngày còn đủ bán"
                  subtitle="Phân nhóm theo số ngày hàng trong kho còn đủ bán"
                >
                  <div className="space-y-4 text-xs tabular-nums">
                    {siaData.inventory_aging.map((b) => (
                      <div key={b.bucket}>
                        <div className="mb-1.5 flex flex-wrap justify-between gap-x-2">
                          <strong>{b.bucket}</strong>
                          <strong>{formatNum(b.units, 0)} đơn vị</strong>
                        </div>
                        <div
                          aria-hidden="true"
                          className="h-2 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800"
                        >
                          <div
                            className="h-full rounded-full bg-indigo-500"
                            style={{
                              width:
                                (100 * b.units) /
                                  Math.max(
                                    1,
                                    ...siaData.inventory_aging.map(
                                      (x) => x.units,
                                    ),
                                  ) +
                                "%",
                            }}
                          />
                        </div>
                        <div className="mt-1 text-slate-500 dark:text-slate-400">
                          {b.sku_count} mặt hàng
                          {!hideCostProfit && b.value !== null
                            ? " · " + formatVnd(b.value, true)
                            : ""}
                        </div>
                      </div>
                    ))}
                  </div>
                </SIAPanel>
              </div>
            </SIASection>
            <SIASection value="low-stock" label="lowStock">
              <SIAPanel
                title="Mặt hàng hết hoặc sắp hết"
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
                <SIAPaginatedSection rows={siaData.low_stock_skus}>
                  {(pageLowStock) => (
                    <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
                      <table>
                        <thead>
                          <tr>
                            <th className="text-start">Cửa hàng</th>
                            <th className="text-start">Mã hàng</th>
                            <th className="text-start">Sản phẩm</th>
                            <th className="text-center">Nhóm</th>
                            <th className="text-end">Tồn hiện tại</th>
                            <th className="text-end">Đang về</th>
                            <th className="text-end">Ngưỡng đặt thêm</th>
                            <th className="text-end">Đủ bán</th>
                            <th className="text-end">Số lượng đề xuất</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                          {pageLowStock.length === 0 ? (
                            <tr>
                              <td
                                colSpan={9}
                                className="py-8 text-center text-slate-500"
                              >
                                Tất cả mặt hàng hiện duy trì tồn kho trên ngưỡng
                                đặt thêm.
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
                                      item.days_until_stockout != null &&
                                      item.days_until_stockout <= 2
                                        ? "error"
                                        : "warning"
                                    }
                                  >
                                    {item.days_until_stockout == null
                                      ? "Chưa đủ dữ liệu"
                                      : formatNum(item.days_until_stockout, 1) +
                                        " ngày"}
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
            </SIASection>
            <SIASection value="slow-stock" label="slowStock">
              <SIAPanel
                title="Hàng tồn đọng & chậm luân chuyển"
                subtitle="Không phát sinh doanh số trong 90 ngày hoặc số ngày tồn vượt ngưỡng cấu hình"
              >
                <SIAPaginatedSection rows={siaData.dead_and_slow_stock}>
                  {(pageDeadStock) => (
                    <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
                      <table>
                        <thead>
                          <tr>
                            <th className="text-start">Mã hàng</th>
                            <th className="text-start">Tên sản phẩm</th>
                            <th className="text-start">Ngành hàng</th>
                            <th className="text-center">Nhóm hàng</th>
                            <th className="text-end">Số lượng tồn</th>
                            {!hideCostProfit && (
                              <th className="text-end">Giá trị vốn đọng</th>
                            )}
                            <th className="text-end">Số ngày đủ bán</th>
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
                                Hiện không có mặt hàng tồn đọng hoặc chậm luân
                                chuyển vượt ngưỡng cấu hình.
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
                                <td className="whitespace-nowrap">
                                  {row.category}
                                </td>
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
                                  {row.doh == null
                                    ? "Chưa có sức bán"
                                    : `${row.doh} ngày`}
                                </td>
                                <td className="whitespace-nowrap">
                                  <Badge
                                    color={
                                      row.is_dead_stock ? "error" : "warning"
                                    }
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
            </SIASection>
          </SIASectionTabs>
        </div>
      )}
    </>
  );
}

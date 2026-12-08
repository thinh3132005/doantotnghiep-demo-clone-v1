import { PageMeta } from "@/components/shared/page-meta";
import SmartBIFilterBar from "@/components/shared/smartbi-filter-bar";
import { Badge } from "@/components/ui/badge";
import { useSmartBI } from "@/contexts";
import {
  AlertIcon,
  BarChartIcon,
  BoxIcon,
  CartIcon,
  DollarIcon,
} from "@/icons";
import MetricCard from "@/pages/main/dashboard/ecommerce/components/metrics/metric-card";
import {
  buildQueryString,
  formatFullDate,
  formatNum,
  formatPct,
  formatVnd,
} from "@/services/smartbi-api";
import { Link } from "react-router";
import {
  SmartBIBarChart,
  SmartBIDonutChart,
  SmartBIScatterChart,
  SmartBITrendChart,
} from "./chart-widgets";

function GrowthBadge({ val }: { val: number | null | undefined }) {
  if (val === null || val === undefined) {
    return (
      <Badge color="light" size="sm">
        Kỳ trước: N/A
      </Badge>
    );
  }
  return (
    <Badge color={val >= 0 ? "success" : "error"} size="sm">
      {formatPct(val, true)}
    </Badge>
  );
}

export function SmartBIDashboardPage() {
  const { workspace, workspaceError, filters } = useSmartBI();
  const kpis = workspace?.kpis;
  const excelHref = `/api/analytics/reports/?${buildQueryString({
    location: filters.location,
    category: filters.category,
    source_kind: filters.source_kind,
    start_date: filters.start_date,
    end_date: filters.end_date,
    export: "xlsx",
  })}`;

  return (
    <>
      <PageMeta
        title="Dashboard BI Tổng quan | SmartBI AI"
        description="Tổng quan KPI doanh thu, lợi nhuận gộp, tồn kho, dự báo 30 ngày và cảnh báo bất thường AI"
      />
      <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
            Dashboard Phân tích Bán hàng & Tồn kho
          </h1>
          <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
            Tổng hợp đa chiều từ dữ liệu bán hàng – tồn kho, kết hợp cảnh báo bất
            thường và dự báo xu hướng AI.
          </p>
        </div>
        <a
          href={excelHref}
          className="inline-flex h-10 shrink-0 items-center rounded-xl bg-emerald-600 px-4 text-xs font-semibold text-white transition hover:bg-emerald-700"
        >
          Xuất File Excel Số lượng Hàng
        </a>
      </div>

      <SmartBIFilterBar />

      {workspaceError && (
        <div className="mb-5 rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
          {workspaceError}
        </div>
      )}

      {kpis && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4 md:gap-6">
          <MetricCard
            icon={<DollarIcon />}
            title="Doanh thu thuần"
            value={formatVnd(kpis.net_revenue, true)}
            badge={<GrowthBadge val={kpis.revenue_growth_pct} />}
          >
            <p className="mt-3 text-xs text-gray-500 dark:text-gray-400">
              Doanh thu gộp: {formatVnd(kpis.gross_revenue, true)} · Chiết khấu:{" "}
              {formatVnd(kpis.discount_amount, true)}
            </p>
          </MetricCard>

          <MetricCard
            icon={<BarChartIcon />}
            title="Lợi nhuận gộp"
            value={formatVnd(kpis.gross_profit, true)}
            badge={<GrowthBadge val={kpis.profit_growth_pct} />}
          >
            <p className="mt-3 text-xs text-gray-500 dark:text-gray-400">
              Biên lợi nhuận gộp:{" "}
              <strong className="text-gray-700 dark:text-gray-200">
                {formatPct(kpis.gross_margin_pct)}
              </strong>{" "}
              · Giá vốn: {formatVnd(kpis.cogs, true)}
            </p>
          </MetricCard>

          <MetricCard
            icon={<CartIcon />}
            title="Đơn hàng hợp lệ"
            value={`${kpis.valid_orders.toLocaleString("vi-VN")} đơn`}
            badge={<GrowthBadge val={kpis.orders_growth_pct} />}
          >
            <p className="mt-3 text-xs text-gray-500 dark:text-gray-400">
              AOV: <strong>{formatVnd(kpis.aov)}</strong> · Hoàn trả:{" "}
              {formatPct(kpis.return_rate_pct)}
            </p>
          </MetricCard>

          <MetricCard
            icon={<BoxIcon />}
            title="Giá trị Tồn kho cuối kỳ"
            value={formatVnd(kpis.ending_inventory_value, true)}
            badge={
              <Badge color="info" size="sm">
                GMROI {formatNum(kpis.gmroi, 2)}
              </Badge>
            }
          >
            <p className="mt-3 text-xs text-gray-500 dark:text-gray-400">
              Vòng quay: <strong>{formatNum(kpis.inventory_turnover, 2, "x")}</strong>{" "}
              · DIO: <strong>{formatNum(kpis.dio, 1, " ngày")}</strong>
            </p>
          </MetricCard>
        </div>
      )}

      {workspace && (
        <>
          <div className="mt-6 grid grid-cols-12 gap-4 md:gap-6">
            <div className="col-span-12 rounded-2xl border border-gray-200 bg-white p-5 sm:p-6 xl:col-span-8 dark:border-gray-800 dark:bg-white/3">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-base font-semibold text-gray-800 dark:text-white">
                    Xu hướng Doanh thu thuần & Lợi nhuận gộp theo ngày
                  </h3>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Biến thiên theo chuỗi thời gian trong kỳ lọc
                  </p>
                </div>
                <Link
                  to="/ai/explanations"
                  className="text-xs font-semibold text-brand-500 hover:text-brand-600"
                >
                  Giải thích biến động →
                </Link>
              </div>
              <SmartBITrendChart
                data={workspace.daily_trend as unknown as Record<string, unknown>[]}
                xKey="date"
                series={[
                  { key: "net_revenue", name: "Doanh thu thuần", color: "#465FFF" },
                  { key: "gross_profit", name: "Lợi nhuận gộp", color: "#12B76A" },
                ]}
              />
            </div>

            <div className="col-span-12 rounded-2xl border border-gray-200 bg-white p-5 sm:p-6 xl:col-span-4 dark:border-gray-800 dark:bg-white/3">
              <div className="mb-4">
                <h3 className="text-base font-semibold text-gray-800 dark:text-white">
                  Cơ cấu Doanh thu theo Danh mục
                </h3>
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  Phân bổ tỷ trọng ngành hàng FMCG
                </p>
              </div>
              <SmartBIDonutChart
                data={workspace.by_category as unknown as Record<string, unknown>[]}
                labelKey="category"
                valueKey="net_revenue"
              />
            </div>
          </div>

          <div className="mt-6 grid grid-cols-12 gap-4 md:gap-6">
            <div className="col-span-12 rounded-2xl border border-gray-200 bg-white p-5 sm:p-6 xl:col-span-6 dark:border-gray-800 dark:bg-white/3">
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <h3 className="text-base font-semibold text-gray-800 dark:text-white">
                    So sánh Hiệu quả giữa các Cửa hàng
                  </h3>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Doanh thu thuần, lợi nhuận gộp và giá trị tồn cuối kỳ
                  </p>
                </div>
              </div>
              <SmartBIBarChart
                data={workspace.by_store as unknown as Record<string, unknown>[]}
                xKey="store_code"
                series={[
                  { key: "net_revenue", name: "Doanh thu thuần", color: "#465FFF" },
                  { key: "gross_profit", name: "Lợi nhuận gộp", color: "#12B76A" },
                  {
                    key: "ending_inventory_value",
                    name: "Tồn cuối kỳ",
                    color: "#F79009",
                  },
                ]}
              />
            </div>

            <div className="col-span-12 rounded-2xl border border-gray-200 bg-white p-5 sm:p-6 xl:col-span-6 dark:border-gray-800 dark:bg-white/3">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-base font-semibold text-gray-800 dark:text-white">
                    Dự báo 30 ngày & Cảnh báo Bất thường gần nhất
                  </h3>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Dự báo 30 ngày tới:{" "}
                    <strong className="text-brand-600 dark:text-brand-400">
                      {formatVnd(
                        workspace.forecast_preview.horizon_totals?.["30"],
                        true,
                      )}
                    </strong>{" "}
                    · {workspace.forecast_preview.selected_model_label || "N/A"}
                  </p>
                </div>
                <Link
                  to="/ai/forecasting"
                  className="text-xs font-semibold text-brand-500 hover:text-brand-600"
                >
                  Xem dự báo chi tiết →
                </Link>
              </div>

              {workspace.recent_anomalies.length === 0 ? (
                <p className="py-10 text-center text-sm text-gray-500 dark:text-gray-400">
                  Không có điểm bất thường vượt ngưỡng cảnh báo.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-start text-xs text-gray-800 dark:text-white">
                    <thead>
                      <tr className="border-b border-gray-100 text-gray-600 dark:border-gray-800 dark:text-white">
                        <th className="pb-2.5 text-start font-semibold">Ngày</th>
                        <th className="pb-2.5 text-start font-semibold">Mức độ</th>
                        <th className="pb-2.5 text-start font-semibold">
                          Chẩn đoán AI
                        </th>
                        <th className="pb-2.5 text-end font-semibold">Score</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
                      {workspace.recent_anomalies.map((anom, idx) => (
                        <tr key={idx}>
                          <td className="py-3 font-semibold text-gray-800 dark:text-white">
                            {formatFullDate(anom.date)}
                          </td>
                          <td className="py-3">
                            <Badge
                              size="sm"
                              color={
                                anom.severity === "high"
                                  ? "error"
                                  : anom.severity === "medium"
                                    ? "warning"
                                    : "info"
                              }
                            >
                              {anom.severity === "high"
                                ? "Cao"
                                : anom.severity === "medium"
                                  ? "Trung bình"
                                  : "Thấp"}
                            </Badge>
                          </td>
                          <td className="py-3 pe-2 text-gray-700 dark:text-white">
                            {anom.explanation}
                          </td>
                          <td className="py-3 text-end font-mono font-semibold text-gray-800 dark:text-white">
                            {anom.anomaly_score.toFixed(3)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>

          <div className="mt-6 rounded-2xl border border-gray-200 bg-white p-5 sm:p-6 dark:border-gray-800 dark:bg-white/3">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-base font-semibold text-gray-800 dark:text-white">
                  Trực quan Số lượng Hàng Bán ra & Tồn kho cuối kỳ theo Sản phẩm
                </h3>
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  Tổng lượng bán:{" "}
                  <strong className="text-gray-800 dark:text-white">
                    {formatNum(workspace.kpis.units_sold, 0)} đơn vị
                  </strong>{" "}
                  · Tồn kho cuối kỳ:{" "}
                  <strong className="text-gray-800 dark:text-white">
                    {formatNum(workspace.kpis.ending_inventory_units, 0)} đơn vị
                  </strong>{" "}
                  · Hàng cận hạn:{" "}
                  <strong className="text-amber-600 dark:text-amber-400">
                    {formatNum(workspace.kpis.expiring_soon_units, 0)} đơn vị
                  </strong>
                </p>
              </div>
              <Link
                to="/bi/inventory"
                className="text-xs font-semibold text-brand-500 hover:text-brand-600"
              >
                Chi tiết số lượng tồn kho →
              </Link>
            </div>
            <SmartBIBarChart
              data={
                [...workspace.sku_performance].sort(
                  (a, b) => b.units_sold - a.units_sold,
                ) as unknown as Record<string, unknown>[]
              }
              xKey="sku"
              isCurrency={false}
              height={320}
              series={[
                {
                  key: "units_sold",
                  name: "Số lượng bán ra",
                  color: "#465FFF",
                },
                {
                  key: "ending_inventory_units",
                  name: "Số lượng tồn cuối kỳ",
                  color: "#12B76A",
                },
                {
                  key: "expiring_soon_units",
                  name: "Số lượng cận hạn",
                  color: "#F79009",
                },
              ]}
            />
          </div>
        </>
      )}
    </>
  );
}

export function SalesAnalyticsPage() {
  const { workspace } = useSmartBI();
  const kpis = workspace?.kpis;

  return (
    <>
      <PageMeta
        title="Phân tích Bán hàng & ABC Pareto | SmartBI AI"
        description="Phân tích doanh thu, đơn hàng, biên lợi nhuận gộp, hoàn trả và xếp hạng ABC Pareto"
      />
      <div className="mb-5">
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
          Phân tích Bán hàng & Danh mục ABC
        </h1>
        <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
          Theo dõi doanh thu gộp, doanh thu thuần, chiết khấu, hoàn trả và xếp
          hạng sản phẩm theo tỷ trọng doanh thu lũy kế.
        </p>
      </div>

      <SmartBIFilterBar />

      {workspace && kpis && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <MetricCard
              icon={<DollarIcon />}
              title="Doanh thu gộp"
              value={formatVnd(kpis.gross_revenue, true)}
              badge={
                <Badge color="info" size="sm">
                  CK {formatVnd(kpis.discount_amount, true)}
                </Badge>
              }
            />
            <MetricCard
              icon={<DollarIcon />}
              title="Doanh thu thuần"
              value={formatVnd(kpis.net_revenue, true)}
              badge={<GrowthBadge val={kpis.revenue_growth_pct} />}
            />
            <MetricCard
              icon={<CartIcon />}
              title="Giá trị đơn trung bình"
              value={formatVnd(kpis.aov)}
              badge={
                <Badge color="success" size="sm">
                  {kpis.valid_orders.toLocaleString("vi-VN")} đơn
                </Badge>
              }
            />
            <MetricCard
              icon={<AlertIcon />}
              title="Tỷ lệ hoàn trả"
              value={formatPct(kpis.return_rate_pct)}
              badge={
                <Badge color="warning" size="sm">
                  {formatNum(kpis.return_units, 0, " đv")}
                </Badge>
              }
            />
          </div>

          <div className="grid grid-cols-12 gap-6">
            <div className="col-span-12 rounded-2xl border border-gray-200 bg-white p-6 xl:col-span-7 dark:border-gray-800 dark:bg-white/3">
              <h3 className="mb-4 text-base font-semibold text-gray-800 dark:text-white">
                Diễn biến Sản lượng bán & Đơn hàng theo ngày
              </h3>
              <SmartBITrendChart
                data={workspace.daily_trend as unknown as Record<string, unknown>[]}
                xKey="date"
                isCurrency={false}
                series={[
                  { key: "units_sold", name: "Sản lượng bán", color: "#465FFF" },
                  { key: "orders_count", name: "Số đơn hợp lệ", color: "#12B76A" },
                ]}
              />
            </div>

            <div className="col-span-12 rounded-2xl border border-gray-200 bg-white p-6 xl:col-span-5 dark:border-gray-800 dark:bg-white/3">
              <h3 className="mb-4 text-base font-semibold text-gray-800 dark:text-white">
                Doanh thu & Lợi nhuận gộp theo Danh mục
              </h3>
              <SmartBIBarChart
                data={workspace.by_category as unknown as Record<string, unknown>[]}
                xKey="category"
                series={[
                  { key: "net_revenue", name: "Doanh thu thuần", color: "#465FFF" },
                  { key: "gross_profit", name: "Lợi nhuận gộp", color: "#12B76A" },
                ]}
              />
            </div>
          </div>

          <div className="rounded-2xl border border-gray-200 bg-white p-6 dark:border-gray-800 dark:bg-white/3">
            <h3 className="mb-4 text-base font-semibold text-gray-800 dark:text-white">
              Bảng Xếp hạng Top SKU & Phân tích ABC Pareto
            </h3>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-gray-800 dark:text-white">
                <thead>
                  <tr className="border-b border-gray-200 text-gray-600 dark:border-gray-800 dark:text-white">
                    <th className="py-3 text-start">Mã SKU</th>
                    <th className="py-3 text-start">Tên sản phẩm</th>
                    <th className="py-3 text-start">Danh mục</th>
                    <th className="py-3 text-center">Nhóm ABC</th>
                    <th className="py-3 text-end">Lượng bán</th>
                    <th className="py-3 text-end">Doanh thu thuần</th>
                    <th className="py-3 text-end">Tỷ trọng</th>
                    <th className="py-3 text-end">Lũy kế</th>
                    <th className="py-3 text-end">Biên gộp</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
                  {workspace.sku_performance.map((row) => (
                    <tr key={row.sku}>
                      <td className="py-3 font-semibold text-gray-900 dark:text-white">
                        {row.sku}
                      </td>
                      <td className="py-3 text-gray-700 dark:text-white">
                        {row.product_name}
                      </td>
                      <td className="py-3 text-gray-600 dark:text-white">
                        {row.category}
                      </td>
                      <td className="py-3 text-center">
                        <Badge
                          size="sm"
                          color={
                            row.abc_class === "A"
                              ? "success"
                              : row.abc_class === "B"
                                ? "warning"
                                : "light"
                          }
                        >
                          {row.abc_class}
                        </Badge>
                      </td>
                      <td className="py-3 text-end dark:text-white">
                        {formatNum(row.units_sold, 0)}
                      </td>
                      <td className="py-3 text-end font-semibold text-gray-800 dark:text-white">
                        {formatVnd(row.net_revenue)}
                      </td>
                      <td className="py-3 text-end dark:text-white">
                        {formatPct(row.revenue_share_pct)}
                      </td>
                      <td className="py-3 text-end dark:text-white">
                        {formatPct(row.cumulative_share_pct)}
                      </td>
                      <td className="py-3 text-end dark:text-white">
                        {formatPct(row.gross_margin_pct)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

export function InventoryAnalyticsPage() {
  const { workspace, filters } = useSmartBI();
  const kpis = workspace?.kpis;
  const excelHref = `/api/analytics/reports/?${buildQueryString({
    location: filters.location,
    category: filters.category,
    source_kind: filters.source_kind,
    start_date: filters.start_date,
    end_date: filters.end_date,
    export: "xlsx",
  })}`;

  return (
    <>
      <PageMeta
        title="Phân tích Tồn kho, Vòng quay & Tuổi kho | SmartBI AI"
        description="Phân tích giá trị tồn kho bình quân, vòng quay, DIO, tỷ lệ hết hàng và hàng cận hạn"
      />
      <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
            Phân tích Tồn kho, Vòng quay & Cận hạn
          </h1>
          <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
            Theo dõi số lượng tồn kho, tốc độ quay vòng vốn, số ngày lưu kho và
            lượng hàng sắp hết hạn.
          </p>
        </div>
        <a
          href={excelHref}
          className="inline-flex h-10 shrink-0 items-center rounded-xl bg-emerald-600 px-4 text-xs font-semibold text-white transition hover:bg-emerald-700"
        >
          Xuất File Excel Số lượng Hàng
        </a>
      </div>

      <SmartBIFilterBar />

      {workspace && kpis && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <MetricCard
              icon={<BoxIcon />}
              title="Tồn kho bình quân kỳ"
              value={formatVnd(kpis.avg_inventory_value, true)}
              badge={
                <Badge color="info" size="sm">
                  Cuối kỳ: {formatVnd(kpis.ending_inventory_value, true)}
                </Badge>
              }
            />
            <MetricCard
              icon={<BarChartIcon />}
              title="Vòng quay tồn kho"
              value={formatNum(kpis.inventory_turnover, 2, " vòng")}
              badge={
                <Badge color="success" size="sm">
                  DIO {formatNum(kpis.dio, 1, " ngày")}
                </Badge>
              }
            />
            <MetricCard
              icon={<CartIcon />}
              title="Tỷ lệ tiêu thụ"
              value={formatPct(kpis.sell_through_pct)}
              badge={
                <Badge color="info" size="sm">
                  {formatNum(kpis.ending_inventory_units, 0, " đv tồn")}
                </Badge>
              }
            />
            <MetricCard
              icon={<AlertIcon />}
              title="Cận hạn & Tỷ lệ hết hàng"
              value={`${formatNum(kpis.expiring_soon_units, 0)} đv`}
              badge={
                <Badge color="warning" size="sm">
                  Hết hàng {formatPct(kpis.stockout_rate_pct)}
                </Badge>
              }
            />
          </div>

          <div className="grid grid-cols-12 gap-6">
            <div className="col-span-12 rounded-2xl border border-gray-200 bg-white p-6 xl:col-span-8 dark:border-gray-800 dark:bg-white/3">
              <h3 className="mb-4 text-base font-semibold text-gray-800 dark:text-white">
                Biến thiên Giá trị Tồn kho theo ngày
              </h3>
              <SmartBITrendChart
                data={workspace.daily_trend as unknown as Record<string, unknown>[]}
                xKey="date"
                series={[
                  {
                    key: "inventory_value",
                    name: "Giá trị tồn kho cuối ngày",
                    color: "#F79009",
                  },
                ]}
              />
            </div>

            <div className="col-span-12 rounded-2xl border border-gray-200 bg-white p-6 xl:col-span-4 dark:border-gray-800 dark:bg-white/3">
              <h3 className="mb-4 text-base font-semibold text-gray-800 dark:text-white">
                Phân bổ Giá trị Tồn cuối kỳ theo Danh mục
              </h3>
              <SmartBIDonutChart
                data={workspace.by_category as unknown as Record<string, unknown>[]}
                labelKey="category"
                valueKey="ending_inventory_value"
              />
            </div>
          </div>

          <div className="rounded-2xl border border-gray-200 bg-white p-6 dark:border-gray-800 dark:bg-white/3">
            <h3 className="mb-4 text-base font-semibold text-gray-800 dark:text-white">
              So sánh Số lượng Bán ra, Tồn kho cuối kỳ & Hàng cận hạn theo Danh mục
            </h3>
            <SmartBIBarChart
              data={workspace.by_category as unknown as Record<string, unknown>[]}
              xKey="category"
              isCurrency={false}
              height={280}
              series={[
                {
                  key: "units_sold",
                  name: "Số lượng bán ra",
                  color: "#465FFF",
                },
                {
                  key: "ending_inventory_units",
                  name: "Số lượng tồn cuối kỳ",
                  color: "#12B76A",
                },
                {
                  key: "expiring_soon_units",
                  name: "Số lượng cận hạn",
                  color: "#F79009",
                },
              ]}
            />
          </div>

          <div className="rounded-2xl border border-gray-200 bg-white p-6 dark:border-gray-800 dark:bg-white/3">
            <h3 className="mb-4 text-base font-semibold text-gray-800 dark:text-white">
              Chi tiết Hàng chậm luân chuyển, DIO & Lượng cận hạn theo SKU
            </h3>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-gray-800 dark:text-white">
                <thead>
                  <tr className="border-b border-gray-200 text-gray-600 dark:border-gray-800 dark:text-white">
                    <th className="py-3 text-start">SKU</th>
                    <th className="py-3 text-start">Sản phẩm</th>
                    <th className="py-3 text-end">Tồn cuối kỳ</th>
                    <th className="py-3 text-end">Giá trị tồn TB</th>
                    <th className="py-3 text-end">Vòng quay</th>
                    <th className="py-3 text-end">Số ngày tồn kho</th>
                    <th className="py-3 text-end">Tỷ lệ tiêu thụ</th>
                    <th className="py-3 text-end">Hàng cận hạn</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
                  {[...workspace.sku_performance]
                    .sort((a, b) => (b.dio ?? 0) - (a.dio ?? 0))
                    .map((row) => (
                      <tr key={row.sku}>
                        <td className="py-3 font-semibold text-gray-900 dark:text-white">
                          {row.sku}
                        </td>
                        <td className="py-3 text-gray-700 dark:text-white">
                          {row.product_name}
                        </td>
                        <td className="py-3 text-end dark:text-white">
                          {formatNum(row.ending_inventory_units, 0)}
                        </td>
                        <td className="py-3 text-end font-semibold text-gray-800 dark:text-white">
                          {formatVnd(row.avg_inventory_value)}
                        </td>
                        <td className="py-3 text-end dark:text-white">
                          {formatNum(row.inventory_turnover, 2)}
                        </td>
                        <td className="py-3 text-end">
                          <Badge
                            size="sm"
                            color={
                              (row.dio ?? 0) > 35
                                ? "error"
                                : (row.dio ?? 0) > 20
                                  ? "warning"
                                  : "success"
                            }
                          >
                            {formatNum(row.dio, 1, " ngày")}
                          </Badge>
                        </td>
                        <td className="py-3 text-end dark:text-white">
                          {formatPct(row.sell_through_pct)}
                        </td>
                        <td className="py-3 text-end font-semibold text-amber-600 dark:text-white">
                          {formatNum(row.expiring_soon_units, 0)}
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

export function CombinedAnalyticsPage() {
  const { workspace } = useSmartBI();
  const matrix = workspace?.matrix;

  return (
    <>
      <PageMeta
        title="Ma trận Bán – Tồn & Hiệu quả Vốn GMROI | SmartBI AI"
        description="Phân tích tương quan tốc độ bán và tồn kho 4 góc phần tư, GMROI và vốn ứ đọng"
      />
      <div className="mb-5">
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
          Phân tích Kết hợp Bán – Tồn & Hiệu quả Vốn GMROI
        </h1>
        <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
          Ma trận 4 nhóm giúp nhận diện đồng thời nguy cơ đứt hàng ở nhóm bán
          nhanh và nguy cơ ứ đọng vốn ở nhóm bán chậm.
        </p>
      </div>

      <SmartBIFilterBar />

      {workspace && matrix && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <div className="rounded-2xl border border-amber-200 bg-amber-50/70 p-5 dark:border-amber-500/30 dark:bg-amber-500/10">
              <Badge color="warning" size="sm">
                Kiểm tra thiếu hàng
              </Badge>
              <h4 className="mt-3 text-2xl font-bold text-gray-900 dark:text-white">
                {matrix.quadrant_counts.FAST_LOW || 0} SKU
              </h4>
              <p className="mt-1 text-sm font-semibold text-gray-800 dark:text-gray-200">
                Bán nhanh – Tồn thấp
              </p>
              <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
                Ưu tiên kiểm tra bổ sung từ Kho trung tâm
              </p>
            </div>

            <div className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-5 dark:border-emerald-500/30 dark:bg-emerald-500/10">
              <Badge color="success" size="sm">
                Nhóm chủ lực
              </Badge>
              <h4 className="mt-3 text-2xl font-bold text-gray-900 dark:text-white">
                {matrix.quadrant_counts.FAST_HIGH || 0} SKU
              </h4>
              <p className="mt-1 text-sm font-semibold text-gray-800 dark:text-gray-200">
                Bán nhanh – Tồn cao
              </p>
              <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
                Đảm bảo doanh số, theo dõi hiệu quả vốn
              </p>
            </div>

            <div className="rounded-2xl border border-gray-200 bg-white p-5 dark:border-gray-800 dark:bg-white/3">
              <Badge color="info" size="sm">
                Danh mục ngách
              </Badge>
              <h4 className="mt-3 text-2xl font-bold text-gray-900 dark:text-white">
                {matrix.quadrant_counts.SLOW_LOW || 0} SKU
              </h4>
              <p className="mt-1 text-sm font-semibold text-gray-800 dark:text-gray-200">
                Bán chậm – Tồn thấp
              </p>
              <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
                Giữ mức tồn tinh gọn theo nhu cầu cơ bản
              </p>
            </div>

            <div className="rounded-2xl border border-red-200 bg-red-50/70 p-5 dark:border-red-500/30 dark:bg-red-500/10">
              <Badge color="error" size="sm">
                Nguy cơ ứ đọng vốn
              </Badge>
              <h4 className="mt-3 text-2xl font-bold text-gray-900 dark:text-white">
                {matrix.quadrant_counts.SLOW_HIGH || 0} SKU
              </h4>
              <p className="mt-1 text-sm font-semibold text-gray-800 dark:text-gray-200">
                Bán chậm – Tồn cao
              </p>
              <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
                Cần rà soát phân bổ hoặc kích cầu tiêu thụ
              </p>
            </div>
          </div>

          <div className="rounded-2xl border border-gray-200 bg-white p-6 dark:border-gray-800 dark:bg-white/3">
            <div className="mb-4">
              <h3 className="text-base font-semibold text-gray-800 dark:text-white">
                Biểu đồ Phân tán Ma trận Bán hàng – Tồn kho theo SKU
              </h3>
              <p className="text-xs text-gray-500 dark:text-gray-400">
                Ngưỡng trung vị phân tách: Tốc độ bán{" "}
                <strong>{matrix.velocity_threshold} đv/ngày</strong> · Tồn bình
                quân <strong>{formatVnd(matrix.inventory_threshold, true)}</strong>
              </p>
            </div>
            <SmartBIScatterChart
              points={matrix.items.map((item) => ({
                label: item.sku,
                x: item.daily_units_sold,
                y: item.avg_inventory_value,
                group: item.quadrant_label || "Khác",
              }))}
              xLabel="Tốc độ bán bình quân mỗi ngày"
              yLabel="Giá trị tồn kho bình quân"
              yIsCurrency
            />
          </div>

          <div className="rounded-2xl border border-gray-200 bg-white p-6 dark:border-gray-800 dark:bg-white/3">
            <h3 className="mb-4 text-base font-semibold text-gray-800 dark:text-white">
              Bảng Xếp hạng GMROI & Hiệu quả Tương quan Bán – Tồn
            </h3>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-gray-800 dark:text-white">
                <thead>
                  <tr className="border-b border-gray-200 text-gray-600 dark:border-gray-800 dark:text-white">
                    <th className="py-3 text-start">SKU</th>
                    <th className="py-3 text-start">Sản phẩm</th>
                    <th className="py-3 text-start">Phân nhóm Ma trận</th>
                    <th className="py-3 text-end">Tốc độ bán/ngày</th>
                    <th className="py-3 text-end">Lợi nhuận gộp</th>
                    <th className="py-3 text-end">Tồn bình quân</th>
                    <th className="py-3 text-end">GMROI</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
                  {[...matrix.items]
                    .sort((a, b) => (b.gmroi ?? 0) - (a.gmroi ?? 0))
                    .map((item) => (
                      <tr key={item.sku}>
                        <td className="py-3 font-semibold text-gray-900 dark:text-white">
                          {item.sku}
                        </td>
                        <td className="py-3 text-gray-700 dark:text-white">
                          {item.product_name}
                        </td>
                        <td className="py-3 text-gray-600 dark:text-white">
                          {item.quadrant_label}
                        </td>
                        <td className="py-3 text-end dark:text-white">
                          {formatNum(item.daily_units_sold, 2, " đv")}
                        </td>
                        <td className="py-3 text-end dark:text-white">
                          {formatVnd(item.gross_profit)}
                        </td>
                        <td className="py-3 text-end dark:text-white">
                          {formatVnd(item.avg_inventory_value)}
                        </td>
                        <td className="py-3 text-end font-bold text-brand-600 dark:text-white">
                          {formatNum(item.gmroi, 3)}
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

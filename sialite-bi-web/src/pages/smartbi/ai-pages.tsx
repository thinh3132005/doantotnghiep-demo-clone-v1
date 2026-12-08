import { PageMeta } from "@/components/shared/page-meta";
import SmartBIFilterBar from "@/components/shared/smartbi-filter-bar";
import { Badge } from "@/components/ui/badge";
import { useSmartBI } from "@/contexts";
import {
  apiGet,
  buildQueryString,
  formatFullDate,
  formatNum,
  formatPct,
  formatVnd,
  type AIInsightsPayload,
} from "@/services/smartbi-api";
import { useEffect, useState } from "react";
import {
  SmartBIBarChart,
  SmartBIForecastChart,
  SmartBIScatterChart,
  SmartBITrendChart,
  SmartBIWaterfallChart,
} from "./chart-widgets";

function useAIInsights(extraParams: Record<string, string>) {
  const { filters } = useSmartBI();
  const [data, setData] = useState<AIInsightsPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const extraKey = JSON.stringify(extraParams);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError("");
    const parsedExtra = JSON.parse(extraKey) as Record<string, string>;
    const q = buildQueryString({
      location: filters.location,
      category: filters.category,
      source_kind: filters.source_kind,
      start_date: filters.start_date,
      end_date: filters.end_date,
      ...parsedExtra,
    });
    apiGet<AIInsightsPayload>(
      `/api/analytics/ai-insights/?${q}`,
      controller.signal,
    )
      .then((res) => {
        if (!controller.signal.aborted) setData(res);
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) {
          setError(
            err instanceof Error ? err.message : "Không tải được kết quả AI.",
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [filters, extraKey]);

  return { data, loading, error };
}

export function AIForecastingPage() {
  const [target, setTarget] = useState("net_revenue");
  const [horizon, setHorizon] = useState("30");
  const [model, setModel] = useState("");
  const { data, loading, error } = useAIInsights({
    target,
    horizon,
    model,
  });

  const fc = data?.forecast;
  const isCurrency = target !== "units_sold";

  return (
    <>
      <PageMeta
        title="Dự báo Kinh doanh & Phân tích Mùa vụ | SmartBI AI"
        description="Dự báo chuỗi thời gian, đối chứng mô hình và phân tích chu kỳ mùa vụ"
      />
      <div className="mb-5 flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
            Dự báo Kinh doanh & Phân tích Mùa vụ
          </h1>
          <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
            Kiểm định cuốn chiếu theo thời gian giữa mô hình Seasonal Naive,
            Holt-Winters và Hồi quy Ridge đặc trưng trễ.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <select
            value={target}
            onChange={(e) => setTarget(e.target.value)}
            className="h-10 rounded-xl border border-gray-200 bg-white px-3 text-xs font-semibold text-gray-800 dark:border-gray-700 dark:bg-gray-900 dark:text-gray-100"
          >
            <option value="net_revenue">Mục tiêu: Doanh thu thuần</option>
            <option value="gross_profit">Mục tiêu: Lợi nhuận gộp</option>
            <option value="units_sold">Mục tiêu: Sản lượng bán</option>
          </select>

          <select
            value={horizon}
            onChange={(e) => setHorizon(e.target.value)}
            className="h-10 rounded-xl border border-gray-200 bg-white px-3 text-xs font-semibold text-gray-800 dark:border-gray-700 dark:bg-gray-900 dark:text-gray-100"
          >
            <option value="7">Chân trời: 7 ngày</option>
            <option value="14">Chân trời: 14 ngày</option>
            <option value="30">Chân trời: 30 ngày</option>
            <option value="60">Chân trời: 60 ngày</option>
            <option value="90">Chân trời: 90 ngày</option>
          </select>

          <select
            value={model}
            onChange={(e) => setModel(e.target.value)}
            className="h-10 rounded-xl border border-gray-200 bg-white px-3 text-xs font-semibold text-gray-800 dark:border-gray-700 dark:bg-gray-900 dark:text-gray-100"
          >
            <option value="">Tự động chọn mô hình tối ưu</option>
            <option value="holt-winters-weekly">Holt-Winters Mùa vụ tuần</option>
            <option value="ridge-lag-ml">Hồi quy Ridge Đặc trưng trễ</option>
            <option value="seasonal-naive-7d">Seasonal Naive 7 ngày</option>
          </select>
        </div>
      </div>

      <SmartBIFilterBar />

      {error && (
        <div className="mb-4 rounded-xl bg-red-50 p-4 text-xs text-red-700">
          {error}
        </div>
      )}
      {loading && !fc && (
        <p className="py-10 text-sm text-gray-500">
          Đang huấn luyện và đối chứng các mô hình dự báo…
        </p>
      )}

      {fc && (
        <div className="space-y-6">
          {fc.status !== "READY" ? (
            <div className="rounded-2xl border border-amber-200 bg-amber-50 p-5 text-sm text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
              {fc.message}
            </div>
          ) : (
            <>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <div className="rounded-2xl border border-gray-200 bg-white p-5 dark:border-gray-800 dark:bg-white/3">
                  <span className="text-xs text-gray-500 dark:text-gray-400">
                    Tổng dự báo {fc.horizon} ngày tới
                  </span>
                  <h3 className="mt-2 text-2xl font-bold text-brand-600 dark:text-brand-400">
                    {isCurrency
                      ? formatVnd(
                          fc.horizon_totals?.[String(fc.horizon)],
                          true,
                        )
                      : formatNum(
                          fc.horizon_totals?.[String(fc.horizon)],
                          0,
                          " đv",
                        )}
                  </h3>
                  <p className="mt-1 text-xs text-gray-500">
                    Mô hình áp dụng: {fc.selected_model_label}
                  </p>
                </div>

                <div className="rounded-2xl border border-gray-200 bg-white p-5 dark:border-gray-800 dark:bg-white/3">
                  <span className="text-xs text-gray-500 dark:text-gray-400">
                    Dự báo ngắn hạn 7 ngày đầu
                  </span>
                  <h3 className="mt-2 text-2xl font-bold text-gray-900 dark:text-white">
                    {isCurrency
                      ? formatVnd(fc.horizon_totals?.["7"], true)
                      : formatNum(fc.horizon_totals?.["7"], 0, " đv")}
                  </h3>
                  <p className="mt-1 text-xs text-gray-500">
                    Dữ liệu huấn luyện: {fc.observed_days} ngày quan sát
                  </p>
                </div>

                <div className="rounded-2xl border border-gray-200 bg-white p-5 dark:border-gray-800 dark:bg-white/3">
                  <span className="text-xs text-gray-500 dark:text-gray-400">
                    Sai số WAPE thấp nhất trên tập kiểm định
                  </span>
                  <h3 className="mt-2 text-2xl font-bold text-emerald-600 dark:text-emerald-400">
                    {formatPct(fc.model_comparison[0]?.wape_pct)}
                  </h3>
                  <p className="mt-1 text-xs text-gray-500">
                    Độ lệch chuẩn phần dư:{" "}
                    {isCurrency
                      ? formatVnd(fc.residual_std, true)
                      : formatNum(fc.residual_std, 1)}
                  </p>
                </div>
              </div>

              <div className="rounded-2xl border border-gray-200 bg-white p-6 dark:border-gray-800 dark:bg-white/3">
                <h3 className="mb-4 text-base font-semibold text-gray-800 dark:text-white">
                  Biểu đồ Thực tế – Dự báo & Khoảng tin cậy {fc.horizon} ngày
                </h3>
                <SmartBIForecastChart
                  history={fc.history}
                  forecast={fc.forecast}
                  isCurrency={isCurrency}
                />
              </div>

              <div className="grid grid-cols-12 gap-6">
                <div className="col-span-12 rounded-2xl border border-gray-200 bg-white p-6 xl:col-span-7 dark:border-gray-800 dark:bg-white/3">
                  <h3 className="mb-4 text-base font-semibold text-gray-800 dark:text-white">
                    Bảng Đối chứng Hiệu quả Mô hình Dự báo
                  </h3>
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs text-gray-800 dark:text-white">
                      <thead>
                        <tr className="border-b border-gray-200 text-gray-600 dark:border-gray-800 dark:text-white">
                          <th className="py-2.5 text-start">Mô hình</th>
                          <th className="py-2.5 text-end">Tập kiểm thử</th>
                          <th className="py-2.5 text-end">MAE</th>
                          <th className="py-2.5 text-end">RMSE</th>
                          <th className="py-2.5 text-end">WAPE</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
                        {fc.model_comparison.map((m) => (
                          <tr key={m.model_code}>
                            <td className="py-3 font-semibold text-gray-900 dark:text-white">
                              {m.model_label}{" "}
                              {m.model_code === fc.selected_model && (
                                <Badge color="success" size="sm">
                                  Đang chọn
                                </Badge>
                              )}
                            </td>
                            <td className="py-3 text-end dark:text-white">
                              {m.holdout_days} ngày
                            </td>
                            <td className="py-3 text-end dark:text-white">
                              {isCurrency
                                ? formatVnd(m.mae, true)
                                : formatNum(m.mae, 1)}
                            </td>
                            <td className="py-3 text-end dark:text-white">
                              {isCurrency
                                ? formatVnd(m.rmse, true)
                                : formatNum(m.rmse, 1)}
                            </td>
                            <td className="py-3 text-end font-bold text-brand-600 dark:text-white">
                              {formatPct(m.wape_pct)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                <div className="col-span-12 rounded-2xl border border-gray-200 bg-white p-6 xl:col-span-5 dark:border-gray-800 dark:bg-white/3">
                  <h3 className="mb-4 text-base font-semibold text-gray-800 dark:text-white">
                    Chỉ số Mùa vụ theo Thứ trong tuần
                  </h3>
                  {fc.seasonality && (
                    <SmartBIBarChart
                      data={
                        fc.seasonality
                          .weekday_profile as unknown as Record<
                          string,
                          unknown
                        >[]
                      }
                      xKey="weekday"
                      isCurrency={isCurrency}
                      height={240}
                      series={[
                        {
                          key: "average",
                          name: "Trung bình theo thứ",
                          color: "#7A5AF8",
                        },
                      ]}
                    />
                  )}
                </div>
              </div>
            </>
          )}
        </div>
      )}
    </>
  );
}

export function AIAnomaliesPage() {
  const { data, loading } = useAIInsights({});
  const anom = data?.anomalies;

  return (
    <>
      <PageMeta
        title="Phát hiện Bất thường Kinh doanh | SmartBI AI"
        description="Phát hiện biến động bất thường trên phần dư mùa vụ"
      />
      <div className="mb-5">
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
          Phát hiện Bất thường Kinh doanh & Tồn kho
        </h1>
        <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
          Phân tích đặc trưng phần dư đã khử chu kỳ mùa vụ tuần và đối chứng
          cùng chỉ số thống kê Z-Score để loại bỏ báo động giả cuối tuần.
        </p>
      </div>

      <SmartBIFilterBar />

      {loading && !anom && (
        <p className="py-10 text-sm text-gray-500">
          Đang phân tích điểm bất thường…
        </p>
      )}

      {anom && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="rounded-2xl border border-gray-200 bg-white p-5 dark:border-gray-800 dark:bg-white/3">
              <span className="text-xs text-gray-500">
                Điểm bất thường mô hình Isolation Forest
              </span>
              <h3 className="mt-2 text-2xl font-bold text-red-600 dark:text-red-400">
                {anom.baseline_comparison.isolation_forest_count} ngày
              </h3>
              <p className="mt-1 text-xs text-gray-500">
                Trên tổng số {anom.total_days} ngày quan sát
              </p>
            </div>
            <div className="rounded-2xl border border-gray-200 bg-white p-5 dark:border-gray-800 dark:bg-white/3">
              <span className="text-xs text-gray-500">
                Phương pháp thống kê đối chứng
              </span>
              <h3 className="mt-2 text-2xl font-bold text-gray-900 dark:text-white">
                {anom.baseline_comparison.zscore_iqr_count ?? 0} ngày
              </h3>
              <p className="mt-1 text-xs text-gray-500">
                Đánh giá độ lệch chuẩn trên phần dư mùa vụ
              </p>
            </div>
            <div className="rounded-2xl border border-gray-200 bg-white p-5 dark:border-gray-800 dark:bg-white/3">
              <span className="text-xs text-gray-500">
                Tỷ lệ đồng thuận hai mô hình
              </span>
              <h3 className="mt-2 text-2xl font-bold text-emerald-600 dark:text-emerald-400">
                {formatPct(anom.baseline_comparison.agreement_pct)}
              </h3>
              <p className="mt-1 text-xs text-gray-500">
                Khớp {anom.baseline_comparison.overlap_count} điểm cảnh báo trọng
                tâm
              </p>
            </div>
          </div>

          <div className="rounded-2xl border border-gray-200 bg-white p-6 dark:border-gray-800 dark:bg-white/3">
            <h3 className="mb-4 text-base font-semibold text-gray-800 dark:text-white">
              So sánh Doanh thu Thực tế & Kỳ vọng Mùa vụ tuần
            </h3>
            <SmartBITrendChart
              data={
                anom.series_with_bounds as unknown as Record<string, unknown>[]
              }
              xKey="date"
              series={[
                {
                  key: "actual_revenue",
                  name: "Doanh thu thực tế",
                  color: "#F04438",
                },
                {
                  key: "expected_revenue",
                  name: "Kỳ vọng mùa vụ",
                  color: "#465FFF",
                },
              ]}
            />
          </div>

          <div className="rounded-2xl border border-gray-200 bg-white p-6 dark:border-gray-800 dark:bg-white/3">
            <h3 className="mb-4 text-base font-semibold text-gray-800 dark:text-white">
              Danh sách Cảnh báo Bất thường theo Mức độ Ưu tiên
            </h3>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-gray-800 dark:text-white">
                <thead>
                  <tr className="border-b border-gray-200 text-gray-600 dark:border-gray-800 dark:text-white">
                    <th className="py-3 text-start">Ngày</th>
                    <th className="py-3 text-start">Chỉ số chính</th>
                    <th className="py-3 text-end">Thực tế</th>
                    <th className="py-3 text-end">Kỳ vọng</th>
                    <th className="py-3 text-end">Điểm bất thường</th>
                    <th className="py-3 text-end">Độ lệch Z</th>
                    <th className="py-3 text-center">Mức độ</th>
                    <th className="py-3 text-start">Diễn giải</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
                  {anom.anomalies.map((item, idx) => (
                    <tr key={idx}>
                      <td className="py-3 font-semibold text-gray-900 dark:text-white">
                        {formatFullDate(item.date)}
                      </td>
                      <td className="py-3 dark:text-white">{item.metric_name}</td>
                      <td className="py-3 text-end dark:text-white">
                        {item.metric_name.includes("pct")
                          ? formatPct(item.actual_value)
                          : formatVnd(item.actual_value, true)}
                      </td>
                      <td className="py-3 text-end dark:text-white">
                        {item.metric_name.includes("pct")
                          ? formatPct(item.expected_value)
                          : formatVnd(item.expected_value, true)}
                      </td>
                      <td className="py-3 text-end font-mono font-bold dark:text-white">
                        {item.anomaly_score.toFixed(4)}
                      </td>
                      <td className="py-3 text-end dark:text-white">
                        {item.z_score.toFixed(2)}
                      </td>
                      <td className="py-3 text-center">
                        <Badge
                          size="sm"
                          color={
                            item.severity === "high"
                              ? "error"
                              : item.severity === "medium"
                                ? "warning"
                                : "info"
                          }
                        >
                          {item.severity === "high"
                            ? "Cao"
                            : item.severity === "medium"
                              ? "Trung bình"
                              : "Thấp"}
                        </Badge>
                      </td>
                      <td className="py-3 ps-2 text-gray-700 dark:text-white">
                        {item.explanation}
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

export function AIClusteringPage() {
  const [k, setK] = useState("");
  const { data, loading } = useAIInsights({ k });
  const cl = data?.clusters;

  return (
    <>
      <PageMeta
        title="Phân cụm Sản phẩm Đa chiều | SmartBI AI"
        description="Phân cụm mặt hàng theo hiệu quả doanh thu, biên lợi nhuận và luân chuyển tồn kho"
      />
      <div className="mb-5 flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
            Phân cụm Sản phẩm Đa chiều
          </h1>
          <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
            Phân nhóm danh mục mặt hàng bằng thuật toán K-Means++ kết hợp đánh
            giá Silhouette Score và Davies–Bouldin Index.
          </p>
        </div>
        <select
          value={k}
          onChange={(e) => setK(e.target.value)}
          className="h-10 rounded-xl border border-gray-200 bg-white px-3 text-xs font-semibold text-gray-800 dark:border-gray-700 dark:bg-gray-900 dark:text-gray-100"
        >
          <option value="">
            Tự động chọn số cụm tối ưu · k = {cl?.best_k ?? 3}
          </option>
          {(cl?.k_evaluations || []).map((ev) => (
            <option key={ev.k} value={String(ev.k)}>
              Số cụm k = {ev.k} · Silhouette {ev.silhouette} · DB{" "}
              {ev.davies_bouldin}
            </option>
          ))}
        </select>
      </div>

      <SmartBIFilterBar />

      {loading && !cl && (
        <p className="py-10 text-sm text-gray-500">
          Đang chuẩn hóa đặc trưng và phân cụm sản phẩm…
        </p>
      )}

      {cl && cl.status === "READY" && (
        <div className="space-y-6">
          <div className="grid grid-cols-12 gap-6">
            <div className="col-span-12 rounded-2xl border border-gray-200 bg-white p-6 xl:col-span-7 dark:border-gray-800 dark:bg-white/3">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-base font-semibold text-gray-800 dark:text-white">
                  Không gian Phân cụm Sản phẩm · {cl.selected_k} nhóm
                </h3>
                <div className="flex gap-2">
                  <Badge color="success" size="sm">
                    Silhouette: {cl.silhouette_score}
                  </Badge>
                  <Badge color="info" size="sm">
                    Davies–Bouldin: {cl.davies_bouldin_index}
                  </Badge>
                </div>
              </div>
              <SmartBIScatterChart
                points={cl.items.map((it) => ({
                  label: it.sku,
                  x: it.pca_x,
                  y: it.pca_y,
                  group: it.cluster_name,
                }))}
                xLabel="Trục thành phần 1 — Quy mô doanh thu & Vòng quay"
                yLabel="Trục thành phần 2 — Biên lợi nhuận & Giá trị tồn"
              />
            </div>

            <div className="col-span-12 space-y-3 xl:col-span-5">
              {cl.clusters.map((c) => (
                <div
                  key={c.cluster_id}
                  className="rounded-2xl border border-gray-200 bg-white p-5 dark:border-gray-800 dark:bg-white/3"
                >
                  <div className="flex items-center justify-between gap-2">
                    <h4 className="text-sm font-bold text-gray-900 dark:text-white">
                      {c.cluster_name}
                    </h4>
                    <Badge color="info" size="sm">
                      {c.sku_count} SKU
                    </Badge>
                  </div>
                  <p className="mt-2 text-xs text-gray-600 dark:text-gray-300">
                    Doanh thu TB:{" "}
                    <strong>{formatVnd(c.centroid.net_revenue, true)}</strong> ·
                    Biên gộp:{" "}
                    <strong>{formatPct(c.centroid.gross_margin_pct)}</strong> ·
                    Vòng quay:{" "}
                    <strong>
                      {formatNum(c.centroid.inventory_turnover, 2, "x")}
                    </strong>{" "}
                    · GMROI: <strong>{formatNum(c.centroid.gmroi, 2)}</strong>
                  </p>
                  <p className="mt-2 text-xs text-brand-600 dark:text-brand-400">
                    Định hướng: {c.strategy_hint}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </>
  );
}

export function AIExplanationsPage() {
  const [dim, setDim] = useState("category");
  const { data, loading } = useAIInsights({ variance_dimension: dim });
  const variance = data?.variance;
  const attributions = data?.forecast.feature_attributions || [];

  return (
    <>
      <PageMeta
        title="Giải thích Biến động Doanh thu & Nhân tố Tác động | SmartBI AI"
        description="Phân rã đóng góp biến động doanh thu và giải thích mức độ ảnh hưởng của từng đặc trưng dự báo"
      />
      <div className="mb-5 flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
            Giải thích Biến động Doanh thu & Nhân tố Tác động
          </h1>
          <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
            Phân tích đóng góp chi tiết theo từng chiều dữ liệu, tách hiệu ứng
            Sản lượng – Giá – Chiết khấu và trọng số đặc trưng dự báo.
          </p>
        </div>

        <select
          value={dim}
          onChange={(e) => setDim(e.target.value)}
          className="h-10 rounded-xl border border-gray-200 bg-white px-3 text-xs font-semibold text-gray-800 dark:border-gray-700 dark:bg-gray-900 dark:text-gray-100"
        >
          <option value="category">Chiều phân rã: Danh mục</option>
          <option value="store_code">Chiều phân rã: Cửa hàng</option>
          <option value="sku">Chiều phân rã: Mã SKU</option>
        </select>
      </div>

      <SmartBIFilterBar />

      {loading && !variance && (
        <p className="py-10 text-sm text-gray-500">
          Đang tính toán ma trận phân rã đóng góp…
        </p>
      )}

      {variance && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <div className="rounded-2xl border border-gray-200 bg-white p-5 dark:border-gray-800 dark:bg-white/3">
              <span className="text-xs text-gray-500">
                Tổng biến động ròng so với kỳ trước
              </span>
              <h3 className="mt-2 text-xl font-bold text-gray-900 dark:text-white">
                {variance.total_delta >= 0 ? "+" : ""}
                {formatVnd(variance.total_delta, true)}
              </h3>
              <p className="mt-1 text-xs text-gray-500">
                Tăng trưởng: {formatPct(variance.total_growth_pct, true)}
              </p>
            </div>
            <div className="rounded-2xl border border-gray-200 bg-white p-5 dark:border-gray-800 dark:bg-white/3">
              <span className="text-xs text-gray-500">Hiệu ứng Sản lượng</span>
              <h3 className="mt-2 text-xl font-bold text-emerald-600 dark:text-emerald-400">
                {formatVnd(variance.drivers.volume_effect, true)}
              </h3>
              <p className="mt-1 text-xs text-gray-500">
                Đóng góp từ thay đổi lượng hàng tiêu thụ
              </p>
            </div>
            <div className="rounded-2xl border border-gray-200 bg-white p-5 dark:border-gray-800 dark:bg-white/3">
              <span className="text-xs text-gray-500">
                Hiệu ứng Giá & Cơ cấu
              </span>
              <h3 className="mt-2 text-xl font-bold text-brand-600 dark:text-brand-400">
                {formatVnd(variance.drivers.price_mix_effect, true)}
              </h3>
              <p className="mt-1 text-xs text-gray-500">
                Đóng góp từ biến động đơn giá bình quân
              </p>
            </div>
            <div className="rounded-2xl border border-gray-200 bg-white p-5 dark:border-gray-800 dark:bg-white/3">
              <span className="text-xs text-gray-500">Hiệu ứng Chiết khấu</span>
              <h3 className="mt-2 text-xl font-bold text-amber-600 dark:text-amber-400">
                {formatVnd(variance.drivers.discount_effect, true)}
              </h3>
              <p className="mt-1 text-xs text-gray-500">
                Tác động tăng hoặc giảm mức khuyến mãi
              </p>
            </div>
          </div>

          <div className="grid grid-cols-12 gap-6">
            <div className="col-span-12 rounded-2xl border border-gray-200 bg-white p-6 xl:col-span-8 dark:border-gray-800 dark:bg-white/3">
              <h3 className="mb-1 text-base font-semibold text-gray-800 dark:text-white">
                Biểu đồ Thác nước Đóng góp Biến động
              </h3>
              <p className="mb-4 text-xs text-gray-500 dark:text-gray-400">
                {variance.methodology_note}
              </p>
              <SmartBIWaterfallChart steps={variance.waterfall} />
            </div>

            <div className="col-span-12 rounded-2xl border border-gray-200 bg-white p-6 xl:col-span-4 dark:border-gray-800 dark:bg-white/3">
              <h3 className="mb-4 text-base font-semibold text-gray-800 dark:text-white">
                Mức độ Đóng góp Đặc trưng Dự báo
              </h3>
              <div className="space-y-3">
                {attributions.map((fa) => (
                  <div
                    key={fa.feature}
                    className="rounded-xl border border-gray-100 p-3.5 dark:border-gray-800"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-gray-800 dark:text-gray-200">
                        {fa.feature}
                      </span>
                      <Badge
                        size="sm"
                        color={
                          fa.direction === "positive" ? "success" : "warning"
                        }
                      >
                        {fa.impact >= 0 ? "+" : ""}
                        {formatVnd(fa.impact, true)}
                      </Badge>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

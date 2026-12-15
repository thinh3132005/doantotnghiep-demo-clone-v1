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
} from "@/components/shared/sia-ui";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useSmartBI } from "@/contexts";
import { useTranslations } from "@/i18n";
import { ReplenishmentProposals } from "./replenishment-proposals";
import { SmartBIForecastChart } from "@/pages/smartbi/chart-widgets";
import {
  apiGet,
  apiPost,
  buildExportFilename,
  buildQueryString,
  formatFullDate,
  formatNum,
  formatPct,
  formatVnd,
  peekApiCache,
} from "@/services/smartbi-api";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Navigate, useSearchParams } from "react-router";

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
  holiday_label?: string;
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
    holdout?: Trial | null;
    portfolio?: Score & {
      eligible: number;
      total: number;
      start: string;
      end: string;
    };
    message?: string;
    insight?: string;
    method_note?: string;
    warnings?: string[];
    evaluated_window?: number;
    estimate?: {
      days: number;
      sold: number;
      start: string;
      end: string;
      next_seven: number | null;
      stock: number | null;
    };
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
  abc_accuracy: (Score & { abc_class: string; products: number })[];
}

interface Score {
  wape: number | null;
  baseline: number | null;
  bias: number | null;
  weeks: number;
  covered: number;
  constrained: number;
}
interface Trial extends Score {
  method: string;
  points: {
    week: string;
    actual: number;
    predicted: number;
    baseline: number;
    constrained: boolean;
  }[];
}
function rate(value: number | null) {
  return value == null
    ? "—"
    : value.toLocaleString("vi-VN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      }) + "%";
}
function ForecastCheck({ data }: { data: ForecastPagePayload }) {
  const { holdout, portfolio } = data.forecast_bundle;
  if (!portfolio || !portfolio.eligible)
    return (
      <p className="text-sm text-slate-500 dark:text-slate-400">
        Chưa đủ lịch sử để kiểm tra trọn 8 tuần. Cần ít nhất 6 tuần để chọn
        phương pháp và 8 tuần tiếp theo để đối chiếu.
      </p>
    );
  const rows: [string, Score][] = [
    ...(holdout ? [["Mặt hàng đang xem", holdout] as [string, Score]] : []),
    ["Toàn cửa hàng", portfolio],
    ...data.abc_accuracy.map(
      (g) =>
        ["Nhóm " + g.abc_class + " · " + g.products + " mặt hàng", g] as [
          string,
          Score,
        ],
    ),
  ];
  return (
    <SIAPanel
      title="Nếu dự báo trước 8 tuần, sai số là bao nhiêu?"
      subtitle={
        "Đối chiếu từ " +
        formatFullDate(portfolio.start) +
        " đến " +
        formatFullDate(portfolio.end) +
        " · " +
        portfolio.eligible +
        "/" +
        portfolio.total +
        " mặt hàng đủ lịch sử tại cửa hàng này"
      }
    >
      <p className="mb-3 text-sm">
        Hệ thống chọn phương pháp từ dữ liệu trước kỳ kiểm tra, rồi dự báo cả 8
        tuần một lần. So sánh với cách lấy trung bình 4 tuần trên cùng dữ liệu.
        Sai số càng thấp càng tốt.
      </p>
      <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-700">
        <table className="w-full text-right text-xs whitespace-nowrap tabular-nums">
          <thead className="bg-slate-50 text-slate-600 dark:bg-slate-800 dark:text-slate-300">
            <tr>
              {[
                "Phạm vi",
                "Sai số hệ thống",
                "Trung bình 4 tuần",
                "So với trung bình",
                "Độ lệch",
              ].map((h, i) => (
                <th
                  key={h}
                  className={"px-3 py-2 " + (i ? "text-right" : "text-left")}
                >
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {rows.map(([label, s]) => {
              const delta =
                s.wape == null || s.baseline == null
                  ? null
                  : Math.round((s.wape - s.baseline) * 100) / 100;
              return (
                <tr
                  key={label}
                  className={
                    s === portfolio
                      ? "bg-slate-50 font-semibold dark:bg-slate-800/60"
                      : ""
                  }
                >
                  <th scope="row" className="px-3 py-2 text-left">
                    {label}
                  </th>
                  <td className="px-3">{rate(s.wape)}</td>
                  <td className="px-3">{rate(s.baseline)}</td>
                  <td
                    className={
                      "px-3 " +
                      (delta
                        ? delta < 0
                          ? "text-teal-700 dark:text-teal-300"
                          : "text-amber-800 dark:text-amber-300"
                        : "")
                    }
                  >
                    {delta == null
                      ? "Chưa có lượng bán"
                      : delta === 0
                        ? "Bằng nhau"
                        : (delta < 0 ? "Thấp hơn " : "Cao hơn ") +
                          Math.abs(delta).toLocaleString("vi-VN") +
                          " điểm %"}
                  </td>
                  <td className="px-3">{rate(s.bias)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs leading-relaxed text-slate-600 dark:text-slate-300">
        Sai số gộp bằng tổng sai lệch tuyệt đối chia tổng lượng bán thực tế. Độ
        lệch âm nghĩa là dự báo thấp hơn thực bán. Nhóm hàng theo phân loại hiện
        tại.
      </p>
      {holdout ? (
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer font-medium text-teal-700 dark:text-teal-300">
            Xem 8 tuần đã kiểm tra · {holdout.method}
          </summary>
          <p className="my-2 text-xs">
            Lượng bán nằm trong khoảng dự báo thấp đến cao ở {holdout.covered}/8
            tuần. Có {holdout.constrained} tuần bị hạn chế bởi hết hàng. Vẫn
            tính theo số bán gốc.
          </p>
          <div className="overflow-x-auto">
            <table className="w-full text-right text-xs whitespace-nowrap tabular-nums">
              <thead>
                <tr>
                  <th className="text-left">Tuần bắt đầu</th>
                  <th>Thực bán</th>
                  <th>Dự báo</th>
                  <th>Trung bình 4 tuần</th>
                </tr>
              </thead>
              <tbody>
                {holdout.points.map((p) => (
                  <tr
                    key={p.week}
                    className="border-t border-slate-200 dark:border-slate-700"
                  >
                    <td className="py-2 text-left">
                      {formatFullDate(p.week)}{" "}
                      {p.constrained ? "· Hết hàng" : ""}
                    </td>
                    <td>{formatNum(p.actual, 1)}</td>
                    <td>{formatNum(p.predicted, 1)}</td>
                    <td>{formatNum(p.baseline, 1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      ) : (
        <p className="mt-2 text-sm">
          Mặt hàng đang xem chưa đủ lịch sử để đối chiếu trọn kỳ.
        </p>
      )}
    </SIAPanel>
  );
}

/**
 * SCR-05: Dự báo nhu cầu 8 tuần (M05: FC-01..FC-09 & Mục 13.1)
 */
export function SIAForecastPage() {
  const { session, refreshWorkspace, filters, siaData } = useSmartBI();
  const [sample, setSample] = useState(false);
  const [sku, setSku] = useState("");
  const [location, setLocation] = useState("");
  const forecastUrl = `/api/sia/forecast/?${buildQueryString({ sku, location, revision: sample ? "" : siaData?.meta.revision || "", source_kind: sample ? "synthetic" : filters.source_kind })}`;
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

  const loadForecast = useCallback(
    (signal?: AbortSignal) => {
      setErr("");
      setEditingWeek(null);
      const cached = peekApiCache<ForecastPagePayload>(forecastUrl);
      if (cached) {
        setData(cached);
        setLoading(false);
        return;
      }
      setLoading(true);
      setData(null);
      apiGet<ForecastPagePayload>(forecastUrl, signal)
        .then((res) => {
          if (!signal?.aborted) setData(res);
        })
        .catch((e: unknown) =>
          signal?.aborted
            ? undefined
            : setErr(e instanceof Error ? e.message : "Không tải được dự báo."),
        )
        .finally(() => {
          if (!signal?.aborted) setLoading(false);
        });
    },
    [forecastUrl],
  );

  useEffect(() => {
    const ctrl = new AbortController();
    loadForecast(ctrl.signal);
    return () => ctrl.abort();
  }, [loadForecast]);

  if (session?.sia_role === "STORE_MANAGER") {
    return <Navigate to="/" replace />;
  }

  const handleSaveOverride = async (e: FormEvent) => {
    e.preventDefault();
    if (
      sample ||
      !data?.can_adjust ||
      !location ||
      !sku ||
      !editingWeek ||
      !session?.csrf_token
    )
      return;
    setErr("");
    setNotice("");
    try {
      await apiPost("/api/sia/forecast/", session.csrf_token, {
        sku: data.selected_sku,
        location: data.selected_location,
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

  const validSku = data?.skus.some((item) => item.sku === sku) ? sku : "";
  const preview = !location && !sku;
  const fb =
    preview || (location && (validSku || !data?.skus.length))
      ? data?.forecast_bundle
      : undefined;
  const early = fb?.estimate;

  return (
    <>
      <PageMeta
        title="Dự báo Nhu cầu 8 Tuần | MartVi Insight"
        description="Dự báo nhu cầu theo mặt hàng, cửa hàng và tuần cho 8 tuần tới, P10–P50–P90, giải thích phương pháp và đối chứng WAPE/Bias"
      />
      <SIAPageHeader
        title="Dự báo nhu cầu 8 tuần"
        subtitle={
          sample
            ? "Đang xem dữ liệu mẫu 400 ngày · Chỉ xem, không ghi điều chỉnh"
            : "Dùng lịch sử bán hàng của nguồn dữ liệu hiện hành"
        }
        actions={
          data ? (
            <div className="sia-forecast-fields grid w-full min-w-0 grid-cols-1 gap-2 @2xl:w-[34rem] @2xl:grid-cols-2">
              <SIASelect
                value={location}
                onChange={(e) => {
                  if (location && location !== e.target.value) setSku("");
                  setLocation(e.target.value);
                }}
                searchable
                searchPlaceholder="Tìm cửa hàng theo mã hoặc tên…"
                aria-label="Chọn cửa hàng dự báo"
                className="h-9 w-full min-w-0 rounded-lg border border-slate-200 bg-white px-3 text-xs font-semibold text-slate-800 shadow-[0_1px_2px_rgba(15,23,42,0.04)] transition dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              >
                {data.locations.map((loc) => (
                  <option key={loc.code} value={loc.code}>
                    {loc.code} — {loc.name}
                  </option>
                ))}
              </SIASelect>
              <SIASelect
                value={validSku}
                onChange={(e) => setSku(e.target.value)}
                searchable
                searchPlaceholder="Tìm sản phẩm theo mã hàng hoặc tên…"
                aria-label="Chọn mã hàng dự báo"
                className="h-9 w-full min-w-0 rounded-lg border border-slate-200 bg-white px-3 text-xs font-semibold text-slate-800 shadow-[0_1px_2px_rgba(15,23,42,0.04)] transition dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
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

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Button
          size="sm"
          variant={sample ? "outline" : "default"}
          aria-pressed={!sample}
          onClick={() => {
            setNotice("");
            if (sample) {
              setLocation("");
              setSku("");
            }
            setSample(false);
          }}
        >
          Dữ liệu hiện hành
        </Button>
        <Button
          size="sm"
          variant={sample ? "default" : "outline"}
          aria-pressed={sample}
          onClick={() => {
            setNotice("");
            setLocation("CH01");
            setSku("SP001");
            setSample(true);
          }}
        >
          Xem thử với dữ liệu 400 ngày
        </Button>
      </div>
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

      {data && fb && data.selected_sku && (
        <div className="mb-3 flex flex-wrap items-center gap-2 text-sm">
          <span className="text-slate-500 dark:text-slate-400">
            {preview ? "Đang xem trước" : "Đang xem"}
          </span>
          <strong>{data.selected_product_name}</strong>
          <span>
            ·{" "}
            {data.locations.find((l) => l.code === data.selected_location)
              ?.name || data.selected_location}
          </span>
          {preview && (
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                setLocation(data.selected_location);
                setSku(data.selected_sku);
              }}
            >
              Chọn mặt hàng này
            </Button>
          )}
        </div>
      )}
      {early && (
        <SIAPanel
          title="Ước tính sơ bộ cho 7 ngày tới"
          subtitle={
            "Theo số bán từ " +
            formatFullDate(early.start) +
            " đến " +
            formatFullDate(early.end) +
            " · Chưa đủ dữ liệu kiểm định"
          }
        >
          <div className="grid gap-4 text-sm sm:grid-cols-3">
            <div>
              Đã bán trong {early.days} ngày trọn vẹn
              <strong className="mt-1 block text-xl">
                {formatNum(early.sold, 1)} đơn vị
              </strong>
            </div>
            <div>
              Ước tính bán trong 7 ngày
              <strong className="mt-1 block text-xl">
                {early.next_seven == null
                  ? "Chưa đủ sức bán"
                  : formatNum(early.next_seven, 1) + " đơn vị"}
              </strong>
            </div>
            <div>
              Tồn kho hôm nay
              <strong className="mt-1 block text-xl">
                {early.stock == null
                  ? "Chưa có số liệu"
                  : formatNum(early.stock, 1) + " đơn vị"}
              </strong>
            </div>
          </div>
          <p className="mt-4 text-sm">
            {early.stock === 0
              ? "Đã hết hàng. Kiểm tra hàng đang về trước khi đặt thêm."
              : early.stock != null &&
                  early.next_seven != null &&
                  early.stock < early.next_seven
                ? "Tồn kho thấp hơn lượng bán dự kiến. Kiểm tra lịch giao hàng."
                : early.next_seven != null && early.stock != null
                  ? "Tồn kho hiện tại đủ cho 7 ngày nếu giữ mức bán này."
                  : "Cần thêm dữ liệu để đánh giá nguy cơ hết hàng."}
          </p>
          <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
            Lấy trung bình ngày nhân 7, dùng tối đa 28 ngày liên tiếp và bỏ ngày
            chưa kết thúc. Chỉ tham khảo, không tự tạo đơn hàng.
          </p>
        </SIAPanel>
      )}
      {data && !fb && (
        <p
          role="status"
          className="mt-4 text-sm text-slate-600 dark:text-slate-300"
        >
          {location
            ? "Chọn sản phẩm ở ô thứ hai để xem dự báo."
            : "Chọn cửa hàng và sản phẩm để xem dự báo."}
        </p>
      )}
      {data && fb && fb.status !== "READY" && (
        <p role="status" className="mt-4 rounded-lg border p-4 text-sm">
          {fb.message || "Chưa có lịch sử bán hàng để dự báo."} Bạn có thể chọn
          mặt hàng khác hoặc xem kết quả riêng trên dữ liệu mẫu.
        </p>
      )}
      {data && fb && fb.status === "READY" && (
        <div className="space-y-4">
          {/* Summary Metrics */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <SIAKpiCard
              label="Tổng cầu dự báo P50 trong 8 tuần tới"
              value={formatNum(
                fb.forecast.reduce((acc, r) => acc + r.p50, 0),
                0,
                " đơn vị",
              )}
              subtext={`Chọn theo sai số trước 1 tuần · ${fb.selected_model_label}`}
            />

            <SIAKpiCard
              label={`Sai số dự báo trước 1 tuần · ${fb.model_comparison[0]?.backtest_weeks} lần`}
              value={`WAPE ${formatPct(fb.model_comparison[0]?.wape_pct)}`}
              badge={
                <Badge color="success" size="sm">
                  {fb.improvement_vs_baseline_pct > 0
                    ? "Giảm sai số " +
                      formatPct(fb.improvement_vs_baseline_pct) +
                      " so với trung bình 4 tuần"
                    : "Sai số bằng trung bình 4 tuần"}
                </Badge>
              }
              subtext={`Độ lệch Bias: ${formatPct(fb.model_comparison[0]?.bias_pct, true)}`}
            />

            <div className="flex flex-col justify-between rounded-xl border border-slate-200/90 bg-white p-4 dark:border-slate-800/90 dark:bg-[#131C2E]">
              <span className="text-xs font-medium text-slate-500 dark:text-slate-400">
                Nhận định biến động nhu cầu
              </span>
              <p className="mt-2 text-xs leading-relaxed font-semibold text-slate-800 dark:text-white">
                {fb.insight || fb.shap_summary_text || fb.selected_model_label}
              </p>
              <p className="mt-2 border-t border-slate-100 pt-2 text-[11.5px] text-slate-500 tabular-nums dark:border-slate-800/80 dark:text-slate-400">
                Đã hiệu chỉnh {fb.interpolated_stockout_weeks} tuần cạn kho khi
                ước lượng
              </p>
            </div>
          </div>

          {/* Forecast P10 - P50 - P90 Chart */}
          <SIAPanel
            title={
              "Lịch sử bán " + fb.history.length + " tuần và dự báo 8 tuần tới"
            }
            subtitle="Khoảng dự báo thấp P10, trung vị P50 và cao P90 theo đơn vị hàng"
          >
            {fb.warnings?.map((w) => (
              <p
                key={w}
                className="mb-3 rounded-lg bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-100"
              >
                {w}
              </p>
            ))}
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

          <ForecastCheck data={data} />
          <div className="sia-aligned-grid grid grid-cols-12 gap-4">
            <SIAPanel
              title="Các yếu tố tác động đến dự báo"
              className="col-span-12 @4xl:col-span-5"
            >
              <div className="space-y-3">
                <p className="text-sm leading-relaxed">{fb.method_note}</p>
                <p className="text-sm">
                  Dự báo trước điều chỉnh cho tuần{" "}
                  {formatFullDate(fb.forecast[0].week_start)} ·{" "}
                  <strong>
                    {formatNum(fb.forecast[0].original_p50, 1)} đơn vị
                  </strong>
                </p>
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
                  Thông tin dùng để dự báo
                </strong>
                <ul className="mt-1.5 list-inside list-disc space-y-1">
                  {fb.features_used.map((f) => (
                    <li key={f}>{f}</li>
                  ))}
                </ul>
              </div>
            </SIAPanel>

            <SIAPanel
              title="So sánh dự báo trước 1 tuần"
              subtitle="Kiểm định trước 1 tuần bằng dữ liệu quá khứ, đối chiếu lượng bán gốc, bỏ tuần hết hàng cả tuần. Sai số này không đại diện cho cả 8 tuần. MAE là số lượng sai trung bình, WAPE là tổng sai số tuyệt đối chia tổng lượng bán. Độ lệch dương cho biết dự báo cao hơn thực tế."
              className="col-span-12 @4xl:col-span-7"
            >
              <SIAPaginatedSection rows={fb.model_comparison}>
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
                                  Được chọn
                                </Badge>
                              )}
                            </td>
                            <td className="text-end whitespace-nowrap tabular-nums">
                              {m.backtest_weeks} tuần
                            </td>
                            <td className="text-end whitespace-nowrap tabular-nums">
                              {formatNum(m.mae, 1)}
                            </td>
                            <td className="text-end font-bold whitespace-nowrap text-brand-600 tabular-nums dark:text-brand-400">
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
                    Tuần bắt đầu {formatFullDate(editingWeek.week_start)}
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

            <SIAPaginatedSection rows={fb.forecast}>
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
                        {data.can_adjust && !sample && !preview && (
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
                                {row.holiday_label || "Tuần lễ"}
                              </Badge>
                            )}
                          </td>
                          <td className="text-end whitespace-nowrap tabular-nums">
                            {formatNum(row.p10, 1)}
                          </td>
                          <td className="text-end whitespace-nowrap tabular-nums">
                            {formatNum(row.original_p50, 1)}
                          </td>
                          <td className="text-end font-bold whitespace-nowrap text-brand-600 tabular-nums dark:text-brand-400">
                            <span className="me-1.5">
                              {formatNum(row.p50, 1)}
                            </span>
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
                          {data.can_adjust && !sample && !preview && (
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

export interface ProposalItem {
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
    held_count: number;
    held_stores: string[];
    held_dates: string[];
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
    available: boolean;
    sample: boolean;
    pair_count: number;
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
  const t = useTranslations("siaReplenishment");
  const { session, filters, siaData, refreshWorkspace } = useSmartBI();
  const [params] = useSearchParams();
  const [storeFilter, setStoreFilter] = useState(filters.location);
  const fromAlert = params.get("store") && params.get("sku");
  const selectedStore = fromAlert ? params.get("store")! : storeFilter;
  const selectedSku = fromAlert ? params.get("sku")! : "";
  const [selected, setSelected] = useState<number[]>([]);
  const [simSample, setSimSample] = useState(false);
  const [supplierFilter, setSupplierFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const replUrl = `/api/sia/replenishment/?${buildQueryString({
    sample: simSample ? "1" : "",
    revision: siaData?.meta.revision || "",
    location: selectedStore,
    supplier: supplierFilter,
    source_kind: filters.source_kind,
    sku: selectedSku,
    status: statusFilter,
  })}`;
  const [data, setData] = useState<ReplenishmentPayload | null>(() =>
    peekApiCache<ReplenishmentPayload>(replUrl),
  );
  const [editItem, setEditItem] = useState<ProposalItem | null>(null);
  const [savingQty, setSavingQty] = useState(false);
  const [workingAction, setWorkingAction] = useState<string | null>(null);
  const [editQty, setEditQty] = useState("");
  const [editReason, setEditReason] = useState("");
  const [rejectReason, setRejectReason] = useState("");
  const [showRejectBox, setShowRejectBox] = useState(false);
  const [notice, setNotice] = useState("");
  const [err, setErr] = useState("");

  const loadData = useCallback(
    (signal?: AbortSignal) => {
      setSelected([]);
      setShowRejectBox(false);
      const cached = peekApiCache<ReplenishmentPayload>(replUrl);
      if (cached) {
        setData(cached);
        return;
      }
      setData(null);
      apiGet<ReplenishmentPayload>(replUrl, signal)
        .then((res) => {
          if (!signal?.aborted) setData(res);
        })
        .catch((e: unknown) =>
          signal?.aborted
            ? undefined
            : setErr(
                e instanceof Error ? e.message : "Lỗi tải đề xuất đặt hàng.",
              ),
        );
    },
    [replUrl],
  );

  useEffect(() => {
    const ctrl = new AbortController();
    loadData(ctrl.signal);
    return () => ctrl.abort();
  }, [loadData]);

  if (session?.sia_role === "STORE_MANAGER") {
    return <Navigate to="/" replace />;
  }

  const handleSaveQty = async (e: FormEvent) => {
    e.preventDefault();
    if (!editItem || !session?.csrf_token || savingQty) return;
    setErr("");
    setNotice("");
    const quantity = Number(editQty);
    if (quantity > 1000000) {
      setErr("Số lượng không được vượt 1.000.000 đơn vị.");
      return;
    }
    const reason = editReason.trim();
    if (!editQty.trim() || !Number.isInteger(quantity) || quantity < 0) {
      setErr(t("invalidQuantity"));
      return;
    }
    const largeChange =
      Math.abs(quantity - editItem.suggested_qty) /
        Math.max(1, editItem.suggested_qty) >
      0.5;
    if (reason.length < (largeChange ? 12 : 4)) {
      setErr(t(largeChange ? "largeChangeHelp" : "reasonHelp"));
      return;
    }
    setSavingQty(true);
    try {
      const res = await apiPost<{
        final_qty: number;
        rounding_note: string;
        extreme_change_flag: boolean;
      }>("/api/sia/replenishment/", session.csrf_token, {
        action: "adjust_qty",
        source_kind: filters.source_kind,
        id: editItem.id,
        qty: quantity,
        reason,
      });
      setNotice(
        t("savedQuantity", {
          product: editItem.product_name,
          store: editItem.location_name || editItem.location_code,
          quantity: formatNum(res.final_qty, 0),
        }),
      );
      setEditItem(null);
      setEditReason("");
      loadData();
    } catch (eObj: unknown) {
      setErr(eObj instanceof Error ? eObj.message : t("saveFailed"));
    } finally {
      setSavingQty(false);
    }
  };

  const runWorkflow = async (
    action: "submit_approval" | "approve" | "reject",
    reason = "",
  ) => {
    if (!session?.csrf_token || workingAction) return;
    if (action === "reject" && reason.trim().length < 4) {
      setErr(t("rejectReasonHelp"));
      return;
    }
    setErr("");
    setNotice("");
    const ids = (data?.proposals ?? [])
      .filter((p) => selected.includes(p.id))
      .filter((p) =>
        action === "submit_approval"
          ? ["DRAFT", "REJECTED"].includes(p.status)
          : p.status === "PENDING",
      )
      .map((p) => p.id);
    if (!ids.length) {
      setErr("Hãy chọn các dòng có trạng thái phù hợp để xử lý.");
      return;
    }
    const verb =
      action === "submit_approval"
        ? "Gửi duyệt"
        : action === "approve"
          ? "Phê duyệt"
          : "Từ chối";
    if (
      !window.confirm(
        verb +
          " " +
          ids.length +
          " đề xuất · " +
          [
            ...new Set(
              data?.proposals
                .filter((p) => ids.includes(p.id))
                .map((p) => p.location_code),
            ),
          ].join(", ") +
          " · " +
          (supplierFilter || "Tất cả nhà cung cấp") +
          "?",
      )
    )
      return;
    setWorkingAction(action);
    try {
      const res = await apiPost<{
        submitted_count?: number;
        updated_count?: number;
      }>("/api/sia/replenishment/", session.csrf_token, {
        action,
        proposal_ids: ids,
        supplier: supplierFilter,
        location: selectedStore,
        source_kind: filters.source_kind,
        reason,
      });
      const cnt = res.submitted_count ?? res.updated_count ?? 0;
      setNotice(
        action === "submit_approval"
          ? t("submitted", { count: cnt })
          : action === "approve"
            ? t("approved", { count: cnt })
            : t("rejected", { count: cnt }),
      );
      setShowRejectBox(false);
      setRejectReason("");
      loadData();
      refreshWorkspace();
    } catch (eObj: unknown) {
      setErr(eObj instanceof Error ? eObj.message : t("workflowFailed"));
    } finally {
      setWorkingAction(null);
    }
  };

  const effStart = filters.start_date || siaData?.meta.start_date || "";
  const effEnd = filters.end_date || siaData?.meta.end_date || "";
  const exportPoHref = `/api/sia/replenishment/?${buildQueryString({
    preset: filters.preset === "custom" ? "" : filters.preset,
    location: selectedStore,
    supplier: supplierFilter,
    source_kind: filters.source_kind,
    sku: selectedSku,
    status: statusFilter,
    start_date: effStart,
    end_date: effEnd,
    export: "xlsx",
  })}`;
  const exportPoFile = buildExportFilename(
    "MartVi_Insight_De_Xuat_Dat_Hang_NCC",
    {
      startDate: effStart,
      endDate: effEnd,
      location: selectedStore,
      supplier: supplierFilter,
    },
    "xlsx",
  );

  return (
    <>
      <PageMeta
        title="Đề xuất Đặt hàng & Phê duyệt | MartVi Insight"
        description="Tính số lượng cần bổ sung, kiểm tra và duyệt đề xuất đặt hàng"
      />
      <SIAPageHeader
        title="Đề xuất đặt hàng"
        subtitle={t("pageHelp")}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {data?.capabilities.can_edit_proposals && (
              <Button
                type="button"
                size="sm"
                disabled={Boolean(workingAction) || savingQty}
                onClick={() => void runWorkflow("submit_approval")}
              >
                {t(
                  workingAction === "submit_approval" ? "working" : "submitAll",
                )}
              </Button>
            )}
            {data?.capabilities.can_approve_proposals &&
              data.summary.pending_count > 0 && (
                <>
                  <Button
                    type="button"
                    size="sm"
                    disabled={Boolean(workingAction) || savingQty}
                    onClick={() => void runWorkflow("approve")}
                  >
                    {t(workingAction === "approve" ? "working" : "approveAll")}
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={Boolean(workingAction) || savingQty}
                    onClick={() => setShowRejectBox((v) => !v)}
                  >
                    {t("rejectAll")}
                  </Button>
                </>
              )}
            {Boolean(data?.proposals.length) && (
              <ExcelExportLink
                href={exportPoHref}
                downloadName={exportPoFile}
                label={t("exportList")}
              />
            )}
          </div>
        }
      />

      {data && (
        <p className="mb-4 text-xs leading-relaxed text-slate-600 dark:text-slate-300">
          {t("bulkScope")}
        </p>
      )}

      {notice && (
        <div
          role="status"
          className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50/80 p-3.5 text-xs font-medium text-emerald-800 dark:border-emerald-500/30 dark:bg-emerald-500/12 dark:text-emerald-200"
        >
          {notice}
        </div>
      )}
      {err && !editItem && (
        <div
          role="alert"
          className="mb-4 rounded-xl border border-rose-200 bg-rose-50/80 p-3.5 text-xs font-medium text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/12 dark:text-rose-300"
        >
          {err}
        </div>
      )}

      {showRejectBox && (
        <div className="mb-5 flex flex-wrap items-center gap-2 rounded-xl border border-rose-200 bg-rose-50/70 p-4 dark:border-rose-500/30 dark:bg-rose-500/10">
          <input
            type="text"
            value={rejectReason}
            onChange={(e) => setRejectReason(e.target.value)}
            aria-label={t("rejectReason")}
            placeholder={t("rejectReasonPlaceholder")}
            className="h-9 min-w-64 flex-1 rounded-lg border border-rose-200 bg-white px-3 text-xs dark:border-slate-700 dark:bg-slate-900 dark:text-white"
          />
          <Button
            type="button"
            variant="destructive"
            size="sm"
            disabled={Boolean(workingAction)}
            onClick={() => void runWorkflow("reject", rejectReason)}
          >
            {t(workingAction === "reject" ? "working" : "confirmReject")}
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={Boolean(workingAction)}
            onClick={() => {
              setShowRejectBox(false);
              setRejectReason("");
            }}
          >
            {t("cancel")}
          </Button>
        </div>
      )}

      {!data && !err && <SIASkeletonDashboard />}

      {data && (
        <div className="space-y-4">
          {data.summary.held_count > 0 && (
            <div
              role="status"
              className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950 dark:bg-amber-950 dark:text-amber-100"
            >
              <strong>
                Tạm giữ {data.summary.held_count} đề xuất do thiếu số tồn mới
              </strong>
              <p>
                {data.summary.held_stores.join(", ")} · Ngày có dữ liệu gần nhất{" "}
                {data.summary.held_dates
                  .map((d) => d.split("-").reverse().join("/"))
                  .join(", ") || "chưa xác định"}
                . Cập nhật số tồn trước khi đặt hàng. Tổng tiền bên dưới đã loại
                các dòng này.
              </p>
            </div>
          )}
          {/* Summary + Filters */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
            <SIAKpiCard
              label={t("summaryValue")}
              value={formatVnd(data.summary.total_value, true)}
              subtext={t("summaryCount", { count: data.summary.total_lines })}
            />
            <div className="space-y-2 rounded-xl border border-slate-200/90 bg-white p-3 dark:border-slate-800/90 dark:bg-[#131C2E]">
              <span className="text-xs font-medium text-slate-500 dark:text-slate-400">
                {t("proposalStatus")}
              </span>
              <div className="flex flex-wrap gap-2">
                <Badge color="light" size="sm">
                  {t("status.DRAFT")}: {data.summary.draft_count}
                </Badge>
                <Badge color="warning" size="sm">
                  {t("status.PENDING")}: {data.summary.pending_count}
                </Badge>
                <Badge color="success" size="sm">
                  {t("status.APPROVED")}: {data.summary.approved_count}
                </Badge>
                <Badge color="error" size="sm">
                  {t("status.REJECTED")}: {data.summary.rejected_count}
                </Badge>
              </div>
            </div>
          </div>
          <div className="grid grid-cols-1 gap-3 @2xl:grid-cols-3">
            <label className="flex min-w-0 flex-col text-xs font-medium text-slate-500 dark:text-slate-400">
              Cửa hàng
              <SIASelect
                aria-label="Lọc theo cửa hàng"
                className="mt-1 h-9 w-full bg-slate-50/70 dark:bg-slate-900"
                disabled={!!fromAlert}
                value={selectedStore}
                onChange={(e) => {
                  setStoreFilter(e.target.value);
                  setEditItem(null);
                }}
              >
                <option value="">Tất cả cửa hàng</option>
                {siaData?.meta.locations.map((st) => (
                  <option key={st.code} value={st.code}>
                    {st.code} · {st.name}
                  </option>
                ))}
              </SIASelect>
            </label>
            <div className="min-w-0">
              <label className="block text-xs font-medium text-slate-500 dark:text-slate-400">
                Lọc theo Nhà cung cấp
              </label>
              <SIASelect
                value={supplierFilter}
                aria-label="Lọc theo Nhà cung cấp"
                onChange={(e) => {
                  setSupplierFilter(e.target.value);
                  setEditItem(null);
                }}
                className="mt-1 h-9 w-full rounded-lg border border-slate-200 bg-slate-50/70 px-3 text-xs font-medium text-slate-800 focus:bg-white dark:border-slate-700 dark:bg-slate-900 dark:text-white"
              >
                <option value="">Tất cả Nhà cung cấp</option>
                {data.suppliers.map((s) => (
                  <option key={s.code} value={s.code}>
                    {s.code} — {s.name}
                  </option>
                ))}
              </SIASelect>
            </div>
            <div className="min-w-0">
              <label className="block text-xs font-medium text-slate-500 dark:text-slate-400">
                Lọc theo Trạng thái duyệt
              </label>
              <SIASelect
                value={statusFilter}
                aria-label="Lọc theo Trạng thái duyệt"
                onChange={(e) => {
                  setStatusFilter(e.target.value);
                  setEditItem(null);
                }}
                className="mt-1 h-9 w-full rounded-lg border border-slate-200 bg-slate-50/70 px-3 text-xs font-medium text-slate-800 focus:bg-white dark:border-slate-700 dark:bg-slate-900 dark:text-white"
              >
                <option value="">Tất cả trạng thái</option>
                <option value="DRAFT">{t("status.DRAFT")}</option>
                <option value="PENDING">{t("status.PENDING")}</option>
                <option value="APPROVED">{t("status.APPROVED")}</option>
                <option value="SENT">Đã gửi nhà cung cấp</option>
                <option value="TRANSIT">Đang về</option>
                <option value="RECEIVED">Đã nhận hàng</option>
                <option value="REJECTED">{t("status.REJECTED")}</option>
              </SIASelect>
            </div>
          </div>

          {/* Proposals Table */}
          <SIASectionTabs defaultValue={simSample ? "simulation" : "proposals"}>
            <SIASection value="proposals" label="proposals">
              <SIAPanel
                title="Danh sách Đề xuất Đặt hàng"
                subtitle={t("listHelp")}
              >
                {data.proposals.length > 0 && (
                  <div className="mb-3 flex flex-wrap gap-3 text-sm">
                    <span>Đã chọn {selected.length} dòng</span>
                    <button
                      type="button"
                      className="text-brand-500"
                      onClick={() =>
                        setSelected(
                          data.proposals
                            .filter((p) =>
                              ["PENDING", "DRAFT", "REJECTED"].includes(
                                p.status,
                              ),
                            )
                            .map((p) => p.id),
                        )
                      }
                    >
                      Chọn toàn bộ theo bộ lọc
                    </button>
                    <button type="button" onClick={() => setSelected([])}>
                      Bỏ chọn
                    </button>
                  </div>
                )}
                <ReplenishmentProposals
                  selected={selected}
                  toggle={(id) =>
                    setSelected((old) =>
                      old.includes(id)
                        ? old.filter((i) => i !== id)
                        : [...old, id],
                    )
                  }
                  key={replUrl}
                  onShipment={
                    data.capabilities.can_approve_proposals
                      ? async (item, action, reference) => {
                          if (!session?.csrf_token || workingAction) return;
                          setWorkingAction(action);
                          setErr("");
                          setNotice("");
                          try {
                            await apiPost(
                              "/api/sia/replenishment/",
                              session.csrf_token,
                              {
                                action,
                                proposal_ids: [item.id],
                                code: item.code,
                                reference,
                                source_kind: filters.source_kind,
                                location: item.location_code,
                                supplier: item.supplier_code,
                              },
                            );
                            setNotice(
                              "Đã cập nhật trạng thái giao nhận của " +
                                item.sku +
                                ".",
                            );
                            loadData();
                            refreshWorkspace();
                          } catch (e) {
                            setErr(
                              e instanceof Error
                                ? e.message
                                : "Chưa cập nhật được trạng thái.",
                            );
                          } finally {
                            setWorkingAction(null);
                          }
                        }
                      : undefined
                  }
                  proposals={data.proposals}
                  canEdit={data.capabilities.can_edit_proposals}
                  editing={editItem}
                  quantity={editQty}
                  reason={editReason}
                  saving={savingQty || Boolean(workingAction)}
                  error={err}
                  onEdit={(proposal) => {
                    setEditItem(proposal);
                    setEditQty(String(proposal.final_qty));
                    setEditReason(proposal.planner_reason || "");
                    setErr("");
                  }}
                  onQuantityChange={setEditQty}
                  onReasonChange={setEditReason}
                  onSave={(event) => void handleSaveQty(event)}
                  onCancel={() => {
                    setEditItem(null);
                    setErr("");
                    setEditReason("");
                  }}
                />
              </SIAPanel>
            </SIASection>
            <SIASection value="simulation" label="simulation">
              <SIAPanel
                title="Mô phỏng Kiểm chứng Hiệu quả Chính sách Đặt hàng 13 Tuần"
                subtitle={
                  data.policy_simulation.available
                    ? businessText(data.policy_simulation.disclaimer)
                    : "Chưa đủ lịch sử bán hàng"
                }
              >
                <div className="mb-3 flex flex-wrap items-center gap-3 text-sm">
                  <strong>
                    {data.policy_simulation.sample
                      ? "Dữ liệu mẫu · Chỉ dùng để kiểm thử"
                      : "Nguồn đang chọn"}{" "}
                    {data.policy_simulation.available &&
                      `· ${data.policy_simulation.pair_count} cặp cửa hàng và mặt hàng`}
                  </strong>
                  <button
                    type="button"
                    className="font-semibold text-brand-500"
                    onClick={() => setSimSample(!simSample)}
                  >
                    {simSample
                      ? "Trở về nguồn đang chọn"
                      : "Mô phỏng riêng trên dữ liệu mẫu"}
                  </button>
                </div>
                {!data.policy_simulation.available ? (
                  <p className="text-sm">
                    Cần ít nhất 20 tuần có dữ liệu bán hàng cho cùng một mặt
                    hàng tại một cửa hàng để mô phỏng 13 tuần. Hãy đổi bộ lọc
                    hoặc bổ sung dữ liệu.
                  </p>
                ) : (
                  <div className="grid grid-cols-1 gap-4 @3xl:grid-cols-3">
                    <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-4 dark:border-slate-700/80 dark:bg-slate-800/40">
                      <span className="text-xs font-semibold text-slate-500 dark:text-slate-400">
                        Chính sách Thủ công · Trung bình 4 tuần
                      </span>
                      <p className="mt-2.5 text-sm text-slate-800 tabular-nums dark:text-slate-100">
                        Tỷ lệ hết hàng:{" "}
                        <strong>
                          {formatPct(
                            data.policy_simulation.manual_baseline
                              .stockout_rate_pct,
                          )}
                        </strong>
                      </p>
                      <p className="mt-1 text-sm text-slate-800 tabular-nums dark:text-slate-100">
                        Tồn bình quân:{" "}
                        <strong>
                          {formatVnd(
                            data.policy_simulation.manual_baseline
                              .avg_inventory_value,
                            true,
                          )}
                        </strong>
                      </p>
                      <p className="mt-1 text-sm text-rose-600 tabular-nums dark:text-rose-400">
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
                        Chính sách Đề xuất Tự động MartVi Insight
                      </span>
                      <p className="mt-2.5 text-sm text-slate-800 tabular-nums dark:text-slate-100">
                        Tỷ lệ hết hàng:{" "}
                        <strong className="text-emerald-700 dark:text-emerald-300">
                          {formatPct(
                            data.policy_simulation.sia_lite_policy
                              .stockout_rate_pct,
                          )}
                        </strong>
                      </p>
                      <p className="mt-1 text-sm text-slate-800 tabular-nums dark:text-slate-100">
                        Tồn bình quân:{" "}
                        <strong>
                          {formatVnd(
                            data.policy_simulation.sia_lite_policy
                              .avg_inventory_value,
                            true,
                          )}
                        </strong>
                      </p>
                      <p className="mt-1 text-sm text-emerald-700 tabular-nums dark:text-emerald-300">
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
                        So sánh với cách đặt thủ công
                      </span>
                      <h4 className="mt-1.5 text-xl font-bold text-indigo-600 tabular-nums dark:text-indigo-300">
                        {data.policy_simulation.stockout_reduction_pct_pt === 0
                          ? "Tỷ lệ hết hàng không đổi"
                          : `${data.policy_simulation.stockout_reduction_pct_pt > 0 ? "Giảm" : "Tăng"} ${Math.abs(data.policy_simulation.stockout_reduction_pct_pt)} điểm % hết hàng`}
                      </h4>
                      <p className="mt-1.5 text-xs text-slate-600 tabular-nums dark:text-slate-300">
                        Chênh lệch doanh thu giữ lại ước tính:{" "}
                        <strong className="text-slate-900 dark:text-white">
                          {formatVnd(
                            data.policy_simulation.lost_revenue_saved,
                            true,
                          )}
                        </strong>
                      </p>
                    </div>
                  </div>
                )}
              </SIAPanel>
            </SIASection>
          </SIASectionTabs>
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
  const { session, filters, siaData } = useSmartBI();
  const abcUrl = `/api/sia/abc-xyz/?${buildQueryString({ location: filters.location, source_kind: filters.source_kind, revision: siaData?.meta.revision || "" })}`;
  const [data, setData] = useState<ABCXYZPayload | null>(() =>
    peekApiCache<ABCXYZPayload>(abcUrl),
  );
  const [selectedCell, setSelectedCell] = useState("");
  const [view, setView] = useState("matrix");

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
        title="Phân nhóm mặt hàng | MartVi Insight"
        description="Phân nhóm theo doanh thu, nhu cầu và đề xuất tồn kho"
      />
      <SIAPageHeader
        title="Phân nhóm mặt hàng"
        subtitle="Chữ đầu cho biết mức đóng góp doanh thu từ cao đến thấp (A, B, C). Chữ sau cho biết nhu cầu từ ổn định đến biến động mạnh (X, Y, Z). Chọn một nhóm để xem sản phẩm."
      />

      {!data && <SIASkeletonDashboard />}

      {data && (
        <div className="space-y-4">
          {/* 9-Box Grid */}
          <SIASectionTabs value={view} onValueChange={setView}>
            <SIASection value="matrix" label="matrix">
              <div className="grid grid-cols-1 gap-4 @3xl:grid-cols-3">
                {data.matrix_cells.map((cell) => {
                  const active = selectedCell === cell.cell;
                  return (
                    <button
                      key={cell.cell}
                      type="button"
                      onClick={() => {
                        setSelectedCell(active ? "" : cell.cell);
                        setView("details");
                      }}
                      className={`flex flex-col rounded-xl border p-3.5 text-start transition ${
                        active
                          ? "border-brand-500 bg-indigo-50/50 ring-2 ring-brand-500/20 dark:border-brand-400 dark:bg-indigo-500/12"
                          : "border-slate-200/90 bg-white hover:border-slate-300 dark:border-slate-800/90 dark:bg-[#131C2E] dark:hover:border-slate-700"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-base font-bold tracking-tight text-slate-900 dark:text-white">
                          Nhóm {cell.cell}
                        </span>
                        <Badge color={cell.tone} size="sm">
                          {cell.sku_count} mặt hàng · {cell.revenue_share_pct}%
                          doanh thu
                        </Badge>
                      </div>
                      <p className="mt-2.5 text-xs leading-relaxed text-slate-600 dark:text-slate-300">
                        {businessText(cell.policy)}
                      </p>
                      <p className="mt-2.5 border-t border-slate-100 pt-2 text-[11px] text-slate-400 tabular-nums dark:border-slate-800/80">
                        Tỷ trọng vốn tồn: {cell.inventory_share_pct}% ·{" "}
                        {cell.sample_skus.join(", ") || "Không có mặt hàng"}
                      </p>
                    </button>
                  );
                })}
              </div>
            </SIASection>
            <SIASection value="details" label="skuDetails">
              <SIAPanel
                title={`Chi tiết từng mặt hàng${selectedCell ? ` — Đang lọc ô ${selectedCell}` : ""}`}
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
                {!filteredItems.length && (
                  <p role="status">
                    Không có mặt hàng trong nhóm này. Hãy chọn nhóm khác hoặc bỏ
                    lọc.
                  </p>
                )}
                <SIAPaginatedSection
                  key={selectedCell || "all"}
                  rows={filteredItems}
                >
                  {(pageAbcItems) => (
                    <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
                      <table className="w-full text-xs">
                        <thead>
                          <tr className="border-b border-slate-200 text-slate-600 dark:border-slate-800">
                            <th className="text-start">Mã hàng</th>
                            <th className="text-start">Sản phẩm</th>
                            <th className="text-start">Ngành hàng</th>
                            <th className="text-center">Nhóm hàng</th>
                            <th className="text-end">Độ biến động nhu cầu</th>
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
                              <td className="whitespace-nowrap">
                                {item.category}
                              </td>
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
                              <td className="max-w-[260px] text-[11.5px] leading-snug">
                                {businessText(item.policy_recommendation)}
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
        </div>
      )}
    </>
  );
}

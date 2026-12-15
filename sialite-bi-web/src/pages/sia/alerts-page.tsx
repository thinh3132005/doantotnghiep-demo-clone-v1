import { PageMeta } from "@/components/shared/page-meta";
import {
  SIAPageHeader,
  SIAPaginatedSection,
  SIAPanel,
  SIASkeletonDashboard,
} from "@/components/shared/sia-ui";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useSmartBI } from "@/contexts";
import { useTranslations } from "@/i18n";
import { SmartBIWaterfallChart } from "@/pages/smartbi/chart-widgets";
import {
  apiGet,
  apiPost,
  buildQueryString,
  formatFullDate,
  formatNum,
  formatPct,
} from "@/services/smartbi-api";
import { useEffect, useState } from "react";
import { Link } from "react-router";

interface AlertsAnomaliesPayload {
  source: string;
  checked_at?: string | null;
  sync_delayed?: boolean;
  catalog?: {
    store: string;
    code: string;
    product: string;
    sku: string;
    unit: string;
    stock: number;
    minimum: number;
    threshold: number;
    warehouse: boolean;
    as_of: string;
    state: string;
  }[];
  held_alerts: number;
  held_stores: string[];
  ai_badge: string;
  evaluation: {
    sample_total: number;
    sample_hits: number;
    planted_events: number;
    detected_ground_truth: number;
    recall_pct: number | null;
    precision_pct: number | null;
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

type Entry = AlertsAnomaliesPayload["alerts"][number];
type AlertRow = Entry & {
  product: string;
  store: string;
  issue: string;
  state: string;
  out: boolean;
};
type Save = (body: Record<string, unknown>, message: string) => Promise<void>;
const muted = "text-xs text-slate-500 dark:text-slate-400";
const border = "rounded-lg border border-slate-200 dark:border-slate-800";
const openAlert = (row: Entry) => row.status === "NEW" || row.status === "SEEN";
const isStock = (row: Entry) =>
  ["STOCKOUT", "LOW_STOCK"].includes(row.alert_type);
const amount = (value: number | null) =>
  value == null ? "—" : formatNum(value);
const priority = (a: AlertRow, b: AlertRow) =>
  Number(b.out) - Number(a.out) ||
  (a.days_until_stockout ?? Infinity) - (b.days_until_stockout ?? Infinity) ||
  Number(b.severity === "HIGH") - Number(a.severity === "HIGH");

export default function SIAAlertsPage() {
  const { filters } = useSmartBI();
  const url =
    "/api/sia/alerts/?" +
    buildQueryString({
      location: filters.location,
      source_kind: filters.source_kind,
      preset: filters.preset,
      start_date: filters.preset === "custom" ? filters.start_date : "",
      end_date: filters.preset === "custom" ? filters.end_date : "",
    });
  return <AlertWorkspace key={url} url={url} />;
}

function AlertWorkspace({ url }: { url: string }) {
  const t = useTranslations("siaAlerts");
  const {
    session,
    siaData,
    refreshWorkspace,
    hideCostProfit,
    filters,
    setFilters,
  } = useSmartBI();
  const [data, setData] = useState<AlertsAnomaliesPayload>();
  const [revision, reload] = useState(0);
  const [failed, setFailed] = useState(false);
  const [tab, setTab] = useState("");
  const [stockState, setStockState] = useState("Tất cả");
  const [selected, select] = useState<number | "prefs" | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(false);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    let running = false;
    async function loadAlerts() {
      if (running || controller.signal.aborted) return;
      window.clearTimeout(timer);
      running = true;
      let wait = 5000;
      try {
        const result = await apiGet<AlertsAnomaliesPayload>(
          url,
          controller.signal,
          { bypassCache: true },
        );
        if (!controller.signal.aborted) {
          setData(result);
          setFailed(false);
          wait = result.checked_at ? 2000 : 15000;
        }
      } catch {
        if (!controller.signal.aborted) setFailed(true);
      } finally {
        running = false;
        if (!document.hidden && !controller.signal.aborted)
          timer = window.setTimeout(loadAlerts, wait);
      }
    }
    const onVisibility = () => {
      if (!document.hidden) void loadAlerts();
      else window.clearTimeout(timer);
    };
    document.addEventListener("visibilitychange", onVisibility);
    void loadAlerts();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [url, revision]);
  useEffect(() => {
    if (!notice) return;
    const id = setTimeout(() => setNotice(""), 4000);
    return () => clearTimeout(id);
  }, [notice]);

  const show = (value: typeof selected) => {
    setError(false);
    select(value);
  };
  const save: Save = async (body, success) => {
    if (saving) return;
    setError(false);
    setSaving(true);
    try {
      if (!session?.csrf_token) throw new Error();
      await apiPost("/api/sia/alerts/", session.csrf_token, body);
      select(null);
      setNotice(success);
      // Reflect confirmed changes even if the following refresh fails.
      setData((previous) => {
        if (!previous) return previous;
        if (body.action === "alert_status")
          return {
            ...previous,
            alerts: previous.alerts.map((row) =>
              row.id === body.id
                ? { ...row, status: String(body.status) }
                : row,
            ),
          };
        if (body.action === "anomaly_feedback")
          return {
            ...previous,
            anomalies: previous.anomalies.map((row) =>
              row.id === body.id
                ? { ...row, feedback: String(body.feedback) }
                : row,
            ),
          };
        return {
          ...previous,
          preferences: {
            receive_low_stock_alert: !!body.receive_low_stock_alert,
            receive_anomaly_alert: !!body.receive_anomaly_alert,
          },
        };
      });
      setFailed(false);
      reload((n) => n + 1);
      if (body.action === "alert_status") void refreshWorkspace();
    } catch {
      setError(true);
    } finally {
      setSaving(false);
    }
  };

  const retry = (
    <div role="alert" className="flex items-center gap-3 text-sm">
      {t("loadError")}
      <Button
        size="sm"
        variant="outline"
        onClick={() => {
          setFailed(false);
          reload((n) => n + 1);
        }}
      >
        {t("retry")}
      </Button>
    </div>
  );
  if (!data) return failed ? retry : <SIASkeletonDashboard />;

  const stores = new Map(siaData?.meta.locations.map((s) => [s.code, s.name]));
  const products = new Map(
    siaData?.sku_table.map((p) => [p.sku, p.product_name]),
  );
  const storeName = (code: string) =>
    code === "ALL" ? t("general") : stores.get(code) || code;
  const rows = data.alerts.map((row) => {
    // A recurring alert keeps its original type when inventory changes.
    const out =
      row.current_stock == null
        ? row.alert_type === "STOCKOUT"
        : row.current_stock <= 0;
    const snapshotName = row.message.includes(" — Tồn hiện tại:")
      ? row.message.split(" — Tồn hiện tại:")[0]
      : "";
    return {
      ...row,
      out,
      issue: t(out ? "out" : "low"),
      state: t(row.status),
      store: storeName(row.location_code),
      product:
        products.get(row.sku) ||
        snapshotName ||
        (isStock(row) ? t("product") : row.title),
    };
  });
  const stock = rows.filter(isStock);
  const pending = stock.filter(openAlert).sort(priority);
  const history = stock.filter((r) => !openAlert(r));
  const messages = rows.filter((r) => !isStock(r));
  const current = rows.find((r) => r.id === selected);
  const catalog = data.catalog ?? [];
  const listed =
    stockState === "Tất cả"
      ? catalog
      : catalog.filter((r) => r.state === stockState);
  const tabs = {
    pending: pending.length,
    ...(data.checked_at ? { products: catalog.length } : {}),
    history: history.length,
    messages: messages.length,
    anomalies: data.anomalies.length,
  };
  const saveError = error ? (
    <p role="alert" className="text-sm text-red-700 dark:text-red-300">
      {t("saveError")}
    </p>
  ) : null;
  return (
    <>
      <PageMeta
        title={t("title") + " | MartVi Insight"}
        description={t("help")}
      />
      <SIAPageHeader
        title={t("title")}
        subtitle={
          data.checked_at
            ? data.source + " · Đồng bộ lúc " + data.checked_at
            : data.source
        }
        actions={
          <Button size="sm" variant="outline" onClick={() => show("prefs")}>
            {t("prefs")}
          </Button>
        }
      />
      {!data.checked_at &&
        siaData?.meta.source_kinds.some((x) => x.code === "pos_live") && (
          <Button
            className="mb-3"
            type="button"
            variant="outline"
            onClick={() =>
              setFilters({
                ...filters,
                source_kind: "pos_live",
                category: "",
                location: filters.location.startsWith("POS_")
                  ? filters.location
                  : "",
              })
            }
          >
            Xem tất cả sản phẩm tại quầy
          </Button>
        )}
      {data.sync_delayed && (
        <p
          role="alert"
          className="mb-3 text-sm text-amber-800 dark:text-amber-300"
        >
          Chưa cập nhật được dữ liệu mới. Kiểm tra thời gian đồng bộ trước khi
          đặt hàng.
        </p>
      )}
      {data.held_alerts > 0 && (
        <p
          role="status"
          className="mb-3 rounded-lg border border-amber-300 p-3 text-sm text-amber-800 dark:text-amber-300"
        >
          Tạm ngừng {data.held_alerts} cảnh báo tồn kho tại{" "}
          {data.held_stores.join(", ")} do chưa có số tồn mới. Cập nhật dữ liệu
          trước khi quyết định nhập hàng.
        </p>
      )}
      {failed && retry}
      {notice && (
        <div
          role="status"
          className="fixed start-1/2 bottom-5 z-50 w-max max-w-[85vw] -translate-x-1/2 rounded-lg bg-teal-800 px-4 py-3 text-sm text-white shadow-md rtl:translate-x-1/2"
        >
          {notice}
        </div>
      )}
      <Tabs
        value={
          tab || (!pending.length && data.checked_at ? "products" : "pending")
        }
        onValueChange={(value) => {
          setTab(String(value));
          show(null);
        }}
        className="min-w-0 gap-3"
      >
        <TabsList
          aria-label={t("title")}
          className="grid h-auto! w-full grid-cols-2 @2xl:flex @2xl:w-fit @2xl:flex-wrap"
        >
          {Object.entries(tabs).map(([key, count]) => (
            <TabsTrigger
              className="min-h-9 px-2! text-xs whitespace-normal"
              key={key}
              value={key}
            >
              {key === "products" ? "Tất cả sản phẩm" : t(key)}{" "}
              <span className="ms-1 tabular-nums">({count})</span>
            </TabsTrigger>
          ))}
        </TabsList>
        {data.checked_at && (
          <TabsContent value="products">
            <SIAPanel
              title="Tồn kho theo cửa hàng"
              subtitle="Hết hàng khi tồn bằng 0. Sắp hết khi còn hàng nhưng đã chạm ngưỡng đặt lại. Trong 7 ngày đầu, ngưỡng đặt lại bằng mức tối thiểu tại quầy."
            >
              <div
                className="mb-3 flex flex-wrap gap-2"
                role="group"
                aria-label="Lọc theo tình trạng tồn kho"
              >
                {["Tất cả", "Đủ hàng", "Sắp hết hàng", "Hết hàng"].map(
                  (state) => (
                    <Button
                      type="button"
                      key={state}
                      size="sm"
                      aria-pressed={stockState === state}
                      variant={stockState === state ? "default" : "outline"}
                      onClick={() => setStockState(state)}
                    >
                      {state} (
                      {state === "Tất cả"
                        ? catalog.length
                        : catalog.filter((r) => r.state === state).length}
                      )
                    </Button>
                  ),
                )}
              </div>
              <SIAPaginatedSection
                key={stockState}
                rows={listed}
                hideSinglePage
                searchThreshold={0}
                searchPlaceholder="Tìm sản phẩm, cửa hàng hoặc trạng thái…"
              >
                {(page) =>
                  page.length ? (
                    <div className="divide-y divide-slate-200 text-xs dark:divide-slate-700">
                      <div className="hidden grid-cols-[2fr_1.6fr_1fr_1fr_1fr_1.1fr] gap-3 rounded-t-lg bg-slate-50 px-3 py-3 font-semibold text-slate-600 @3xl:grid dark:bg-slate-900 dark:text-slate-300">
                        <span>Sản phẩm</span>
                        <span>Cửa hàng</span>
                        <span className="text-end">Còn bán</span>
                        <span className="text-end">Tối thiểu</span>
                        <span className="text-end">Ngưỡng đặt lại</span>
                        <span className="text-end">Tình trạng</span>
                      </div>
                      {page.map((r) => (
                        <div
                          key={r.code + "-" + r.sku}
                          className="grid grid-cols-3 items-center gap-3 px-1 py-3 tabular-nums @3xl:grid-cols-[2fr_1.6fr_1fr_1fr_1fr_1.1fr] @3xl:px-3"
                        >
                          <div className="col-span-2 min-w-0 wrap-anywhere @3xl:col-auto">
                            <strong className="text-sm">{r.product}</strong>
                            <p className={muted}>{r.sku}</p>
                          </div>
                          <div className="col-span-full @3xl:col-auto">
                            {r.store}
                            <p className={muted}>
                              {r.warehouse ? "Kho liên kết" : "Quầy bán hàng"}
                            </p>
                          </div>
                          <div className="@3xl:text-end">
                            <span className="block @3xl:hidden">Còn bán</span>
                            <strong>
                              {formatNum(r.stock)} {r.unit}
                            </strong>
                          </div>
                          <div className="text-end">
                            <span className="block @3xl:hidden">Tối thiểu</span>
                            {formatNum(r.minimum)}
                          </div>
                          <div className="text-end">
                            <span className="block @3xl:hidden">
                              Ngưỡng đặt lại
                            </span>
                            {formatNum(r.threshold, 1)}
                          </div>
                          <div className="col-start-3 row-start-1 text-end @3xl:col-auto @3xl:row-auto">
                            <Badge
                              color={
                                r.stock <= 0
                                  ? "error"
                                  : r.stock <= r.threshold
                                    ? "warning"
                                    : "success"
                              }
                              size="sm"
                            >
                              {r.state}
                            </Badge>
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className={muted}>
                      {stockState === "Tất cả"
                        ? "Chưa có sản phẩm đang bán trong phạm vi đã chọn."
                        : "Không có sản phẩm thuộc tình trạng này."}
                    </p>
                  )
                }
              </SIAPaginatedSection>
            </SIAPanel>
          </TabsContent>
        )}
        <TabsContent value="pending">
          <StockList
            rows={pending}
            onShow={show}
            onHistory={() => setTab("history")}
          />
        </TabsContent>
        <TabsContent value="history">
          <StockList history rows={history} onShow={show} />
        </TabsContent>
        <TabsContent value="messages">
          <SIAPanel title={t("messages")} subtitle={t("messageHelp")}>
            <SIAPaginatedSection
              rows={messages}
              hideSinglePage
              searchPlaceholder={t("searchNotice")}
            >
              {(items) => (
                <div className="divide-y divide-slate-200 dark:divide-slate-700">
                  {!items.length && <p className={muted}>{t("empty")}</p>}
                  {items.map((r) => (
                    <div
                      key={r.id}
                      className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm"
                    >
                      <div className="min-w-0">
                        <p className={muted}>
                          {r.created_at} · {r.store} · {r.state}
                        </p>
                        <p className="my-1 font-semibold">{r.title}</p>
                        <p>{r.message}</p>
                      </div>
                      {openAlert(r) && (
                        <Button
                          size="xs"
                          variant="outline"
                          onClick={() => show(r.id)}
                        >
                          {t("details")}
                        </Button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </SIAPaginatedSection>
          </SIAPanel>
        </TabsContent>
        <TabsContent value="anomalies">
          {saveError}
          <Anomalies
            data={data}
            save={save}
            saving={saving}
            storeName={storeName}
            chart={!hideCostProfit}
          />
        </TabsContent>
      </Tabs>
      <Dialog
        open={selected !== null}
        onOpenChange={(open) => {
          if (!open && !saving) show(null);
        }}
      >
        <DialogContent className="max-h-[90dvh] overflow-y-auto">
          {current && (
            <AlertDetail
              key={current.id}
              row={current}
              save={save}
              saving={saving}
            />
          )}
          {selected === "prefs" && (
            <Preferences data={data.preferences} save={save} saving={saving} />
          )}
          {saveError}
        </DialogContent>
      </Dialog>
    </>
  );
}

function StockList({
  rows,
  history = false,
  onShow,
  onHistory,
}: {
  rows: AlertRow[];
  history?: boolean;
  onShow: (id: number) => void;
  onHistory?: () => void;
}) {
  const t = useTranslations("siaAlerts");
  const [kind, setKind] = useState("all");
  const [status, setStatus] = useState("");
  const statuses = history
    ? ["HANDLED", "RESOLVED", "FALSE_ALARM"]
    : ["NEW", "SEEN"];
  const matched = status ? rows.filter((row) => row.status === status) : rows;
  const out = matched.filter((r) => r.out).length;
  const counts = { all: matched.length, out, low: matched.length - out };
  const list =
    kind === "all"
      ? matched
      : matched.filter((r) => r.out === (kind === "out"));
  const filters = (
    <div
      className="flex flex-wrap items-center gap-1"
      role="group"
      aria-label={t("issue")}
    >
      {Object.entries(counts).map(([value, n]) => (
        <Button
          key={value}
          size="xs"
          variant={kind === value ? "default" : "ghost"}
          className="px-2 text-xs"
          aria-pressed={kind === value}
          onClick={() => setKind(value)}
        >
          {t(value)} ({n})
        </Button>
      ))}
    </div>
  );
  return (
    <SIAPanel
      title={t(history ? "archive" : "stock")}
      subtitle={t(history ? "archiveHelp" : "help")}
      action={
        rows.length > 0 && (
          <select
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setKind("all");
            }}
            aria-label={t("progress")}
            className="h-9 max-w-full rounded-lg border border-slate-200 bg-white px-3 text-xs font-medium dark:border-slate-700 dark:bg-slate-900"
          >
            <option value="">
              {t("anyStatus")} ({rows.length})
            </option>
            {statuses.map((value) => (
              <option key={value} value={value}>
                {t(value)} ({rows.filter((r) => r.status === value).length})
              </option>
            ))}
          </select>
        )
      }
    >
      {!rows.length ? (
        <div className="flex flex-wrap items-center gap-3 py-3 text-sm">
          {t(history ? "empty" : "caughtUp")}
          {onHistory && (
            <Button variant="outline" size="sm" onClick={onHistory}>
              {t("history")}
            </Button>
          )}
        </div>
      ) : (
        <SIAPaginatedSection
          key={kind + status}
          rows={list}
          hideSinglePage
          searchThreshold={0}
          searchPlaceholder={t("search")}
          toolbarExtra={filters}
        >
          {(items) =>
            items.length ? (
              <div className={"@container " + border}>
                <table className="block @[840px]:table @[840px]:[&_td]:px-2 @[840px]:[&_th]:px-2 @[840px]:[&_th]:whitespace-normal">
                  <thead className="hidden @[840px]:table-header-group">
                    <tr>
                      <th className="text-start">{t("product")}</th>
                      <th className="text-start">{t("store")}</th>
                      <th className="text-start">{t("issue")}</th>
                      <th className="text-start">{t("numbers")}</th>
                      {!history && <th className="text-start">{t("next")}</th>}
                      <th className="text-start">
                        {t(history ? "result" : "progress")}
                      </th>
                      <th className="text-end">{t("actions")}</th>
                    </tr>
                  </thead>
                  <tbody className="block divide-y divide-slate-200 @[840px]:table-row-group dark:divide-slate-800">
                    {items.map((row) => (
                      <tr
                        key={row.id}
                        className="grid grid-cols-2 items-center gap-y-1 py-2 @[840px]:table-row [&>td]:py-1 @[840px]:[&>td]:py-2"
                      >
                        <td className="col-span-2 font-semibold @[840px]:w-[23%]">
                          <div>{row.product}</div>
                          <span className={muted + " font-normal"}>
                            {row.sku && t("itemCode") + " " + row.sku}
                            {history ? " · " + row.created_at : ""}
                          </span>
                        </td>
                        <td className="col-span-2 @[840px]:w-[18%]">
                          {row.store}
                          {row.store !== row.location_code && (
                            <span
                              className={
                                muted + " ms-2 @[840px]:ms-0 @[840px]:block"
                              }
                            >
                              {t("storeCode")} {row.location_code}
                            </span>
                          )}
                        </td>
                        <td className="col-span-2 @[840px]:w-[14%]">
                          <Badge
                            size="sm"
                            color={
                              history ? "gray" : row.out ? "error" : "warning"
                            }
                          >
                            {row.issue}
                          </Badge>
                          {!row.out && row.days_until_stockout != null && (
                            <span
                              className={
                                muted + " ms-2 @[840px]:ms-0 @[840px]:block"
                              }
                            >
                              {row.days_until_stockout < 1
                                ? t("today")
                                : t("days", {
                                    n: amount(row.days_until_stockout),
                                  })}
                            </span>
                          )}
                        </td>
                        <td className="col-span-2">
                          <div className="flex gap-x-4 @[840px]:block">
                            <div>
                              {t("stockQty")}{" "}
                              <strong>{amount(row.current_stock)}</strong>
                            </div>
                            <div className={muted}>
                              {t("incoming")} {amount(row.in_transit_qty)}
                            </div>
                          </div>
                        </td>
                        {!history && (
                          <td className="col-span-2">
                            <span className={muted + " me-1 @[840px]:hidden"}>
                              {t("next")} ·
                            </span>
                            {t(
                              (row.in_transit_qty ?? 0) > 0
                                ? "track"
                                : row.out
                                  ? "restock"
                                  : "plan",
                            )}
                          </td>
                        )}
                        <td>
                          <Badge
                            size="sm"
                            color={
                              row.status === "NEW"
                                ? "info"
                                : row.status === "HANDLED"
                                  ? "success"
                                  : "gray"
                            }
                          >
                            {row.state}
                          </Badge>
                        </td>
                        <td className="text-end">
                          <Button
                            variant="outline"
                            size="xs"
                            className="text-xs text-brand-700 dark:text-brand-300"
                            onClick={() => onShow(row.id)}
                            aria-label={[
                              t(history ? "details" : "review"),
                              row.product,
                              row.location_code,
                            ].join(" ")}
                          >
                            {t(history ? "details" : "review")}
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className={muted}>{t("noMatches")}</p>
            )
          }
        </SIAPaginatedSection>
      )}
    </SIAPanel>
  );
}

function AlertDetail({
  row,
  save,
  saving,
}: {
  row: AlertRow;
  save: Save;
  saving: boolean;
}) {
  const t = useTranslations("siaAlerts");
  const [confirm, setConfirm] = useState<"FALSE_ALARM" | "HANDLED" | null>(
    null,
  );
  const stock = isStock(row);
  const open = openAlert(row);
  const mark = (status: string) =>
    save(
      { action: "alert_status", id: row.id, status },
      t(status === "SEEN" ? "seenDone" : stock ? "done" : "noticeDone"),
    );
  return (
    <>
      <DialogHeader>
        <DialogTitle className="pe-5">
          {stock ? row.product : row.title}
        </DialogTitle>
        <DialogDescription>
          {[
            row.sku && t("itemCode") + " " + row.sku,
            row.store,
            row.store === row.location_code
              ? ""
              : t("storeCode") + " " + row.location_code,
          ]
            .filter(Boolean)
            .join(" · ")}
        </DialogDescription>
      </DialogHeader>
      <div className="flex flex-wrap items-center gap-2">
        {stock && (
          <Badge
            size="sm"
            color={!open ? "gray" : row.out ? "error" : "warning"}
          >
            {row.issue}
          </Badge>
        )}
        <span className={muted}>
          {t("progress")} · <strong>{row.state}</strong> · {t("created")}{" "}
          {row.created_at}
        </span>
      </div>
      {stock ? (
        <>
          <dl className={"grid grid-cols-3 gap-3 p-3 " + border}>
            {Object.entries({
              stockQty: row.current_stock,
              incoming: row.in_transit_qty,
              threshold: row.rop,
            }).map(([label, value]) => (
              <div key={label}>
                <dt className={muted}>{t(label)}</dt>
                <dd className="mt-1 text-lg font-semibold">{amount(value)}</dd>
              </div>
            ))}
          </dl>
          {open ? (
            <div className="space-y-2">
              <p>{t("why")}</p>
              <p className="font-semibold">{t("next")}</p>
              <p>
                {t(
                  (row.in_transit_qty ?? 0) > 0
                    ? "trackHelp"
                    : row.out
                      ? "restockHelp"
                      : "planHelp",
                )}
              </p>
              <Link
                className="inline-block font-medium text-brand-700 underline dark:text-brand-300"
                to={
                  row.sku
                    ? "/replenishment?" +
                      new URLSearchParams({
                        sku: row.sku,
                        store: row.location_code,
                      })
                    : "/replenishment"
                }
              >
                {t("orders")} {row.sku}
              </Link>
            </div>
          ) : (
            <p>
              {t(row.status === "RESOLVED" ? "resolvedHelp" : "archiveHelp")}
            </p>
          )}
        </>
      ) : (
        <p>{row.message}</p>
      )}
      {open &&
        (confirm ? (
          <div className="space-y-3">
            <p className="font-medium">
              {t(
                confirm === "FALSE_ALARM"
                  ? "falseHelp"
                  : stock
                    ? "closeHelp"
                    : "closeNotice",
              )}
            </p>
            <div className="flex flex-wrap justify-end gap-2">
              <Button
                size="sm"
                variant="outline"
                disabled={saving}
                onClick={() => setConfirm(null)}
              >
                {t("back")}
              </Button>
              <Button
                size="sm"
                variant={confirm === "FALSE_ALARM" ? "destructive" : "default"}
                disabled={saving}
                onClick={() => void mark(confirm)}
              >
                {t(confirm === "FALSE_ALARM" ? "confirmFalse" : "confirmDone")}
              </Button>
            </div>
          </div>
        ) : (
          <div className="flex flex-wrap items-center justify-end gap-2 border-t border-slate-200 pt-4 dark:border-slate-700">
            <p className="w-full text-start font-medium">{t("choose")}</p>
            {stock && (
              <p className={"w-full text-start " + muted}>{t("guide")}</p>
            )}
            <Button
              variant="ghost"
              size="xs"
              disabled={saving}
              onClick={() => setConfirm("FALSE_ALARM")}
            >
              {t("false")}
            </Button>
            {row.status === "NEW" && (
              <Button
                variant="outline"
                size="xs"
                disabled={saving}
                onClick={() => void mark("SEEN")}
              >
                {t("seen")}
              </Button>
            )}
            <Button
              size="xs"
              disabled={saving}
              onClick={() => setConfirm("HANDLED")}
            >
              {t(stock ? "finish" : "dismiss")}
            </Button>
          </div>
        ))}
    </>
  );
}

function Preferences({
  data,
  save,
  saving,
}: {
  data: AlertsAnomaliesPayload["preferences"];
  save: Save;
  saving: boolean;
}) {
  const t = useTranslations("siaAlerts");
  const [prefs, setPrefs] = useState(data);
  return (
    <>
      <DialogHeader>
        <DialogTitle>{t("prefs")}</DialogTitle>
        <DialogDescription>{t("prefHelp")}</DialogDescription>
      </DialogHeader>
      {(["receive_low_stock_alert", "receive_anomaly_alert"] as const).map(
        (key) => (
          <label key={key} className="flex items-center gap-2">
            <input
              type="checkbox"
              className="size-4 accent-brand-600"
              disabled={saving}
              checked={prefs[key]}
              onChange={(e) => setPrefs({ ...prefs, [key]: e.target.checked })}
            />
            {t(key)}
          </label>
        ),
      )}
      <Button
        disabled={saving}
        onClick={() =>
          void save({ action: "update_prefs", ...prefs }, t("saved"))
        }
      >
        {t("save")}
      </Button>
    </>
  );
}

const RECALL_TARGET_PERCENT = 98;

function Anomalies({
  data,
  storeName,
  save,
  saving,
  chart,
}: {
  data: AlertsAnomaliesPayload;
  storeName: (code: string) => string;
  save: Save;
  saving: boolean;
  chart: boolean;
}) {
  const t = useTranslations("siaAlerts");
  const ev = data.evaluation;
  const meetsTarget =
    ev.planted_events > 0 &&
    ev.detected_ground_truth * 100 >= RECALL_TARGET_PERCENT * ev.planted_events;
  const events = data.anomalies.map((a) => ({
    ...a,
    store: storeName(a.location_code),
  }));
  return (
    <div className="space-y-3">
      {ev.sample_total > 0 && (
        <div className="rounded-lg border border-slate-200 p-3 text-sm dark:border-slate-700">
          <strong>
            Kiểm thử trên dữ liệu mẫu · {ev.sample_hits}/{ev.sample_total} sự
            kiện được phát hiện (
            {formatPct((100 * ev.sample_hits) / ev.sample_total)})
          </strong>
          <p className={muted}>
            Toàn bộ kỳ mẫu tại cửa hàng đang xem. Mục tiêu ≥ 98%. Kết quả này
            chỉ áp dụng cho bộ kiểm thử.
          </p>
        </div>
      )}
      <SIAPanel
        title={t("events")}
        subtitle={t("eventHelp")}
        action={
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span>
              {t("detectionRate")}{" "}
              <strong>
                {ev.recall_pct == null
                  ? "Chưa có dữ liệu kiểm thử"
                  : formatPct(ev.recall_pct)}
              </strong>
            </span>
            {ev.recall_pct != null && (
              <Badge size="sm" color={meetsTarget ? "success" : "warning"}>
                {t(meetsTarget ? "meetsTarget" : "belowTarget")}
              </Badge>
            )}
            <span className={muted}>
              {t("target")} ≥ {RECALL_TARGET_PERCENT}%
            </span>
          </div>
        }
      >
        <SIAPaginatedSection
          rows={events}
          searchPlaceholder={t("searchNotice")}
          hideSinglePage
        >
          {(items) => (
            <div
              className={
                "@container divide-y divide-slate-200 dark:divide-slate-800 " +
                border
              }
            >
              {!items.length && <p className="p-3 text-sm">{t("empty")}</p>}
              {items.map((a) => (
                <div
                  key={a.id}
                  className="grid items-center gap-2 p-3 text-xs @[850px]:grid-cols-[1fr_1fr_2.5fr_auto]"
                >
                  <div>
                    <div className="font-semibold">{a.store}</div>
                    <span className={muted}>{formatFullDate(a.date)}</span>
                  </div>
                  <div>
                    <Badge
                      size="sm"
                      color={
                        a.anomaly_kind === "DATA_QUALITY" ? "warning" : "info"
                      }
                    >
                      {t(a.anomaly_kind)}
                    </Badge>{" "}
                    <span className="font-semibold">
                      {formatPct(a.deviation_pct, true)}
                    </span>
                  </div>
                  <p className="leading-relaxed">
                    {a.explanation.replace(/^\[[^\]]+\]\s*/, "")}
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {["TRUE_POSITIVE", "FALSE_POSITIVE"].map((feedback) => (
                      <Button
                        size="xs"
                        key={feedback}
                        className="text-xs"
                        disabled={saving}
                        aria-pressed={a.feedback === feedback}
                        variant={
                          a.feedback === feedback ? "default" : "outline"
                        }
                        onClick={() =>
                          void save(
                            { action: "anomaly_feedback", id: a.id, feedback },
                            t("feedback"),
                          )
                        }
                      >
                        {t(feedback)}
                      </Button>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </SIAPaginatedSection>
      </SIAPanel>
      {chart && data.waterfall.steps && data.waterfall.steps.length > 0 && (
        <details className={"bg-white p-4 text-sm dark:bg-slate-900 " + border}>
          <summary className="cursor-pointer font-medium">{t("chart")}</summary>
          <SmartBIWaterfallChart steps={data.waterfall.steps} />
        </details>
      )}
      <details
        className={"space-y-2 bg-white p-4 text-sm dark:bg-slate-900 " + border}
      >
        <summary className="cursor-pointer font-medium">{t("quality")}</summary>
        <p>
          {ev.recall_pct == null
            ? "Chưa có danh sách sự kiện chuẩn trong phạm vi đang xem để đo tỷ lệ phát hiện."
            : t("recall", {
                n: ev.detected_ground_truth,
                total: ev.planted_events,
                rate: formatPct(ev.recall_pct),
              })}
        </p>
        <p>
          {ev.precision_pct != null
            ? t("precision", {
                yes: ev.reviewed_true,
                no: ev.reviewed_false,
                rate: formatPct(ev.precision_pct),
              })
            : t("unrated")}
        </p>
      </details>
    </div>
  );
}

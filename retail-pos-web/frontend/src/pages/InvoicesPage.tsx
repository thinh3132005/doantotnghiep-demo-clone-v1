import "./InvoicesPage.css";
import React, { useEffect, useState } from "react";
import {
  SlidersHorizontal,
  CalendarDays,
  Wallet,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
  Search,
  Printer,
  RotateCcw,
  LockKeyhole,
  Receipt,
  Undo2,
  ShieldAlert,
} from "lucide-react";
import { apiRequest } from "../api/client";
import type { AiOrderAnomaliesResponse, Invoice, ReturnOrder } from "../types";
import { formatDateTime, formatVND, PAYMENT_LABELS, REFUND_STATUS_LABELS } from "../utils/format";
import { useLiveSync } from "../utils/useLiveSync";
import { ReceiptModal } from "../components/ReceiptModal";
import { Modal } from "../components/Modal";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../components/Toast";

export function InvoicesPage() {
  const { showToast } = useToast();

  const [tab, setTab] = useState<"invoices" | "returns">("invoices");
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [point, setPoint] = useState("");
  const [returns, setReturns] = useState<ReturnOrder[]>([]);
  const [search, setSearch] = useState("");
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [statusFilter, setStatusFilter] = useState("");
  const [anomalies, setAnomalies] = useState<AiOrderAnomaliesResponse | null>(null);
  const [anomaliesOnly, setAnomaliesOnly] = useState(false);

  const [viewInvoice, setViewInvoice] = useState<Invoice | null>(null);
  const [returnSource, setReturnSource] = useState<Invoice | null>(null);
  const [returnQtyMap, setReturnQtyMap] = useState<Record<number, number>>({});
  const [returnCondMap, setReturnCondMap] = useState<Record<number, "SELLABLE" | "QUARANTINED">>({});
  const { user } = useAuth();
  const canRefund = user?.permissions?.includes("refunds");
  const [ticket, setTicket] = useState<ReturnOrder | null>(null);
  const [reference, setReference] = useState("");
  const [note, setNote] = useState("");
  const [method,setMethod]=useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [returnReason, setReturnReason] = useState("");

  const [period, setPeriod] = useState("all");
  const [payment, setPayment] = useState("");
  const [duty,setDuty]=useState("");
  const staffKey=(i:Invoice)=>i.cashier_id ? String(i.cashier_id) : "old-"+i.cashier_name;
  const dutyName=(i:Invoice)=>i.shift_label || "Chưa có dữ liệu ca";
  const [staff, setStaff] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(20);
  const [riskId, setRiskId] = useState<number | null>(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState(false);
  const [retry, setRetry] = useState(0);
  const [query, setQuery] = useState("");
  const [matches, setMatches] = useState<Set<number> | null>(null);
  const [searchFailed, setSearchFailed] = useState(false);
  const version = React.useRef(0);
  const load = async () => {
    const request = ++version.current;
    try {
      const [sales, refunds, mode] = await Promise.all([
        apiRequest<Invoice[]>("/api/invoices"),
        apiRequest<ReturnOrder[]>("/api/returns"),
        apiRequest<{ binding: { stock_location_code: string } | null }>("/api/integration/warehouse")
          .catch((err: unknown) => {
            // Local development may still be serving the previous standalone API.
            if (import.meta.env.DEV && err instanceof Error && err.message === "Not Found")
              return { binding: null };
            throw err;
          }),
      ]);
      if (request !== version.current) return;
      setInvoices(sales);
      setPoint(mode.binding?.stock_location_code || "");
      setReturns(refunds);
      setError(false);
    } catch {
      if (request === version.current) setError(true);
    } finally {
      if (request === version.current) setReady(true);
    }
  };
  const loadRisk = async () => {
    setAnomalies(await apiRequest<AiOrderAnomaliesResponse>("/api/ai/order-anomalies").catch(() => null));
  };
  useEffect(() => {
    void load();
    void loadRisk();
  }, []);
  useLiveSync(load, 15000);
  useLiveSync(loadRisk, 60000);
  const salesTab = tab === "invoices";
  const needPhone = salesTab && /^\+?[\d -]{4,}$/.test(search.trim());
  useEffect(() => {
    if (!needPhone) return;
    const controller = new AbortController();
    const id = setTimeout(async () => {
      try {
        const data = await apiRequest<Invoice[]>(
          "/api/invoices?search=" + encodeURIComponent(search.trim()),
          { signal: controller.signal },
        );
        if (!controller.signal.aborted) {
          setMatches(new Set(data.map((i) => i.id)));
          setQuery(search);
          setSearchFailed(false);
        }
      } catch {
        if (!controller.signal.aborted) {
          setSearchFailed(true);
          setMatches(null);
          setQuery(search);
        }
      }
    }, 300);
    return () => {
      clearTimeout(id);
      controller.abort();
    };
  }, [search, needPhone, retry]);
  const norm = (s: string) =>
    s
      .toLowerCase()
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/đ/g, "d");
  const key = norm(search.trim());
  const day = (d: Date) =>
    [d.getFullYear(), String(d.getMonth() + 1).padStart(2, "0"), String(d.getDate()).padStart(2, "0")].join(
      "-",
    );
  const now = new Date();
  const start = new Date(now);
  if (period === "week") start.setDate(now.getDate() - 6);
  if (period === "month") start.setDate(1);
  const min = period === "custom" ? from : period === "all" ? "" : day(start);
  const max = period === "custom" ? to : period === "all" ? "" : day(now);
  const invalid = !!(min && max && min > max);
  const inPeriod = (s: string) => {
    const d = day(new Date(s));
    return (!min || d >= min) && (!max || d <= max);
  };
  const risk = (id: number) => anomalies?.anomalies_by_invoice_id?.[String(id)];
  const selected = invoices.find((i) => i.id === riskId);
  const sales = invoices.filter((i) => inPeriod(i.created_at));
  const refunds = returns.filter((r) => inPeriod(r.created_at));
  const byInvoice = new Map<number, ReturnOrder[]>();
  for (const r of returns) {
    const list = byInvoice.get(r.invoice_id) ?? [];
    list.push(r);
    byInvoice.set(r.invoice_id, list);
  }
  function remaining(inv: Invoice, it: Invoice["items"][number]) {
    const items = (byInvoice.get(inv.id) ?? []).flatMap((r) => r.items);
    return Math.max(
      0,
      it.quantity - items.reduce((n, r) => n + (r.product_id === it.product_id ? r.quantity : 0), 0),
    );
  }
  const filtered = sales.filter(
    (i) =>
      (!payment || payment === i.payment_method) &&
      (!staff || staff === staffKey(i)) && (!duty || dutyName(i)===duty) &&
      (!statusFilter || i.status === statusFilter) &&
      (!anomaliesOnly || risk(i.id)) &&
      (!key ||
        norm(
          [i.code, i.customer_name, i.cashier_name, dutyName(i), ...i.items.map((it) => it.product_name + " " + it.sku)].join(" "),
        ).includes(key) ||
        (needPhone && search === query && matches?.has(i.id))),
  );
  const filteredReturns = refunds.filter(
    (r) =>
      (!statusFilter || statusFilter === (r.refund_status || "PENDING")) &&
      (!key ||
        norm(
          [
            r.code,
            r.invoice_code,
            r.customer_name,
            r.refund_ref,
            ...r.items.map((it) => it.product_name + " " + it.sku),
          ].join(" "),
        ).includes(key)),
  );
  const total = salesTab ? filtered.length : filteredReturns.length;
  const pages = Math.max(1, Math.ceil(total / size));
  const current = Math.min(page, pages);
  const offset = (current - 1) * size;
  function clearFilters() {
    setStaff(""); setDuty("");
    setSearch("");
    setPayment("");
    setStatusFilter("");
    setAnomaliesOnly(false);
    setPage(1);
  }
  function reset() {
    clearFilters();
    setPeriod("all");
    setFrom("");
    setTo("");
  }
  const alerts = sales.filter((i) => risk(i.id));
  const completed = sales.filter((i) => i.status === "COMPLETED");
  const money = (v: number) => v.toLocaleString("vi-VN") + " ₫";
  const stats = [
    {
      label: "Hóa đơn hoàn thành",
      value: completed.length,
      icon: Receipt,
      color: "bg-teal-50 text-teal-700",
    },
    {
      label: "Giá trị trước trả hàng",
      value: money(completed.reduce((v, i) => v + i.total_amount, 0)),
      icon: Wallet,
      color: "bg-blue-50 text-blue-700",
    },
    {
      label: "Đã hoàn tiền",
      value: money(returns.reduce((v, r) => {
        if (r.status !== "COMPLETED" || r.refund_status !== "REFUNDED") return v;
        const paidAt = r.refund_history?.find(e => e.refund_status === "REFUNDED")?.created_at;
        return inPeriod(paidAt || r.completed_at || r.created_at) ? v + r.refund_amount : v;
      }, 0)),
      icon: Undo2,
      color: "bg-violet-50 text-violet-700",
    },
    {
      label: "Cảnh báo AI",
      value: anomalies ? alerts.length : "—",
      icon: ShieldAlert,
      color: "bg-amber-50 text-amber-700",
    },
  ];
  const field =
    "min-w-0 rounded-lg border border-slate-200 bg-white px-3 h-10 text-sm text-slate-700 focus:outline-teal-600";
  const empty = !ready
    ? "Đang tải dữ liệu…"
    : invalid
      ? "Ngày bắt đầu phải trước hoặc bằng ngày kết thúc."
      : needPhone && query !== search
        ? "Đang tìm kiếm…"
        : error
          ? "Không tải được dữ liệu."
          : anomaliesOnly && !anomalies
            ? "Chưa có dữ liệu phân tích."
            : "Không tìm thấy kết quả phù hợp";

  const openReturnModal = (inv: Invoice) => {
    setEventId(`ret-${inv.id}-${crypto.randomUUID()}`);
    setReturnCount(byInvoice.get(inv.id)?.length ?? 0);
    setReturnSource(inv);
    const init: Record<number, number> = {};
    const condInit: Record<number, "SELLABLE" | "QUARANTINED"> = {};
    inv.items.forEach((it) => {
      if (it.product_id) {
        init[it.product_id] = 0;
        condInit[it.product_id] = "SELLABLE";
      }
    });
    setReturnQtyMap(init);
    setReturnCondMap(condInit);
    setReturnReason("");
  };

  const changeReturnQty = (id: number, value: number, max: number) => {
    setReturnQtyMap(prev => ({ ...prev, [id]: Math.max(0, Math.min(max, Math.trunc(value || 0))) }));
  };

  const items = Object.entries(returnQtyMap)
    .filter(([, qty]) => qty > 0)
    .map(([pid, qty]) => ({
      product_id: Number(pid),
      quantity: qty,
      condition: returnCondMap[Number(pid)] || "SELLABLE",
    }));
  const [saving, setSaving] = useState(false);
  const [returnCount, setReturnCount] = useState(0);
  const stale = !!returnSource && (byInvoice.get(returnSource.id)?.length ?? 0) !== returnCount;
  const [eventId, setEventId] = useState("");
  const [preview, setPreview] = useState<{ key: string; amount?: number; points?: number; error?: string }>();
  const previewKey =
    returnSource && !stale && items.length
      ? JSON.stringify({
          invoice_id: returnSource.id,
          items,
          event_id: eventId,
          expected_return_count: returnCount,
        })
      : "";
  const quote = previewKey && preview?.key === previewKey ? preview : undefined;
  useEffect(() => {
    if (!previewKey) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const result = await apiRequest<{ refund_amount: number; points_change: number }>(
          "/api/returns/preview",
          {
            method: "POST",
            body: previewKey,
            signal: controller.signal,
          },
        );
        if (!controller.signal.aborted)
          setPreview({ key: previewKey, amount: result.refund_amount, points: result.points_change });
      } catch (e) {
        if (!controller.signal.aborted)
          setPreview({
            key: previewKey,
            error: e instanceof Error ? e.message : "Không tính được tiền hoàn",
          });
      }
    }, 220);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [previewKey]);
  const handleCreateReturn = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!returnSource || saving || quote?.amount === undefined) return;
    setSaving(true);
    try {
      await apiRequest(`/api/returns?expected_refund=${quote.amount}`, {
        method: "POST",
        body: JSON.stringify({
          invoice_id: returnSource.id,
          items,
          reason: returnReason || "Khách trả hàng tại quầy",
          event_id: eventId,
          expected_return_count: returnCount,
          refund_status: "PENDING",
        }),
      });
      showToast(point ? "Đã gửi phiếu cho Kho kiểm nhận" : "Đã tạo phiếu trả hàng");
      setReturnSource(null);
      void load();
      void loadRisk();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Lỗi tạo phiếu trả hàng", "error");
      void load();
    } finally {
      setSaving(false);
    }
  };

  const recordRefund = async (nextStatus: "PENDING" | "REFUNDED" | "RECONCILE") => {
    if (!ticket || saving || !canRefund || (nextStatus === "REFUNDED" && !confirmed)) return;
    setSaving(true);
    try {
      await apiRequest("/api/returns/" + ticket.id + "/refund", {
        method: "PUT",
        body: JSON.stringify({
          payout_method: nextStatus==="REFUNDED"?method:undefined,
          refund_status: nextStatus,
          expected_status: ticket.refund_status || "PENDING",
          refund_ref: reference.trim(),
          note: note.trim() || null,
        }),
      });
      showToast(ticket.code + " · " + REFUND_STATUS_LABELS[nextStatus].label);
      void loadRisk();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Kiểm tra lại phiếu trước khi thử lại", "error");
    } finally {
      setTicket(null);
      setSaving(false);
      void load();
    }
  };

  return (
    <div className="space-y-4 invoice-board">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Hóa đơn & Trả hàng</h1>
          {ready && !error && <div className="text-xs font-medium text-teal-700 mt-1">{point ? "Kho liên kết · " + point : "Tồn kho tại POS"}</div>}
          <p className="text-sm text-slate-600 mt-1 flex gap-1.5 items-center">
            <LockKeyhole size={15} className="shrink-0 text-teal-700" />
            Hóa đơn hoàn thành đã khóa. Khi khách trả hàng, chọn ↶ để lập phiếu trả.
          </p>
        </div>
        <div className="flex flex-wrap gap-2 items-center">
          {period === "custom" && (
            <>
              <input
                className={field}
                aria-label="Từ ngày"
                type="date"
                value={from}
                onChange={(e) => {
                  setFrom(e.target.value);
                  setPage(1);
                }}
              />{" "}
              –{" "}
              <input
                className={field}
                aria-label="Đến ngày"
                type="date"
                value={to}
                onChange={(e) => {
                  setTo(e.target.value);
                  setPage(1);
                }}
              />
            </>
          )}
          <label className={field + " flex gap-2 items-center"}>
            <CalendarDays size={16} className="text-teal-700" />
            <select
              aria-label="Thời gian"
              value={period}
              onChange={(e) => {
                setPeriod(e.target.value);
                setPage(1);
              }}
            >
              <option value="all">Tất cả thời gian</option>
              <option value="today">Hôm nay</option>
              <option value="week">7 ngày qua</option>
              <option value="month">Tháng này</option>
              <option value="custom">Tùy chọn</option>
            </select>
          </label>
          <button
            className={field + " hover:bg-teal-50"}
            title="Làm mới"
            aria-label="Làm mới"
            onClick={() => {
              void load();
              void loadRisk();
              setRetry((v) => v + 1);
            }}
          >
            <RefreshCw size={16} />
          </button>
        </div>
      </header>
      {error && (
        <p role="alert" className="text-rose-700">
          Không thể cập nhật dữ liệu. Hãy thử làm mới.
        </p>
      )}
      <div className="sale-stats grid grid-cols-2 xl:grid-cols-4 gap-3">
        {stats.map(({ label, value, color, icon: Icon }) => (
          <div key={label} className="rounded-2xl border border-slate-200 bg-white shadow-xs p-3 sm:p-4">
            <div className="flex items-center gap-2 text-xs sm:text-sm font-medium text-slate-600">
              <span className={"rounded-lg p-2 " + color}>
                <Icon size={17} />
              </span>
              {label}
            </div>
            <div className="font-bold text-lg sm:text-2xl tracking-tight mt-2 tabular-nums wrap-anywhere">
              {ready && !invalid ? value : "—"}
            </div>
          </div>
        ))}
      </div>
      <section className="bg-white border border-slate-200 rounded-2xl overflow-hidden shadow-xs">
        <nav className="flex flex-wrap items-center gap-x-4 px-4 border-b border-slate-200">
          {(["invoices", "returns"] as const).map((t) => (
            <button
              key={t}
              aria-pressed={tab === t}
              className={
                "flex gap-2 items-center py-4 border-b-2 text-sm font-semibold " +
                (tab === t ? "text-teal-700 border-teal-600" : "border-transparent text-slate-500")
              }
              onClick={() => {
                setTab(t);
                clearFilters();
              }}
            >
              {t === "invoices" ? "Hóa đơn" : "Phiếu trả"}
              <span className="rounded-md px-2 text-xs py-0.5 bg-slate-100">
                {t === "invoices" ? sales.length : refunds.length}
              </span>
            </button>
          ))}
          {salesTab && (
            <button
              aria-pressed={anomaliesOnly}
              onClick={() => {
                setAnomaliesOnly(!anomaliesOnly);
                setPage(1);
              }}
              className={
                "my-2 sm:ml-auto inline-flex items-center gap-2 px-3 py-2 rounded-lg text-xs font-semibold " +
                (anomaliesOnly ? "bg-amber-600 text-white" : "bg-amber-50 text-amber-800")
              }
            >
              <ShieldAlert size={15} />
              Chỉ xem cảnh báo {anomalies ? "(" + alerts.length + ")" : ""}
            </button>
          )}
        </nav>
        <div className="invoice-search flex flex-wrap items-center gap-2 p-4" onChange={() => setPage(1)}>
          <label className={field + " flex items-center gap-2 grow basis-64"}>
            <Search size={17} className="text-slate-400" />
            <input
              aria-label="Tìm kiếm"
              className="w-full outline-none"
              type="search"
              placeholder={salesTab ? "Mã HĐ, khách, SĐT, sản phẩm…" : "Mã phiếu, hóa đơn, khách, sản phẩm…"}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </label>
          <button className="sm:hidden inline-flex gap-1 items-center rounded-xl border border-slate-200 px-2 text-teal-800 text-xs font-semibold"
            aria-expanded={filtersOpen} aria-controls="invoice-options" onClick={() => setFiltersOpen(!filtersOpen)}>
            <SlidersHorizontal size={16}/> Lọc {[staff,duty,payment,statusFilter].filter(Boolean).length || ""}
          </button>
          <div id="invoice-options" className={filtersOpen ? "contents" : "hidden sm:contents"}>
          {salesTab && (
            <>
              <select
                className={field + " grow"}
                aria-label="Thu ngân"
                value={staff}
                onChange={(e) => setStaff(e.target.value)}
              >
                <option value="">Thu ngân</option>
                {[...new Map(invoices.map(i=>[staffKey(i),i])).entries()].map(([id,i])=>
                  <option key={id} value={id}>{i.cashier_name}{i.cashier_id?" · #"+id:""}</option>)}
              </select>
              <select aria-label="Ca bán và quỹ" value={duty} className={field+" grow min-w-0 max-w-full"} onChange={e=>setDuty(e.target.value)}>
                <option value="">Tất cả ca và quỹ</option>
                {[...new Set(invoices.map(dutyName))].map(s=><option key={s}>{s}</option>)}
              </select>
              <select
                className={field + " grow"}
                aria-label="Thanh toán"
                value={payment}
                onChange={(e) => setPayment(e.target.value)}
              >
                <option value="">Thanh toán</option>
                {Object.entries(PAYMENT_LABELS).map(([k, v]) => (
                  <option value={k} key={k}>
                    {v}
                  </option>
                ))}
              </select>
            </>
          )}
          <select
            className={field + " grow"}
            aria-label="Trạng thái"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="">Trạng thái</option>
            {salesTab ? (
              <>
                <option value="COMPLETED">Hoàn thành</option>
                <option value="CANCELLED">Đã hủy</option>
              </>
            ) : (
              Object.entries(REFUND_STATUS_LABELS).map(([k, v]) => (
                <option value={k} key={k}>
                  {v.label}
                </option>
              ))
            )}
          </select>
          <button onClick={reset} className="text-sm font-medium text-teal-700 px-2 py-2 hover:underline">
            Đặt lại
          </button>
          </div>
        </div>
        {needPhone && searchFailed && (
          <p className="text-rose-700 text-xs px-4 pb-2">Chưa tìm được theo số điện thoại.</p>
        )}
        {salesTab && ready && (
          <p className="text-xs text-slate-500 px-4 pb-3">
            {anomalies
              ? "AI đã kiểm tra " +
                anomalies.summary.total_checked +
                " hóa đơn gần nhất của cửa hàng. Chọn nhãn cảnh báo để xem lý do."
              : "Chưa có dữ liệu phân tích AI."}
          </p>
        )}
        {total === 0 ? (
          <div role="status" className="py-14 text-sm text-slate-500 text-center border-t border-slate-100">
            <Receipt className="mx-auto mb-3 text-slate-400" size={32} />
            {empty}
          </div>
        ) : salesTab ? (
          <div className="overflow-x-auto invoice-grid">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-xs text-slate-500">
                  <th className="text-left px-4 py-3 font-semibold">Mã HĐ / Thời gian</th>
                  <th className="text-left px-4 py-3 font-semibold">Khách hàng</th>
                  <th className="text-left px-4 py-3 font-semibold">Thu ngân / Ca bán</th>
                  <th className="text-left px-4 py-3 font-semibold">Thanh toán</th>
                  <th className="text-right px-4 py-3 font-semibold">Tổng tiền</th>
                  <th className="text-center px-4 py-3 font-semibold">Trạng thái &amp; AI</th>
                  <th className="text-right px-4 py-3 font-semibold">Thao tác</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.slice(offset, offset + size).map((inv) => {
                  const anom = anomalies?.anomalies_by_invoice_id?.[String(inv.id)];
                  return (
                    <tr
                      key={inv.id}
                      className={
                        anom?.risk_level === "HIGH"
                          ? "bg-rose-50/40 hover:bg-rose-50/70"
                          : anom
                            ? "bg-amber-50/30 hover:bg-amber-50/60"
                            : "hover:bg-slate-50"
                      }
                    >
                      <td className="px-4 py-3">
                        <button
                          className="font-semibold text-teal-700 hover:underline"
                          onClick={() => setViewInvoice(inv)}
                        >
                          {inv.code}
                        </button>
                        <div className="text-xs text-slate-400">{formatDateTime(inv.created_at)}</div>
                      </td>
                      <td className="px-4 py-3 text-slate-800">{inv.customer_name}</td>
                      <td className="px-4 py-3 text-slate-600 text-xs"><strong>{inv.cashier_name}{inv.cashier_id?" · #"+inv.cashier_id:""}</strong><div className="mt-1 text-teal-700">{dutyName(inv)}</div></td>
                      <td className="px-4 py-3 text-xs text-slate-600">
                        {PAYMENT_LABELS[inv.payment_method] || inv.payment_method}
                      </td>
                      <td className="px-4 py-3 text-right font-bold tabular-nums text-slate-900">
                        {formatVND(inv.total_amount)}
                      </td>
                      <td className="px-4 py-3 text-center">
                        <div className="flex flex-col items-center gap-1">
                          <span
                            className={`inline-flex px-2.5 py-0.5 rounded-full text-xs font-semibold ${
                              inv.status === "COMPLETED"
                                ? "bg-emerald-50 text-emerald-700"
                                : "bg-rose-50 text-rose-700"
                            }`}
                          >
                            {inv.status === "COMPLETED" ? (
                              <>
                                <LockKeyhole size={12} className="mr-1 self-center" />
                                Hoàn thành
                              </>
                            ) : (
                              "Đã hủy"
                            )}
                          </span>
                          {byInvoice.has(inv.id) && (
                            <span className="text-xs text-indigo-700">
                              {inv.items.some((it) => remaining(inv, it) > 0)
                                ? "Đã trả một phần"
                                : "Đã trả toàn bộ"}
                            </span>
                          )}
                          {anom && (
                            <button
                              onClick={() => setRiskId(inv.id)}
                              title={anom.reasons.join("\n")}
                              className={`inline-flex items-center gap-1 whitespace-nowrap px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                                anom.risk_level === "HIGH"
                                  ? "bg-rose-100 text-rose-800 border-rose-200"
                                  : "bg-amber-100 text-amber-800 border-amber-200"
                              }`}
                            >
                              <ShieldAlert className="w-3 h-3" />
                              {anom.risk_level === "HIGH" ? "AI: Rủi ro cao" : "AI: Cần kiểm tra"}
                            </button>
                          )}
                        </div>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-1">
                          <button
                            onClick={() => setViewInvoice(inv)}
                            className="p-1.5 rounded-lg text-slate-500 hover:text-teal-700 hover:bg-teal-50"
                            title="Xem & In hóa đơn"
                          >
                            <Printer className="w-4 h-4" /><span className="sm:hidden">Xem & in</span>
                          </button>
                          {inv.status === "COMPLETED" &&
                            inv.items.some((it) => it.product_id && remaining(inv, it) > 0) && (
                              <button
                                onClick={() => openReturnModal(inv)}
                                className="p-1.5 rounded-lg text-slate-500 hover:text-indigo-700 hover:bg-indigo-50"
                                title="Tạo phiếu trả hàng"
                              >
                                <RotateCcw className="w-4 h-4" /><span className="sm:hidden">Trả hàng</span>
                              </button>
                            )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="overflow-x-auto invoice-grid return-grid">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-xs text-slate-500">
                  <th className="text-left px-4 py-3 font-semibold">Mã phiếu trả</th>
                  <th className="text-left px-4 py-3 font-semibold">Hóa đơn gốc</th>
                  <th className="text-left px-4 py-3 font-semibold">Khách hàng</th>
                  <th className="text-left px-4 py-3 font-semibold">Sản phẩm trả &amp; Tình trạng</th>
                  <th className="text-left px-4 py-3 font-semibold">Hoàn tiền</th>
                  <th className="text-left px-4 py-3 font-semibold">Lý do</th>
                  <th className="text-right px-4 py-3 font-semibold">Tiền hoàn khách</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredReturns.slice(offset, offset + size).map((r) => {
                  const rs = r.refund_status || "PENDING";
                  const meta = REFUND_STATUS_LABELS[rs] || REFUND_STATUS_LABELS.PENDING;
                  return (
                    <tr key={r.id} className="hover:bg-slate-50">
                      <td className="px-4 py-3">
                        <div className="font-semibold text-slate-900">{r.code}</div>
                        <div className="text-xs text-slate-400">{formatDateTime(r.created_at)}</div>
                      </td>
                      <td className="px-4 py-3 font-medium text-teal-700">{r.invoice_code}</td>
                      <td className="px-4 py-3 text-slate-700">{r.customer_name}</td>
                      <td className="px-4 py-3 text-xs text-slate-600 space-y-1">
                        {r.items.map((it) => (
                          <div key={it.id} className="flex items-center gap-1.5">
                            <span>
                              {it.product_name} (×{it.quantity})
                            </span>
                            <span
                              className={`px-1.5 py-0.5 rounded text-[10px] font-semibold border ${
                                it.condition === "PENDING" ? "bg-amber-50 text-amber-800 border-amber-200" : it.condition === "QUARANTINED"
                                  ? "bg-rose-50 text-rose-700 border-rose-200"
                                  : "bg-emerald-50 text-emerald-700 border-emerald-200"
                              }`}
                            >
                              {it.condition === "PENDING" ? "Chờ kiểm nhận" : it.condition === "MIXED" ? "Một phần cách ly" : it.condition === "QUARANTINED" ? "Cách ly" : "Nhập lại tồn"}
                            </span>
                          </div>
                        ))}
                      </td>
                      <td className="px-4 py-3">
                        {r.status === "PENDING_RECEIPT" ? (
                          <button type="button" className="rounded-lg bg-amber-50 px-3 py-2 font-semibold text-amber-900 hover:bg-amber-100"
                            onClick={async () => {
                              try {
                                await apiRequest("/api/returns/" + r.id + "/reconcile", {method:"POST"});
                                showToast("Kho đã nhận đủ. Có thể ghi nhận hoàn tiền.");
                                void load();
                                void loadRisk();
                              } catch (e) {
                                showToast(e instanceof Error ? e.message : "Chưa nhận được kết quả Kho", "error");
                              }
                            }}>Kiểm tra với Kho</button>
                        ) : <button type="button" className="text-left" onClick={() => {
                          setTicket(r);
                          setConfirmed(false);setMethod("");
                          setReference(r.refund_ref || "");
                          setNote("");
                        }}>
                          <span className={"inline-block px-2 py-1 rounded-lg border text-xs font-semibold " + meta.color}>{meta.label}</span>
                          <span className="block text-xs text-teal-700 mt-1 underline">
                            {canRefund && rs !== "REFUNDED" ? "Xử lý hoàn tiền" : "Xem lịch sử"}
                          </span>
                        </button>}
                        {r.refund_ref && (
                          <div className="text-[11px] text-slate-400 mt-0.5">Mã CT: {r.refund_ref}</div>
                        )}
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-500">{r.reason || "—"}</td>
                      <td className="px-4 py-3 text-right font-bold text-rose-700 tabular-nums">
                        {formatVND(r.refund_amount)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        <footer className="flex items-center flex-wrap justify-between p-4 gap-3 border-t border-slate-200 text-sm text-slate-600">
          <span>
            {total ? offset + 1 : 0}–{Math.min(offset + size, total)} / {total} kết quả
          </span>
          <div className="flex gap-2 items-center">
            <select
              aria-label="Số dòng"
              className={field}
              value={size}
              onChange={(e) => {
                setSize(Number(e.target.value));
                setPage(1);
              }}
            >
              {[10, 20, 50].map((n) => (
                <option key={n} value={n}>
                  {n} dòng
                </option>
              ))}
            </select>
            <button
              className={field + " disabled:opacity-40"}
              aria-label="Trang trước"
              disabled={current <= 1}
              onClick={() => setPage(current - 1)}
            >
              <ChevronLeft size={16} />
            </button>
            {current} / {pages}
            <button
              className={field + " disabled:opacity-40"}
              aria-label="Trang sau"
              disabled={current >= pages}
              onClick={() => setPage(current + 1)}
            >
              <ChevronRight size={16} />
            </button>
          </div>
        </footer>
      </section>
      <Modal
        open={!!selected}
        title={"Cảnh báo · " + selected?.code}
        onClose={() => setRiskId(null)}
        size="sm"
      >
        {selected && (
          <div className="space-y-4">
            <div className="flex justify-between text-sm">
              <span>{selected.customer_name}</span>
              <strong>{formatVND(selected.total_amount)}</strong>
            </div>
            <ul className="space-y-2">
              {risk(selected.id)?.reasons.map((reason) => (
                <li className="bg-amber-50 rounded-lg p-3 text-sm text-amber-900" key={reason}>
                  {reason}
                </li>
              )) ?? <li>Cảnh báo đã thay đổi. Vui lòng tải lại.</li>}
            </ul>
            <p className="text-sm text-slate-500">
              Kiểm tra chứng từ thanh toán và các phiếu trả liên quan trước khi kết luận.
            </p>
            <button
              className="rounded-lg bg-teal-700 text-white p-3 text-sm"
              onClick={() => {
                setViewInvoice(selected);
                setRiskId(null);
              }}
            >
              Xem hóa đơn
            </button>
          </div>
        )}
      </Modal>
      <ReceiptModal invoice={viewInvoice} onClose={() => setViewInvoice(null)} />

      <Modal open={!!ticket} title={"Hoàn tiền · " + ticket?.code} size="sm"
        onClose={() => { if (!saving) setTicket(null); }}>
        {ticket && <div className="space-y-4 text-sm">
          <div className="rounded-xl bg-teal-50 p-4 text-teal-900">
            <div>{ticket.invoice_code} · {ticket.customer_name}</div>
            <strong className="block text-2xl my-1">{formatVND(ticket.refund_amount)}</strong>
            {REFUND_STATUS_LABELS[ticket.refund_status || "PENDING"].label}
            {ticket.refund_ref && <p>Chứng từ {ticket.refund_ref}</p>}
          </div>
          {ticket.refund_status === "REFUNDED" ? <p>Đã ghi nhận hoàn tiền. Phiếu đã khóa.</p>
            : !canRefund ? <p>Bạn chỉ có quyền xem thông tin hoàn tiền.</p> :
            <div className="space-y-3">
              <label className="block">Mã chứng từ (tùy chọn)
                <input className={field + " block w-full mt-1"} maxLength={80} value={reference} onChange={e => setReference(e.target.value)} />
              </label>
              <label className="block">Ghi chú (tùy chọn)
                <textarea className={field + " block w-full mt-1"} maxLength={500} value={note} onChange={e => setNote(e.target.value)} />
              </label>
              <p className="bg-amber-50 rounded-lg p-3 text-amber-900">Ứng dụng chỉ ghi nhận kết quả, không chuyển tiền. Sau khi xác nhận, phiếu sẽ bị khóa.</p>
              <select className={field} aria-label="Phương thức hoàn tiền" value={method} onChange={e=>{setMethod(e.target.value);setConfirmed(false)}}>
                <option value="">Chọn phương thức hoàn tiền</option><option value="CASH">Tiền mặt</option><option value="TRANSFER">Chuyển khoản</option><option value="CARD">Thẻ</option>
              </select>
              <label className="flex gap-2 items-center"><input type="checkbox" disabled={!method} checked={confirmed} onChange={e => setConfirmed(e.target.checked)} />
                Tôi đã hoàn {formatVND(ticket.refund_amount)} cho khách
              </label>
              <div className="flex flex-wrap gap-2">
                <button disabled={saving || confirmed} className={field + " disabled:opacity-50"}
                  onClick={() => recordRefund(ticket.refund_status === "RECONCILE" ? "PENDING" : "RECONCILE")}>
                  {ticket.refund_status === "RECONCILE" ? "Đưa về chờ xử lý" : "Cần đối soát"}
                </button>
                <button disabled={saving || !confirmed} className="rounded-lg bg-teal-700 text-white font-semibold px-3 py-2 disabled:opacity-40"
                  onClick={() => recordRefund("REFUNDED")}>Xác nhận đã hoàn</button>
              </div>
            </div>}
          <h3 className="font-semibold">Lịch sử hoàn tiền</h3>
          {!ticket.refund_history?.length && <p>Chưa có nhật ký thay đổi.</p>}
          {ticket.refund_history?.map((event, i) => <div key={i} className="border-t pt-2 break-words">
            <strong>{REFUND_STATUS_LABELS[event.previous_status]?.label} → {REFUND_STATUS_LABELS[event.refund_status]?.label}</strong>
            <p>{event.actor_name} · {formatDateTime(event.created_at)}</p>
            <p>{formatVND(event.amount)} {event.refund_ref && " · " + event.refund_ref}</p>
            {event.note && <p>{event.note}</p>}
          </div>)}
        </div>}
      </Modal>

      {/* Return Modal */}
      <Modal
        open={!!returnSource}
        onClose={() => !saving && setReturnSource(null)}
        title={`Tạo phiếu trả hàng từ ${returnSource?.code || ""}`}
        size="md"
      >
        {returnSource && (
          <form onSubmit={handleCreateReturn} className="space-y-4">
            {stale && (
              <p role="alert" className="text-amber-900 bg-amber-50 rounded-lg p-3 text-sm">
                Hóa đơn đã có phiếu trả mới. Hãy đóng cửa sổ này và kiểm tra phiếu vừa ghi nhận trước khi tiếp
                tục.
              </p>
            )}
            <div className="space-y-2">
              {returnSource.items.map((it) => (
                <div
                  key={it.id}
                  className="flex flex-wrap items-center justify-between gap-3 p-3 rounded-xl border border-slate-200 bg-slate-50"
                >
                  <div>
                    <p className="text-sm font-semibold text-slate-900">{it.product_name}</p>
                    <p className="text-xs text-slate-500 tabular-nums">
                      Đã mua: {it.quantity} · Đã trả: {it.quantity - remaining(returnSource, it)} · Còn được
                      trả: {remaining(returnSource, it)} · Đơn giá: {formatVND(it.unit_price)}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    {!point && <select
                      value={it.product_id ? (returnCondMap[it.product_id] ?? "SELLABLE") : "SELLABLE"}
                      onChange={(e) =>
                        it.product_id &&
                        setReturnCondMap({
                          ...returnCondMap,
                          [it.product_id]: e.target.value as "SELLABLE" | "QUARANTINED",
                        })
                      }
                      className="px-2 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-medium"
                    >
                      <option value="SELLABLE">Đạt → Nhập lại tồn</option>
                      <option value="QUARANTINED">Hư hỏng → Cách ly</option>
                    </select>}
                    <span className="text-xs text-slate-500">SL trả</span>
                    {it.product_id && (
                      <div className="flex items-center gap-1">
                        <button type="button" aria-label={"Giảm trả " + it.product_name}
                          className="size-11 rounded-lg border border-slate-300 bg-white disabled:opacity-40 sm:hidden"
                          disabled={stale || saving || !returnQtyMap[it.product_id]}
                          onClick={() => changeReturnQty(it.product_id!, returnQtyMap[it.product_id!] - 1, remaining(returnSource,it))}>−</button>
                        <input type="number" inputMode="numeric" aria-label={"Số lượng trả " + it.product_name}
                          min={0} max={remaining(returnSource,it)} disabled={stale || saving || !remaining(returnSource,it)}
                          value={returnQtyMap[it.product_id] ?? 0} onFocus={e => e.target.select()}
                          onChange={e => changeReturnQty(it.product_id!, Number(e.target.value), remaining(returnSource,it))}
                          className="w-16 px-1 py-2 rounded-lg border border-slate-300 bg-white text-center text-sm font-bold tabular-nums"/>
                        <button type="button" aria-label={"Tăng trả " + it.product_name}
                          className="size-11 rounded-lg bg-teal-700 text-white disabled:opacity-40 sm:hidden"
                          disabled={stale || saving || returnQtyMap[it.product_id] >= remaining(returnSource,it)}
                          onClick={() => changeReturnQty(it.product_id!, returnQtyMap[it.product_id!] + 1, remaining(returnSource,it))}>+</button>
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>

            <div aria-live="polite" className="rounded-xl bg-teal-50 p-4 text-sm text-teal-900">
              <div className="flex items-center justify-between gap-2">
                <strong>Tiền hoàn dự kiến</strong>
                <strong className="text-lg">
                  {quote?.amount !== undefined
                    ? formatVND(quote.amount)
                    : previewKey && !quote
                      ? "Đang tính…"
                      : "—"}
                </strong>
              </div>
              {returnSource.customer_id && quote?.points !== undefined && (
                <p className="mt-1">
                  Thay đổi điểm khi lập phiếu: {quote.points > 0 ? "+" : ""}
                  {quote.points}
                </p>
              )}
              {stale ? null : quote?.error ? (
                <p className="mt-1 text-rose-700">{quote.error}</p>
              ) : (
                <p className="mt-1 text-xs">
                  {!previewKey
                    ? "Nhập số lượng trả để xem số tiền."
                    : "Đã tính giảm giá từng sản phẩm, phần giảm toàn hóa đơn và các lần trả trước."}
                </p>
              )}
            </div>
            <p className="rounded-lg p-3 bg-amber-50 text-sm text-amber-900">
              {point && "Chờ Kho kiểm nhận đủ hàng. "}Phiếu mới chưa hoàn tiền. Người có quyền xác nhận tại danh sách trả hàng.
            </p>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Lý do trả hàng</label>
              <input
                value={returnReason}
                onChange={(e) => setReturnReason(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
                placeholder="VD: Khách đổi sản phẩm khác / lỗi bao bì"
              />
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => !saving && setReturnSource(null)}
                className="px-4 py-2 rounded-xl border border-slate-200 text-sm"
              >
                Hủy
              </button>
              <button
                type="submit"
                disabled={saving || quote?.amount === undefined}
                className="disabled:opacity-50 px-4 py-2 rounded-xl bg-teal-700 text-white text-sm font-semibold"
              >
                Xác nhận trả hàng
              </button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}

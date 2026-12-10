import React, { useEffect, useState } from "react";
import { Search, Printer, RotateCcw, Ban, Receipt, Undo2, ShieldAlert } from "lucide-react";
import { apiRequest } from "../api/client";
import type { AiOrderAnomaliesResponse, Invoice, ReturnOrder } from "../types";
import { formatDateTime, formatVND, PAYMENT_LABELS, REFUND_STATUS_LABELS } from "../utils/format";
import { useLiveSync } from "../utils/useLiveSync";
import { ReceiptModal } from "../components/ReceiptModal";
import { Modal } from "../components/Modal";
import { useToast } from "../components/Toast";
import { useAuth } from "../context/AuthContext";

export function InvoicesPage() {
  const { user } = useAuth();
  const { showToast } = useToast();
  const canCancel = user && ["ADMIN", "MANAGER"].includes(user.role);

  const [tab, setTab] = useState<"invoices" | "returns">("invoices");
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [returns, setReturns] = useState<ReturnOrder[]>([]);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [anomalies, setAnomalies] = useState<AiOrderAnomaliesResponse | null>(null);
  const [anomaliesOnly, setAnomaliesOnly] = useState(false);

  const [viewInvoice, setViewInvoice] = useState<Invoice | null>(null);
  const [returnSource, setReturnSource] = useState<Invoice | null>(null);
  const [returnQtyMap, setReturnQtyMap] = useState<Record<number, number>>({});
  const [returnCondMap, setReturnCondMap] = useState<Record<number, "SELLABLE" | "QUARANTINED">>({});
  const [returnRefundStatus, setReturnRefundStatus] = useState<"PENDING" | "REFUNDED" | "RECONCILE">("PENDING");
  const [returnRefundRef, setReturnRefundRef] = useState("");
  const [returnReason, setReturnReason] = useState("");

  const load = async () => {
    const params = new URLSearchParams();
    if (search.trim()) params.set("search", search.trim());
    if (statusFilter) params.set("status", statusFilter);
    const [invs, rets, anom] = await Promise.all([
      apiRequest<Invoice[]>(`/api/invoices?${params.toString()}`),
      apiRequest<ReturnOrder[]>("/api/returns"),
      apiRequest<AiOrderAnomaliesResponse>("/api/ai/order-anomalies").catch(() => null),
    ]);
    setInvoices(invs);
    setReturns(rets);
    setAnomalies(anom);
  };

  useEffect(() => {
    load();
  }, [search, statusFilter]);

  useLiveSync(load, 8000);

  const handleCancel = async (inv: Invoice) => {
    if (!confirm(`Hủy hóa đơn ${inv.code}? Tồn kho sẽ được hoàn lại tự động.`)) return;
    try {
      await apiRequest(`/api/invoices/${inv.id}/cancel`, { method: "POST" });
      showToast(`Đã hủy hóa đơn ${inv.code} và hoàn tồn kho`);
      load();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Không thể hủy hóa đơn", "error");
    }
  };

  const openReturnModal = (inv: Invoice) => {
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
    setReturnRefundStatus("PENDING");
    setReturnRefundRef("");
    setReturnReason("");
  };

  const handleCreateReturn = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!returnSource) return;
    const items = Object.entries(returnQtyMap)
      .filter(([, qty]) => qty > 0)
      .map(([pid, qty]) => ({
        product_id: Number(pid),
        quantity: qty,
        condition: returnCondMap[Number(pid)] || "SELLABLE",
      }));
    if (items.length === 0) {
      showToast("Vui lòng nhập số lượng cần trả ít nhất 1 sản phẩm", "error");
      return;
    }
    try {
      await apiRequest("/api/returns", {
        method: "POST",
        body: JSON.stringify({
          invoice_id: returnSource.id,
          items,
          reason: returnReason || "Khách trả hàng tại quầy",
          event_id: `ret-${returnSource.id}-${Date.now()}`,
          refund_status: returnRefundStatus,
          refund_ref: returnRefundRef.trim() || null,
        }),
      });
      showToast("Đã tạo hồ sơ trả hàng theo chuẩn v0.74 (hàng đạt nhập lại tồn, hàng cách ly tách riêng)");
      setReturnSource(null);
      load();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Lỗi tạo phiếu trả hàng", "error");
    }
  };

  const handleUpdateRefundStatus = async (
    ret: ReturnOrder,
    nextStatus: "PENDING" | "REFUNDED" | "RECONCILE"
  ) => {
    try {
      await apiRequest(`/api/returns/${ret.id}/refund`, {
        method: "PUT",
        body: JSON.stringify({ refund_status: nextStatus, refund_ref: ret.refund_ref || null }),
      });
      showToast(`Đã cập nhật trạng thái hoàn tiền cho ${ret.code}`);
      load();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Lỗi cập nhật hoàn tiền", "error");
    }
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold text-slate-900">Hóa đơn & Trả hàng</h1>
        <p className="text-sm text-slate-500">
          Tra cứu lịch sử giao dịch bán hàng, in lại hóa đơn, hủy đơn hoặc xử lý trả hàng hoàn tiền
        </p>
      </div>

      <div className="flex items-center gap-2 border-b border-slate-200">
        <button
          onClick={() => setTab("invoices")}
          className={`inline-flex items-center gap-2 px-4 py-2.5 text-sm font-semibold border-b-2 transition ${
            tab === "invoices" ? "border-teal-700 text-teal-800" : "border-transparent text-slate-500"
          }`}
        >
          <Receipt className="w-4 h-4" />
          Hóa đơn bán hàng ({invoices.length})
        </button>
        <button
          onClick={() => setTab("returns")}
          className={`inline-flex items-center gap-2 px-4 py-2.5 text-sm font-semibold border-b-2 transition ${
            tab === "returns" ? "border-teal-700 text-teal-800" : "border-transparent text-slate-500"
          }`}
        >
          <Undo2 className="w-4 h-4" />
          Phiếu trả hàng ({returns.length})
        </button>
      </div>

      {tab === "invoices" && (
        <>
          {anomalies && (
            <div className="bg-white rounded-2xl border border-slate-200 p-3.5 shadow-xs flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-start gap-2.5">
                <div className="w-8 h-8 rounded-xl bg-amber-50 text-amber-700 flex items-center justify-center shrink-0 mt-0.5">
                  <ShieldAlert className="w-4 h-4" />
                </div>
                <div>
                  <div className="flex flex-wrap items-center gap-2 text-xs font-bold text-slate-900">
                    <span>Giám sát hóa đơn bất thường</span>
                  </div>
                  <p className="text-xs text-slate-500 mt-0.5 tabular-nums">
                    Đã kiểm tra <strong>{anomalies.summary.total_checked}</strong> hóa đơn ·{" "}
                    <strong className="text-rose-700">{anomalies.summary.high_risk_count} rủi ro cao</strong>,{" "}
                    <strong className="text-amber-700">{anomalies.summary.medium_risk_count} cần kiểm tra</strong>
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setAnomaliesOnly((v) => !v)}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold border transition ${
                  anomaliesOnly
                    ? "bg-rose-600 text-white border-rose-600 shadow-xs"
                    : "bg-amber-50/80 text-amber-900 border-amber-200 hover:bg-amber-100"
                }`}
              >
                <ShieldAlert className="w-3.5 h-3.5" />
                {anomaliesOnly
                  ? `Đang lọc đơn bất thường (${anomalies.summary.flagged_count})`
                  : `Chỉ xem đơn bất thường (${anomalies.summary.flagged_count})`}
              </button>
            </div>
          )}

          <div className="bg-white rounded-2xl border border-slate-200 p-4 flex flex-wrap gap-3">
            <div className="relative flex-1 min-w-[220px]">
              <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Tìm mã hóa đơn, tên hoặc SĐT khách hàng..."
                className="w-full pl-10 pr-4 py-2 rounded-xl border border-slate-200 text-sm"
              />
            </div>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white"
            >
              <option value="">Tất cả trạng thái</option>
              <option value="COMPLETED">Hoàn thành</option>
              <option value="CANCELLED">Đã hủy</option>
            </select>
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-200 text-xs text-slate-500">
                    <th className="text-left px-4 py-3 font-semibold">Mã HĐ / Thời gian</th>
                    <th className="text-left px-4 py-3 font-semibold">Khách hàng</th>
                    <th className="text-left px-4 py-3 font-semibold">Thu ngân</th>
                    <th className="text-left px-4 py-3 font-semibold">Thanh toán</th>
                    <th className="text-right px-4 py-3 font-semibold">Tổng tiền</th>
                    <th className="text-center px-4 py-3 font-semibold">Trạng thái &amp; AI</th>
                    <th className="text-right px-4 py-3 font-semibold">Thao tác</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {invoices
                    .filter((inv) => {
                      if (!anomaliesOnly) return true;
                      return Boolean(anomalies?.anomalies_by_invoice_id?.[String(inv.id)]);
                    })
                    .map((inv) => {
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
                            <div className="font-semibold text-slate-900">{inv.code}</div>
                            <div className="text-xs text-slate-400">{formatDateTime(inv.created_at)}</div>
                            {anom && (
                              <div className="mt-1 text-[11px] text-rose-700 font-medium max-w-[280px]">
                                • {anom.reasons.join(" · ")}
                              </div>
                            )}
                          </td>
                          <td className="px-4 py-3 text-slate-800">{inv.customer_name}</td>
                          <td className="px-4 py-3 text-slate-600 text-xs">{inv.cashier_name}</td>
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
                                {inv.status === "COMPLETED" ? "Hoàn thành" : "Đã hủy"}
                              </span>
                              {anom && (
                                <span
                                  title={anom.reasons.join("\n")}
                                  className={`inline-flex items-center gap-1 whitespace-nowrap px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                                    anom.risk_level === "HIGH"
                                      ? "bg-rose-100 text-rose-800 border-rose-200"
                                      : "bg-amber-100 text-amber-800 border-amber-200"
                                  }`}
                                >
                                  <ShieldAlert className="w-3 h-3" />
                                  {anom.risk_level === "HIGH" ? "AI: Rủi ro cao" : "AI: Cần kiểm tra"}
                                </span>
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
                                <Printer className="w-4 h-4" />
                              </button>
                              {inv.status === "COMPLETED" && (
                                <button
                                  onClick={() => openReturnModal(inv)}
                                  className="p-1.5 rounded-lg text-slate-500 hover:text-indigo-700 hover:bg-indigo-50"
                                  title="Tạo phiếu trả hàng"
                                >
                                  <RotateCcw className="w-4 h-4" />
                                </button>
                              )}
                              {inv.status === "COMPLETED" && canCancel && (
                                <button
                                  onClick={() => handleCancel(inv)}
                                  className="p-1.5 rounded-lg text-slate-500 hover:text-rose-700 hover:bg-rose-50"
                                  title="Hủy hóa đơn"
                                >
                                  <Ban className="w-4 h-4" />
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
          </div>
        </>
      )}

      {tab === "returns" && (
        <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
          <div className="overflow-x-auto">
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
                {returns.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-10 text-center text-sm text-slate-400">
                      Chưa có phiếu trả hàng nào được ghi nhận.
                    </td>
                  </tr>
                ) : (
                  returns.map((r) => {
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
                          <span>{it.product_name} (×{it.quantity})</span>
                          <span
                            className={`px-1.5 py-0.5 rounded text-[10px] font-semibold border ${
                              it.condition === "QUARANTINED"
                                ? "bg-rose-50 text-rose-700 border-rose-200"
                                : "bg-emerald-50 text-emerald-700 border-emerald-200"
                            }`}
                          >
                            {it.condition === "QUARANTINED" ? "Cách ly" : "Nhập lại tồn"}
                          </span>
                        </div>
                      ))}
                    </td>
                    <td className="px-4 py-3">
                      <select
                        value={rs}
                        onChange={(e) =>
                          void handleUpdateRefundStatus(
                            r,
                            e.target.value as "PENDING" | "REFUNDED" | "RECONCILE"
                          )
                        }
                        className={`px-2 py-1 rounded-lg border text-xs font-semibold ${meta.color}`}
                      >
                        <option value="PENDING">Chưa xử lý</option>
                        <option value="REFUNDED">Đã hoàn tiền</option>
                        <option value="RECONCILE">Cần đối soát</option>
                      </select>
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
                })
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <ReceiptModal invoice={viewInvoice} onClose={() => setViewInvoice(null)} />

      {/* Return Modal */}
      <Modal
        open={!!returnSource}
        onClose={() => setReturnSource(null)}
        title={`Tạo phiếu trả hàng từ ${returnSource?.code || ""}`}
        size="md"
      >
        {returnSource && (
          <form onSubmit={handleCreateReturn} className="space-y-4">
            <div className="space-y-2">
              {returnSource.items.map((it) => (
                <div
                  key={it.id}
                  className="flex items-center justify-between gap-3 p-3 rounded-xl border border-slate-200 bg-slate-50"
                >
                  <div>
                    <p className="text-sm font-semibold text-slate-900">{it.product_name}</p>
                    <p className="text-xs text-slate-500 tabular-nums">
                      Đã mua: {it.quantity} · Đơn giá: {formatVND(it.unit_price)}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <select
                      value={it.product_id ? returnCondMap[it.product_id] ?? "SELLABLE" : "SELLABLE"}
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
                    </select>
                    <span className="text-xs text-slate-500">SL trả:</span>
                    <input
                      type="number"
                      min={0}
                      max={it.quantity}
                      value={it.product_id ? returnQtyMap[it.product_id] ?? 0 : 0}
                      onChange={(e) =>
                        it.product_id &&
                        setReturnQtyMap({
                          ...returnQtyMap,
                          [it.product_id]: Math.min(it.quantity, Math.max(0, Number(e.target.value) || 0)),
                        })
                      }
                      className="w-20 px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-right text-sm font-bold tabular-nums"
                    />
                  </div>
                </div>
              ))}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Trạng thái hoàn tiền</label>
                <select
                  value={returnRefundStatus}
                  onChange={(e) =>
                    setReturnRefundStatus(e.target.value as "PENDING" | "REFUNDED" | "RECONCILE")
                  }
                  className="w-full px-3 py-2 rounded-xl border border-slate-300 bg-white text-sm"
                >
                  <option value="PENDING">Chưa xử lý</option>
                  <option value="REFUNDED">Đã hoàn tiền cho khách</option>
                  <option value="RECONCILE">Cần đối soát</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Mã chứng từ hoàn (tùy chọn)</label>
                <input
                  value={returnRefundRef}
                  onChange={(e) => setReturnRefundRef(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
                  placeholder="VD: CK-HOAN-001"
                />
              </div>
            </div>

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
                onClick={() => setReturnSource(null)}
                className="px-4 py-2 rounded-xl border border-slate-200 text-sm"
              >
                Hủy
              </button>
              <button
                type="submit"
                className="px-4 py-2 rounded-xl bg-teal-700 text-white text-sm font-semibold"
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

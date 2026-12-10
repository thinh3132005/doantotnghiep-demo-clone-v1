import React, { useEffect, useState } from "react";
import { Plus, Search, Users, Truck, Wallet, Pencil } from "lucide-react";
import { apiRequest } from "../api/client";
import type {
  AiCustomerSegmentsResponse,
  Customer,
  CustomerSegmentKey,
  Supplier,
} from "../types";
import { formatVND, isStaffUser } from "../utils/format";
import { useLiveSync } from "../utils/useLiveSync";
import { Modal } from "../components/Modal";
import { useToast } from "../components/Toast";
import { useAuth } from "../context/AuthContext";

export function PartnersPage() {
  const { user } = useAuth();
  const { showToast } = useToast();
  const staffMode = isStaffUser(user);
  const canManageSupplier = !staffMode && Boolean(user && ["ADMIN", "MANAGER"].includes(user.role));
  const canPaySupplier = !staffMode && Boolean(user && ["ADMIN", "MANAGER"].includes(user.role));

  const [tab, setTab] = useState<"customers" | "suppliers">("customers");
  const [search, setSearch] = useState("");
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [aiSegments, setAiSegments] = useState<AiCustomerSegmentsResponse | null>(null);
  const [segFilter, setSegFilter] = useState<CustomerSegmentKey | "ALL">("ALL");

  // Customer modal
  const [custModal, setCustModal] = useState(false);
  const [editCust, setEditCust] = useState<Customer | null>(null);
  const [custForm, setCustForm] = useState({ name: "", phone: "", email: "", address: "", group_name: "Khách lẻ", note: "" });

  // Supplier modal
  const [supModal, setSupModal] = useState(false);
  const [editSup, setEditSup] = useState<Supplier | null>(null);
  const [supForm, setSupForm] = useState({ name: "", phone: "", email: "", address: "", tax_code: "", note: "" });

  // Debt payment modal
  const [debtTarget, setDebtTarget] = useState<{ type: "CUSTOMER" | "SUPPLIER"; id: number; name: string; debt: number } | null>(null);
  const [payAmount, setPayAmount] = useState("");
  const [payMethod, setPayMethod] = useState<"CASH" | "TRANSFER" | "CARD">("CASH");

  const load = async () => {
    const q = search.trim() ? `?search=${encodeURIComponent(search.trim())}` : "";
    if (staffMode) {
      const [c, seg] = await Promise.all([
        apiRequest<Customer[]>(`/api/customers${q}`),
        apiRequest<AiCustomerSegmentsResponse>("/api/ai/customer-segments").catch(() => null),
      ]);
      setCustomers(c);
      setSuppliers([]);
      setAiSegments(seg);
      return;
    }
    const [c, s, seg] = await Promise.all([
      apiRequest<Customer[]>(`/api/customers${q}`),
      apiRequest<Supplier[]>(`/api/suppliers${q}`),
      apiRequest<AiCustomerSegmentsResponse>("/api/ai/customer-segments").catch(() => null),
    ]);
    setCustomers(c);
    setSuppliers(s);
    setAiSegments(seg);
  };

  useEffect(() => {
    if (staffMode && tab !== "customers") {
      setTab("customers");
    }
  }, [staffMode, tab]);

  useEffect(() => {
    load();
  }, [search]);

  useLiveSync(load, 8000);

  const handleSaveCustomer = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      if (editCust) {
        await apiRequest(`/api/customers/${editCust.id}`, { method: "PUT", body: JSON.stringify(custForm) });
        showToast("Cập nhật khách hàng thành công");
      } else {
        await apiRequest("/api/customers", { method: "POST", body: JSON.stringify(custForm) });
        showToast("Thêm khách hàng thành công");
      }
      setCustModal(false);
      load();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Lỗi lưu khách hàng", "error");
    }
  };

  const handleSaveSupplier = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      if (editSup) {
        await apiRequest(`/api/suppliers/${editSup.id}`, { method: "PUT", body: JSON.stringify(supForm) });
        showToast("Cập nhật nhà cung cấp thành công");
      } else {
        await apiRequest("/api/suppliers", { method: "POST", body: JSON.stringify(supForm) });
        showToast("Thêm nhà cung cấp thành công");
      }
      setSupModal(false);
      load();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Lỗi lưu nhà cung cấp", "error");
    }
  };

  const handlePayDebt = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!debtTarget) return;
    const url =
      debtTarget.type === "CUSTOMER"
        ? `/api/customers/${debtTarget.id}/pay-debt`
        : `/api/suppliers/${debtTarget.id}/pay-debt`;
    try {
      await apiRequest(url, {
        method: "POST",
        body: JSON.stringify({ amount: Number(payAmount), payment_method: payMethod }),
      });
      showToast("Ghi nhận thanh toán công nợ thành công");
      setDebtTarget(null);
      load();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Lỗi thanh toán công nợ", "error");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">
            {staffMode ? "Khách hàng" : "Khách hàng & Nhà cung cấp"}
          </h1>
          <p className="text-sm text-slate-500">
            {staffMode
              ? "Tra cứu, thêm mới khách hàng, tích điểm thành viên và thu công nợ tại quầy"
              : "Quản lý thông tin đối tác, tích điểm thành viên và theo dõi công nợ"}
          </p>
        </div>
        <div className="flex gap-2">
          {tab === "customers" ? (
            <button
              onClick={() => {
                setEditCust(null);
                setCustForm({ name: "", phone: "", email: "", address: "", group_name: "Khách lẻ", note: "" });
                setCustModal(true);
              }}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-teal-700 hover:bg-teal-800 text-white text-sm font-semibold"
            >
              <Plus className="w-4 h-4" />
              Thêm khách hàng
            </button>
          ) : (
            canManageSupplier && (
              <button
                onClick={() => {
                  setEditSup(null);
                  setSupForm({ name: "", phone: "", email: "", address: "", tax_code: "", note: "" });
                  setSupModal(true);
                }}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-teal-700 hover:bg-teal-800 text-white text-sm font-semibold"
              >
                <Plus className="w-4 h-4" />
                Thêm nhà cung cấp
              </button>
            )
          )}
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-1">
        <div className="flex items-center gap-2">
          <button
            onClick={() => setTab("customers")}
            className={`inline-flex items-center gap-2 px-4 py-2.5 text-sm font-semibold border-b-2 transition ${
              tab === "customers" ? "border-teal-700 text-teal-800" : "border-transparent text-slate-500"
            }`}
          >
            <Users className="w-4 h-4" />
            Khách hàng ({customers.length})
          </button>
          {!staffMode && (
            <button
              onClick={() => setTab("suppliers")}
              className={`inline-flex items-center gap-2 px-4 py-2.5 text-sm font-semibold border-b-2 transition ${
                tab === "suppliers" ? "border-teal-700 text-teal-800" : "border-transparent text-slate-500"
              }`}
            >
              <Truck className="w-4 h-4" />
              Nhà cung cấp ({suppliers.length})
            </button>
          )}
        </div>

        <div className="relative w-full sm:w-72 mb-2">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Tìm theo tên, mã, SĐT..."
            className="w-full pl-9 pr-3 py-1.5 rounded-xl border border-slate-200 bg-white text-sm"
          />
        </div>
      </div>

      {tab === "customers" && (
        <div className="space-y-3">
          {aiSegments && (
            <div className="flex flex-wrap items-center gap-1.5">
              {(
                [
                  { key: "ALL", label: "Tất cả", count: customers.length },
                  { key: "VIP", label: "Khách VIP", count: aiSegments.segment_counts.VIP || 0 },
                  { key: "LOYAL", label: "Trung thành", count: aiSegments.segment_counts.LOYAL || 0 },
                  { key: "POTENTIAL", label: "Tiềm năng", count: aiSegments.segment_counts.POTENTIAL || 0 },
                  { key: "AT_RISK", label: "Cần chăm sóc", count: aiSegments.segment_counts.AT_RISK || 0 },
                  { key: "NEW", label: "Khách mới", count: aiSegments.segment_counts.NEW || 0 },
                ] as const
              ).map((pill) => {
                const active = segFilter === pill.key;
                return (
                  <button
                    key={pill.key}
                    type="button"
                    onClick={() => setSegFilter(pill.key)}
                    className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition ${
                      active
                        ? "bg-teal-700 text-white border-teal-700"
                        : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50 hover:text-slate-900"
                    }`}
                  >
                    {pill.label}
                    <span className={`ml-1.5 tabular-nums ${active ? "text-teal-100" : "text-slate-400"}`}>
                      {pill.count}
                    </span>
                  </button>
                );
              })}
            </div>
          )}

          <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-200 text-xs text-slate-500">
                    <th className="text-left px-4 py-3 font-semibold">Mã / Khách hàng</th>
                    <th className="text-left px-4 py-3 font-semibold">Liên hệ</th>
                    <th className="text-left px-4 py-3 font-semibold">Hạng khách</th>
                    <th className="text-right px-4 py-3 font-semibold">Điểm</th>
                    <th className="text-right px-4 py-3 font-semibold">Tổng mua</th>
                    <th className="text-right px-4 py-3 font-semibold">Công nợ</th>
                    <th className="text-right px-4 py-3 font-semibold">Thao tác</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(() => {
                    const filteredCustomers = customers.filter((c) => {
                      if (segFilter === "ALL") return true;
                      const seg = aiSegments?.segments_by_customer_id?.[String(c.id)]?.segment || "NEW";
                      return seg === segFilter;
                    });
                    if (filteredCustomers.length === 0) {
                      return (
                        <tr>
                          <td colSpan={7} className="px-4 py-10 text-center text-sm text-slate-400">
                            Không có khách hàng phù hợp với bộ lọc hiện tại.
                          </td>
                        </tr>
                      );
                    }
                    const badgeClasses: Record<CustomerSegmentKey, string> = {
                      VIP: "bg-teal-50 text-teal-800 border-teal-200",
                      LOYAL: "bg-slate-100 text-slate-800 border-slate-200",
                      POTENTIAL: "bg-slate-50 text-slate-700 border-slate-200",
                      AT_RISK: "bg-amber-50 text-amber-800 border-amber-200",
                      NEW: "bg-slate-50 text-slate-600 border-slate-200",
                    };
                    const dotClasses: Record<CustomerSegmentKey, string> = {
                      VIP: "bg-teal-600",
                      LOYAL: "bg-slate-600",
                      POTENTIAL: "bg-slate-400",
                      AT_RISK: "bg-amber-500",
                      NEW: "bg-slate-300",
                    };
                    return filteredCustomers.map((c) => {
                      const seg = aiSegments?.segments_by_customer_id?.[String(c.id)];
                      const tierLabel = seg
                        ? seg.segment === "AT_RISK"
                          ? "Cần chăm sóc"
                          : seg.segment_label
                        : c.group_name;
                      return (
                        <tr key={c.id} className="hover:bg-slate-50">
                          <td className="px-4 py-3">
                            <div className="font-semibold text-slate-900">{c.name}</div>
                            <div className="text-xs text-slate-400">{c.code} · {c.group_name}</div>
                          </td>
                          <td className="px-4 py-3 text-xs text-slate-600">
                            <div>{c.phone || "—"}</div>
                            <div className="text-slate-400 truncate max-w-[200px]">{c.address || ""}</div>
                          </td>
                          <td className="px-4 py-3">
                            {seg ? (
                              <div className="space-y-1">
                                <span
                                  title={seg.action_hint}
                                  className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-md text-xs font-medium border ${
                                    badgeClasses[seg.segment] || badgeClasses.NEW
                                  }`}
                                >
                                  <span className={`w-1.5 h-1.5 rounded-full ${dotClasses[seg.segment] || dotClasses.NEW}`} />
                                  {tierLabel}
                                </span>
                                <p className="text-[11px] text-slate-500 tabular-nums">
                                  {seg.frequency > 0
                                    ? `${seg.frequency} đơn · ${
                                        seg.recency_days <= 0 ? "mua hôm nay" : `${seg.recency_days} ngày trước`
                                      }`
                                    : "Chưa phát sinh đơn"}
                                </p>
                              </div>
                            ) : (
                              <span className="inline-flex px-2 py-0.5 rounded-md text-xs font-medium bg-slate-100 text-slate-700">
                                {c.group_name}
                              </span>
                            )}
                          </td>
                          <td className="px-4 py-3 text-right font-semibold text-teal-700 tabular-nums">{c.points}</td>
                          <td className="px-4 py-3 text-right font-medium tabular-nums">{formatVND(c.total_spent)}</td>
                          <td
                            className={`px-4 py-3 text-right font-bold tabular-nums ${
                              c.debt > 0 ? "text-rose-700" : "text-slate-500"
                            }`}
                          >
                            {formatVND(c.debt || 0)}
                          </td>
                          <td className="px-4 py-3 text-right">
                            <div className="inline-flex items-center gap-1">
                              {c.debt > 0 && (
                                <button
                                  onClick={() => {
                                    setDebtTarget({ type: "CUSTOMER", id: c.id, name: c.name, debt: c.debt });
                                    setPayAmount(String(c.debt));
                                  }}
                                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-emerald-50 text-emerald-700 hover:bg-emerald-100 text-xs font-semibold"
                                >
                                  <Wallet className="w-3.5 h-3.5" /> Thu nợ
                                </button>
                              )}
                              <button
                                onClick={() => {
                                  setEditCust(c);
                                  setCustForm({
                                    name: c.name,
                                    phone: c.phone || "",
                                    email: c.email || "",
                                    address: c.address || "",
                                    group_name: c.group_name,
                                    note: c.note || "",
                                  });
                                  setCustModal(true);
                                }}
                                className="p-1.5 rounded-lg text-slate-500 hover:text-teal-700 hover:bg-teal-50"
                              >
                                <Pencil className="w-4 h-4" />
                              </button>
                            </div>
                          </td>
                        </tr>
                      );
                    });
                  })()}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {tab === "suppliers" && (
        <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-xs text-slate-500">
                  <th className="text-left px-4 py-3 font-semibold">Mã / Nhà cung cấp</th>
                  <th className="text-left px-4 py-3 font-semibold">Liên hệ & MST</th>
                  <th className="text-right px-4 py-3 font-semibold">Tổng nhập</th>
                  <th className="text-right px-4 py-3 font-semibold">Nợ phải trả NCC</th>
                  <th className="text-right px-4 py-3 font-semibold">Thao tác</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {suppliers.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-4 py-10 text-center text-sm text-slate-400">
                      Chưa có nhà cung cấp nào. Nhấn &ldquo;Thêm nhà cung cấp&rdquo; để tạo mới.
                    </td>
                  </tr>
                ) : (
                  suppliers.map((s) => (
                  <tr key={s.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-900">{s.name}</div>
                      <div className="text-xs text-slate-400">{s.code}</div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      <div>{s.phone || "—"} · MST: {s.tax_code || "—"}</div>
                      <div className="text-slate-400">{s.address || ""}</div>
                    </td>
                    <td className="px-4 py-3 text-right font-medium tabular-nums">{formatVND(s.total_purchased)}</td>
                    <td
                      className={`px-4 py-3 text-right font-bold tabular-nums ${
                        s.debt > 0 ? "text-rose-700" : "text-slate-500"
                      }`}
                    >
                      {formatVND(s.debt || 0)}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1">
                        {s.debt > 0 && canPaySupplier && (
                          <button
                            onClick={() => {
                              setDebtTarget({ type: "SUPPLIER", id: s.id, name: s.name, debt: s.debt });
                              setPayAmount(String(s.debt));
                            }}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-sky-50 text-sky-700 hover:bg-sky-100 text-xs font-semibold"
                          >
                            <Wallet className="w-3.5 h-3.5" /> Trả nợ
                          </button>
                        )}
                        {canManageSupplier && (
                          <button
                            onClick={() => {
                              setEditSup(s);
                              setSupForm({
                                name: s.name,
                                phone: s.phone || "",
                                email: s.email || "",
                                address: s.address || "",
                                tax_code: s.tax_code || "",
                                note: s.note || "",
                              });
                              setSupModal(true);
                            }}
                            className="p-1.5 rounded-lg text-slate-500 hover:text-teal-700 hover:bg-teal-50"
                          >
                            <Pencil className="w-4 h-4" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Customer Modal */}
      <Modal open={custModal} onClose={() => setCustModal(false)} title={editCust ? "Sửa khách hàng" : "Thêm khách hàng mới"} size="md">
        <form onSubmit={handleSaveCustomer} className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-slate-700 mb-1">Tên khách hàng *</label>
              <input required value={custForm.name} onChange={(e) => setCustForm({ ...custForm, name: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Số điện thoại</label>
              <input value={custForm.phone} onChange={(e) => setCustForm({ ...custForm, phone: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Nhóm khách</label>
              <select value={custForm.group_name} onChange={(e) => setCustForm({ ...custForm, group_name: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white">
                <option>Khách lẻ</option>
                <option>Khách thân thiết</option>
                <option>Khách VIP</option>
                <option>Khách sỉ</option>
              </select>
            </div>
            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-slate-700 mb-1">Địa chỉ</label>
              <input value={custForm.address} onChange={(e) => setCustForm({ ...custForm, address: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setCustModal(false)} className="px-4 py-2 rounded-xl border border-slate-200 text-sm">Hủy</button>
            <button type="submit" className="px-4 py-2 rounded-xl bg-teal-700 text-white text-sm font-semibold">Lưu</button>
          </div>
        </form>
      </Modal>

      {/* Supplier Modal */}
      <Modal open={supModal} onClose={() => setSupModal(false)} title={editSup ? "Sửa nhà cung cấp" : "Thêm nhà cung cấp"} size="md">
        <form onSubmit={handleSaveSupplier} className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-slate-700 mb-1">Tên nhà cung cấp *</label>
              <input required value={supForm.name} onChange={(e) => setSupForm({ ...supForm, name: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Số điện thoại</label>
              <input value={supForm.phone} onChange={(e) => setSupForm({ ...supForm, phone: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Mã số thuế</label>
              <input value={supForm.tax_code} onChange={(e) => setSupForm({ ...supForm, tax_code: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" />
            </div>
            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-slate-700 mb-1">Địa chỉ</label>
              <input value={supForm.address} onChange={(e) => setSupForm({ ...supForm, address: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setSupModal(false)} className="px-4 py-2 rounded-xl border border-slate-200 text-sm">Hủy</button>
            <button type="submit" className="px-4 py-2 rounded-xl bg-teal-700 text-white text-sm font-semibold">Lưu</button>
          </div>
        </form>
      </Modal>

      {/* Debt Payment Modal */}
      <Modal
        open={!!debtTarget}
        onClose={() => setDebtTarget(null)}
        title={debtTarget?.type === "CUSTOMER" ? "Thu công nợ khách hàng" : "Thanh toán công nợ NCC"}
        size="sm"
      >
        {debtTarget && (
          <form onSubmit={handlePayDebt} className="space-y-4">
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-sm">
              <p className="font-semibold text-slate-900">{debtTarget.name}</p>
              <p className="text-xs text-slate-500 mt-1">
                Công nợ hiện tại: <strong className="text-rose-700">{formatVND(debtTarget.debt)}</strong>
              </p>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Số tiền thanh toán (VNĐ)</label>
              <input
                type="number"
                min={1}
                max={debtTarget.debt}
                required
                value={payAmount}
                onChange={(e) => setPayAmount(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm font-bold tabular-nums"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Phương thức</label>
              <select
                value={payMethod}
                onChange={(e) => setPayMethod(e.target.value as "CASH" | "TRANSFER" | "CARD")}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white"
              >
                <option value="CASH">Tiền mặt</option>
                <option value="TRANSFER">Chuyển khoản</option>
                <option value="CARD">Thẻ ngân hàng</option>
              </select>
            </div>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setDebtTarget(null)} className="px-4 py-2 rounded-xl border border-slate-200 text-sm">Hủy</button>
              <button type="submit" className="px-4 py-2 rounded-xl bg-teal-700 text-white text-sm font-semibold">Xác nhận</button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}

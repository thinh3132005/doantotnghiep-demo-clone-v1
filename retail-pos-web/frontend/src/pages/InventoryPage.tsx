import React, { useEffect, useMemo, useState } from "react";
import { Plus, Trash2, ArrowDownToLine, ClipboardCheck, History, Search, X } from "lucide-react";
import { apiRequest } from "../api/client";
import type { Product, PurchaseReceipt, StockLedger, Stocktake, Supplier } from "../types";
import { formatDateTime, formatVND, LEDGER_LABELS } from "../utils/format";
import { useLiveSync } from "../utils/useLiveSync";
import { Modal } from "../components/Modal";
import { MoneyInput, formatMoneyInput } from "../components/MoneyInput";
import { useToast } from "../components/Toast";
import { useAuth } from "../context/AuthContext";

type InvTab = "receipts" | "stocktakes" | "ledger";

export function InventoryPage() {
  const { user } = useAuth();
  const { showToast } = useToast();
  const canManage = user && ["ADMIN", "MANAGER", "WAREHOUSE"].includes(user.role);

  const [tab, setTab] = useState<InvTab>("receipts");
  const [search, setSearch] = useState("");
  const [ledgerTypeFilter, setLedgerTypeFilter] = useState("ALL");
  const [receipts, setReceipts] = useState<PurchaseReceipt[]>([]);
  const [stocktakes, setStocktakes] = useState<Stocktake[]>([]);
  const [ledger, setLedger] = useState<StockLedger[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);

  // Purchase receipt modal
  const [prOpen, setPrOpen] = useState(false);
  const [prSupplierId, setPrSupplierId] = useState("");
  const [prDiscount, setPrDiscount] = useState(0);
  const [prPaid, setPrPaid] = useState("");
  const [prNote, setPrNote] = useState("");
  const [prItems, setPrItems] = useState<Array<{ product_id: number; quantity: number; unit_cost: number }>>([]);

  // Stocktake modal
  const [stOpen, setStOpen] = useState(false);
  const [stNote, setStNote] = useState("");
  const [stItems, setStItems] = useState<Array<{ product_id: number; actual_qty: number }>>([]);

  const loadAll = async () => {
    const [r, s, l, p, sup] = await Promise.all([
      apiRequest<PurchaseReceipt[]>("/api/inventory/receipts"),
      apiRequest<Stocktake[]>("/api/inventory/stocktakes"),
      apiRequest<StockLedger[]>("/api/inventory/ledger?limit=150"),
      apiRequest<Product[]>("/api/products"),
      apiRequest<Supplier[]>("/api/suppliers"),
    ]);
    setReceipts(r);
    setStocktakes(s);
    setLedger(l);
    setProducts(p);
    setSuppliers(sup);
  };

  useEffect(() => {
    loadAll();
  }, []);

  useLiveSync(loadAll, 10000);

  const openPurchaseModal = () => {
    setPrSupplierId(suppliers[0] ? String(suppliers[0].id) : "");
    setPrDiscount(0);
    setPrPaid("");
    setPrNote("");
    setPrItems(
      products[0] ? [{ product_id: products[0].id, quantity: 10, unit_cost: products[0].cost_price }] : []
    );
    setPrOpen(true);
  };

  const prSubtotal = prItems.reduce((sum, i) => sum + i.quantity * i.unit_cost, 0);
  const prTotal = Math.max(0, prSubtotal - prDiscount);

  const handleCreatePurchase = async (e: React.FormEvent) => {
    e.preventDefault();
    if (prItems.length === 0) return;
    try {
      await apiRequest("/api/inventory/receipts", {
        method: "POST",
        body: JSON.stringify({
          supplier_id: prSupplierId ? Number(prSupplierId) : null,
          items: prItems,
          discount_amount: prDiscount,
          paid_amount: prPaid === "" ? prTotal : Number(prPaid),
          note: prNote || null,
        }),
      });
      showToast("Tạo phiếu nhập kho thành công & đã cộng tồn kho");
      setPrOpen(false);
      loadAll();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Lỗi tạo phiếu nhập", "error");
    }
  };

  const openStocktakeModal = () => {
    setStNote("");
    setStItems(products[0] ? [{ product_id: products[0].id, actual_qty: products[0].stock_qty }] : []);
    setStOpen(true);
  };

  const handleCreateStocktake = async (e: React.FormEvent) => {
    e.preventDefault();
    if (stItems.length === 0) return;
    try {
      await apiRequest("/api/inventory/stocktakes", {
        method: "POST",
        body: JSON.stringify({ items: stItems, note: stNote || null }),
      });
      showToast("Hoàn tất kiểm kho & đã cân bằng tồn kho");
      setStOpen(false);
      loadAll();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Lỗi kiểm kho", "error");
    }
  };

  const filteredReceipts = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return receipts;
    return receipts.filter(
      (r) =>
        r.code.toLowerCase().includes(q) ||
        (r.supplier_name || "").toLowerCase().includes(q) ||
        (r.staff_name || "").toLowerCase().includes(q) ||
        (r.note || "").toLowerCase().includes(q) ||
        r.items.some((it) => it.product_name.toLowerCase().includes(q) || (it.sku || "").toLowerCase().includes(q))
    );
  }, [receipts, search]);

  const filteredStocktakes = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return stocktakes;
    return stocktakes.filter(
      (st) =>
        st.code.toLowerCase().includes(q) ||
        (st.staff_name || "").toLowerCase().includes(q) ||
        (st.note || "").toLowerCase().includes(q) ||
        st.items.some((i) => i.product_name.toLowerCase().includes(q) || (i.sku || "").toLowerCase().includes(q))
    );
  }, [stocktakes, search]);

  const filteredLedger = useMemo(() => {
    const q = search.trim().toLowerCase();
    return ledger.filter((row) => {
      if (ledgerTypeFilter !== "ALL" && row.ref_type !== ledgerTypeFilter) return false;
      if (!q) return true;
      const typeLabel = (LEDGER_LABELS[row.ref_type]?.label || row.ref_type).toLowerCase();
      return (
        row.ref_code.toLowerCase().includes(q) ||
        row.product_name.toLowerCase().includes(q) ||
        row.sku.toLowerCase().includes(q) ||
        typeLabel.includes(q)
      );
    });
  }, [ledger, search, ledgerTypeFilter]);

  const searchPlaceholder =
    tab === "receipts"
      ? "Tìm mã phiếu nhập, nhà cung cấp, tên hàng hóa, ghi chú..."
      : tab === "stocktakes"
      ? "Tìm mã phiếu kiểm kho, tên hàng hóa, ghi chú..."
      : "Tìm mã chứng từ, tên sản phẩm, mã SKU hoặc loại giao dịch...";

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Quản lý Kho hàng</h1>
          <p className="text-sm text-slate-500">
            Nhập hàng từ nhà cung cấp, kiểm kê cân bằng kho và tra cứu thẻ kho xuất – nhập – tồn
          </p>
        </div>
        {canManage && (
          <div className="flex items-center gap-2">
            <button
              onClick={openStocktakeModal}
              className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-white border border-slate-200 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              <ClipboardCheck className="w-4 h-4 text-purple-600" />
              Tạo phiếu kiểm kho
            </button>
            <button
              onClick={openPurchaseModal}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-teal-700 hover:bg-teal-800 text-white text-sm font-semibold shadow-sm"
            >
              <ArrowDownToLine className="w-4 h-4" />
              Nhập hàng mới
            </button>
          </div>
        )}
      </div>

      {/* Tabs */}
      <div className="flex items-center gap-2 border-b border-slate-200">
        {(
          [
            { key: "receipts", label: `Phiếu nhập kho (${receipts.length})`, icon: ArrowDownToLine },
            { key: "stocktakes", label: `Phiếu kiểm kho (${stocktakes.length})`, icon: ClipboardCheck },
            { key: "ledger", label: "Thẻ kho (Lịch sử biến động)", icon: History },
          ] as const
        ).map((t) => {
          const Icon = t.icon;
          const active = tab === t.key;
          return (
            <button
              key={t.key}
              onClick={() => setTab(t.key)}
              className={`inline-flex items-center gap-2 px-4 py-2.5 text-sm font-semibold border-b-2 transition ${
                active
                  ? "border-teal-700 text-teal-800"
                  : "border-transparent text-slate-500 hover:text-slate-800"
              }`}
            >
              <Icon className="w-4 h-4" />
              {t.label}
            </button>
          );
        })}
      </div>

      {/* Search & Filter bar */}
      <div className="bg-white rounded-2xl border border-slate-200 p-3.5 shadow-xs flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[240px]">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={searchPlaceholder}
            className="w-full pl-10 pr-9 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-600"
          />
          {search && (
            <button
              type="button"
              onClick={() => setSearch("")}
              aria-label="Xóa từ khóa"
              className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 text-slate-400 hover:text-slate-600"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>
        {tab === "ledger" && (
          <select
            value={ledgerTypeFilter}
            onChange={(e) => setLedgerTypeFilter(e.target.value)}
            className="px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white text-slate-700"
          >
            <option value="ALL">Tất cả loại giao dịch</option>
            {Object.entries(LEDGER_LABELS).map(([k, v]) => (
              <option key={k} value={k}>
                {v.label}
              </option>
            ))}
          </select>
        )}
      </div>

      {/* Tab 1: Purchase Receipts */}
      {tab === "receipts" && (
        <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-xs text-slate-500">
                  <th className="text-left px-4 py-3 font-semibold">Mã phiếu</th>
                  <th className="text-left px-4 py-3 font-semibold">Nhà cung cấp</th>
                  <th className="text-left px-4 py-3 font-semibold">Mặt hàng nhập</th>
                  <th className="text-right px-4 py-3 font-semibold">Tổng tiền</th>
                  <th className="text-right px-4 py-3 font-semibold">Đã trả NCC</th>
                  <th className="text-right px-4 py-3 font-semibold">Còn nợ</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredReceipts.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-8 text-center text-sm text-slate-400">
                      {receipts.length === 0
                        ? "Chưa có phiếu nhập kho nào. Nhấn \"Tạo phiếu nhập kho\" để bắt đầu."
                        : "Không tìm thấy phiếu nhập kho phù hợp."}
                    </td>
                  </tr>
                ) : (
                  filteredReceipts.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-900">{r.code}</div>
                      <div className="text-xs text-slate-400">
                        {formatDateTime(r.created_at)} · {r.staff_name}
                      </div>
                    </td>
                    <td className="px-4 py-3 font-medium text-slate-800">{r.supplier_name}</td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {r.items.map((it) => `${it.product_name} (×${it.quantity})`).join(", ")}
                    </td>
                    <td className="px-4 py-3 text-right font-semibold tabular-nums">{formatVND(r.total_amount)}</td>
                    <td className="px-4 py-3 text-right tabular-nums text-emerald-700">{formatVND(r.paid_amount)}</td>
                    <td className="px-4 py-3 text-right tabular-nums font-semibold text-rose-700">
                      {r.debt_amount > 0 ? formatVND(r.debt_amount) : "—"}
                    </td>
                  </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Tab 2: Stocktakes */}
      {tab === "stocktakes" && (
        <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-xs text-slate-500">
                  <th className="text-left px-4 py-3 font-semibold">Mã kiểm kho</th>
                  <th className="text-left px-4 py-3 font-semibold">Chi tiết chênh lệch</th>
                  <th className="text-right px-4 py-3 font-semibold">Tổng lệch SL</th>
                  <th className="text-right px-4 py-3 font-semibold">Giá trị lệch</th>
                  <th className="text-left px-4 py-3 font-semibold">Ghi chú</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredStocktakes.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-4 py-8 text-center text-sm text-slate-400">
                      {stocktakes.length === 0
                        ? "Chưa có phiếu kiểm kho nào. Nhấn \"Kiểm kho\" để tạo phiếu mới."
                        : "Không tìm thấy phiếu kiểm kho phù hợp."}
                    </td>
                  </tr>
                ) : (
                  filteredStocktakes.map((st) => (
                  <tr key={st.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-900">{st.code}</div>
                      <div className="text-xs text-slate-400">
                        {formatDateTime(st.created_at)} · {st.staff_name}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {st.items.map((i) => `${i.product_name}: ${i.system_qty} → ${i.actual_qty}`).join("; ")}
                    </td>
                    <td className="px-4 py-3 text-right font-semibold tabular-nums">
                      <span className={st.total_diff_qty < 0 ? "text-rose-700" : "text-emerald-700"}>
                        {st.total_diff_qty > 0 ? `+${st.total_diff_qty}` : st.total_diff_qty}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right font-semibold tabular-nums">
                      {formatVND(st.total_diff_value)}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500">{st.note || "—"}</td>
                  </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Tab 3: Stock Ledger */}
      {tab === "ledger" && (
        <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-xs text-slate-500">
                  <th className="text-left px-4 py-3 font-semibold">Thời gian</th>
                  <th className="text-left px-4 py-3 font-semibold">Loại giao dịch</th>
                  <th className="text-left px-4 py-3 font-semibold">Chứng từ</th>
                  <th className="text-left px-4 py-3 font-semibold">Sản phẩm</th>
                  <th className="text-right px-4 py-3 font-semibold">Biến động</th>
                  <th className="text-right px-4 py-3 font-semibold">Tồn sau GD</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredLedger.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-8 text-center text-sm text-slate-400">
                      Không tìm thấy lịch sử thẻ kho phù hợp.
                    </td>
                  </tr>
                ) : (
                  filteredLedger.map((row) => {
                  const meta = LEDGER_LABELS[row.ref_type] || {
                    label: row.ref_type,
                    color: "bg-slate-100 text-slate-700 border-slate-200",
                  };
                  return (
                    <tr key={row.id} className="hover:bg-slate-50">
                      <td className="px-4 py-2.5 text-xs text-slate-500 tabular-nums">
                        {formatDateTime(row.created_at)}
                      </td>
                      <td className="px-4 py-2.5">
                        <span className={`inline-flex px-2 py-0.5 rounded-full text-xs font-medium border ${meta.color}`}>
                          {meta.label}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 font-medium text-slate-800">{row.ref_code}</td>
                      <td className="px-4 py-2.5">
                        <span className="font-medium text-slate-900">{row.product_name}</span>
                        <span className="ml-1.5 text-xs text-slate-400">({row.sku})</span>
                      </td>
                      <td className="px-4 py-2.5 text-right font-bold tabular-nums">
                        <span className={row.qty_change >= 0 ? "text-emerald-700" : "text-rose-700"}>
                          {row.qty_change >= 0 ? `+${row.qty_change}` : row.qty_change}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 text-right font-semibold tabular-nums text-slate-800">
                        {row.qty_after}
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

      {/* Modal: Purchase Receipt */}
      <Modal open={prOpen} onClose={() => setPrOpen(false)} title="Tạo phiếu nhập kho" size="lg">
        <form onSubmit={handleCreatePurchase} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Nhà cung cấp</label>
              <select
                value={prSupplierId}
                onChange={(e) => setPrSupplierId(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white"
              >
                <option value="">-- Nhà cung cấp lẻ --</option>
                {suppliers.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Ghi chú</label>
              <input
                value={prNote}
                onChange={(e) => setPrNote(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
                placeholder="VD: Nhập hàng đợt tháng 12"
              />
            </div>
          </div>

          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-700">Danh sách hàng nhập</span>
              <button
                type="button"
                onClick={() =>
                  products[0] &&
                  setPrItems([...prItems, { product_id: products[0].id, quantity: 10, unit_cost: products[0].cost_price }])
                }
                className="inline-flex items-center gap-1 text-xs font-semibold text-teal-700 hover:underline"
              >
                <Plus className="w-3.5 h-3.5" /> Thêm dòng
              </button>
            </div>
            {prItems.map((it, idx) => (
              <div key={idx} className="grid grid-cols-12 gap-2 items-center">
                <select
                  value={it.product_id}
                  onChange={(e) => {
                    const pid = Number(e.target.value);
                    const prod = products.find((p) => p.id === pid);
                    setPrItems(
                      prItems.map((row, i) =>
                        i === idx ? { ...row, product_id: pid, unit_cost: prod?.cost_price ?? row.unit_cost } : row
                      )
                    );
                  }}
                  className="col-span-6 px-2.5 py-2 rounded-lg border border-slate-300 text-xs bg-white"
                >
                  {products.map((p) => (
                    <option key={p.id} value={p.id}>
                      [{p.sku}] {p.name} (tồn {p.stock_qty})
                    </option>
                  ))}
                </select>
                <input
                  type="number"
                  min={1}
                  value={it.quantity}
                  onChange={(e) =>
                    setPrItems(prItems.map((row, i) => (i === idx ? { ...row, quantity: Number(e.target.value) } : row)))
                  }
                  className="col-span-2 px-2 py-2 rounded-lg border border-slate-300 text-xs text-right tabular-nums"
                  placeholder="SL"
                />
                <MoneyInput
                  value={it.unit_cost}
                  onChange={(val) =>
                    setPrItems(prItems.map((row, i) => (i === idx ? { ...row, unit_cost: val } : row)))
                  }
                  className="col-span-3 px-2 py-2 rounded-lg border border-slate-300 text-xs text-right tabular-nums"
                  placeholder="Giá nhập"
                />
                <button
                  type="button"
                  onClick={() => setPrItems(prItems.filter((_, i) => i !== idx))}
                  className="col-span-1 flex justify-center text-slate-400 hover:text-rose-600"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 p-3.5 rounded-xl bg-slate-50 border border-slate-200 text-sm">
            <div>
              <label className="block text-xs text-slate-500 mb-1">Chiết khấu NCC</label>
              <MoneyInput
                value={prDiscount}
                onChange={(val) => setPrDiscount(val)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-right tabular-nums"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-500 mb-1">Thanh toán ngay</label>
              <MoneyInput
                value={prPaid === "" ? "" : Number(prPaid)}
                allowEmpty
                onEmptyChange={(empty) => {
                  if (empty) setPrPaid("");
                }}
                onChange={(val) => setPrPaid(String(val))}
                placeholder={formatMoneyInput(prTotal)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-right tabular-nums font-semibold"
              />
            </div>
            <div className="flex flex-col justify-end text-right">
              <span className="text-xs text-slate-500">Tổng tiền nhập</span>
              <span className="text-lg font-bold text-teal-700 tabular-nums">{formatVND(prTotal)}</span>
            </div>
          </div>

          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setPrOpen(false)} className="px-4 py-2 rounded-xl border border-slate-200 text-sm">
              Hủy
            </button>
            <button type="submit" className="px-4 py-2 rounded-xl bg-teal-700 text-white text-sm font-semibold">
              Hoàn tất nhập kho
            </button>
          </div>
        </form>
      </Modal>

      {/* Modal: Stocktake */}
      <Modal open={stOpen} onClose={() => setStOpen(false)} title="Tạo phiếu kiểm kho & cân bằng tồn" size="lg">
        <form onSubmit={handleCreateStocktake} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Ghi chú đợt kiểm kê</label>
            <input
              value={stNote}
              onChange={(e) => setStNote(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
              placeholder="VD: Kiểm kho cuối tuần"
            />
          </div>

          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-700">Sản phẩm kiểm kê</span>
              <button
                type="button"
                onClick={() =>
                  products[0] &&
                  setStItems([...stItems, { product_id: products[0].id, actual_qty: products[0].stock_qty }])
                }
                className="inline-flex items-center gap-1 text-xs font-semibold text-teal-700 hover:underline"
              >
                <Plus className="w-3.5 h-3.5" /> Thêm dòng
              </button>
            </div>
            {stItems.map((it, idx) => {
              const prod = products.find((p) => p.id === it.product_id);
              const diff = it.actual_qty - (prod?.stock_qty ?? 0);
              return (
                <div key={idx} className="grid grid-cols-12 gap-2 items-center">
                  <select
                    value={it.product_id}
                    onChange={(e) => {
                      const pid = Number(e.target.value);
                      const p = products.find((x) => x.id === pid);
                      setStItems(
                        stItems.map((r, i) => (i === idx ? { product_id: pid, actual_qty: p?.stock_qty ?? 0 } : r))
                      );
                    }}
                    className="col-span-6 px-2.5 py-2 rounded-lg border border-slate-300 text-xs bg-white"
                  >
                    {products.map((p) => (
                      <option key={p.id} value={p.id}>
                        [{p.sku}] {p.name}
                      </option>
                    ))}
                  </select>
                  <div className="col-span-2 text-center text-xs text-slate-500 tabular-nums">
                    Hệ thống: <strong className="text-slate-900">{prod?.stock_qty ?? 0}</strong>
                  </div>
                  <input
                    type="number"
                    min={0}
                    value={it.actual_qty}
                    onChange={(e) =>
                      setStItems(stItems.map((r, i) => (i === idx ? { ...r, actual_qty: Number(e.target.value) } : r)))
                    }
                    className="col-span-2 px-2 py-2 rounded-lg border border-slate-300 text-xs text-right tabular-nums font-semibold"
                    placeholder="Thực tế"
                  />
                  <div
                    className={`col-span-1 text-right text-xs font-bold tabular-nums ${
                      diff < 0 ? "text-rose-600" : diff > 0 ? "text-emerald-600" : "text-slate-400"
                    }`}
                  >
                    {diff > 0 ? `+${diff}` : diff}
                  </div>
                  <button
                    type="button"
                    onClick={() => setStItems(stItems.filter((_, i) => i !== idx))}
                    className="col-span-1 flex justify-center text-slate-400 hover:text-rose-600"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              );
            })}
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setStOpen(false)} className="px-4 py-2 rounded-xl border border-slate-200 text-sm">
              Hủy
            </button>
            <button type="submit" className="px-4 py-2 rounded-xl bg-teal-700 text-white text-sm font-semibold">
              Cân bằng tồn kho
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}

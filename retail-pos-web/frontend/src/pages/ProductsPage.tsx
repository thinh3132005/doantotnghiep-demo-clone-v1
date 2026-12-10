import React, { useEffect, useState } from "react";
import {
  Plus,
  Search,
  Pencil,
  Trash2,
  FolderPlus,
  AlertTriangle,
  X,
  ScanBarcode,
  Barcode,
  RefreshCw,
} from "lucide-react";
import { apiRequest, isNativeApp } from "../api/client";
import type { Category, Product } from "../types";
import { formatVND } from "../utils/format";
import { generateVietnamEan13, playScanBeep } from "../utils/barcode";
import { useLiveSync } from "../utils/useLiveSync";
import { Modal } from "../components/Modal";
import { MoneyInput } from "../components/MoneyInput";
import { BarcodeScannerModal } from "../components/BarcodeScannerModal";
import { BarcodeLabelModal, BarcodeSvg } from "../components/BarcodeLabelModal";
import { useToast } from "../components/Toast";
import { useAuth } from "../context/AuthContext";

const EMPTY_FORM = {
  sku: "",
  barcode: "",
  name: "",
  category_id: "",
  unit: "Cái",
  cost_price: 0,
  sale_price: 0,
  stock_qty: 0,
  min_stock: 10,
  is_active: true,
};

export function ProductsPage() {
  const { user } = useAuth();
  const { showToast } = useToast();
  const canEdit = user && ["ADMIN", "MANAGER", "WAREHOUSE"].includes(user.role);
  const canDelete = user && ["ADMIN", "MANAGER"].includes(user.role);

  const [products, setProducts] = useState<Product[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [search, setSearch] = useState("");
  const [catFilter, setCatFilter] = useState("");
  const [lowStockOnly, setLowStockOnly] = useState(false);

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Product | null>(null);
  const [form, setForm] = useState(EMPTY_FORM);

  const [catModalOpen, setCatModalOpen] = useState(false);
  const [catName, setCatName] = useState("");
  const [catColor, setCatColor] = useState("#0f766e");
  const [inlineCatOpen, setInlineCatOpen] = useState(false);
  const [inlineCatName, setInlineCatName] = useState("");
  const [inlineCatSaving, setInlineCatSaving] = useState(false);

  // Barcode scanner (APK only) & label printing
  const nativeApp = isNativeApp();
  const [scanMode, setScanMode] = useState<"search" | "form" | null>(null);
  const [labelProduct, setLabelProduct] = useState<Product | null>(null);

  const load = async () => {
    const params = new URLSearchParams();
    if (search.trim()) params.set("search", search.trim());
    if (catFilter) params.set("category_id", catFilter);
    if (lowStockOnly) params.set("low_stock", "true");
    const [p, c] = await Promise.all([
      apiRequest<Product[]>(`/api/products?${params.toString()}`),
      apiRequest<Category[]>("/api/categories"),
    ]);
    setProducts(p);
    setCategories(c);
  };

  useEffect(() => {
    load();
  }, [search, catFilter, lowStockOnly]);

  useLiveSync(load, 8000);

  const openCreate = () => {
    setEditing(null);
    setForm({ ...EMPTY_FORM, category_id: categories[0] ? String(categories[0].id) : "" });
    setModalOpen(true);
  };

  const openEdit = (p: Product) => {
    setEditing(p);
    setForm({
      sku: p.sku,
      barcode: p.barcode || "",
      name: p.name,
      category_id: p.category_id ? String(p.category_id) : "",
      unit: p.unit,
      cost_price: p.cost_price,
      sale_price: p.sale_price,
      stock_qty: p.stock_qty,
      min_stock: p.min_stock,
      is_active: p.is_active,
    });
    setModalOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const payload = {
        sku: form.sku,
        barcode: form.barcode || null,
        name: form.name,
        category_id: form.category_id ? Number(form.category_id) : null,
        unit: form.unit,
        cost_price: Number(form.cost_price),
        sale_price: Number(form.sale_price),
        min_stock: Number(form.min_stock),
        is_active: form.is_active,
        ...(editing ? {} : { stock_qty: Number(form.stock_qty) }),
      };
      if (editing) {
        await apiRequest(`/api/products/${editing.id}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        });
        showToast("Cập nhật sản phẩm thành công");
      } else {
        await apiRequest("/api/products", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        showToast("Thêm sản phẩm mới thành công");
      }
      setModalOpen(false);
      load();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Lưu thất bại", "error");
    }
  };

  const handleDelete = async (p: Product) => {
    if (!confirm(`Xóa sản phẩm "${p.name}"?`)) return;
    try {
      await apiRequest(`/api/products/${p.id}`, { method: "DELETE" });
      showToast("Đã xóa sản phẩm");
      load();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Không thể xóa", "error");
    }
  };

  const handleCreateCategory = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const created = await apiRequest<Category>("/api/categories", {
        method: "POST",
        body: JSON.stringify({ name: catName, color: catColor }),
      });
      showToast(`Đã thêm danh mục "${created.name}"`);
      setCatName("");
      setCatModalOpen(false);
      await load();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Lỗi thêm danh mục", "error");
    }
  };

  const handleQuickCreateCategory = async () => {
    const trimmed = inlineCatName.trim();
    if (!trimmed) return;
    setInlineCatSaving(true);
    try {
      const created = await apiRequest<Category>("/api/categories", {
        method: "POST",
        body: JSON.stringify({ name: trimmed, color: "#0f766e" }),
      });
      showToast(`Đã tạo danh mục "${created.name}"`);
      setInlineCatName("");
      setInlineCatOpen(false);
      await load();
      setForm((prev) => ({ ...prev, category_id: String(created.id) }));
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Lỗi tạo danh mục", "error");
    } finally {
      setInlineCatSaving(false);
    }
  };

  const handleDeleteCategory = async (c: Category) => {
    if (!confirm(`Xóa danh mục "${c.name}"? Các sản phẩm thuộc danh mục này vẫn được giữ nguyên.`)) return;
    try {
      await apiRequest(`/api/categories/${c.id}`, { method: "DELETE" });
      showToast(`Đã xóa danh mục "${c.name}"`);
      if (catFilter === String(c.id)) setCatFilter("");
      await load();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Không thể xóa danh mục", "error");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Quản lý Hàng hóa</h1>
          <p className="text-sm text-slate-500">
            Danh mục sản phẩm, giá vốn, giá bán, mã vạch và định mức tồn kho
          </p>
        </div>
        {canEdit && (
          <div className="flex items-center gap-2">
            <button
              onClick={() => setCatModalOpen(true)}
              className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-white border border-slate-200 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              <FolderPlus className="w-4 h-4" />
              Thêm danh mục
            </button>
            <button
              onClick={openCreate}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-teal-700 hover:bg-teal-800 text-white text-sm font-semibold shadow-sm"
            >
              <Plus className="w-4 h-4" />
              Thêm hàng hóa
            </button>
          </div>
        )}
      </div>

      {/* Filters */}
      <div className="bg-white rounded-2xl border border-slate-200 p-4 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Tìm theo tên hàng, mã SKU hoặc mã vạch..."
            className="w-full pl-10 pr-4 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-teal-600"
          />
        </div>
        {nativeApp && (
          <button
            type="button"
            onClick={() => setScanMode("search")}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-teal-200 bg-teal-50/70 hover:bg-teal-100 text-teal-800 text-sm font-semibold transition"
            title="Quét mã vạch để tìm nhanh sản phẩm"
          >
            <ScanBarcode className="w-4 h-4" />
            Quét tìm mã
          </button>
        )}
        <select
          value={catFilter}
          onChange={(e) => setCatFilter(e.target.value)}
          className="px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white"
        >
          <option value="">Tất cả danh mục</option>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name} ({c.product_count})
            </option>
          ))}
        </select>
        <label className="inline-flex items-center gap-2 text-sm text-slate-700 cursor-pointer select-none px-2">
          <input
            type="checkbox"
            checked={lowStockOnly}
            onChange={(e) => setLowStockOnly(e.target.checked)}
            className="rounded text-teal-700 focus:ring-teal-600"
          />
          <AlertTriangle className="w-4 h-4 text-amber-600" />
          Chỉ hiện sắp hết hàng
        </label>
      </div>

      {/* Category management strip */}
      <div className="bg-white rounded-2xl border border-slate-200 px-4 py-3 flex flex-wrap items-center gap-2">
        <span className="text-xs font-semibold text-slate-500 mr-1">Danh mục của cửa hàng:</span>
        <button
          type="button"
          onClick={() => setCatFilter("")}
          className={`px-3 py-1 rounded-full text-xs font-semibold transition ${
            catFilter === ""
              ? "bg-teal-700 text-white"
              : "bg-slate-100 text-slate-600 hover:bg-slate-200"
          }`}
        >
          Tất cả
        </button>
        {categories.map((c) => {
          const active = catFilter === String(c.id);
          return (
            <div
              key={c.id}
              className={`inline-flex items-center gap-1.5 pl-2.5 pr-1.5 py-1 rounded-full text-xs font-semibold border transition ${
                active
                  ? "bg-teal-50 border-teal-600 text-teal-800"
                  : "bg-white border-slate-200 text-slate-700 hover:bg-slate-50"
              }`}
            >
              <button
                type="button"
                onClick={() => setCatFilter(active ? "" : String(c.id))}
                className="inline-flex items-center gap-1.5"
              >
                <span className="w-2 h-2 rounded-full shrink-0" style={{ backgroundColor: c.color }} />
                <span>{c.name}</span>
                <span className="text-[11px] text-slate-400">({c.product_count})</span>
              </button>
              {canDelete && (
                <button
                  type="button"
                  onClick={() => handleDeleteCategory(c)}
                  title={`Xóa danh mục ${c.name}`}
                  className="p-0.5 rounded-full text-slate-400 hover:text-rose-600 hover:bg-rose-50"
                >
                  <X className="w-3 h-3" />
                </button>
              )}
            </div>
          );
        })}
        {canEdit && (
          <button
            type="button"
            onClick={() => setCatModalOpen(true)}
            className="inline-flex items-center gap-1 px-3 py-1 rounded-full border border-dashed border-teal-500 text-xs font-semibold text-teal-700 hover:bg-teal-50 transition"
          >
            <Plus className="w-3.5 h-3.5" />
            Thêm danh mục
          </button>
        )}
      </div>

      {/* Table */}
      <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-xs text-slate-500">
                <th className="text-left px-4 py-3 font-semibold">SKU / Mã vạch</th>
                <th className="text-left px-4 py-3 font-semibold">Tên hàng hóa</th>
                <th className="text-left px-4 py-3 font-semibold">Danh mục</th>
                <th className="text-right px-4 py-3 font-semibold">Giá vốn</th>
                <th className="text-right px-4 py-3 font-semibold">Giá bán</th>
                <th className="text-right px-4 py-3 font-semibold">Tồn kho</th>
                <th className="text-center px-4 py-3 font-semibold">Trạng thái</th>
                {canEdit && <th className="text-right px-4 py-3 font-semibold">Thao tác</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {products.map((p) => {
                const isLow = p.stock_qty <= p.min_stock;
                return (
                  <tr key={p.id} className="hover:bg-slate-50/80">
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-900">{p.sku}</div>
                      {p.barcode && <div className="text-[11px] text-slate-400 tabular-nums">{p.barcode}</div>}
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-900">{p.name}</div>
                      <div className="text-xs text-slate-400">ĐVT: {p.unit}</div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">{p.category_name || "—"}</td>
                    <td className="px-4 py-3 text-right tabular-nums text-slate-600">{formatVND(p.cost_price)}</td>
                    <td className="px-4 py-3 text-right tabular-nums font-semibold text-teal-700">
                      {formatVND(p.sale_price)}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums">
                      <span
                        className={`inline-flex px-2.5 py-0.5 rounded-full text-xs font-semibold ${
                          p.stock_qty === 0
                            ? "bg-rose-50 text-rose-700 border border-rose-200"
                            : isLow
                            ? "bg-amber-50 text-amber-800 border border-amber-200"
                            : "bg-emerald-50 text-emerald-700 border border-emerald-200"
                        }`}
                      >
                        {p.stock_qty}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-center">
                      <span
                        className={`inline-flex px-2 py-0.5 rounded-full text-xs font-medium ${
                          p.is_active ? "bg-teal-50 text-teal-700" : "bg-slate-100 text-slate-500"
                        }`}
                      >
                        {p.is_active ? "Đang bán" : "Ngừng bán"}
                      </span>
                    </td>
                    {canEdit && (
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-1">
                          <button
                            type="button"
                            onClick={() => setLabelProduct(p)}
                            className="p-1.5 rounded-lg text-slate-500 hover:text-teal-700 hover:bg-teal-50"
                            title="Xem & In tem mã vạch"
                          >
                            <Barcode className="w-4 h-4" />
                          </button>
                          <button
                            onClick={() => openEdit(p)}
                            className="p-1.5 rounded-lg text-slate-500 hover:text-teal-700 hover:bg-teal-50"
                            title="Sửa"
                          >
                            <Pencil className="w-4 h-4" />
                          </button>
                          {canDelete && (
                            <button
                              onClick={() => handleDelete(p)}
                              className="p-1.5 rounded-lg text-slate-500 hover:text-rose-700 hover:bg-rose-50"
                              title="Xóa"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>
                          )}
                        </div>
                      </td>
                    )}
                  </tr>
                );
              })}
              {products.length === 0 && (
                <tr>
                  <td colSpan={8} className="text-center py-10 text-slate-400">
                    Không có sản phẩm nào phù hợp
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Product Modal */}
      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editing ? `Cập nhật sản phẩm (${editing.sku})` : "Thêm hàng hóa mới"}
        size="md"
      >
        <form onSubmit={handleSave} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Mã SKU *</label>
              <input
                required
                value={form.sku}
                onChange={(e) => setForm({ ...form, sku: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
                placeholder="VD: DU006"
              />
            </div>
            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="block text-xs font-semibold text-slate-700">Mã vạch (Barcode)</label>
                <div className="inline-flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      const code = generateVietnamEan13();
                      setForm((prev) => ({ ...prev, barcode: code }));
                      showToast(`Đã sinh mã EAN-13: ${code}`);
                    }}
                    className="inline-flex items-center gap-0.5 text-[11px] font-semibold text-slate-600 hover:text-teal-700"
                    title="Tự động sinh mã vạch EAN-13 chuẩn Việt Nam (893...)"
                  >
                    <RefreshCw className="w-3 h-3" />
                    Tạo mã
                  </button>
                  {nativeApp && (
                    <button
                      type="button"
                      onClick={() => setScanMode("form")}
                      className="inline-flex items-center gap-0.5 text-[11px] font-semibold text-teal-700 hover:underline"
                      title="Quét mã vạch bằng Camera hoặc ảnh"
                    >
                      <ScanBarcode className="w-3 h-3" />
                      Quét mã
                    </button>
                  )}
                </div>
              </div>
              <input
                value={form.barcode}
                onChange={(e) => setForm({ ...form, barcode: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm tabular-nums"
                placeholder="893..."
              />
            </div>
            {form.barcode.trim() && (
              <div className="sm:col-span-2 rounded-xl border border-slate-200 bg-slate-50/70 px-3 py-2 flex items-center justify-center">
                <BarcodeSvg value={form.barcode} height={42} width={1.5} fontSize={12} className="max-w-full" />
              </div>
            )}
            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-slate-700 mb-1">Tên hàng hóa *</label>
              <input
                required
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
              />
            </div>
            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="block text-xs font-semibold text-slate-700">Danh mục</label>
                <button
                  type="button"
                  onClick={() => setInlineCatOpen((v) => !v)}
                  className="inline-flex items-center gap-0.5 text-[11px] font-semibold text-teal-700 hover:underline"
                >
                  <Plus className="w-3 h-3" />
                  {inlineCatOpen ? "Đóng" : "Thêm mới"}
                </button>
              </div>
              <select
                value={form.category_id}
                onChange={(e) => setForm({ ...form, category_id: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white"
              >
                <option value="">-- Không chọn --</option>
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
              {inlineCatOpen && (
                <div className="mt-2 flex items-center gap-1.5">
                  <input
                    type="text"
                    value={inlineCatName}
                    onChange={(e) => setInlineCatName(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        void handleQuickCreateCategory();
                      }
                    }}
                    placeholder="Nhập tên danh mục mới..."
                    className="flex-1 px-2.5 py-1.5 rounded-lg border border-teal-300 text-xs focus:outline-none focus:ring-2 focus:ring-teal-500/20"
                  />
                  <button
                    type="button"
                    disabled={inlineCatSaving || !inlineCatName.trim()}
                    onClick={() => void handleQuickCreateCategory()}
                    className="px-3 py-1.5 rounded-lg bg-teal-700 hover:bg-teal-800 disabled:opacity-50 text-white text-xs font-semibold shrink-0"
                  >
                    {inlineCatSaving ? "Đang lưu..." : "Lưu"}
                  </button>
                </div>
              )}
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Đơn vị tính</label>
              <input
                required
                value={form.unit}
                onChange={(e) => setForm({ ...form, unit: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Giá vốn (VNĐ)</label>
              <MoneyInput
                required
                value={form.cost_price}
                onChange={(val) => setForm({ ...form, cost_price: val })}
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Giá bán (VNĐ)</label>
              <MoneyInput
                required
                value={form.sale_price}
                onChange={(val) => setForm({ ...form, sale_price: val })}
              />
            </div>
            {!editing && (
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Tồn kho ban đầu</label>
                <input
                  type="number"
                  min={0}
                  value={form.stock_qty}
                  onChange={(e) => setForm({ ...form, stock_qty: Number(e.target.value) })}
                  className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm tabular-nums"
                />
              </div>
            )}
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Định mức tồn tối thiểu</label>
              <input
                type="number"
                min={0}
                value={form.min_stock}
                onChange={(e) => setForm({ ...form, min_stock: Number(e.target.value) })}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm tabular-nums"
              />
            </div>
          </div>

          <label className="inline-flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={form.is_active}
              onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
            />
            Đang kinh doanh (hiển thị trên quầy POS)
          </label>

          <div className="flex justify-end gap-2 pt-3 border-t border-slate-200">
            <button
              type="button"
              onClick={() => setModalOpen(false)}
              className="px-4 py-2 rounded-xl border border-slate-200 text-sm font-medium text-slate-700"
            >
              Hủy
            </button>
            <button
              type="submit"
              className="px-4 py-2 rounded-xl bg-teal-700 hover:bg-teal-800 text-white text-sm font-semibold"
            >
              {editing ? "Lưu thay đổi" : "Tạo sản phẩm"}
            </button>
          </div>
        </form>
      </Modal>

      {/* Category Modal */}
      <Modal open={catModalOpen} onClose={() => setCatModalOpen(false)} title="Thêm danh mục hàng hóa" size="sm">
        <form onSubmit={handleCreateCategory} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Tên danh mục *</label>
            <input
              required
              value={catName}
              onChange={(e) => setCatName(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
              placeholder="VD: Thực phẩm đông lạnh"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Màu hiển thị biểu đồ</label>
            <input
              type="color"
              value={catColor}
              onChange={(e) => setCatColor(e.target.value)}
              className="h-10 w-20 rounded-lg border border-slate-300 cursor-pointer"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setCatModalOpen(false)}
              className="px-4 py-2 rounded-xl border border-slate-200 text-sm"
            >
              Hủy
            </button>
            <button
              type="submit"
              className="px-4 py-2 rounded-xl bg-teal-700 text-white text-sm font-semibold"
            >
              Lưu danh mục
            </button>
          </div>
        </form>
      </Modal>

      {nativeApp && (
        <BarcodeScannerModal
          open={scanMode !== null}
          onClose={() => setScanMode(null)}
          continuous={false}
          title={scanMode === "form" ? "Quét mã vạch gán cho sản phẩm" : "Quét mã vạch để tìm sản phẩm"}
          onDetected={(code) => {
            playScanBeep(true);
            if (scanMode === "form") {
              setForm((prev) => ({ ...prev, barcode: code }));
              showToast(`Đã điền mã vạch: ${code}`);
              return { code, ok: true, message: `Đã gán mã vạch ${code}` };
            }
            setSearch(code);
            showToast(`Đang lọc sản phẩm theo mã: ${code}`);
            return { code, ok: true, message: `Đang tìm mã ${code}` };
          }}
        />
      )}

      <BarcodeLabelModal product={labelProduct} onClose={() => setLabelProduct(null)} />
    </div>
  );
}

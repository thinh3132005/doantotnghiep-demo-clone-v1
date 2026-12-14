import { useEffect, useMemo, useState } from "react";
import {
  TrendingUp,
  ShoppingBag,
  AlertTriangle,
  Wallet,
  ArrowUpRight,
  Package,
  RefreshCw,
  Search,
  X,
} from "lucide-react";
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  PieChart,
  Pie,
  Cell,
} from "recharts";
import { apiRequest } from "../api/client";
import type { DashboardSummary } from "../types";
import { formatDateTime, formatNumber, formatVND, PAYMENT_LABELS } from "../utils/format";
import { useLiveSync } from "../utils/useLiveSync";
import type { PageKey } from "../components/Layout";

interface DashboardPageProps {
  onNavigate: (page: PageKey) => void;
}

export function DashboardPage({ onNavigate }: DashboardPageProps) {
  const [data, setData] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [invoiceSearch, setInvoiceSearch] = useState("");
  const [lowStockSearch, setLowStockSearch] = useState("");

  const filteredRecentInvoices = useMemo(() => {
    const rows = data?.recent_invoices ?? [];
    const q = invoiceSearch.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter(
      (inv) =>
        inv.code.toLowerCase().includes(q) ||
        (inv.customer_name || "").toLowerCase().includes(q) ||
        (PAYMENT_LABELS[inv.payment_method] || inv.payment_method).toLowerCase().includes(q)
    );
  }, [data, invoiceSearch]);

  const filteredLowStock = useMemo(() => {
    const rows = data?.low_stock_products ?? [];
    const q = lowStockSearch.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter(
      (p) =>
        p.name.toLowerCase().includes(q) ||
        p.sku.toLowerCase().includes(q) ||
        (p.category_name || "").toLowerCase().includes(q)
    );
  }, [data, lowStockSearch]);

  const load = async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const res = await apiRequest<DashboardSummary>("/api/dashboard/summary");
      setData(res);
    } finally {
      if (!silent) setLoading(false);
    }
  };

  useEffect(() => {
    void load(false);
  }, []);

  useLiveSync(() => load(true), 10000);

  if (loading || !data) {
    return (
      <div className="space-y-6 animate-pulse">
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-28 bg-white rounded-2xl border border-slate-200" />
          ))}
        </div>
        <div className="h-80 bg-white rounded-2xl border border-slate-200" />
      </div>
    );
  }

  const { kpis } = data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Tổng quan hoạt động kinh doanh</h1>
          <p className="text-sm text-slate-500">Số liệu doanh thu, lợi nhuận và tồn kho cập nhật theo thời gian thực</p>
        </div>
        <button
          onClick={() => void load(false)}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-white border border-slate-200 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="w-4 h-4" />
          Làm mới
        </button>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Doanh thu hôm nay
            </span>
            <div className="w-9 h-9 rounded-xl bg-teal-50 text-teal-700 flex items-center justify-center">
              <TrendingUp className="w-5 h-5" />
            </div>
          </div>
          <p className="mt-3 text-2xl font-bold text-slate-900 tabular-nums">
            {formatVND(kpis.today_revenue)}
          </p>
          <p className="mt-1 text-xs text-slate-500 tabular-nums">
            {kpis.today_orders} hóa đơn · Lợi nhuận gộp{" "}
            <span className="font-semibold text-emerald-700">{formatVND(kpis.today_profit)}</span>
          </p>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Doanh thu tháng này
            </span>
            <div className="w-9 h-9 rounded-xl bg-sky-50 text-sky-700 flex items-center justify-center">
              <Wallet className="w-5 h-5" />
            </div>
          </div>
          <p className="mt-3 text-2xl font-bold text-slate-900 tabular-nums">
            {formatVND(kpis.month_revenue)}
          </p>
          <p className="mt-1 text-xs text-slate-500 tabular-nums">
            {kpis.month_orders} đơn · Lãi gộp{" "}
            <span className="font-semibold text-sky-700">{formatVND(kpis.month_profit)}</span>
          </p>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Giá trị tồn kho
            </span>
            <div className="w-9 h-9 rounded-xl bg-indigo-50 text-indigo-700 flex items-center justify-center">
              <Package className="w-5 h-5" />
            </div>
          </div>
          <p className="mt-3 text-2xl font-bold text-slate-900 tabular-nums">
            {formatVND(kpis.inventory_value)}
          </p>
          <p className="mt-1 text-xs text-slate-500 tabular-nums">
            {formatNumber(kpis.total_products)} mặt hàng đang kinh doanh · {kpis.total_customers} KH
          </p>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Cảnh báo tồn kho thấp
            </span>
            <div className="w-9 h-9 rounded-xl bg-amber-50 text-amber-700 flex items-center justify-center">
              <AlertTriangle className="w-5 h-5" />
            </div>
          </div>
          <p className="mt-3 text-2xl font-bold text-amber-700 tabular-nums">
            {kpis.low_stock_count} sản phẩm
          </p>
          <button
            onClick={() => onNavigate("inventory")}
            className="mt-1 inline-flex items-center gap-1 text-xs font-semibold text-teal-700 hover:underline"
          >
            Nhập hàng bổ sung ngay <ArrowUpRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Charts row */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <div className="xl:col-span-2 bg-white rounded-2xl border border-slate-200 p-5 shadow-xs">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="font-semibold text-slate-900">Doanh thu & Lợi nhuận 14 ngày gần nhất</h3>
              <p className="text-xs text-slate-500">Đơn vị: VNĐ (chỉ tính hóa đơn hoàn thành)</p>
            </div>
          </div>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data.revenue_chart} margin={{ top: 8, right: 12, left: 8, bottom: 0 }}>
                <defs>
                  <linearGradient id="revGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#0f766e" stopOpacity={0.22} />
                    <stop offset="95%" stopColor="#0f766e" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="profGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#0284c7" stopOpacity={0.2} />
                    <stop offset="95%" stopColor="#0284c7" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="label" tick={{ fontSize: 12, fill: "#64748b" }} />
                <YAxis
                  tick={{ fontSize: 11, fill: "#64748b" }}
                  tickFormatter={(v) => `${Math.round(v / 1000)}k`}
                />
                <Tooltip
                  formatter={(value: number, name: string) => [
                    formatVND(value),
                    name === "revenue" ? "Doanh thu" : "Lợi nhuận gộp",
                  ]}
                  contentStyle={{ borderRadius: 12, borderColor: "#e2e8f0", fontSize: 12 }}
                />
                <Area
                  type="monotone"
                  dataKey="revenue"
                  name="Doanh thu"
                  stroke="#0f766e"
                  strokeWidth={2.2}
                  fill="url(#revGrad)"
                  animationDuration={350}
                />
                <Area
                  type="monotone"
                  dataKey="profit"
                  name="Lợi nhuận gộp"
                  stroke="#0284c7"
                  strokeWidth={2}
                  fill="url(#profGrad)"
                  animationDuration={350}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
          <div className="mt-2 flex items-center justify-center gap-5 text-xs text-slate-600">
            <span className="inline-flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-teal-700" />
              Doanh thu
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-sky-600" />
              Lợi nhuận gộp
            </span>
          </div>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs flex flex-col">
          <h3 className="font-semibold text-slate-900 mb-1">Tỷ trọng theo danh mục</h3>
          <p className="text-xs text-slate-500 mb-4">Giá trị 30 ngày trước giảm giá toàn đơn và trả hàng</p>
          {(() => {
            const PIE_PALETTE = [
              "#0f766e",
              "#2563eb",
              "#d97706",
              "#7c3aed",
              "#e11d48",
              "#059669",
              "#0891b2",
            ];
            const coloredCategories = data.category_revenue.map((entry, idx) => ({
              ...entry,
              resolvedColor: PIE_PALETTE[idx % PIE_PALETTE.length],
            }));
            return (
              <>
                <div className="h-52">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={coloredCategories}
                        dataKey="revenue"
                        nameKey="name"
                        innerRadius={52}
                        outerRadius={80}
                        paddingAngle={2}
                        animationDuration={350}
                      >
                        {coloredCategories.map((entry, idx) => (
                          <Cell key={idx} fill={entry.resolvedColor} />
                        ))}
                      </Pie>
                      <Tooltip formatter={(val: number) => formatVND(val)} />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
                <div className="mt-2 space-y-1.5 text-xs">
                  {coloredCategories.map((c) => (
                    <div key={c.name} className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 min-w-0">
                        <span
                          className="w-2.5 h-2.5 rounded-full shrink-0"
                          style={{ backgroundColor: c.resolvedColor }}
                        />
                        <span className="text-slate-700 truncate">{c.name}</span>
                      </div>
                      <span className="font-semibold text-slate-900 tabular-nums shrink-0">
                        {formatVND(c.revenue)}
                      </span>
                    </div>
                  ))}
                </div>
              </>
            );
          })()}
        </div>
      </div>

      {/* Bottom tables: Low stock & Recent invoices & Top products */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <h3 className="font-semibold text-slate-900 flex items-center gap-2">
              <ShoppingBag className="w-4 h-4 text-teal-700" />
              Hóa đơn gần đây
            </h3>
            <button
              onClick={() => onNavigate("invoices")}
              className="text-xs font-semibold text-teal-700 hover:underline"
            >
              Xem tất cả
            </button>
          </div>
          <div className="relative mb-3">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={invoiceSearch}
              onChange={(e) => setInvoiceSearch(e.target.value)}
              placeholder="Tìm mã hóa đơn, khách hàng, phương thức thanh toán..."
              className="w-full pl-8 pr-8 py-1.5 rounded-xl border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-600"
            />
            {invoiceSearch && (
              <button
                type="button"
                onClick={() => setInvoiceSearch("")}
                aria-label="Xóa tìm kiếm"
                className="absolute right-2 top-1/2 -translate-y-1/2 p-0.5 text-slate-400 hover:text-slate-600"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs text-slate-500">
                  <th className="text-left pb-2.5 font-medium">Mã HĐ</th>
                  <th className="text-left pb-2.5 font-medium">Khách hàng</th>
                  <th className="text-left pb-2.5 font-medium">Thanh toán</th>
                  <th className="text-right pb-2.5 font-medium">Tổng tiền</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredRecentInvoices.length === 0 ? (
                  <tr>
                    <td colSpan={4} className="py-6 text-center text-xs text-slate-400">
                      Không tìm thấy hóa đơn phù hợp.
                    </td>
                  </tr>
                ) : (
                  filteredRecentInvoices.map((inv) => (
                  <tr key={inv.id} className="hover:bg-slate-50">
                    <td className="py-2.5 font-semibold text-slate-900">
                      {inv.code}
                      <div className="text-[11px] font-normal text-slate-400">
                        {formatDateTime(inv.created_at)}
                      </div>
                    </td>
                    <td className="py-2.5 text-slate-700">{inv.customer_name}</td>
                    <td className="py-2.5 text-xs text-slate-600">
                      {PAYMENT_LABELS[inv.payment_method] || inv.payment_method}
                    </td>
                    <td className="py-2.5 text-right font-semibold text-slate-900 tabular-nums">
                      {formatVND(inv.total_amount)}
                    </td>
                  </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <h3 className="font-semibold text-slate-900 flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 text-amber-600" />
              Hàng sắp hết (cần nhập thêm)
            </h3>
            <button
              onClick={() => onNavigate("products")}
              className="text-xs font-semibold text-teal-700 hover:underline"
            >
              Quản lý kho
            </button>
          </div>
          {data.low_stock_products.length > 0 && (
            <div className="relative mb-3">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={lowStockSearch}
                onChange={(e) => setLowStockSearch(e.target.value)}
                placeholder="Tìm sản phẩm sắp hết theo tên, mã SKU, danh mục..."
                className="w-full pl-8 pr-8 py-1.5 rounded-xl border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-600"
              />
              {lowStockSearch && (
                <button
                  type="button"
                  onClick={() => setLowStockSearch("")}
                  aria-label="Xóa tìm kiếm"
                  className="absolute right-2 top-1/2 -translate-y-1/2 p-0.5 text-slate-400 hover:text-slate-600"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
          )}
          {data.low_stock_products.length === 0 ? (
            <p className="text-sm text-slate-500 py-8 text-center">Tất cả sản phẩm đều đủ định mức tồn kho.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-xs text-slate-500">
                    <th className="text-left pb-2.5 font-medium">Sản phẩm</th>
                    <th className="text-left pb-2.5 font-medium">Danh mục</th>
                    <th className="text-right pb-2.5 font-medium">Tồn / Định mức</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredLowStock.length === 0 ? (
                    <tr>
                      <td colSpan={3} className="py-6 text-center text-xs text-slate-400">
                        Không tìm thấy sản phẩm phù hợp.
                      </td>
                    </tr>
                  ) : (
                    filteredLowStock.map((p) => (
                    <tr key={p.id} className="hover:bg-slate-50">
                      <td className="py-2.5">
                        <div className="font-medium text-slate-900">{p.name}</div>
                        <div className="text-[11px] text-slate-400">{p.sku}</div>
                      </td>
                      <td className="py-2.5 text-xs text-slate-600">{p.category_name}</td>
                      <td className="py-2.5 text-right tabular-nums">
                        <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-50 text-amber-800 border border-amber-200">
                          {p.stock_qty} / {p.min_stock} {p.unit}
                        </span>
                      </td>
                    </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

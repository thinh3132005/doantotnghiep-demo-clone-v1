import { useEffect, useMemo, useState } from "react";
import { FileSpreadsheet, Calendar, TrendingUp, DollarSign, Package, CreditCard, Search, X } from "lucide-react";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from "recharts";
import { apiDownload, apiRequest } from "../api/client";
import type { ReportOverview } from "../types";
import { formatVND, PAYMENT_LABELS } from "../utils/format";
import { useToast } from "../components/Toast";

function isoDaysAgo(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return [d.getFullYear(), String(d.getMonth()+1).padStart(2,"0"), String(d.getDate()).padStart(2,"0")].join("-");
}

export function ReportsPage() {
  const { showToast } = useToast();
  const [dateFrom, setDateFrom] = useState(isoDaysAgo(29));
  const [dateTo, setDateTo] = useState(isoDaysAgo(0));
  const [dateError, setDateError] = useState("");
  const [data, setData] = useState<ReportOverview | null>(null);
  const [exporting, setExporting] = useState(false);
  const [productSearch, setProductSearch] = useState("");

  const filteredTopProducts = useMemo(() => {
    const rows = data?.top_products ?? [];
    const q = productSearch.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter(
      (p) => p.sku.toLowerCase().includes(q) || p.name.toLowerCase().includes(q)
    );
  }, [data, productSearch]);

  const isInvalidDateRange = Boolean(dateFrom && dateTo && dateFrom > dateTo);

  const load = async () => {
    if (dateFrom && dateTo && dateFrom > dateTo) {
      setDateError("Từ ngày không được lớn hơn Đến ngày");
      return;
    }
    setDateError("");
    try {
      const res = await apiRequest<ReportOverview>(
        `/api/reports/overview?date_from=${dateFrom}&date_to=${dateTo}`
      );
      setData(res);
    } catch (err) {
      setDateError(err instanceof Error ? err.message : "Không thể tải báo cáo");
    }
  };

  useEffect(() => {
    load();
  }, [dateFrom, dateTo]);

  const handleExport = async () => {
    if (isInvalidDateRange) {
      showToast("Từ ngày không được lớn hơn Đến ngày", "error");
      return;
    }
    setExporting(true);
    try {
      await apiDownload(
        `/api/reports/export-excel?date_from=${dateFrom}&date_to=${dateTo}`,
        `BaoCao_RetailPro_${dateFrom}_${dateTo}.xlsx`
      );
      showToast("Đã xuất file báo cáo Excel (.xlsx)");
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Xuất Excel thất bại", "error");
    } finally {
      setExporting(false);
    }
  };

  if (!data) {
    return <div className="p-8 text-center text-slate-400">Đang tổng hợp báo cáo...</div>;
  }

  const s = data.summary;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Báo cáo Kinh doanh & Tồn kho</h1>
          <p className="text-sm text-slate-500">
            Phân tích doanh thu thuần, giá vốn, lợi nhuận gộp, công nợ và xuất số liệu Excel nhiều sheet
          </p>
        </div>

        <div className="flex flex-col items-end gap-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <div
              className={`flex items-center gap-2 bg-white border rounded-xl px-3 py-1.5 text-sm ${
                isInvalidDateRange ? "border-rose-400 ring-1 ring-rose-200" : "border-slate-200"
              }`}
            >
              <Calendar className="w-4 h-4 text-slate-400" />
              <input
                type="date"
                aria-label="Từ ngày"
                value={dateFrom}
                max={dateTo || undefined}
                onChange={(e) => {
                  const val = e.target.value;
                  setDateFrom(val);
                  if (val && dateTo && val > dateTo) {
                    setDateError("Từ ngày không được lớn hơn Đến ngày");
                  } else {
                    setDateError("");
                  }
                }}
                className="text-xs font-medium focus:outline-none"
              />
              <span className="text-slate-400">→</span>
              <input
                type="date"
                aria-label="Đến ngày"
                value={dateTo}
                min={dateFrom || undefined}
                onChange={(e) => {
                  const val = e.target.value;
                  setDateTo(val);
                  if (dateFrom && val && dateFrom > val) {
                    setDateError("Từ ngày không được lớn hơn Đến ngày");
                  } else {
                    setDateError("");
                  }
                }}
                className="text-xs font-medium focus:outline-none"
              />
            </div>
            <button
              onClick={handleExport}
              disabled={exporting || isInvalidDateRange}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-700 hover:bg-emerald-800 disabled:opacity-50 text-white text-sm font-semibold shadow-sm"
            >
              <FileSpreadsheet className="w-4 h-4" />
              {exporting ? "Đang xuất..." : "Xuất Excel (.xlsx)"}
            </button>
          </div>
          {dateError && (
            <p role="alert" className="text-xs font-medium text-rose-600">
              {dateError}
            </p>
          )}
        </div>
      </div>

      {/* KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <div className="bg-white rounded-2xl border border-slate-200 p-4">
          <div className="flex items-center justify-between text-xs text-slate-500 font-semibold">
            <span>DOANH THU THUẦN</span>
            <TrendingUp className="w-4 h-4 text-teal-600" />
          </div>
          <p className="mt-2 text-xl font-bold text-slate-900 tabular-nums whitespace-nowrap">{formatVND(s.actual_revenue)}</p>
          <p className="text-xs text-slate-500 mt-1 tabular-nums">
            {s.orders_count} hóa đơn · Giảm giá {formatVND(s.total_discount)}
          </p>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-4">
          <div className="flex items-center justify-between text-xs text-slate-500 font-semibold">
            <span>LỢI NHUẬN GỘP</span>
            <DollarSign className="w-4 h-4 text-emerald-600" />
          </div>
          <p className="mt-2 text-xl font-bold text-emerald-700 tabular-nums whitespace-nowrap">{formatVND(s.gross_profit)}</p>
          <p className="text-xs text-slate-500 mt-1 tabular-nums">
            Biên lãi gộp: <strong>{s.gross_margin == null ? "—" : s.gross_margin + "%"}</strong> · Giá vốn {formatVND(s.total_cogs)}
          </p>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-4">
          <div className="flex items-center justify-between text-xs text-slate-500 font-semibold">
            <span>GIÁ TRỊ TỒN KHO</span>
            <Package className="w-4 h-4 text-indigo-600" />
          </div>
          <p className="mt-2 text-xl font-bold text-slate-900 tabular-nums whitespace-nowrap">{formatVND(s.inventory_value)}</p>
          <p className="text-xs text-slate-500 mt-1 tabular-nums">
            Giá trị bán ước tính: {formatVND(s.retail_value)}
          </p>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-4">
          <div className="flex items-center justify-between text-xs text-slate-500 font-semibold">
            <span>CÔNG NỢ HIỆN HÀNH</span>
            <CreditCard className="w-4 h-4 text-rose-600" />
          </div>
          <p className="mt-2 text-sm font-semibold text-slate-700 tabular-nums">
            Phải thu KH: <span className="text-emerald-700">{formatVND(s.customer_debt)}</span>
          </p>
          <p className="mt-1 text-sm font-semibold text-slate-700 tabular-nums">
            Phải trả NCC:{" "}
            <span className={s.supplier_debt > 0 ? "text-rose-700" : "text-slate-600"}>
              {formatVND(s.supplier_debt)}
            </span>
          </p>
        </div>
      </div>

      <section className="rounded-2xl border border-slate-200 bg-white p-5 space-y-4">
        <h3 className="font-semibold">Trả hàng và hoàn tiền</h3>
        <dl className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {[
            ["Hàng nhận trả", s.returned_value],
            ["Đã hoàn trong kỳ", s.total_refunds],
            ["Chờ hoàn", s.pending_refunds],
            ["Cần đối soát", s.reconcile_refunds],
          ].map(([label, value]) => (
            <div key={label} className="rounded-xl bg-slate-50 p-3">
              <dt className="text-sm text-slate-600">{label}</dt>
              <dd className="text-lg font-bold tabular-nums text-slate-900">{formatVND(Number(value))}</dd>
            </div>
          ))}
        </dl>
        <div className="space-y-1 text-sm text-slate-600">
          <p>Doanh thu thuần = {formatVND(s.gross_revenue)} − {formatVND(s.total_discount)} giảm giá − {formatVND(s.returned_value)} hàng trả.</p>
          <p>Đã giảm giá vốn {formatVND(s.recovered_cost)} cho hàng có thể bán lại. Lợi nhuận gộp bằng doanh thu thuần trừ giá vốn sau điều chỉnh.</p>
          <p>Tiền đã hoàn tính theo ngày xác nhận, kể cả phiếu từ kỳ trước. Chờ hoàn và cần đối soát là trạng thái hiện tại của các phiếu nhận trong kỳ.</p>
          {s.estimated_refund_dates > 0 && <p className="text-amber-800">{s.estimated_refund_dates} phiếu cũ thiếu ngày chi. Tạm tính theo ngày nhận hoặc ngày lập phiếu.</p>}
          {s.missing_return_cost > 0 && <p className="text-rose-700">Lợi nhuận tạm tính. Có {s.missing_return_cost} mục thiếu dữ liệu để hoàn nhập giá vốn.</p>}
        </div>
      </section>

      {/* Chart + Payment breakdown */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <div className="xl:col-span-2 bg-white rounded-2xl border border-slate-200 p-5">
          <h3 className="font-semibold text-slate-900 mb-4">Biểu đồ Doanh thu – Giá vốn – Lợi nhuận theo ngày</h3>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.daily}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#64748b" }} />
                <YAxis tick={{ fontSize: 11, fill: "#64748b" }} tickFormatter={(v) => `${Math.round(v / 1000)}k`} />
                <Tooltip formatter={(val: number) => formatVND(val)} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="revenue" name="Doanh thu" fill="#0f766e" radius={[4, 4, 0, 0]} animationDuration={350} />
                <Bar dataKey="cogs" name="Giá vốn" fill="#94a3b8" radius={[4, 4, 0, 0]} animationDuration={350} />
                <Bar dataKey="profit" name="Lợi nhuận gộp" fill="#0284c7" radius={[4, 4, 0, 0]} animationDuration={350} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-5">
          <h3 className="font-semibold text-slate-900 mb-4">Giá trị hóa đơn theo phương thức trước trả hàng</h3>
          <div className="space-y-3">
            {data.payment_breakdown.map((pm) => {
              const totalPm = data.payment_breakdown.reduce((acc, x) => acc + x.amount, 0) || 1;
              const pct = Math.round((pm.amount / totalPm) * 100);
              return (
                <div key={pm.method} className="space-y-1">
                  <div className="flex justify-between text-xs">
                    <span className="font-medium text-slate-700">{PAYMENT_LABELS[pm.method] || pm.method}</span>
                    <span className="font-semibold text-slate-900 tabular-nums">
                      {formatVND(pm.amount)} ({pct}%)
                    </span>
                  </div>
                  <div className="h-2 rounded-full bg-slate-100 overflow-hidden">
                    <div className="h-full bg-teal-600 rounded-full" style={{ width: `${pct}%` }} />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Top Products Table */}
      <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200 flex flex-wrap items-center justify-between gap-3">
          <h3 className="font-semibold text-slate-900">Top hàng hóa bán chạy trong kỳ</h3>
          <div className="relative w-full sm:w-80">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={productSearch}
              onChange={(e) => setProductSearch(e.target.value)}
              placeholder="Tìm nhanh theo mã SKU hoặc tên sản phẩm..."
              className="w-full pl-9 pr-8 py-1.5 rounded-xl border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-600"
            />
            {productSearch && (
              <button
                type="button"
                onClick={() => setProductSearch("")}
                aria-label="Xóa tìm kiếm"
                className="absolute right-2 top-1/2 -translate-y-1/2 p-0.5 text-slate-400 hover:text-slate-600"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-xs text-slate-500">
                <th className="text-left px-4 py-3 font-semibold">SKU</th>
                <th className="text-left px-4 py-3 font-semibold">Sản phẩm</th>
                <th className="text-right px-4 py-3 font-semibold">SL sau trả</th>
                <th className="text-right px-4 py-3 font-semibold">Doanh thu</th>
                <th className="text-right px-4 py-3 font-semibold">Giá vốn</th>
                <th className="text-right px-4 py-3 font-semibold">Lợi nhuận gộp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredTopProducts.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-sm text-slate-400">
                    Không tìm thấy sản phẩm nào khớp từ khóa.
                  </td>
                </tr>
              ) : (
                filteredTopProducts.map((p) => (
                <tr key={p.sku} className="hover:bg-slate-50">
                  <td className="px-4 py-2.5 font-semibold text-slate-700">{p.sku}</td>
                  <td className="px-4 py-2.5 font-medium text-slate-900">{p.name}</td>
                  <td className="px-4 py-2.5 text-right tabular-nums font-semibold">{p.quantity}</td>
                  <td className="px-4 py-2.5 text-right tabular-nums font-semibold text-slate-900">{formatVND(p.revenue)}</td>
                  <td className="px-4 py-2.5 text-right tabular-nums text-slate-500">{formatVND(p.cogs)}</td>
                  <td className="px-4 py-2.5 text-right tabular-nums font-bold text-emerald-700">{formatVND(p.profit)}</td>
                </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

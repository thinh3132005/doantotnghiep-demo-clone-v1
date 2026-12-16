import { Printer } from "lucide-react";
import type { Invoice } from "../types";
import { useAuth } from "../context/AuthContext";
import { formatDateTime, formatVND, PAYMENT_LABELS } from "../utils/format";
import { Modal } from "./Modal";

interface ReceiptModalProps {
  invoice: Invoice | null;
  onClose: () => void;
}

export function ReceiptModal({ invoice, onClose }: ReceiptModalProps) {
  const { storeInfo } = useAuth();
  if (!invoice) return null;

  return (
    <Modal open={!!invoice} onClose={onClose} title={`Hóa đơn ${invoice.code}`} size="sm">
      <div id="printable-receipt" className="text-sm text-slate-800 space-y-3">
        <div className="text-center border-b border-dashed border-slate-300 pb-3">
          <p className="font-bold text-base text-slate-900">{storeInfo.store_name}</p>
          <p className="text-xs text-slate-500">{storeInfo.store_address}</p>
          <p className="text-xs text-slate-500">ĐT: {storeInfo.store_phone}</p>
          <p className="mt-2 font-bold text-sm uppercase tracking-wide">Hóa đơn bán hàng</p>
          <p className="text-xs text-slate-600">
            Mã: <span className="font-semibold">{invoice.code}</span> · {formatDateTime(invoice.created_at)}
          </p>
        </div>

        <div className="text-xs space-y-1 border-b border-dashed border-slate-300 pb-2">
          <div className="flex justify-between">
            <span className="text-slate-500">Khách hàng:</span>
            <span className="font-medium">{invoice.customer_name}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-500">Thu ngân:</span>
            <span className="font-medium">{invoice.cashier_name}</span>
          </div>
          <div className="flex justify-between gap-2">
            <span className="text-slate-500">Ca bán:</span>
            <span className="text-right">{invoice.shift_label || "Chưa có dữ liệu ca"}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-500">Thanh toán:</span>
            <span className="font-medium">{PAYMENT_LABELS[invoice.payment_method] || invoice.payment_method}</span>
          </div>
        </div>

        <table className="w-full text-xs">
          <thead>
            <tr className="border-b border-slate-200 text-slate-500">
              <th className="text-left py-1.5 font-medium">Hàng hóa</th>
              <th className="text-right py-1.5 font-medium">SL</th>
              <th className="text-right py-1.5 font-medium">Đơn giá</th>
              <th className="text-right py-1.5 font-medium">T.Tiền</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {invoice.items.map((it) => (
              <tr key={it.id}>
                <td className="py-1.5 pr-2">
                  <div className="font-medium text-slate-800">{it.product_name}</div>
                  <div className="text-[11px] text-slate-400">{it.sku}</div>
                </td>
                <td className="py-1.5 text-right tabular-nums">{it.quantity}</td>
                <td className="py-1.5 text-right tabular-nums">{formatVND(it.unit_price)}</td>
                <td className="py-1.5 text-right font-medium tabular-nums">{formatVND(it.line_total)}</td>
              </tr>
            ))}
          </tbody>
        </table>

        <div className="border-t border-dashed border-slate-300 pt-2.5 space-y-1 text-xs tabular-nums">
          <div className="flex justify-between">
            <span className="text-slate-500">Tổng tiền hàng:</span>
            <span>{formatVND(invoice.subtotal)}</span>
          </div>
          {invoice.customer_id && invoice.earned_points != null && invoice.status === "COMPLETED" && (
            <div className="flex justify-between"><span>Điểm tích khi mua</span><span>+{invoice.earned_points}</span></div>
          )}
          {invoice.discount_amount > 0 && (
            <div className="flex justify-between text-amber-700">
              <span>{invoice.redeemed_points ? `Đổi điểm · DIEM${invoice.redeemed_points}` : "Giảm giá:"}</span>
              <span>-{formatVND(invoice.discount_amount)}</span>
            </div>
          )}
          <div className="flex justify-between text-sm font-bold text-slate-900 pt-1">
            <span>Khách cần trả:</span>
            <span>{formatVND(invoice.total_amount)}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-500">Khách thanh toán:</span>
            <span>{formatVND(invoice.paid_amount)}</span>
          </div>
          {invoice.change_amount > 0 && (
            <div className="flex justify-between text-emerald-700">
              <span>Tiền thừa trả khách:</span>
              <span>{formatVND(invoice.change_amount)}</span>
            </div>
          )}
          {invoice.debt_amount > 0 && (
            <div className="flex justify-between text-rose-700 font-medium">
              <span>Ghi công nợ:</span>
              <span>{formatVND(invoice.debt_amount)}</span>
            </div>
          )}
        </div>

        <p className="text-center text-[11px] text-slate-400 pt-2 border-t border-dashed border-slate-200">
          Cảm ơn quý khách và hẹn gặp lại!
        </p>
      </div>

      <div className="mt-5 flex justify-end gap-2">
        <button
          onClick={onClose}
          className="px-4 py-2 rounded-lg border border-slate-200 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          Đóng
        </button>
        <button
          onClick={() => window.print()}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-700 text-white text-sm font-medium hover:bg-teal-800"
        >
          <Printer className="w-4 h-4" />
          In hóa đơn
        </button>
      </div>
    </Modal>
  );
}

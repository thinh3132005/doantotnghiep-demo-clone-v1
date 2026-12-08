export function formatVND(amount: number | undefined | null): string {
  const val = Math.round(amount ?? 0);
  return new Intl.NumberFormat("vi-VN").format(val) + " VNĐ";
}

export function formatNumber(n: number | undefined | null): string {
  return new Intl.NumberFormat("vi-VN").format(n ?? 0);
}

export function formatDateTime(iso: string): string {
  const d = new Date(iso);
  return d.toLocaleString("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export const ROLE_LABELS: Record<string, string> = {
  ADMIN: "Chủ cửa hàng",
  MANAGER: "Quản lý cửa hàng",
  PLANNER: "Nhân viên kế hoạch",
  CASHIER: "Nhân viên bán hàng",
  WAREHOUSE: "Nhân viên kho",
};

export function isStaffUser(user: { role?: string; parent_owner_id?: number | null } | null | undefined): boolean {
  if (!user) return false;
  if (user.parent_owner_id != null) return true;
  return !["ADMIN", "MANAGER"].includes((user.role || "").toUpperCase());
}

export const PAYMENT_LABELS: Record<string, string> = {
  CASH: "Tiền mặt",
  TRANSFER: "Chuyển khoản",
  CARD: "Thẻ ngân hàng",
  DEBT: "Ghi công nợ",
};

export const REFUND_STATUS_LABELS: Record<string, { label: string; color: string }> = {
  PENDING: { label: "Chưa xử lý", color: "bg-amber-50 text-amber-700 border-amber-200" },
  REFUNDED: { label: "Đã hoàn tiền", color: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  RECONCILE: { label: "Cần đối soát", color: "bg-rose-50 text-rose-700 border-rose-200" },
};

export const LEDGER_LABELS: Record<string, { label: string; color: string }> = {
  SALE: { label: "Bán tại quầy", color: "bg-sky-50 text-sky-700 border-sky-200" },
  SALE_CANCEL: { label: "Hủy hóa đơn", color: "bg-amber-50 text-amber-700 border-amber-200" },
  RETURN: { label: "Trả hàng (đạt)", color: "bg-indigo-50 text-indigo-700 border-indigo-200" },
  RETURN_QUARANTINE: { label: "Trả hàng (cách ly)", color: "bg-rose-50 text-rose-700 border-rose-200" },
  PURCHASE: { label: "Nhập kho", color: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  STOCKTAKE: { label: "Kiểm kho", color: "bg-purple-50 text-purple-700 border-purple-200" },
  INIT: { label: "Khởi tạo", color: "bg-slate-100 text-slate-700 border-slate-200" },
};

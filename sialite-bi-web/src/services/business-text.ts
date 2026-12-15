import type {
  QuickNotificationItem,
  SIADashboardPayload,
} from "@/services/smartbi-api";

// Only format generated descriptions. Keep stored messages, identifiers and exports intact.
export function businessText(value: string | null | undefined) {
  const views: Record<string, string> = {
    v_anomalies: "Bất thường",
    v_inventory_daily: "Tồn kho theo ngày",
    v_product_catalog: "Danh mục sản phẩm",
    v_replenishment_proposals: "Đề xuất đặt hàng",
    v_sales_daily: "Bán hàng theo ngày",
  };
  if (value && Object.hasOwn(views, value)) return views[value];
  return (value ?? "")
    .replaceAll(
      "Đồng bộ thời gian thực qua Webhook POS",
      "Nhận cập nhật ngay khi bán hàng",
    )
    .replaceAll("Đồng bộ qua API Kho Trung Tâm", "Đồng bộ với kho trung tâm")
    .replaceAll(
      "Danh mục Sản phẩm (SKU & Tham số)",
      "Danh mục sản phẩm và thông số",
    )
    .replaceAll("Đề xuất Đặt hàng NCC", "Đề xuất đặt hàng với nhà cung cấp")
    .replaceAll(".. Sinh ", ". Tạo ")
    .replaceAll("Dữ liệu File Excel / CSV", "Tệp Excel")
    .replaceAll("SQL View", "bảng dữ liệu")
    .replaceAll("cảnh báo HSD", "cảnh báo hạn sử dụng")
    .replaceAll("vị thế tồn kho", "mục tồn kho")
    .replaceAll("(webhook_test_push)", "(kiểm tra kết nối)")
    .replaceAll(
      "nhóm AX/AY",
      "nhóm doanh thu cao với nhu cầu ổn định hoặc biến động vừa phải",
    )
    .replaceAll("đứt gãy kệ hàng", "hết hàng trên kệ")
    .replaceAll(
      "theo giả định A2 của tài liệu đặc tả",
      "như nhau ở cả hai phương án",
    )
    .replaceAll("Số lượng đặt tối thiểu (MOQ)", "Số lượng đặt tối thiểu")
    .replaceAll("ngưỡng ROP", "mức cần đặt thêm")
    .replaceAll("điểm ROP chuẩn", "ngưỡng đặt thêm")
    .replaceAll("tồn kho tinh gọn JIT", "nhập hàng đúng lúc cần")
    .replaceAll("rà soát tay bởi Planner", "nhân viên kế hoạch kiểm tra")
    .replaceAll("dự báo AI hàng tuần", "dự báo nhu cầu hằng tuần")
    .replaceAll(
      "Kiểm soát MOQ chặt, tránh ôm lô lớn",
      "Kiểm tra số lượng đặt tối thiểu để tránh nhập quá nhiều",
    )
    .replaceAll("Lead Time", "thời gian giao hàng")
    .replaceAll("Bội số đóng gói", "quy cách đóng gói")
    .replaceAll("File Excel", "tệp Excel")
    .replaceAll("Dataset", "bộ dữ liệu")
    .replaceAll("(csv_inventory)", "(tồn kho)")
    .replaceAll("(csv_sales)", "(bán hàng)")
    .replaceAll("ABC/XYZ", "theo doanh thu và nhu cầu")
    .replaceAll("đặt hàng NCC", "đặt hàng với nhà cung cấp")
    .replaceAll("mã OTP", "mã xác nhận")
    .replace(/\bROP\b/g, "ngưỡng đặt thêm")
    .replace(/\bMOQ\b/g, "số lượng đặt tối thiểu")
    .replace(/\bSS\b/g, "tồn dự phòng")
    .replace(/\bDOH\b/g, "số ngày đủ bán")
    .replace(/\bSKU\b/g, "mặt hàng")
    .replace(/\bSL\b/g, "số lượng")
    .replace(/(\d+) đv\b/g, "$1 đơn vị");
}

export function describeNotification(
  item: QuickNotificationItem,
  locations: SIADashboardPayload["meta"]["locations"] = [],
) {
  if (!["STOCKOUT", "LOW_STOCK"].includes(item.alert_type)) {
    return {
      ...item,
      title:
        item.title === "Đã phát hành đơn đặt hàng nhà cung cấp"
          ? "Đã xuất phiếu đặt hàng"
          : item.title,
      message: businessText(item.message),
    };
  }
  // The compact notification endpoint contains the stock snapshot in the message only.
  const ref = item.title.match(/:\s*(.+?) tại (\S+)\s*\(/);
  const info = item.message.match(
    /^(.+) — Tồn hiện tại: ([-\d.]+), Đang về: ([-\d.]+), ROP: ([-\d.]+?)\.(?: |$)/,
  );
  if (!ref || !info)
    return {
      ...item,
      title: businessText(item.title),
      message: businessText(item.message),
    };
  const [, code, store] = ref;
  const [, name, quantity, incoming, limit] = info;
  const place =
    locations.find((s) => s.code === store)?.name || "Cửa hàng " + store;
  const closed = !["NEW", "SEEN"].includes(item.status);
  const days = item.days_until_stockout;
  const forecast =
    Number(quantity) > 0 && days != null && !closed
      ? " · " +
        (days < 1
          ? "Đủ bán dưới một ngày"
          : "Đủ bán khoảng " + days.toLocaleString("vi-VN") + " ngày")
      : "";
  return {
    ...item,
    title:
      (closed
        ? ""
        : Number(quantity) <= 0
          ? "Hết hàng · "
          : "Sắp hết hàng · ") +
      name +
      " · " +
      place,
    message:
      "Mã hàng " +
      code +
      " · " +
      (closed ? "Tồn lúc cảnh báo " : "Tồn kho ") +
      quantity +
      " · Đang về " +
      incoming +
      " · Mức cần đặt thêm " +
      limit +
      forecast,
  };
}

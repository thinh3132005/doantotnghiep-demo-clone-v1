# 16 — Định danh lô nhận hàng của Kho

**Căn cứ:** Đặc tả 0.72, FR-03–05 và FR-14; thiết kế 04 và 13. Tài liệu này chỉ mô tả phần schema đã triển khai, không thay đổi quy trình nhận hàng hay QC.

- `StockLot.id` là mã nội bộ riêng cho từng lô ghi nhận trong một đợt/dòng nhận. `receipt_line_ref` là tham chiếu bắt buộc đến dòng nhận từ hệ thống Kho; mẫu mã tham chiếu thực tế sẽ được xác định khi có phiếu nhận. Hai lần nhận trùng `supplier_lot_code` vẫn có hai ID nội bộ, không tự gộp.
- Lô tham chiếu SKU chuẩn của Bán hàng. Mã lô nhà cung cấp và ngày hết hạn được lưu nếu có; schema không tự tạo giá trị khi thiếu. Việc phân loại lô chờ xử lý/cách ly, điều kiện QC và SKU không quản lý hạn dùng vẫn phải được xử lý ở luồng nhận hàng sau này.
- ID lô không gắn cố định với một điểm tồn, vì một lô có thể được điều chuyển. Số dư theo lô và điểm tồn, FEFO, giao dịch kho và giữ chỗ chưa được thêm trong thay đổi này.
- Chưa mở API hoặc tác vụ nhập lô trực tiếp. Khi bổ sung phiếu nhận, phải kiểm tra tham chiếu dòng nhận, quyền và audit trước khi tạo lô; không coi bản ghi lô đơn lẻ là tồn khả dụng.

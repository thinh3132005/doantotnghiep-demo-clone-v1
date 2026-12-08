# Cảnh báo hạn dùng tại điểm tồn

Quyết định bổ sung của người phụ trách Kho ngày 2026-11-22; cụ thể hóa quản lý lô/FEFO của FR-05, D-02 trong đặc tả v0.73. Không sửa đặc tả chung hoặc danh mục Bán hàng.

## Quy tắc đã xác nhận

- Tính số ngày còn lại từ `StockLot.expires_on` hiệu lực (bao gồm hạn được QC xác minh bổ sung), trừ ngày hiện tại tại `Asia/Ho_Chi_Minh`.
- Mặc định >30: Bình thường; 8–30: Sắp hết hạn; 1–7: Khẩn; 0: Hết hạn hôm nay; âm: Đã hết hạn. Hết hạn hôm nay vẫn là ngày còn hợp lệ theo cơ chế giữ hàng hiện có (`expires_on >= ngày nghiệp vụ`); từ ngày kế tiếp là hết hạn.
- `ExpiryAlertPolicy` ghi cấu hình riêng của Kho theo SKU hoặc mã nhóm chuẩn Bán hàng. Ngưỡng SKU ưu tiên nhóm; thiếu cả hai dùng 30/7 đã được xác nhận. Điều kiện `0 < urgent_days < warning_days`. Phiên bản mới là bản ghi mới, audit giữ người, thời điểm, scope và ngưỡng. Không dùng ngưỡng QC 60/90 ngày cho cảnh báo.
- SKU có chính sách hiệu lực khai báo riêng Không áp dụng hạn dùng không xuất hiện. Lô chưa có ngày hết hạn không suy đoán thành lô hết hạn; dữ liệu thiếu vẫn xử lý qua nhận/QC. Lô có tồn vật lý bằng 0 không xuất hiện.

## API, giao diện và quyền

- `GET /api/inventory/expiry-alerts/`: tính lại theo dữ liệu hiện tại mỗi yêu cầu; lọc `location`, `sku`, `level`, `page`; 50 dòng/trang; trả ngày tính và múi giờ. Không cần tác vụ tạo cảnh báo hoặc bản ghi cảnh báo thủ công.
- Trang `/warehouse/expiry-alerts`: menu Kho, lọc và làm mới, phân trang, SKU/tên/lô/điểm/hạn/ngày còn lại/mức cảnh báo, vật lý/giữ chỗ/cách ly/khả dụng sổ/khả dụng theo hạn, cấu hình hiệu lực trên từng dòng.
- Xem số dư phải có `inventory.view_stock` tại từng điểm; không dùng is_staff/is_superuser để bỏ qua. Tất cả điểm trong bộ lọc là điểm được cấp quyền; yêu cầu mã điểm khác trả 403.
- `POST /api/inventory/expiry-alerts/`: tái sử dụng quyền quản lý cấu hình chính sách Kho hiện có `inventory.qc.configure` tại kho trung tâm; quyền này không tự cấp quyền đọc số dư. Quản lý có thể mở trang cấu hình nhưng không thấy số dư điểm chưa được cấp quyền xem. Cấu hình nhóm bị từ chối khi Bán hàng chưa có mã nhóm chuẩn. Không sửa Product hoặc tạo nhóm tại Kho.
- Cảnh báo không tự cách ly, giải phóng, xóa, hủy hoặc ghi giảm. Khả dụng sổ vẫn là số dư `physical - reserved - quarantined`; `sellable_available` trả 0 cho lô hết hạn để không trình bày số dư đó như lượng có thể bán. Hủy/ghi giảm cần quy trình riêng có quyền.

## Rà soát hợp đồng giữ và bàn giao

- Người dùng đồng ý ngày 2026-11-23: đồng bộ ngày Việt Nam ở kiểm tra tồn/giữ/bàn giao; có lô phân bổ đã quá hạn thì từ chối toàn bộ lần bàn giao với `EXPIRED_LOT`, không đổi lô, không hủy đơn hoặc sửa số dư/giữ chỗ. Bổ sung vào thiết kế hợp đồng 17; kiểm thử kết quả lặp, qua nửa đêm, không xuất một phần. Không sửa mã Bán hàng.

## Giới hạn

- Đây là danh sách tính lại khi tải/lọc/làm mới; chưa có email/SMS/push hoặc tác vụ gửi định kỳ.
- Chưa có nhóm chuẩn trong Product; SKU cấu hình riêng hoạt động, fallback nhóm chờ Bán hàng cung cấp hợp đồng mã nhóm ổn định.

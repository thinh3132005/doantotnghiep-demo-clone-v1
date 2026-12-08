# 15 — Ánh xạ cửa hàng với điểm tồn

**Trạng thái:** Một cửa hàng gắn đúng một điểm tồn do Kho quản lý. Đặc tả v0.74 dùng lại ánh xạ cho giao dịch bán tại quầy.

**Căn cứ:** `docs/specs/00-unified-specification.md` mục 6, FR-02–03, FR-07, FR-15, mục 13.1 và 18.2; thiết kế 02, 04 và 09.

## Hợp đồng mã dùng chung

- Kho sở hữu `Store.code` và `StockLocation.code`. Hai mã có thể khác nhau: mã cửa hàng định danh nơi phục vụ đơn và chuỗi dự báo; mã điểm tồn định danh nơi ghi số dư, giữ chỗ và giao dịch kho. Bán hàng và Phân tích tham chiếu các mã do Kho cấp, không tạo danh mục cửa hàng/điểm tồn riêng.
- Mỗi bản ghi `Store` bắt buộc tham chiếu đúng một `StockLocation`. Một `StockLocation` không thể được gắn cho hai cửa hàng. Quan hệ `OneToOneField` bảo vệ xóa điểm tồn đang được cửa hàng dùng. Điểm tồn kho trung tâm tồn tại độc lập, không tự tạo bản ghi `Store`.
- `Store.code` được cắt khoảng trắng đầu/cuối khi lưu qua model; cơ sở dữ liệu từ chối mã rỗng, khoảng trắng ở hai đầu và mã trùng không phân biệt chữ hoa/thường. Giới hạn 128 ký tự là lựa chọn schema, không quy định mẫu mã nghiệp vụ. Không tự gán mã cửa hàng bằng mã điểm tồn.
- Tại cửa hàng nhân viên đang bán, Bán hàng tham chiếu điểm tồn đã ánh xạ khi tra cứu khả dụng và hoàn tất giao dịch. Phân tích ghép dữ liệu bán và tồn qua cùng ánh xạ.

## Phạm vi và phụ thuộc

- PR chỉ thêm model, migration và kiểm tra ràng buộc. Chưa tạo cửa hàng hoặc điểm tồn mẫu, API cấu hình, đơn hàng, vùng phục vụ, quận/huyện, tọa độ hay dữ liệu tồn. Mã và quan hệ thực tế phải do nhóm cấu hình sau khi có dữ liệu được xác minh.
- Chưa có API thay đổi ánh xạ. Trước khi cho sửa ánh xạ đã được đơn hàng hoặc giao dịch kho tham chiếu, phải thiết kế bảo toàn lịch sử, quyền theo điểm và audit; không âm thầm chuyển đơn/tồn cũ sang điểm khác.
- Cấu hình mã thực tế và kiểm tra ánh xạ ở phía máy chủ trước khi hoàn tất bán. Hợp đồng ở thiết kế 17.

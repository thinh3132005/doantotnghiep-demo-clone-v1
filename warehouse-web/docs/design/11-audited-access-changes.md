# 11 — Audit cho thay đổi quyền và phạm vi điểm

**Trạng thái:** Thiết kế kỹ thuật đề xuất cho nhánh `feat/audited-access-grants`; cần nhóm rà soát trước khi nhập `main`.
**Nguồn nghiệp vụ:** `docs/specs/00-unified-specification.md` phiên bản 0.72, mục 4.3 và 14, FR-02, FR-24–25, D-38, D-43; thiết kế 03 mục 1–2.2 và thiết kế 10. Đặc tả vẫn là nguồn chuẩn.

## Phạm vi PR

- `AuditEntry` ghi thời điểm, người hoặc tác nhân hệ thống, hành động, đối tượng, giá trị trước/sau, lý do, người yêu cầu/người quyết định và điểm tồn khi áp dụng. Bản ghi chỉ được thêm; model và QuerySet không cho sửa/xóa qua ứng dụng. Các khóa tham chiếu được bảo vệ xóa để giữ lịch sử.
- Bốn dịch vụ gán/thu hồi hồ sơ quyền và điểm phụ trách yêu cầu tài khoản đang hoạt động có hồ sơ Quản trị được gán rõ ràng. Mỗi thay đổi và bản ghi audit nằm trong một giao dịch PostgreSQL; lỗi ghi audit hủy thay đổi quyền.
- Dịch vụ từ chối lý do rỗng, hồ sơ không thuộc năm giá trị đã chốt và thao tác gán trùng/thu hồi không tồn tại. Hồ sơ Quản trị không tự cấp quyền nghiệp vụ hoặc phạm vi toàn chuỗi.
- Chưa mở API, Django Admin hay giao diện để thao tác. Chưa nạp tài khoản hoặc phân công mẫu.

## Ranh giới tích hợp

- Việc tạo tài khoản Quản trị đầu tiên là cấu hình triển khai cần được nhóm thống nhất; PR không tự tạo tài khoản hoặc cấp quyền mặc định.
- Khi thêm API, phải dùng dịch vụ có audit, kiểm tra xác thực và phân quyền ở backend. Giá trị lý do và trạng thái trước/sau không được chứa mật khẩu, OTP hoặc bí mật xác thực. Quyền xem nhật ký theo phạm vi sẽ triển khai cùng endpoint đọc, không mở đọc toàn hệ thống mặc định.
- `AuditEntry` là nền kỹ thuật cho các thao tác quan trọng khác; PR này mới ghi tự động bốn thao tác thay đổi quyền/phạm vi. Các phân hệ Bán hàng, Kho và QC phải tích hợp ghi audit riêng cho các luồng đã nêu trong FR-24.
- Định dạng timestamp ở hợp đồng API, danh mục tên hành động liên phân hệ và chính sách lưu lịch sử/triển khai vẫn thuộc thiết kế chi tiết; migration này không tự khóa chúng.

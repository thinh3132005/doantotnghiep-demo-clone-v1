# 14 — Nền quyền thao tác theo hồ sơ và điểm

**Trạng thái:** Thiết kế kỹ thuật cho nhánh `feat/scoped-action-grants`, cụ thể hóa ma trận quyền đã được nhóm xác nhận tại thiết kế 03 mục 1–2.2. Đặc tả `docs/specs/00-unified-specification.md` phiên bản 0.72 là nguồn nghiệp vụ chuẩn; PR này không chốt danh mục thao tác hay nghiệp vụ mới.

## Phạm vi

- `StaffActionGrant` gắn mã thao tác với đúng một `StaffProfileGrant` của một tài khoản. Không có thao tác được cấp mặc định. Mã thao tác được lưu sau khi bỏ khoảng trắng đầu/cuối, không được rỗng, không chứa khoảng trắng và không được trùng trong cùng hồ sơ của tài khoản. Các mã trong test chỉ là dữ liệu kiểm thử, chưa phải danh mục thao tác chính thức.
- Quản trị viên đang hoạt động và đã được gán hồ sơ Quản trị có thể gán/thu hồi mã thao tác bằng dịch vụ có lý do và audit trong cùng giao dịch. Gán thao tác yêu cầu hồ sơ tương ứng đã được cấp. Thu hồi hồ sơ cũng xóa và ghi audit các thao tác thuộc hồ sơ đó, để việc cấp lại hồ sơ không khôi phục quyền cũ ngoài ý muốn.
- `has_action_at_location(user, profile, action_code, location)` chỉ trả đúng khi tài khoản còn hoạt động và có đủ hồ sơ, thao tác trong chính hồ sơ đó, cùng phạm vi điểm tồn. Cờ Django `is_staff`/`is_superuser` không cấp quyền nghiệp vụ. Hàm này là điều kiện cần; API vẫn phải kiểm tra đối tượng thuộc điểm, quyền trên thao tác cụ thể, nguyên tắc khác người lập/người duyệt khi áp dụng, và ghi audit thay đổi.

## Phần còn mở

- Danh mục mã thao tác và ánh xạ từng API sang mã thao tác phải được nhóm rà soát cùng các lát nghiệp vụ. PR chưa cấp quyền, mở endpoint, tạo tài khoản hay phân công thực tế.
- Thao tác không gắn điểm, quyền quản trị tài khoản/cấu hình và quyền xem audit toàn chuỗi cần chính sách riêng. Hàm kiểm tra theo điểm không suy ra quyền toàn hệ thống.
- Cấu hình xác thực, ánh xạ cửa hàng–điểm tồn và các điểm tích hợp khác vẫn theo đặc tả mục 18.2; không được quyết định bởi schema này.

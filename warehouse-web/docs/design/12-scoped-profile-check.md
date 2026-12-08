# 12 — Kiểm tra hồ sơ tại điểm phụ trách

**Trạng thái:** Thiết kế kỹ thuật đề xuất cho nhánh `feat/scoped-access-checks`; cần nhóm rà soát trước khi nhập `main`.
**Nguồn nghiệp vụ:** `docs/specs/00-unified-specification.md` phiên bản 0.72, mục 4.3, FR-12, FR-24–25, D-38, D-43; thiết kế 03 mục 1–2.2 và thiết kế 10–11.

`has_profile_at_location(user, profile, location)` chỉ trả đúng khi tài khoản còn hoạt động, được gán hồ sơ yêu cầu và được gán chính điểm tồn đó. Không suy ra quyền từ cờ Django `is_staff`/`is_superuser`, không suy ra quyền toàn chuỗi và không cấp quyền mặc định.

Đây là một điều kiện cần để dùng trong API nghiệp vụ theo điểm, **chưa phải quyết định cho phép thao tác**. API còn phải kiểm tra thao tác cụ thể được giao, dữ liệu/đối tượng thuộc điểm, người lập khác người duyệt khi áp dụng và audit thay đổi theo ma trận ở thiết kế 03. Các thao tác không gắn với một điểm và quyền xem audit toàn chuỗi cần chính sách riêng; hàm này không xử lý chúng.

Nền gán/thu hồi thao tác có audit và hàm kiểm tra kết hợp hồ sơ–thao tác–điểm được bổ sung ở thiết kế 14. Danh mục mã thao tác cho từng API vẫn cần nhóm rà soát khi triển khai nghiệp vụ.

PR không thêm endpoint, tài khoản, phân công, danh mục thao tác hoặc quy tắc nghiệp vụ mới.

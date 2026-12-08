# 10 — Nền hồ sơ quyền và phạm vi điểm

**Trạng thái:** Thiết kế kỹ thuật đề xuất cho nhánh `feat/shared-access-scopes`; cần nhóm rà soát trước khi nhập `main`.
**Nguồn nghiệp vụ:** `docs/specs/00-unified-specification.md` phiên bản 0.72, mục 4.3, FR-02, FR-12, FR-24–25, D-38, D-43; ma trận đã xác nhận tại thiết kế 03 mục 1–2. Đặc tả vẫn là nguồn chuẩn.

## Phạm vi PR

- `StaffProfileGrant` liên kết một tài khoản Django với một trong năm hồ sơ nội bộ đã chốt: Quản trị, Quản lý, Mua hàng, Vận hành tại điểm, QC. Một tài khoản có thể có nhiều hồ sơ; cùng hồ sơ có thể thuộc nhiều tài khoản. Không gán hồ sơ mặc định.
- `StaffLocationGrant` liên kết tài khoản với mã điểm tồn do Kho sở hữu qua `inventory.StockLocation`. Một tài khoản có thể được gán nhiều điểm; không suy ra phạm vi toàn chuỗi từ việc có tài khoản hoặc hồ sơ Quản trị.
- Cơ sở dữ liệu từ chối hồ sơ ngoài năm giá trị đã chốt và các dòng gán trùng. Điểm tồn đang được gán không thể bị xóa qua quan hệ này.
- Chưa nạp tài khoản hoặc phân công mẫu. PR chưa mở API hay Django Admin để gán/thu hồi quyền, chưa cung cấp bộ kiểm tra thao tác nghiệp vụ.

## Bước tích hợp tiếp theo

- Mọi thao tác gán/thu hồi quyền hoặc phạm vi qua ứng dụng phải do Quản trị viên thực hiện và tạo audit gồm tác nhân, thời điểm, trước/sau, lý do và đối tượng theo FR-24/D-38. Chưa triển khai thao tác đó trong PR này.
- Khi triển khai API, quyền phải xét đồng thời tài khoản, hồ sơ, thao tác và điểm phụ trách; không dùng hồ sơ đơn lẻ như quyền toàn hệ thống. Trường hợp người lập không tự duyệt phải kiểm tra theo từng nghiệp vụ tại thiết kế 03 mục 2.1.
- Cấu hình xác thực, phân công, ánh xạ cửa hàng–điểm tồn và danh mục thao tác được cụ thể hóa trong thiết kế tích hợp.

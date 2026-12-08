# 09 — Nền mã điểm tồn dùng chung

**Trạng thái:** Thiết kế kỹ thuật đề xuất cho nhánh `feat/inventory-stock-location`; cần Bán hàng, Kho và Phân tích rà soát trước khi nhập `main`.
**Nguồn nghiệp vụ:** `docs/specs/00-unified-specification.md` phiên bản 0.72, mục 6, FR-02–03, FR-12, D-07; thiết kế 01 mục 4.1–4.2, thiết kế 04 mục 2 và 3.2. Tài liệu này không thay đổi đặc tả.

## Phạm vi PR

- Kho sở hữu `StockLocation`. Khóa số `id` chỉ dùng cho quan hệ nội bộ; `code` là mã điểm tồn để các phân hệ tham chiếu. PR chưa tạo danh mục điểm tồn ở Bán hàng hoặc Phân tích.
- `code` và `name` là hai trường bắt buộc trong schema đầu. Khi lưu qua model, cắt khoảng trắng đầu/cuối. Cơ sở dữ liệu từ chối giá trị rỗng, chỉ có khoảng trắng hoặc mã có khoảng trắng ở hai đầu. Mã trùng không phân biệt chữ hoa/thường; giữ cách viết đã lưu.
- Giới hạn 128 ký tự cho mã và 255 ký tự cho tên là lựa chọn kỹ thuật của schema đầu, cần đối chiếu dữ liệu điểm tồn thực tế trước khi nhập. Không quy định mẫu ký tự hoặc tiền tố mã.
- Chưa có dữ liệu mẫu, API, quyền tạo/sửa, sổ tồn hay tham chiếu từ đơn hàng. Không thêm mặc định quyền toàn chuỗi.

## Phụ thuộc còn mở

- Quan hệ cửa hàng–điểm tồn do thiết kế 15 quy định. Mã và ánh xạ thực tế cần cấu hình.
- Loại và trạng thái điểm phải theo dữ liệu cấu hình.
- Quyền/phạm vi theo điểm và audit thuộc PR nền dùng chung tiếp theo theo FR-02, FR-12, FR-24–25 và thiết kế 03; thêm API cập nhật điểm tồn phải thực thi các kiểm soát đó.

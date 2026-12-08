# 08 — Hợp đồng SKU và đơn vị cơ sở dùng chung

**Trạng thái:** Quyết định thiết kế kỹ thuật được nhóm chốt ngày 2026-11-02 cho nhánh `feat/shared-sku-catalog`. Chưa có Pull Request và chưa merge vào `main`.
**Nguồn nghiệp vụ:** `docs/specs/00-unified-specification.md` phiên bản 0.72, mục 6, FR-01, D-07 và D-17; từ điển khái niệm tại thiết kế 04 mục 2 và 3.1. Tài liệu này không sửa đặc tả hoặc chốt thay các nội dung nghiệp vụ còn mở.

## 1. Phần kế thừa đặc tả

Bán hàng là nguồn chuẩn duy nhất của danh mục SKU và đơn vị cơ sở. Kho tham chiếu SKU đó khi quản lý tồn/lô, không tạo danh mục sản phẩm song song. Phân tích chỉ đọc mã và dữ liệu cần thiết, không ghi ngược danh mục. Mọi lượng trao đổi giữa ba phân hệ phải ở đơn vị cơ sở của SKU; quy đổi từ đơn vị hiển thị/đặt mua thuộc trách nhiệm Bán hàng trước khi gửi. (FR-01, mục 6, D-07, D-17.)

## 2. Quyết định thiết kế kỹ thuật đã chốt cho nền danh mục

| Nội dung | Quyết định |
|---|---|
| Định danh | `Product` có khóa số nội bộ cho quan hệ trong PostgreSQL. `sku` là mã duy nhất dùng trong hợp đồng liên phân hệ; không dùng khóa số nội bộ làm mã trao đổi. |
| SKU | Cắt khoảng trắng đầu/cuối khi lưu qua model; từ chối mã rỗng/chỉ có khoảng trắng. So sánh trùng không phân biệt chữ hoa/thường; giữ cách viết đã lưu và dùng chính mã đó khi phát dữ liệu. Không tự đặt mẫu ký tự hoặc tiền tố khi chưa có dữ liệu chuẩn. |
| Tên sản phẩm | `Product.name` bắt buộc, không được chỉ có khoảng trắng. |
| Đơn vị cơ sở | Bán hàng quản lý bảng `UnitOfMeasure` gồm mã và tên hiển thị; mã duy nhất không phân biệt chữ hoa/thường, được cắt khoảng trắng đầu/cuối. Mỗi `Product` tham chiếu đúng một đơn vị qua khóa ngoại có bảo vệ xóa khi đang được sử dụng. Kho và Phân tích lấy mã đơn vị từ nguồn này. |
| Giới hạn lưu trữ | SKU tối đa 128 ký tự; tên sản phẩm và tên đơn vị tối đa 255 ký tự; mã đơn vị tối đa 64 ký tự. Đây là giới hạn kỹ thuật của schema đầu, cần đối chiếu nguồn dữ liệu trước khi nhập thật; không phải quy tắc mã nghiệp vụ. |
| Thay đổi mã | PR này không có API sửa SKU hoặc đơn vị cơ sở. Trước khi thêm chức năng sửa khi đã có đơn/tồn/lô tham chiếu, phải thiết kế cách bảo toàn lịch sử và quyền/audit liên quan. |

Model hiện tại có ràng buộc ở PostgreSQL cho mã/tên không rỗng, mã không có khoảng trắng đầu/cuối và tính duy nhất không phân biệt chữ hoa/thường. Nếu dữ liệu nguồn có hai mã chỉ khác chữ hoa/thường, bước nhập phải đối chiếu; không tự gộp hai sản phẩm. `Product.base_unit` là khóa ngoại nội bộ, còn hợp đồng đọc/sự kiện sau này dùng mã `UnitOfMeasure.code`. (FR-01, D-07, D-17.)

## 3. Phạm vi của nhánh này

- Model và migration đầu tiên cho `UnitOfMeasure` và `Product`; chưa nạp dữ liệu đơn vị hoặc SKU mẫu.
- Kiểm tra ràng buộc mã, tên, tính duy nhất và quan hệ đơn vị trên PostgreSQL.
- Chưa có API quản trị danh mục, API công khai, giao dịch Kho, đơn hàng, chuyển đổi đơn vị hoặc pipeline dự báo.

## 4. Thiết kế tiếp theo, chưa biến thành yêu cầu đã chốt

- Danh sách mã đơn vị cụ thể phải dựa trên SKU/dữ liệu được xác minh. Không tự nạp `cái`, `g`, `kg`, `l` hoặc hệ số quy đổi mặc định. **[THIẾT KẾ CHI TIẾT]**
- Độ chính xác số lượng theo SKU và quy tắc/hệ số quy đổi từ đơn vị hiển thị/đặt mua sang đơn vị cơ sở cần được thiết kế trước khi gửi lượng liên phân hệ. (FR-01, D-17; thiết kế 04 mục 1–2.) **[THIẾT KẾ CHI TIẾT]**
- Danh mục, mã vạch, giá bán/khuyến mãi cần nguồn dữ liệu và chính sách trường tương ứng; chưa thêm trong migration này. (Mục 6, D-09; thiết kế 04 mục 3.1.) **[THIẾT KẾ CHI TIẾT]**
- API/sự kiện, xác thực, định dạng thời gian, chính sách sửa SKU/đơn vị đã được tham chiếu và audit khi có thao tác cập nhật cần hoàn thiện ở PR liên quan. (Mục 13.5, 14, 18.2; FR-24, D-38.) **[THIẾT KẾ CHI TIẾT]**

Khi tích hợp, Kho phải tham chiếu `sales.Product` thay vì tự tạo danh mục; Phân tích chỉ đọc `sku` và mã đơn vị theo hợp đồng. PR thay đổi mã, đơn vị hoặc lượng liên phân hệ cần người phụ trách các phân hệ liên quan review. (FR-01, D-07, D-17; thiết kế 06 mục 3–4.)

# Danh mục Web Kho — Giai đoạn 1

Đối chiếu [đặc tả v0.74](../specs/00-unified-specification.md), [phân công liên phân hệ](../design/06-repository-and-integration-workflow.md) và [nền mua hàng](PO_FOUNDATION.md). Giai đoạn này đưa Danh mục Nhà cung cấp vào Web Kho và tái sử dụng danh mục đó khi lập PO.

## Quyền sở hữu và điều hướng

| Dữ liệu | Chủ sở hữu | Phạm vi tại Web Kho |
|---|---|---|
| Nhà cung cấp | Kho | Tra cứu, quản lý hồ sơ và chọn khi lập PO. |
| Kho, điểm tồn, cửa hàng và ánh xạ điểm tồn | Kho | Các luồng hiện có tiếp tục sử dụng định danh chuẩn. Màn quản lý danh mục nằm ngoài giai đoạn 1. |
| Sản phẩm, nhóm hàng, đơn vị cơ sở, thương hiệu, mã vạch và khách hàng | Bán hàng | Kho đọc dữ liệu được cung cấp qua hợp đồng tích hợp. |
| Dữ liệu tổng hợp phân tích | Phân tích | Dùng định danh chuẩn của Kho và Bán hàng cho tổng hợp và đối soát. |

Mở **Kho → Đơn mua hàng → Danh mục** hoặc `/warehouse/purchase-orders#danh-muc`. Giai đoạn 1 dùng duy nhất `SupplierManagement`.

### Bàn giao sidebar cho nhóm phụ trách khung chung

[`App.tsx`](../../frontend/src/App.tsx) đã chuyển cả nhánh đường dẫn `/warehouse/*` vào `InternalApp`. [`InternalApp.tsx`](../../frontend/src/InternalApp.tsx) khai báo route, quyền mở trang, sidebar và nội dung bằng mã trực tiếp. Web Kho hiện chưa có cơ chế đăng ký route hoặc menu độc lập với file này.

1. Trong `InternalApp.tsx`, thêm `catalog` vào kiểu `Page`, ánh xạ `/warehouse/catalog` và `/warehouse/catalog/suppliers` trong `currentPage` trước nhánh mặc định `/warehouse`. Bổ sung `catalog` vào `areaForPage` và nhãn breadcrumb **Kho / Danh mục** trong `pageLabels`.
2. Cùng dùng một hàm kiểm tra tại `canOpenPage` và `Sidebar`: phiên thuộc khu `warehouse` và `session.purchase_actions` có ít nhất một quyền `inventory.purchase.create`, `inventory.purchase.approve`, `inventory.purchase-price.create` hoặc `inventory.purchase-price.approve`. Các quyền này đã có trong `auth_views._purchase_actions`. Backend tiếp tục kiểm tra hồ sơ vai trò và quyền của từng thao tác. Chỉ `inventory.purchase.create` với hồ sơ Mua hàng được chỉnh sửa.
3. Trong `Sidebar`, thêm một `NavLink` cấp ngang **Đơn mua hàng** và **Nhận hàng**, nhãn **Danh mục**, đích `/warehouse/catalog/suppliers` và `active={page === 'catalog'}`. Trong `WorkspaceLayout`, render `<SupplierManagement csrfToken={session.csrf_token} />` cho trang này. Chỉ đưa Nhà cung cấp vào sử dụng.
4. Cùng lúc, bỏ tab Danh mục và phần render `SupplierManagement` trong `PurchaseOrdersPage.tsx`. Chuyển liên kết cũ có hash `#danh-muc` sang route mới khi người dùng có quyền. Kiểm tra truy cập trực tiếp và sidebar với người dùng chỉ xem, người quản lý danh mục và người thiếu quyền.

## Hồ sơ và API

Dùng `inventory.Supplier`, bảng `inventory_supplier`, khóa nội bộ và các liên kết hiện có. Mã nhập được cắt khoảng trắng hai đầu, duy nhất không phân biệt hoa thường. Mã bị khóa khi có đơn mua hoặc phiên bản bảng giá tham chiếu. Trước thời điểm đó có thể sửa mã và nhật ký vẫn theo khóa nội bộ. Thông tin liên hệ và trạng thái tiếp tục chỉnh sửa được với lý do bắt buộc. Ngừng hoạt động giữ nguyên hồ sơ, giá và PO đã tạo. API chỉ có thao tác tạo và cập nhật.

| API hiện có | Hành vi giai đoạn 1 |
|---|---|
| `GET /api/inventory/suppliers/?q=...&status=all&page=1` | Tìm một phần mã hoặc tên, lọc `all/active/inactive`, sắp theo mã và phân trang 20 dòng. Trả `results`, `page`, `pages`, `count`, `can_manage`. Gọi danh sách không tham số vẫn phục vụ màn bảng giá hiện tại. |
| `GET /api/inventory/suppliers/<code>/?history_page=1` | Trả chi tiết, trạng thái khóa mã, mã kiểm tra phiên bản `revision` và trang nhật ký. Mỗi lần đổi có người thao tác, thời điểm, lý do và dữ liệu trước/sau. |
| `POST /api/inventory/suppliers/`, `PUT /api/inventory/suppliers/<code>/` | Tạo hoặc cập nhật hồ sơ, gồm ngừng hoạt động và kích hoạt lại. Trùng mã hoặc đổi mã đã được tham chiếu trả 409. Màn sửa gửi `revision` qua `If-Match`; hồ sơ đã thay đổi trả 412 và giữ bản đang nhập. PUT cũ thiếu `is_active` giữ trạng thái đã lưu. |
| `GET /api/inventory/suppliers/?context=po&q=...&page=1` | Chỉ dành cho quyền lập PO, trả nhà cung cấp đang hoạt động và trường `exact` nếu khớp mã. Tra mã chính xác độc lập với trang gợi ý. |
| `GET /api/inventory/purchase-orders/?supplier_code=...` | Chỉ dành cho quyền lập PO. Trả giá đã duyệt đang có hiệu lực của nhà cung cấp được chọn. Trả 404 nếu nhà cung cấp đã ngừng hoặc không tồn tại. |

Quyền sửa dùng quyền mua hàng cấp chuỗi `inventory.purchase.create` theo nền hiện tại. Nhóm có quyền duyệt PO hoặc có quyền lập/duyệt bảng giá có thể đọc hồ sơ theo kiểm tra quyền hiện có. Tạo PO kiểm tra lại quyền, trạng thái nhà cung cấp, SKU, lượng và bảng giá. API cập nhật hồ sơ và dịch vụ tạo tham chiếu khóa cùng hàng nhà cung cấp trong giao dịch để tránh đổi mã hoặc ngừng hoạt động đồng thời với thao tác tạo.

## Tra cứu trong nghiệp vụ

`CatalogLookup` nhận dữ liệu có mã và tên, hàm nạp trang và hàm hiển thị thông tin phụ tùy danh mục. Mã chính xác chọn bản ghi chuẩn từ máy chủ. Từ khóa một phần hoặc tên hiển thị gợi ý để người dùng chọn bằng chuột hoặc bằng phím mũi tên và Enter. F4 hoặc nút **Tra cứu** mở hộp thoại có tìm kiếm và phân trang; Escape đóng. Khi thay đổi nội dung, component bỏ ngay lựa chọn cũ. Yêu cầu tìm kiếm cũ bị hủy và kết quả đến muộn bị bỏ qua.

Trên PO, lựa chọn hiển thị tên và thông tin liên hệ có sẵn. Khi nội dung tra cứu không còn khớp nhà cung cấp đã chọn, biểu mẫu chặn lập PO và tạm giữ các dòng đang nhập. Chọn lại cùng nhà cung cấp khôi phục các dòng để đối chiếu với giá mới tải. Chọn nhà cung cấp khác xóa các dòng phụ thuộc. Khi API báo nhà cung cấp đã ngừng, giao diện bỏ lựa chọn. Enter trong ô tìm của hộp thoại tra cứu chỉ dùng cho hộp thoại. PO đã tạo vẫn theo luồng duyệt, phát hành, gửi và nhận hàng như trước.

## Bảo toàn chứng từ

| Nguồn hiện tại | Dữ liệu trên PDF |
|---|---|
| PO và dòng PO đã lưu | Mã PO, thời điểm lập/duyệt, ngày giao yêu cầu, ghi chú, FK nhà cung cấp/kho/sản phẩm/phiên bản giá, lượng và đơn giá chốt theo dòng. Thành tiền/tổng được tính từ lượng và giá đó. |
| Danh mục lúc dựng PDF | Mã, tên, người liên hệ, email, điện thoại và địa chỉ nhà cung cấp; mã, tên và địa chỉ kho nhận; mã SKU, tên sản phẩm và tên đơn vị cơ sở. |
| Cấu hình lúc dựng PDF | Tên/địa chỉ bên mua, mã số thuế, điện thoại, email và địa chỉ kho dự phòng. |
| Nhật ký gửi | Có địa chỉ nhận, trạng thái, Message-ID và SHA-256 nếu dựng được tệp. Hash giúp kiểm tra một bản PDF tìm lại được. Hiện lượt gửi không lưu nội dung tệp. |

Nguồn đối chiếu là [bộ dựng PDF](../../backend/inventory/purchase_documents.py), [API PDF](../../backend/inventory/purchase_views.py) và [dịch vụ gửi](../../backend/inventory/purchase_delivery.py). Tải PDF hoặc thử lại một lần gửi thất bại có thể dựng nội dung khác sau thay đổi danh mục, cấu hình hoặc mẫu. **Cần xử lý giới hạn này trước khi mở chỉnh sửa danh mục cho quy trình phát hành PO chính thức.**

### Nhiệm vụ riêng: lưu bản phát hành PO bất biến

1. Giữ **duyệt** là mốc khóa SKU, lượng và giá theo FR-13. Thêm thao tác **Phát hành** có quyền riêng hoặc dùng quyền gửi hiện có sau khi nhóm chốt. Tại lần phát hành hợp lệ đầu tiên của PO đã duyệt, xác minh cấu hình bên mua/kho và đóng băng toàn bộ trường hiển thị. Mốc này có người thao tác, thời điểm, phiên bản và lý do audit. Duyệt không tự gửi hoặc tự phát hành.
2. Lưu một bản phát hành theo PO và phiên bản, gồm dữ liệu đã chốt, phiên bản mẫu, bytes PDF, SHA-256 và người/thời điểm phát hành. Đặt ràng buộc duy nhất cho phiên bản, khóa PO khi phát hành và ghi tệp với metadata trong cùng giao dịch nếu lưu bytes trong PostgreSQL. Khi sử dụng lưu trữ tệp riêng, chỉ công bố phiên bản sau khi tệp có thể đọc và kiểm tra hash thành công. Tải PDF đã phát hành và mọi lượt gửi đính kèm đúng bytes của phiên bản đó.
3. Gắn lần gửi với phiên bản, giữ địa chỉ nhận và Message-ID trên từng lần gửi. Lỗi xác định được có thể thử lại cùng phiên bản. `SENT` và `UNKNOWN` tiếp tục chặn gửi lặp theo cơ chế hiện tại. Nếu nhóm cho phép gửi lại sau đối soát, ghi quyền, lý do và người xác nhận riêng. Thay đổi nội dung cần phiên bản mới có quy trình duyệt/phát hành, giữ bản trước nguyên vẹn.
4. Với PO cũ, nếu tìm được PDF gốc từ thư đã gửi hoặc hồ sơ được xác minh và có nguồn rõ, lưu làm bản lịch sử và đối chiếu hash nếu có. PO đã gửi hoặc không rõ kết quả mà thiếu bản gốc phải hiển thị tình trạng thiếu chứng cứ và chặn dùng bản dựng lại để gửi như bản cũ. PO đã duyệt nhưng chưa phát hành có thể phát hành từ thời điểm hiện tại với người có quyền và audit. Bản dựng lại để tham khảo phải ghi rõ thời điểm dựng và nguồn dữ liệu hiện tại.

## Phối hợp FR-09/FR-10

Tại mốc review, hai worktree cùng HEAD `c10676a` và đều có thay đổi chưa commit. File thay đổi chung là `TASK_PROGRESS.md`. FR-09/FR-10 có thay đổi model Inventory và migration `0031_purchase_replenishment.py`; Danh mục dùng schema đang có. API và UI đề xuất nằm trong `replenishment_*` và `PurchaseReplenishment.tsx` / `ReplenishmentPreviewPage.tsx`; Danh mục sửa API mua hàng và màn lập PO.

Điểm giao nghiệp vụ là FR-09 tính hàng đang về từ PO đã duyệt, phiếu nhận và ngày đến đã xác nhận. Nhà cung cấp ngừng hoạt động chỉ chặn PO mới, nên PO đã duyệt còn hàng đang về vẫn được đưa vào phép tính khi thỏa điều kiện ngày. FR-10 chấp nhận hoặc từ chối đề xuất độc lập với việc lập và duyệt PO. Khi tích hợp, chạy lại hồi quy cả hai phần và kiểm tra PO đã duyệt còn thiếu hàng trong thời hạn nhận khi nhà cung cấp ngừng hoạt động.

Đề xuất tạo và review PR Danh mục trước vì độc lập về schema và phạm vi nhỏ hơn. Nếu đạt review, merge Danh mục trước, sau đó người phụ trách đồng bộ FR-09/FR-10 lên main mới, giữ cả hai mục tiến độ, chạy lại migration và kiểm thử tích hợp trước khi merge FR-09/FR-10. Phiên này chỉ đọc worktree FR-09/FR-10.

## Kiểm chứng

- Django 250/250 trên PostgreSQL 17 cô lập. Django check và kiểm tra migration đạt. Giai đoạn này dùng schema hiện tại.
- Frontend 13/13, lint, TypeScript và build đạt.
- Chrome localhost với PostgreSQL riêng kiểm tra mã chính xác, gợi ý nhiều kết quả, mã không tồn tại, F4 và phân trang, điều hướng bằng bàn phím, xóa giá và lượng khi đổi mã, tạo PO và chọn đúng giá. Kiểm tra tạo nhà cung cấp, mã trùng, lọc và phân trang, khóa mã đã dùng, ngừng/kích hoạt lại, nhật ký và quyền chỉ đọc. PO thử vẫn duyệt được sau khi nhà cung cấp ngừng hoạt động.

### Rà soát ngày 2026-12-08

- Hồi quy Django 253/253 trên PostgreSQL 17 cô lập. Hai phiên tạo cùng mã khác hoa thường và có khoảng trắng chỉ tạo một hồ sơ và một audit. Kiểm tra thêm lưu với phiên bản hồ sơ cũ trả 412, PUT thiếu trạng thái giữ nguyên trạng thái, và quyền quản lý hồ sơ.
- Frontend 13/13, lint, kiểm tra kiểu, build và `git diff --check` đạt. Phiên Chrome của máy không kết nối được công cụ điều khiển, nên dùng trình duyệt tích hợp với PostgreSQL cô lập để kiểm chứng bản sửa.
- Kiểm chứng trên localhost: nhập mã chính xác, tìm tên, mã sai chặn lập PO, chọn lại cùng nhà cung cấp giữ lượng nhập, F4 và chuyển trang, Enter trong hộp tra cứu, chọn nhà cung cấp khác xóa dòng cũ, giữ nháp danh mục qua tab, ngừng hoạt động và ghi nhật ký, quản lý chỉ đọc danh mục và duyệt thành công PO đã lập trước khi nhà cung cấp ngừng.

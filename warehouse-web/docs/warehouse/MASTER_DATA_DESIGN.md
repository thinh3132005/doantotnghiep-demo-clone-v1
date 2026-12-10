# Danh mục Web Kho

## Giai đoạn 3 — Sản phẩm và Đơn vị tính

FR-01 và hợp đồng SKU dùng `sales.Product` (`sales_product`) và `sales.UnitOfMeasure` (`sales_unitofmeasure`) là nguồn chuẩn do Bán hàng sở hữu. PO, bảng giá, lô, dự báo và dòng điều chuyển tham chiếu khóa sản phẩm hiện có. Số dư và sổ biến động tham chiếu sản phẩm qua lô. API Kho trả khóa nội bộ để mở hồ sơ, SKU chuẩn để tham chiếu nghiệp vụ, tên, mã/tên đơn vị cơ sở và bước số lượng. Bước chưa cấu hình được hiển thị riêng. Mã nhóm, thương hiệu, mã vạch và trạng thái SKU chưa có trong nguồn hiện tại. Hệ số quy đổi cần hợp đồng và dữ liệu chuẩn từ Bán hàng.

### Tra cứu và phân quyền

- **Kho → Xem trước thiếu hụt → Danh mục Kho → Sản phẩm / Đơn vị tính**, đường dẫn hiện tại `/warehouse/replenishment#danh-muc`. Nhập mã chính xác để chọn ngay hoặc tìm theo một phần mã/tên và chọn kết quả. F4 và nút **Tra cứu** mở danh sách có phân trang. Danh mục Sản phẩm lọc theo đơn vị cơ sở. Chi tiết Đơn vị tính dẫn tới danh sách sản phẩm dùng đơn vị đó.
- `GET /api/inventory/product-catalog/{products|units}/` hỗ trợ `q`, `page` với tối đa 20 mục mỗi trang, và `unit` theo mã chuẩn cho Sản phẩm. `exact` chỉ có khi mã khớp chính xác không phân biệt hoa thường. `GET /api/inventory/product-catalog/{products|units}/{id}/` trả chi tiết trong cùng phạm vi. Danh mục chung cần `inventory.view_stock` và ít nhất một điểm tồn được giao. API chỉ đọc.
- Bảng giá nhà cung cấp dùng `context=supplier-price` với quyền lập bảng giá cấp chuỗi. Người lập chọn SKU chuẩn, thấy tên và đơn vị. Các thao tác bản nháp, gửi duyệt, xử lý phiên bản và audit tiếp tục dùng API Bảng giá hiện có.
- Lập PO dùng `context=purchase&supplier_code=…` với quyền lập PO. Kết quả chỉ gồm SKU có bước số lượng và phiên bản giá đã duyệt, đang hiệu lực của nhà cung cấp đang hoạt động. API ghi tái kiểm tra nguồn giá, bước số lượng và tham chiếu đề xuất. Đổi nhà cung cấp loại bỏ lựa chọn phụ thuộc khi chọn nhà cung cấp khác. Trình duyệt dùng API phân trang. API PO giữ chế độ trả danh sách giá cũ cho các bên gọi hiện hữu.
- Lập điều chuyển dùng `context=transfer` với quyền lập tại kho trung tâm hiện tại. Tra cứu yêu cầu còn ít nhất một bước số lượng sau bảo vệ nhu cầu và tồn an toàn, tính từ các lô đã giải phóng đáp ứng QC/hạn dùng và lượng khả dụng. Luồng lập từ CatalogLookup gửi thêm `catalog_product_id` để máy chủ kiểm tra cặp SKU/ID, lượng, điểm nguồn/đích và tồn đủ điều kiện lúc lưu. Phiếu nháp không giữ hàng. Lệnh lập nháp hiện hữu vẫn tương thích, và mọi luồng đều tái kiểm tra điều kiện giữ/xuất và FEFO tại bước duyệt/xuất.
- Lịch sử giao dịch dùng `context=history&location=…`, gồm SKU đã có dòng sổ tại điểm được giao, kể cả điểm đã ngừng hoặc SKU chưa có bước số lượng. `context=stock&location=…` tra SKU theo vị thế tồn tại điểm được giao, sẵn cho bộ lọc Xem tồn kho. Giao diện Xem tồn kho hiện nằm trong `StockPage` tại `frontend/src/InternalApp.tsx` nên việc nối component cần nhóm phụ trách khung chung.

### Bàn giao giao diện

Nhóm khung chung đăng ký năm route trong `frontend/src/InternalApp.tsx`, cập nhật nhận diện đường dẫn, `canOpenPage`, `Sidebar` và vùng render. Các mục chỉ hiện khi quyền tương ứng có hiệu lực. Backend vẫn kiểm tra hồ sơ quyền và phạm vi.

| Route đề xuất | Component và quyền |
| --- | --- |
| `/warehouse/catalog/suppliers` | `SupplierManagement`. Đọc với quyền lập/duyệt PO hoặc lập/duyệt bảng giá cấp chuỗi. Quyền lập PO thuộc hồ sơ Mua hàng cho phép quản lý nhà cung cấp. |
| `/warehouse/catalog/locations` | `LocationCatalog`, mở mục Kho và điểm tồn. Đọc theo `inventory.location_catalog.view` hoặc `inventory.view_stock` trong phạm vi được giao. Quyền `create`, `edit`, `status` điều khiển từng thao tác quản lý. |
| `/warehouse/catalog/stores` | `LocationCatalog`, mở mục Cửa hàng. Quyền đọc như điểm tồn. Quyền `map` cho tạo/đổi ánh xạ trong phạm vi được giao, quyền `edit` cho sửa mã chưa bị khóa. |
| `/warehouse/catalog/products` | `ProductCatalog` với `kind="products"`. Chỉ đọc theo `stock_access` và phạm vi điểm. |
| `/warehouse/catalog/units` | `ProductCatalog` với `kind="units"`. Chỉ đọc với cùng điều kiện như Sản phẩm. |

- Khi chuyển giao, thay tab nhúng và liên kết tạm bằng điều hướng tới route chính thức. Giữ `/warehouse/purchase-orders#danh-muc` và `/warehouse/replenishment#danh-muc` làm đường dẫn chuyển hướng theo cùng quyền, để các liên kết cũ vẫn dùng được. Kết nối nút từ chi tiết Đơn vị tính sang route Sản phẩm và giữ bộ lọc mã đơn vị.
- Tại `StockPage` trong `InternalApp.tsx`, nối CatalogLookup theo mã điểm đã nhập vào `context=stock&location=…`. Đổi mã điểm phải bỏ lựa chọn SKU cũ. Khi chạy bộ lọc, tiếp tục gọi `GET /api/inventory/stock/` bằng SKU chuẩn và mã điểm theo cơ chế quyền hiện có.
- Bổ sung thông tin quyền Danh mục trong phiên ở `backend/access_audit/auth_views.py`. Trong `backend/access_audit/views.py` và `frontend/src/AccessPage.tsx`, cho phép Quản trị cấp năm quyền danh mục điểm tồn cho hồ sơ Quản trị/Quản lý, giữ quy trình cấp phạm vi điểm hiện có. Hai danh mục Bán hàng dùng quyền xem tồn hiện có.

| Màn hình cần chuẩn hóa tiếp | Phạm vi tra cứu phù hợp |
| --- | --- |
| Kiểm kê | Lọc trong các lô đã có tại điểm kiểm kê. Mã quan sát của hàng chưa nhận diện vẫn nhập được để đối soát. |
| Nhận hàng và hàng trả | Giữ các dòng PO còn được nhận hoặc dòng giao dịch trả gốc làm nguồn chọn. SKU ngoài chứng từ đi qua hồ sơ sai lệch hiện có. |
| QC và cảnh báo hạn dùng | Tra trong các lô người dùng được xem khi lọc hồ sơ. Tra SKU chuẩn khi cấu hình chính sách. Chờ mã nhóm từ Bán hàng trước khi bổ sung tra cứu nhóm. |
| Dự báo và đề xuất bổ sung | Tra SKU theo phạm vi điểm và nguồn dự báo của từng nghiệp vụ. Giữ hiển thị các trường hợp thiếu cấu hình hoặc thiếu dữ liệu để người dùng biết nguyên nhân. |

## Giai đoạn 2 — Kho, Cửa hàng và điểm tồn

FR-02 dùng lại `inventory.StockLocation`, `inventory.Store`, hai bảng `inventory_stocklocation` và `inventory_store` cùng các khóa nội bộ. Tên và địa chỉ hiển thị theo hồ sơ điểm tồn. Trạng thái trên danh mục Cửa hàng là trạng thái vận hành của điểm tồn liên kết. Trạng thái kinh doanh thuộc hệ thống quản lý cửa hàng khi nhóm có thiết kế riêng.

### Quy trình và API

- Mở **Kho → Xem trước thiếu hụt → Danh mục Kho** hoặc `/warehouse/replenishment#danh-muc` bằng tài khoản có quyền xem tồn. Có hai mục **Kho và điểm tồn**, **Cửa hàng** và liên kết đến màn **Nhà cung cấp** hiện có. Điểm nhận trong màn **Điều chuyển → Lập phiếu** sử dụng CatalogLookup với ngữ cảnh điều chuyển.
- `GET /api/inventory/location-catalog/{locations|stores}/` có tìm kiếm `q`, phân trang `page`, lọc trạng thái `active/inactive` và loại `central/other`. Khi mã khớp chính xác, phản hồi cung cấp `exact` cho CatalogLookup. Ngữ cảnh `transfer` trả điểm cửa hàng đang hoạt động thuộc phạm vi người lập tuyến từ trung tâm. Ngữ cảnh `mapping` trả điểm đang hoạt động, khác trung tâm, chưa gắn cửa hàng và thuộc phạm vi người ánh xạ.
- `GET /api/inventory/location-catalog/{locations|stores}/{id}/?history_page=1` đọc chi tiết và nhật ký. `POST` ở đường dẫn danh sách tạo hồ sơ, `PUT` ở đường dẫn chi tiết cập nhật theo `If-Match`. Mỗi thay đổi lưu lý do, tác nhân, thời điểm và dữ liệu trước/sau. Cập nhật từ hồ sơ đã thay đổi trả 412.
- Quyền Kho `inventory.location_catalog.view/create/edit/status/map` là các grant riêng dưới hồ sơ Quản trị hoặc Quản lý. Quyền xem tồn cho phép đọc trong phạm vi đã giao. Tạo điểm dùng quyền tạo cấp danh mục. Sửa và đổi trạng thái cần quyền thao tác và phạm vi điểm. Tạo hoặc đổi ánh xạ cần quyền ánh xạ tại điểm mới và điểm cũ nếu có. Tạo điểm xong, Quản trị cấp phạm vi qua công cụ Quản lý truy cập hiện có.
- Trong giai đoạn bàn giao, Quản trị cấp hoặc thu hồi các action của danh mục bằng lệnh Kho `configure_location_catalog_access grant|revoke --actor … --user … --profile ADMINISTRATION|MANAGEMENT --action … --reason …`. Lệnh chỉ áp dụng cho action danh mục, yêu cầu hồ sơ tương ứng, cấm tự cấp/thu hồi và không tự thêm phạm vi điểm. Chạy lại cùng trạng thái không tạo audit trùng.
- Menu riêng cần nhóm khung chung đăng ký `/warehouse/catalog/suppliers`, `/warehouse/catalog/locations` và `/warehouse/catalog/stores` tại `frontend/src/InternalApp.tsx` (kiểu trang, nhận diện đường dẫn, `canOpenPage`, `Sidebar`, vùng render). Dùng `SupplierManagement` cho Nhà cung cấp và `LocationCatalog` cho Kho/Cửa hàng. Phối hợp trường phiên tại `backend/access_audit/auth_views.py` để nhận diện quyền danh mục và mở khu Kho. Khi chuyển route cần gỡ điểm nhúng tương ứng trong màn mua hàng và màn xem trước thiếu hụt.
- Giao diện cấp quyền tiếp tục dùng `frontend/src/AccessPage.tsx` và `GET/POST /api/admin/access/`. Nhóm khung chung bổ sung năm action vào danh sách tùy chọn và bảng quyền ghi của `backend/access_audit/views.py` cho hai hồ sơ Quản trị/Quản lý. Phạm vi theo điểm giữ cơ chế cấp hiện có.
- Các đường ghi nghiệp vụ lấy khóa chia sẻ trên điểm có thể ngừng hoạt động. Khi cần khóa bản ghi cửa hàng, lấy khóa cửa hàng trước khóa điểm. Khi ánh xạ chạm hai điểm, khóa theo ID tăng dần và đọc lại hồ sơ trước khi so phiên bản. Nhật ký ánh xạ chỉ hiển thị khi người đọc có phạm vi ở cả điểm cũ và điểm mới.

### Bảo toàn ánh xạ và giao dịch

- Migration `0033_stocklocation_is_active` bổ sung trạng thái mặc định hoạt động cho dữ liệu cũ và ràng buộc kho trung tâm phải hoạt động. Giữ nguyên mã, khóa nội bộ và quan hệ một-một. Dùng lại các ràng buộc duy nhất không phân biệt hoa thường và kiểm tra khoảng trắng hiện có. API khóa mã có tham chiếu nghiệp vụ và mã điểm đã dùng trong ánh xạ. Kho trung tâm giữ vai trò mặc định và chỉ có tối đa một bản ghi, việc thay thế cần quy trình riêng.
- Cửa hàng bắt buộc gắn một điểm tồn hoạt động ngoài trung tâm. Khi tạo/đổi ánh xạ, backend khóa các điểm liên quan, kiểm tra điểm mới chưa có cửa hàng và rà tham chiếu nghiệp vụ của cửa hàng lẫn hai điểm. Bán, giữ hàng, điều chuyển, tồn, dự báo và các chứng từ đã phát sinh giữ ánh xạ lịch sử. Chuyển địa điểm với giao dịch cũ cần thiết kế ánh xạ theo thời gian hiệu lực và phối hợp các hệ thống đã dùng mã.
- Khi ngừng hoạt động, backend giữ nguyên ánh xạ và lịch sử. Kiểm tra số dư, giữ hàng, điều chuyển đang mở, kiểm kê, hồ sơ hàng trả và cam kết bổ sung. Kho trung tâm luôn được bảo vệ vì là điểm bắt buộc cho PO, nhận hàng và QC. Số dư cách ly chặn ngừng ở các điểm khác.
- Giao dịch phát sinh lấy khóa đọc chia sẻ trên điểm trước khi ghi. Thao tác ngừng lấy khóa ghi loại trừ, kiểm tra nghĩa vụ rồi cập nhật trạng thái trong cùng giao dịch. Cổng backend áp dụng khi lập điều chuyển hoặc kiểm kê, xuất bán/giữ hàng, mở hồ sơ trả, nhập dự báo, lập đề xuất và ghi sổ tồn. Đọc lịch sử theo quyền tiếp tục dùng được.

## Giai đoạn 1 — Nhà cung cấp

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

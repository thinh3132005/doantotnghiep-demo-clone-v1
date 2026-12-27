# Đọc danh mục và phiếu đến của cửa hàng

Bản đề nghị cho Kho trên main f1082a9. Các mã, ngày và ID trong ví dụ chỉ minh họa cấu trúc. Không phải dữ liệu cấu hình. POS và Phân tích chưa đổi ứng dụng.

## Phạm vi phát hành

Bản hợp đồng đọc v1 sử dụng URL hiện có của Kho nhóm. Chỉ khi tiến trình thử được cấu hình rõ WAREHOUSE_COUNTER_DISCOVERY=1 lúc nạp URL thì hai GET products và inbound-transfers mới tồn tại. Thiếu hoặc sai giá trị trả 404. Tắt cờ và nạp lại URL để ngừng hai tuyến đọc. Không đổi quyền, bốn tuyến counter cũ, API nhận sẵn có hay đường đọc Phân tích. Không tự bật ở bản 5202 hoặc VPS.

Mốc tài liệu PR #2 1faf398 là đặc tả v0.76 cho ba DB. Không coi các quyền giao diện và ghi chú đối soát nêu trong PR là bằng chứng đã có trên main. Lần xuất và commit hóa đơn POS độc lập. Nếu mất phản hồi sau xuất, truy vấn GET issues/ cùng sale_ref và cặp mã trước khi thử lại. Giữ nguyên đối tượng, dòng, số lượng và mã sự kiện. Không thu tiền, xuất thêm hoặc hoàn tồn tự động. Nếu khác dữ liệu thì dừng đối soát.

| Tác vụ dưới /api/inventory/counter/ | Dữ liệu | Kết quả thành công |
|---|---|---|
| POST availability/ | store_code, stock_location_code và lines gồm line_ref, sku, quantity | 200 với available_quantity_base theo SKU. Không giữ tồn |
| POST issues/ | như trên, thêm event_id và sale_ref | 200 ISSUED, xuất FEFO một lần |
| GET issues/ | cặp mã và sale_ref | 200 kết quả đã lưu |
| POST returns/ | stock_location_code, event_id, sale_ref, return_ref, lines | 200 PENDING_RECEIPT, chưa cộng tồn |
| POST return-receipts/ | stock_location_code, event_id, return_ref, portions, reason | 200, Kho kiểm nhận theo quyền riêng |
| GET returns/ | stock_location_code, return_ref | 200, đối chiếu available_received, quarantined_received, pending, closed_shortage trước hoàn tiền |

POST bán/trả yêu cầu các quyền tương ứng inventory.counter_sale.issue và inventory.counter_return.open ở điểm. Kiểm nhận trả là quyền riêng của Kho. Lỗi 400 sai mẫu, 403 sai quyền, 404 không có kết quả đọc, 409 thiếu tồn hoặc xung đột lệnh. POS hiện chiếu số tồn thành số nguyên, cần chủ POS xử lý bước lẻ trước khi bán mặt hàng có bước lẻ. Không dùng tài khoản tích hợp nhiều điểm để thay việc xác thực người nhận.

## Xác thực và phạm vi

Backend POS dùng ánh xạ chủ cửa hàng đã xác minh trong warehouse_sync.binding. Không tin mã điểm do trình duyệt gửi. GET /api/admin/session/ rồi POST /api/admin/login/ với phiên và CSRF như warehouse_sync._login. Giữ cookie trong backend, lấy CSRF sau đăng nhập cho thao tác ghi. Không gửi thông tin đăng nhập xuống POS frontend hoặc ghi log. Chỉ dùng tài khoản được cấp đúng điểm.

Cả hai GET dưới /api/inventory/counter/ yêu cầu store_code và stock_location_code cùng khớp cửa hàng, điểm đang hoạt động ngoài trung tâm và quyền tại điểm. Kết quả có store_code, stock_location_code, page, pages, results. Đọc hết các trang từ 1, tối đa 20 mục mỗi trang. 400 khi sai tham số, 403 khi thiếu phiên/quyền hoặc cặp không được phép, 404 khi id không có trong phạm vi đã xuất, 405 khi POST vào tuyến đọc đã xác thực. Nếu đọc gặp 409, tải lại. Không dùng phản hồi lỗi làm dữ liệu rỗng. Các GET không giữ tồn, không cấp quyền ghi.

## 1. Tìm sản phẩm trước khi đặt giá ở POS

Cần inventory.view_stock tại điểm. Ví dụ gọi từ backend POS bằng call("products", {**pair, "q": "QC", "page": 1}, read=True).

    GET /api/inventory/counter/products/?store_code=TR-STORE&stock_location_code=QC-OTHER&q=QC&page=1

q tìm chuỗi con trong mã hoặc tên SKU và đơn vị. sku tìm chính xác không phân biệt hoa thường. Cả hai cùng có thì phải khớp cả hai. Đây là danh mục chung Sales, kể cả khi điểm chưa có tồn. Không trả số dư điểm khác hoặc thông tin giá. Một phần tử ví dụ

    {"id":17,"code":"QC-SKU","sku":"QC-SKU","name":"Hàng QC",
     "base_unit":{"id":2,"code":"QC-EA","name":"Cái"},"quantity_step":"1.000000"}

POS cần lưu liên kết mã sku chuẩn theo chủ với sản phẩm POS, giữ nguyên mã và đơn vị khi đặt giá. Không ghép theo tên hoặc coi id DB Kho là ID DB POS. Nếu trùng khác đơn vị, dừng và đối chiếu. quantity_step null có nghĩa chưa được giao dịch số lượng. Dùng số thập phân, không ép lượng lẻ về số nguyên. Không tự kích hoạt bán. SKU không tồn vẫn có thể được tra cứu. Kiểm tồn riêng bằng availability khi bán.

Hiện routers/products.py liệt kê sản phẩm POS trước rồi warehouse_sync.with_stock bổ sung tồn. Chủ Bán hàng cần gọi tra cứu mới và quyết định cơ chế liên kết, giá và bật bán. Hai bảng Product và UnitOfMeasure vẫn thuộc Sales. Không có đăng ký SKU ở bản nhóm. Chức năng đăng ký của 5202 chỉ dành cho DB chạy riêng. Không đồng bộ ngầm hai DB, không quy đổi thùng hoặc dò mã vạch.

## 2. Chờ nhận và đối soát

Cần inventory.transfer.view tại đích. Dùng call("inbound-transfers", pair, read=True) để liệt kê IN_TRANSIT và PARTIAL. Thêm id để xem một phiếu đã xuất, kể cả REVIEW, COMPLETED và CLOSED. Phiếu DRAFT hoặc APPROVED chưa phải hàng đang về. Không dùng việc một phiếu biến mất khỏi trang danh sách để kết luận đã nhận đủ.

    GET /api/inventory/counter/inbound-transfers/?store_code=TR-STORE&stock_location_code=QC-OTHER&id=42

Ví dụ một phần tử sau nhận một phần

    {"id":42,"code":"TR-42","source":"QC-CENTRAL","destination":"QC-OTHER",
     "status":"PARTIAL","dispatched_at":"2026-12-01T03:00:00Z",
     "lines":[{"sku":"QC-SKU","name":"Hàng QC","unit":"QC-EA",
       "expected":"12.000000","dispatched":"12.000000","received":"9.000000",
       "good":"8.000000","quarantined":"1.000000","remaining":"3.000000",
       "closed_shortage":"0.000000","allocations":[
         {"allocation_id":73,"lot_id":14,"lot_code":"LOT-A","expires_on":"2027-03-01",
          "dispatched":"12.000000","received":"9.000000","good":"8.000000",
          "quarantined":"1.000000","remaining":"3.000000","closed_shortage":"0.000000"}]}],
     "discrepancies":[{"kind":"DAMAGE","allocation_id":73,"quantity":"1.000000",
                       "unit":"QC-EA","resolved":false}]}

expected là lượng trên phiếu. dispatched là tổng lượng theo phân bổ lô đã xuất. expires_on có thể null. received gồm good và quarantined tại thời điểm nhận, không phải số dư sau xử lý QC. remaining = dispatched − received − closed_shortage. Báo thiếu chưa duyệt không trừ remaining. Hàng hỏng đã nằm trong received, không cộng lại số sai lệch. Loại EXCESS hoặc WRONG_SKU có thể không có allocation_id. Không tự tăng tồn do sai lệch.

## 3. Xác nhận bằng lệnh nhận hiện hữu của Kho

Mặc định người có quyền nhận thao tác ở Kho. Nếu POS bổ sung màn xác nhận, chủ POS phải kiểm lại ánh xạ, đọc phiếu theo id từ chính cặp của chủ trước khi gửi, đối chiếu đích, SKU, đơn vị, phân bổ, lô và hạn. Chỉ sử dụng phiên người nhận có POINT_OPERATIONS và inventory.transfer.receive tại đích. Chưa có ủy quyền thì dừng ở bước xem. Không dùng tài khoản BI. Không cấp thêm quyền ngầm cho tài khoản thu ngân.

    POST /api/inventory/transfers/
    {"action":"receive","event_id":"rc-42-1",
     "data":{"store_code":"TR-STORE","stock_location_code":"QC-OTHER","transfer_id":42,"code":"RC-42-1","reason":"Kiểm đếm khi nhận",
             "lines":[{"allocation_id":73,"sku":"QC-SKU","unit":"QC-EA","lot_id":14,
                       "lot_code":"LOT-A","expires_on":"2027-03-01","good":"8","damaged":"1"}]}}

Các dòng trả thêm base_unit và quantity_step. Trên phiếu trả thêm receipts gồm id, code, received_at và lines (allocation_id, good, quarantined), discrepancies có id. Dùng ID để đối chiếu thay vì thứ tự mảng. Ví dụ phản hồi lệnh nhận 201 {"action":"receive","id":87,"transfer_id":42}. Đọc lại phiếu 42 và tìm receipts[].id = 87. Tên lô in trên chứng từ là lot_code, mã nội bộ là lot_id. Nếu không có hạn, gửi expires_on bằng null.

Bên POS luôn gửi cả hai mã chính xác như phản hồi cùng các trường nhận diện dòng như ví dụ. Có một trong hai mã thì Kho kiểm lại ánh xạ đang hoạt động, bắt buộc cả cặp, đối chiếu SKU, đơn vị, ID và mã lô, hạn với phân bổ. Thiếu quyền hoặc sai cặp trả 403. Sai thông tin dòng, số lượng hoặc lặp event_id khác nội dung trả 400. Màn Kho cũ không truyền cặp vẫn theo quyền và phân bổ của phiếu. Định danh tác nhân lấy từ phiên đăng nhập, không lấy từ JSON.

Đây là lệnh Kho ngoài tiền tố counter. Không dùng helper tự nối counter cho lệnh này. Gửi cùng phiên, CSRF, Referer và JSON. Lệnh kiểm quyền theo đích thực tế của transfer_id, không nhận cặp cửa hàng làm căn cứ cấp quyền. Nếu dùng chung một tài khoản nhiều điểm, POS phải tự ràng buộc người thao tác với đúng điểm hoặc dùng tài khoản riêng từng điểm. Tài khoản chỉ có quyền xem không thể nhận.

Lượng nhận lần này phải dương, không vượt phần còn lại, đúng bước, không lặp phân bổ. Hết hạn khi nhận thì Kho đưa toàn bộ lượng nhận của lô vào cách ly. Kho ghi nhận và cập nhật tồn trong một giao dịch. 201 trả id phiếu nhận, action và transfer_id. Khi mất phản hồi dùng lại đúng người, event_id và nội dung kể cả mã phiếu. Đổi payload cùng sự kiện bị từ chối. Lần nhận tiếp theo có mã phiếu và sự kiện mới. Đọc lại chi tiết sau ghi. Không gọi nhập POS hoặc cộng sổ lần thứ hai.

### Nhận bù và sai lệch

Ví dụ đã xuất 3, nhận 2 tốt, 0 hỏng. Chưa xác định mất thì giữ PARTIAL, remaining bằng 1. Nhận trễ 1 bằng receive với event_id và code mới, cùng phân bổ. Sau đó COMPLETED, còn 0. Không khai hỏng để cân phiếu.

Khi đã kiểm đếm và có cơ sở kết luận thiếu, báo trên màn Kho hoặc dùng cùng POST transfers với action issue và event_id mới, data gồm transfer_id, allocation_id, kind SHORTAGE, quantity, holding_location, reason. Người khác có inventory.transfer.resolve tại cả hai điểm mới được resolve theo transfer_id, issue_id và reason. Quyết định đóng thiếu giảm đang về, không trừ nguồn lần hai. Sau khi đóng không có lệnh tự mở lại. Nếu đã lập sai lệch thiếu nhưng hàng tới trước khi xử lý thì việc nhận có thể làm lượng báo thiếu vượt lượng chờ. Luồng resolve cũ sẽ chặn, chưa có lệnh rút sai lệch để tự đóng ca này. Không tự xóa, sửa dòng nhận đã ghi, tự hủy sai lệch hay dùng điều chỉnh QC của PO cho phiếu điều chuyển. Cần thống nhất riêng thủ tục xử lý với chủ nghiệp vụ.

## 4. Phân tích và giới hạn

- GET /api/inventory/analytics/stock/?location=QC-OTHER&sku=QC-SKU trả transfer_incoming bằng 3 trong ví dụ. incoming là nguồn đơn mua riêng. analytics/ledger/ ghi một biến động ở đích. analytics/transfers/ giữ quantity bằng 12 cho dòng chứng từ và cần quyền xem cả hai điểm.
- Trong sialite-bi-web/backend/app/services/warehouse_sync_service.py phần đọc điều chuyển và tính in_tr, BI cộng quantity cả phiếu APPROVED, IN_TRANSIT, PARTIAL rồi lấy max với số đang về. Cần chủ BI dùng transfer_incoming theo điểm và SKU cho điều chuyển, không dùng quantity làm lượng chưa nhận, không cộng lại với chính nó. Đối chiếu thêm ánh xạ, phân trang và lỗi nguồn. Không đổi API hay mã BI trong gói này.
- FR-06 yêu cầu hai kho bất kỳ. Hiện chỉ lập từ trung tâm đến điểm cửa hàng đã ánh xạ. Dữ liệu có source khác trung tâm bị từ chối thay vì âm thầm xuất sai nguồn. Mở tuyến khác cần quyết định tuyến từng chiều, kế hoạch bảo vệ nguồn, phạm vi lập, duyệt hai đầu, xuất nguồn, nhận đích và sửa phần khóa nguồn đang chọn trung tâm. Không dùng API đọc để mở tuyến.
- Xem trước mua bổ sung theo REPLENISHMENT_DESIGN.md giới hạn nguồn giả lập có nhãn. Nếu bộ chọn đang lấy operational thì chặn với MISSING_FORECAST, không chuyển ngầm sang nguồn cũ. Không đổi luồng dự báo vận hành. M5 chỉ nghiên cứu. Chỉ dùng dữ liệu POS hoàn tất đã xác minh độ phủ khi nghiệm thu vận hành riêng.

## Đề xuất cập nhật hợp đồng ngày 27/12/2026

Hai bên đã đồng ý về nghiệp vụ để Kho quản lý mã SKU, tên, đơn vị cơ sở và bước số lượng. Bán hàng dùng lại đúng mã và phụ trách giá bán, trạng thái bán. Đề nghị cập nhật đặc tả chung sau khi nhóm duyệt. Chưa chuyển bảng, mở quyền đăng ký SKU trên máy chủ nhóm hay thay đổi API đang chạy.

- POS tra GET /api/inventory/counter/products/ với store_code, stock_location_code, q và page. SKU dùng chung không tự bật bán. POS hiện hỏi khả dụng với lượng 1 và ép int khi đọc số dư. Trước khi hỗ trợ bước khác 1 cần dùng quantity_step và giữ số thập phân chính xác.
- POS tra GET /api/inventory/counter/inbound-transfers/ theo cùng cặp mã, thêm id để xem lô. Khi nhận dùng POST /api/inventory/transfers/ với action receive theo mẫu ở trên. Kho ghi tồn một lần. Giữ nguyên event_id, mã phiếu và nội dung khi thử lại. Lần nhận bổ sung dùng mã mới.
- Đề xuất trước mắt mở màn nhận của Kho qua HTTPS để từng nhân viên đăng nhập Kho bằng tài khoản riêng, xác thực phiên và CSRF. Máy chủ kiểm tra tài khoản đang hoạt động, inventory.transfer.receive tại đúng điểm đích và quan hệ cửa hàng–điểm–phiếu. Lấy tác nhân từ phiên. Không tin tên người nhận do POS gửi. Nếu nhận trực tiếp trong POS, hai bên cần thống nhất định danh liên kết từng nhân viên, giới hạn điểm và quyền, thời hạn và thu hồi trước khi bật. Không chia sẻ tài khoản quản lý.
- Dự báo đi chiều ngược lại. Đề nghị Bán hàng cung cấp bản xuất riêng theo hợp đồng import_counter_demand hoặc phiên bản tương thích của GET /api/integration/v074/completed-sales qua HTTPS có quyền chỉ đọc. Tuyến hiện có yêu cầu chủ cửa hàng và chưa đáp ứng hợp đồng. Cần snapshot_version, cutoff, covered_from, covered_through, pairs, coverage và rows. Xác nhận ít nhất 28 ngày kinh doanh đã khóa đến ngày chốt, đầy đủ từng SKU–cửa hàng–điểm, kể cả ngày không bán. Dòng bán hoàn tất cần sale_ref, line_ref, SKU, cửa hàng, lượng cơ sở và completed_at có độ lệch múi giờ. Không suy diễn ngày từ created_at thiếu múi giờ. Loại dữ liệu cá nhân. Thiếu xác nhận độ phủ thì dừng nhập.

Đối chiếu main f1082a9, retail-pos-web/backend/app/routers/invoices.py, export_v074_completed_sales. Đề nghị giữ API cũ, bổ sung phiên bản có phạm vi chỉ đọc từng cửa hàng. Cần ánh xạ POS_* sang mã cửa hàng đã xác nhận, tránh tự đoán theo tên. pairs hiện chỉ lấy dòng bán. Cần khai báo cả cặp theo dõi không phát sinh và coverage đầy đủ. Xác nhận thời điểm hoàn tất, thay vì gắn múi giờ cho created_at chưa xác định. Dùng khoảng nửa mở theo ngày kinh doanh để không bỏ sót phần giây cuối ngày. Chỉ xuất ngày đã chốt, có phiên bản mới khi điều chỉnh nguồn. Không chuyển giá hoặc phương thức thanh toán cho tác vụ dự báo.

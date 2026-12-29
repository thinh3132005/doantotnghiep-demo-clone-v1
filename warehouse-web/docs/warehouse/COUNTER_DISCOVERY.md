# Đọc danh mục và phiếu đến của cửa hàng

Ứng viên Kho kế tiếp b3bb26a, chưa phát hành. Các mã, ngày và ID trong ví dụ chỉ minh họa cấu trúc. Không phải dữ liệu cấu hình. POS và Phân tích chưa đổi ứng dụng.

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

Khi đã kiểm đếm và có cơ sở kết luận thiếu, báo trên màn Kho hoặc dùng cùng POST transfers với action issue và event_id mới, data gồm transfer_id, allocation_id, kind SHORTAGE, quantity, holding_location, reason. Người khác có inventory.transfer.resolve tại cả hai điểm mới được resolve theo transfer_id, issue_id và reason. Quyết định đóng thiếu giảm đang về, không trừ nguồn lần hai. Sau khi đóng không có lệnh tự mở lại. Nếu hàng bù tới trước khi đóng thiếu, nhận thực tế bằng lệnh receive riêng. Khi đã nhận đủ, phiếu có thể còn REVIEW. Người có quyền xử lý ở cả hai điểm và khác người ghi sai lệch mở chi tiết GET /api/inventory/transfers/?id=42, xem transfer.issues[].late_receipts. Chỉ khi có đúng một sai lệch thiếu trên phân bổ, chưa đóng thiếu và tổng nhận sau thời điểm ghi thiếu bằng lượng thiếu, mới gửi đúng tập mã phiếu nhận đó. Ví dụ thử nghiệm

    POST /api/inventory/transfers/
    {"action":"resolve","event_id":"verify-late-42","data":{"transfer_id":42,"issue_id":7,
     "disposition":"RECEIVED_LATE","receipt_ids":[18],"reason":"Đã đối chiếu phiếu nhận bổ sung"}}

Kho kiểm lại dưới khóa, lưu căn cứ đối chiếu và lịch sử, không ghi tồn thêm. Thiếu căn cứ, nhận bù chưa đủ hay không xác định duy nhất thì giữ sai lệch để người có quyền rà soát. Không dùng quyết định đóng thiếu cho hàng đã nhận.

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

## 5. Bàn giao kiểm thử phía Kho

Trên bản sao sạch chỉ chứa mã nguồn, dùng môi trường Python có các thư viện backend và Docker Desktop Windows với ảnh postgres:17 đã có sẵn. Từ warehouse-web chạy

    python scripts/check_counter_partner.py

Bài thử dùng container tạm, cổng loopback ngẫu nhiên, dữ liệu trong bộ nhớ và CSDL test do Django tạo. Script từ chối bản có tệp .env, không bật tuyến discovery của máy chủ đang chạy. Tài khoản, mật khẩu ngẫu nhiên và số liệu chỉ tồn tại trong lần thử. Xem inventory/test_partner_contract.py để mô phỏng phía POS. Django Client kiểm tra HTTPS theo ngữ cảnh yêu cầu, phiên đăng nhập và CSRF. Cần kiểm chứng thêm chứng thư TLS, proxy, chính sách cookie và trình duyệt POS ở môi trường tích hợp riêng.

### Người nhận và quyền

1. Nhân viên nhận dùng tài khoản Kho riêng. Ánh xạ duy nhất nhân viên POS tới tài khoản Kho phải được phê duyệt khi tích hợp định danh. Trước khi có liên kết này, chuyển người nhận sang màn Kho đăng nhập cá nhân. Không dùng tài khoản xuất bán hoặc tài khoản quản lý chung thay người nhận.
2. Phiên Kho lấy CSRF từ GET /api/admin/session/, đăng nhập qua POST /api/admin/login/ với CSRF và cùng phiên. Sau đăng nhập dùng CSRF đã xoay cho POST, Origin/Referer phải phù hợp. Không chuyển mật khẩu hay cookie qua URL. Người nhận cần inventory.transfer.view và inventory.transfer.receive tại đích, tra SKU cần quyền xem tồn.
3. Server lấy người nhận từ phiên. POST receive từ chối actor, actor_id, user_id, received_by, received_by_id do bên gọi gán. Mã cửa hàng và điểm phải đúng ánh xạ phía máy chủ. Lỗi 403 khi thiếu phiên, CSRF hoặc quyền. Khi bị từ chối không chuyển sang tài khoản quyền cao hơn.
4. Lệnh nhận trả 201 gồm id, transfer_id, action. Khi chưa rõ kết quả hãy đọc chi tiết gồm receipts trước, giữ nguyên nhân viên, event_id, mã phiếu và nội dung để thử lại. Hai người dùng khác nhau không chia sẻ khóa lặp. Không tạo mã mới để né xung đột. Lần giao bổ sung độc lập mới dùng event_id và mã phiếu khác.

Ví dụ GET trên máy thử HTTPS do nhóm kiểm soát, thay host và đường dẫn tệp phiên thử do nhân viên đăng nhập hợp lệ. Không dùng dữ liệu thật, không in cookie, không bỏ kiểm tra TLS.

    curl --fail --silent --show-error --cookie "<protected-test-cookie-file>" "https://warehouse-test.invalid/api/inventory/counter/products/?store_code=TR-STORE&stock_location_code=QC-OTHER&q=QC&page=1"

### Bán, trả và đối soát

Dùng SKU chuẩn, lượng truyền dưới dạng chuỗi thập phân theo đơn vị cơ sở. Kiểm tra khả dụng không giữ hàng. Ví dụ dữ liệu thử cho POST /api/inventory/counter/availability/

    {"store_code":"SHOP","stock_location_code":"C-P1","lines":[{"line_ref":"L","sku":"COUNTER","quantity":"2.1"}]}

Với bước 0.1 và khả dụng 4, can_fulfill là true. POST issues/ thêm sale_ref và event_id. Kết quả ISSUED có lines[].allocations theo FEFO, tồn sau xuất còn 1.9. Khi mất phản hồi, GET issues/ theo đúng cặp mã và sale_ref. Nếu đã xuất mà chưa có hóa đơn, giữ yêu cầu chờ đối soát, không thu thêm hay tự hoàn. Không có giao dịch nguyên tử xuyên hai CSDL.

POST returns/ gửi event_id, sale_ref, return_ref, stock_location_code và lines tham chiếu dòng gốc. PENDING_RECEIPT chưa cộng tồn. Kho kiểm nhận qua return-receipts/ theo quyền riêng. POS đọc GET returns/ với stock_location_code và return_ref. Ca thử nhận trả đạt 0.1 đưa tồn trở lại 2 đúng một lần. Với bước 2, probe 1 trả 400. POS cần dùng đúng bước hoặc lượng cần bán và giữ số thập phân từ API tới giao diện, không ép int. Nếu bước chưa được cấu hình thì dừng thao tác yêu cầu số lượng.

### Tệp do Bán hàng xác nhận

Đây là hợp đồng đề nghị cho tệp ngoại tuyến được hai bên kiểm soát. Không có tác vụ tự lấy dữ liệu hay endpoint ghi lịch sử công khai. Chỉ người vận hành được ủy quyền nhập bản xuất đáng tin đã kiểm nguồn và phạm vi. Cờ complete tự khai không chứng minh tính xác thực của tệp. Từ backend, trong môi trường thử riêng đã kiểm đích, dùng python manage.py import_counter_demand <đường-dẫn-tệp-đã-xác-minh>. Ví dụ cấu trúc tệp thử

    {
      "contract_version":"warehouse-counter-demand/1",
      "business_timezone":"Asia/Ho_Chi_Minh",
      "snapshot_version":"fixture-shop-20261201-r1",
      "cutoff":"2026-12-01","covered_from":"2026-11-04","covered_through":"2026-12-01",
      "pairs":[{"sku":"COUNTER","store_code":"SHOP"}],
      "coverage":[{"sku":"COUNTER","store_code":"SHOP","location":"C-P1","unit":"EA",
        "quantity_step":"1","source":"sales-counter","complete":true,"from":"2026-11-04","through":"2026-12-01"}],
      "rows":[{"kind":"sale","status":"COMPLETED","sale_ref":"S","line_ref":"L1","sku":"COUNTER",
        "store_code":"SHOP","quantity":"56","completed_at":"2026-11-04T00:00:00+07:00"}]
    }

- Chỉ gửi trường trong mẫu. Dùng số lượng theo unit đã chốt trong coverage, mỗi cặp một khai báo khớp điểm đang hoạt động và SKU chuẩn. Mã dòng và giao dịch phải duy nhất theo cặp sale_ref, line_ref trong toàn tệp. Không kèm thông tin nhân viên, khách hàng, thanh toán hoặc giá.
- Kỳ phải có ít nhất 28 ngày đã khóa, kết thúc ở cutoff trước ngày kinh doanh hiện tại. Khai báo cả các cặp có số bán bằng 0. Chỉ khi đã xác nhận đủ độ phủ mới tính ngày không phát sinh là 0. Thiếu xác nhận, sai đơn vị, sai bước, trùng dòng, khác ánh xạ hoặc thời điểm không có múi giờ thì từ chối. Cùng phiên bản và ngày chốt, cùng dữ liệu hợp lệ trả lần chạy cũ. Khi thay đổi nguồn phải phát hành phiên bản mới.
- GET /api/inventory/demand-forecasts/?store=SHOP&sku=COUNTER hiển thị lần chạy trong phạm vi. Thêm id để xem 30 ngày. Mẫu trên cho trung bình 2 mỗi ngày và tổng 7/14/30 ngày là 14/28/60. GET /api/inventory/replenishment/preview/?store=SHOP&sku=COUNTER dùng chính sách tại điểm để giải thích lượng thiếu. Cần kỳ dự báo còn bao phủ cửa sổ giao. Hàng đang về chỉ tính phần chưa nhận đủ điều kiện về ngày tới và hạn dùng. Không tự duyệt hoặc ghi tồn.
- Dữ liệu M5 và Poisson chỉ dành cho nghiên cứu. Nguồn vận hành dùng daily-mean-28d-v1 với chứng cứ POS. Lần cũ không có chứng cứ được đánh dấu chưa xác minh. Tuyến AI thử nghiệm không tạo số bán từ sổ tồn, trả MISSING_FORECAST khi chưa có mô hình vận hành. Không dùng đề xuất mô phỏng để tạo chứng từ thật. Khi chuyển bản phải rà các đề xuất cũ bị chặn trước khi phát hành, không sửa lịch sử.

### Điều kiện kiểm thử cùng POS

Chủ POS đối chiếu SKU, đơn vị, cửa hàng, quyền từng người và thời điểm hoàn tất. Chạy trên hệ thống thử riêng với TLS, thử ngắt kết nối sau khi xuất, đọc lại và đối soát hóa đơn. Kiểm tra nhận bổ sung và hai yêu cầu đồng thời, số dư hai đầu và số lần ghi sổ. Kiểm mẫu có ngày bán bằng 0 và ngày thiếu xác nhận riêng biệt. Chỉ sau đó mới xem xét bật cờ và triển khai theo phê duyệt.

## Bản ghép 5202

- Trang /warehouse/catalog/products dùng phiên cá nhân kèm CSRF. Khi cấu hình đích và quyền hợp lệ, POST /api/inventory/registration/products/ nhận code, name, quantity_step và đúng một trong base_unit_id hoặc base_unit_name. Tạo SKU và đơn vị cùng giao dịch, trả 201. Xung đột trả 409, sai dữ liệu 400, thiếu quyền 403, tắt tuyến 404. Đây là thao tác nội bộ Kho. Đầu đọc đối tác vẫn theo WAREHOUSE_COUNTER_DISCOVERY.
- Kết quả dự báo mới giữ 28 ngày lịch sử và kiểm chứng đồng thời mã điểm, đơn vị, bước, ngày và chuỗi dự báo. Dấu kiểm tra cũ thiếu thông tin sẽ được coi là chưa xác minh. Giữ hồ sơ cũ để tra cứu và yêu cầu ảnh chụp POS đầy đủ với phiên bản mới trước khi đề xuất. Không tự ghi lại dấu xác minh.
- Giao diện dùng đăng nhập theo tên tài khoản như 5202. Màn quản trị Kho dành cho hồ sơ Kho mới. API quản trị cũ phân tách riêng. Tạo cửa hàng yêu cầu hồ sơ, nhà cung cấp mới yêu cầu thông tin liên hệ theo biểu mẫu 5202. Nhóm cần rà các máy khách cũ chỉ gửi ánh xạ hoặc email đăng nhập.

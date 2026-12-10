# Tích hợp Kho với bán tại quầy và Phân tích

## Phạm vi và ranh giới

Đặc tả v0.74 và thiết kế 17 đã vào `main` qua PR #43. Worktree triển khai này tách từ `main` tại `8eb1a0f` và đã đồng bộ với `main` sau PR #41 và #43. PR #41 đưa luồng đề xuất điều chuyển theo dự báo vào `main`.

| Mảng Kho hiện có | Phạm vi thay đổi |
|---|---|
| Nhà cung cấp, bảng giá, PO, nhận hàng, QC | Tiếp tục vận hành. Nhà cung cấp vẫn giao vào kho trung tâm. |
| Tồn, sổ, lô, giữ, kiểm kê, điều chỉnh, cảnh báo hạn | Tái sử dụng sổ, FEFO, khóa và kiểm soát tồn. |
| Điều chuyển và màn vận hành Kho | Tiếp tục vận hành theo nguồn, đang vận chuyển nội bộ và đích. |
| Xuất bán | Lệnh mới xuất thẳng tại điểm bán, không dùng giữ chờ VNPAY hoặc bàn giao giao vận. |
| Hàng trả | UI Kho xử lý trả tại quầy. Hồ sơ giao thất bại cũ tra cứu qua `workflow=legacy`. |
| Dự báo và bổ sung | Nguồn bán tại quầy có bộ nhập riêng. M5, dữ liệu giả lập và tính lượng đề xuất trên PR #41 có vòng đời riêng. |
| Phân tích | Kho cung cấp mặt đọc phân quyền. Báo cáo và dashboard Phân tích thuộc web riêng. |

## Bán hàng gọi Kho

### Luồng đồng bộ trong cùng PostgreSQL

Bán hàng xác thực nhân viên và khóa giao dịch nháp. Gọi `inventory.counter_sales.issue_counter_sale` trong cùng giao dịch PostgreSQL với việc lưu hoàn tất bán. Phát sự kiện bán hoàn tất sau commit. Nếu Kho báo thiếu hoặc ghi thất bại, rollback cả giao dịch. Phía Kho cấp `inventory.counter_sale.issue` cho hồ sơ Vận hành tại điểm cùng phạm vi điểm. Tác nhân phải là tài khoản đang hoạt động. Cơ chế gán quyền mới trên màn quản trị dùng chung cần người phụ trách tích hợp thao tác.

Tham số gồm `event_id`, `sale_ref` duy nhất trong nguồn Bán hàng, `store_code`, `stock_location_code` và danh sách `line_ref`, `sku`, `quantity` theo đơn vị cơ sở. Lượng gửi là chuỗi thập phân. Kiểm tra khả dụng là ảnh xem trước. Khi xuất, Kho khóa số dư theo thứ tự khóa chính, chọn lô FEFO và kiểm tra đủ giỏ trước khi ghi. Tồn đang giữ, tồn cách ly và lô quá hạn không dùng để bán. Kết quả chứa dòng, lô, lượng và mã giao dịch để đối soát.

### HTTP và đối soát

Bộ tuyến thuộc Kho `inventory.counter_integration_urls` dự kiến gắn dưới `/api/inventory/counter/`. **Cả bốn đường dẫn bên dưới chỉ được đăng ký và gọi trong URLConf kiểm thử.** URLConf chung hiện chưa gắn. Đường dẫn `/api/inventory/delivery-returns/` đã đăng ký trong web hiện tại và UI Kho dùng để xem, nhận trả và tra cứu lịch sử. Xác thực kiểm thử dùng phiên Django và CSRF. Xác thực liên web chính thức và kết nối với hai web thật còn chờ tích hợp.

Các tuyến `counter/` trả HTTP 200 khi thành công, kể cả khi phát lại kết quả đã ghi. Thao tác thực nhận qua đường dẫn vận hành `delivery-returns/` trả HTTP 201. Trang dự báo Kho đang dùng đường dẫn đã gắn `GET /api/inventory/demand-forecasts/`.

| Thao tác | Hợp đồng |
|---|---|
| `POST availability/` | Đọc đủ/thiếu từng SKU và toàn giỏ. |
| `POST issues/` | Ghi xuất toàn giỏ, chỉ dùng trong môi trường đã thống nhất cơ chế hoàn tất liên phân hệ. |
| `GET issues/?sale_ref=…&store_code=…&stock_location_code=…` | Đọc lại kết quả xuất đã commit tại điểm có quyền. |
| `POST returns/` | Mở hồ sơ trả đã được Bán hàng chấp thuận, tham chiếu `return_ref`, `sale_ref`, điểm nhận và dòng bán. |
| `GET returns/?return_ref=…&stock_location_code=…` | Đọc kết quả thực nhận và đóng thiếu để Bán hàng đối soát. Yêu cầu `inventory.counter_return.open` tại điểm. |
| `POST return-receipts/` | Thực nhận và kiểm tra các phần hàng theo cặp `line_ref`–`lot_id`. UI Kho dùng cùng dịch vụ qua đường dẫn đã có. |

#### Ví dụ yêu cầu và phản hồi

| API | Trường bắt buộc | Phản hồi thành công |
|---|---|---|
| `POST availability/` | `store_code`, `stock_location_code`, `lines` | `store_code`, `stock_location_code`, `can_fulfill`, `lines[] {sku, requested_quantity_base, available_quantity_base, sufficient}` |
| `POST issues/` | Trường của availability cộng `event_id`, `sale_ref` | `status=ISSUED`, mã bán/cửa hàng/điểm tồn, ID nội bộ, `issued_at`, `lines[] {line_ref, sku, product_id, quantity, allocations[] {lot_id, quantity}}` |
| `GET issues/` | Query `sale_ref`, `store_code`, `stock_location_code` | Kết quả xuất đã commit, cùng cấu trúc với POST |
| `POST returns/` | `event_id`, `return_ref`, `sale_ref`, `stock_location_code`, `lines` | `status=PENDING_RECEIPT`, các mã tham chiếu, điểm nhận và dòng yêu cầu trả |
| `GET returns/` | Query `return_ref`, `stock_location_code` | Mã hồ sơ, mã giao dịch bán, điểm nhận, `receipts[] {event_id, received_at}` và kết quả đối soát theo dòng. |
| `POST return-receipts/` | `event_id`, `return_ref`, `stock_location_code`, `reason`, `portions` | `receipt_id`, `received_at`, `portions` có cờ `quarantined`, `pending` theo `line_ref` |

Mỗi dòng có `line_ref`, `sku`, `quantity`. `line_ref` duy nhất trong giao dịch. Mỗi phần nhận trả có `line_ref`, `lot_id` là số nguyên dương, `quantity`, và `checks` gồm `sku`, `quantity`, `lot`, `expiry`, `product_condition`, `packaging`. Kết quả checklist dùng `PASS`, `FAIL`, và `NA` chỉ ở hạn dùng hoặc bao bì theo điều kiện của Kho. `packaging_na_reason` bắt buộc nếu bao bì là `NA`. Mã tham chiếu tối đa 128 ký tự. HTTP nhận tối đa 500 dòng hoặc phần hàng. Lượng là chuỗi thập phân dương theo bước lượng SKU, tối đa 6 chữ số thập phân.

```json
{"event_id":"issue-104-v1","sale_ref":"sale-104","store_code":"S01","stock_location_code":"P01","lines":[{"line_ref":"1","sku":"SKU-A","quantity":"2"}]}
```

```json
{"status":"ISSUED","sale_ref":"sale-104","store_code":"S01","store_id":3,"stock_location_code":"P01","location_id":5,"issued_at":"2026-12-07T01:30:00+00:00","lines":[{"line_ref":"1","sku":"SKU-A","product_id":1,"quantity":"2","allocations":[{"lot_id":8,"quantity":"2"}]}]}
```

Ví dụ mở trả dùng `{"event_id":"open-104","return_ref":"R104","sale_ref":"sale-104","stock_location_code":"P01","lines":[{"line_ref":"1","sku":"SKU-A","quantity":"1"}]}`. Ví dụ thực nhận `{"event_id":"receipt-104-1","return_ref":"R104","stock_location_code":"P01","reason":"Đã kiểm tra","portions":[{"line_ref":"1","lot_id":8,"quantity":"1","checks":{"sku":"PASS","quantity":"PASS","lot":"PASS","expiry":"PASS","product_condition":"PASS","packaging":"PASS"}}]}`. Phản hồi nhận có `pending: {"1":"0"}` và `quarantined: false` trên phần đạt.

#### Retry và lỗi

Giữ nguyên `event_id` và nội dung cho cùng thao tác. `sale_ref` và `return_ref` còn ngăn ghi trùng với mã sự kiện mới. Mỗi đợt nhận có mã sự kiện riêng vì có thể nhận nhiều đợt cho một hồ sơ. Trình duyệt lưu tạm mã sự kiện và mã băm nội dung trong phiên tab để đối chiếu lịch sử sau tải lại. Yêu cầu đang chưa rõ kết quả cần tra lịch sử hoặc gửi lại đúng nội dung.

| Kết quả | Cách xử lý |
|---|---|
| `400` và `code=invalid_request` hoặc mã kiểm tra lượng | Sửa đầu vào hoặc xác minh dữ liệu gốc. Không thử lại nguyên yêu cầu cho đến khi sửa căn cứ. |
| `403` | Kiểm tra phiên, CSRF và quyền điểm tồn. |
| `404` khi đọc issue | Chưa tìm thấy kết quả trong phạm vi. Nếu trước đó đã gửi mà mất phản hồi, tiếp tục đối soát hoặc gửi lại đúng mã và dữ liệu. |
| `409`, `command_conflict` | Mã đã dùng với nội dung khác. Đối chiếu nghiệp vụ trước khi phát mã mới. |
| `409`, `insufficient_stock` | Không có xuất tồn một phần. Sau đối soát và khi số dư phù hợp, có thể thử lại yêu cầu. |
| Timeout, `5xx` hoặc mất kết nối | Coi kết quả là chưa rõ. Đọc lại `GET issues/` hoặc lịch sử nhận trả. Gửi lại bằng đúng mã và nội dung nếu cần. |

Nếu hai web gọi qua HTTP hoặc dùng hai máy chủ dữ liệu, `POST issues/` riêng lẻ chỉ nguyên tử trong Kho. Trước khi bật cho vận hành, Bán hàng và Kho cần thống nhất trạng thái đồng bộ chờ/xác nhận, cách lưu lệnh cần gửi lại và quy trình đối soát khi một bên mất phản hồi. Bán hàng chỉ công bố giao dịch hoàn tất sau khi đối chiếu được kết quả xuất. Khi đã thu tiền ngoài hệ thống mà xuất thất bại, phía Bán hàng chịu trách nhiệm đối soát tiền đã nhận. Chưa kiểm chứng cơ chế này với Web Bán hàng.

## Hàng trả tại quầy

- Tác nhân Bán hàng có quyền `inventory.counter_return.open` tại cùng điểm bán để mở hồ sơ sau chấp thuận. Nhân viên Kho dùng quyền thực nhận hàng trả đang có. Số lượng được giới hạn theo dòng bán qua mọi hồ sơ và theo từng lô khi thực nhận.
- Checklist hiện có kiểm tra SKU, lượng, lô, hạn dùng, tình trạng và bao bì. Hàng đạt tăng tồn khả dụng. Hàng không đạt tăng vật lý và cách ly. Sai SKU, sai lượng hoặc không xác minh được lô bị chặn ghi sổ. Thu tiền và hoàn tiền thuộc Web Bán hàng.
- `GET /api/inventory/delivery-returns/` đọc danh sách và chi tiết hàng trả tại quầy để giữ đường dẫn Kho đã nối. `?workflow=legacy` trả lịch sử giao thất bại theo quyền, POST cũ trả 410. Nhãn menu khu Kho hiện nằm trong khung điều hướng dùng chung, cần phối hợp chỉnh sang **Hàng trả tại quầy**.

### Sai lệch ngoài sổ và đóng thiếu

POST vào đường dẫn vận hành Kho dùng `{action, event_id, data}`. Mọi `data` có `return_ref` và `stock_location_code`. Cùng mã sự kiện và nội dung trả lại kết quả đã ghi. Cùng mã với nội dung khác trả 409. Đọc lại chi tiết để đối chiếu `receipts[].event_id` và `reconciliation_events` khi mất phản hồi.

| `action` | Quyền và dữ liệu | Tác động |
|---|---|---|
| `record_discrepancy` | Vận hành tại điểm có `inventory.delivery_return.receive`. Gửi `kind` (`EXCESS`, `WRONG_SKU`, `UNKNOWN_LOT`), `observed_sku`, `observed_lot` tùy chọn, `quantity`, `unit`, `holding_location`, `reason`. Mã hồ sơ sai lệch là `event_id`. | `PENDING_REVIEW`. Ghi người, thời điểm và căn cứ. Chưa tác động tồn vật lý, khả dụng hoặc cách ly. |
| `verify_discrepancy` | Quản lý cùng điểm có `inventory.delivery_return.reconcile`, khác người ghi. Gửi `discrepancy_ref`, `decision`, `reason`. Với `VERIFY` gửi thêm `line_ref`, `lot_id`, `quantity` đủ điều kiện. Với `KEEP_OUTSIDE`, chỉ ghi căn cứ xử lý ngoài sổ. | `READY_FOR_QC` hoặc `RESOLVED_OUTSIDE`. Phần hợp lệ giữ riêng hạn mức dòng/lô, vẫn ở ngoài sổ. Phần dư tiếp tục ngoài sổ, cách xử lý được ghi trong căn cứ xác minh. |
| `receive_counter` | Vận hành tại điểm. Gửi `reason` và `portions` như hợp đồng thực nhận. Với phần đã xác minh, gửi thêm `discrepancy_ref` cùng đúng dòng, lô và lượng xác minh. | Dùng checklist hiện có. Đạt vào khả dụng. Đúng SKU/lượng/lô nhưng không đạt chất lượng vào cách ly. Một phần xác minh chỉ được nhận một lần. |
| `close_shortage` | Quản lý cùng điểm gửi `line_ref`, toàn bộ `quantity` còn chờ đã xem và `reason`. Hoàn tất QC phần đã xác minh trên dòng trước khi đóng. | `SHORTAGE_CLOSED`. Ghi lượng thực nhận, lượng đóng, người duyệt và thời điểm. Sổ tồn giữ nguyên. |

`GET counter/returns/` cung cấp `lines[]` với `line_ref`, `expected`, `received`, `pending`, `available_received`, `quarantined_received`, `closed_shortage`, `closed_at` và `closure_event_id`. Ví dụ một dòng sau đối soát có `{"line_ref":"1","expected":"3","received":"2","pending":"0","available_received":"2","quarantined_received":"0","closed_shortage":"1","closed_at":"2026-12-07T01:30:00+00:00","closure_event_id":"close-104-1"}`. Lượng khả dụng và cách ly trên phản hồi là kết quả ghi nhận tại thời điểm nhận. HTTP liên web chưa được bật. Đóng thiếu giữ nguyên hạn mức đã cấp, chưa hỗ trợ mở lại lượng đã đóng. Bán hàng cần hợp đồng xác nhận quyền trả còn lại và tình trạng hoàn tiền trước khi hỗ trợ hồ sơ mới cho lượng này. Kho không thực hiện hoàn tiền.

## Nguồn dự báo vận hành

Bán hàng cung cấp bản trích xuất có mã phiên bản và xác nhận khoảng ngày đã khóa dữ liệu. Khóa dòng là `sale_ref` + `line_ref`. Dòng gồm `kind=sale`, `status=COMPLETED`, `sku`, `store_code`, `quantity` dạng chuỗi và `completed_at` có múi giờ. Nguồn trả gửi riêng. Nháp, hủy và hàng trả không làm thay đổi lượng bán hoàn tất dùng cho dự báo.

`python manage.py import_counter_demand <file.json>` nhận `cutoff`, `covered_from`, `covered_through` dạng YYYY-MM-DD, `snapshot_version`, `pairs` gồm các cặp SKU/cửa hàng có độ phủ và `rows` theo hợp đồng trên. Chỉ ngày thuộc độ phủ đã xác nhận mới có thể xem là bán 0 khi không có dòng bán. Gom theo ngày Việt Nam, dùng cùng trung bình 28 ngày và lưu dự báo 30 ngày với nhãn `operational`. M5 vẫn dùng để nghiên cứu. Luồng nhập và hiển thị giả lập vẫn dùng nhãn `synthetic`. Không đưa bản trích xuất chứa dữ liệu nhạy cảm vào Git. Bản trích xuất thật và lịch đồng bộ còn phụ thuộc nhóm Bán hàng.

Dùng `completed_at` quy đổi sang `Asia/Ho_Chi_Minh`. Lặp cùng dòng và cùng nội dung chuẩn hóa chỉ tính một lần. Cùng phiên bản và ngày chốt nhập lại cùng dữ liệu dùng kết quả cũ. Nguồn thay đổi cần phiên bản mới. Thiếu khoảng ngày, sai SKU/cửa hàng, thiếu múi giờ hoặc dòng lặp mâu thuẫn đều từ chối nhập. Nháp/hủy/hoàn trả không tính. Tách hoàn trả giúp dự báo lượng khách đã mua, trong khi lượng trả có thể phản ánh chất lượng hoặc lỗi bán. Báo cáo doanh thu ròng cần đọc hoàn/trả riêng. Ngày thiếu nguồn không được suy ra bằng 0.

## Cung cấp dữ liệu cho Web Phân tích

Bộ tuyến `inventory.analytics_read_urls` dự kiến gắn dưới `/api/inventory/analytics-read/`. Các đường dẫn GET gồm `stock/`, `ledger/`, `forecasts/`, `expiry-alerts/` và `transfers/`. Dùng mã chuẩn, đơn vị cơ sở, lượng chuỗi và thời điểm có múi giờ. Với dự báo, phân biệt ngày nghiệp vụ, ngày chốt, mô hình, nguồn và tình trạng chất lượng. API tồn và lịch sử dùng quyền xem tại từng điểm. Xuất dữ liệu phiếu điều chuyển cần quyền đọc tại cả hai đầu. Sổ xuất sang Phân tích bỏ tên tài khoản tác nhân và lý do tự do. Phiếu điều chuyển chỉ trả các trường tham chiếu, lượng, thời điểm và trạng thái cần dùng. Phân tích đọc qua hợp đồng, không ghi sổ.

Hồ sơ đề xuất điều chuyển FR-09 đã vào `main` qua PR #41. Mặt đọc Phân tích của PR #42 chưa xuất hồ sơ đề xuất. Đề xuất mua được triển khai riêng với nguồn giả lập theo [thiết kế bổ sung](REPLENISHMENT_DESIGN.md). Kho và Phân tích cần thống nhất trường dữ liệu, phạm vi điểm, cách phiên bản hóa, URL, xác thực và lịch đồng bộ trước khi mở mặt đọc cho hai loại hồ sơ.

**Trạng thái tuyến:** Cả năm route Phân tích mới chỉ được gắn trong URLConf kiểm thử. Host dùng chung, xác thực liên web và consumer thực tế chưa kết nối. Các endpoint vận hành Kho hiện có vẫn dùng phiên Django.

| API GET | Bộ lọc và phân trang | Trường chính |
|---|---|---|
| `stock/` | `location`, `sku` bắt buộc, một ảnh chụp | `location_code`, `sku`, `unit`, `physical`, `reserved`, `quarantined`, `available`, `incoming`, `transfer_incoming`, `lots` |
| `ledger/` | `location` bắt buộc, `sku`, `lot_id`, `movement`, `from`, `to`, `ordering=asc/desc`, `page` 20 dòng | `id`, `occurred_at`, `location_code`, `sku`, `unit`, `lot_id`, mã lô, ba delta và `reference`. Biên ngày lọc sổ hiện dùng UTC. |
| `forecasts/` | `sku`, `store`, `page` 20 dòng hoặc `id` để đọc chi tiết | Mã lần dự báo, `sku`, `store`, `location`, `unit`, `cutoff`, `history_start`, `model_version`, `source_kind`, `source_version`, `quality`, tổng 7/14/30. Chi tiết có `days`. |
| `expiry-alerts/` | `location`, `sku`, `level`, `page` 50 dòng | Lô/SKU/điểm, `unit`, ngày hết hạn, số ngày còn lại, mức cảnh báo và lượng theo trạng thái. Có `business_date` và `timezone`. |
| `transfers/` | `sku`, `page` 20 phiếu | `code`, `source`, `destination`, `status`, thời điểm lập/xuất và `lines[] {sku, unit, quantity}`. |

Mã cửa hàng và mã điểm tồn là hai định danh khác nhau. Lượng dùng đơn vị cơ sở. Mốc thời gian có offset. Ngày chốt dự báo và cảnh báo là ngày Việt Nam. `source_kind=synthetic` dùng trình diễn. `source_kind=operational` là hợp đồng nhập từ nguồn bán đã xác minh, được kiểm thử bằng fixture trên môi trường cô lập. M5 thuộc kết quả nghiên cứu ngoại tuyến.

## Tệp và cách chia review

| Lát | Các tệp |
|---|---|
| Xuất và trả tại quầy | `counter_sales.py`, `counter_returns.py`, `counter_integration_urls.py`, `counter_integration_views.py`, `delivery_return_views.py`, `delivery_return_permissions.py`, `DeliveryReturnsPage.tsx` |
| Nguồn dự báo | `counter_demand.py`, `demand_forecasts.py`, lệnh `import_counter_demand.py`, `DemandForecastsPage.tsx` |
| Dữ liệu đọc | `analytics_read_urls.py`, `analytics_read_views.py` |
| Kiểm thử | `test_counter_integration.py`, `test_reservations.py`, `test_counter_demand.py`, `test_analytics_read_contracts.py` |
| Tài liệu Kho | `COUNTER_INTEGRATION.md`, `DELIVERY_RETURNS_DESIGN.md`, `TASK_PROGRESS.md` |

PR #42 gồm ba commit nghiệp vụ theo thứ tự xuất/trả tại quầy → nguồn dự báo vận hành → hợp đồng đọc Phân tích. Các ca kiểm thử tương ứng nằm trong từng commit. Người phụ trách Bán hàng và Phân tích đối chiếu quyền, dữ liệu và trạng thái của từng bên. Phần đồng bộ `main` giữ cả lịch sử tiến độ đề xuất điều chuyển và tích hợp tại quầy.

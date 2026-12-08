# Tiếp nhận hàng sau giao thất bại

Hồ sơ giao thất bại thuộc luồng lịch sử. Luồng bán tại quầy v0.74 và hợp đồng hiện hành nằm tại [Tích hợp Kho với bán tại quầy](COUNTER_INTEGRATION.md#sai-lệch-ngoài-sổ-và-đóng-thiếu).

### Thiết kế lưu hàng trả tại quầy

Giữ nguyên giao dịch xuất, hồ sơ mở và đợt nhận đã có. Quan sát sai lệch, xác minh và đóng thiếu dùng bản ghi sự kiện `InventoryCommandResult` với nguồn `inventory:counter-reconciliation`. Audit cùng giao dịch lưu tác nhân, thời gian, căn cứ và trạng thái trước/sau. Các thao tác sửa lượng theo cùng giao dịch bán sử dụng chung khóa của giao dịch xuất, kể cả qua nhiều hồ sơ trả.

Hạn mức đã xác minh được giữ riêng cho phần chờ QC trong hồ sơ và phân bổ lô của lần bán. Nhận thường không dùng phần hạn mức này. Đợt QC xác minh chỉ tiêu thụ hạn mức khi ghi sổ thành công. Phần dư được tiếp tục theo dõi ngoài sổ theo quyết định xác minh. Đóng thiếu đối chiếu số lượng còn chờ theo dòng dưới cùng khóa, giữ nguyên lượng đã duyệt trả ban đầu và chặn nhận thêm trên dòng đã đóng. Không có migration vì các bảng lệnh, audit và sổ hiện có đáp ứng luồng này.

**Trạng thái:** Người phụ trách Kho đã chốt luồng và checklist dưới đây cho hàng quay về sau khi đơn online đã bàn giao và giao thất bại. Hợp đồng kỹ thuật với Bán hàng còn mở.

## Căn cứ và nền hiện có

Đặc tả v0.73 (FR-04, FR-07, FR-22, mục 13.1–13.2, D-14–D-15) yêu cầu theo dõi hàng chờ nhận riêng. Chỉ sau khi cửa hàng thực nhận và kiểm tra mới ghi tăng tồn vật lý, ghi phần cần cách ly và trả kết quả về Bán hàng. Bán hàng chịu trách nhiệm trạng thái giao và hoàn tiền. Thiết kế 17 dành hợp đồng nhận trả cho một đầu việc riêng.

Kho đã có `handover_reservation`, trạng thái `HANDED_OVER`, phân bổ đơn theo lô và `apply_stock_change`. Trên main tại `6d1f279`, model Bán hàng mới có đơn vị và sản phẩm. Chưa thấy đơn online, yêu cầu trả hoặc bên nhận kết quả trả trong mã Bán hàng của checkout này.

## Luồng nghiệp vụ đã chốt

| Bước | Bên chịu trách nhiệm | Dữ liệu và tác động |
|---|---|---|
| Mở hồ sơ chờ nhận | Bán hàng gửi sự kiện riêng theo D-14 | Mã sự kiện, mã yêu cầu trả, mã đơn/dòng, tham chiếu bàn giao, điểm tồn và lượng dự kiến theo đơn vị cơ sở. Kho đối chiếu xuất giao. Số dư giữ nguyên. |
| Thực nhận và kiểm tra | Nhân viên được phân quyền tại điểm đã xuất | Cho phép nhận nhiều đợt. Ghi lượng thực nhận theo dòng, lô đối chiếu được, tình trạng, kết quả và căn cứ. Phần chưa về vẫn chờ nhận. Hàng sai SKU, vượt lượng đã xuất hoặc chưa xác định lô được ghi riêng để đối soát, ngoài số dư. |
| Ghi kết quả | Kho | Dùng sổ tồn hiện có. Phần xác định được SKU và lô, còn hạn nếu áp dụng và đạt kiểm tra mới tăng vật lý và khả dụng. Phần xác định được nhưng chưa đạt tăng vật lý và cách ly. |
| Phản hồi kết quả | Kho → Bán hàng | Mã yêu cầu, mã lần xử lý, theo dòng gồm lượng thực nhận, lượng vào khả dụng, lượng cách ly, thời điểm và phần đang đối soát nếu có. Không cần thông tin liên hệ khách. |

Đề xuất chống ghi lặp bằng mã sự kiện và kiểm tra tổng lượng đã xử lý theo phân bổ xuất giao, kể cả khi có nhiều lần nhận hoặc nhiều yêu cầu cho cùng một dòng. Ghi kết quả, sổ và audit trong cùng giao dịch. Hoàn tiền dùng luồng riêng của Bán hàng.

## Điểm nối mã hiện có và ca kiểm thử

- Đề xuất đối chiếu kết quả bàn giao thành công trong `InventoryCommandResult`, điểm xuất và dòng/lô trong `StockReservationAllocation`. `handover_ref` nằm trong kết quả bàn giao, còn sổ tồn hiện lưu mã đơn làm tham chiếu. Đối chiếu cả hai lớp thay vì chỉ tìm theo mã đơn trong sổ.
- Lát nền Kho có thể dùng dữ liệu giả lập qua dịch vụ bàn giao hiện có để kiểm chứng: mở hồ sơ giữ nguyên số dư, gửi sự kiện lặp giữ nguyên kết quả, từ chối sai điểm hoặc chưa bàn giao, nhận nhiều đợt giữ đúng lượng còn chờ, và tổng qua nhiều hồ sơ không vượt lượng đã xuất.

## Lát nền đã triển khai

`open_expected_return` là điểm gọi Python nội bộ, chỉ dành cho bên gọi Bán hàng đã xác nhận giao thất bại. Chữ ký hiện dùng mã sự kiện bàn giao để tra đúng kết quả xuất thành công. Đây là chữ ký kiểm thử của Kho, chờ Bán hàng thống nhất trước khi kết nối thật.

Migration 0025 bổ sung hồ sơ và dòng chờ nhận. Dịch vụ khóa bản ghi xuất theo đơn để kiểm tra tổng lượng yêu cầu đã mở, ghi hồ sơ cùng kết quả chống lặp và audit trong một giao dịch. Yêu cầu bị từ chối không chiếm mã sự kiện, nên có thể thử lại sau khi lần xuất hoàn tất. Số dư, sổ tồn và trạng thái đơn giữ nguyên khi mở hồ sơ. Chưa có API hoặc giao diện thực nhận và chưa phát kết quả thật sang Bán hàng.

## Checklist và quyền đã chốt

- Kiểm tra SKU, số lượng, mã lô, hạn dùng nếu áp dụng, tình trạng sản phẩm và bao bì hoặc niêm phong. Mỗi phần hàng có checklist riêng. Mục bỏ trống không được tính là đạt.
- Nhân viên có quyền tại điểm xuất ghi tăng khả dụng cho phần xác định được SKU/lô, còn hạn và đạt toàn bộ tiêu chí áp dụng. Phần xác định được nhưng không đạt vào cách ly. Hàng sai SKU, chưa rõ lô hoặc vượt lượng đã xuất cần hồ sơ riêng ngoài sổ.
- Quản lý có quyền tại điểm xử lý sai lệch và duyệt đóng phần thiếu. Phần chưa về tiếp tục chờ cho đến khi có quyết định. Cách xử lý tiếp đối với hàng cách ly thuộc bước thiết kế sau.

## Lát thực nhận đã triển khai

`receive_expected_return` ghi theo phân bổ lô đã xuất. Quyền `inventory.delivery_return.receive` yêu cầu hồ sơ Vận hành và phạm vi điểm xuất. Backend kiểm tra checklist, tổng lượng theo hồ sơ và tổng đã nhận của phân bổ qua các hồ sơ. Khóa bản ghi xuất và vị thế tồn trước khi ghi, lưu các phần đạt/cách ly, audit và kết quả chống ghi lặp trong cùng giao dịch. Migration 0026 lưu kết quả từng phần. Phần chưa về được tính từ lượng dự kiến trừ lượng đã nhận hợp lệ.

Kiểm tra quá hạn dùng ngày nghiệp vụ Việt Nam và quy tắc hạn dùng hiện có. Với lô thiếu hạn, chỉ chấp nhận Không áp dụng khi đã có chính sách riêng cho SKU xác nhận không áp dụng hạn dùng. Không dùng ngưỡng hạn dùng đầu vào của PO cho hàng quay về. Không áp dụng kiểm tra bao bì cần lý do.

Thực nhận từ chối sai lệch SKU/lô/lượng trước khi ghi sổ. Kết quả từng đợt đã có trong dịch vụ nội bộ, chờ tích hợp thật với Bán hàng.

## Đối soát ngoài sổ và đóng thiếu

Migration 0027 lưu quan sát sai SKU, chưa rõ lô hoặc thừa cùng lượng, đơn vị, vị trí giữ và căn cứ trong audit. Nhân viên có quyền thực nhận tại điểm ghi quan sát. Quản lý có quyền `inventory.delivery_return.reconcile` tại cùng điểm, khác người ghi, xác nhận việc đối soát với lý do. Kết quả xác nhận vẫn ở ngoài sổ. Xử lý chuyển hàng đã xác minh vào tồn hoặc giải phóng lượng cách ly cần luồng riêng.

Khi phần còn thiếu không quay về, quản lý duyệt đóng toàn bộ lượng còn chờ của dòng và ghi lý do. Máy chủ so sánh lượng quản lý đã xem với lượng còn chờ dưới cùng khóa dùng cho thực nhận. Sau khi đóng, lượng đó không còn được nhận trên dòng. Lượng dự kiến ban đầu và giới hạn cộng dồn theo lần xuất vẫn được giữ để truy vết. Các lệnh có kiểm tra quyền theo điểm, chống lặp và audit.

## API và giao diện Kho

- `GET /api/inventory/delivery-returns/` liệt kê hồ sơ theo phạm vi điểm, tìm theo mã hồ sơ/đơn và phân trang. `?ref=` đọc chi tiết gồm lượng dự kiến, đã nhận, còn chờ, đã đóng thiếu, phân bổ lô, lịch sử đợt nhận và sai lệch.
- `POST` nhận `{action, event_id, data}` với `receive`, `observe`, `reconcile` và `close_shortage`. Phiên đăng nhập và CSRF được kiểm tra. Tác nhân lấy từ phiên. Mở hồ sơ chờ nhận vẫn do dịch vụ nội bộ Bán hàng gọi.
- `/warehouse/delivery-returns` dùng khung Kho hiện có. Vận hành chọn lô, nhập checklist theo phần và có thể ghi nhiều phần cùng đợt. Quản lý ghi lý do khi xác nhận sai lệch hoặc đóng thiếu. Menu xuất hiện với một trong hai quyền hàng giao thất bại tại điểm đã được giao. Admin có thể cấp quyền theo hồ sơ tương ứng.

### Kiểm tra trên localhost khi có dữ liệu giả lập

1. Sau khi áp dụng migration 0025–0027 trên môi trường được chọn, tạo hồ sơ giả lập qua dịch vụ mở hồ sơ sau lần xuất hợp lệ. Dùng tài khoản Vận hành và Quản lý có quyền hàng trả tại điểm xuất.
2. Mở **Kho → Hàng giao thất bại**, tìm mã đơn và mở hồ sơ. Tạo đợt nhận có phần đạt và phần không đạt. Xem lượng còn chờ, khả dụng và cách ly trong lịch sử.
3. Ghi sai lệch ngoài sổ và dùng tài khoản quản lý khác xác nhận. Duyệt đóng phần thiếu khi đã xác nhận hàng không quay về. Đối chiếu rằng hai thao tác này giữ nguyên sổ tồn.
4. Kiểm tra hồ sơ ngoài phạm vi, màn trống và thử lại đợt nhận khi yêu cầu chưa có phản hồi. Thao tác lặp với cùng mã sự kiện chỉ ghi sổ một lần.

## Phối hợp còn lại

1. Bán hàng xác nhận cấu trúc sự kiện mở hồ sơ và cách xử lý khi sự kiện đến trước lúc xuất giao được xác nhận.
2. Bán hàng xác nhận cách nhận và đối soát kết quả theo từng lần nhận, kể cả lỗi truyền kết quả. Hợp đồng 17 hiện dùng dịch vụ Python đồng bộ cho các luồng đã có.

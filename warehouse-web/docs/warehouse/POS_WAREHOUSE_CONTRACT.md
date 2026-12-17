# Hợp đồng POS–Kho khi dùng ba database riêng

## 1. Phạm vi và phiên bản

- Mốc tương thích của Bán hàng là `main` tại `f1082a9` trong repo `thinh3132005/doantotnghiep-demo-clone-v1`. Giữ nguyên frontend, backend, schema và hành vi POS. Việc cấu hình URL Kho, tài khoản tích hợp và ánh xạ cửa hàng dùng cơ chế có sẵn của POS.
- Mốc nghiệm thu dùng backend và frontend Kho v0.75 được phát triển riêng. Nhánh tài liệu này giữ nguyên mã nguồn Web Kho đang có trong repository. Các thay đổi triển khai sau này thuộc Web Kho. Bán hàng, Kho và Phân tích giữ database riêng. Phân tích tiếp tục đọc dữ liệu nguồn theo hợp đồng của mình và nằm ngoài đường hoàn tất bán.
- Đây là chuẩn tương thích và nghiệm thu FR-07 cho cấu hình ba cơ sở dữ liệu theo đặc tả v0.76, D-45 và [thiết kế 17](../design/17-sales-inventory-order-contract.md). Kết quả ghi xuất và hóa đơn được lưu trong hai giao dịch độc lập. Ca lỗi được xử lý bằng thử lại cùng mã hoặc đối soát có audit.

## 2. Nguồn dữ liệu, quyền và ánh xạ

- POS sở hữu hóa đơn, trạng thái bán, thanh toán, ca/quỹ, thông tin khách và phiếu trả. Kho sở hữu điểm tồn, ánh xạ, lô, khả dụng, bút toán xuất, kết quả thực nhận và QC. Với cửa hàng đã kết nối, số tồn hiển thị ở POS lấy từ Kho qua API. POS giữ nguyên số tồn nội bộ của cửa hàng đó khi bán.
- Mỗi cửa hàng tích hợp ánh xạ tới đúng một điểm tồn hoạt động. Ánh xạ cấu hình ở POS phải khớp ánh xạ do Kho quản lý. Trước khi bật bán ở một cửa hàng, đối chiếu SKU, đơn vị cơ sở và bước số lượng. Phiên bản POS này gửi số lượng nguyên và đọc khả dụng về kiểu nguyên. Phạm vi nghiệm thu chỉ gồm SKU có đơn vị bán bằng đơn vị cơ sở, cho phép đặt một đơn vị và có lượng giao dịch/kiểm nhận nguyên. Kho vẫn có thể quản lý SKU khác ngoài danh sách tích hợp.
- POS dùng tài khoản tích hợp có sẵn hoặc được cấp theo phạm vi điểm được duyệt, đăng nhập qua `GET /api/admin/session/` và `POST /api/admin/login/`. Giữ session cookie và CSRF cho yêu cầu ghi. Kho lấy tác nhân từ phiên, kiểm tra quyền thao tác và điểm ở mọi yêu cầu. Quyền kiểm nhận/QC và điều chỉnh thuộc nhân sự Kho được cấp quyền.
- Web Kho v0.75 cấp tùy chọn **Xuất bán tại quầy** (`inventory.counter_sale.issue`) và **Mở phiếu trả** (`inventory.counter_return.open`) cho hồ sơ Quản lý kho hoặc Nhân viên kho với danh sách điểm cụ thể. Hai quyền nằm ngoài bộ mặc định và ngoài phạm vi toàn bộ điểm. Dùng tài khoản tích hợp chuyên biệt có đúng hai quyền này. Quản lý kho có thể được cấp riêng **Ghi nhận đối soát xuất bán** (`inventory.counter_sale.reconcile`) và cần quyền xem tồn/lịch sử tại điểm để ghi chú.

## 3. Giao diện HTTP tương thích POS

Các tuyến dưới đây có tiền tố `/api/inventory/counter/`. Thành công trả HTTP 200 và JSON. Trường định danh trong phản hồi phải khớp yêu cầu. Mã lỗi và `detail` theo giao diện POS đang đọc.

| Tuyến | Dữ liệu và hành vi |
|---|---|
| `POST availability/` | Nhận `store_code`, `stock_location_code`, `lines` gồm `line_ref`, `sku`, `quantity`. Trả lại ánh xạ và `lines` có `sku`, `available_quantity_base`. Chỉ tra cứu, giỏ nháp hoặc hủy nháp không làm biến động tồn. |
| `POST issues/` | Nhận ánh xạ, `sale_ref`, `event_id` dạng `issue-<sale_ref>` và `lines` gồm `line_ref`, `sku`, `quantity`. Trả `ISSUED`, `sale_ref`, ánh xạ và các dòng đã xuất kèm phân bổ lô. Tất cả dòng và kết quả chống lặp cùng được lưu trong một transaction Kho. |
| `GET issues/` | Tra theo `sale_ref`, `store_code`, `stock_location_code`. Trả kết quả xuất và phân bổ lô gốc cho đối chiếu và trả hàng. |
| `POST returns/` | Nhận `return_ref`, `sale_ref`, `stock_location_code`, `event_id` dạng `open-<return_ref>` và các dòng tham chiếu `line_ref` của lần xuất. Trả `PENDING_RECEIPT` khi mở phiếu hợp lệ. Mở phiếu chưa làm tăng tồn. |
| `GET returns/` | Tra theo `return_ref`, `stock_location_code`. Trả tham chiếu bán/trả và các dòng gồm `line_ref`, `available_received`, `quarantined_received`, `pending`, `closed_shortage`. POS đối soát thành công khi hết chờ, không đóng thiếu, và tổng lượng thực nhận khớp lượng trên phiếu. |
| `POST return-receipts/` | Thao tác phía Kho. Ghi thực nhận và kiểm tra theo dòng/lô, với mã sự kiện, lý do và kết quả kiểm tra. Lượng đạt mới tăng khả dụng, lượng không đạt vào cách ly. |

- Yêu cầu sai định dạng trả 400, sai quyền/phạm vi trả 403, tra cứu thiếu trong phạm vi trả 404, thiếu tồn hoặc xung đột lệnh trả 409. Kho phản hồi lỗi khi chưa thể xác nhận kết quả. POS hiện có xử lý lỗi liên lạc và hướng dẫn gửi lại cùng mã.
- Kho khóa số dư và kiểm tra lại đủ cả giỏ, loại lượng giữ/cách ly và lô hết hạn theo ngày Việt Nam, rồi xuất FEFO. Cùng mã và cùng nội dung trả kết quả đã lưu. Cùng mã nhưng đổi nội dung trả xung đột. Cùng `sale_ref` chỉ sinh một lần xuất kể cả khi có mã sự kiện khác. Với trả hàng, tổng lượng xử lý trên các phiếu không vượt lượng đã xuất của dòng/lô tương ứng.
- Trên Web Kho, **Kho → Lịch sử giao dịch** tra cứu theo điểm và mã hóa đơn hoặc phiếu trả POS. `GET /api/inventory/ledger/?location=...&reference=...` khớp chính xác mã, không phân biệt hoa thường. Khi dùng mã phiếu trả POS, Kho truy ra các bút toán kiểm nhận qua tham chiếu liên kết. `POST /api/inventory/ledger/` với `location`, `reference`, `reason` ghi nhận **Cần đối soát** cho lần xuất đã xác minh có trong sổ. Ghi nhận lưu trong audit và không thay đổi tồn hoặc trạng thái POS. Nhãn này biểu thị đã có yêu cầu đối soát phía Kho.

## 4. Hoàn tất bán và đối soát ngoại lệ

1. Nhân viên kiểm tra giỏ, ghi nhận đã nhận tiền mặt hoặc đã kiểm tra chuyển khoản rồi hoàn tất. POS gọi Kho đồng bộ. Kho trả `ISSUED` sau khi ghi xuất đủ giỏ. POS lưu hóa đơn và mới hiển thị thành công. Đây là luồng tại quầy bình thường.
2. Nếu hết thời gian chờ, mất phản hồi, hoặc POS lỗi khi lưu hóa đơn sau khi Kho ghi xuất, giữ giao dịch và dùng thao tác thử lại có sẵn trên đúng giỏ POS. Giữ nguyên mã sự kiện và nội dung, tránh thu tiền lần hai. Kho nhận lại cùng `sale_ref` thì trả kết quả ghi xuất đã lưu. Số tồn không bị trừ thêm.
3. Nếu mất giỏ/mã gốc hoặc không thể thử lại, Kho cung cấp tra cứu theo `sale_ref` và điểm, kèm thời điểm, SKU, lượng và lô. Người có quyền đối chiếu với hóa đơn trên POS, chứng từ thanh toán và việc đã giao hàng. Kho không thể xác nhận POS đã commit khi chỉ thấy bút toán xuất. Việc xem hóa đơn, ghi nhận hoặc hoàn tiền thực hiện theo nghiệp vụ sẵn có của Bán hàng.
4. Khi chưa xác minh được, giữ ca ở trạng thái cần đối soát. Không đảo xuất chỉ vì hết thời gian chờ hoặc chưa tìm thấy hóa đơn. Chỉ dùng quy trình điều chỉnh có lý do, tham chiếu và audit sau khi người có quyền xác minh hàng còn thực tế, kết quả xử lý tiền và giao dịch gốc đã ngừng được gửi lại. Nếu không chứng minh được điều kiện đó, để ca mở. Trường hợp khách đã nhận hàng áp dụng luồng trả theo hóa đơn hoặc chuyển người phụ trách Bán hàng đối soát khi chưa có hóa đơn.

Mốc nghiệm thu dựa trên thao tác thử lại của POS và đối soát có người phụ trách. Kho đánh dấu **Cần đối soát** để lưu căn cứ xử lý. Bán hàng xác nhận hoặc khôi phục hóa đơn theo quy trình POS và xử lý khoản đã nhận.

## 5. Ca nghiệm thu

Chạy POS nguyên bản và Kho v0.75 trên database cô lập. Chụp trước/sau số dư theo lô, số bút toán, mã hóa đơn/phiếu trả, trạng thái phản hồi và dấu vết audit tương ứng. Dùng `DEMO-STORE → DEMO-POINT` và `DEMO-SKU` trên bản sao hoặc bộ dữ liệu thử tương đương. Biến động thử không đi vào dữ liệu dự báo vận hành.

| Ca | Kịch bản | Kết quả cần đạt |
|---|---|---|
| 01 | Đọc khả dụng, tạo rồi hủy giỏ nháp | POS đọc đúng số khả dụng của điểm. Không có bút toán xuất hoặc hóa đơn hoàn tất. |
| 02 | Bán bằng tiền mặt và chuyển khoản đã kiểm tra | Mỗi lượt có đúng một hóa đơn và một lần xuất. Kho lấy lô theo FEFO, sổ và số dư khớp. POS báo thành công sau khi lưu hóa đơn. Tồn nội bộ POS giữ nguyên. Chuyển khoản chưa xác nhận bị POS chặn. |
| 03 | Giỏ nhiều dòng thiếu một dòng, hoặc lượng nằm ở lô hết hạn/cách ly/đang giữ | Kho trả 409. Không xuất một phần, không ghi hóa đơn hoàn tất. |
| 04 | Hai lượt cùng tranh lượng khả dụng cuối | Chỉ lượt đủ hàng được xuất và hoàn tất. Số dư không âm. |
| 05 | Sai ánh xạ, cửa hàng/điểm không hoạt động, sai phạm vi, thiếu phiên/CSRF | Kho chặn tra cứu và ghi theo từng trường hợp; không lộ kết quả xuất hoặc trả của điểm khác. |
| 06 | SKU thiếu, sai đơn vị cơ sở hoặc lượng sai bước | Khâu đối chiếu chặn đưa SKU sai đơn vị vào phạm vi bán tích hợp. Kho từ chối yêu cầu SKU hoặc lượng không hợp lệ và không tạo bút toán. |
| 07 | Gửi lại cùng mã và nội dung, rồi thử đổi nội dung hoặc mã sự kiện | Yêu cầu giống trả kết quả cũ. Nội dung xung đột bị chặn. Không có lần xuất thứ hai cho cùng `sale_ref`. |
| 08 | Mất phản hồi sau khi Kho ghi xuất, hoặc lỗi tại commit POS | Ghi nhận được trạng thái trung gian Kho đã xuất/POS chưa có hóa đơn. Dùng **Kiểm tra và thử lại** với đúng giỏ, cùng mã và nội dung sau khi POS phục hồi. Có đúng một hóa đơn, đúng một lần xuất và tồn giữ nguyên sau lần xuất đầu. |
| 09 | Lỗi như ca 08 nhưng giỏ gốc không còn | Tra theo mã và điểm, đối chiếu hóa đơn, chứng từ thanh toán và tình trạng giao hàng. Người có quyền đánh dấu **Cần đối soát** và lưu bằng chứng có audit. Không tự đảo xuất, tạo hóa đơn hoặc hoàn tiền. |
| 10 | Mở trả, kiểm nhận có phần đạt và phần cách ly, gửi lại rồi đối soát POS | Mở phiếu chưa tăng tồn. Chỉ lượng đạt tăng khả dụng đúng một lần. POS đối soát được kết quả đầy đủ; phần thiếu hoặc chưa kiểm nhận vẫn cần xử lý. |
| 11 | Trả vượt lượng đã bán hoặc tham chiếu sai dòng/lô | Yêu cầu bị chặn; không tăng tồn. |

- Lượt nghiệm thu ngày 2026-12-17 đạt 11/11 trên bản sao SQLite POS và PostgreSQL Kho, với cấu hình tuyến chuẩn của Kho và tài khoản v0.75 có danh sách điểm cụ thể. Bài 06 kiểm tra sai đơn vị tại bước đối chiếu danh mục vì payload POS giữ nguyên hiện chỉ truyền SKU và lượng. Màn Lịch sử giao dịch đã kiểm tra trên trình duyệt với ca tra mã viết thường và ghi chú đối soát. Ca hủy giỏ và nút thử lại trên giao diện POS đã được kiểm chứng ở lượt trước. Xem [tiến độ Kho](TASK_PROGRESS.md).

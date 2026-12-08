# 13 — Hợp đồng kỹ thuật lượng, lô và giữ tồn

**Trạng thái:** Nhóm chốt các quy tắc kỹ thuật dưới đây ngày 2026-11-04. Đây là thiết kế triển khai cho ba phân hệ, không sửa nghiệp vụ trong `docs/specs/00-unified-specification.md` phiên bản 0.72.

**Căn cứ:** FR-01, FR-03–07, FR-14, FR-17; mục 6, 8.1–8.2, 13.1, 14; D-02–D-03, D-07–D-11, D-17, D-20. Các hợp đồng logic liên quan ở thiết kế 02 và 04.

## 1. Số lượng theo đơn vị cơ sở

- Khi lưu số lượng tồn, giao dịch kho, dòng giữ chỗ và lượng liên phân hệ, dùng `NUMERIC(18,6)` trong PostgreSQL và `Decimal` trong Python. Kiểm tra giá trị trước khi lưu; từ chối lượng vượt độ chính xác hoặc miền biểu diễn, không để cơ sở dữ liệu tự làm tròn. Định dạng truyền qua API/sự kiện sẽ được chốt trong hợp đồng tích hợp.
- Mỗi SKU có **bước lượng hợp lệ** theo đơn vị cơ sở, chẳng hạn `1` với hàng bán theo cái. Giá trị cụ thể phải lấy từ dữ liệu SKU được nhóm xác minh; không nạp bước mặc định cho mọi SKU. Bán hàng, là chủ sở hữu danh mục SKU, quản lý cấu hình bước và quy đổi lượng từ đơn vị hiển thị/đặt mua về đơn vị cơ sở trước khi gửi. Kho kiểm tra lượng nhận được dương, biểu diễn được bằng `NUMERIC(18,6)` và là bội số của bước lượng của SKU; không tự làm tròn hoặc tự quy đổi lại. Phân tích chỉ đọc lượng cơ sở đã được kiểm tra.
- Trong giai đoạn chuẩn bị danh mục, SKU chưa có dữ liệu bước lượng được để trống cấu hình; mọi thao tác nhận số lượng cho SKU đó phải từ chối cho đến khi có bước lượng được xác minh. Không suy ra bước từ mã đơn vị cơ sở.
- Nếu dữ liệu SKU thực tế đòi hơn sáu chữ số sau dấu thập phân, nhóm phải điều chỉnh hợp đồng và schema trước khi nhập dữ liệu đó; không cắt bớt lượng. Hệ số quy đổi, bước lượng cụ thể và danh sách SKU vẫn cần được xác minh từ nguồn dữ liệu.

## 2. Định danh lô nhận

- Kho cấp `lot_id` nội bộ duy nhất cho mỗi lô ghi nhận trong một đợt/phiếu nhận. Lưu cùng SKU, tham chiếu phiếu/dòng nhận, mã lô trên chứng từ hoặc nhãn của nhà cung cấp và ngày hết hạn khi áp dụng. Hai lần nhận có cùng mã lô bên ngoài không tự gộp thành một `lot_id`.
- Số dư và giao dịch theo lô tham chiếu `lot_id` cùng điểm tồn. Mã lô bên ngoài phục vụ đối chiếu chứng từ và truy vết, không thay cho khóa nội bộ. FEFO chỉ chọn lượng đã đủ điều kiện khả dụng theo quy tắc QC và hạn dùng trong đặc tả.
- Nếu thiếu mã lô hoặc thiếu ngày hết hạn của SKU cần quản lý hạn dùng, phần hàng liên quan ở trạng thái chờ xử lý/cách ly; không tự tạo giá trị để giải phóng. Với SKU được cấu hình không có hạn sử dụng, xử lý ngày hết hạn theo cấu hình sản phẩm như đặc tả đã nêu. Quy tắc cấu hình cụ thể, chuẩn mã lô và tiêu chí QC vẫn cần xác minh; tài liệu này không tự miễn yêu cầu QC.

## 3. Chống xử lý lặp và giữ hàng đồng thời

- Mỗi sự kiện/yêu cầu có khóa duy nhất `(source, event_id)`, trong đó `source` là phân hệ phát sinh. Gửi lại cùng khóa và cùng nội dung nghiệp vụ trả lại kết quả đã lưu, không giữ, xuất hoặc giải phóng lần thứ hai. Cùng khóa nhưng nội dung nghiệp vụ khác phải báo xung đột; không coi là một sự kiện mới. Cách chuẩn hóa payload, mã lỗi và cách truyền kết quả thuộc hợp đồng API/sự kiện chi tiết.
- Yêu cầu giữ toàn giỏ chạy trong một giao dịch cơ sở dữ liệu. Kho khóa các số dư liên quan theo thứ tự ổn định, kiểm tra tồn khả dụng rồi ghi đủ mọi dòng giữ chỗ và kết quả sự kiện trong cùng giao dịch. Thiếu một dòng thì giao dịch không giữ dòng nào. Giao dịch thất bại hoặc rollback không được xem là đã giữ.
- Khi nhiều yêu cầu cạnh tranh cùng lượng hàng, **giao dịch giữ toàn giỏ hoàn tất thành công trước được hàng**. Yêu cầu còn lại kiểm tra lượng khả dụng sau giao dịch đó và bị từ chối nếu không đủ. Không xếp hàng hoặc ưu tiên theo thời điểm khách bấm gửi, thời điểm request được tạo hay thời điểm mạng chuyển đến. Quy tắc này không thay đổi việc Bán hàng chọn cửa hàng phục vụ theo FR-15.
- Ví dụ: còn 1 sản phẩm; A bấm gửi trước B nhưng giao dịch của B hoàn tất giữ trước. B được giữ sản phẩm, A nhận kết quả không đủ tồn. Nếu B rollback, A có thể giữ khi lượng vẫn khả dụng. Không yêu cầu nào được giữ nửa giỏ.

## 4. Kiểm tra khi triển khai và phụ thuộc còn mở

- Kiểm tra lượng quá sáu chữ số thập phân hoặc sai bước bị từ chối trước khi lưu; hai phiếu nhận cùng mã lô ngoài vẫn có hai `lot_id`; gửi lại cùng sự kiện không đổi tồn lần nữa; cùng khóa khác nội dung báo xung đột; hai giỏ tranh một lượng không bán vượt tồn; giỏ nhiều dòng thiếu một dòng không có giữ chỗ một phần.
- Chưa chốt dữ liệu SKU/bước lượng/hệ số quy đổi cụ thể, cấu hình SKU không có hạn dùng, chuẩn mã lô, giá trị ngưỡng và tiêu chí QC; mã và dữ liệu ánh xạ cửa hàng–điểm tồn thực tế vẫn cần cấu hình theo quan hệ 1–1 ở thiết kế 15. Chỉ cấu hình sau khi có dữ liệu/duyệt tương ứng.
- Hợp đồng hoàn tất bán tại quầy và cách tái sử dụng dịch vụ tồn được mô tả tại thiết kế 17. Quy tắc giữ chỗ cho luồng cũ chỉ là hành vi kỹ thuật sẵn có, không phải quy trình tính tiền tại quầy.

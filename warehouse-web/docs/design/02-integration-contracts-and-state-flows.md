# 02 — Hợp đồng tích hợp và luồng trạng thái

**Trạng thái:** Thiết kế logic, bản nháp để nhóm rà soát. Stack đã chốt sau đó tại thiết kế 07; giao thức, định dạng mã trạng thái và mô hình triển khai chi tiết vẫn cần thiết kế.  
**Nguồn chuẩn:** [Đặc tả thống nhất v0.74](../specs/00-unified-specification.md).

Tài liệu xác định ai gửi/nhận thông tin, dữ liệu tối thiểu theo hợp đồng nghiệp vụ và kết quả cần bảo toàn. Các tên trường bên dưới là nhãn khái niệm để thảo luận, chưa phải tên API, event hoặc schema đã chốt. Không đưa ra lựa chọn REST, message broker, cơ sở dữ liệu, framework hay giao thức xác thực. Căn cứ: mục 6, mục 13, mục 18.2.


## 1. Quy ước của hợp đồng

### 1.1. Quyền sở hữu và bên trao đổi

| Luồng | Bên phát sinh / chủ dữ liệu | Bên nhận / trách nhiệm |
|---|---|---|
| Bán hàng ↔ Kho | Kiểm tra khả dụng, hoàn tất xuất giỏ, gửi yêu cầu và nhận kết quả kiểm tra hàng trả. | Kho sở hữu kết quả tồn. |
| Kho → Bán hàng | Kho phát sinh kết quả tiếp nhận/kiểm tra hàng trả. | Bán hàng cập nhật yêu cầu trả; không ghi đè số dư kho. |
| Bán hàng → Phân tích | Dòng bán tại cửa hàng đã hoàn tất và dữ liệu trả riêng. | Phân tích chỉ đọc. |
| Kho → Phân tích | Kho phát sinh tồn, giao dịch, QC, dự báo và đề xuất. | Phân tích đọc/ghép dữ liệu; Kho vẫn là nguồn chuẩn. |

Căn cứ: mục 6, mục 13.1–13.5, FR-04, FR-07, FR-11, FR-17, FR-23, D-07, D-14–D-16.

### 1.2. Envelope logic và dữ liệu chung

Phân biệt lệnh yêu cầu với kết quả đã ghi. Hoàn tất bán, xuất tồn, điều chuyển và nhận hàng trả dùng mã thao tác duy nhất để chống ghi lặp.

| Trường khái niệm | Áp dụng | Quy tắc |
|---|---|---|
| Mã sự kiện duy nhất | Sự kiện liên phân hệ có thể lặp | Bắt buộc về mặt nghiệp vụ; cùng một sự kiện lặp không được giữ/trừ/giải phóng tồn thêm lần nữa. |
| Tham chiếu nghiệp vụ | Giao dịch/dòng bán, điểm tồn, lô, PO, yêu cầu trả, điều chuyển | Dùng mã nguồn chuẩn. |
| SKU và số lượng | Mọi luồng có lượng hàng | Dùng SKU và đơn vị cơ sở do Bán hàng sở hữu; quy đổi trước khi gửi. |
| Thời điểm | Sự kiện có thời điểm xảy ra/ghi nhận | Cần thống nhất định dạng, múi giờ và ý nghĩa từng thời điểm; chưa chọn. |
| Trạng thái nghiệp vụ | Giao dịch bán, thanh toán, hoàn tiền, QC, điều chuyển | Mỗi nguồn sở hữu trạng thái của mình. |
| Phiên bản hợp đồng | Hợp đồng có thay đổi theo thời gian | Cần quy định trong thiết kế tích hợp; chưa đặt số phiên bản hay chính sách tương thích. |
| Bảo vệ dữ liệu | Bán hàng → Kho / Phân tích | Khách lẻ không cần định danh. Chỉ gửi trường nghiệp vụ cần thiết. |

Căn cứ: FR-01, FR-04, FR-07, FR-16–17, FR-22–24, mục 6, mục 13.1–13.5, mục 14, D-07, D-17, D-38.

### 1.3. Phản hồi và lỗi ở mức logic

- **Đã xuất đủ.** Kho ghi kết quả xuất toàn bộ giỏ trong giao dịch của Kho. POS lưu hóa đơn sau xác nhận.
- **Chưa rõ kết quả.** Giữ mã và nội dung để gửi lại. Nếu Kho đã xuất mà POS chưa có hóa đơn và không thể gửi lại, chuyển đối soát theo thiết kế 17.
- **Không thể hoàn tất:** thiếu ít nhất một dòng, điểm không hợp lệ hoặc yêu cầu không thể xử lý. Không ghi xuất một phần.
- **Đã xử lý trước đó:** mã sự kiện đã được áp dụng; không lặp tác động tồn.
- **Xung đột cần xử lý:** số lượng/trạng thái không khớp với sổ nguồn; không âm thầm sửa số dư, phải phát hiện và đưa vào xử lý có truy vết.

Đây là nhóm kết quả logic phục vụ thảo luận hợp đồng, không khóa mã lỗi, giao diện phản hồi hoặc chính sách retry. Cần đặc tả mã lỗi, thời gian chờ, retry, thứ tự và xử lý xung đột trong thiết kế tích hợp. Căn cứ: FR-07, mục 8.2, mục 14, D-08, D-11, mục 18.2. **[THIẾT KẾ CHI TIẾT]**

## 2. Mô hình trạng thái tách biệt

Tên dưới đây mô tả nghiệp vụ bằng ngôn ngữ đặc tả. Nhóm cần thống nhất mã trạng thái lưu/trao đổi; tài liệu này không định nghĩa enum kỹ thuật.

### 2.1. Giao dịch bán và thanh toán

| Trạng thái | Ý nghĩa |
|---|---|
| Nháp | Nhân viên đang lập hoặc chỉnh giỏ. Chưa phát sinh xuất tồn hay doanh số |
| Chưa rõ kết quả | Lượt hoàn tất bị gián đoạn. Giữ nguyên mã và nội dung để thử lại hoặc tra cứu đối soát. Trạng thái này mô tả tình huống xử lý tại quầy |
| Hoàn tất | Nhân viên đã ghi nhận tiền mặt hoặc chuyển khoản đã kiểm tra. Kho đã xuất toàn bộ giỏ tại điểm bán và POS đã lưu hóa đơn |
| Hủy nháp | Người có quyền hủy giỏ trước khi hoàn tất. Không ghi xuất tồn |

### 2.2. Tồn khi bán và trả

Tồn hiển thị dùng để tra trước khi bán. Kho khóa và kiểm tra lại tồn đủ điều kiện, xuất đúng một lần theo FEFO. Thiếu một dòng thì Kho từ chối xuất toàn giỏ. Ca đã xuất nhưng chưa có hóa đơn xử lý theo thiết kế 17. Hàng trả chờ nhận chưa tăng tồn. Chỉ khi thực nhận và kiểm tra mới phân vào khả dụng hoặc cách ly.

### 2.3. Điều chuyển, mua hàng và QC

| Nghiệp vụ | Các mốc trạng thái nghiệp vụ | Điều kiện/tác động |
|---|---|---|
| Điều chuyển | Đề xuất → được duyệt → nguồn xác nhận xuất/đang vận chuyển → điểm đích xác nhận nhận. | Xuất làm giảm tồn nguồn; đích chưa tăng trước xác nhận nhận; ghi chênh lệch/hư hỏng; từng bước chống lặp. |
| Nhận hàng nhà cung cấp | PO đã duyệt → đợt giao/phiếu nhận → chờ kiểm tra/cách ly → QC đạt hoặc ngoại lệ được duyệt → giải phóng; trường hợp không đạt/thiếu vẫn cách ly hoặc từ chối. | Hàng chỉ nhận ở kho trung tâm; đối chiếu PO/chứng từ; PO đã duyệt khóa SKU/số lượng/giá; checklist mỗi lô phải đủ. |
| Ngoại lệ lô dưới ngưỡng | Cách ly → gửi yêu cầu có lý do → quản lý/người có quyền khác duyệt hoặc từ chối → chỉ khi được duyệt mới có thể giải phóng. | Người yêu cầu không tự duyệt; lưu yêu cầu/quyết định/người/thời điểm vào audit. |
| Đề xuất bổ sung | Tính đề xuất điều chuyển/mua → người có quyền chấp nhận/điều chỉnh/từ chối → người dùng lập/duyệt PO theo quy trình. | AI chỉ dự báo; đề xuất là quy tắc nghiệp vụ giải thích được; không tự duyệt, không tự phát hành PO. |

Căn cứ: FR-06, FR-09–14, mục 8.1, mục 9, mục 11, D-04, D-06, D-18–D-20, D-39, D-42.

### 2.4. Trả và hoàn tiền

Hồ sơ trả gắn với giao dịch/dòng bán gốc. Bán hàng ghi nhận trạng thái hoàn tiền thủ công. Kho ghi số lượng thực nhận và kết quả kiểm tra. Giữ nguyên lịch sử bán đã hoàn tất.

## 3. Hợp đồng luồng giữa Bán hàng và Kho

| Lệnh/kết quả | Dữ liệu tối thiểu | Kiểm soát |
|---|---|---|
| Tra cứu khả dụng | Cửa hàng, SKU, lượng | Kiểm tra phạm vi. Chỉ dùng để xem trước |
| Hoàn tất và xuất toàn giỏ | Mã thao tác, mã giao dịch/dòng, cửa hàng, điểm tồn, SKU, lượng cơ sở | Kiểm tra ánh xạ, chống lặp, xuất FEFO toàn giỏ ở Kho và lưu hóa đơn ở POS sau xác nhận |
| Yêu cầu trả / kết quả | Mã yêu cầu, mã giao dịch/dòng gốc, SKU, lượng, điểm, kết quả thực nhận | Kho chỉ ghi sổ khi thực nhận và kiểm tra. Bán hàng xử lý phần hoàn tiền |

Chi tiết tại [thiết kế 17](17-sales-inventory-order-contract.md).

## 4. Hợp đồng dữ liệu cấp cao cho Phân tích

Web Phân tích nội bộ riêng sử dụng dữ liệu đã được cấp quyền từ Bán hàng và Kho. Xác định nguồn, phạm vi điểm, phiên bản hợp đồng, thời gian cập nhật và quy tắc ghép SKU–điểm tồn trước khi kết nối. Phân tích ghi dữ liệu tổng hợp của mình và chỉ đọc nguồn nghiệp vụ.

| Nguồn | Dữ liệu đọc | Quy tắc lọc/quyền riêng tư | Căn cứ |
|---|---|---|---|
| Bán hàng → Phân tích | Mã giao dịch/dòng, SKU, cửa hàng/điểm tồn, lượng cơ sở, thời điểm hoàn tất, giá trị bán nếu được phép. | Dòng trả và khoản hoàn theo dõi riêng. | FR-08, FR-11, FR-22, mục 13.3 |
| Kho → Phân tích | Ảnh chụp tồn, giao dịch nhập/xuất/điều chỉnh/điều chuyển, trạng thái PO/nhận ở mức KPI cần thiết, QC/ngoại lệ, dự báo, đề xuất và tình trạng hết hàng nếu đáng tin cậy. | SKU/điểm tồn/thời gian/đơn vị nhất quán; giá mua chỉ cấp cho vai trò phân tích được phân quyền. | FR-11, FR-23, mục 13.4, D-07, D-16–D-17 |
| Dữ liệu công khai/mô phỏng → năng lực dự báo Kho | Dữ liệu công khai dùng huấn luyện/đánh giá; dữ liệu vận hành còn thiếu được mô phỏng để trình diễn. | Xác minh nguồn công khai trước khi dùng; gắn nhãn dữ liệu mô phỏng riêng; không gộp mô phỏng vào kết quả độ chính xác trên dữ liệu thực. | Mục 10.1, mục 12.1, mục 15.1, D-37 |

Phân tích đọc sự kiện, API hoặc bản trích xuất theo hợp đồng thống nhất; phương thức truyền và cách nạp chưa chọn. Dashboard tối thiểu có độ chính xác dự báo và chỉ số tồn/đáp ứng nhu cầu, lọc theo thời gian/SKU/điểm tồn; KPI phụ thuộc dữ liệu thiếu phải nêu rõ. Không hiển thị lợi nhuận ròng như kết quả đã xác thực. (FR-11, FR-23, mục 12, mục 13.3–13.5, D-16, D-36.)

## 5. Audit, quyền và bảo vệ dữ liệu trong hợp đồng

| Hành động | Nội dung cần lưu/kiểm soát | Căn cứ |
|---|---|---|
| Giữ, giải phóng, xuất, nhận/trả tồn | Người hoặc tác nhân, thời điểm, hành động, đối tượng/mã giao dịch, lượng trước/sau, lý do và tham chiếu sự kiện. | FR-04, FR-24, mục 14, D-38 |
| Giao dịch/thu tiền/trả/hoàn tiền | Tác nhân, điểm, thời gian, trước/sau, lý do và khóa tham chiếu. | FR-22, FR-24 |
| PO/QC/ngoại lệ/điều chuyển | Phiên bản/tham chiếu chứng từ, tác nhân, lý do, quyết định duyệt/từ chối, người yêu cầu/người duyệt và thời điểm. | FR-13–14, FR-24, mục 8.1, D-18–D-20, D-38–D-39 |
| Quyền và cấu hình | Thay đổi cấu hình/người được cấp quyền với giá trị trước/sau và người thay đổi. | FR-24–25, mục 14, D-38, D-43 |
| Truy cập nhật ký | Quản lý xem toàn hệ thống khi được cấp quyền; nhân viên chỉ xem phạm vi kho/cửa hàng phụ trách. | FR-24, mục 14, D-38 |

Các sự kiện kiểm toán phải chỉ được bổ sung qua ứng dụng; vai trò, xác thực, cơ chế lưu giữ và thời hạn lưu chưa được quyết định. Không ghi mật khẩu, OTP hoặc bí mật xác thực. Căn cứ: FR-24, mục 14, D-38.

## 6. Bảng truy vết hợp đồng/trạng thái

| Hợp đồng hoặc trạng thái | Nguồn trong tài liệu | Truy vết đặc tả |
|---|---|---|
| Hoàn tất bán, thanh toán, xuất đủ giỏ, chống lặp và đối soát | Mục 2.1–2.2, 3 | FR-07, FR-15–17, mục 8.2, 13.1 |
| Hủy nháp, trả và hoàn tiền | Mục 2, 3 | FR-22, FR-24 |
| Kết quả nhận hàng trả | Mục 2.2, 3 | FR-04, mục 8.2, mục 13.2, D-14–D-15 |
| PO/QC/điều chuyển | Mục 2.3 | FR-06, FR-13–14, mục 8.1, mục 9, D-18–D-20 |
| Dữ liệu Phân tích chỉ đọc | Mục 4 | FR-11, FR-23, mục 13.3–13.5 |
| Audit và phân quyền | Mục 5 | FR-24–25, mục 14, D-38, D-43 |

## 7. Điểm phụ thuộc và cần xác nhận

- Chốt trường chứng từ chuyển khoản, điều kiện/thẩm quyền chấp thuận trả và ghi chú hoàn tiền. Đối soát khi lỗi hoàn tất theo thiết kế 17.
- Cụ thể hóa mã lỗi, trường chống lặp, ánh xạ cửa hàng–điểm tồn, kiểm thử cạnh tranh và định nghĩa dữ liệu KPI.

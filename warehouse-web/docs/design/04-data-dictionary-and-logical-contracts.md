# 04 — Từ điển dữ liệu và hợp đồng logic

**Trạng thái:** Bản thiết kế dữ liệu logic đầu tiên; trường và tên gọi là khái niệm, chưa phải lược đồ vật lý hay schema/API cuối cùng. PostgreSQL và stack đã được chốt sau đó tại thiết kế 07; giao thức và phương thức triển khai chi tiết vẫn cần thiết kế.  
**Nguồn chuẩn:** [Đặc tả thống nhất v0.74](../specs/00-unified-specification.md).

Tài liệu cụ thể hóa dữ liệu và trao đổi giữa ba phân hệ Bán hàng, Kho và Phân tích. Không thay đổi nghiệp vụ, phạm vi MVP, ID FR/D hoặc các quyết định đã chốt. Nội dung phụ thuộc nguồn/tài khoản tích hợp, ánh xạ dữ liệu, chuẩn thời gian và tiêu chí QC được đánh dấu **[CẦN XÁC NHẬN]** hoặc **[THIẾT KẾ CHI TIẾT]**.

## 1. Quy ước dữ liệu

1. Bảng dưới đây mô tả thực thể, thuộc tính và quan hệ logic; chưa xác định kiểu dữ liệu vật lý, tên cột, lược đồ, API hay định dạng message. (Mục 6, 13, FR-01, FR-11, D-07, D-17.)
2. Phân hệ sở hữu dữ liệu là nguồn chuẩn duy nhất để ghi/cập nhật nghiệp vụ. Phân hệ tiêu thụ tham chiếu mã và nhận kết quả; không tự ghi vào dữ liệu do phân hệ khác sở hữu. (Mục 6, FR-01, FR-04, FR-07, FR-11, D-07, D-14–D-17.)
3. Mọi lượng liên phân hệ dùng đơn vị cơ sở chung của SKU. Quy đổi trước khi gửi; kiểu lưu `NUMERIC(18,6)` và bước lượng hợp lệ theo SKU đã được chốt tại `13-inventory-core-technical-contracts.md`. Giá trị bước và hệ số quy đổi cụ thể cần xác minh theo dữ liệu SKU. (FR-01, D-17.)
4. Sự kiện có thể lặp phải có mã duy nhất để Kho/Bán hàng xử lý lặp an toàn; cùng một sự kiện không tạo thêm lần giữ, xuất, giải phóng hoặc hoàn trả. (FR-07, mục 8.2, mục 14, D-07, D-11.)
5. Tách giao dịch bán, thanh toán, xuất tồn và hoàn tiền theo chủ sở hữu.
6. Phân tích chỉ nhận dữ liệu cần cho KPI. Giao dịch khách lẻ không cần mã khách.

## 2. Mã dùng chung và chủ sở hữu

| Mã/khái niệm | Chủ sở hữu | Quy tắc dùng | Tình trạng |
|---|---|---|---|
| SKU | Bán hàng/danh mục chung | Dùng cùng mã cho sản phẩm, dòng đơn, lô, tồn, dự báo và KPI. Không tạo danh mục SKU riêng ở Kho. | Đã chốt. FR-01, mục 6, D-07, D-17 |
| Đơn vị cơ sở | Bán hàng/danh mục chung | Mọi số lượng gửi liên phân hệ dùng đơn vị cơ sở của SKU; số lượng/đơn vị hiển thị được quy đổi trước khi gửi. | `NUMERIC(18,6)` và bước lượng theo SKU đã chốt ở thiết kế 13; giá trị bước cụ thể cần xác minh. FR-01, D-17 |
| Mã điểm tồn | Kho | Xác định vị trí số dư, giữ chỗ, giao dịch và lô. Bán hàng dùng điểm phục vụ để yêu cầu tồn; Phân tích dùng để ghép/lọc dữ liệu. | Chủ sở hữu và ánh xạ một cửa hàng–một điểm tồn đã chốt ở thiết kế 15; mã thực tế cần cấu hình. Mục 6, 18.2, D-07 |
| Mã cửa hàng và điểm tồn | Kho | Chỉ bán tại điểm tồn ánh xạ của cửa hàng. | FR-15, thiết kế 15 |
| Mã giao dịch và dòng bán | Bán hàng | Dùng đối chiếu xuất tồn, bán hoàn tất và hàng trả. | FR-07, FR-11, FR-22 |
| Mã sự kiện | Phân hệ phát sinh | Phân biệt từng yêu cầu/kết quả liên phân hệ và chống xử lý trùng. | Tính duy nhất đã chốt; cơ chế cấp mã và lưu dấu nhận đã nhận thuộc thiết kế tích hợp. FR-07, mục 8.2, mục 14, D-07 |
| Mã lô | Kho | `lot_id` nội bộ định danh mỗi lô nhận; mã lô bên ngoài được giữ để đối chiếu, không tự gộp các lần nhận trùng mã. | Quy tắc định danh ở thiết kế 13; chuẩn/độ dài mã ngoài và xử lý mã không đọc được cần thiết kế. FR-05, FR-14, D-20 |
| Mã sự kiện kiểm toán | Năng lực audit dùng chung | Định danh bản ghi kiểm toán liên quan đến thao tác/nghiệp vụ đã được lưu. | Trường và cách lưu cần được cụ thể hóa; không khóa công nghệ lưu trữ. FR-24, mục 14, D-38 |

## 3. Từ điển dữ liệu khái niệm

Trong cột thuộc tính, “bắt buộc” nghĩa là cần để giữ đúng quy tắc nghiệp vụ đã chốt; không đồng nghĩa tên trường hoặc kiểu vật lý đã khóa. “Khi áp dụng” giữ nguyên điều kiện trong đặc tả và không tự mở rộng thành bắt buộc.

### 3.1. Bán hàng

| Thực thể | Thuộc tính khái niệm chính | Quan hệ/chủ sở hữu | Căn cứ và nội dung còn mở |
|---|---|---|---|
| Sản phẩm/SKU | Mã, tên, danh mục, mã vạch, đơn vị cơ sở và giá bán. | Bán hàng sở hữu. | FR-01 |
| Giao dịch bán | Mã giao dịch, cửa hàng, điểm tồn, người lập, trạng thái nháp/hoàn tất/hủy nháp, tổng tiền, thời điểm. | Một giao dịch có nhiều dòng, khách lẻ không cần hồ sơ. | FR-15–18, FR-21 |
| Dòng bán | Mã dòng, SKU, lượng cơ sở và giá bán áp dụng. | Tham chiếu giao dịch. | FR-07, FR-11 |
| Thanh toán | Giao dịch, phương thức tiền mặt hoặc chuyển khoản, số tiền, người xác nhận, thời điểm. | Bán hàng ghi nhận sau kiểm tra. | FR-17, mục 18 |
| Hồ sơ trả và hoàn tiền | Giao dịch/dòng gốc, lượng yêu cầu, lý do, trạng thái, kết quả kiểm tra Kho và trạng thái hoàn tiền. | Bán hàng lưu hồ sơ và cập nhật hoàn tiền thủ công. Chứng từ hoàn nếu có. | FR-22 |

### 3.2. Kho

| Thực thể | Thuộc tính khái niệm chính | Quan hệ/chủ sở hữu | Căn cứ và nội dung còn mở |
|---|---|---|---|
| Kho/cửa hàng/điểm tồn | Mã, tên, loại và ánh xạ điểm bán–điểm tồn. | Kho sở hữu. | FR-02, FR-15, thiết kế 15 |
| Vị thế tồn | SKU, điểm tồn, lô khi áp dụng; tồn thực tế, giữ chỗ, khả dụng, cách ly, đang về; thời điểm ảnh chụp nếu là snapshot. | Kho là nguồn chuẩn; tổng thể hiện các giao dịch kho. Không cho Bán hàng/Phân tích ghi thay đổi số dư. | FR-03–05, mục 8.2, D-02, D-07. Quy tắc ảnh chụp/tính lại là thiết kế chi tiết. |
| Giao dịch kho | Mã giao dịch, loại tác động, SKU, điểm tồn, lô khi áp dụng, lượng đơn vị cơ sở, thời điểm, người/tác nhân, lý do, chứng từ/tham chiếu nghiệp vụ. | Ghi nhận nhập/xuất/kiểm kê/điều chỉnh/giữ/bàn giao/nhận trả/điều chuyển; làm căn cứ số dư và audit. | FR-04, FR-24, mục 8–9, 14, D-07, D-38. Danh mục mã giao dịch và kiểm soát chỉnh sửa cần chi tiết hóa. |
| Lô hàng | `lot_id` nội bộ, mã lô bên ngoài, SKU, ngày hết hạn khi áp dụng, điểm tồn, lượng theo trạng thái tồn. | Gắn với đợt giao/phiếu nhận và checklist QC; xuất theo FEFO khi có hạn dùng. | FR-05, FR-14, mục 8.1, D-20, D-39; quy tắc định danh ở thiết kế 13. Chuẩn mã lô và cấu hình SKU không có hạn dùng còn mở. |
| Giữ chỗ/dòng giữ chỗ | Tham chiếu nghiệp vụ, SKU, điểm và lượng cơ sở. | Kho sở hữu cho luồng có sử dụng giữ. | FR-03, FR-06 |
| Nhà cung cấp/bảng giá/hợp đồng | Mã nhà cung cấp, phiên bản giá/hợp đồng, thời hạn hiệu lực, SKU và giá mua áp dụng. | Kho sở hữu; giá đã duyệt còn hiệu lực là nguồn cho PO; không sửa hồi tố. | FR-13, mục 8.1, D-18–D-19. Trường hồ sơ/kiểm tra nhà cung cấp còn trong mục 18.2. |
| Đơn mua/dòng PO | Mã PO, người lập, trạng thái duyệt, SKU, lượng, giá khóa khi duyệt, phiên bản giá/hợp đồng tham chiếu, người duyệt và thời điểm. | Mua hàng lập; Quản lý có quyền trong phạm vi mua hàng của chuỗi duyệt trước phát hành; không tự phát hành bởi đề xuất AI/quy tắc. | FR-09–10, FR-13, mục 8.1, D-06, D-18–D-19; hồ sơ người duyệt chốt tại thiết kế 03. |
| Đợt giao/phiếu nhận/dòng nhận | Mã đợt giao/phiếu, PO tham chiếu, chứng từ giao, SKU, lượng thực nhận, mã lô, hạn dùng và người nhận. | Chỉ nhận hàng nhà cung cấp tại kho trung tâm; sai lệch bị giữ để xử lý, không sửa PO/giá qua phiếu nhận. | FR-13–14, mục 8.1, D-04, D-18–D-20. Loại/trường chứng từ và giao nhiều lần **[CẦN XÁC NHẬN]**. |
| Checklist QC/kết quả QC | Mã phiếu/lô, hạng mục checklist đã quy định, kết quả/bằng chứng khi áp dụng, nhân viên QC, thời điểm, kết quả giải phóng/cách ly/từ chối. | QC thực hiện sau ghi nhận nhận hàng; chỉ lô đạt checklist và ngưỡng mới được giải phóng thông thường; tách người nhận/QC khi có thể. | FR-14, mục 8.1, D-20, D-39. Checklist cụ thể, tiêu chí đạt, ngưỡng và điều kiện ảnh/quét **[CẦN XÁC NHẬN]**. |
| Yêu cầu ngoại lệ QC | Lô/SKU, lý do, người yêu cầu, quyết định, người duyệt, thời điểm và lượng được quyết định. | Quản lý có phạm vi tại kho trung tâm duyệt ngoại lệ lô dưới ngưỡng; người yêu cầu không tự duyệt. | FR-14, FR-24, mục 8.1, D-20, D-38–D-39; thẩm quyền đã được ánh xạ tại thiết kế 03. |
| Điều chuyển/dòng điều chuyển | Mã điều chuyển, điểm nguồn/đích, SKU/lô, lượng, người lập/người duyệt, trạng thái xuất/đang vận chuyển/nhận, chênh lệch và thời điểm. | Kho sở hữu; đích chỉ tăng tồn khi xác nhận nhận; đề xuất cần Quản lý chuỗi trong phạm vi duyệt. | FR-06, FR-09–10, mục 9, D-04, D-06, D-18. |
| Kết quả nhận hàng trả | Mã yêu cầu trả, lượng thực nhận, lượng nhập lại khả dụng, lượng cách ly, kết quả và người kiểm tra. | Kho gửi kết quả cho Bán hàng; chỉ lượng thực nhận/đủ điều kiện mới nhập khả dụng. | FR-04, mục 8.2, mục 13.2, D-14–D-15, D-23. |
| Dự báo/đề xuất bổ sung | SKU, cửa hàng bán lẻ, ngày/tuần dự báo; lần chạy/mô hình/nguồn dữ liệu/chất lượng; đề xuất điều chuyển/mua, căn cứ và trạng thái duyệt. | Kho/AI sở hữu dự báo và đề xuất; Phân tích tiêu thụ để báo cáo; người có quyền duyệt, không tự động phát hành PO. | FR-08–11, mục 10–11, D-05–D-06, D-37, D-42. Bộ dữ liệu và mô hình được xác minh/chọn sau baseline. |

### 3.3. Phân tích, phân quyền và audit

| Thực thể | Thuộc tính khái niệm chính | Quan hệ/chủ sở hữu | Căn cứ và nội dung còn mở |
|---|---|---|---|
| Dòng bán phân tích | Mã giao dịch/dòng, SKU, cửa hàng/điểm, lượng cơ sở, thời điểm hoàn tất và giá trị nếu được phép. | Bán hàng cung cấp. | FR-08, FR-11 |
| Dữ liệu tồn/giao dịch phân tích | SKU, điểm tồn, lô nếu cần, thời gian, trạng thái/loại giao dịch, lượng cơ sở; trạng thái QC/PO/dự báo/đề xuất khi cần KPI. | Kho cấp bản ghi/ảnh chụp; Phân tích chỉ đọc. | FR-11, FR-23, mục 13.4, D-07, D-16–D-17. Cách trích/nạp/chụp thời gian chưa chốt. |
| Data Mart/KPI | Chỉ số, khoảng thời gian, SKU/điểm lọc được, nguồn dữ liệu và cảnh báo thiếu/chất lượng. | Phân tích sở hữu; số đo hiệu quả vận hành trong phạm vi dữ liệu có sẵn. | FR-23, mục 12, 13.5, D-16–D-17, D-36. Không tính lợi nhuận ròng hoặc ROI trong sản phẩm. |
| Tài khoản/quyền/phạm vi | Mã tài khoản nội bộ, một hoặc nhiều hồ sơ quyền, các điểm được phân công, hiệu lực phân quyền và tác nhân cấp/thu hồi. | Năng lực quyền dùng chung; Quản trị viên gán/thu hồi; thay đổi có audit; không gộp kết hợp làm mất nguyên tắc tách người lập/người duyệt. | FR-02, FR-24–25, mục 14, D-38, D-43; chi tiết cơ chế xác thực chưa khóa. |
| Bản ghi audit | Tác nhân, điểm, thời gian, hành động, đối tượng, trước/sau và lý do. | Ghi cho thao tác quan trọng theo phân hệ. | FR-24 |

## 4. Hợp đồng logic liên phân hệ

Tên thông điệp và thuộc tính dưới đây là nhãn khái niệm dùng chung thảo luận, không phải tên API/event cuối cùng. Bảng hợp đồng chi tiết về trạng thái và nguyên tắc xử lý ở `02-integration-contracts-and-state-flows.md`.

| Lệnh/sự kiện logic | Hướng/chủ sở hữu | Dữ liệu nghiệp vụ tối thiểu | Kết quả và ràng buộc | Truy vết |
|---|---|---|---|---|
| Tra cứu khả dụng | Bán hàng → Kho | Cửa hàng/điểm, SKU, lượng. | Chỉ xem trước theo quyền. | FR-07, FR-15 |
| Xuất toàn giỏ khi hoàn tất | Bán hàng → Kho | Mã thao tác, giao dịch/dòng, cửa hàng/điểm, SKU và lượng. | Kho kiểm tra toàn giỏ, ghi xuất FEFO và trả xác nhận để POS lưu hóa đơn. Mã bán dùng cho gửi lại và đối soát. | FR-07, FR-17, mục 13.1 |
| Dòng bán hoàn tất | Bán hàng → Kho/Phân tích | Mã giao dịch/dòng, SKU, cửa hàng/điểm, lượng, thời điểm hoàn tất và giá trị nếu được phép. | Không bao gồm nháp/hủy nháp. | FR-08, FR-11, mục 13.3 |
| Yêu cầu trả hàng đã chấp thuận | Bán hàng → Kho | Mã sự kiện; mã yêu cầu trả/đơn/dòng; SKU, điểm nhận, lượng dự kiến, thời điểm. | Tạo theo dõi hàng chờ nhận; không làm tăng tồn khi mới chấp thuận. | FR-04, mục 13.2; D-14 |
| Kết quả kiểm tra hàng trả | Kho → Bán hàng | Mã sự kiện; mã yêu cầu trả; lượng thực nhận, lượng nhập khả dụng, lượng cách ly, kết quả và thời điểm. | Bán hàng cập nhật yêu cầu trả; Kho là nguồn chuẩn tồn; sự kiện lặp xử lý an toàn. | FR-04, mục 13.2; D-14–D-15, D-23 |
| Dữ liệu tồn/kho cho KPI | Kho → Phân tích | SKU, điểm tồn, lượng theo trạng thái hoặc thay đổi giao dịch, thời điểm, mã giao dịch; dữ liệu QC/dự báo/đề xuất khi cần KPI. | Phân tích chỉ đọc; đơn vị cơ sở và mã điểm nhất quán; nêu giới hạn khi thiếu dữ liệu. | FR-11, FR-23; mục 13.4–13.5; D-07, D-16–D-17, D-36 |

## 5. Quy tắc bao gói và kiểm tra dữ liệu

### 5.1. Nội dung phải bảo toàn

- **Định danh:** mỗi dữ liệu tham chiếu liên phân hệ dùng mã chuẩn của chủ sở hữu; không tạo mã SKU/điểm tồn song song gây lệch. (FR-01, mục 6, D-07, D-17.)
- **Số lượng:** dùng đơn vị cơ sở của SKU; đơn vị đo và lượng phải cùng quy tắc trước khi tính tồn/KPI. (FR-01, D-17.)
- **Xuất toàn giỏ.** Kho kiểm tra và xuất toàn bộ giỏ tại một điểm trong giao dịch riêng của Kho. POS chỉ báo hoàn tất sau xác nhận xuất và lưu hóa đơn.
- **Trả hàng:** chỉ tăng tồn khi thực nhận và có kết quả kiểm tra.
- **Bán hoàn tất:** nguồn dữ liệu dự báo và KPI là dòng bán tại quầy hoàn tất. Trả/hoàn tiền ghi riêng.
- **Chống lặp:** cùng mã sự kiện không áp dụng tác động tồn lần thứ hai; kết quả yêu cầu phải tham chiếu được yêu cầu/sự kiện gốc. (FR-07, mục 8.2, mục 14, D-07, D-11.)
- **Audit:** lưu tác nhân, đối tượng, điểm, thời gian, trước/sau và lý do cho thao tác quan trọng.
- **Quyền:** thông tin người thực hiện và điểm phụ trách phải phù hợp quyền được gán; thay đổi quyền/phạm vi phải audit. Ma trận hiện hành tại tài liệu 03. (FR-02, FR-12, FR-24–25, D-38, D-43.)
- **Phân tích:** chỉ đọc dữ liệu cần thiết, dữ liệu mô phỏng có nhãn riêng.

### 5.2. Envelope thông điệp — đề xuất thiết kế

Các thông tin trong bảng này là cấu trúc thảo luận **[THIẾT KẾ ĐỀ XUẤT]**, chưa khóa giao thức, tên trường, chuẩn timestamp hoặc lược đồ sự kiện.

| Thành phần logic | Vai trò | Trạng thái |
|---|---|---|
| Mã sự kiện/thông điệp duy nhất | Chống xử lý lặp và đối chiếu yêu cầu–kết quả. | Tính duy nhất bắt buộc theo FR-07/mục 14; cách sinh, phạm vi duy nhất và lưu dấu đã nhận cần chốt. |
| Loại thông điệp | Phân biệt yêu cầu, kết quả và sự kiện nghiệp vụ. | Cần danh mục tên khi thống nhất hợp đồng; không khóa giá trị tại tài liệu này. |
| Phiên bản hợp đồng | Cho biết cấu trúc logic được phát hành theo phiên bản nào. | Mục 13.5/18.2 yêu cầu thiết kế; chính sách tương thích chưa chốt. |
| Thời điểm nghiệp vụ | Đối chiếu thời điểm hoàn tất bán, xuất tồn, nhận trả và QC. | Dùng thời điểm máy chủ thống nhất. |
| Bên phát sinh và định danh nghiệp vụ | Xác định phân hệ nguồn, đơn/điểm/SKU và bản ghi liên quan. | Chủ sở hữu và mã dùng chung theo mục 2; tên trường chưa khóa. |
| Mã tương quan yêu cầu–kết quả | Theo dấu một luồng nhiều bước. | **[THIẾT KẾ ĐỀ XUẤT]** để hỗ trợ truy vết; nhóm cần xác nhận có đưa vào hợp đồng không. |
| Tác nhân/lý do | Ghi người/tác nhân và lý do cho thao tác cần kiểm soát. | Bắt buộc theo từng quy tắc nghiệp vụ/audit; không phải mọi thông điệp cần mọi trường. |

## 6. Truy vết thiết kế

| Thành phần dữ liệu/hợp đồng | Yêu cầu/quyết định liên quan |
|---|---|
| SKU, đơn vị cơ sở và mã liên phân hệ | FR-01; mục 6, 13.5; D-07, D-17 |
| Chủ sở hữu và dữ liệu bán hàng/kho/phân tích | Mục 6; FR-04, FR-07, FR-11, FR-23; D-07, D-14–D-17 |
| Giao dịch bán, dòng bán và thanh toán tại quầy | FR-07, FR-15–18, FR-21, mục 8.2, 13.1 |
| Lô, tồn, giao dịch, PO, nhận hàng, QC | FR-03–06, FR-13–14; mục 8.1–9; D-04, D-18–D-20, D-38–D-39 |
| Hủy nháp, trả và hoàn tiền | FR-04, FR-22, FR-24, mục 13.2 |
| Dự báo, đề xuất và dữ liệu KPI | FR-08–11, FR-23; mục 10–13; D-05–D-07, D-16–D-17, D-36–D-37, D-42 |
| Phân quyền, audit và quyền riêng tư | FR-02, FR-12, FR-24–25; mục 14, 18.2; D-38, D-40, D-43; thiết kế 03 |
| API/sự kiện, xác thực, timestamp, phiên bản, mapping địa điểm | Mục 6, 13.1–13.5, 18.2; FR-07, FR-11, D-07 |

## 7. Nội dung còn mở và phụ thuộc

### 7.1. Nhóm/giảng viên cần xác nhận

- Chốt trường xác nhận chuyển khoản, điều kiện trả và ghi chú đối soát trong thiết kế chi tiết.
- **Checklist/ngưỡng QC:** tiêu chí chi tiết, bằng chứng khi áp dụng, giá trị ngưỡng theo SKU/nhóm và xử lý dữ liệu thiếu/không rõ. (FR-14, mục 8.1, D-20, D-39, mục 18.2.) **[CẦN XÁC NHẬN]**

### 7.2. Thiết kế/tích hợp cần hoàn thiện

- Cụ thể hóa các trường bắt buộc và thao tác hoàn tất đồng bộ với Kho theo thiết kế 17.
- Cụ thể hóa giao thức/API/sự kiện, xác thực giữa phân hệ, timestamp/múi giờ, phiên bản, mã lỗi, retry/timeout, nhận sự kiện và xử lý xung đột. Chưa khóa công nghệ hoặc transport. (Mục 6, 13.5, 14, 18.2.)
- Cấu hình mã cửa hàng ↔ điểm tồn thực tế theo quan hệ một–một ở thiết kế 15.
- Xác minh giấy phép/trường/lịch sử dataset công khai; đánh dấu rõ dữ liệu mô phỏng; thiết lập baseline trước khi chọn mô hình. (Mục 10.1–10.3, 12.1, D-37, mục 18.2.)
- Chốt quy ước biểu diễn và làm tròn tiền trong thiết kế Bán hàng.

## 8. Nguyên tắc không suy diễn trong thiết kế

- Các trường định danh, sự kiện, nội dung payload ở đây không phải lược đồ cuối; không suy ra database hay framework.
- Tham số QC và nội dung đối soát theo cấu hình hoặc quyết định nghiệp vụ đã chốt.
- Không truyền PII sang Phân tích và không ghi bí mật xác thực vào audit.
- Phạm vi bán tại quầy và thanh toán thủ công theo đặc tả v0.74.
- Mọi trường được xác định là “bắt buộc” ở bản này phải truy được về FR/D/mục đã nêu; thông tin còn thiếu ghi **[CẦN XÁC NHẬN]** hoặc **[THIẾT KẾ ĐỀ XUẤT]**.

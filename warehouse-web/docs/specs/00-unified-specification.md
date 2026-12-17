# Đặc tả thống nhất cho đề tài: Xây dựng hệ thống quản lý bán hàng và chuỗi kho hàng tích hợp trí tuệ nhân tạo hỗ trợ dự báo nhu cầu và tối ưu hóa tồn kho

## 1. Thông tin tài liệu

| Thuộc tính | Giá trị |
|---|---|
| Tên đề tài lớn | Xây dựng hệ thống quản lý bán hàng và chuỗi kho hàng tích hợp trí tuệ nhân tạo hỗ trợ dự báo nhu cầu và tối ưu hóa tồn kho |
| Tên đề tài nhánh | Nghiên cứu và xây dựng hệ thống quản lý kho hàng tích hợp trí tuệ nhân tạo hỗ trợ dự báo nhu cầu và gợi ý nhập hàng |
| Phiên bản | 0.76 |
| Trạng thái | MVP gồm ba web nội bộ với ba cơ sở dữ liệu riêng. Bán hàng gọi Kho qua HTTP khi hoàn tất bán. Phân tích đọc dữ liệu từ Bán hàng và Kho. Quyết định hiện hành ở mục 17, các chi tiết cần thiết kế ở mục 18. |
| Phạm vi | Bán hàng tại cửa hàng, Kho và Phân tích trong hệ thống bán lẻ nhiều điểm |
| Phương pháp | Spec-Driven Development; các phần đã chốt có thể triển khai trước; hoàn thiện hợp đồng tích hợp chi tiết cho từng phần trong giai đoạn thiết kế |

Tài liệu mô tả bối cảnh, phạm vi nghiệp vụ MVP, yêu cầu chức năng, quy tắc tồn kho, AI dự báo và ranh giới dữ liệu. Phạm vi được xác định ở mục 5; yêu cầu và quy tắc chi tiết nằm ở mục 7–11; tiêu chí nghiệm thu ở mục 12; hợp đồng tích hợp cấp cao ở mục 13. Quyết định đã chốt và nội dung còn mở được tách riêng tại mục 17–18. Tài liệu chưa khóa ngôn ngữ lập trình, framework hoặc kiến trúc triển khai.

## 2. Tóm tắt quyết định

Đồ án mô phỏng chuỗi bán lẻ B2C thực phẩm đóng gói và FMCG. Nhân viên đăng nhập web nội bộ, bán tại cửa hàng được phân công và giao hàng trực tiếp cho khách tại quầy. Nhân viên ghi nhận tiền mặt hoặc chuyển khoản đã kiểm tra. Khách lẻ mua hàng không cần tài khoản hay hồ sơ. Kho và Admin Panel có khu điều hướng riêng theo quyền.

Bán hàng sở hữu danh mục và giao dịch tại cửa hàng. Kho quản lý điểm tồn, sổ tồn, mua hàng, QC, điều chuyển, dự báo và gợi ý bổ sung. Phân tích tổng hợp KPI từ dữ liệu nghiệp vụ.

## 3. Bối cảnh và vấn đề

Đồ án gồm ba phân hệ có dữ liệu liên quan:

1. Bán hàng tại cửa hàng. Quản lý danh mục, giá bán, giao dịch, thanh toán và xử lý hàng trả theo quyền. Cung cấp dữ liệu dòng bán cho Kho và Phân tích.
2. Kho hàng: quản lý tồn tại nhiều điểm, dự báo nhu cầu và gợi ý bổ sung.
3. Phân tích dữ liệu: web nội bộ riêng cho người được cấp quyền, lấy dữ liệu từ Bán hàng và Kho để tổng hợp báo cáo và KPI.

Nếu mỗi cửa hàng chỉ dựa vào kinh nghiệm hoặc một ngưỡng tồn cố định, chuỗi có thể thiếu hàng tại một điểm trong khi điểm khác còn dư, đặt hàng quá muộn hoặc giữ hàng vượt nhu cầu. Mục tiêu của phân hệ kho là tạo tồn kho đáng tin cậy theo từng địa điểm và cung cấp căn cứ định lượng cho quyết định bổ sung.

## 4. Mô hình kinh doanh và người dùng

### 4.1. Mô hình được chọn

- Doanh nghiệp vận hành nhiều cửa hàng bán lẻ thực phẩm đóng gói và FMCG cho người tiêu dùng cuối.
- Doanh nghiệp có một kho trung tâm vật lý làm cổng nhận hàng bắt buộc từ nhà cung cấp và kiểm tra đầu vào; cửa hàng là các điểm tồn bán lẻ được cấp hàng từ kho trung tâm. Không ghi nhận nhập trực tiếp từ nhà cung cấp vào cửa hàng trong MVP. Phần mềm quản lý tập trung cho phép người có quyền xem tổng quan toàn chuỗi, đồng thời giới hạn nhân viên theo điểm tồn và vai trò được giao.
- Danh mục sản phẩm của đồ án tập trung vào sản phẩm đóng gói khô, đồ uống, bánh kẹo và hàng tiêu dùng nhanh có hạn sử dụng tương đối dài.
- Nhân viên bán hàng ghi nhận giao dịch tại cửa hàng được phân công. Khách thanh toán và nhận hàng tại quầy.
- Nhân viên kho và mua hàng thực hiện nghiệp vụ tại khu Kho. Quản trị viên quản lý tài khoản và quyền trong Admin Panel.

Căn cứ lựa chọn: Báo cáo thị trường nội địa Việt Nam 2025 của Bộ Công Thương ước tính thực phẩm chiếm 34,1% doanh số bán lẻ hàng hóa, so với 11,3% của nhóm thiết bị và đồ gia dụng. Nghiên cứu xu hướng thương mại điện tử 2025 của Q&Me ghi nhận groceries & food tăng nhanh trong các nhóm được khảo sát. Đây là căn cứ chọn bối cảnh minh họa; khả năng thực nghiệm AI vẫn phụ thuộc vào bộ dữ liệu nhóm có thể sử dụng.

Nguồn: [Báo cáo thị trường nội địa Việt Nam 2025 — Bộ Công Thương](https://dms.gov.vn/documents/d/guest/bc-ttnd-2025-pdf); [Vietnam E-commerce Trend 2025 — Q&Me](https://qandme.net/en/report/viet-nam-ec-trend-in-viet-nam-2025.html).

### 4.2. Khách hàng tổ chức mục tiêu và giá trị của hệ thống

Khách hàng mục tiêu của phần mềm là doanh nghiệp bán lẻ B2C vận hành kho trung tâm và nhiều cửa hàng tiện lợi. Đồ án hỗ trợ kết nối bán tại quầy, tồn kho, nhận hàng/QC, điều chuyển, bổ sung hàng và phân tích.

Phần mềm giúp doanh nghiệp nối giao dịch tại quầy với sổ tồn và theo dõi kết quả bán theo cửa hàng. Quản lý dùng dự báo, kiểm soát hàng nhận và điều chuyển để hỗ trợ giảm thiếu hàng, dư hàng và hết hạn. Hiệu quả được đánh giá bằng dữ liệu và KPI. Thương mại hóa phần mềm và chi phí triển khai nằm ngoài MVP.

### 4.3. Vai trò

| Vai trò | Nhiệm vụ |
|---|---|
| Quản trị viên | Quản lý tài khoản, quyền và cấu hình dùng chung |
| Quản lý chuỗi | Theo dõi nhiều kho/cửa hàng, duyệt đề xuất nhập và điều chuyển |
| Quản lý kho/cửa hàng | Theo dõi tồn, kiểm kê, tiếp nhận và xử lý đề xuất tại địa điểm được giao |
| Nhân viên kho | Nhập, xuất, kiểm kê, soạn hàng và xác nhận điều chuyển |
| Phụ trách mua hàng thuộc hồ sơ Quản lý kho | Quản lý nhà cung cấp và bảng giá, lập PO theo giá hiệu lực, phối hợp nhà cung cấp và theo dõi hàng đang về |
| Nhân viên nhận hàng trung tâm | Đối chiếu giao hàng với đơn mua đã duyệt, ghi nhận số lượng thực nhận, SKU, lô và hạn sử dụng; không được sửa giá/điều khoản đơn mua hoặc tự duyệt chất lượng |
| Phụ trách kiểm tra chất lượng thuộc hồ sơ Quản lý kho | Ghi nhận checklist và bằng chứng kiểm tra; giải phóng hoặc cách ly/từ chối hàng theo quyền được cấp; tách quyền với thao tác nhận hàng khi có thể |
| Nhân viên bán hàng tại cửa hàng | Lập giao dịch, ghi nhận thanh toán, hoàn tất bán và xử lý hàng trả theo quyền tại điểm được giao |
| Khách mua tại quầy | Thanh toán và nhận hàng tại cửa hàng. Không cần tài khoản hoặc hồ sơ để mua lẻ |

**Phân quyền Web Kho:** Web Kho có ba hồ sơ Quản trị, Quản lý kho và Nhân viên kho. Quản trị quản lý tài khoản, phạm vi và danh mục; các quyền nghiệp vụ hoặc duyệt được kiểm tra riêng. Quản lý kho thực hiện công việc quản lý tồn, mua hàng, QC và phê duyệt theo phân công. Nhân viên kho thực hiện nghiệp vụ vận hành tại điểm được giao. Khi tạo tài khoản Kho mới, hồ sơ có bộ quyền mặc định, có thể giới hạn hoặc bổ sung trong phạm vi hồ sơ. Quản lý kho mặc định có phạm vi toàn bộ điểm, kể cả điểm tạo mới, và có thể giới hạn theo danh sách. Nhân viên kho chỉ thao tác tại điểm được giao. Tài khoản cũ giữ quyền thao tác và phạm vi đã cấp trong quá trình chuyển đổi. Danh mục dùng chung được tra cứu theo quyền danh mục; quyền xem tồn, lập chứng từ và phê duyệt vẫn được kiểm tra theo hành động và điểm khi áp dụng. Giữ tách người lập và người duyệt, lưu audit khi cấp hoặc thu hồi quyền. Hồ sơ xác thực dùng chung và phạm vi đọc của Bán hàng/Phân tích tiếp tục dùng hợp đồng hiện hành. (FR-02, FR-10, FR-12–14, FR-24–25; D-18–D-20, D-38, D-44.)

## 5. Phạm vi MVP

### 5.1. Bao gồm

- **Giao diện nội bộ:** Bán hàng, Kho và Admin Panel có điều hướng riêng. Tổng quan Admin chỉ đọc theo quyền. Tác vụ và phê duyệt nằm tại khu nghiệp vụ tương ứng. Quản trị viên quản lý tài khoản và quyền tại mục riêng.
- **Web Phân tích nội bộ riêng:** cung cấp dashboard, bộ lọc và báo cáo trên dữ liệu được phép đọc từ Bán hàng và Kho. Phân tích ghi kết quả tổng hợp trong phạm vi dữ liệu mình sở hữu.
- **Kho, mua hàng và QC:** quản lý kho trung tâm, cửa hàng, tồn theo SKU/điểm tồn/lô, hạn sử dụng, FEFO, kiểm kê và điều chuyển. Nhà cung cấp chỉ giao vào kho trung tâm. Giá mua lấy từ bảng giá/hợp đồng đã duyệt; đơn mua không tự phát hành. Hàng nhận phải đối chiếu chứng từ, hoàn thành checklist QC và được giải phóng trước khi khả dụng hoặc điều chuyển. Sai lệch và lô dưới ngưỡng vào luồng ngoại lệ có người duyệt. Quy tắc chi tiết tại FR-02–06, FR-13–14 và mục 8.1–9.
- **Bán tại quầy:** mỗi giao dịch gắn một cửa hàng và một điểm tồn. Nhân viên kiểm tra toàn bộ giỏ, ghi nhận tiền mặt hoặc chuyển khoản đã kiểm tra và hoàn tất bán. Kho xuất theo FEFO đúng một lần, khách nhận hàng tại chỗ.

- **Hủy, trả và hoàn tiền:** hủy giao dịch nháp không làm biến động tồn. Hàng đã bán được xử lý bằng hồ sơ trả liên kết giao dịch gốc. Kho ghi nhận thực nhận và kết quả kiểm tra; Bán hàng ghi nhận hoàn tiền thủ công theo quyền.
- **Dự báo và phân tích:** dự báo nhu cầu theo ngày trong 30 ngày, đề xuất điều chuyển/mua theo quy tắc và quyền duyệt. Phân tích đọc dữ liệu dòng bán tại cửa hàng đã hoàn tất và dữ liệu Kho để tổng hợp KPI.

### 5.2. Ngoài phạm vi MVP

- Website công khai, tự đặt hàng, tài khoản khách và OTP. MVP không có luồng giao hàng cho khách, kể cả giao do nhân viên tạo. Không triển khai chọn cửa hàng theo địa chỉ hoặc phí giao hàng.

- Ứng dụng di động riêng, thiết bị quầy chuyên dụng và tích hợp hãng vận chuyển.
- VNPAY, COD, tự đối soát chuyển khoản và tự chuyển tiền hoàn.
- Loyalty, voucher và khuyến mãi tại quầy. Phân nhóm khách/RFM và gợi ý sản phẩm bằng AI.
- Quản lý vị trí vật lý chi tiết theo Zone–Rack–Shelf–Bin, tối ưu đường lấy hàng hoặc robot kho.
- Đặt hàng tự động, tự động phê duyệt đề xuất hoặc tự động chọn nhà cung cấp bằng AI.

- Kế toán công nợ và thanh toán nhà cung cấp.
- Phân hệ kế toán hoặc tính lợi nhuận ròng toàn doanh nghiệp; công cụ tính ROI/lợi ích tài chính trực tiếp trong sản phẩm. Nếu cần quy đổi KPI vận hành thành tiền, nhóm trình bày cách ước tính và giả định trong báo cáo đồ án.
- Biên nhận mô phỏng trong MVP không cần tách riêng dòng thuế; không tự đặt thuế suất hoặc cam kết tích hợp hóa đơn điện tử. Nếu sau này phạm vi có hóa đơn bán hàng, nhóm cần rà soát yêu cầu và dữ liệu thuế riêng.

## 6. Ranh giới ba phân hệ và chủ sở hữu dữ liệu

| Dữ liệu/nghiệp vụ | Nguồn dữ liệu chính | Phân hệ sử dụng |
|---|---|---|
| Mã sản phẩm, SKU, tên, danh mục, mã vạch, đơn vị cơ sở | Bán hàng/danh mục chung | Kho, phân tích |
| Giá bán, giao dịch tại quầy và dòng bán, thanh toán, hủy nháp, hồ sơ trả và hoàn tiền | Bán hàng | Kho nhận yêu cầu kiểm tra và xuất tồn, phản hồi kiểm tra hàng trả. Phân tích đọc dòng bán hoàn tất |
| Mã kho/cửa hàng/điểm tồn và ánh xạ, tồn thực tế/khả dụng/giữ chỗ/cách ly, lô/hạn, sổ giao dịch, điều chuyển và kết quả kiểm tra hàng trả | Kho | Bán hàng, Phân tích |
| Nhà cung cấp, bảng giá/hợp đồng đã duyệt, đơn mua/giá mua được khóa, phiếu nhận hàng và kết quả QC; tham số bổ sung như thời gian giao hàng, tồn an toàn, MOQ, bội số đóng gói | Kho | Mua hàng, phân tích |
| Dự báo và đề xuất bổ sung | Kho/AI | Quản lý kho, phân tích |
| Data Mart, KPI, dashboard và mô hình phân tích | Phân tích | Vai trò được phân quyền |

**Quy tắc liên phân hệ.** Bán hàng và Kho phối hợp hoàn tất toàn bộ giỏ tại điểm bán. Kho ghi xuất lô đúng một lần và phản hồi kết quả kiểm tra hàng trả. Phân tích đọc dữ liệu nghiệp vụ theo hợp đồng.

Các phân hệ dùng chung mã SKU, mã điểm tồn, đơn vị cơ sở và mã sự kiện chống xử lý trùng. API, xác thực, định dạng thời gian và phiên bản sự kiện được cụ thể hóa trong thiết kế tích hợp tại mục 13.

Trong MVP, AI chỉ dự báo nhu cầu thuộc phân hệ kho; đề xuất bổ sung dựa trên quy tắc nghiệp vụ có thể giải thích. RFM/phân nhóm khách, gợi ý voucher hoặc sản phẩm bằng AI và phát hiện bất thường bằng AI nằm ngoài MVP.

### 6.1. Quy tắc danh mục dùng trong Web Kho

- Quyền tra cứu Danh mục cho phép xem mã và thông tin nhận diện chuẩn. Hệ thống kiểm tra riêng quyền xem tồn, lịch sử, chỉnh sửa và thao tác nghiệp vụ tại từng điểm. Khi người có quyền tạo điểm tồn lưu thành công, hồ sơ mới xuất hiện ngay trong Danh mục mà không phát sinh quyền xem số dư tại điểm đó.

- Mỗi đối tượng có một mã định danh duy nhất trong danh mục tương ứng.
- Khi người dùng nhập chính xác mã hợp lệ trong phạm vi được phép, hệ thống chọn hồ sơ tương ứng và tự điền thông tin tham chiếu vào biểu mẫu.
- Khi người dùng nhập một phần mã hoặc tên, hệ thống hiển thị danh sách gợi ý trong phạm vi được phép để người dùng chọn.
- Người có quyền khai báo và cập nhật hồ sơ tại danh mục do phân hệ tương ứng quản lý. Biểu mẫu nghiệp vụ chọn mã đã được khai báo trong danh mục chuẩn. Ví dụ, SKU dùng khi lập đơn mua, điều chuyển, kiểm kê và tra cứu tồn là cùng một mã sản phẩm chuẩn.
- Không xóa cứng đối tượng đã phát sinh giao dịch. Khi cần dừng sử dụng, người có quyền chuyển trạng thái theo quy tắc của danh mục tương ứng. Hồ sơ, chứng từ và lịch sử liên quan vẫn tra cứu được theo quyền.

## 7. Yêu cầu chức năng

| ID | Yêu cầu |
|---|---|
| FR-01 | Hệ thống tham chiếu danh mục sản phẩm và đơn vị cơ sở do phân hệ bán hàng sở hữu; không tạo một danh mục sản phẩm độc lập gây lệch mã. Mọi số lượng gửi giữa phân hệ bán hàng, kho và phân tích đều dùng đơn vị cơ sở chung của SKU. |
| FR-02 | Người có quyền tạo, cập nhật trạng thái và phân quyền truy cập kho/điểm tồn. Người tạo thấy ngay hồ sơ mới trong Danh mục theo mục 6.1. |
| FR-03 | Hệ thống hiển thị tồn thực tế, đã giữ chỗ, khả dụng, cách ly và đang về theo sản phẩm, kho, và lô khi có áp dụng. |
| FR-04 | Nhập, xuất, kiểm kê, điều chỉnh và tiếp nhận/kiểm tra hàng trả phải tạo giao dịch có thời điểm, người thực hiện, lý do và tham chiếu chứng từ. Hàng trả được chấp thuận nhưng chưa nhận phải được theo dõi riêng và không làm tăng tồn. Sau khi kiểm tra, kho gửi số lượng thực nhận và kết quả nhập lại tồn/cách ly về bán hàng để cập nhật yêu cầu trả. |
| FR-05 | Khi nhập sản phẩm quản lý hạn sử dụng, người dùng ghi nhận số lô và ngày hết hạn; khi xuất/soạn, hệ thống ưu tiên lô hết hạn sớm nhất còn hợp lệ (FEFO). |
| FR-06 | Người dùng lập và theo dõi điều chuyển giữa hai kho bất kỳ; việc điều chuyển không làm tăng tồn kho đích trước khi xác nhận nhận hàng. |
| FR-07 | POS gửi yêu cầu xuất toàn giỏ đến Kho tại điểm tồn ánh xạ. Kho kiểm tra và ghi xuất theo FEFO trong một giao dịch của Kho. Thiếu bất kỳ dòng nào thì chặn hoàn tất và không xuất một phần. POS chỉ báo thành công khi Kho xác nhận đã xuất và POS đã lưu hóa đơn. Gửi lại cùng mã và nội dung không ghi lặp. Ca Kho đã xuất nhưng POS chưa có hóa đơn được xử lý theo mục 8.2 và 13.1. |
| FR-08 | Tạo, lưu và tra cứu dự báo theo ngày cho từng SKU–cửa hàng trong 30 ngày. Nhu cầu bổ sung kho trung tâm suy ra từ các cửa hàng. Nguồn lịch sử nghiệp vụ là dòng giao dịch bán tại cửa hàng đã hoàn tất. Giao dịch nháp/hủy không tính, hàng trả theo dõi riêng. |
| FR-09 | Hệ thống tạo đề xuất điều chuyển hoặc mua bổ sung, lưu căn cứ đầu vào và trạng thái xử lý. |
| FR-10 | Quản lý chuỗi trong phạm vi được giao chấp nhận, điều chỉnh hoặc từ chối đề xuất điều chuyển/mua bổ sung; hệ thống không tự phê duyệt hoặc tự phát hành đơn mua. |
| FR-11 | Kho cung cấp dữ liệu tồn, lịch sử, dự báo và đề xuất cho Phân tích. Bán hàng cung cấp từng dòng giao dịch tại cửa hàng đã hoàn tất theo hợp đồng dữ liệu. |
| FR-12 | Người có quyền xem tổng quan toàn chuỗi và tìm kiếm/lọc theo kho/điểm tồn; nhân viên chỉ xem hoặc thao tác tại phạm vi được phân quyền. |
| FR-13 | Hệ thống quản lý bảng giá/hợp đồng nhà cung cấp đã được duyệt theo phiên bản và thời hạn hiệu lực; không sửa hồi tố mức giá đã áp dụng. Quản lý kho có quyền lập PO dùng giá đang có hiệu lực. Trước khi phát hành, một Quản lý kho khác có quyền duyệt PO cấp chuỗi phải duyệt đơn. Giá ngoài mức hiệu lực bị chặn; chỉ được lập ngoại lệ kèm chứng từ và do Quản lý chuỗi có quyền mua hàng, khác người lập ngoại lệ, duyệt. Khi PO được duyệt, SKU, số lượng và giá mua bị khóa; người nhận hàng không được sửa. Hàng nhà cung cấp giao phải được nhận tại kho trung tâm và đối chiếu với PO, chứng từ giao. Sai lệch bị chặn để xử lý; không âm thầm ghi nhận theo giá do người nhận nhập. |
| FR-14 | Hàng nhận tại kho trung tâm ở trạng thái chờ kiểm tra/cách ly. Với mỗi lô, hệ thống bắt buộc hoàn thành checklist QC điện tử gồm đối chiếu SKU, số lượng, bao bì/niêm phong, mã lô và hạn sử dụng; lưu ảnh hoặc quét mã khi áp dụng. Hệ thống so sánh hạn sử dụng còn lại với ngưỡng tối thiểu cấu hình theo SKU/nhóm hàng. Quản lý kho có quyền QC tại điểm nhận được giải phóng lô đạt checklist và ngưỡng. Hàng dưới ngưỡng tiếp tục cách ly; chỉ được giải phóng khi có ngoại lệ kèm lý do do Quản lý có phạm vi tại kho trung tâm duyệt, khác người yêu cầu. Hệ thống ghi nhật ký yêu cầu ngoại lệ, lý do, quyết định duyệt/từ chối, người yêu cầu/người duyệt và thời điểm. Chỉ lượng có checklist đầy đủ, đạt ngưỡng hoặc có ngoại lệ được duyệt mới được giải phóng vào tồn khả dụng. Hàng không đạt, checklist thiếu hoặc chưa rõ phải tiếp tục cách ly/từ chối. Tách người nhận hàng với QC khi có thể. Kiểm nghiệm phòng thí nghiệm ngoài MVP. |
| FR-15 | Nhân viên chỉ lập giao dịch tại cửa hàng được cấp quyền. Mỗi giao dịch gắn một cửa hàng và điểm tồn tương ứng, không chia giỏ qua nhiều cửa hàng. |
| FR-16 | Nhân viên có quyền lập, xem và hoàn tất giao dịch tại cửa hàng trong phạm vi được giao. Giao dịch có trạng thái nháp, hoàn tất hoặc hủy nháp. Hệ thống lưu người thao tác và thời điểm. |
| FR-17 | Nhân viên ghi nhận thanh toán tiền mặt đã nhận hoặc chuyển khoản đã kiểm tra trước khi hoàn tất bán. Khách nhận hàng tại quầy. Giao dịch hoàn tất và xuất tồn có cùng kết quả thành công hoặc thất bại. |
| FR-18 | Cho phép bán cho khách lẻ mà không cần tạo tài khoản hoặc hồ sơ khách. |
| FR-19 | Quy tắc voucher của luồng online đã ngừng áp dụng từ v0.74. |
| FR-20 | Quy tắc OTP cho tài khoản khách đã ngừng áp dụng từ v0.74. |
| FR-21 | Tổng tiền bán tại quầy bằng tổng thành tiền các dòng theo giá bán ghi nhận trên giao dịch. |
| FR-22 | Nhân viên có quyền hủy giao dịch nháp. Hàng trả sau khi hoàn tất bán lập hồ sơ riêng liên kết giao dịch gốc. Kho ghi thực nhận và kết quả kiểm tra trước khi cập nhật tồn. Bán hàng ghi nhận hoàn tiền thủ công với trạng thái chưa xử lý, đã hoàn hoặc cần đối soát. Mã/chứng từ hoàn là tùy chọn. |
| FR-23 | Web Phân tích nội bộ riêng tổng hợp và hiển thị KPI vận hành từ dữ liệu Bán hàng và Kho. Tối thiểu gồm độ chính xác dự báo và chỉ số tồn/đáp ứng nhu cầu. Có thể thêm hết hàng, tồn vượt nhu cầu và hàng hết hạn/ghi giảm khi dữ liệu đủ tin cậy. KPI lọc được theo thời gian, SKU và điểm tồn trong phạm vi quyền. Nêu rõ khi thiếu dữ liệu. Không tính lợi nhuận ròng toàn doanh nghiệp hoặc khẳng định KPI là khoản tiết kiệm/lợi nhuận thực tế. |
| FR-24 | Ghi audit cho các thay đổi quan trọng về tồn kho, bán/thanh toán/trả/hoàn tiền, PO/QC/ngoại lệ, quyền và cấu hình. Lưu tác nhân, điểm, thời điểm, hành động, tham chiếu, trước/sau, lý do và người yêu cầu/quyết định nếu áp dụng. Nhật ký chỉ được bổ sung. Quản lý và nhân viên chỉ xem theo quyền và phạm vi. Quản trị viên gán/thu hồi quyền có audit. Không ghi mật khẩu hoặc bí mật xác thực. |
| FR-25 | Bán hàng tại quầy, Quản lý kho và Phân tích có web nội bộ theo phạm vi nghiệp vụ tương ứng. Tổng quan Admin chỉ đọc theo quyền/phạm vi. Quản trị viên gán/thu hồi hồ sơ quyền và phạm vi ở mục riêng, có audit. Thao tác và phê duyệt nằm ở khu nghiệp vụ theo quyền, phạm vi và nguyên tắc tách người lập/người duyệt khi áp dụng. |

## 8. Quy tắc nghiệp vụ tồn kho

### 8.1. Nhận hàng nhà cung cấp và kiểm soát giá/chất lượng

Nhà cung cấp giao hàng tới kho trung tâm; không nhập thẳng hàng nhà cung cấp vào tồn cửa hàng trong MVP. Giá mua trên đơn mua phải lấy từ bảng giá/hợp đồng nhà cung cấp đã được duyệt và còn hiệu lực. Nếu cần giá khác, hệ thống chặn việc duyệt/phát hành đơn mua cho tới khi có ngoại lệ kèm chứng từ và được người có quyền khác duyệt. Khi đơn mua đã được duyệt, SKU, số lượng và giá mua là dữ liệu chuẩn để đối chiếu; nhân viên nhận hàng không được tự sửa giá hoặc điều khoản. Hệ thống ghi nhận tham chiếu chứng từ giao hàng/hóa đơn nhà cung cấp để so sánh với đơn mua; kế toán công nợ và thanh toán vẫn ngoài phạm vi MVP.

Quy trình nhận hàng:

1. Hệ thống tải đơn mua đã duyệt và tạo đợt giao dự kiến tại kho trung tâm.
2. Nhân viên nhận hàng ghi nhận SKU và số lượng thực tế, lô/hạn dùng, tham chiếu chứng từ; dùng quét mã khi mã hàng/lô hỗ trợ, nếu không thì nhập vào trường có kiểm soát và đính kèm bằng chứng cần thiết.
3. Hệ thống tự đối chiếu với đơn mua và giá từ bảng giá/hợp đồng đã duyệt. SKU không khớp, số lượng vượt hoặc thiếu, giá/chứng từ giá không khớp, lô/hạn không hợp lệ, hạn sử dụng còn lại dưới ngưỡng cấu hình hoặc dữ liệu bắt buộc thiếu sẽ tạo ngoại lệ và giữ phần hàng liên quan ở trạng thái chờ xử lý/cách ly. Không sửa giá mua đã duyệt ngay trong phiếu nhận.
4. Nhân viên kiểm tra chất lượng phải hoàn thành checklist điện tử cho từng lô: đúng SKU/mặt hàng, số lượng, bao bì/niêm phong và tình trạng nhìn thấy được, nhãn, mã lô, hạn dùng và chứng từ áp dụng. Hệ thống so sánh hạn còn lại với ngưỡng tối thiểu cấu hình theo SKU/nhóm hàng. Lưu ảnh hoặc kết quả quét mã khi áp dụng; checklist thiếu trường bắt buộc không thể gửi yêu cầu giải phóng. MVP không có kiểm nghiệm phòng thí nghiệm.
5. Người có quyền QC giải phóng lượng đạt ngưỡng hoặc có ngoại lệ được quản lý/người được phân quyền duyệt; người tạo yêu cầu ngoại lệ không được tự duyệt yêu cầu của mình. Yêu cầu, lý do, quyết định, người yêu cầu/người duyệt và thời điểm được lưu trong nhật ký kiểm toán. Lượng lỗi, sai, dưới ngưỡng chưa được duyệt hoặc chưa xác minh tiếp tục bị cách ly/từ chối. Chỉ lượng đã giải phóng mới tăng tồn khả dụng tại kho trung tâm và đủ điều kiện lập điều chuyển tới cửa hàng.

Tách quyền lập/duyệt đơn mua, nhận hàng và quyết định QC. Người nhận không sửa giá hoặc điều khoản; người tạo yêu cầu ngoại lệ không tự duyệt yêu cầu của mình. Các quyết định và thay đổi được ghi nhật ký theo FR-24. Phần mềm kiểm soát quy trình và bằng chứng đã ghi nhận nhưng không tự xác minh được sự thật vật lý; không dùng AI thay cho kết luận QC.

Các cổng trên kiểm soát luồng dữ liệu và quyền trên phần mềm, không tự chứng minh sự thật vật lý nếu người dùng cùng khai báo sai hoặc bằng chứng bị làm giả. Vì vậy MVP yêu cầu bằng chứng có nguồn gốc và quy trình ghi nhận có cấu trúc; kiểm nghiệm phòng thí nghiệm, tích hợp xác minh hóa đơn điện tử/nhà cung cấp và cảm biến chuyên dụng chưa nằm trong phạm vi nếu nhóm chưa có nguồn dữ liệu/thiết bị. Không dùng AI thay cho kết luận QC vật lý.

### 8.2. Bán tại quầy và tác động tồn kho

Tồn thực tế là lượng tại điểm tồn. Lượng đang giữ hoặc cách ly thuộc tồn vật lý và không nằm trong lượng khả dụng. Cửa hàng được bổ sung qua điều chuyển nội bộ.

| Thao tác | Tác động |
|---|---|
| Lập, sửa hoặc hủy giỏ nháp | Chưa giữ, chưa xuất và chưa ghi doanh số |
| Hoàn tất bán sau khi nhân viên ghi nhận thanh toán | POS gọi Kho đồng bộ. Kho kiểm tra lại tại đúng điểm tồn, ghi xuất đủ giỏ theo FEFO và xác nhận. POS lưu hóa đơn rồi báo thành công để giao hàng tại quầy |
| Kho từ chối xuất vì thiếu hàng hoặc sai ánh xạ | Không hoàn tất bán và không xuất một phần. Bán hàng đối soát khoản đã nhận nếu có trước khi thu thêm hoặc hoàn tiền |
| Chưa rõ kết quả hoặc Kho đã xuất nhưng POS chưa có hóa đơn | Giữ nguyên giao dịch và dùng **Kiểm tra và thử lại** trên đúng giỏ với cùng mã, cùng nội dung. Kho trả kết quả đã ghi nếu đã xuất. Nhân viên tránh thu thêm tiền |
| Mất giỏ gốc hoặc không thể thử lại | Quản lý được cấp quyền tra và đánh dấu **Cần đối soát** tại Kho. Đối chiếu mã giao dịch, số lượng, chứng từ thanh toán và tình trạng giao hàng với Bán hàng. Không tự đảo xuất hoặc ghi doanh số |
| Khách trả hàng sau khi mua | Tạo hồ sơ trả liên kết giao dịch gốc. Kho ghi thực nhận, nhập lại lượng còn bán được và cách ly lượng không đủ điều kiện |

Bán hàng sở hữu giao dịch và thanh toán. Kho sở hữu sổ tồn. Không dùng trạng thái giao vận khách để xác định thời điểm xuất hoặc dữ liệu bán hoàn tất.

## 9. Quy trình điều chuyển nội bộ

1. Người dùng hoặc hệ thống lập đề xuất điều chuyển với kho nguồn, kho nhận, sản phẩm/lô và số lượng. Nguồn ưu tiên là kho trung tâm; điều chuyển trực tiếp giữa cửa hàng chỉ theo quyền/duyệt được cấu hình.
2. Người có quyền duyệt đề xuất.
3. Khi kho nguồn xác nhận xuất, lượng hàng giảm khỏi tồn thực tế nguồn và được ghi là đang vận chuyển.
4. Khi kho nhận xác nhận, lượng hàng tăng vào tồn thực tế đích; hệ thống lưu chênh lệch hoặc hư hỏng nếu có.
5. Mỗi bước được ghi sổ và chống xử lý trùng.

Chỉ hàng đã được giải phóng sau nhận/QC mới được điều chuyển từ kho trung tâm. MVP không tối ưu tuyến đường hoặc chi phí vận tải. Không điều chuyển lượng làm kho nguồn xuống dưới nhu cầu dự báo và tồn an toàn được cấu hình cho nguồn.

## 10. AI dự báo nhu cầu

### 10.1. Bài toán và dữ liệu

Đơn vị dự báo là **SKU × cửa hàng bán lẻ × ngày**. Dữ liệu nghiệp vụ lấy từ dòng bán đã hoàn tất tại cửa hàng. Giao dịch nháp hoặc đã hủy không tính. Hàng trả theo dõi riêng. Nhu cầu tại trung tâm suy ra từ các cửa hàng và kế hoạch điều chuyển.

Đầu vào ưu tiên:

- Lịch sử lượng bán theo ngày, sản phẩm và cửa hàng/kho xuất.
- Lịch, thứ trong tuần, tuần/tháng và ngày lễ.
- Giá bán và khuyến mãi áp dụng nếu phân hệ bán hàng có dữ liệu đáng tin cậy; đây là dữ liệu bổ sung, không bắt buộc để chạy dự báo. Khi thiếu hoặc chất lượng không đạt, hệ thống vẫn dự báo và ghi nhận hạn chế dữ liệu.
- Tình trạng hết hàng/không bán được theo SKU–điểm tồn để nhận diện doanh số bị giới hạn bởi thiếu hàng, nếu dữ liệu đáng tin cậy. Đây là dữ liệu bổ sung; thiếu dữ liệu không chặn dự báo và phải được ghi nhận là hạn chế.
- Thời gian giao hàng để dùng ở bước gợi ý bổ sung, không coi đây là nhãn bán hàng.

Nếu thiếu khuyến mãi hoặc dấu thời gian hết hàng, hệ thống phải ghi nhận hạn chế dữ liệu; không giả định doanh số quan sát luôn phản ánh đầy đủ nhu cầu.

**Phương án kết hợp đã chốt:** dùng dữ liệu bán hàng công khai để huấn luyện/đánh giá dự báo; dữ liệu vận hành còn thiếu như tồn kho, lô hàng và lead time được mô phỏng để trình diễn luồng hệ thống. Nguồn công khai dự kiến là [Store Sales – Time Series Forecasting của Corporación Favorita trên Kaggle](https://www.kaggle.com/competitions/store-sales-time-series-forecasting/overview). Trước khi sử dụng, kiểm tra điều khoản, trường dữ liệu và khả năng đánh giá chân trời 30 ngày; nếu nguồn không phù hợp thì chọn nguồn công khai khác mà không đổi phương án kết hợp. Dữ liệu mô phỏng phải được đánh dấu riêng. Favorita thuộc nhà bán lẻ ở Ecuador, không đại diện trực tiếp cho thị trường Việt Nam.

### 10.2. Đầu ra

- Dự báo số lượng theo ngày cho 30 ngày tiếp theo tại từng sản phẩm – cửa hàng bán lẻ.
- Tổng dự báo có thể xem theo 7, 14 và 30 ngày.
- Thời điểm tạo, khoảng thời gian dữ liệu, phiên bản mô hình và trạng thái chất lượng dữ liệu.
- Mức tin cậy/khoảng dự báo chỉ hiển thị khi mô hình tạo được kết quả có ý nghĩa.

### 10.3. Phạm vi nghiên cứu mô hình

- Dùng một mô hình cơ sở đơn giản để làm mốc so sánh.
- Sau khi kiểm tra bộ dữ liệu, chọn tối đa hai mô hình ứng viên phù hợp; Prophet hoặc mô hình học máy dùng đặc trưng trễ là các ứng viên từ đề cương. Không mặc định triển khai đồng thời ARIMA, SARIMAX, XGBoost, LightGBM, Prophet và deep learning.
- Tách dữ liệu theo thời gian và đánh giá cuốn chiếu; không chia ngẫu nhiên các ngày giữa train/test.
- Nếu một SKU–cửa hàng thiếu lịch sử, đánh dấu độ tin cậy thấp và dùng phương án cơ sở/nhóm sản phẩm hoặc quy tắc tồn tối thiểu đã cấu hình; không khẳng định mô hình cá thể chính xác khi không đủ dữ liệu.

## 11. Gợi ý bổ sung hàng

AI chỉ dự báo nhu cầu. Tính ngưỡng, số lượng và nguồn bổ sung là quy tắc nghiệp vụ có thể giải thích.

Tại cửa hàng, tính mức cần bổ sung cho từng sản phẩm từ dự báo theo ngày trong thời gian giao nội bộ và tồn an toàn. Hệ thống xét lượng đã giữ chỗ, hàng cách ly và các đợt điều chuyển đã xác nhận đang về. Kho trung tâm được tính như điểm phân phối: nhu cầu bổ sung từ nhà cung cấp dựa trên nhu cầu tổng hợp của các cửa hàng, các điều chuyển đã lên kế hoạch/đang về và tồn an toàn trung tâm; không dùng doanh số tại kho trung tâm.

Định nghĩa vị thế tồn cho từng sản phẩm tại điểm tồn:

```text
Tồn khả dụng = Tồn thực tế - Đã giữ chỗ - Hàng cách ly
Vị thế tồn = Tồn khả dụng + Lượng nhập/điều chuyển đã xác nhận đang về
Điểm đặt hàng lại = Nhu cầu dự báo trong thời gian giao hàng + Tồn kho an toàn
Thiếu hụt = max(0, Điểm đặt hàng lại - Vị thế tồn)
```

Khi vị thế tồn cửa hàng xuống ngưỡng cần bổ sung:

1. Tính lượng dư đã qua QC tại kho trung tâm sau khi giữ đủ nhu cầu phân phối và tồn an toàn trung tâm.
2. Ưu tiên đề xuất điều chuyển lượng dư từ kho trung tâm tới cửa hàng.
3. Nếu còn thiếu ở cửa hàng nhưng có cửa hàng khác dư, có thể đề xuất điều chuyển cửa hàng–cửa hàng theo quyền/duyệt được cấu hình.
4. Tính thiếu hụt toàn chuỗi tại kho trung tâm và tạo đề xuất mua từ nhà cung cấp đã cấu hình; đơn mua được lập/duyệt theo quy trình người dùng, không tự phát hành.
5. Áp dụng số lượng đặt tối thiểu (MOQ) và bội số đóng gói nếu có.
6. Hiển thị dự báo, tồn thực tế/khả dụng, hàng đang về, thời gian giao hàng, tồn an toàn, quy tắc làm tròn và lý do đề xuất.

Người có quyền phải duyệt. Hệ thống không tự gửi đơn mua hoặc biến đề xuất thành đơn đã phát hành. Tối ưu EOQ, tồn an toàn động và tự chọn nhà cung cấp không thuộc MVP; có thể nghiên cứu sau nếu dữ liệu và thời gian cho phép.

## 12. Đánh giá và tiêu chí nghiệm thu

### 12.1. Đánh giá dự báo

- So sánh mô hình được chọn với mô hình cơ sở trên cùng các mốc thời gian.
- Đánh giá độ chính xác trên dữ liệu bán hàng lịch sử công khai đã được xác minh; dùng tách dữ liệu theo thời gian. Dữ liệu mô phỏng chỉ dùng bổ sung cho trình diễn luồng nghiệp vụ hoặc kịch bản giả định, không gộp vào kết quả độ chính xác như dữ liệu thực.
- Báo cáo MAE, RMSE và WAPE hoặc MASE. Chỉ dùng MAPE cho tập con không có giá trị thực tế bằng 0; nêu rõ cách xử lý số 0.
- Đánh giá theo nhiều SKU–cửa hàng hoặc nhóm sản phẩm, không chỉ báo cáo một kết quả gộp.
- Nếu dữ liệu tồn kho đủ, mô phỏng tác động đến thiếu hàng, mức phục vụ, tồn bình quân và rủi ro hết hạn. Không đặt ngưỡng chính xác dự báo trước khi kiểm tra bộ dữ liệu.

### 12.2. Điều kiện nghiệm thu MVP

- Kiểm tra độc lập quyền tra cứu Danh mục và quyền nghiệp vụ. Nhân viên thấy mã điểm dùng chung nhưng bị chặn đọc tồn hoặc ghi chứng từ tại điểm ngoài phạm vi. Quản lý kho có phạm vi toàn bộ được áp dụng quyền đã cấp cho cả điểm mới. Tài khoản chuyển đổi giữ quyền nghiệp vụ và phạm vi cũ.
- Nhân viên dùng Web Bán hàng tại quầy và Web Quản lý kho theo phạm vi được cấp. Tổng quan Admin chỉ đọc. Quản trị viên quản lý quyền tại mục riêng và thay đổi có audit.
- Số dư từng sản phẩm/kho/lô khớp với sổ giao dịch; không có thay đổi tồn không truy vết được.
- Nhân viên có quyền lập giao dịch khách lẻ tại cửa hàng được phân công, chọn SKU và số lượng, ghi nhận tiền mặt hoặc chuyển khoản đã kiểm tra.
- Giỏ nháp và hủy nháp không làm biến động tồn. Nếu thiếu bất kỳ dòng nào, không hoàn tất bán và không xuất tồn một phần.
- Bán bình thường trên cấu hình ba cơ sở dữ liệu phải có đúng một hóa đơn hoàn tất và đúng một lần xuất toàn giỏ. Hóa đơn tham chiếu được lần xuất đúng điểm và sổ tồn khớp số lượng theo lô. POS chỉ báo thành công sau khi Kho xác nhận và hóa đơn đã lưu.
- Giả lập mất phản hồi và lỗi POS lúc lưu hóa đơn sau khi Kho đã ghi xuất. Kiểm chứng trạng thái trung gian có bút toán xuất nhưng chưa có hóa đơn. Gửi lại cùng mã và nội dung phải khôi phục đúng một hóa đơn, giữ nguyên bút toán và lượng khả dụng sau lần xuất đầu. Cùng mã nhưng nội dung khác phải bị từ chối.
- Nếu mất giỏ và không thể gửi lại, người có quyền tra được lần xuất theo mã và điểm, đối chiếu với POS và lưu ghi chú **Cần đối soát** có audit. Thao tác ghi chú, chờ xử lý hoặc hết thời gian chờ không tự tăng tồn, tạo hóa đơn hay ghi hoàn tiền. Chi tiết 11 ca ở [hợp đồng nghiệm thu POS–Kho](../warehouse/POS_WAREHOUSE_CONTRACT.md#5-ca-nghiệm-thu).
- Khách nhận hàng tại quầy. Không có màn hình hoặc trạng thái giao vận, phí giao hàng, OTP hay tích hợp cổng thanh toán.


- Các thao tác quan trọng theo FR-24 đều tạo bản ghi nhật ký có người/tác nhân, thời điểm, hành động, đối tượng, giá trị trước/sau và lý do; nhật ký không thể sửa/xóa qua ứng dụng. Quản lý được phân quyền xem toàn hệ thống; nhân viên chỉ xem lịch sử thuộc kho/cửa hàng mình được phân công.
- Hàng trả tham chiếu giao dịch gốc. Kho chỉ cập nhật tồn sau khi thực nhận và kiểm tra, hàng không đủ điều kiện bán tiếp được cách ly. Hoàn tiền được ghi nhận riêng.
- Mọi hàng mua từ nhà cung cấp được nhận ở kho trung tâm; hàng chưa đối chiếu đơn mua, chưa hoàn thành checklist QC điện tử bắt buộc theo lô, chưa đạt ngưỡng hạn sử dụng còn lại tối thiểu cấu hình theo SKU/nhóm hàng hoặc chưa được QC giải phóng không thể thành tồn khả dụng và không thể điều chuyển tới cửa hàng. Lô dưới ngưỡng phải cách ly và chỉ được giải phóng khi ngoại lệ có lý do do quản lý/người được phân quyền duyệt; người tạo yêu cầu không được tự duyệt. Yêu cầu và quyết định phải có nhật ký kiểm toán.
- Giá trên đơn mua được lấy từ bảng giá/hợp đồng nhà cung cấp đã duyệt còn hiệu lực; giá ngoài mức hiệu lực bị chặn tới khi người khác duyệt ngoại lệ có chứng từ. Phiếu nhận không cho người nhận sửa giá mua/điều khoản; sai lệch bắt buộc vào luồng ngoại lệ có phê duyệt và lưu lịch sử.
- Điều chuyển giữ đúng trạng thái nguồn – đang vận chuyển – đích, chỉ lấy hàng trung tâm đã QC giải phóng và không tính hàng đang đi là tồn thực tế của kho nhận.
- Mỗi SKU–cửa hàng bán lẻ có dự báo theo ngày tối đa 30 ngày và xem được tổng 7/14/30 ngày; đề xuất bổ sung kho trung tâm dựa trên nhu cầu tổng hợp cửa hàng.
- Mô hình được đánh giá trên tách dữ liệu theo thời gian và so sánh với mô hình cơ sở.
- Dự báo vẫn được tạo khi thiếu dữ liệu hết hàng; nếu thiếu, hệ thống ghi nhận hạn chế dữ liệu thay vì coi doanh số thấp là nhu cầu thấp đã xác nhận.
- Đề xuất nhập/điều chuyển giải thích được đầu vào, ưu tiên nguồn trung tâm đã QC giải phóng, xét hàng đang về và quy cách đặt hàng, đồng thời cần người duyệt.
- Sự kiện lặp không làm trừ/giữ tồn lặp; quyền truy cập giới hạn theo vai trò và kho được giao; quyền lập/duyệt đơn mua, nhận hàng, xử lý ngoại lệ và giải phóng QC được kiểm soát riêng.
- Người được cấp quyền truy cập web Phân tích riêng, xem KPI tổng hợp từ dòng bán tại cửa hàng đã hoàn tất và dữ liệu Kho. Kiểm thử quyền lọc và xem theo phạm vi, truy vết về hai nguồn và xác nhận Phân tích không ghi ngược dữ liệu nghiệp vụ.
- Dashboard phân tích lọc được KPI theo thời gian, SKU và điểm tồn; hiển thị tối thiểu độ chính xác dự báo cùng chỉ số tồn/đáp ứng nhu cầu. Chỉ số phụ thuộc dữ liệu hết hàng hoặc hàng hết hạn chỉ xuất hiện khi nguồn đủ tin cậy; dữ liệu thiếu được nêu rõ và dashboard không trình bày lợi nhuận ròng như một kết quả đã xác thực.
- Số lượng trong sự kiện bán hàng, tồn kho và dữ liệu phân tích nhất quán theo đơn vị cơ sở chung của SKU.


### 12.3. Đánh giá hiệu quả vận hành

- Phân hệ phân tích trình bày KPI vận hành tương ứng với dữ liệu nguồn, tối thiểu gồm độ chính xác dự báo và chỉ số tồn/đáp ứng nhu cầu; tình trạng hết hàng, tồn vượt nhu cầu dự kiến và hàng hết hạn/ghi giảm chỉ báo cáo khi có dữ liệu đủ tin cậy.
- Báo cáo đồ án có thể quy đổi một số KPI thành lợi ích tiền tệ ước tính để giải thích giá trị với doanh nghiệp mục tiêu; phải công khai công thức, nguồn dữ liệu và giả định. Kết quả ước tính không phải lợi nhuận kế toán hoặc cam kết hệ thống chắc chắn tạo ra khoản tiết kiệm đó.
- Không yêu cầu xây chức năng kế toán, báo cáo lãi/lỗ toàn doanh nghiệp hoặc máy tính ROI trong sản phẩm MVP.

## 13. Tích hợp và hợp đồng dữ liệu cấp cao

### 13.1. Bán hàng → Kho

Bán hàng gửi tham chiếu giao dịch, dòng bán, mã sự kiện, mã cửa hàng, điểm tồn, SKU và lượng theo đơn vị cơ sở. Máy chủ kiểm tra quyền tại điểm và ánh xạ cửa hàng–điểm tồn.

Ba phân hệ giữ cơ sở dữ liệu riêng. POS gọi API Kho qua HTTP trong thao tác hoàn tất. Kho ghi xuất toàn giỏ cùng kết quả chống lặp trong giao dịch của Kho. POS lưu hóa đơn trong giao dịch riêng sau khi nhận xác nhận xuất. Phân tích đọc dữ liệu nguồn ngoài luồng hoàn tất bán.

Kết quả xuất tham chiếu giao dịch bán và mã sự kiện. Khi chưa rõ kết quả, thử lại cùng mã và nội dung theo mục 8.2. Khi không thể thử lại, tra sổ Kho theo mã và điểm, kiểm tra hóa đơn và chứng từ ở POS, rồi ghi nhận đối soát có audit. Chỉ dùng quy trình điều chỉnh có quyền và lý do sau khi đã xác minh tình trạng hàng, khoản thanh toán và giao dịch gốc đã ngừng gửi lại. Hồ sơ trả hàng tham chiếu giao dịch gốc và chỉ ghi tăng tồn theo kết quả thực nhận và kiểm tra.

### 13.2. Kho → Bán hàng (kết quả tiếp nhận hàng trả)

Sau khi cửa hàng thực nhận và kiểm tra hàng trả, Kho cung cấp kết quả để POS tra theo mã yêu cầu trả. Kết quả tối thiểu cho biết số lượng thực nhận, số lượng được nhập lại tồn khả dụng, số lượng phải cách ly và thời điểm xử lý. Bán hàng dùng kết quả để cập nhật trạng thái yêu cầu trả. Kho là nguồn dữ liệu chuẩn về số dư và tình trạng tồn.

### 13.3. Bán hàng → Phân tích

Bán hàng cung cấp mã giao dịch/dòng, mã cửa hàng và điểm tồn, SKU, lượng đơn vị cơ sở, thời điểm hoàn tất và giá trị bán khi được phép. Kho và Phân tích dùng dòng bán hoàn tất làm nguồn nghiệp vụ. Hàng trả và hoàn tiền được phản ánh riêng. Khách lẻ không cần mã khách, dữ liệu cá nhân không chuyển sang Phân tích.

### 13.4. Kho → Phân tích

Kho cung cấp số dư hoặc ảnh chụp tồn theo thời điểm, giao dịch nhập/xuất/điều chỉnh/điều chuyển, trạng thái đơn mua/phiếu nhận ở mức cần cho KPI, kết quả QC/ngoại lệ, dữ liệu dự báo, trạng thái đề xuất và tình trạng hết hàng/không bán được theo SKU–điểm tồn nếu dữ liệu đủ tin cậy. Giá mua chỉ được cung cấp cho vai trò/phân tích được phân quyền. Mã sản phẩm, kho, thời gian và đơn vị đo phải nhất quán với hệ thống nguồn; mọi số lượng dùng đơn vị cơ sở chung của SKU.

### 13.5. Hợp đồng liên phân hệ

Ranh giới dữ liệu và quyền sở hữu giữa ba phân hệ đã chốt ở mục 6. Trong thiết kế tích hợp, nhóm cụ thể hóa API/sự kiện, xác thực, định dạng thời gian, quy tắc phiên bản và quy đổi về đơn vị cơ sở chung của SKU. Danh mục sản phẩm và mã điểm tồn không được nhân bản thành các bộ mã độc lập ở từng phân hệ.

Web Phân tích dùng dữ liệu do Bán hàng và Kho cung cấp theo hợp đồng đọc. Ghép dữ liệu bằng SKU, cửa hàng/điểm tồn, thời điểm và đơn vị cơ sở. Phân tích sở hữu dữ liệu tổng hợp và áp dụng quyền truy cập báo cáo theo phạm vi được cấp. Cách xác thực giữa các web, giao thức đọc, tần suất đồng bộ và hạ tầng triển khai được chốt khi thiết kế tích hợp.

## 14. Yêu cầu phi chức năng và kiểm soát

- Phân quyền theo vai trò và phạm vi kho; nhân viên một kho không mặc định xem hoặc sửa kho khác. Quản lý được phân quyền xem nhật ký toàn hệ thống; nhân viên chỉ xem nhật ký của kho/cửa hàng được phân công.
- Kiểm soát ở phía máy chủ việc tách quyền lập/duyệt đơn mua, nhận hàng, xử lý sai lệch và giải phóng QC; người nhận không được thay đổi giá mua đã được duyệt.
- Ghi nhật ký kiểm toán cho mọi thao tác quan trọng làm thay đổi tồn, đơn/thanh toán, quyết định duyệt, QC, quyền hoặc cấu hình nghiệp vụ, bao gồm yêu cầu và quyết định duyệt/từ chối ngoại lệ QC. Ghi người/tác nhân, thời điểm, hành động, đối tượng/mã giao dịch, giá trị trước/sau, lý do và người yêu cầu/người duyệt nếu có; giới hạn quyền xem và không cho sửa/xóa nhật ký qua ứng dụng.
- Không sửa trực tiếp số dư hoặc lịch sử PO/nhận/QC; mọi thay đổi qua giao dịch, phiên bản hoặc ngoại lệ có lý do và dấu vết trước/sau.
- Xử lý sự kiện tích hợp có tính lặp an toàn và phát hiện xung đột số lượng.
- Lưu phiên bản mô hình, thời điểm chạy, tập dữ liệu/mốc dữ liệu và dự báo được phát ra.
- Ngưỡng hiệu năng, sao lưu và thời gian lưu lịch sử sẽ được xác định trong đặc tả kỹ thuật sau khi ước lượng quy mô dữ liệu.

## 15. Dữ liệu, giả định và rủi ro

### 15.1. Dữ liệu cần có

- Mã sản phẩm, SKU, đơn vị đo và ánh xạ điểm bán–kho.
- Dòng giao dịch bán gồm sản phẩm, số lượng, thời gian, điểm bán và trạng thái đơn.
- Hủy/trả, khuyến mãi/giá nếu có, và thời gian hết hàng nếu có.
- Dòng bán tại quầy có SKU, lượng, điểm bán, thời điểm và trạng thái giao dịch.
- Dữ liệu hủy nháp, hàng trả, giá bán và dấu thời gian hết hàng nếu có.

Chiến lược dữ liệu, nguồn công khai dự kiến, dữ liệu mô phỏng và giới hạn đại diện được quy định tại mục 10.1. Nếu dữ liệu tồn kho, lô hàng hoặc thời gian giao hàng không có trong nguồn công khai, nhóm dùng dữ liệu mô phỏng có đánh dấu riêng để trình diễn quy trình; không dùng phần mô phỏng làm bằng chứng độ chính xác dự báo trên dữ liệu thực.

### 15.2. Giả định và rủi ro

- Các phân hệ dùng được chung mã sản phẩm/kho hoặc có bảng ánh xạ được duy trì.
- Dữ liệu bán hàng đủ chi tiết theo ngày và cửa hàng để tạo chuỗi SKU–cửa hàng; kho trung tâm cần có dữ liệu điều chuyển và lead time để tính nhu cầu bổ sung.
- Dữ liệu công khai có thể khác ngành hàng và cách vận hành tại Việt Nam; dữ liệu mô phỏng cho tồn kho/lead time chỉ hỗ trợ kiểm thử luồng, không chứng minh hiệu quả vận hành thực tế. Giới hạn của nguồn Favorita được nêu tại mục 10.1.
- Ngày hết hàng có thể làm doanh số thấp giả tạo; thiếu cờ stockout sẽ giới hạn độ tin cậy của dự báo.
- SKU mới/bán chậm có thể không đủ dữ liệu để huấn luyện riêng.
- Quản lý lô/hạn sử dụng làm tăng yêu cầu dữ liệu đầu vào; lô không có ngày hết hạn được xử lý theo cấu hình sản phẩm.
- Kho trung tâm tạo thêm bước tiếp nhận/QC và có thể trở thành điểm nghẽn hoặc kéo dài thời gian bổ sung; cần tính thời gian nhận, xử lý QC và điều chuyển vào lead time, không chỉ lead time nhà cung cấp.
- Kế hoạch 12 tuần trong đề cương nguồn mang mốc năm học 2024–2025; cần cập nhật tiến độ thực tế của nhóm trước khi dùng làm cam kết.

## 16. Phạm vi AI giữa các thành viên

| Phân hệ | Bài toán AI trong phạm vi nhóm | Ranh giới |
|---|---|---|
| Bán hàng | Quản lý giao dịch, thanh toán và hàng trả tại quầy theo quyền | Cung cấp dữ liệu bán hoàn tất cho Kho và Phân tích |
| Kho | Dự báo nhu cầu SKU–cửa hàng–ngày; dùng dự báo cho đề xuất bổ sung tới cửa hàng và kho trung tâm | Công thức tồn an toàn/đặt hàng là quy tắc nghiệp vụ, không gọi là AI tự thân |
| Phân tích | Dashboard và KPI vận hành từ dữ liệu nghiệp vụ | Đọc dữ liệu đơn và nguồn nghiệp vụ, không ghi thay đổi nghiệp vụ; không triển khai RFM/phân nhóm khách hoặc phát hiện bất thường bằng AI trong MVP |

Để khả thi, bài toán AI chính trong MVP là dự báo nhu cầu; so sánh với mô hình cơ sở. Các bài toán AI khác và GenAI là hướng mở rộng, không phải điều kiện nghiệm thu MVP.

## 17. Quyết định đã chốt

| ID | Quyết định |
|---|---|
| D-01 | Chuỗi bán lẻ thực phẩm đóng gói/FMCG dùng web nội bộ. Nhân viên bán, ghi nhận thanh toán và giao hàng trực tiếp cho khách tại quầy. |
| D-02 | Quản lý tồn theo SKU tại từng kho; do chọn thực phẩm đóng gói, MVP bổ sung theo dõi lô/ngày hết hạn cơ bản và áp dụng FEFO khi xuất lô. Không triển khai serial/bảo hành hoặc biến thể phức tạp. |
| D-03 | Giỏ nháp không ảnh hưởng tồn. Khi hoàn tất bán, Kho xuất toàn bộ giỏ đủ điều kiện theo FEFO và chống ghi lặp. Hàng trả được xử lý riêng. |
| D-04 | Có kho trung tâm vật lý làm cổng nhận hàng nhà cung cấp và QC bắt buộc; không nhập trực tiếp hàng nhà cung cấp vào cửa hàng trong MVP. Hàng chỉ được điều chuyển tới cửa hàng sau khi đối chiếu đơn mua và được QC giải phóng. Phần mềm quản lý tập trung; người có quyền xem tổng quan toàn chuỗi, nhân viên bị giới hạn theo vai trò và điểm tồn. |
| D-05 | Dự báo nhu cầu bán theo ngày trong 30 ngày tiếp theo cho từng SKU–cửa hàng bán lẻ; tổng hợp được 7, 14 và 30 ngày. Nhu cầu bổ sung kho trung tâm được suy ra từ dự báo cửa hàng, kế hoạch điều chuyển và tồn an toàn trung tâm. |
| D-06 | Dùng thời gian giao hàng và tồn an toàn; tính hàng khả dụng, giữ chỗ và hàng đã xác nhận đang về; ưu tiên điều chuyển hàng đã QC giải phóng từ trung tâm tới cửa hàng thiếu, có thể điều chuyển cửa hàng–cửa hàng theo quyền; phần thiếu toàn chuỗi tạo đề xuất mua vào kho trung tâm; xét MOQ/bội số đóng gói nếu cấu hình; người có quyền duyệt, không tự phát hành đơn mua. |
| D-07 | Bán hàng sở hữu danh mục và giao dịch bán/thanh toán/trả/hoàn tiền. Kho sở hữu điểm tồn, sổ tồn, kết quả kiểm tra trả và dữ liệu dự báo/đề xuất. Phân tích đọc nguồn nghiệp vụ. |
| D-08 | Chỉ hoàn tất tại đúng điểm tồn của cửa hàng và khi có đủ toàn bộ giỏ. |
| D-09 | Phân hệ bán hàng cung cấp giá bán và thông tin khuyến mãi cho kho làm dữ liệu bổ sung khi dữ liệu sẵn có và đáng tin cậy. Thiếu các trường này không chặn việc tạo dự báo; hệ thống ghi nhận hạn chế dữ liệu. |
| D-10 | Hết hạn giữ chỗ 10 phút của luồng thanh toán online ngừng áp dụng từ v0.74. |
| D-11 | Hoàn tất và xuất toàn bộ giỏ theo nguyên tắc tất cả hoặc không ghi xuất. |
| D-12 | Dự báo dùng dòng bán tại cửa hàng đã hoàn tất. Hàng trả được ghi riêng. |
| D-13 | Tình trạng hết hàng/không bán được theo SKU–điểm tồn được dùng để nhận diện doanh số bị giới hạn nếu dữ liệu đáng tin cậy. Thiếu dữ liệu này không chặn dự báo nhưng phải được ghi nhận là hạn chế dữ liệu. |
| D-14 | Khi bán hàng chấp thuận yêu cầu trả, bán hàng gửi sự kiện riêng sang kho để theo dõi hàng chờ nhận. Sự kiện này không làm tăng tồn; kho chỉ cập nhật tồn khả dụng/cách ly sau khi cửa hàng thực nhận và kiểm tra hàng trả. |
| D-15 | Sau khi nhận và kiểm tra hàng trả, kho gửi số lượng thực nhận, số lượng nhập lại tồn và số lượng cách ly về bán hàng để cập nhật trạng thái yêu cầu trả. Kho là nguồn chuẩn về số dư và tình trạng tồn. |
| D-16 | Web Phân tích nội bộ riêng đọc dòng bán tại cửa hàng đã hoàn tất từ Bán hàng và dữ liệu tồn/dự báo/đề xuất từ Kho qua hợp đồng. Phân tích quản lý dashboard, KPI và dữ liệu tổng hợp. Chỉ Bán hàng và Kho được ghi dữ liệu nghiệp vụ thuộc sở hữu của mình. |
| D-17 | Số lượng giữa bán hàng, kho và phân tích luôn dùng đơn vị cơ sở chung của SKU do danh mục bán hàng quản lý. Phân hệ bán hàng quy đổi đơn vị hiển thị/đặt mua trước khi gửi sự kiện liên phân hệ. |
| D-18 | Giá mua và điều khoản nhận được đối chiếu với PO đã duyệt, người nhận không thể tự sửa; sai lệch vào ngoại lệ. Quản lý kho lập PO theo quyền được cấp. Một Quản lý kho khác có quyền duyệt PO cấp chuỗi xác nhận trước khi phát hành; giá ngoài hiệu lực cần chứng từ và do Quản lý chuỗi có quyền mua hàng, khác người lập, duyệt. Hàng nhập trung tâm ở trạng thái chờ kiểm tra/cách ly; checklist và bằng chứng QC là điều kiện để Quản lý kho có quyền QC giải phóng lượng đạt. Quyền mua/duyệt, nhận và QC được phân tách khi có thể; mọi thay đổi có nhật ký không sửa/xóa. Ngoại lệ lô dưới ngưỡng do Quản lý có phạm vi kho trung tâm duyệt; người tạo yêu cầu không tự duyệt. Phần mềm kiểm soát quy trình và bằng chứng nhưng không tuyên bố có thể tự xác minh sự thật vật lý hoặc loại bỏ hoàn toàn thông đồng. |
| D-19 | Bảng giá/hợp đồng nhà cung cấp đã được duyệt và còn hiệu lực là nguồn chuẩn giá mua; thay đổi được lưu theo phiên bản/hiệu lực, không sửa hồi tố. Quản lý kho có quyền lập PO dùng nguồn giá này. Một Quản lý kho khác có quyền duyệt PO cấp chuỗi xác nhận trước khi phát hành. Giá ngoài mức hiệu lực bị chặn tới khi có chứng từ và Quản lý chuỗi có quyền mua hàng, khác người lập, duyệt ngoại lệ. Giá/SKU/số lượng của đơn mua bị khóa sau khi duyệt và người nhận không thể sửa. |
| D-20 | Mỗi lô nhận tại kho trung tâm phải có checklist QC điện tử: đối chiếu SKU, số lượng, bao bì/niêm phong, mã lô và hạn sử dụng; lưu ảnh hoặc kết quả quét mã khi áp dụng. Hệ thống so sánh hạn sử dụng còn lại với ngưỡng tối thiểu cấu hình theo SKU/nhóm hàng. Quản lý kho có quyền QC tại điểm nhận được giải phóng lô đạt checklist và ngưỡng. Lô dưới ngưỡng phải cách ly và chỉ được giải phóng khi có ngoại lệ kèm lý do do Quản lý có phạm vi kho trung tâm duyệt; người tạo yêu cầu không được tự duyệt. Yêu cầu, lý do, người yêu cầu/người duyệt, quyết định và thời điểm phải được ghi nhật ký kiểm toán. Checklist thiếu hoặc không đạt thì không thể giải phóng lô. Tách người nhận hàng với QC khi có thể. Kiểm nghiệm phòng thí nghiệm ngoài MVP; giá trị ngưỡng cụ thể và tiêu chí QC chi tiết được chốt ở thiết kế chi tiết. |
| D-21 | Quy tắc vùng phục vụ giao hàng ngừng áp dụng từ v0.74. |
| D-22 | Trạng thái giao vận đơn khách ngừng áp dụng từ v0.74. |
| D-23 | Tồn giảm đúng một lần khi hoàn tất bán. Kho chỉ nhập lại hàng trả sau thực nhận và kiểm tra. Bán hàng ghi nhận hoàn tiền thủ công. |
| D-24 | Bán tại quầy thuộc MVP, thực hiện trong khu Bán hàng của web nội bộ. |
| D-25 | Nhân viên ghi nhận tiền mặt đã nhận hoặc chuyển khoản đã kiểm tra. |
| D-26 | Loyalty và voucher không thuộc MVP v0.74. |
| D-27 | Phân nhóm khách và gợi ý voucher/sản phẩm bằng AI không thuộc MVP. |
| D-28 | Khách lẻ mua tại quầy không cần tài khoản hoặc hồ sơ. |
| D-29 | OTP tài khoản khách ngừng áp dụng từ v0.74. |
| D-30 | Địa chỉ giao hàng khách ngừng áp dụng từ v0.74. |
| D-31 | Phân đơn theo địa chỉ ngừng áp dụng từ v0.74. |
| D-32 | Khoảng cách chọn cửa hàng theo địa chỉ ngừng áp dụng từ v0.74. |
| D-33 | Phí giao hàng ngừng áp dụng từ v0.74. |
| D-34 | Phạm vi kinh doanh và danh mục sản phẩm của đồ án được giới hạn ở thực phẩm đóng gói và hàng tiêu dùng nhanh (FMCG) có hạn sử dụng tương đối dài. |
| D-35 | Đối tượng sử dụng là chuỗi bán lẻ có kho trung tâm và nhiều cửa hàng. Hệ thống kết nối bán tại quầy, Kho và Phân tích để hỗ trợ vận hành. |
| D-36 | Trong MVP, phân hệ phân tích đo hiệu quả vận hành bằng KPI từ dữ liệu sẵn có; không xây kế toán, tính lợi nhuận ròng toàn doanh nghiệp hoặc máy tính ROI trong hệ thống. Nếu báo cáo đồ án quy đổi KPI sang lợi ích tiền tệ, phải nêu công thức và giả định; không trình bày ước tính như lợi nhuận chắc chắn do phần mềm tạo ra. |
| D-37 | Nhóm chưa được cung cấp bộ dữ liệu. **Phương án kết hợp đã chốt:** dùng dữ liệu bán hàng công khai để huấn luyện/đánh giá dự báo; dữ liệu vận hành còn thiếu được mô phỏng để trình diễn, đánh dấu riêng và không dùng làm bằng chứng độ chính xác trên dữ liệu thực. Favorita trên Kaggle là nguồn dự kiến; kiểm tra điều khoản, trường dữ liệu và độ phù hợp trước khi sử dụng nguồn cụ thể. Nếu không phù hợp, chọn bộ dữ liệu bán lẻ công khai khác mà không mở lại phương án kết hợp. Nêu rõ dữ liệu từ Ecuador không đại diện trực tiếp cho thị trường Việt Nam. |
| D-38 | Các thao tác quan trọng làm thay đổi tồn kho, đơn hàng/thanh toán, phê duyệt, QC, quyền hoặc cấu hình nghiệp vụ phải có nhật ký kiểm toán có thể truy vết; ghi người/tác nhân, thời điểm, hành động, đối tượng, giá trị trước/sau, lý do và người yêu cầu/người duyệt nếu có. Việc tạo, duyệt hoặc từ chối ngoại lệ QC, kể cả ngoại lệ lô dưới ngưỡng hạn sử dụng phải được ghi lại. Nhật ký không được sửa/xóa qua ứng dụng. Quản lý xem nhật ký trong phạm vi được phân công; quản lý có phạm vi toàn chuỗi xem toàn hệ thống; nhân viên chỉ xem nhật ký của kho/cửa hàng được phân công. Việc gán/thu hồi hồ sơ quyền và phạm vi do Quản trị viên thực hiện và được ghi audit. |
| D-39 | Ngưỡng hạn sử dụng còn lại tối thiểu được cấu hình theo SKU hoặc nhóm hàng. Lô dưới ngưỡng phải cách ly; chỉ được giải phóng khi có ngoại lệ kèm lý do do quản lý/người được phân quyền duyệt. Người tạo yêu cầu không được tự duyệt. Yêu cầu, lý do, quyết định, người yêu cầu/người duyệt và thời điểm phải có nhật ký kiểm toán. Giá trị ngưỡng cụ thể được chốt ở thiết kế chi tiết. |
| D-40 | Quyền xử lý trả và hoàn tiền giới hạn theo nhiệm vụ và cửa hàng. Chi tiết phê duyệt được xác nhận khi thiết kế quy trình trả. |
| D-41 | Trạng thái hoàn tiền được nhân viên cập nhật thủ công trong MVP; mã giao dịch/chứng từ hoàn được lưu nếu có nhưng là trường tùy chọn, không bắt buộc để cập nhật trạng thái. Tích hợp xác nhận/hoàn tiền tự động ngoài phạm vi MVP. |
| D-42 | AI dự báo nhu cầu SKU–cửa hàng–ngày. Gợi ý bổ sung dùng quy tắc nghiệp vụ có thể giải thích. |
| D-43 | Các khu nội bộ được tách theo chức năng và dùng quyền theo hồ sơ, thao tác và điểm phụ trách. Quản trị viên cấp/thu hồi quyền có audit. |
| D-44 | Trang tổng quan Admin chỉ đọc số liệu kho, kết quả bán hàng/doanh thu khi có công thức được chốt, tình trạng tài khoản, số việc chờ và lịch sử sự kiện quan trọng trong phạm vi được phép; có thể dẫn tới hồ sơ nghiệp vụ tương ứng. Quản trị viên quản lý tài khoản và phân quyền ở mục riêng trong Admin Panel. Xử lý giao dịch bán tại quầy, giao dịch tồn, PO, QC, điều chuyển và các phê duyệt tương ứng nằm trong khu Bán hàng hoặc Kho; vị trí giao diện không đổi chủ sở hữu dữ liệu, thẩm quyền, phạm vi hoặc quy tắc audit. Chỉ tiêu tài chính nếu hiển thị phải có nguồn/công thức được xác định ở thiết kế; không suy diễn lợi nhuận ròng. |
| D-45 | Bán hàng, Kho và Phân tích giữ ba cơ sở dữ liệu riêng. POS gọi Kho đồng bộ để xuất toàn giỏ rồi lưu hóa đơn. Mốc nghiệm thu dùng chống ghi lặp, thử lại cùng mã và đối soát có audit khi mất giỏ hoặc không thể thử lại. Phân tích đọc dữ liệu nguồn ngoài bước hoàn tất. |

## 18. Nội dung đang chờ quyết định và việc cần làm ở giai đoạn thiết kế

### 18.1. Đang chờ nhóm/giảng viên chốt

- **Bán tại quầy:** nhóm thống nhất các trường chứng từ khi nhân viên xác nhận chuyển khoản và thẩm quyền/điều kiện chấp thuận trả hàng. Cách thử lại và đối soát lỗi sau khi ghi xuất thực hiện theo mục 8.2 và 13.1.
- **Ghi chú hoàn tiền:** nhóm chốt nội dung và việc bắt buộc ghi chú khi cập nhật trạng thái. Tham chiếu FR-22.

### 18.2. Công việc ở giai đoạn thiết kế/tích hợp

- Cấu hình và kiểm tra ánh xạ, quyền tích hợp theo điểm và bộ dữ liệu trình diễn trên môi trường đích. Chạy bộ ca POS–Kho ở [thiết kế 17](../design/17-sales-inventory-order-contract.md), gồm cạnh tranh tồn, thử lại và đối soát ngoại lệ.
- Chốt trường hồ sơ bắt buộc và kiểm tra dữ liệu; ánh xạ hồ sơ quyền, thao tác duyệt và phạm vi điểm vào các khu nội bộ theo D-44 đã được ghi tại mục 4.3, FR-10, FR-13–14, FR-22, FR-24–25, D-18–D-20, D-38, D-40 và D-43. Thiết lập tài khoản/người dùng và điểm thực tế là cấu hình triển khai. Công thức, nguồn và cách gọi chỉ số doanh thu nếu đưa lên trang tổng quan Admin cần được cụ thể hóa từ dữ liệu Bán hàng, không coi là lợi nhuận ròng. Giá trị ngưỡng hạn sử dụng, tiêu chí checklist QC và cách tham chiếu chứng từ nhà cung cấp vẫn là công việc thiết kế.
- Kiểm tra điều khoản, trường dữ liệu và độ dài lịch sử của nguồn công khai dự kiến trước khi sử dụng. Nếu nguồn không phù hợp, chọn nguồn công khai khác theo phương án kết hợp đã chốt; đánh dấu riêng dữ liệu mô phỏng.
- Cụ thể hóa API/sự kiện, xác thực, định dạng thời gian và ánh xạ điểm bán–kho theo ranh giới tại mục 6.
- Chọn mô hình dự báo sau khi khảo sát dữ liệu và thiết lập mô hình cơ sở; không khóa mô hình trước khi có baseline. Cập nhật tiến độ, công nghệ và ngưỡng hiệu năng theo điều kiện thực tế của nhóm.

## 19. Lịch sử thay đổi

| Phiên bản | Thay đổi |
|---|---|
| 0.1 | Tạo bản nháp tầm nhìn và phạm vi cho phân hệ kho nhiều điểm |
| 0.2 | Ghi nhận các quyết định ban đầu D-02 đến D-07 |
| 0.3 | Chốt D-01; hợp nhất các quyết định D-01 đến D-07; thu hẹp MVP và chọn các nội dung phù hợp từ đề cương nhóm |
| 0.4 | Chốt MVP chỉ bán trực tiếp tại quầy bằng POS; loại đơn đặt trước/giao hàng do nhân viên nhập; cập nhật D-03, vòng đời tồn kho, tiêu chí nghiệm thu và hợp đồng tích hợp; phân biệt đơn bán POS với đơn mua bổ sung kho |
| 0.5 | Chốt D-08: POS phải nhận xác nhận giữ đủ hàng từ kho trước khi hoàn tất; thiếu tồn hoặc không phản hồi thì chặn giao dịch; cập nhật yêu cầu, nghiệm thu và luồng tích hợp POS–kho |
| 0.6 | Chốt D-09: giá bán và khuyến mãi được cung cấp cho dự báo khi có dữ liệu đáng tin cậy; không có dữ liệu này không chặn dự báo; cập nhật đầu vào AI và sự kiện POS–kho |
| 0.7 | Chốt D-10: giữ chỗ POS tự hết hạn theo thời hạn cấu hình và kho tự giải phóng nếu chưa nhận hoàn tất/hủy; để thời lượng cụ thể cho giai đoạn thiết kế; cập nhật yêu cầu và luồng POS–kho |
| 0.8 | Chốt D-11: giữ chỗ nhiều dòng POS theo nguyên tắc all-or-nothing; nếu một dòng thiếu tồn, kho giải phóng mọi giữ chỗ tạm của lần thử để thu ngân sửa giỏ và thử lại; cập nhật FR, quy tắc tồn, nghiệm thu và hợp đồng POS–kho |
| 0.9 | Chốt D-12: dự báo dùng tổng số lượng bán POS đã hoàn tất; hàng trả theo dõi riêng, không trừ ngược lịch sử bán; cập nhật quy tắc tồn, dữ liệu AI và hợp đồng bán hàng–kho |
| 0.10 | Chốt D-13: dùng tình trạng hết hàng theo SKU–điểm tồn để nhận diện doanh số bị giới hạn khi có dữ liệu đáng tin cậy; dữ liệu thiếu không chặn dự báo và phải được nêu là hạn chế; cập nhật dữ liệu AI và luồng kho–phân tích |
| 0.11 | Chốt D-14: khi bán hàng chấp thuận trả, gửi sự kiện để kho theo dõi hàng chờ nhận; chỉ tăng tồn hoặc cách ly sau khi kho nhận và kiểm tra; cập nhật FR, quy tắc tồn, quyền sở hữu dữ liệu và hợp đồng bán hàng–kho |
| 0.12 | Chốt D-15: sau khi nhận/kiểm tra hàng trả, kho gửi kết quả gồm số lượng thực nhận, nhập lại tồn và cách ly về bán hàng; cập nhật FR, quy tắc tồn và luồng Kho → Bán hàng |
| 0.13 | Chốt D-16: phân tích nhận dòng POS đã hoàn tất trực tiếp từ bán hàng và tự tổng hợp KPI; dữ liệu tồn/dự báo/đề xuất lấy riêng từ kho; cập nhật FR, nghiệm thu và hợp đồng liên phân hệ |
| 0.14 | Chốt D-17: mọi số lượng liên phân hệ dùng đơn vị cơ sở chung của SKU; bán hàng quy đổi từ đơn vị POS trước khi gửi; cập nhật phạm vi, FR, nghiệm thu và hợp đồng dữ liệu |
| 0.15 | Thay đổi D-04 theo lựa chọn của nhóm: bổ sung kho trung tâm vật lý bắt buộc nhận hàng nhà cung cấp và QC trước khi điều chuyển; khóa điều khoản/giá theo đơn mua đã duyệt, cách ly sai lệch và hàng chờ QC; tách D-05 dự báo nhu cầu cửa hàng với nhu cầu bổ sung kho trung tâm; cập nhật phạm vi, vai trò, quy trình, AI, nghiệm thu, kiểm soát và D-18 |
| 0.16 | Chốt D-19: bảng giá/hợp đồng nhà cung cấp đã duyệt còn hiệu lực là nguồn chuẩn giá mua; giá lệch bị chặn tới khi có chứng từ và người khác duyệt ngoại lệ; cập nhật vai trò mua hàng, phạm vi, FR-13, quy trình nhận, nghiệm thu, dữ liệu và nội dung còn mở |
| 0.17 | Chốt D-20: checklist QC điện tử bắt buộc theo từng lô gồm SKU, số lượng, bao bì/niêm phong, lô, hạn sử dụng và ảnh/quét mã khi áp dụng; thiếu hoặc không đạt thì không giải phóng; loại kiểm nghiệm phòng thí nghiệm khỏi MVP; cập nhật phạm vi, FR-14, quy trình, nghiệm thu và nội dung còn mở |
| 0.18 | Chuyển kênh bán MVP từ POS-only sang website bán online và giao hàng địa phương; POS để ngoài MVP. Chốt chọn kho con gần nhất trong vùng giao có đủ toàn giỏ, giữ chỗ 10–15 phút rồi tự hủy nếu chưa thanh toán, trừ tồn khi bàn giao giao hàng, theo dõi trạng thái thủ công đến giao thành công, hạng khách theo chi tiêu ròng 12 tháng; QR/cổng thanh toán cụ thể chờ giảng viên. Cập nhật phạm vi, vòng đời tồn, AI/dữ liệu, nghiệm thu và hợp đồng tích hợp. |
| 0.19 | Chốt khách bắt buộc đăng nhập và quản lý hồ sơ tên, tuổi, số điện thoại, địa chỉ giao hàng; hạng chi tiêu xếp từ thấp lên cao và tối thiểu gồm Đồng/Bạc/Vàng. Ngưỡng tiền, số hạng cuối cùng, xác minh hồ sơ và quyền lợi voucher còn mở; cập nhật mô hình người dùng, FR-16/18, quyết định D-26/D-28 và danh sách rà soát. |
| 0.20 | Chốt ngưỡng chi tiêu của hạng khách hàng được cấu hình bởi người có quyền trong Admin; giá trị ngưỡng cụ thể, số hạng cuối cùng và quyền lợi voucher vẫn mở. Cập nhật FR-18, D-26, trạng thái tài liệu và nội dung cần rà soát. |
| 0.21 | Chốt xác minh số điện thoại bằng OTP mô phỏng, không tích hợp SMS thật trong MVP; mã, thời hạn và số lần thử để thiết kế chi tiết xác định. Cập nhật mô hình người dùng, FR-20, D-29 và nội dung cần rà soát. |
| 0.22 | Chốt mỗi tài khoản có một địa chỉ giao hàng mặc định trong MVP và có thể cập nhật; lưu nhiều địa chỉ để mở rộng sau. Cập nhật mô hình người dùng, FR-18, D-30 và nội dung cần rà soát. |
| 0.23 | Chốt vùng phục vụ từng cửa hàng được cấu hình theo danh sách quận/huyện; đơn chỉ xét cửa hàng phục vụ địa chỉ và đủ toàn bộ giỏ, sau đó chọn gần nhất. Cách tính khoảng cách và phí giao hàng còn mở; cập nhật FR-07/15, quy tắc tồn đơn online, tiêu chí nghiệm thu, D-21/D-31 và nội dung cần rà soát. |
| 0.24 | Chốt chọn cửa hàng gần nhất theo khoảng cách đường thẳng giữa tọa độ cửa hàng và vị trí giao hàng; không tính tuyến đường thực tế. Cách xác định tọa độ địa chỉ giao và phí giao hàng còn mở; cập nhật FR-07/15, quy tắc tồn, tiêu chí nghiệm thu, hợp đồng dữ liệu, D-21/D-31/D-32 và nội dung cần rà soát. |
| 0.25 | Chốt dùng tọa độ mẫu của cửa hàng và địa chỉ giao để trình diễn chọn cửa hàng gần nhất; không tích hợp bản đồ/geocoding thật. Chuyển việc chuẩn bị dữ liệu vị trí mẫu sang công việc thiết kế; cập nhật FR-07/15, phạm vi ngoài MVP, quy tắc tồn, tiêu chí nghiệm thu, hợp đồng dữ liệu, D-32 và nội dung cần rà soát. |
| 0.26 | Chốt một mức phí giao hàng cố định cho mỗi đơn online, không phụ thuộc khoảng cách/quận huyện; voucher hợp lệ có thể miễn phí giao. Số tiền và điều kiện voucher còn mở; cập nhật phạm vi MVP, FR-21, D-33 và nội dung cần rà soát. |
| 0.27 | Chốt xử lý thủ công việc hủy đơn đã thanh toán trước khi bàn giao và ghi trạng thái hoàn tiền trên Admin Panel; tiền hoàn thật thực hiện ngoài hệ thống hoặc mô phỏng, không tự động hóa. Đơn giao thất bại chỉ nhập lại tồn sau khi nhận và kiểm tra. Cập nhật phạm vi, FR-22, luồng tồn đơn online, nghiệm thu, D-03/D-23 và nội dung còn mở. |
| 0.28 | Ghi nhận phương án mở rộng danh mục ngoài MVP; phương án này được thay thế bởi quyết định thu hẹp phạm vi kinh doanh tại phiên bản 0.29. |
| 0.29 | Chốt giới hạn mô hình kinh doanh và danh mục sản phẩm của đồ án ở thực phẩm đóng gói/FMCG; bỏ phương án mở rộng danh mục ngoài phạm vi đã chốt. Cập nhật tóm tắt, phạm vi, D-01 và D-34. |
| 0.30 | Làm rõ khách hàng tổ chức mục tiêu của phần mềm là doanh nghiệp bán lẻ; phân biệt với người dân mua hàng của doanh nghiệp; bổ sung giá trị đề xuất và loại định giá/thương mại hóa phần mềm khỏi phạm vi MVP. Cập nhật mục 4 và D-35. |
| 0.31 | Chốt đo giá trị hệ thống bằng KPI vận hành trong phân hệ phân tích; quy đổi tiền tệ (nếu có) chỉ ở báo cáo đồ án với giả định công khai; loại kế toán, tính lợi nhuận toàn doanh nghiệp và máy tính ROI trong sản phẩm khỏi MVP. Cập nhật mục 4, phạm vi, FR-23, mục 12 và D-36. |
| 0.32 | Chốt tích hợp VNPAY bằng môi trường/tài khoản kiểm thử trong MVP; giao dịch production bằng tiền thật là hướng mở rộng. Làm rõ xác nhận thanh toán hợp lệ và giữ các luồng tiền mặt/chuyển khoản trực tiếp ở trạng thái cần chốt riêng. Cập nhật phạm vi, FR-17, vòng đời đơn, tiêu chí nghiệm thu, D-25 và nội dung cần rà soát. |
| 0.33 | Bản rà soát tạm về COD/chuyển khoản trực tiếp trong phạm vi MVP; được hiệu chỉnh sau khi làm rõ nghiệp vụ tại phiên bản 0.34. |
| 0.34 | Làm rõ MVP online chỉ thanh toán trước qua VNPAY môi trường/tài khoản kiểm thử; COD không thuộc nghiệp vụ, tiền mặt/chuyển khoản tại quầy cần POS và nằm ngoài MVP. Chỉ đơn có xác nhận VNPAY hợp lệ mới chuyển sang xử lý giao hàng; giữ chỗ 10–15 phút rồi tự hủy nếu chưa xác nhận. Cập nhật trạng thái, tóm tắt, phạm vi, FR-07/17, vòng đời đơn, hợp đồng tích hợp, D-03/D-10/D-25 và nội dung cần rà soát. |
| 0.35 | Làm rõ biên nhận mô phỏng không cần tách dòng thuế riêng trong MVP vì yêu cầu này không có trong trao đổi hiện có với giảng viên; không tự đặt thuế suất hay cam kết tích hợp hóa đơn điện tử. |
| 0.36 | Thay phí giao hàng cố định bằng miễn phí trong bán kính 3 km và tính theo km ở ngoài bán kính đó. Đơn giá mỗi km và cách tính quãng đường tính phí còn mở. Cập nhật trạng thái, phạm vi, FR-21, tiêu chí nghiệm thu, D-33 và nội dung cần rà soát. |
| 0.37 | Chốt đơn cách 3 km được miễn phí, còn đơn xa hơn tính phí trên toàn bộ quãng đường (5 km tính 5 km). Đơn giá/km, quy tắc làm tròn và nguồn khoảng cách (tọa độ mẫu hay bản đồ thực tế) còn mở. Cập nhật trạng thái, phạm vi, FR-21, tiêu chí nghiệm thu, D-33 và nội dung cần rà soát. |
| 0.38 | Ghi rõ đơn giá/km và cách làm tròn đang chờ chốt; tạm hoãn lựa chọn nguồn khoảng cách để trao đổi với giảng viên hướng dẫn. Cập nhật trạng thái, phạm vi, FR-21, tiêu chí nghiệm thu, D-33 và nội dung cần rà soát. |
| 0.39 | Chốt định hướng dữ liệu kết hợp: dùng dữ liệu bán hàng công khai để đánh giá dự báo, dữ liệu mô phỏng có gắn nhãn cho nghiệp vụ thiếu; ghi rõ ứng viên Favorita trên Kaggle và giới hạn tính đại diện, chưa khóa nguồn trước khi kiểm tra điều khoản và trường dữ liệu. Cập nhật mục AI/dữ liệu, đánh giá, rủi ro, D-37 và nội dung cần rà soát. |
| 0.40 | Làm rõ phương án kết hợp dữ liệu đã chốt; chỉ xác minh bộ dữ liệu công khai cụ thể trước khi sử dụng và thay bằng nguồn công khai khác nếu không phù hợp mà không mở lại quyết định phương án. Cập nhật D-37 và nội dung rà soát dữ liệu. |
| 0.41 | Chốt phân tách vai trò gửi yêu cầu và duyệt hủy đơn đã thanh toán; bổ sung nhật ký kiểm toán cho các thao tác quan trọng trên tồn kho, đơn hàng, phê duyệt, QC, quyền và cấu hình nghiệp vụ. Cập nhật FR-22/24, luồng đơn, nghiệm thu, kiểm soát, D-03/D-38 và nội dung rà soát. |
| 0.42 | Chốt ngưỡng hạn sử dụng còn lại tối thiểu cấu hình theo SKU/nhóm hàng; lô dưới ngưỡng phải cách ly và chỉ được giải phóng khi có ngoại lệ kèm lý do được người có quyền duyệt. Giá trị ngưỡng cụ thể chuyển sang thiết kế chi tiết. Cập nhật phạm vi, FR-14, quy trình nhận/QC, nghiệm thu, D-20/D-39 và nội dung rà soát. |
| 0.43 | Chốt ngoại lệ giải phóng lô dưới ngưỡng do quản lý/người được phân quyền duyệt, người tạo yêu cầu không tự duyệt; bổ sung nhật ký kiểm toán cho yêu cầu và quyết định ngoại lệ. Cập nhật phạm vi, FR-14/24, quy trình nhận/QC, nghiệm thu, kiểm soát, D-18/D-20/D-38/D-39 và nội dung rà soát. |
| 0.44 | Chốt quyền xem nhật ký kiểm toán: quản lý được phân quyền xem toàn hệ thống; nhân viên chỉ xem nhật ký thuộc kho/cửa hàng được phân công. Cập nhật phạm vi, FR-24, nghiệm thu, kiểm soát và D-38. |
| 0.45 | Chốt ba trạng thái ghi nhận hoàn tiền thủ công: chưa xử lý, đã hoàn, cần đối soát. Cập nhật tóm tắt, phạm vi, FR-22, luồng đơn, nghiệm thu, D-03/D-23 và nội dung rà soát. |
| 0.46 | Chốt bắt buộc ghi lý do khi quản lý/người được phân quyền từ chối yêu cầu hủy đơn đã thanh toán; lưu riêng lý do từ chối cùng người quyết định và thời điểm trong nhật ký. Cập nhật phạm vi, FR-22/24, luồng đơn, nghiệm thu, D-03/D-40 và nội dung rà soát. |
| 0.47 | Chốt mã giao dịch/chứng từ hoàn là trường tùy chọn: lưu nếu có, không chặn cập nhật trạng thái hoàn tiền khi thiếu. Làm rõ hoàn tiền tự động vẫn ngoài MVP. Cập nhật phạm vi, FR-22, luồng đơn, nghiệm thu, D-03/D-23/D-41 và nội dung rà soát. |
| 0.48 | Chốt AI MVP tập trung vào dự báo nhu cầu; gợi ý bổ sung là quy tắc nghiệp vụ giải thích được. Phân nhóm khách/RFM, gợi ý voucher/sản phẩm và phát hiện bất thường bằng AI nằm ngoài MVP; hạng/voucher vẫn theo quy tắc nghiệp vụ. Cập nhật phạm vi, FR-19, phân công AI, D-27/D-42 và nội dung rà soát. |
| 0.49 | Chốt OTP mô phỏng dùng mã kiểm thử cố định `123456`, ghi rõ trên giao diện là mã demo; không gửi SMS thật. Thời hạn và số lần nhập sai tối đa tiếp tục để thiết kế chi tiết. Cập nhật mô hình người dùng, FR-20, nghiệm thu, D-29 và nội dung rà soát. |
| 0.50 | Chốt mã OTP demo cố định `123456` hết hạn sau 5 phút; từ chối mã hết hạn. Giữ số lần nhập sai tối đa cho thiết kế chi tiết. Cập nhật trạng thái tài liệu, mô hình người dùng, FR-20, nghiệm thu, D-29 và nội dung rà soát. |
| 0.51 | Chốt giới hạn 3 lần nhập sai cho mỗi mã OTP; mã hiện tại không được chấp nhận sau lần sai thứ ba. Cách yêu cầu xác minh lại được quy định ở thiết kế chi tiết. Cập nhật trạng thái tài liệu, FR-20, nghiệm thu, D-29 và nội dung rà soát. |
| 0.52 | Thay mã OTP demo cố định bằng mã ngẫu nhiên 6 chữ số cho mỗi lượt; hiển thị mã trực tiếp trên giao diện, hết hạn sau 5 phút, tối đa 3 lần nhập sai rồi cho yêu cầu lượt mới với mã khác. Không gửi SMS thật. Cập nhật trạng thái tài liệu, mô hình người dùng, FR-20, nghiệm thu, D-29 và nội dung rà soát. |
| 0.53 | Chốt khách phải xác minh số điện thoại mới bằng OTP trước khi lưu thay đổi số điện thoại. Cập nhật trạng thái tài liệu, mô hình người dùng, FR-18/20, nghiệm thu, D-28/D-29 và nội dung rà soát. |
| 0.54 | Chốt khách đăng nhập có thể tự cập nhật tên, tuổi và địa chỉ giao hàng mặc định; đổi số điện thoại phải xác minh số mới bằng OTP trước khi lưu. Cập nhật trạng thái tài liệu, mô hình người dùng, FR-18, nghiệm thu, D-28 và nội dung rà soát. |
| 0.55 | Ghi rõ cách nhập ghi chú đối soát và việc ghi chú có bắt buộc hay không đang chờ thảo luận nhóm, chưa chốt. Cập nhật trạng thái tài liệu và nội dung rà soát. |
| 0.56 | Chốt tính phí giao hàng theo toàn bộ giá trị quãng đường đo được, không làm tròn số km trước khi tính; đơn giá mỗi km vẫn chờ chốt và nguồn khoảng cách vẫn tạm hoãn để trao đổi với giảng viên hướng dẫn. Cập nhật trạng thái tài liệu, FR-21, tiêu chí nghiệm thu, D-33 và nội dung rà soát. |
| 0.57 | Chốt đơn giá demo 5.000 đồng/km; giữ nguyên quy tắc miễn phí trong bán kính 3 km, tính phí trên toàn bộ quãng đường phía ngoài bán kính và không làm tròn số km trước khi tính. Nguồn khoảng cách vẫn chờ trao đổi với giảng viên hướng dẫn. Cập nhật trạng thái tài liệu, FR-21, tiêu chí nghiệm thu, D-33 và nội dung rà soát. |
| 0.58 | Chốt voucher miễn phí giao hàng hợp lệ xóa toàn bộ phí giao hàng, kể cả khi đơn vượt bán kính 3 km; tiền hàng vẫn tính bình thường. Điều kiện của các voucher khác và cách tính tổng đơn vẫn mở. Cập nhật trạng thái tài liệu, phạm vi, FR-21, tiêu chí nghiệm thu, D-33 và nội dung rà soát. |
| 0.59 | Chốt tối đa một voucher trên mỗi đơn; không cộng dồn voucher. Cập nhật trạng thái tài liệu, FR-19/21, nghiệm thu, D-26/D-33 và nội dung rà soát. |
| 0.60 | Chốt mỗi khách chỉ được dùng từng voucher một lần; các voucher khác nhau có thể dùng ở các đơn riêng, tối đa một voucher mỗi đơn. Cập nhật trạng thái tài liệu, FR-19, nghiệm thu, D-26 và nội dung rà soát. |
| 0.61 | Chốt mỗi voucher có ngày bắt đầu và ngày hết hạn; hệ thống chỉ chấp nhận voucher trong thời gian hiệu lực. Cập nhật trạng thái tài liệu, FR-19, nghiệm thu, D-26 và nội dung rà soát. |
| 0.62 | Chốt voucher miễn phí giao hàng không yêu cầu giá trị đơn tối thiểu; voucher hợp lệ xóa toàn bộ phí giao hàng. Điều kiện tối thiểu của các loại voucher khác vẫn mở. Cập nhật trạng thái tài liệu, FR-21, nghiệm thu, D-26/D-33 và nội dung rà soát. |
| 0.63 | Chốt MVP chỉ triển khai voucher miễn phí giao hàng; voucher giảm giá sản phẩm nằm ngoài phạm vi MVP. Cách cấp/quyền lợi voucher miễn phí giao hàng và ngưỡng hạng vẫn cần chốt. Cập nhật trạng thái tài liệu, phạm vi, FR-19/21, nghiệm thu, D-26 và nội dung rà soát. |
| 0.64 | Chốt quy trình voucher miễn phí giao hàng: Admin tạo mã dùng chung, chọn thời hạn và đối tượng (mọi khách hoặc một hạng); khách tự nhập mã; hệ thống giữ lượt dùng khi chờ VNPAY, ghi nhận sau xác nhận thanh toán và giải phóng nếu đơn hết hạn chưa thanh toán. Việc khôi phục mã sau hủy đơn đã thanh toán và quyền lợi riêng của hạng cao nhất còn mở. Cập nhật trạng thái tài liệu, phạm vi, FR-19/21, nghiệm thu, D-26/D-28 và nội dung rà soát. |
| 0.65 | Chốt trả lại lượt dùng voucher khi đơn đã thanh toán nhưng yêu cầu hủy trước khi bàn giao được duyệt. Cập nhật trạng thái tài liệu, FR-19/22/24, luồng đơn, nghiệm thu, D-03/D-26/D-38 và nội dung rà soát. |
| 0.66 | Chốt cách tính tổng tiền đơn: tổng tiền hàng cộng phí giao hàng sau khi áp dụng voucher; voucher miễn phí giao hàng không giảm tiền hàng. Cập nhật trạng thái tài liệu, phạm vi, FR-21, tiêu chí nghiệm thu, D-33 và nội dung rà soát. |
| 0.67 | Chốt ranh giới dữ liệu và trách nhiệm giữa bán hàng, kho và phân tích: nguồn chuẩn cho từng loại dữ liệu, luồng giữ/giải phóng/xuất tồn, trao đổi kết quả hàng trả, dữ liệu giả danh cho phân tích và mã dùng chung/chống xử lý trùng. API, xác thực và định dạng sự kiện chuyển sang thiết kế tích hợp. Cập nhật mục 6, hợp đồng mục 13, D-07, danh sách rà soát và trạng thái tài liệu. |
| 0.68 | Làm rõ hai giao diện MVP: website công khai cho khách và Admin Panel web nội bộ cho quản trị/vận hành theo vai trò, quyền hạn và điểm phụ trách. Phân biệt Admin Panel với POS bán tại quầy; POS được ghi rõ là phạm vi mở rộng sau MVP. Cập nhật tóm tắt, mô hình người dùng, phạm vi, FR-25, nghiệm thu, D-01/D-24/D-43 và trạng thái tài liệu. |
| 0.69 | Rà soát toàn văn để rút gọn phần tóm tắt, giảm nội dung lặp giữa phạm vi/yêu cầu/quy tắc, tách rõ cự ly chọn cửa hàng với cự ly tính phí giao hàng, và phân biệt nội dung đang chờ quyết định với công việc thiết kế/tích hợp. |
| 0.70 | Chốt thời hạn thanh toán/giữ chỗ đơn online là 10 phút; hết hạn chưa có xác nhận VNPAY hợp lệ thì tự hủy đơn và giải phóng giữ chỗ. Đồng bộ nội dung hiện hành tại phạm vi MVP, FR-17, quy tắc tồn kho, tiêu chí nghiệm thu, hợp đồng tích hợp và D-03/D-10/D-25; giữ lịch sử các phiên bản trước. |
| 0.71 | Ghi nhận kiểm tra số lượng/chất lượng đơn tại cửa hàng trước khi bàn giao và lưu người kiểm tra/người phê duyệt như hướng mở rộng sau MVP; checklist, tiêu chí, thẩm quyền và cách xử lý sai lệch chưa chốt, không thêm vào điều kiện nghiệm thu MVP. |
| 0.72 | Chốt ánh xạ năm hồ sơ quyền nội bộ và phạm vi theo tài khoản; gán/thu hồi quyền do Quản trị viên thực hiện và có audit. Làm rõ thẩm quyền duyệt đề xuất, PO, ngoại lệ giá, giải phóng QC đạt chuẩn, ngoại lệ hạn dùng, hủy đơn và phạm vi xem audit; cập nhật mục 4.3, FR-10/13/14/22/24/25, D-18/19/20/38/40/43 và mục 18.2. |
| 0.73 | Tách trang tổng quan Admin khỏi khu vận hành Bán hàng/Kho; giữ quản lý tài khoản/phân quyền ở mục riêng của Admin và đặt phê duyệt cạnh hồ sơ nghiệp vụ. Giữ nguyên quyền, phạm vi, tách người lập/người duyệt và audit; cập nhật FR-18/19/22/25, D-01/03/23/26/43, thêm D-44 và đồng bộ nghiệm thu. |
| 0.74 | Đổi MVP sang web nội bộ bán tại quầy. Khách nhận tại chỗ, nhân viên ghi nhận tiền mặt hoặc chuyển khoản đã kiểm tra, bán khách lẻ không cần hồ sơ. Bỏ website khách và luồng giao hàng. Đồng bộ xuất tồn, hàng trả và dữ liệu dự báo. Phân tích có web nội bộ riêng đọc dữ liệu Bán hàng và Kho theo hợp đồng. |
| 0.75 | Rút gọn hồ sơ Web Kho thành Quản trị, Quản lý kho và Nhân viên kho. Thêm phạm vi toàn bộ hoặc theo điểm, tách tra cứu danh mục khỏi quyền tồn và giữ các kiểm soát phê duyệt. Bảo toàn hợp đồng xác thực liên phân hệ. |
| 0.76 | Giữ ba cơ sở dữ liệu riêng. Đồng bộ FR-07, quy tắc hoàn tất bán, tiêu chí nghiệm thu, hợp đồng HTTP, thử lại và đối soát khi Kho đã xuất nhưng POS chưa có hóa đơn theo D-45. |

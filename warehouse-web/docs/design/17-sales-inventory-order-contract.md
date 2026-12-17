# 17 — Hợp đồng bán tại quầy giữa Bán hàng và Kho

**Trạng thái.** Hợp đồng hiện hành theo đặc tả v0.76, mục 8.2, 12.2, 13.1–13.3 và D-45. Bán hàng, Kho và Phân tích giữ ba cơ sở dữ liệu riêng. Mốc tương thích dùng POS nguyên bản `f1082a9` và Web Kho v0.75. Chi tiết API và tiêu chí kiểm thử ở [hợp đồng tương thích POS–Kho](../warehouse/POS_WAREHOUSE_CONTRACT.md).

## 1. Điểm bán và trách nhiệm

- Bán hàng sở hữu giao dịch, giá bán, thanh toán, hủy nháp, hồ sơ trả và hoàn tiền. Nhân viên đăng nhập và có quyền thao tác tại cửa hàng đang bán. Khách nhận hàng tại quầy.
- Kho sở hữu ánh xạ một cửa hàng–một điểm tồn, lô, số dư và sổ tồn. Máy chủ kiểm tra quyền và ánh xạ trước khi đọc hoặc ghi. Mọi lượng dùng đơn vị cơ sở và bước lượng chuẩn của SKU.

## 2. Hoàn tất giao dịch

1. Nhân viên lập giỏ ở trạng thái nháp và tra cứu khả dụng tại điểm bán. Tra cứu không giữ hàng. Hủy nháp không đổi tồn.
2. Nhân viên ghi nhận tiền mặt đã nhận hoặc chuyển khoản đã kiểm tra. Gửi thao tác hoàn tất với mã giao dịch, cửa hàng, điểm tồn và mã chống lặp. Máy chủ dùng chi tiết SKU, lượng và giá của giao dịch làm căn cứ.
3. POS gọi API Kho đồng bộ. Kho kiểm tra và khóa số dư theo thứ tự ổn định, loại lượng giữ/cách ly và lô hết hạn theo ngày Việt Nam, rồi chọn FEFO. Nếu thiếu một dòng, Kho không xuất phần nào của giỏ. Nếu đủ, Kho ghi xuất, phân bổ lô và kết quả chống lặp trong một giao dịch của Kho rồi trả `ISSUED`. POS lưu hóa đơn trong cơ sở dữ liệu Bán hàng và chỉ báo thành công sau khi đã lưu.
4. Cùng mã thao tác và cùng nội dung trả kết quả đã lưu. Cùng mã nhưng khác nội dung trả xung đột. Một `sale_ref` chỉ có một lần xuất, kể cả khi yêu cầu đến với mã sự kiện khác. Kết quả lưu mã bán, điểm tồn và phân bổ dòng/lô để đối soát và xử lý trả.

### 2.1. Kho đã xuất nhưng POS chưa có hóa đơn

- **Còn giỏ gốc.** Nếu mất phản hồi hoặc POS lỗi khi lưu, giữ nguyên giỏ và khoản tiền đã ghi nhận. Nhân viên dùng **Kiểm tra và thử lại** trên đúng giỏ POS, kể cả sau khi tải lại tab còn giữ giỏ. Giữ nguyên mã sự kiện và nội dung. Kho trả kết quả xuất cũ, POS hoàn tất đúng một hóa đơn và tồn giữ nguyên sau lần xuất đầu. Trong lúc chưa rõ kết quả, không thu tiền lần nữa.
- **Mất giỏ hoặc không thể thử lại.** Quản lý có quyền mở **Kho → Lịch sử giao dịch**, tra theo điểm và mã POS rồi dùng **Đánh dấu cần đối soát** với ghi chú. Đối chiếu thời điểm, SKU, lô và lượng đã xuất với hóa đơn POS, chứng từ thanh toán và việc đã giao hàng. Kho cung cấp bút toán và audit. Bán hàng xác nhận hóa đơn, thanh toán và xử lý khoản tiền đã nhận. Khi chưa có hóa đơn hoàn tất, bút toán Kho không được tính là doanh số hoặc đầu vào bán cho Phân tích và dự báo.
- **Khi chưa đủ căn cứ.** Giữ ca cần đối soát. Mất phản hồi, hết thời gian chờ hoặc chưa tìm thấy hóa đơn không tự đảo xuất. Nếu xác minh hàng chưa giao hoặc đã về dưới kiểm soát, đã xử lý khoản tiền và giao dịch gốc không còn được gửi lại, người có quyền mới xem xét điều chỉnh tồn theo quy trình hiện có, kèm mã tham chiếu, lý do và audit. Với hàng đã giao, Bán hàng xử lý giao dịch và luồng trả theo hồ sơ gốc khi có hóa đơn.

## 3. Trả hàng và cung cấp dữ liệu

- Hồ sơ trả tham chiếu giao dịch và dòng bán gốc cùng lượng yêu cầu. Kho kiểm tra phạm vi và lượng thực nhận. Chỉ lượng đủ điều kiện bán lại được nhập khả dụng. Lượng còn lại được cách ly theo quy trình.
- Bán hàng ghi nhận hoàn tiền thủ công và giữ nguyên lịch sử bán hoàn tất. Hàng trả và khoản hoàn truyền riêng, chống xử lý lặp.
- Kho và Phân tích đọc dòng bán hoàn tất, có mã giao dịch/dòng, cửa hàng, điểm tồn, SKU, lượng cơ sở và thời điểm. Dùng ngày Việt Nam để gom chuỗi theo ngày. Dữ liệu khách lẻ không cần hồ sơ khách.

## 4. Nghiệm thu và triển khai

- Kiểm tra cấu hình điểm bán, mã SKU, đơn vị cơ sở và quyền tích hợp trước khi chạy [11 ca nghiệm thu](../warehouse/POS_WAREHOUSE_CONTRACT.md#5-ca-nghiệm-thu) trên bản sao. Đối chiếu hóa đơn POS và bút toán Kho trong các ca bình thường, thiếu hàng, cạnh tranh tồn, lỗi phản hồi/commit, mất giỏ và hàng trả. Lưu bằng chứng từ hai nguồn. Phân tích chỉ nhận dữ liệu đọc và không nằm trên đường hoàn tất bán.
- Lượt nghiệm thu trên bản sao đạt 11/11 với POS `f1082a9` và Kho v0.75. Kết quả xác nhận cơ chế thử lại và đối soát trong cấu hình đã kiểm, chưa thay kiểm tra quyền, ánh xạ và dữ liệu trên môi trường đích. Xem [tiến độ Kho](../warehouse/TASK_PROGRESS.md).

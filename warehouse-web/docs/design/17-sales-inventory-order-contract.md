# 17 — Hợp đồng bán tại quầy giữa Bán hàng và Kho

**Trạng thái:** Thiết kế theo đặc tả v0.74, mục 8.2 và 13.1–13.3. Hợp đồng đơn online v0.73 nằm trong lịch sử Git. Phần dưới đây là hợp đồng mục tiêu cho lát bán tại quầy.

## 1. Điểm bán và trách nhiệm

- Bán hàng sở hữu giao dịch, giá bán, thanh toán, hủy nháp, hồ sơ trả và hoàn tiền. Nhân viên đăng nhập và có quyền thao tác tại cửa hàng đang bán. Khách nhận hàng tại quầy.
- Kho sở hữu ánh xạ một cửa hàng–một điểm tồn, lô, số dư và sổ tồn. Máy chủ kiểm tra quyền và ánh xạ trước khi đọc hoặc ghi. Mọi lượng dùng đơn vị cơ sở và bước lượng chuẩn của SKU.

## 2. Hoàn tất giao dịch

1. Nhân viên lập giỏ ở trạng thái nháp và tra cứu khả dụng tại điểm bán. Tra cứu không giữ hàng. Hủy nháp không đổi tồn.
2. Nhân viên ghi nhận tiền mặt đã nhận hoặc chuyển khoản đã kiểm tra. Gửi thao tác hoàn tất với mã giao dịch, cửa hàng, điểm tồn và mã chống lặp. Máy chủ dùng chi tiết SKU, lượng và giá của giao dịch làm căn cứ.
3. Trong cùng giao dịch PostgreSQL, Bán hàng khóa giao dịch nháp. Kho kiểm tra và khóa số dư liên quan theo thứ tự ổn định, loại lượng giữ/cách ly và lô hết hạn theo ngày Việt Nam, rồi chọn FEFO. Nếu thiếu một dòng, hoàn tác toàn bộ. Nếu đủ, ghi xuất, lưu các phân bổ lô và hoàn tất bán với cùng kết quả commit.
4. Cùng mã thao tác và cùng nội dung trả kết quả đã lưu. Cùng mã nhưng khác nội dung trả xung đột. Một giao dịch đã hoàn tất không được xuất lần nữa với mã khác. Ghi mã giao dịch và dòng/lô để đối soát sổ và hàng trả.
5. Nếu lỗi sau khi nhân viên đã nhận tiền ngoài hệ thống, giao dịch chưa hoàn tất không tính doanh số. Cần đối soát khoản đã nhận theo quy trình Bán hàng trước khi thu thêm hoặc hoàn tiền.

## 3. Trả hàng và cung cấp dữ liệu

- Hồ sơ trả tham chiếu giao dịch và dòng bán gốc cùng lượng yêu cầu. Kho kiểm tra phạm vi và lượng thực nhận. Chỉ lượng đủ điều kiện bán lại được nhập khả dụng. Lượng còn lại được cách ly theo quy trình.
- Bán hàng ghi nhận hoàn tiền thủ công và giữ nguyên lịch sử bán hoàn tất. Hàng trả và khoản hoàn truyền riêng, chống xử lý lặp.
- Kho và Phân tích đọc dòng bán hoàn tất, có mã giao dịch/dòng, cửa hàng, điểm tồn, SKU, lượng cơ sở và thời điểm. Dùng ngày Việt Nam để gom chuỗi theo ngày. Dữ liệu khách lẻ không cần hồ sơ khách.

## 4. Tái sử dụng và điều kiện trước khi triển khai

- Mã hiện có đã có tra cứu khả dụng, logic FEFO, khóa số dư, xác thực bước lượng và sổ giao dịch. Dịch vụ giữ chỗ/handover và hồ sơ hàng giao thất bại hiện mang tham chiếu từ luồng cũ. Xác định phần tái sử dụng và hợp đồng mới trước khi nối vào bán tại quầy.
- Nhóm cần chốt trường xác nhận chuyển khoản, xử lý đối soát và thẩm quyền chấp thuận trả. Thiết kế API phải có ca hai lượt bán tranh chung số dư, thiếu một dòng, gửi lại sau timeout, không có quyền tại điểm và trả hàng vượt lượng đã bán.

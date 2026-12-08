# 19 — Ranh giới các khu giao diện nội bộ

**Trạng thái:** Nhóm chốt ngày 2026-11-06 cách tách Admin Panel khỏi khu vận hành Bán hàng/Kho.
**Nguồn chuẩn:** [Đặc tả thống nhất v0.74](../specs/00-unified-specification.md), FR-15–18, FR-22–25 và D-43–D-44.

## 1. Các web nội bộ và Admin Panel

| Khu | Mục đích | Thao tác ghi và phê duyệt |
|---|---|---|
| Bán hàng | Lập và hoàn tất giao dịch tại quầy, ghi nhận thanh toán, hàng trả và hoàn tiền. | Giới hạn theo quyền và cửa hàng được gán. |
| Kho | Xem tồn, mua hàng/PO, nhận hàng/QC, điều chuyển, dự báo và đề xuất bổ sung theo nhiệm vụ. | Thao tác tồn, PO, QC, điều chuyển/đề xuất và các quyết định tương ứng trên hồ sơ nghiệp vụ theo quyền đã chốt. |
| Admin Panel | Trang tổng quan riêng để theo dõi kho, kết quả bán hàng, tình trạng tài khoản, việc chờ xử lý và lịch sử sự kiện quan trọng. | Trang tổng quan chỉ đọc. Mục quản lý tài khoản, hồ sơ quyền và phạm vi dành riêng cho Quản trị viên; thay đổi bắt buộc ghi audit. Không đặt nút phê duyệt nghiệp vụ tại trang tổng quan. |

Phạm vi mục tiêu gồm Web Bán hàng tại quầy, Web Quản lý kho và Web Phân tích. Khung React hiện tại có các khu Bán hàng, Kho và Admin Panel. Admin Panel phục vụ quản trị dùng chung theo quyền. Web Phân tích đọc dữ liệu Bán hàng và Kho để cung cấp dashboard, bộ lọc và báo cáo KPI.

## 2. Quyền và luồng màn hình

- Dùng năm hồ sơ quyền và phạm vi theo tài khoản đã chốt; hiển thị đường dẫn không thay thế kiểm tra quyền ở backend. Người có nhiều hồ sơ chỉ thấy dữ liệu/thao tác phù hợp với từng quyền và điểm được giao.
- Trang tổng quan Admin đọc dữ liệu trong phạm vi được phép. Số việc chờ là thông tin theo dõi; nếu có liên kết, người dùng mở hồ sơ trong khu nghiệp vụ và backend kiểm tra lại quyền xem/duyệt tại đó. Không thực hiện quyết định ngay trên thẻ tổng quan.
- Quản trị viên quản lý tài khoản, hồ sơ quyền và phạm vi ở mục quản lý truy cập. Quyền nghiệp vụ được cấp riêng.
- Quản lý được phân quyền xem audit theo phạm vi đã chốt; nhân viên chỉ xem lịch sử thuộc điểm được giao. Nhật ký không sửa/xóa qua ứng dụng. Bố cục màn hình không mở rộng phạm vi xem.
- Thao tác trả/hoàn tiền nằm cạnh hồ sơ Bán hàng. Phê duyệt PO, ngoại lệ, QC, điều chuyển và đề xuất nằm tại hồ sơ Kho tương ứng.

## 3. Dữ liệu trên trang tổng quan Admin

| Nhóm thông tin | Nguồn chuẩn | Giới hạn |
|---|---|---|
| Tồn và tình trạng các kho/cửa hàng | Kho | Chỉ tổng hợp/chi tiết trong phạm vi được phép; số dư vẫn do Kho tính. |
| Kết quả bán hàng và doanh thu nếu có | Bán hàng hoặc KPI do Phân tích tổng hợp từ dữ liệu Bán hàng | Cần ghi rõ công thức, trạng thái đơn tính vào số liệu, thời gian và phạm vi trước khi triển khai chỉ tiêu doanh thu; không gọi đó là lợi nhuận ròng. |
| Tài khoản và quyền | Năng lực phân quyền dùng chung | Tổng quan theo quyền; thao tác gán/thu hồi chỉ ở mục quản lý truy cập dành cho Quản trị viên. Không đưa mật khẩu, OTP hay bí mật xác thực lên dashboard/audit. |
| Việc chờ xử lý | Hồ sơ Bán hàng/Kho | Số liệu theo dõi và liên kết tới hồ sơ; quyết định thực hiện trong khu nghiệp vụ theo quyền. |
| Sự kiện lịch sử quan trọng | Nhật ký kiểm toán FR-24 | Lọc theo quyền/phạm vi; bản ghi chỉ bổ sung và không sửa/xóa qua ứng dụng. |
| KPI vận hành | Phân tích | Chỉ số tối thiểu và điều kiện dữ liệu theo FR-23; hiển thị thiếu dữ liệu/giới hạn khi áp dụng. |

Trang tổng quan không tự thêm chỉ tiêu tài chính, công thức doanh thu, trạng thái tài khoản hoặc quyền xem mới. Danh sách thẻ và bố cục chi tiết được thiết kế theo API/dữ liệu thực có; chỉ tiêu chưa có hợp đồng nguồn/công thức không được hiển thị như số đã xác thực.

## 4. Điểm nối triển khai frontend

- Trong khung giao diện hiện tại, các đường dẫn dự kiến là `/` cho điểm vào nội bộ, `/sales` cho bán tại quầy, `/warehouse` cho Kho và `/admin` cho Admin Panel. URL và cách triển khai ba web sẽ được thống nhất khi tích hợp.
- Màn “Xem tồn kho” hiện được đặt dưới `/admin` để kiểm tra API và đăng nhập là màn nghiệp vụ Kho. Khi làm khung FE, chuyển màn này sang `/warehouse`; Admin Panel sau đó có trang tổng quan riêng. Tái sử dụng API đọc tồn và kiểm tra quyền/phạm vi hiện có.
- Mỗi đầu việc nghiệp vụ có người dùng nên khép kín BE/API và màn FE tối thiểu đủ dùng để review; các hợp đồng nội bộ không có thao tác người dùng không cần thêm màn hình riêng.
- Web Phân tích có giao diện và điểm truy cập riêng. Chưa chốt URL, xác thực dùng chung hay riêng, cách triển khai backend và hạ tầng.

## 5. Việc thiết kế chi tiết còn mở

- Hợp đồng chỉ số doanh thu: định nghĩa số nào được tính, kỳ thời gian, xử lý hoàn/trả và nguồn dữ liệu. Đây là công việc thiết kế trước khi code thẻ doanh thu, không tự suy ra từ tổng tiền đơn.
- Bộ thẻ và cách lọc của trang tổng quan Admin theo dữ liệu/API hiện có. Các KPI bắt buộc vẫn theo FR-23; các chỉ số phụ thuộc dữ liệu chỉ hiển thị khi nguồn đáng tin cậy.
- Những nội dung nghiệp vụ tại mục 18.1 của đặc tả vẫn chờ nhóm/giảng viên; việc tách giao diện không chốt thay chúng.

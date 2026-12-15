# Cập nhật ca bán hàng và Android ngày 14/12/2026

Nhân viên được đăng ký nhiều ca mỗi ngày, không trùng ca. Mỗi ca tối đa hai nhân viên. Đăng ký và hủy đều có xác nhận. Sau khi hủy, nhân viên phải liên hệ chủ cửa hàng để xếp lại cùng ca, ngày. Chủ cửa hàng vẫn chịu giới hạn sức chứa và giờ bắt đầu.

Trang ca hiển thị tổng thời gian đã đăng ký và thực làm theo tuần thứ Hai–Chủ nhật và tháng của ngày đang chọn. Thực làm chỉ tính bản chấm mới nhất có đủ giờ vào, ra. Ca thiếu công được báo riêng.

Bảng shift_cancellations được tạo khi backend khởi động bằng create_all. Những lần hủy cũ không có lịch sử sẽ không bị áp dụng hồi tố. Khóa ghi theo cửa hàng được dùng trước kiểm tra số chỗ.

Android Preview 1.0.010 cho phép xem đồng nghiệp cùng ca, tổng giờ tuần và tháng, xác nhận đăng ký và hủy. Nút đăng ký giải thích khi ca đầy hoặc cần chủ cửa hàng xếp lại. APK dùng giao diện tương thích VPS, cùng chữ ký thử nghiệm với Preview 009. Đã kiểm tra giao diện mô phỏng 360 px, chưa thử trên thiết bị thật.

Mỗi thẻ ca hiển thị tên đồng nghiệp trong cùng cửa hàng. Chỉ chủ cửa hàng xem được bảng chấm công của cả cửa hàng.

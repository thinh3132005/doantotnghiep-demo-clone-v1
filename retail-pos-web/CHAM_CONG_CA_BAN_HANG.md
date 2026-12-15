# Chấm công ca bán hàng trên web và Android

Mở `/shifts` để xem lịch theo ngày, tính theo giờ Việt Nam. Nhân viên có thể đăng ký nhiều ca khác nhau, mỗi ca một lần. Chỉ được đăng ký hoặc hủy trước khi ca bắt đầu.

| Ca | Giờ làm |
|---|---|
| Sáng | 07:00–12:00 |
| Chiều | 12:00–17:00 |
| Tối | 17:00–23:00 |

## Chủ cửa hàng

1. Chọn ngày, tìm nhân viên hoặc lọc **Cần chấm**.
2. Trong ca, dùng **Chấm vào** và **Chấm ra** để lấy giờ máy chủ. Nếu nhân viên không đi làm, chọn **Vắng** và xác nhận.
3. Nếu quên chấm, chọn **Nhập giờ**. Với ca đã kết thúc, nhập đủ giờ vào và giờ ra trong khung ca.
4. Mở **Chi tiết** để xem lịch sử và ghi lý do khi sửa. Nếu người khác đã cập nhật, mở lại phiếu để xem dữ liệu mới trước khi lưu.

Giờ đã chốt chỉ cộng các lượt có đủ giờ vào và ra. Ca vắng và ca chưa có giờ ra không được tính. Nhân viên chỉ xem được kết quả của mình. Ghi chú nội bộ và lịch sử chỉnh sửa chỉ hiển thị với chủ cửa hàng.

## Triển khai và kiểm thử

Backend tạo bảng `shift_attendance_events` khi khởi động. Sao lưu dữ liệu trước khi triển khai. Cập nhật backend trước khi đưa giao diện mới vào sử dụng.

- Trong `backend`, chạy `python -m pytest -q tests/test_shifts.py`.
- Trong `frontend`, chạy `npm run build`.
- Khi kiểm thử Android, dùng tài khoản và cửa hàng thử nghiệm. Bản Preview 1.0.008 dùng gói `com.retailpro.pos.preview` và kết nối đến máy chủ POS thật. Đây là bản thử nghiệm riêng, chưa đổi phiên bản phát hành chính thức.

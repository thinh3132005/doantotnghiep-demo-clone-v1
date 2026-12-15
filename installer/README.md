# MartVi Insight trên VPS riêng

[Tải MartVi-Setup.exe](https://github.com/thinh3132005/doantotnghiep-demo-clone-v1/releases/download/martvi-setup-v1.0.0/MartVi-Setup.exe) · [Mã SHA-256](https://github.com/thinh3132005/doantotnghiep-demo-clone-v1/releases/download/martvi-setup-v1.0.0/MartVi-Setup.exe.sha256)

Bộ cài dành cho bản trình diễn cá nhân. Dùng máy Windows 10/11 x64 có OpenSSH Client và VPS Ubuntu x86_64 mới (khuyến nghị 24.04, RAM 4 GB, trống 15 GB). Cần Internet, tài khoản SSH có sudo hoặc root và quyền chuyển tiếp cổng SSH. Docker Engine cần từ 28 trở lên. Bộ cài lấy docker.io từ Ubuntu nếu máy chưa có Docker. Nếu gói quá cũ, hãy cập nhật Docker trước khi thử lại.

1. So sánh kết quả `Get-FileHash .\MartVi-Setup.exe` trong PowerShell với tệp SHA-256. Tệp chưa có chữ ký số.
2. Mở tệp, chọn **1**, nhập IPv4 hoặc tên miền, tên người dùng SSH và cổng (thường là 22). Xác nhận bằng **y**. Đối chiếu vân tay SSH với thông tin từ nhà cung cấp trước khi chấp nhận. Dừng nếu khóa máy chủ thay đổi ngoài dự kiến.
3. Windows OpenSSH xử lý khóa SSH hoặc mật khẩu. Nếu dùng khóa riêng, cấu hình trước trong `%USERPROFILE%\.ssh\config`. Khi sudo yêu cầu, nhập mật khẩu tài khoản Ubuntu. Ký tự mật khẩu có thể không hiện.
4. Đợi cài xong. Dùng thông tin đăng nhập hiển thị trong cửa sổ và giữ cửa sổ mở.

| Trang | Địa chỉ trên Windows | Vai trò |
|---|---|---|
| Bán hàng | http://127.0.0.1:15174/login | Chủ cửa hàng |
| Kho | http://127.0.0.1:18020/ | demo-kho |
| MartVi Insight | http://127.0.0.1:15173/signin | Quản trị hệ thống |

Nhấn Enter để đóng đường hầm. Các dịch vụ vẫn chạy trên Ubuntu. Lần sau mở tệp và chọn **2**. Nếu cài đặt gián đoạn, chạy lại **1** cùng phiên bản để kiểm tra và tiếp tục. Tài khoản mẫu hiển thị khi cài lại là thông tin ban đầu.

## Dữ liệu và giới hạn

- Chỉ dùng VPS riêng đáng tin cậy. Cả hai đầu đường hầm dùng địa chỉ loopback. Các tiến trình khác trên máy và tài khoản có quyền chuyển tiếp SSH cũng có thể truy cập. Không đưa dịch vụ mẫu ra Internet. Không nhập dữ liệu khách hàng thật.
- Bộ cài tải mã tại commit đã đóng gói, dùng Docker dựng từng ứng dụng và khởi tạo SQLite riêng. Các tệp cơ sở dữ liệu có sẵn trong Git bị loại khỏi bản dựng ứng dụng. Không sao chép dữ liệu VPS hiện tại, cấu hình thư, khóa AI hay ánh xạ cửa hàng riêng. Dữ liệu mẫu của ba ứng dụng có thể khác nhau.
- Dữ liệu và khóa nằm trong `/var/lib/martvi-private-demo`. Sao lưu riêng trước khi thay đổi. Không đẩy thư mục này lên GitHub. Bộ cài dừng khi gặp container khác phiên bản. Đây chưa phải công cụ nâng cấp.
- Nếu lỗi, kiểm tra cổng 15174, 18020, 15173 trên cả hai máy, dung lượng bằng `df -h`, dịch vụ bằng `sudo docker ps -a` và nhật ký bằng `sudo docker logs --tail 50 martvi-private-bi` (hoặc `martvi-private-pos`, `martvi-private-warehouse`). Dừng cả ba bằng `sudo docker stop martvi-private-bi martvi-private-pos martvi-private-warehouse`. Chọn **1** để bật lại.

## Tự đóng gói và phát hành

Từ gốc kho Git trên Windows, chạy ` .\installer\build.ps1` để tạo EXE và mã kiểm tra trong Downloads. Commit mã đã rà soát trước khi dựng. VPS cần đọc được commit trên GitHub. Nếu dùng bản sao riêng, truyền `-Repository ten-chu-kho/ten-kho`.

Để phát hành lên kho GitHub công khai của bạn, kiểm tra remote origin, toàn bộ lịch sử sắp đẩy và loại bỏ dữ liệu riêng trước khi công khai. Đăng nhập GitHub CLI bằng `gh auth login`, sau đó chạy ` .\installer\publish.ps1 -Tag martvi-setup-v1.0.1` với số phiên bản mới. Sau khi xác nhận YES, script đẩy commit hiện tại lên main và tạo GitHub Release kèm EXE và SHA-256. Người chỉ cài đặt không cần GitHub CLI.

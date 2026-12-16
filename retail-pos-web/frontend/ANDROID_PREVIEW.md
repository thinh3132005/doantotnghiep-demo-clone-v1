# RetailPro POS Android 1.0.011 Preview

Bản thử nghiệm sử dụng mã POS trong thư mục src. Gói com.retailpro.pos.preview có thể cài song song với bản chính.

## Build từ thư mục frontend

Cài JDK 21, Android SDK 37 và Node.js. Đặt biến môi trường VITE_DEFAULT_SERVER_URL thành địa chỉ HTTPS của máy chủ POS trước khi build. Dùng máy chủ có API ca bán hàng và quỹ tương ứng.

    npm ci
    npm run build
    npx cap sync android
    cd android
    .\gradlew.bat -PposPreview :app:assembleDebug

Tệp đầu ra nằm trong app/build/outputs/apk/debug/app-debug.apk. Để cập nhật tại chỗ cần ký bằng cùng khóa với bản Preview đã cài.

## Kiểm tra trên điện thoại

- Tạo giỏ rồi tải lại trang trong cùng phiên và kiểm tra số lượng.
- Mở ca, nhập tiền đầu ca, bán hàng và kiểm tra tên nhân viên cùng ca trên hóa đơn.
- Kiểm đếm tiền, đối chiếu chênh lệch và đóng ca trước khi bàn giao.

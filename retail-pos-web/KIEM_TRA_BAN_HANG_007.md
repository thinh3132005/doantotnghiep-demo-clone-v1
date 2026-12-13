# Kiểm tra Bán hàng và Đơn hàng · Android 1.0.007

Ngày 13/12/2026 · Bản demo · Mốc đối chiếu `3c9a9d2`

| Hạng mục | Đã triển khai | Bằng chứng |
|---|---|---|
| Quầy bán | Thẻ hàng, chỉ báo số lượng, xem giỏ và tổng tiền, nút quét, gợi ý bán kèm ngang, khóa thanh toán chuyển khoản khi chưa xác nhận | [PosPage](frontend/src/pages/PosPage.tsx), [CSS di động](frontend/src/mobile.css) |
| Hóa đơn và trả hàng | Bộ lọc thu gọn, xem và in, giới hạn số lượng theo phần còn lại, xem trước tiền hoàn và thay đổi điểm | [InvoicesPage](frontend/src/pages/InvoicesPage.tsx), [Tính hoàn](backend/app/services/refunds.py) |
| Kiểm soát giao dịch | Chặn hủy hóa đơn hoàn thành. Gửi lại cùng mã thao tác không tạo phiếu mới. Không có trần cố định về số lần trả, tổng lượng trả không được vượt lượng mua | [API](backend/app/routers/invoices.py), [Kiểm thử HTTP](backend/tests/test_return_limits_http.py) |
| Khách hàng | Phân nhóm, lịch sử điểm, tích 1 điểm mỗi 10.000đ, đổi theo bội 10 điểm tương ứng 1.000đ. Giới hạn 5% và kiểm tra biên lãi từng mặt hàng, không cộng dồn giảm giá | [Điểm thưởng](backend/app/services/rewards.py), [Giao diện](frontend/src/components/MemberRewards.tsx) |
| Kho | Cửa hàng đã đối soát và cấu hình mới dùng Kho. Xuất đủ giỏ theo FEFO. Phiếu trả chờ Kho nhận đủ, sau đó nhân viên chọn Kiểm tra với Kho và ghi nhận hoàn tiền thủ công | [Tích hợp](backend/app/warehouse_sync.py), [Kiểm thử POS và Kho](backend/tests/test_pos_warehouse.py) |

## Kết quả kiểm tra

- 52 kiểm thử backend đạt, gồm ba ca kiểm tra quyền riêng pos, invoices và customers, 0 bỏ qua. Có cảnh báo thư viện Starlette TestClient. Tích hợp Kho chạy qua HTTP với Django và SQLite tạm.
- TypeScript và Vite build thành công, có cảnh báo dung lượng JavaScript. Chrome mô phỏng 320×568, 360×740, 412×915, 740×360, khung thu nhỏ 360×420 và máy tính 1366×768. Kiểm tra giỏ hàng, xác nhận chuyển khoản, bộ lọc, giới hạn trả và báo giá hoàn bằng dữ liệu giả lập.
- Gradle assembleDebug thành công. Đã kiểm tra chữ ký APK, căn chỉnh và đối chiếu đủ 3 tệp giao diện với bản build. Chưa kiểm thử camera, máy in và thiết bị Android thật.

## Lưu ý vận hành

APK dùng thử **RetailPro POS 007** có mã gói `com.retailpro.pos.preview` và chữ ký debug khác bản 006. Cài song song, đăng nhập lại. Ứng dụng kết nối máy chủ thật. Thao tác thanh toán hoặc trả hàng có thể ghi dữ liệu thật.

Cấu hình `WAREHOUSE_BINDINGS` mặc định rỗng. Chỉ cấu hình sau khi khớp mã hàng, tên, đơn vị, bước số lượng và tồn khả dụng. Tắt tác vụ tự tạo tồn mẫu cho cửa hàng liên kết. Khi mất phản hồi, thử lại đúng mã thao tác. Nếu mất mã, phải đối soát trước khi lập giao dịch mới vì POS và Kho dùng hai cơ sở dữ liệu riêng.

Trước khi nâng cấp cần sao lưu và kiểm tra trùng mã thao tác trả theo cửa hàng do có chỉ mục duy nhất mới. Không đưa bản sao dữ liệu vận hành vào commit. Điểm thưởng và Android là phần mở rộng của bản demo ngoài MVP web nội bộ v0.74.

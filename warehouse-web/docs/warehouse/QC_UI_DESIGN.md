# Thiết kế giao diện QC

Cập nhật 2026-11-24. Thiết kế cục bộ cho `/warehouse/qc`, theo đặc tả v0.73, thiết kế 19 và `QC_DECISIONS.md`. Không thay đổi yêu cầu nghiệp vụ hoặc hợp đồng Bán hàng.

## Không gian làm việc

- Tổng quan: bốn thẻ trạng thái tính trên dữ liệu API đã tải; tìm theo SKU/tên/mã lô/phiếu/PO, lọc trạng thái và dữ liệu hạn; bảng phân trang 10/20/50 lô.
- Mở một lô: thông tin gốc/hiệu lực, số lượng nhận/cách ly/khả dụng và bốn tab Thông tin lô, Checklist, Chứng từ & sai lệch, Kết quả & quyết định. Mỗi phần hàng được chọn và kiểm tra độc lập.
- Hồ sơ & phê duyệt: bảng sai lệch/xác minh/ngoại lệ, lọc đã/chưa xử lý, 10 hồ sơ mỗi trang; chỉ mở một hồ sơ chi tiết. Ghi sai lệch ngoài PO giữ nguyên API và trường dữ liệu.
- Cấu hình QC: chỉ người có quyền cấu hình được thấy; tách giới hạn bằng chứng, phiên bản chính sách và quản lý giữ bằng chứng. Mẫu ngưỡng chỉ điền khi chủ động chọn.

## Checklist và bản nháp

Không tự chọn Đạt. Tiến độ chỉ tính các kết quả đã ghi ở server. Không áp dụng chỉ bật khi chính sách cho phép và không thuộc tiêu chí bắt buộc. Ghi chú chung chỉ dùng cho mục Đạt chưa có ghi chú riêng; Không đạt/Không áp dụng cần lý do riêng. Lỗi chất lượng có liên kết sang khu tải bằng chứng đúng phần hàng.

API hiện chỉ có `save_check`, chưa hỗ trợ transaction lưu nhiều tiêu chí. Một nút Lưu checklist gửi tuần tự các mục thay đổi, dừng khi lỗi và hiển thị số mục được server xác nhận. Không báo cả checklist thành công khi chỉ ghi được một phần. Bản nháp lỗi/chưa gửi được giữ; mục đã ghi được đồng bộ lại. Nâng cấp lưu nguyên tử cần endpoint riêng ở đầu việc backend sau khi thống nhất.

Bản nháp và đối tượng File được giữ tại trang QC cha theo lô/phần/hồ sơ, qua chuyển tab và quay lại danh sách. Chưa lưu qua tải lại toàn trang, đăng xuất hoặc đóng trình duyệt; không lưu dữ liệu bằng chứng vào localStorage. Hoàn tác chỉ khôi phục checklist nháp của phần hiện tại, không gửi lệnh xóa/sửa server.

## An toàn thao tác và trạng thái

- Quyết định giải phóng/Không đạt, xử lý sai lệch, duyệt/từ chối xác minh/ngoại lệ đều có hộp xác nhận. Backend tiếp tục quyết định quyền, phân tách người lập/duyệt và điều kiện nghiệp vụ.
- Khi POST thành công nhưng GET làm mới lỗi, thông báo rõ thao tác đã ghi; khóa thao tác tiếp theo đến khi tải lại thành công. Không tự gửi lại POST.
- Đang tải có trạng thái chờ; lỗi kết nối giữ dữ liệu/bản nháp và khóa ghi; 401/403 xóa dữ liệu hiển thị cũ và cho thử lại. Thiếu quyền ghi hiển thị chỉ đọc. Danh sách rỗng có hướng dẫn/xóa bộ lọc.
- Số lượng định dạng từ fixed decimal bằng BigInt, bỏ số 0 dư mà không mất độ chính xác. Mã trạng thái có nhãn tiếng Việt; chứng từ vẫn tải qua endpoint được bảo vệ.
- CSS chỉ thuộc `qc-workspace`/`qcw-*`; giữ sidebar và khung chung. Desktop bốn thẻ; tablet hai thẻ, cột biểu mẫu xếp dọc, bảng có cuộn ngang bên trong. Không sửa Product hoặc UI Bán hàng.

## Giới hạn và kiểm tra

API tổng hợp đang giới hạn tối đa 100 bản ghi mỗi tập dữ liệu; phân trang/tìm kiếm frontend áp dụng trong tập đã tải. Thẻ thống kê và chú thích ghi rõ phạm vi, không tuyên bố là số liệu toàn bộ lịch sử. Mở rộng cần API phân trang/lọc phía server ở đầu việc riêng.

Chạy tại `frontend`: `node --experimental-strip-types --test tests/qc-workflow.test.mjs`, `npm run lint`, `npm run build`. Node hiện dùng v24. Kiểm tra localhost bằng các tài khoản lâu dài hiện có; không ghi mật khẩu vào repo. Xem bằng chứng thực tế trong `TASK_PROGRESS.md`.

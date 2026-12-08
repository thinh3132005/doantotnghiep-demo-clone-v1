# Frontend

Khu vực React/TypeScript cho website khách và ứng dụng nội bộ với ba khu điều hướng riêng: Admin Panel, Kho và Bán hàng. Backend quyết định quyền truy cập nghiệp vụ và phạm vi điểm. Căn cứ: mục 5–6, FR-15–25, D-01, D-43 của đặc tả và thiết kế 19 về ranh giới giao diện nội bộ.

Khung chạy bằng Vite với một ứng dụng React. `/` là khu vực khách. Các đường dẫn nội bộ dùng chung đăng nhập nhân viên: `/admin` là trang tổng quan chỉ đọc; `/admin/access` cho Quản trị viên tra cứu tài khoản nội bộ hiện có và gán/thu hồi hồ sơ, quyền xem tồn, phạm vi điểm; `/admin/history` vẫn chờ API đọc audit; `/warehouse` có màn tra cứu tồn theo mã điểm/SKU và lô; `/warehouse/history` tra cứu lịch sử giao dịch tại điểm được phân quyền; `/sales` là khung cho nghiệp vụ Bán hàng sẽ được bổ sung sau. Trang tổng quan chưa hiển thị chỉ số khi chưa có hợp đồng nguồn/công thức. Liên kết quản lý truy cập chỉ hiện với hồ sơ Quản trị và backend kiểm tra lại quyền ở API. Các khu khác vẫn là khung điều hướng; quyền nghiệp vụ không phát sinh từ menu. Backend vẫn kiểm tra hồ sơ quyền, mã thao tác `inventory.view_stock` và phạm vi điểm trước khi trả số dư hoặc lịch sử. Chưa có luồng tạo tài khoản trên giao diện hoặc dữ liệu tồn mẫu tự động; tài khoản Quản trị đầu tiên vẫn cần được cấu hình ngoài màn này.

Sau khung này, mỗi đầu việc có người dùng nên đi cùng BE/API và phần FE tương ứng để có thể chạy, thử và review ngay. Các dịch vụ liên phân hệ không có màn thao tác trực tiếp chỉ cần kiểm tra qua hợp đồng và test phù hợp.

Chạy trong thư mục này: `npm ci`, sau đó `npm run dev`. Dùng `npm run build` để kiểm tra TypeScript và bản build, `npm run lint` để kiểm tra mã frontend. Vite chuyển tiếp `/api` đến Django ở `127.0.0.1:8000`.

`/warehouse/purchase-orders` hỗ trợ xem/tải PDF của PO đã duyệt, gửi nhà cung cấp theo quyền `inventory.purchase.send`, xem lịch sử gửi và ghi nhận phản hồi. Trong môi trường phát triển, email được lưu cục bộ tại `.local_emails/` để kiểm tra; cần cấu hình thông tin bên đặt hàng và địa chỉ kho trước khi tạo PDF.

`/warehouse/receipts` xem PO đã duyệt và ghi nhiều đợt nhận tại kho trung tâm theo quyền `inventory.receive`; có thể thêm nhiều lô cùng SKU trong một phiếu. Màn `/warehouse` hiển thị thêm lượng **đang về** từ PO đã duyệt còn chưa thực nhận tại kho trung tâm, tách khỏi tồn vật lý, cách ly và khả dụng. `/warehouse/qc` cho tài khoản có quyền QC/kho/quản lý trung tâm cấu hình chính sách, tách phần hàng, ghi checklist, bằng chứng, sai lệch, ngoại lệ và quyết định. Backend chặn giải phóng nếu thiếu cấu hình hoặc điều kiện; menu không cấp quyền.


Trang `/warehouse/transfers` có danh sách/tìm kiếm/phân trang phía server, lập nhiều SKU, cấu hình bảo vệ nguồn, chi tiết lô/giữ/xuất/nhận nhiều đợt/sai lệch và xác nhận thao tác. Menu chỉ mở khi có quyền điều chuyển ở điểm được gán. Người chưa có quyền cần Quản trị cấp action và phạm vi; không có tài khoản hoặc quyền mặc định. Số dư hiển thị điều chuyển đang vận chuyển đến riêng với PO đang về. Ghi chú/bản nháp ở trang được giữ khi chuyển tab; không lưu qua đăng xuất/tải lại trang.


`/warehouse/stocktakes` có danh sách/lọc/phân trang, chọn lô và chụp số dư, nhập/lưu kết quả nhiều dòng, gửi/rút/duyệt và hồ sơ ngoài sổ. Quyết định có xác nhận; chênh lệch chưa duyệt không thay tồn. Dữ liệu giao dịch mới làm snapshot hết hiệu lực; cần đếm lại, không tự cập nhật số đếm theo tồn. Ghi chú/nháp giữ qua tab; không lưu qua tải lại hoặc đăng xuất.

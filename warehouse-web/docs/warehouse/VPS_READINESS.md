# Chuẩn bị Web Kho độc lập cho nhóm

Ứng viên trên feat/warehouse-pos-integration-20261226, nền 92f620a75df2829ec77a438a96bdc9309286bdb3. Chưa phát hành, chưa có URL dịch vụ đã xác minh. Chỉ đóng gói warehouse-web. Không chạy quy trình đẩy toàn bộ nhóm hoặc tự động triển khai.

## Điều kiện chặn triển khai

1. Chốt với chủ VPS tên miền HTTPS, đường dẫn lưu bền, mạng riêng, cổng nội bộ chưa dùng và cửa sổ bảo trì. Một ứng dụng Kho, PostgreSQL riêng, volume riêng, vùng QC_PRIVATE_ROOT riêng ngoài static. Không chia sẻ database/role với POS hoặc BI. Dùng khóa bí mật mới trong kho bí mật máy chủ, không đưa vào Git, Docker image, log hay trình duyệt. Không sao chép khóa Windows. Không dùng dữ liệu SQLite kèm repository, seed, dữ liệu benchmark, bản ghi demo hoặc tài khoản mặc định.
2. Mặc định đề xuất DB kiểm thử trống, chỉ tạo khi được duyệt. Nếu chọn bản sao 5202, phải có phê duyệt riêng và rà phân loại dữ liệu trước. Dừng ghi có giám sát, sao lưu mã hóa cả PostgreSQL và tệp QC riêng tại cùng mốc nhất quán. Phục hồi thử vào vùng tách biệt, đối chiếu danh sách migration, bảng, ràng buộc, số lượng, sổ/tồn, quyền, tuyến, đường dẫn tệp tương đối, kích thước và SHA-256 từng tệp. Không chuyển tài khoản thật, bản ghi xác thực hay dữ liệu cá nhân nếu chưa có phương án loại trừ hoặc thay thế được duyệt. Không ghép bản sao vào DB đang hoạt động. Cùng tên migration giữa hai nhánh không đủ để chứng minh cấu trúc và dữ liệu tương thích.
3. **Dừng nếu chưa có chốt kiểm tra PostgreSQL chạy trước migration và khởi động.** settings của nhóm có thể rơi về SQLite. Lệnh mặc định Dockerfile.render tự migrate nên phải thay lệnh chạy ở môi trường triển khai. Không dùng lệnh mặc định. Chuẩn bị giá trị kỳ vọng được duyệt độc lập gồm cụm/volume PostgreSQL, host, cổng, DB, role và schema. Quy trình vận hành phải trả mã lỗi khác 0 nếu bất kỳ so sánh nào sai, kể cả thiếu biến. Chưa có cấu hình VPS để xác nhận các giá trị này.
4. Trước khi kết nối, kiểm cấu hình hiệu lực của chính image mới trong môi trường chạy. Chỉ một alias default, ENGINE bằng django.db.backends.postgresql, NAME, HOST, PORT, USER khớp phiếu duyệt. DATABASE_URL nếu có sẽ được ưu tiên, không để cấu hình chồng chéo. Không in URL, password hoặc settings. Kiểm kết nối thật trong giao dịch chỉ đọc bằng truy vấn bên dưới và so với đích đã duyệt, bao gồm search_path, server và volume. Không chấp nhận tài khoản superuser, createdb, createrole hoặc quyền truy cập DB phân hệ khác. Dùng role khởi tạo schema riêng với quyền DDL giới hạn nếu cần. Kiểm lại bằng role chạy ứng dụng sau nâng cấp.

```sql
BEGIN READ ONLY;
SELECT current_database(), current_user, current_schema(), current_schemas(false),
       inet_server_addr(), inet_server_port(), current_setting('server_version_num'),
       rolsuper, rolcreatedb, rolcreaterole
FROM pg_roles WHERE rolname = current_user;
ROLLBACK;
```

5. Kiểm tra DB trống thực sự hoặc đúng nền đã duyệt. Kiểm tra bảng hiện có, lịch sử django_migrations, migrate --plan, sqlmigrate và kiểm tra sao lưu trước khi ghi. Từ đúng nền nhóm chỉ thêm access_audit.0004_warehouse_access (bảng hồ sơ Kho và quan hệ điểm) và inventory.0039_dispatchroute (bảng tuyến). Không ánh xạ ngầm, không tự cấp quyền. DB trống cần duyệt đầy đủ plan ban đầu riêng. Nếu khác thì dừng. Không fake migration. Sau khi chạy ngoài tiến trình web, kiểm lại schema thực, khóa ngoại, unique/check, migrate --check, manage.py check --deploy và không còn migration chờ. Chưa áp dụng bất cứ migration nào lên máy chủ.
6. Không bật ghi SKU ở nhóm. sales.Product và sales.UnitOfMeasure là model chuẩn được Django Kho dùng trong DB Kho, không phải kết nối trực tiếp PostgreSQL của POS. Cần chốt nguồn đồng bộ SKU, đơn vị, bước và ánh xạ cửa hàng với chủ POS. Không tạo bản sao SKU để né thiếu dữ liệu. Mô hình M5 và chuỗi mô phỏng không đi vào dự báo vận hành.
7. Tài khoản nhóm vẫn theo grant cũ. Không tự chuyển thành ADMIN/MANAGER/STAFF, không gộp quyền. Quản trị cũ giữ /api/admin/access/, hồ sơ mới dùng /api/inventory/access/ và phải có quyền quản trị Kho riêng. Không có đăng ký công khai. DB mới cần quy trình nội bộ đã duyệt để cấp quản trị Kho đầu tiên. Nhân viên được lập từ trung tâm theo tuyến chủ động chỉ định. Tuyến không cấp quyền tồn/sổ hay quyền nhận ở đích. Tra cứu điểm ngoài phạm vi qua danh mục thông thường bị chặn cả với người chỉ có quyền đọc danh mục. Không tự mở all_points. Giữ quyền mua cấp chuỗi riêng với quyền tại điểm. Phải kiểm tra người thứ hai cho QC đang chờ trước khi chuyển.
8. Chạy dịch vụ dưới tài khoản hạn chế trên mạng riêng, không công khai PostgreSQL hoặc cổng ứng dụng. HTTPS qua reverse proxy chỉ chuyển host Kho, không thay cổng POS/BI. Giới hạn ALLOWED_HOSTS, CSRF_TRUSTED_ORIGINS, DEBUG tắt, cookie Secure, kiểm tra header proxy và origin. Cấu hình gửi thư ngoài tắt trong kiểm thử. Không bật các đường đọc mới trước khi duyệt. Kiểm quyền tải QC, chặn phục vụ đường dẫn dữ liệu tĩnh ngoài thư mục build.

## Ba mức nghiệm thu tách biệt

- Ứng dụng sẵn sàng khi đúng DB và schema, đúng phiên bản tài nguyên, trang Kho và API session/health trả đúng nội dung. Health HTTP đơn độc không xác minh lưu trữ.
- Xác thực tích hợp theo COUNTER_DISCOVERY.md qua HTTPS bằng tài khoản riêng đúng người nhận, đúng quyền tại cửa hàng và điểm đích, session và CSRF. Không dùng chung tài khoản quản lý hoặc tin actor do máy khách khai báo. Thử từ chối thiếu quyền, sai điểm và thiếu CSRF. WAREHOUSE_COUNTER_DISCOVERY mặc định tắt, chỉ bật theo phê duyệt riêng. Kiểm mã/tên có dấu, phân trang, đơn vị và bước thập phân. Kiểm tra giao dịch bán hoàn tất có phạm vi và ngày kinh doanh trước khi nhập lịch sử.
- Liên thông thực cần phía POS gọi đúng URL chưa được công bố, kiểm phiếu gửi 3, nhận 2 còn 1, nhận tiếp và gửi lại không cộng lần hai, lô sai hoặc hết hạn, xuất FEFO, trả hàng, đối soát và cạnh tranh. Chạy trên môi trường thử chung có phê duyệt. Kho là nơi duy nhất ghi biến động kho. Một bộ kiểm thử đóng vai POS không xác nhận ứng dụng POS thật đã kết nối.

## Quay lui

Giữ image cũ, cấu hình định tuyến trước đó, bản sao riêng đã xác minh. Nếu có lỗi, ngừng nhận ghi, giữ dữ liệu và bằng chứng mới. Chỉ quay lại ứng dụng cũ khi bảo đảm tương thích với quyền và dữ liệu đã phát sinh. Bản cũ không hiểu hồ sơ mới hoặc tuyến mới, không dùng để phục vụ tài khoản đã chuyển đổi. Nếu chưa chứng minh an toàn, duy trì bảo trì. Không tự đảo migration, xóa bảng hay phục hồi đè giao dịch. Xác nhận lại dữ liệu, quyền và kết nối trước khi cho phép ghi.

# Chuẩn bị Web Kho độc lập cho nhóm

Ứng viên thay mã Kho từ bản cá nhân 5202 trên nền main f1082a96581a67cddf16569d4252653d4dd87048. Giữ hợp đồng tích hợp tại 3ded6d1. Chỉ đóng gói warehouse-web.

## Điều kiện chặn triển khai

1. Chốt với chủ VPS tên miền HTTPS, đường dẫn lưu bền, mạng riêng, cổng nội bộ chưa dùng và cửa sổ bảo trì. Một ứng dụng Kho, PostgreSQL riêng, volume riêng, vùng QC_PRIVATE_ROOT riêng ngoài static. Không chia sẻ database/role với POS hoặc BI. Dùng khóa bí mật mới trong kho bí mật máy chủ, không đưa vào Git, Docker image, log hay trình duyệt. Không sao chép khóa Windows. Không dùng dữ liệu SQLite kèm repository, seed, dữ liệu benchmark, bản ghi demo hoặc tài khoản mặc định.
2. Mặc định đề xuất DB kiểm thử trống, chỉ tạo khi được duyệt. Nếu chọn bản sao 5202, phải có phê duyệt riêng và rà phân loại dữ liệu trước. Dừng ghi có giám sát, sao lưu mã hóa cả PostgreSQL và tệp QC riêng tại cùng mốc nhất quán. Phục hồi thử vào vùng tách biệt, đối chiếu danh sách migration, bảng, ràng buộc, số lượng, sổ/tồn, quyền, tuyến, đường dẫn tệp tương đối, kích thước và SHA-256 từng tệp. Không chuyển tài khoản thật, bản ghi xác thực hay dữ liệu cá nhân nếu chưa có phương án loại trừ hoặc thay thế được duyệt. Không ghép bản sao vào DB đang hoạt động. Cùng tên migration giữa hai nhánh không đủ để chứng minh cấu trúc và dữ liệu tương thích.
3. Mã mới yêu cầu PostgreSQL. Dockerfile.render bật WAREHOUSE_PRODUCTION=1, chỉ chạy Gunicorn. Cần khai báo DJANGO_DB_ENGINE=postgresql, POSTGRES_HOST/PORT/DB/USER/PASSWORD, DJANGO_SECRET_KEY ngẫu nhiên dài tối thiểu 50 ký tự, DJANGO_ALLOWED_HOSTS cụ thể, QC_PRIVATE_ROOT tuyệt đối nằm ngoài ứng dụng. Dùng HTTPS, miền riêng, proxy tin cậy ghi đè X-Forwarded-Proto và chặn truy cập trực tiếp upstream. Cookie phiên warehouse_sessionid và CSRF warehouse_csrftoken chỉ gửi qua HTTPS. Đăng nhập mới sau chuyển. Chặn triển khai đến khi đối chiếu đích thực tế ở bước 4 và xác minh chứng thư máy chủ.
4. Trước khi kết nối, kiểm cấu hình hiệu lực của chính image mới trong môi trường chạy. Chỉ một alias default, ENGINE bằng django.db.backends.postgresql, NAME, HOST, PORT, USER khớp phiếu duyệt. Loại DATABASE_URL khỏi môi trường, cấu hình production sẽ từ chối giá trị này. Không in URL, password hoặc settings. Kiểm kết nối thật trong giao dịch chỉ đọc bằng truy vấn bên dưới và so với đích đã duyệt, bao gồm search_path, server và volume. Không chấp nhận tài khoản superuser, createdb, createrole hoặc quyền truy cập DB phân hệ khác. Dùng role khởi tạo schema riêng với quyền DDL giới hạn nếu cần. Kiểm lại bằng role chạy ứng dụng sau nâng cấp.

```sql
BEGIN READ ONLY;
SELECT current_database(), current_user, current_schema(), current_schemas(false),
       inet_server_addr(), inet_server_port(), current_setting('server_version_num'),
       rolsuper, rolcreatedb, rolcreaterole
FROM pg_roles WHERE rolname = current_user;
ROLLBACK;
```

5. So sánh migrate --plan, sqlmigrate và bản sao trước mọi ghi. Từ main f1082a9 dự kiến inventory 0034–0039 cùng access_audit.0004. Từ 3ded6d1 hoặc bản 5202 đã có đủ bảng dự kiến không có bước mới. Giữ 0004 của nhóm, không tự chuyển quyền cũ. Kiểm tra riêng hồ sơ legacy và các quyền gán trực tiếp, không áp lại 0004. DB mới duyệt toàn bộ kế hoạch. Chạy migration riêng với quyền giới hạn rồi kiểm tra migrate --check và check --deploy.
6. Mặc định tắt đăng ký danh mục. Khi có phê duyệt, chỉ định một Quản lý đang có quyền inventory.catalog.read và inventory.catalog.register qua WAREHOUSE_REGISTRAR. Ghim riêng WAREHOUSE_CATALOG_HOST/PORT/NAME/USER khớp PostgreSQL Kho và vai trò ứng dụng giới hạn. Xác nhận cổng trong máy chủ 5432 và schema public. Tắt cấu hình để khóa ghi mà vẫn giữ quyền. sales.Product và sales.UnitOfMeasure ở trong Django Kho. POS tiêu thụ danh mục theo hợp đồng, quản lý giá bán và bật bán.
7. Tài khoản nhóm vẫn theo grant cũ. Không tự chuyển thành ADMIN/MANAGER/STAFF, không gộp quyền. Quản trị cũ giữ /api/admin/access/, hồ sơ mới dùng /api/inventory/access/ và phải có quyền quản trị Kho riêng. Không có đăng ký công khai. DB mới cần quy trình nội bộ đã duyệt để cấp quản trị Kho đầu tiên. Nhân viên được lập từ trung tâm theo tuyến chủ động chỉ định. Tuyến không cấp quyền tồn/sổ hay quyền nhận ở đích. Tra cứu điểm ngoài phạm vi qua danh mục thông thường bị chặn cả với người chỉ có quyền đọc danh mục. Không tự mở all_points. Giữ quyền mua cấp chuỗi riêng với quyền tại điểm. Phải kiểm tra người thứ hai cho QC đang chờ trước khi chuyển.
8. Chạy dịch vụ dưới tài khoản hạn chế trên mạng riêng, không công khai PostgreSQL hoặc cổng ứng dụng. HTTPS qua reverse proxy chỉ chuyển host Kho, không thay cổng POS/BI. Giới hạn ALLOWED_HOSTS, CSRF_TRUSTED_ORIGINS, DEBUG tắt, cookie Secure, kiểm tra header proxy và origin. Cấu hình gửi thư ngoài tắt trong kiểm thử. Không bật các đường đọc mới trước khi duyệt. Kiểm quyền tải QC, chặn phục vụ đường dẫn dữ liệu tĩnh ngoài thư mục build.

## Ba mức nghiệm thu tách biệt

- Ứng dụng sẵn sàng khi đúng DB và schema, đúng phiên bản tài nguyên, trang Kho và API session/health trả đúng nội dung. Health HTTP đơn độc không xác minh lưu trữ.
- Xác thực tích hợp theo COUNTER_DISCOVERY.md qua HTTPS bằng tài khoản riêng đúng người nhận, đúng quyền tại cửa hàng và điểm đích, session và CSRF. Không dùng chung tài khoản quản lý hoặc tin actor do máy khách khai báo. Thử từ chối thiếu quyền, sai điểm và thiếu CSRF. WAREHOUSE_COUNTER_DISCOVERY mặc định tắt, chỉ bật theo phê duyệt riêng. Kiểm mã/tên có dấu, phân trang, đơn vị và bước thập phân. Kiểm tra giao dịch bán hoàn tất có phạm vi và ngày kinh doanh trước khi nhập lịch sử.
- Liên thông thực cần phía POS gọi đúng URL chưa được công bố, kiểm phiếu gửi 3, nhận 2 còn 1, nhận tiếp và gửi lại không cộng lần hai, lô sai hoặc hết hạn, xuất FEFO, trả hàng, đối soát và cạnh tranh. Chạy trên môi trường thử chung có phê duyệt. Kho là nơi duy nhất ghi biến động kho. Một bộ kiểm thử đóng vai POS không xác nhận ứng dụng POS thật đã kết nối.

## Quay lui

Giữ image cũ, cấu hình định tuyến trước đó, bản sao riêng đã xác minh. Nếu có lỗi, ngừng nhận ghi, giữ dữ liệu và bằng chứng mới. Chỉ quay lại ứng dụng cũ khi bảo đảm tương thích với quyền và dữ liệu đã phát sinh. Bản cũ không hiểu hồ sơ mới hoặc tuyến mới, không dùng để phục vụ tài khoản đã chuyển đổi. Nếu chưa chứng minh an toàn, duy trì bảo trì. Không tự đảo migration, xóa bảng hay phục hồi đè giao dịch. Xác nhận lại dữ liệu, quyền và kết nối trước khi cho phép ghi.

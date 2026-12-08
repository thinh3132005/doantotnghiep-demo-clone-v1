# Hướng dẫn làm việc trong repository

## Phạm vi người dùng đã xác nhận

- Tên đề tài nhánh: **“Nghiên cứu và xây dựng hệ thống quản lý kho hàng tích hợp trí tuệ nhân tạo hỗ trợ dự báo nhu cầu và gợi ý nhập hàng”.**
- Người dùng phụ trách **toàn bộ phân hệ Quản lý kho**: nghiệp vụ, backend, API, frontend khu Kho và AI dự báo nhu cầu. Không xác định nhiệm vụ chính của người dùng từ các file được sửa gần đây.
- Phạm vi Kho gồm: điểm tồn và ánh xạ cửa hàng–điểm tồn; tham chiếu SKU chung, lô, số dư và sổ giao dịch; nhập, xuất, kiểm kê, điều chỉnh; nhà cung cấp, đề xuất mua, đơn mua, nhận hàng; QC, hàng trả, điều chuyển; tích hợp kiểm tra tồn, giữ, giải phóng và xuất hàng với Bán hàng; dự báo nhu cầu và đề xuất bổ sung; giao diện Kho và các API tương ứng.
- **AI dự báo nhu cầu.** Đề xuất nhập hàng/điều chuyển dùng quy tắc nghiệp vụ có thể giải thích và cần người có quyền phê duyệt; không gọi bản thân quy tắc đề xuất là AI.
- Bán hàng sở hữu danh mục SKU/đơn vị cơ sở dùng chung, website khách, đơn, thanh toán và trạng thái giao. Kho sở hữu điểm tồn, số dư, giao dịch, mua/nhận/QC/điều chuyển, kết quả nghiệp vụ tồn và dự báo/gợi ý bổ sung. Phân tích sở hữu data mart, dashboard và KPI, đọc dữ liệu nghiệp vụ theo hợp đồng; không ghi thay đổi tồn. Thống nhất hợp đồng liên phân hệ khi sửa dữ liệu hoặc luồng dùng chung.
- Đăng nhập nhân viên, Admin, phân quyền, giao diện chung và điều hướng là công việc người dùng đã hỗ trợ tích hợp, **không phải nhiệm vụ chính** của họ.

## Bắt đầu và duy trì công việc

1. Đầu mỗi phiên, đọc file này và [tiến độ Kho](docs/warehouse/TASK_PROGRESS.md), sau đó kiểm tra `git status`, nhánh hiện tại và mã thực tế trước khi chọn việc tiếp theo.
2. Lấy [đặc tả thống nhất](docs/specs/00-unified-specification.md) làm nguồn yêu cầu và ranh giới MVP; đọc [phân công phân hệ](docs/design/06-repository-and-integration-workflow.md), [backlog](docs/design/05-implementation-backlog.md), [hợp đồng Bán hàng–Kho](docs/design/17-sales-inventory-order-contract.md) và [nền sổ tồn](docs/design/18-inventory-stock-ledger-foundation.md) trước việc liên quan. Đọc thêm thiết kế chuyên đề phù hợp; không tự chốt tham số hoặc hành vi còn mở.
3. Sau mỗi chức năng hoặc giai đoạn quan trọng, cập nhật tiến độ Kho với bằng chứng file/commit/PR và kết quả kiểm thử thực tế. Không đánh dấu hoàn thành nếu chưa có bằng chứng triển khai hoặc kiểm thử phù hợp. Phân biệt nền kỹ thuật với quy trình nghiệp vụ hoàn chỉnh.
4. Nếu tài liệu, mã và trạng thái PR không khớp, báo cáo sự khác biệt để người dùng xác nhận. Không ghi đè hướng dẫn của thành viên khác hoặc tự thay đổi đặc tả chung.
5. Nhánh ngắn hạn theo đầu việc, phối hợp review hợp đồng dùng chung theo tài liệu 06. Tiêu đề và mô tả PR viết **tiếng Việt** theo yêu cầu người dùng. Không tự commit, push hoặc tạo PR khi một yêu cầu cụ thể cấm các bước đó.

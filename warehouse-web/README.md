# Hệ thống bán hàng, kho và AI/Phân tích

Repo chung cho ba phần của đồ án tốt nghiệp: website bán hàng online, quản lý kho và AI/Phân tích dữ liệu.

## Tài liệu chuẩn

- [Đặc tả thống nhất](docs/specs/00-unified-specification.md), phiên bản 0.73: nguồn chuẩn cho yêu cầu và phạm vi MVP.
- [Thiết kế](docs/design/): kiến trúc logic, luồng tích hợp, quyền, dữ liệu, backlog và quyết định kỹ thuật.
- [Quy trình cộng tác](docs/design/06-repository-and-integration-workflow.md): một repo chung, nhánh ngắn hạn theo đầu việc và Pull Request.
- [Hướng dẫn làm việc](AGENTS.md) và [tiến độ phân hệ Kho](docs/warehouse/TASK_PROGRESS.md): phạm vi đã xác nhận, bằng chứng triển khai và công việc tiếp theo.
- [Stack và bố trí dự án](docs/design/07-technology-decision-and-project-layout.md): React/TypeScript, Django REST Framework/Python, Python cho AI/Phân tích và PostgreSQL.

## Phạm vi triển khai

Nhóm triển khai phần đã chốt trong đặc tả trước. Những nội dung đang chờ giảng viên/nhóm được ghi tại mục 18 của đặc tả và không được xem là quyết định đã chốt. Đề xuất công việc theo thứ tự phụ thuộc nằm trong [backlog triển khai](docs/design/05-implementation-backlog.md).

## Khu vực thực hiện

- [frontend](frontend/): website khách và Admin Panel.
- [backend](backend/): API và nghiệp vụ Bán hàng, Kho, phân quyền, audit, tích hợp.
- [analytics](analytics/): KPI, chuẩn bị dữ liệu và dự báo nhu cầu.

Khung kỹ thuật hiện dùng một ứng dụng React cho hai khu vực giao diện, một ứng dụng Django chia mô-đun và một package Python cho AI/Phân tích. Danh mục SKU/đơn vị cơ sở có model nền tại `sales.Product` và `sales.UnitOfMeasure`; Kho có điểm tồn, lô và sổ tồn nội bộ. Admin Panel có đăng nhập nhân viên và API xem tồn theo quyền được cấp tại điểm. Chưa nạp dữ liệu nghiệp vụ mẫu.

## Chạy cục bộ

Yêu cầu: Python 3.13, Node.js 24, npm và Docker Compose. Tại thư mục gốc, sao chép `.env.example` thành `.env`, rồi thay các giá trị mẫu bằng bí mật cục bộ. Không commit `.env`.

```powershell
docker compose up -d db
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver
```

Ở terminal khác:

```powershell
cd frontend
npm ci
npm run dev
```

Mở `http://127.0.0.1:5173/` cho website khách, `http://127.0.0.1:5173/admin` cho khung Admin Panel. `http://127.0.0.1:8000/api/health/` chỉ kiểm tra tiến trình API. Vite chuyển tiếp `/api` tới Django khi phát triển. Xem README từng khu vực để biết ranh giới và trạng thái triển khai.

## Cộng tác

Tạo nhánh ngắn hạn từ `main` cho từng đầu việc, ghi FR/D liên quan trong Pull Request và nhờ người phụ trách mô-đun liên quan rà soát khi thay đổi hợp đồng dùng chung. Không đưa khóa bí mật, cấu hình cá nhân hoặc dữ liệu nghiên cứu lớn vào repo.

Pull Request và commit lên `main` chạy `.github/workflows/shared-checks.yml`: kiểm tra migration và test Django trên PostgreSQL 17, lint/build frontend, cài và import package Phân tích. Workflow dùng tài khoản PostgreSQL tạm riêng của CI; không cần `.env` hoặc bí mật cục bộ của thành viên.

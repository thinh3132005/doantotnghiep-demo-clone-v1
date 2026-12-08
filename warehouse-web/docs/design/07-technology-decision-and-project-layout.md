# 07 — Quyết định stack và bố trí dự án

**Trạng thái:** Stack đã được nhóm chốt ngày 2026-11-02; bố trí mã nguồn và vận hành bên dưới là thiết kế khởi đầu để nhóm triển khai từng phần đã chốt.  
**Nguồn nghiệp vụ:** `docs/specs/00-unified-specification.md` phiên bản 0.73. Tài liệu này ghi quyết định kỹ thuật, không thêm hoặc sửa FR/D và không tự chốt nội dung nghiệp vụ tại mục 18 của đặc tả.

## 1. Quyết định công nghệ đã chốt

| Thành phần | Công nghệ | Vai trò trong MVP |
|---|---|---|
| Frontend | React + TypeScript | Web nội bộ gồm Bán hàng tại quầy, Kho và Admin Panel theo quyền. |
| Backend API | Python + Django REST Framework | Cung cấp API và xử lý nghiệp vụ Bán hàng, Kho, phân quyền theo vai trò/điểm và audit. |
| AI/Phân tích | Python | Xử lý dữ liệu, KPI và dự báo nhu cầu. Việc huấn luyện/đánh giá dùng dữ liệu công khai đã xác minh; dữ liệu vận hành mô phỏng có nhãn riêng. |
| Dữ liệu nghiệp vụ | PostgreSQL | Lưu dữ liệu quan hệ, giao dịch nghiệp vụ và dữ liệu tổng hợp cần thiết cho MVP. |

Khung chạy cục bộ đã chọn Python 3.13, Django 5.2, DRF 3.16, React 19, TypeScript 7, Vite 8, Node.js 24 và PostgreSQL 17. Phiên bản khóa trong `backend/requirements.txt`, `frontend/package-lock.json`; PostgreSQL chạy qua `compose.yaml`. Package AI/Phân tích chưa chọn thư viện huấn luyện, vì phải xác minh dữ liệu và baseline trước. Cách chạy tác vụ theo lịch và môi trường triển khai vẫn là thiết kế tiếp theo. Đây là quyết định kỹ thuật của khung cục bộ, không phải yêu cầu nghiệp vụ. (Mục 5–6, 10–13, 18.2; FR-01–25; D-07, D-16–D-17, D-38, D-43.)

## 2. Bố trí ứng dụng đề xuất

Repo chung đã được nhóm chốt ở `06-repository-and-integration-workflow.md`. Cấu trúc khởi đầu đề xuất:

```text
docs/
  specs/          đặc tả nguồn chuẩn
  design/         quyết định và hợp đồng thiết kế
frontend/         web nội bộ Bán hàng, Kho, Admin: React/TypeScript
backend/          API: Django REST Framework/Python
  sales/          nghiệp vụ Bán hàng
  inventory/      nghiệp vụ Kho
  access_audit/   quyền theo điểm và nhật ký kiểm toán
  integrations/   ranh giới hợp đồng tích hợp
analytics/        xử lý dữ liệu, KPI và công việc AI bằng Python
```

Khung dùng một backend Django, một frontend React và một package Python cho Phân tích. Mã hiện tại còn trang giới thiệu website khách ở `/`. Lát Bán hàng tại quầy sẽ chuyển `/` sang điểm vào nội bộ.

Kiến trúc mục tiêu có thêm web nội bộ riêng cho Phân tích, đọc dữ liệu Bán hàng và Kho theo hợp đồng. Nhóm Phân tích thiết kế giao diện và dữ liệu tổng hợp. Cấu trúc thư mục, cách xác thực, giao thức và hạ tầng cho web này chốt ở đầu việc tích hợp.

Nhóm AI/Phân tích chịu trách nhiệm kỹ thuật cho pipeline dự báo; **Kho vẫn là chủ sở hữu nghiệp vụ** của kết quả dự báo và gợi ý bổ sung theo đặc tả. Phân tích sở hữu Data Mart/KPI và chỉ đọc nguồn nghiệp vụ. Ranh giới này không thay đổi theo cấu trúc thư mục. (Mục 6, 10–11, 13.3–13.4; FR-08–11, FR-23; D-05–D-07, D-16–D-17, D-42.)

## 3. Cách lưu và trao đổi dữ liệu

1. PostgreSQL là kho dữ liệu quan hệ chung của MVP. Mỗi phân hệ chỉ ghi các thực thể mình sở hữu theo `01-architecture-and-domain-model.md` và `04-data-dictionary-and-logical-contracts.md`; một cơ sở dữ liệu không cho phép bỏ qua ranh giới này. (Mục 6, 13; D-07.)
2. Bán hàng và Kho hoàn tất bán và xuất toàn giỏ trong cùng giao dịch PostgreSQL. Kho sở hữu sổ tồn. Mã thao tác chống ghi lặp theo thiết kế 17.
3. Kho và Phân tích đọc dòng bán tại quầy đã hoàn tất và dữ liệu trả riêng theo hợp đồng. Dự báo có mã SKU–cửa hàng–ngày và nguồn gốc dữ liệu/mô hình.
4. Tệp đính kèm/bằng chứng nếu phát sinh được tham chiếu bằng metadata; nơi lưu tệp và chính sách truy cập sẽ xác định cùng checklist QC và môi trường triển khai. Không đặt ảnh hay dữ liệu huấn luyện lớn trực tiếp vào PostgreSQL theo mặc định. (FR-14; mục 8.1, 15, 18.2; D-20, D-37.)

## 4. Trình tự tạo khung và triển khai

| Bước | Kết quả cần có | Căn cứ |
|---|---|---|
| Đồng bộ baseline tài liệu | Đặc tả 0.72, thiết kế 01–07 và README trong repo chung; bỏ ngoài ghi chú trao đổi giảng viên và bí mật cấu hình. | Mục 1, 17–18; tài liệu thiết kế 06 |
| Khung frontend/backend/analytics | Cấu trúc dự án, cách chạy cục bộ, cấu hình mẫu không chứa bí mật; chọn phiên bản tương thích. | Mục 5–6, 13–14; FR-24–25; D-07, D-38, D-43 |
| Hợp đồng và nền dùng chung | Mã SKU, điểm tồn, đơn vị cơ sở, quyền/phạm vi, audit; thống nhất trường và thời gian liên phân hệ. | Mục 6, 13.5, 18.2; FR-01–02, FR-24–25; D-07, D-17, D-38, D-43 |
| Lát nghiệp vụ đầu tiên | Sổ tồn/giữ chỗ và luồng đơn theo `05-implementation-backlog.md`, qua nhánh ngắn hạn và Pull Request. | FR-03–07, FR-17; mục 8.2; D-02–D-11 |

## 5. Việc kỹ thuật còn phải thiết kế

- Bản khung đã khóa phiên bản trực tiếp và dùng Vite/npm cho frontend, pip cho backend. Cập nhật phiên bản phải đi qua Pull Request và kiểm tra tương thích. **[ĐÃ CHỌN CHO KHUNG CỤC BỘ]**
- Điều hướng mục tiêu: `/` vào ứng dụng nội bộ, `/sales` cho bán tại quầy, `/warehouse` cho Kho và `/admin` cho quản trị.
- Chốt lịch chạy dự báo, xử lý trùng/trễ và khả năng khôi phục.
- Hoàn thiện xác thực, hợp đồng hoàn tất bán, ánh xạ cửa hàng–điểm tồn và nguồn dữ liệu dự báo.
- Các mục nghiệp vụ tại mục 18.1 của đặc tả vẫn chờ giảng viên/nhóm; không gán mặc định khi tạo khung mã nguồn. **[CẦN XÁC NHẬN]**

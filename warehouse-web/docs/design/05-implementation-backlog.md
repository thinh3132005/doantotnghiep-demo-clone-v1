# 05 — Backlog triển khai theo phạm vi đã chốt

**Trạng thái:** Bản phân rã logic để triển khai. Nhóm đã chốt stack và có khung dự án; xem `07-technology-decision-and-project-layout.md`. Hợp đồng/model SKU dùng chung đầu tiên ở `08-shared-sku-contract.md`.
**Nguồn chuẩn** [Đặc tả thống nhất v0.76](../specs/00-unified-specification.md).

Mục tiêu là triển khai các yêu cầu đã chốt mà không đợi quyết định còn mở. Các phần phụ thuộc được ghi rõ và phải để cấu hình/điểm nối cho tới khi nhóm hoặc giảng viên xác nhận; không tự tạo giá trị mặc định mang ý nghĩa nghiệp vụ.

## 1. Cách đọc trạng thái

| Trạng thái | Ý nghĩa |
|---|---|
| **Sẵn sàng phân rã** | Nghiệp vụ đủ căn cứ để lập công việc theo FR/D. Stack đã chốt; việc bắt đầu viết mã cần khung dự án và cấu hình môi trường phù hợp. |
| **Triển khai theo cấu hình** | Cần dữ liệu thực tế như tài khoản, điểm, SKU và tham số QC. |
| **Có phần phụ thuộc** | Có thể làm phần đã chốt; chỉ phần hành vi phụ thuộc quyết định mở mới để chờ. |
| **Chờ giảng viên/nhóm** | Không triển khai hành vi chưa được quyết định; chuẩn bị phương án/điểm tích hợp nhưng chưa coi là đã chốt. |

## 2. Thứ tự triển khai khuyến nghị

Thứ tự dưới đây phản ánh phụ thuộc nghiệp vụ, không khóa cách chia ứng dụng hay kiến trúc triển khai.

Với chức năng có người dùng, chia đầu việc nhỏ theo lát BE/API và màn FE đủ dùng để review trong khu Bán hàng hoặc Kho; không đợi hoàn thành toàn bộ BE của một phân hệ mới làm FE. Khung điều hướng nội bộ cần đưa màn “Xem tồn kho” về khu Kho và để `/admin` cho tổng quan/quản lý truy cập theo thiết kế 19. Việc này không làm thay đổi thứ tự phụ thuộc nghiệp vụ dưới đây; trang tổng quan Admin đọc dữ liệu từ các lát đã có và không tự sinh nghiệp vụ ghi mới.

| Thứ tự | Mảng công việc | Phần đã chốt có thể triển khai | Cấu hình/phụ thuộc cần giữ riêng | Truy vết |
|---:|---|---|---|---|
| 1 | **Nền dữ liệu và quyền dùng chung** | SKU, đơn vị cơ sở, tài khoản nội bộ, quyền theo điểm và audit. | Cấu hình tài khoản và điểm. | FR-01–02, FR-24–25 |
| 2 | **Sổ tồn và nghiệp vụ kho cốt lõi** | Tồn theo điểm/lô, giữ, xuất, cách ly, kiểm kê và điều chỉnh. | Dữ liệu lô và số dư. | FR-03–07 |
| 3 | **Mua hàng, nhận hàng, QC và điều chuyển** | Giá theo bảng giá/hợp đồng hiệu lực; nhân viên Mua hàng lập PO, Quản lý có quyền duyệt; ngoại lệ giá có chứng từ và người khác duyệt; nhận tại kho trung tâm; QC trước khả dụng; Quản lý kho trung tâm duyệt ngoại lệ hạn dùng; điều chuyển cần duyệt và nhận hàng mới tăng tồn đích. | Giá trị ngưỡng hạn dùng; tiêu chí đạt/không đạt; chi tiết trường/bằng chứng checklist; loại và trường chứng từ; mã nhà cung cấp/SKU/PO. Không giải phóng lô chưa đủ tiêu chí. | FR-06, FR-09–10, FR-13–14, FR-24; mục 8.1, 9, 11, 14; D-04, D-06, D-18–D-20, D-38–D-39 |
| 4 | **Bán tại quầy** | Nhân viên lập giỏ, ghi nhận tiền mặt/chuyển khoản đã kiểm tra. POS lưu hóa đơn sau xác nhận xuất toàn giỏ, hỗ trợ gửi lại cùng mã và đối soát ca lỗi theo thiết kế 17. | Quyền, ánh xạ tại điểm và trường chứng từ thanh toán. | FR-07, FR-15–18, FR-21 |
| 5 | **Hủy nháp, trả và hoàn tiền** | Hủy nháp, liên kết trả với giao dịch gốc, kiểm tra hàng thực nhận và ghi nhận hoàn tiền thủ công. | Điều kiện trả, thẩm quyền và ghi chú đối soát. | FR-04, FR-22, FR-24 |
| 6 | **Web Phân tích và tích hợp dữ liệu** | Web nội bộ riêng. KPI từ dòng bán tại quầy hoàn tất và dữ liệu Kho. Kho cung cấp dự báo SKU–cửa hàng–ngày và đề xuất có giải thích. | Hợp đồng đọc, quyền, cách đồng bộ và đánh giá mô hình. | FR-08–11, FR-23 |

## 3. Ranh giới cho phần còn mở

| Nội dung còn mở | Có thể làm trước | Phải chờ xác nhận |
|---|---|---|
| Thanh toán tại quầy | Ghi nhận tiền mặt hoặc chuyển khoản đã kiểm tra. | Trường đối chiếu và xử lý khi đã nhận tiền nhưng chưa hoàn tất. |
| Ghi chú đối soát | Cập nhật ba trạng thái hoàn tiền; mã giao dịch/chứng từ vẫn tùy chọn. | Nội dung ghi chú và có bắt buộc hay không. |
| Checklist QC | Dựng cấu trúc đúng các hạng mục đã ghi ở FR-14/mục 8.1/D-20 và hỗ trợ cấu hình ngưỡng. | Tiêu chí đạt/không đạt, giá trị ngưỡng, điều kiện bắt buộc ảnh/quét và trường chứng từ. Không tự cho lô đạt khi tiêu chí/ngưỡng chưa được cấu hình. |
| Điểm bán–kho | Dùng ánh xạ đã có. | Cấu hình mã cửa hàng và điểm tồn thực tế. |
| Dataset/mô hình | Chuẩn bị quy trình gắn nhãn dữ liệu mô phỏng và hợp đồng dữ liệu dự báo độc lập mô hình. | Xác minh bộ dữ liệu công khai, baseline và chọn mô hình sau khảo sát. |

## 4. Điều kiện trước khi bắt đầu viết mã

Nhóm dùng React/TypeScript, Django REST Framework/Python và PostgreSQL. Phần Phân tích và dự báo dùng Python.

Sau khi nhóm chọn công nghệ, mỗi mảng ở mục 2 có thể được phân rã thành công việc theo FR/D hiện có. Không tạo FR/D mới trong backlog này. Tiêu chí nghiệm thu vẫn lấy từ mục 12 của đặc tả; backlog không thay thế hoặc diễn giải lại chúng.

## 5. Phạm vi không đưa vào backlog MVP

- Website khách, luồng giao hàng, VNPAY, COD, OTP, loyalty và khuyến mãi tại quầy.
- Tự động chuyển tiền hoàn, thiết bị bán hàng chuyên dụng và gợi ý sản phẩm bằng AI.
- Kế toán, lợi nhuận ròng toàn doanh nghiệp, ROI trong sản phẩm.

## 6. Truy vết

| Nhóm backlog | Căn cứ chính |
|---|---|
| Nền dữ liệu, quyền, audit | FR-01–02, FR-12, FR-24–25; mục 4.3, 6, 14; D-07, D-17, D-38, D-43 |
| Tồn, lô, xuất bán và trả hàng | FR-03–08, FR-22, mục 8.2 |
| Mua hàng, QC, điều chuyển, duyệt | FR-06, FR-09–10, FR-13–14, FR-24; mục 8.1, 9, 14; D-04, D-06, D-18–D-20, D-38–D-39 |
| Bán tại quầy, thanh toán và hàng trả | FR-07, FR-15–18, FR-21–22, mục 8.2, 13.1–13.2 |
| Phân tích và AI dự báo | FR-08–11, FR-23; mục 10–13, 15; D-05–D-07, D-16–D-17, D-36–D-37, D-42 |

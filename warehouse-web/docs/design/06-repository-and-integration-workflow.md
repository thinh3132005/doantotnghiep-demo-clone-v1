# 06 — Tổ chức kho mã và quy trình tích hợp

**Trạng thái:** Đã chốt dùng một repository chung và nhánh ngắn hạn theo đầu việc. Các chi tiết vận hành còn lại được ghi riêng ở mục 6.  
**Phạm vi:** Cách ba phần Bán hàng, Kho và AI/Phân tích phối hợp mã nguồn. Tài liệu này không thay đổi yêu cầu nghiệp vụ, phạm vi MVP hoặc FR/D trong đặc tả.

## 1. Quyết định đã chốt

Ba phần Bán hàng, Kho và AI/Phân tích dùng **một repository chung**. Mã được tổ chức theo mô-đun cùng các phần dùng chung; mỗi nhóm chịu trách nhiệm chính cho mô-đun của mình và thống nhất giao diện liên phân hệ trước khi triển khai.

Nhóm tạo nhánh ngắn hạn **theo đầu việc**, không tạo repo riêng cho từng người và không giữ nhánh dài hạn cho từng đề tài đến cuối kỳ mới tích hợp. Repo chung đã được tạo tại `DoCuong2611/datn-retail-management-system` dưới tài khoản `DoCuong2611`; chủ repo đã mời hai thành viên còn lại. Việc chấp nhận lời mời và người phụ trách tích hợp do nhóm theo dõi/phân công.

Lý do: các phân hệ có luồng dữ liệu và phụ thuộc nghiệp vụ trực tiếp — ví dụ Bán hàng cần kết quả giữ chỗ từ Kho, còn Phân tích đọc dữ liệu từ Bán hàng và Kho. Một repo giúp rà soát thay đổi hợp đồng và tích hợp cùng nhau. Căn cứ ranh giới miền và luồng tại `01-architecture-and-domain-model.md`, `02-integration-contracts-and-state-flows.md`, `04-data-dictionary-and-logical-contracts.md`.

## 2. Cách chia quyền sở hữu

| Nhóm phụ trách | Phạm vi chính | Phối hợp cần thiết |
|---|---|---|
| Bán hàng | Mô-đun và web nội bộ Bán hàng tại cửa hàng | Thống nhất với Kho về khả dụng, hoàn tất bán và xuất toàn giỏ. Thống nhất với Phân tích về dòng bán hoàn tất. |
| Kho | Mô-đun Kho và các luồng nghiệp vụ tồn, mua hàng, nhận hàng, QC, điều chuyển | Thống nhất với Bán hàng về điểm phục vụ, SKU, lượng và sự kiện giữ/xuất; cung cấp dữ liệu tồn cho Phân tích |
| AI/Phân tích | Web nội bộ Phân tích riêng, xử lý dữ liệu, Data Mart và KPI | Đọc dữ liệu nghiệp vụ theo hợp đồng với Bán hàng và Kho. Thống nhất trường, mã, đơn vị, thời gian và nhãn dữ liệu. Kho sở hữu kết quả dự báo và gợi ý bổ sung. |
| Đại diện tích hợp do nhóm phân công | Theo dõi hợp đồng dùng chung, rà soát tích hợp và điều phối Pull Request có ảnh hưởng nhiều mô-đun | Không thay thế chủ sở hữu nghiệp vụ của từng mô-đun |

Nhóm đã chốt stack; cách bố trí dự án được đề xuất tại `07-technology-decision-and-project-layout.md`. Quyền sở hữu nghiệp vụ trong bảng trên vẫn là căn cứ khi phân chia thư mục và Pull Request.

## 3. Nhánh Git và quy trình Pull Request

### 3.1. Nhánh tích hợp chính

- `main` là nhánh tích hợp chung của repo đã tạo, giữ ở trạng thái có thể bàn giao/demo theo các mốc của nhóm.
- Không làm công việc trực tiếp trên `main`; mọi thay đổi đi qua Pull Request (PR).
- Không duy trì ba nhánh dài hạn `sales`, `inventory`, `analytics` đến cuối kỳ mới nhập. Nhánh dài hạn làm tăng khả năng lệch hợp đồng và xung đột tích hợp.

### 3.2. Nhánh theo công việc

Tạo nhánh ngắn hạn từ `main` cho từng đầu việc, ví dụ:

- `feat/sales-store-checkout`
- `feat/inventory-stock-ledger`
- `feat/analytics-demand-forecast`
- `fix/inventory-reservation-expiry`

Đẩy thay đổi thường xuyên lên nhánh, mở PR sớm khi cần góp ý, rà soát phần thay đổi và nhập vào `main` khi PR đã sẵn sàng. Sau khi nhập, có thể xóa nhánh công việc; lịch sử PR/commit vẫn được lưu trên GitHub. Đây là quy trình đề xuất theo GitHub Flow. [Tài liệu GitHub Flow](https://docs.github.com/en/get-started/using-github/github-flow)

### 3.3. Quy tắc rà soát đề xuất

- PR ghi mục tiêu, mô-đun bị ảnh hưởng, FR/D liên quan nếu có và ảnh hưởng đến hợp đồng liên phân hệ.
- Ít nhất một thành viên khác người tạo PR rà soát trước khi nhập `main`; PR sửa hợp đồng dùng chung cần người phụ trách mô-đun liên quan rà soát.
- Có thể bật bảo vệ `main` để yêu cầu PR và lượt duyệt. Các kiểm tra tự động chỉ cấu hình sau khi nhóm thống nhất cách build và kiểm tra của dự án. GitHub hỗ trợ quy tắc yêu cầu PR/duyệt cho nhánh được bảo vệ. [Tài liệu bảo vệ nhánh](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches)

Các quy tắc ở mục này là khuyến nghị để nhóm quyết định; chưa phải quy định nghiệp vụ hoặc yêu cầu đã được giảng viên phê duyệt.

## 4. Tích hợp ba phần

1. **Thống nhất hợp đồng dùng chung trước:** mã SKU, mã điểm tồn, đơn vị cơ sở, định dạng thời gian, mã đơn/sự kiện và trường dữ liệu Phân tích được phép đọc. Chi tiết tiếp tục theo `02-integration-contracts-and-state-flows.md` và `04-data-dictionary-and-logical-contracts.md`.
2. **Tích hợp nền dùng chung:** quyền/phạm vi điểm và audit theo thiết kế đã chốt; không để mỗi mô-đun tự tạo cách hiểu khác nhau.
3. **Tích hợp Kho với Bán hàng:** tra cứu khả dụng và hoàn tất bán tại quầy cùng bước xuất toàn giỏ theo thiết kế 17.
4. **Tích hợp Phân tích:** thống nhất nguồn đọc và nhãn dữ liệu công khai/mô phỏng; Phân tích không ghi ngược dữ liệu nghiệp vụ.
5. **Nhập từng lát chức năng qua PR:** mỗi lát cần đủ để rà soát được và nêu rõ phụ thuộc còn lại. Tiến độ và thứ tự backlog căn cứ `05-implementation-backlog.md`.

Thứ tự này là gợi ý tổ chức tích hợp theo phụ thuộc, không thay đổi thứ tự nghiệp vụ hoặc nghiệm thu trong đặc tả.

## 5. Ranh giới của quyết định repo

Quyết định hiện tại là một repo chung cho nhóm. Chỉ xem xét lại nếu sau này có yêu cầu chính thức từ nhà trường/giảng viên mâu thuẫn với quyết định này; nếu có, cần đánh giá lại cách quản lý hợp đồng và tích hợp giữa các repo.

## 6. Điểm chờ xác nhận

| Nội dung | Trạng thái |
|---|---|
| Dùng một repo chung cho ba phần | **ĐÃ CHỐT** |
| Dùng nhánh ngắn hạn theo đầu việc, không dùng repo riêng từng người | **ĐÃ CHỐT** |
| Tên nhánh tích hợp chính | **ĐÃ CÓ:** `main` |
| Bảo vệ nhánh và quy tắc duyệt PR | **[CHỜ THIẾT LẬP]**; yêu cầu PR được đề xuất ở mục 3 |
| Tài khoản sở hữu repo | **ĐÃ CÓ:** `DoCuong2611` |
| Hai thành viên được mời và người phụ trách tích hợp | **ĐÃ MỜI:** cần thành viên chấp nhận; **[CHỜ NHÓM PHÂN CÔNG]** người phụ trách tích hợp |
| Stack React/TypeScript, Django REST Framework/Python, Python cho AI/Phân tích và PostgreSQL | **ĐÃ CHỐT**; xem `07-technology-decision-and-project-layout.md` |
| Cấu trúc thư mục thực tế, build và kiểm tra tự động | **[THIẾT KẾ KỸ THUẬT TIẾP THEO]** |

## 7. Truy vết và ranh giới tài liệu

Quy trình repo/nhánh là quyết định tổ chức phát triển, không phải yêu cầu chức năng; tài liệu này không thêm hoặc sửa FR/D và không sửa đặc tả. Căn cứ liên quan là ranh giới phân hệ tại mục 6, hợp đồng liên phân hệ tại mục 13.5 và các nội dung thiết kế/tích hợp tại mục 18.2 của `docs/specs/00-unified-specification.md`, cùng các tài liệu thiết kế 01–05.

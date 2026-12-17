# 01 — Kiến trúc logic và mô hình miền

**Trạng thái:** Bản thiết kế đầu tiên ở mức logic/khái niệm; quyết định công nghệ sau đó xem thiết kế 07. Kiến trúc triển khai và giao thức tích hợp chi tiết vẫn cần thiết kế tiếp.  
**Nguồn chuẩn:** [Đặc tả thống nhất v0.74](../specs/00-unified-specification.md).

**Ghi chú cập nhật:** Bản kiến trúc logic này được viết trước khi nhóm chốt stack. Quyết định công nghệ và cách bố trí dự án sau đó được ghi tại `07-technology-decision-and-project-layout.md`; ranh giới nghiệp vụ trong tài liệu này vẫn được giữ nguyên.

Tài liệu chuyển các yêu cầu đã chốt thành ranh giới trách nhiệm, mô hình dữ liệu khái niệm và luồng liên phân hệ. Không thay đổi nghiệp vụ hoặc phạm vi MVP. Căn cứ: mục 5, FR-17, FR-25, D-01, D-24, D-25, D-43.


## 1. Nguyên tắc thiết kế

1. **Nguồn chuẩn:** Bán hàng sở hữu danh mục và giao dịch tại quầy. Kho sở hữu tồn và sổ. Phân tích chỉ đọc dữ liệu nghiệp vụ.
2. **Chủ sở hữu duy nhất khi ghi:** Bán hàng yêu cầu Kho xuất giỏ khi hoàn tất. Kho phản hồi kết quả xuất và kiểm tra hàng trả.
3. **Mã và đơn vị dùng chung:** Các phân hệ tham chiếu cùng SKU, điểm tồn, mã sự kiện; lượng liên phân hệ dùng đơn vị cơ sở của SKU. (FR-01, mục 6, mục 13.5, D-07, D-17.)
4. **Tách dữ liệu:** Bán hàng quản lý giao dịch, thanh toán và hoàn tiền. Kho quản lý số dư và lô.
5. **Bảo toàn kết quả** Kho ghi xuất toàn giỏ trong cơ sở dữ liệu Kho. POS chỉ báo hoàn tất sau xác nhận xuất và lưu hóa đơn. Dùng mã thao tác chống lặp và đối soát trường hợp lỗi sau lần xuất.
6. **Giao diện nội bộ:** Ba web phục vụ Bán hàng tại quầy, Quản lý kho và Phân tích. Admin Panel là chức năng quản trị dùng chung theo quyền.
7. **Ranh giới logic** Mỗi phân hệ giữ cơ sở dữ liệu riêng. POS gọi Kho qua HTTP theo thiết kế 17. Stack và bố trí khung hiện tại ở thiết kế 07. (Mục 13.5, mục 18.2, D-45.)

## 2. Kiến trúc tổng thể ở mức logic

```mermaid
flowchart LR
  Staff[Quản trị viên / quản lý / nhân viên] --> SalesUI[Web nội bộ Bán hàng tại quầy]
  Staff --> InventoryUI[Web nội bộ Quản lý kho]
  Staff --> Admin[Admin Panel: tổng quan / quản lý truy cập]
  Sales[Phân hệ Bán hàng]
  SalesUI --> Sales
  InventoryUI --> Inventory[Phân hệ Kho]
  Admin -->|Đọc theo quyền| Sales
  Admin -->|Đọc theo quyền| Inventory
  Staff --> AnalyticsUI[Web nội bộ Phân tích riêng]
  AnalyticsUI --> Analytics[Phân hệ Phân tích]

  Sales <-->|Kiểm tra và xuất đủ giỏ / kết quả hàng trả| Inventory
  Sales -->|Dòng bán hoàn tất và hàng trả| Analytics
  Inventory -->|Tồn, giao dịch, dự báo, đề xuất| Analytics

  Sales -->|Dòng bán hoàn tất| Forecast
  PublicData[Dữ liệu bán hàng công khai đã xác minh] --> Forecast[Dự báo thuộc phân hệ Kho]
  SimData[Dữ liệu vận hành mô phỏng, có nhãn riêng] --> Forecast
  Forecast --> Inventory

  Access[Phân quyền theo vai trò và điểm phụ trách] -. áp dụng xuyên suốt .-> SalesUI
  Access -. áp dụng xuyên suốt .-> InventoryUI
  Access -. áp dụng xuyên suốt .-> Admin
  Access -. áp dụng xuyên suốt .-> Sales
  Access -. áp dụng xuyên suốt .-> Inventory
  Access -. áp dụng xuyên suốt .-> AnalyticsUI
  Audit[Nhật ký kiểm toán dùng chung] -. ghi thao tác quan trọng .-> Sales
  Audit -. ghi thao tác quan trọng .-> Inventory
  Audit -. ghi thao tác quan trọng .-> Access
```

Sơ đồ thể hiện luồng logic và quyền sở hữu, không khẳng định mỗi hộp là tiến trình hay dịch vụ triển khai riêng. Admin đọc số liệu nghiệp vụ và KPI theo quyền; việc quản lý tài khoản/quyền đi qua năng lực phân quyền dùng chung, không ghi trực tiếp vào phân hệ Bán hàng/Kho. Phân quyền và kiểm toán là năng lực xuyên suốt, chưa được xác định là phân hệ nghiệp vụ thứ tư. (Mục 6, mục 13, FR-24–25, D-07, D-38, D-43–D-44.)

| Thành phần | Trách nhiệm mức logic | Căn cứ |
|---|---|---|
| Khu vận hành Bán hàng | Lập và hoàn tất bán tại quầy, ghi nhận thanh toán, trả và hoàn tiền theo quyền. | FR-15–18, FR-21–22, FR-25 |
| Khu vận hành Kho | Xem tồn, mua hàng/PO, nhận hàng, QC, điều chuyển, dự báo/đề xuất và phê duyệt tương ứng theo quyền/phạm vi. | FR-02–14, FR-25, D-43–D-44 |
| Admin Panel | Trang tổng quan chỉ đọc số liệu và sự kiện trong phạm vi được phép; mục riêng để Quản trị viên quản lý tài khoản/phân quyền. | FR-23–25, D-38, D-43–D-44 |
| Bán hàng | Nguồn chuẩn danh mục, giá bán, giao dịch, thanh toán và trả/hoàn tiền. | Mục 6, FR-07, FR-15–18, FR-21–22 |
| Kho | Nguồn chuẩn điểm tồn/số dư/sổ giao dịch, lô, PO/nhận/QC, điều chuyển, dự báo và đề xuất. | Mục 6, FR-02–14, mục 8–11, D-04, D-06–D-07 |
| Phân tích | Web nội bộ riêng cho dashboard và KPI. Đọc dữ liệu Bán hàng và Kho, quản lý Data Mart của Phân tích. | Mục 6, FR-11, FR-23, mục 13.3–13.5, D-07, D-16 |
| Phân quyền/kiểm toán | Áp dụng xuyên suốt; giới hạn truy cập và ghi thao tác quan trọng. | FR-24–25, mục 14, D-38, D-43 |

Khu Bán hàng hoàn tất giao dịch khi Kho xác nhận xuất đủ. Trả và hoàn tiền có hồ sơ riêng.

## 3. Ranh giới và trách nhiệm ba phân hệ

| Phân hệ | Sở hữu và chịu trách nhiệm ghi | Cung cấp cho phân hệ khác | Ranh giới cần giữ |
|---|---|---|---|
| **Bán hàng** | SKU/đơn vị cơ sở, giá bán, giao dịch, thanh toán, trả và hoàn tiền. | Gửi yêu cầu kiểm tra/xuất tồn và yêu cầu trả sang Kho. Cung cấp dòng bán hoàn tất. | Kiểm tra quyền tại cửa hàng. |
| **Kho** | Kho/cửa hàng/điểm tồn, lô, số dư, sổ, PO/QC, điều chuyển, kiểm tra hàng trả, dự báo và đề xuất. | Trả kết quả khả dụng/xuất/kiểm tra hàng trả, cung cấp dữ liệu Kho cho Phân tích. | Chỉ Kho ghi sổ tồn. |
| **Phân tích** | Data Mart, KPI/dashboard và nguồn gốc kết quả. | Chỉ số theo thời gian, SKU và điểm tồn. | Chỉ đọc nguồn nghiệp vụ. |

Căn cứ: mục 6, mục 13.1–13.5, FR-01, FR-04, FR-07–14, FR-18–24, D-07, D-12, D-14–D-17, D-42.

**Phân quyền và audit dùng chung:** giới hạn theo hồ sơ quyền/điểm phụ trách; tách quyền lập/duyệt PO, nhận hàng, xử lý sai lệch và QC; người tạo ngoại lệ không tự duyệt. Audit ghi tác nhân, thời điểm, hành động, đối tượng, trước/sau, lý do và người yêu cầu/người quyết định nếu có; chỉ bổ sung, không ghi bí mật xác thực. Ánh xạ hồ sơ quyền, thao tác duyệt và phạm vi đã chốt tại `03-access-control-and-qc-design.md`; xác thực và phân công tài khoản thực tế vẫn thuộc thiết kế/tích hợp. (FR-02, FR-12–14, FR-22, FR-24–25, mục 14, mục 18.2, D-18–D-20, D-38, D-40, D-43.)

## 4. Mô hình miền/dữ liệu khái niệm

Đây là thực thể và quan hệ logic, chưa phải lược đồ vật lý hay lựa chọn dùng chung cơ sở dữ liệu.

### 4.1. Mã dùng chung

| Mã/dữ liệu | Nguồn chuẩn và cách dùng | Tình trạng/căn cứ |
|---|---|---|
| SKU và đơn vị cơ sở | Bán hàng sở hữu; Kho/Phân tích tham chiếu cùng mã và mọi lượng được quy đổi về đơn vị cơ sở. | Đã chốt. FR-01, mục 6, D-07, D-17 |
| Mã điểm tồn | Kho sở hữu; Bán hàng tham chiếu điểm phục vụ, Phân tích dùng để ghép/lọc. | Chủ sở hữu đã chốt; ánh xạ điểm bán–kho cần hoàn thiện. Mục 6, mục 18.2, D-07 |
| Mã giao dịch/dòng bán | Bán hàng sở hữu. Dùng đối chiếu xuất tồn, dòng bán hoàn tất và hàng trả. | FR-07, FR-11, FR-22 |
| Mã sự kiện | Bên phát sinh cấp. Chống ghi lặp khi hoàn tất bán, xuất và nhận trả. | FR-07, FR-24 |
| Thời điểm/múi giờ/đơn vị đo | Dùng chung khi ghép sổ tồn, dữ liệu bán và dự báo theo ngày. | Thiết kế 17 |

### 4.2. Thực thể và quan hệ chính

| Nhóm / thực thể | Chủ sở hữu | Quan hệ và dữ liệu khái niệm | Căn cứ |
|---|---|---|---|
| Sản phẩm/SKU | Bán hàng | Danh mục, mã vạch, đơn vị cơ sở; được dòng đơn, lô, tồn và dự báo tham chiếu. Giá/khuyến mãi là dữ liệu bổ sung nếu đáng tin cậy. | FR-01, mục 6, mục 10.1, D-07, D-09, D-17 |
| Giao dịch bán và dòng bán | Bán hàng | Một cửa hàng, điểm tồn, nhân viên, SKU, lượng, giá, tổng tiền và thời điểm hoàn tất. | FR-07, FR-15–18, FR-21 |
| Ghi nhận thanh toán | Bán hàng | Tiền mặt đã nhận hoặc chuyển khoản đã kiểm tra, gắn giao dịch. | FR-17 |
| Hồ sơ hoàn tiền | Bán hàng | Liên kết hồ sơ trả, lưu trạng thái và đối soát thủ công. | FR-22 |
| Yêu cầu trả hàng | Bán hàng | Theo dõi yêu cầu; hàng chờ nhận không tăng tồn; tham chiếu kết quả thực nhận, nhập lại/cách ly do Kho trả về. | FR-04, mục 13.2, D-14–D-15 |
| Kho/cửa hàng/điểm tồn | Kho | Kho trung tâm hoặc cửa hàng, mã điểm và ánh xạ cửa hàng–điểm tồn. | Thiết kế 15 |
| Vị thế tồn, lô, sổ giao dịch | Kho | Vị thế thể hiện tồn thực tế/giữ/khả dụng/cách ly/đang về theo SKU, điểm, lô. Lô có mã/hạn; mọi nhập/xuất/kiểm kê/điều chỉnh/giữ/bàn giao/trả có giao dịch truy vết. FEFO khi xuất. | FR-03–05, mục 8.2, mục 11, FR-24, D-02, D-38 |
| Giữ chỗ và dòng giữ chỗ | Kho | Lượng tạm giữ trong nghiệp vụ có sử dụng, ví dụ điều chuyển. | FR-03, FR-06 |
| Nhà cung cấp/bảng giá/PO | Kho | Giá/hợp đồng duyệt theo phiên bản/hiệu lực; PO dùng giá hiệu lực, khóa SKU/số lượng/giá sau duyệt; tách PO khỏi đơn bán và đề xuất. | FR-10, FR-13, mục 8.1–8.2, D-18–D-19 |
| Đợt giao/phiếu nhận/dòng nhận | Kho | Gắn PO, nhận ở kho trung tâm, số lượng/SKU/lô/hạn và chứng từ; sai lệch vào ngoại lệ/cách ly. | FR-13–14, mục 8.1, D-04, D-18–D-20 |
| Checklist QC/ngoại lệ/giải phóng | Kho | Checklist theo lô: SKU, số lượng, bao bì/niêm phong, mã lô, hạn sử dụng, ảnh/quét khi áp dụng. Lô dưới ngưỡng cách ly; yêu cầu ngoại lệ có lý do và người duyệt khác người tạo. Tiêu chí chi tiết chưa khóa. | FR-14, mục 8.1, FR-24, D-20, D-38–D-39, mục 18.2 |
| Điều chuyển/dòng điều chuyển | Kho | Điểm nguồn/đích, SKU/lô/lượng, duyệt, xuất nguồn, đang vận chuyển, nhận đích/chênh lệch; đích tăng tồn khi xác nhận nhận. | FR-06, mục 9, D-04, D-06 |
| Kết quả nhận hàng trả | Kho | Lượng thực nhận, lượng nhập khả dụng và lượng cách ly; phản hồi Bán hàng theo yêu cầu trả. | FR-04, mục 8.2, mục 13.2, D-14–D-15 |
| Tham số bổ sung | Kho | Lead time, tồn an toàn, MOQ/bội số đóng gói nếu có; là đầu vào giải thích của đề xuất, không tự gán giá trị ở đây. | FR-09–10, mục 11, D-06 |
| Lần chạy/giá trị dự báo | Kho | SKU–cửa hàng–ngày, 30 ngày; thời điểm, cửa sổ dữ liệu, phiên bản mô hình, chất lượng, mức tin cậy nếu có ý nghĩa. Nhu cầu kho trung tâm suy từ cửa hàng. | FR-08, mục 10, D-05, D-37, D-42 |
| Đề xuất bổ sung | Kho | Đề xuất điều chuyển/mua bổ sung, đầu vào/căn cứ/trạng thái; cần người có quyền duyệt, không tự thành PO. | FR-09–10, mục 11, D-06, D-42 |
| Data Mart/KPI | Phân tích | Ghép dòng bán/trả, ảnh chụp tồn, giao dịch, QC, dự báo/đề xuất theo SKU/điểm/thời gian/đơn vị; KPI lọc được và nêu thiếu dữ liệu. | FR-11, FR-23, mục 13.3–13.5, D-16–D-17, D-36 |
| Bản ghi kiểm toán | Năng lực xuyên suốt | Tác nhân, thời điểm, hành động, đối tượng, trước/sau, lý do và người đề nghị/quyết định nếu có; chỉ bổ sung, quyền xem giới hạn. | FR-24, mục 14, D-38, D-40 |

## 5. Luồng liên phân hệ ở mức cao

### 5.1. Bán tại quầy

1. Nhân viên lập giỏ tại cửa hàng được cấp quyền. Bán hàng tra cứu tồn tại điểm ánh xạ.
2. Nhân viên ghi nhận tiền mặt hoặc chuyển khoản đã kiểm tra. POS gọi Kho kiểm tra lại và xuất đủ theo FEFO, rồi lưu hóa đơn sau khi Kho xác nhận.
3. Khi hoàn tất thành công, khách nhận hàng tại quầy. Kết quả gắn mã giao dịch và mã thao tác để chống ghi lặp.

### 5.2. Trả hàng tại cửa hàng

Bán hàng gửi hồ sơ trả tham chiếu dòng bán gốc. Kho ghi nhận thực nhận, kiểm tra rồi đưa lượng đủ điều kiện về tồn khả dụng, phần còn lại cách ly. Kết quả trả về Bán hàng.

### 5.3. Mua hàng, QC và điều chuyển
1. Kho tạo đề xuất điều chuyển/mua bổ sung từ dự báo, khả dụng/đang về, lead time, tồn an toàn và MOQ/quy cách nếu có; người có quyền duyệt. Không tự phát hành PO.
2. PO lấy giá từ bảng giá/hợp đồng hiệu lực đã duyệt; sau duyệt khóa SKU/số lượng/giá. Nhà cung cấp giao vào kho trung tâm và phiếu nhận đối chiếu PO/chứng từ.
3. Hàng nhận cách ly/chờ QC. Checklist hoàn tất theo lô; lô dưới ngưỡng tiếp tục cách ly cho tới khi ngoại lệ có lý do được người khác duyệt. Chỉ lượng đủ điều kiện được giải phóng.
4. Điều chuyển từ kho trung tâm dùng hàng đã QC giải phóng; xuất nguồn chuyển sang đang vận chuyển, đích tăng tồn khi xác nhận nhận. Phần thiếu toàn chuỗi tạo đề xuất mua riêng.

Căn cứ: FR-06, FR-09–14, mục 8.1, mục 9, mục 11, D-04, D-06, D-18–D-20, D-39.

### 5.4. Dự báo và Phân tích
- Kho khảo sát dữ liệu bán hàng công khai, kiểm tra điều khoản/trường/lịch sử và khả năng đánh giá 30 ngày; dữ liệu vận hành thiếu được mô phỏng, đánh dấu riêng. Lập baseline trước, sau đó mới chọn mô hình. (Mục 10.1–10.3, mục 12.1, D-37, mục 18.2.)
- Kho dự báo SKU–cửa hàng–ngày trong 30 ngày từ dòng bán tại quầy đã hoàn tất hoặc nguồn nghiên cứu có nhãn phù hợp. Hàng trả theo dõi riêng.
- Bán hàng cung cấp dòng bán hoàn tất và hàng trả. Kho cung cấp dữ liệu tồn, giao dịch, QC, dự báo và đề xuất. Phân tích tổng hợp chỉ số.

### 5.5. Huỷ và hoàn tiền
Nhân viên có quyền hủy nháp. Sau khi giao dịch đã hoàn tất, xử lý trả và hoàn tiền qua hồ sơ riêng. Hoàn tiền được ghi nhận thủ công.

## 6. Truy vết thiết kế về FR/D

| Thành phần thiết kế | Vị trí trong tài liệu | Truy vết |
|---|---|---|
| Ba khu nội bộ, bán tại quầy | Mục 1–2 | FR-25, D-01, D-24, D-43–D-44 |
| Ba phân hệ và sở hữu dữ liệu | Mục 2–4 | Mục 6, FR-01, FR-11, FR-23, D-07, D-16–D-17, D-42 |
| SKU/đơn vị/mã điểm tồn/sự kiện | Mục 4.1 | FR-01, mục 6, mục 13.5, D-07, D-17 |
| Phạm vi cửa hàng, hoàn tất và xuất toàn giỏ | Mục 4–5.1 | FR-07, FR-15–17, mục 8.2, 13.1 |
| Hàng trả và sổ tồn | Mục 3–5.2 | FR-04, FR-22, mục 13.2 |
| PO, QC, ngoại lệ, audit | Mục 3.1, 4.3, 5.3 | FR-13–14, FR-24, mục 8.1, mục 14, D-18–D-20, D-38–D-39 |
| Điều chuyển/bổ sung | Mục 4.3, 5.3 | FR-06, FR-09–10, mục 9, mục 11, D-04, D-06, D-42 |
| Dự báo/dữ liệu mô phỏng/baseline | Mục 2, 4.3–4.4, 5.4, 7 | FR-08, FR-23, mục 10, mục 12, mục 15.1, D-05, D-12–D-13, D-37, D-42 |
| Data Mart/KPI | Mục 2–4, 5.4 | FR-11, FR-23, mục 13.3–13.5, D-36 |
| Quyền, huỷ và hoàn tiền | Mục 2–3, 4.4, 5.5 | FR-22, FR-24–25, mục 14, D-03, D-38, D-40–D-41, D-43 |

## 7. Giả định, phụ thuộc và nội dung cần xác nhận

### 7.1. Quyết định đã chốt được kế thừa
- MVP là web nội bộ. Nhân viên ghi nhận tiền mặt hoặc chuyển khoản đã kiểm tra, khách nhận hàng tại quầy.
- Một giao dịch dùng một điểm tồn. Kho xuất toàn giỏ theo FEFO trong một giao dịch của Kho. POS lưu hóa đơn sau khi nhận xác nhận xuất.
- AI chỉ dự báo SKU–cửa hàng–ngày; bổ sung là quy tắc giải thích được, cần người duyệt. Dữ liệu bán công khai dùng huấn luyện/đánh giá, dữ liệu vận hành thiếu mô phỏng và gắn nhãn. (FR-08–10, mục 10–12, D-37, D-42.)
- Audit cho thao tác quan trọng, lượng liên phân hệ theo đơn vị cơ sở. Phân tích chỉ đọc.

### 7.2. Cần xác nhận hoặc hoàn thiện

- **Thanh toán và đối soát** Hoàn thiện trường chứng từ chuyển khoản. Cách xử lý lỗi sau xuất và trách nhiệm kiểm tra khoản đã nhận theo thiết kế 17.
- **Hàng trả:** chốt thẩm quyền, điều kiện chấp thuận và nội dung ghi chú hoàn tiền.
6. **Checklist QC:** giữ nguyên FR-14, mục 8.1, D-20; nhóm cần xác nhận trường bắt buộc, bằng chứng “khi áp dụng”, cách đánh giá tình trạng nhìn thấy được và áp ngưỡng hạn theo SKU/nhóm. **[CẦN XÁC NHẬN]** (FR-14, mục 8.1, D-20, D-39, mục 18.2.)
7. **Phân quyền:** hồ sơ quyền, phạm vi điểm và thẩm quyền duyệt đã được chốt tại `03-access-control-and-qc-design.md` và đồng bộ vào đặc tả 0.72. Phân công tài khoản nhân sự thực tế và cấu hình/xác thực còn thuộc thiết kế triển khai. (FR-02, FR-12–14, FR-24–25, mục 14, mục 18.2, D-18–D-20, D-38, D-40, D-43.)
- **Hợp đồng** Kiểm tra xuất toàn giỏ, cạnh tranh tồn, gửi lại và đối soát theo thiết kế 17.
- **Ánh xạ:** cấu hình cửa hàng với điểm tồn theo thiết kế 15.
12. **Bộ dữ liệu:** xác minh điều khoản, trường, lịch sử và khả năng đánh giá 30 ngày; chọn nguồn công khai khác nếu không phù hợp, giữ nguyên phương án kết hợp và nhãn dữ liệu mô phỏng. **[THIẾT KẾ CHI TIẾT]** (mục 10.1, mục 12.1, mục 15.1, D-37, mục 18.2.)
13. **Mô hình dự báo:** lập baseline sau khảo sát rồi mới chọn mô hình. **[THIẾT KẾ CHI TIẾT]** (mục 10.3, D-37, D-42, mục 18.2.)
14. **Ngưỡng/tham số vận hành:** chốt ngưỡng hạn dùng theo SKU/nhóm và các tiêu chí QC; cung cấp lead time/tồn an toàn/MOQ/quy cách khi có dữ liệu. Không gán giá trị trong thiết kế này. **[CẦN XÁC NHẬN]** (FR-14, mục 11, mục 18.2, D-06, D-20, D-39.)

### 7.3. Chi tiết cần tiếp tục thiết kế
- Hợp đồng trường bắt buộc/tùy chọn và cách liên kết đơn/dòng/điểm/lô/yêu cầu trả. **[THIẾT KẾ CHI TIẾT]**
- Kiểm thử hai lượt hoàn tất tranh cùng lượng tồn và trường hợp phản hồi bị mất. Tham chiếu thiết kế 17.
- Định nghĩa KPI/phạm vi thời gian/xử lý thiếu dữ liệu sau khi xác minh bộ dữ liệu; không đặt trước ngưỡng chính xác dự báo. **[THIẾT KẾ CHI TIẾT]** (FR-23, mục 12, mục 18.2.)
- Chính sách lưu lịch sử/audit, hiệu năng, sao lưu sau khi ước lượng quy mô. **[THIẾT KẾ CHI TIẾT]** (mục 14.)
- Chọn công nghệ, mô hình triển khai và cấu hình kỹ thuật sau khi chốt hợp đồng logic/nội dung còn mở. Tài liệu này không đưa ra lựa chọn công nghệ.

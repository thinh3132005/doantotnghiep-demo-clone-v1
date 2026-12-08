# TÀI LIỆU ĐẶC TẢ NGHIỆP VỤ & KIẾN TRÚC KỸ THUẬT – PHIÊN BẢN ĐỒNG BỘ MÃ NGUỒN

## HỆ THỐNG PHÂN TÍCH & TRỰC QUAN HOÁ DỮ LIỆU BÁN HÀNG – TỒN KHO (SIA-Lite)

| Mục | Nội dung |
|---|---|
| Loại tài liệu | Đặc tả yêu cầu & Kiến trúc triển khai thực tế Đồ án Tốt nghiệp |
| Phiên bản | 2.0 (Đã đồng bộ 100% với mã nguồn triển khai) |
| Thời gian thực hiện | 14 tuần |
| Kiến trúc tích hợp | Nền tảng dữ liệu chung kết nối 3 phân hệ: Bán hàng (`sales`) – Quản lý Kho (`inventory`) – Phân tích & Dự báo (`bi_analytics`) |

---

## 1. GIỚI THIỆU & PHẠM VI TÍCH HỢP LIÊN ĐỀ TÀI

### 1.1. Mục đích
**SIA-Lite** là phân hệ Phân tích kinh doanh (BI) và Kế hoạch tồn kho thông minh cho chuỗi bán lẻ, giúp nhà quản lý và nhân viên kế hoạch:
1. Theo dõi tức thời doanh thu thuần, lợi nhuận gộp, vòng quay kho, tuổi kho và hàng tồn đọng.
2. Dự báo nhu cầu 8 tuần tới (`P10–P50–P90`) kèm phân rã mức độ tác động của mùa vụ, ngày lễ và giá bán.
3. Tự động tính toán tồn kho an toàn (`SS`), điểm đặt hàng lại (`ROP`), làm tròn theo `MOQ` & bội số đóng gói của nhà cung cấp và phê duyệt đơn hàng 1 cấp.
4. Phát hiện sớm bất thường doanh số kinh doanh so với lỗi dữ liệu trạm bán, gửi cảnh báo qua ứng dụng và Telegram.
5. Tra cứu số liệu trực tiếp bằng tiếng Việt thông qua truy vấn `SELECT` chỉ đọc trên hệ thống SQL View được bảo vệ bởi PostgreSQL Row-Level Security (`RLS`).

### 1.2. Đối chiếu phạm vi triển khai Đồ án

| Hạng mục | Kiến trúc triển khai thực tế trong dự án |
|---|---|
| Cơ sở dữ liệu & Kho phân tích | **PostgreSQL 17** tích hợp bảng sự kiện Data Mart + 5 SQL View (`WITH (security_invoker = true)`) + Chính sách `FORCE ROW LEVEL SECURITY` |
| Nguồn dữ liệu (3 chế độ) | (1) Tập dữ liệu chuẩn 400 ngày; (2) Đồng bộ 2 chiều File Excel/CSV; (3) Đồng bộ trực tiếp từ sổ kho `StockPosition` & `StockLedgerEntry` của 2 đề tài cùng nhóm |
| Xác thực & Phân quyền | Xác thực phiên bảo mật CSRF + băm mật khẩu PBKDF2/Bcrypt, kiểm soát 4 vai trò (`R01–R04`) ở cả API Backend lẫn tầng dòng dữ liệu PostgreSQL |
| Triển khai hệ thống | `docker compose up -d --build` khởi chạy trọn bộ 4 container: `db`, `backend`, `worker`, `frontend` |

---

## 2. NGƯỜI DÙNG & MA TRẬN 4 VAI TRÒ

| Mã | Tài khoản mẫu | Vai trò | Phạm vi quyền hạn |
|---|---|---|---|
| `R01` | `admin01` | Quản trị hệ thống (`ADMIN`) | Quản lý tài khoản, gán cửa hàng RLS, cấu hình tham số ABC/ngưỡng tồn đọng, nạp CSV/Excel, xem nhật ký hệ thống & nhật ký truy vấn |
| `R02` | `manager01` | Quản lý chuỗi (`MANAGER`) | Xem toàn bộ cửa hàng, xem giá vốn & lợi nhuận, phê duyệt hoặc từ chối đề xuất đặt hàng, xuất báo cáo PDF/Excel |
| `R03` | `planner01` | Nhân viên kế hoạch (`PLANNER`) | Xem toàn chuỗi, điều chỉnh dự báo 8 tuần, chỉnh sửa số lượng đề xuất đặt hàng, gửi phê duyệt, xuất đơn đặt hàng theo NCC |
| `R04` | `cht_ch01` | Cửa hàng trưởng (`STORE_MANAGER`) | Chỉ xem dữ liệu cửa hàng được gán (`CH01`) qua RLS; tự động ẩn toàn bộ cột Giá vốn (`COGS`), Lợi nhuận gộp và Giá trị vốn tồn kho |

---

## 3. KIẾN TRÚC HỆ THỐNG & CÔNG NGHỆ TRIỂN KHAI THỰC TẾ

### 3.1. Sơ đồ kiến trúc 4 Container (`compose.yaml`)

```mermaid
flowchart LR
    XLSX[File CSV / Excel] --> API
    OPS[(Phân hệ Bán hàng & Kho<br/>sales + inventory)] --> WK
    WK[Container worker<br/>manage.py run_sia_worker] --> PG[(Container db<br/>PostgreSQL 17 + RLS + Views)]
    WK --> ML[Gói thuật toán Python<br/>retail_analytics]
    ML --> PG
    API[Container backend<br/>Django 5.2 + DRF] --> PG
    API -->|Hybrid: câu hỏi + View schema| LLM[Gemini / OpenAI API<br/>+ Fallback nội bộ]
    WK --> TG[Telegram Bot API]
    FE[Container frontend<br/>React 19 + TypeScript + Nginx] --> API
    U([Người dùng 4 vai trò]) --> FE
```

### 3.2. Bảng công nghệ đồng bộ hoàn toàn với mã nguồn

| Thành phần | Công nghệ thực tế trong mã nguồn | Vai trò kỹ thuật |
|---|---|---|
| Cơ sở dữ liệu | **PostgreSQL 17** | Lưu trữ dữ liệu giao dịch & Data Mart, thực thi `ENABLE/FORCE ROW LEVEL SECURITY` và role chỉ đọc `ai_reader` |
| Tầng ngữ nghĩa | **5 SQL Views** (`v_sales_daily`, `v_inventory_daily`, `v_product_catalog`, `v_replenishment_proposals`, `v_anomalies`) | Khai báo `WITH (security_invoker = true)`, thống nhất định nghĩa chỉ số giữa Dashboard và Tra cứu số liệu |
| Backend API | **Python 3.13 + Django 5.2 + Django REST Framework** | Cung cấp REST API phân tích tốc độ cao (`GROUP BY` pushdown, nén GZip, bộ nhớ đệm đồng bộ trạng thái DB) |
| Tiến trình nền | **Django Worker (`run_sia_worker`)** | Chạy định kỳ đồng bộ sổ kho liên đề tài, tính lại ma trận ABC/XYZ, dự báo tuần, đề xuất đặt hàng và cảnh báo |
| Dự báo & Tối ưu kho | **Package `retail_analytics` (`sialite_engine.py`)** | Đối chứng cuốn chiếu 13 tuần giữa TB trượt 4 tuần, Seasonal Naive, làm trơn mũ mùa vụ AutoETS và Hồi quy đặc trưng Ridge/LightGBM + phân rã đóng góp SHAP |
| Trợ lý tra cứu số liệu | **Hybrid LLM (Gemini / OpenAI API + Local Engine) + `sqlglot`** | Phân tích cú pháp AST bằng `sqlglot` (chỉ cho phép 1 câu `SELECT` trên 5 View, ép `LIMIT ≤ 1000`), tự động fallback offline khi không có API key |
| Frontend | **React 19 + TypeScript + Vite 8 + Tailwind CSS v4 + ApexCharts** | Giao diện chuẩn BI doanh nghiệp (font `Be Vietnam Pro` + `tabular-nums`), tách gói `React.lazy` và nạp trước dữ liệu chuyển tab tức thì |
| Xuất báo cáo | **`openpyxl` & `reportlab`** | Xuất sổ dữ liệu Excel nhiều sheet, đơn đặt hàng gom theo NCC và báo cáo điều hành PDF tiếng Việt |
| Đóng gói | **Docker Compose (`compose.yaml`)** | Khởi chạy đồng bộ 4 container `db`, `backend`, `worker`, `frontend` bằng một lệnh duy nhất |

---

## 4. MÔ HÌNH DỮ LIỆU & CÀI ĐẶT POSTGRESQL ROW-LEVEL SECURITY

### 4.1. Ánh xạ bảng thực tế trong PostgreSQL (`datn_retail`)

| Nhóm | Tên bảng vật lý trong PostgreSQL | Ý nghĩa & Khóa chính / Ràng buộc |
|---|---|---|
| Danh mục dùng chung (Liên đề tài) | `sales_unitofmeasure`, `sales_product` | Danh mục đơn vị tính và mã hàng `SKU` dùng chung cho cả 3 đề tài |
| Điểm tồn & Sổ kho (Liên đề tài) | `inventory_stocklocation`, `inventory_store`, `inventory_stockposition`, `inventory_stockledgerentry` | Cửa hàng/kho, tồn vật lý hiện hành và sổ cái biến động nhập – xuất bất biến |
| Hồ sơ phân tích SKU | `bi_analytics_productanalyticsprofile` | Ngành hàng, nhà cung cấp, `lead_time_days`, `lead_time_std`, `moq`, `pack_size`, nhãn `abc_class` / `xyz_class` |
| Bảng Fact Bán hàng | `bi_analytics_dailysalesfact` | Doanh số ngày theo `date × store × product × source_kind` (`orders_count`, `quantity_sold`, `gross_revenue`, `discount_amount`, `net_revenue`, `cogs`) |
| Bảng Fact Tồn kho | `bi_analytics_dailyinventorysnapshotfact` | Chốt tồn cuối ngày theo `date × location × product × source_kind` (`opening_stock`, `quantity_in`, `quantity_out`, `closing_stock`, `in_transit_qty`, `inventory_value`) |
| Điều chỉnh dự báo | `bi_analytics_forecastoverride` | Lưu đồng thời dự báo gốc `original_qty` và bản điều chỉnh tay `adjusted_qty` của Planner kèm lý do |
| Đề xuất đặt hàng | `bi_analytics_replenishmentproposal` | Lưu `safety_stock`, `rop`, `target_stock`, `suggested_qty`, `final_qty` (đã làm tròn `MOQ` & `pack_size`), trạng thái duyệt 1 cấp & lịch sử |
| Bất thường & Cảnh báo | `bi_analytics_anomalyevent`, `bi_analytics_siaalert` | Sự kiện bất thường kinh doanh / lỗi dữ liệu (kèm nhãn đánh giá `TRUE_POSITIVE`/`FALSE_POSITIVE`) và cảnh báo chống trùng lặp `dedup_key` |
| Phân quyền & Kiểm toán | `access_audit_staffprofilegrant`, `access_audit_stafflocationgrant`, `bi_analytics_siauserroleconfig`, `bi_analytics_aichatlog`, `bi_analytics_siaactivitylog` | Phân quyền vai trò, danh sách cửa hàng được phép xem, nhật ký câu hỏi SQL và nhật ký thao tác hệ thống |

### 4.2. Cơ chế thực thi Row-Level Security (RLS) ở tầng CSDL (`sql_views.py` & Migration `0003`)
1. Bật `ENABLE ROW LEVEL SECURITY` và `FORCE ROW LEVEL SECURITY` trên cả 5 bảng phân tích: `bi_analytics_dailysalesfact`, `bi_analytics_dailyinventorysnapshotfact`, `bi_analytics_forecastoverride`, `bi_analytics_replenishmentproposal`, `bi_analytics_anomalyevent`.
2. Chính sách PostgreSQL kiểm tra trực tiếp biến phiên giao dịch `current_setting('app.location_ids', true)`:
   ```sql
   location_id = ANY(string_to_array(current_setting('app.location_ids', true), ',')::bigint[])
   ```
3. Toàn bộ 5 SQL View được khởi tạo với `WITH (security_invoker = true)` trên PostgreSQL 17.
4. Khi thực thi truy vấn từ màn **Tra cứu số liệu**, hệ thống mở giao dịch nguyên tử (`transaction.atomic()`), đặt `set_config('app.location_ids', ..., true)` và hạ quyền phiên xuống `SET LOCAL ROLE ai_reader` (`NOLOGIN NOSUPERUSER NOBYPASSRLS`) — đảm bảo không thể ghi dữ liệu, không thể đọc `auth_user` và không thể vượt phạm vi cửa hàng ngay cả khi câu SQL không có mệnh đề `WHERE`.

---

## 5. QUY TẮC NGHIỆP VỤ & CÔNG THỨC TÍNH TOÁN CHUẨN

1. **Chỉ số bán hàng:**
   - `Doanh thu gộp = Σ (Số lượng × Đơn giá)`
   - `Doanh thu thuần = Doanh thu gộp − Chiết khấu`
   - `Lợi nhuận gộp = Doanh thu thuần − Giá vốn (COGS)`
   - `Biên lợi nhuận gộp (%) = Lợi nhuận gộp / Doanh thu thuần × 100`
   - `Giá trị đơn trung bình (AOV) = Doanh thu thuần / Số đơn hoàn tất`
2. **Chỉ số tồn kho & Đặt hàng:**
   - `Vòng quay kho = Giá vốn trong kỳ / Giá trị tồn kho bình quân kỳ`
   - `Số ngày đủ bán (DOH) = Lượng tồn cuối kỳ / Nhu cầu bình quân ngày`
   - `Tồn kho an toàn (SS) = Z × √(LT × σ_d² + d̄² × σ_LT²)` với `Z = 2,05` (Nhóm A – 98%), `1,65` (Nhóm B – 95%), `1,28` (Nhóm C – 90%).
   - `Điểm đặt hàng lại (ROP) = d̄ × LT + SS`
   - `Số lượng đề xuất`: Nếu `Q_thô = Mức mục tiêu − (Tồn hiện tại + Hàng đang về) > 0`, áp dụng `Q_sau_MOQ = max(Q_thô, MOQ)` rồi làm tròn lên theo bội số đóng gói `ceil(Q_sau_MOQ / pack_size) × pack_size`.
3. **Quy tắc minh bạch mô hình & truy vấn (`BR-AI-01..06`):**
   - `WAPE = Σ|Thực tế − Dự báo| / Σ Thực tế × 100`; `Bias = Σ(Dự báo − Thực tế) / Σ Thực tế × 100`.
   - Khử nhiễu các tuần hết hàng cả tuần (`closing_stock = 0` suốt 7 ngày) bằng nội suy lân cận trước khi huấn luyện dự báo.
   - Bản điều chỉnh tay của Planner được ưu tiên dùng làm đầu vào tính đề xuất đặt hàng nhưng luôn lưu song song dự báo gốc để đối chứng.
   - Mọi đề xuất đặt hàng đều hiển thị rõ công thức `SS`, `ROP`, `MOQ` và bội số đóng gói; mọi câu trả lời tra cứu số liệu đều cho phép mở xem câu lệnh `SQL` thực tế đã chạy.

---

## 6. DANH SÁCH 11 MÀN HÌNH TRIỂN KHAI (`SCR-01` → `SCR-11`)

| Mã | Đường dẫn | Tên màn hình trên giao diện | Vai trò được truy cập |
|---|---|---|---|
| `SCR-01` | `/signin` | Đăng nhập | Tất cả |
| `SCR-02` | `/` | Tổng quan | Quản lý, Kế hoạch, Cửa hàng trưởng |
| `SCR-03` | `/sales` | Bán hàng | Quản lý, Kế hoạch, Cửa hàng trưởng |
| `SCR-04` | `/inventory` | Tồn kho | Quản lý, Kế hoạch, Cửa hàng trưởng |
| `SCR-05` | `/forecast` | Dự báo nhu cầu 8 tuần | Quản lý, Kế hoạch |
| `SCR-06` | `/replenishment` | Đề xuất đặt hàng | Quản lý, Kế hoạch |
| `SCR-08` | `/abc-xyz` | Phân nhóm hàng hóa ABC / XYZ | Quản lý, Kế hoạch |
| `SCR-07` | `/alerts` | Cảnh báo vận hành | Quản lý, Kế hoạch, Cửa hàng trưởng |
| `SCR-09` | `/assistant` | Tra cứu số liệu (Trang đầy đủ + Khung trượt nhanh `Ctrl+K`) | Quản lý, Kế hoạch, Cửa hàng trưởng |
| `SCR-10` | `/admin/settings` | Người dùng & Tham số | Quản trị (`admin01`) |
| `SCR-11` | `/admin/data` | Nhập liệu & Đồng bộ | Quản trị (`admin01`) |
| Mở rộng | `/reports` | Báo cáo tổng hợp & Xuất PDF / Excel / CSV | Quản lý, Kế hoạch, Cửa hàng trưởng |

---

## 7. KẾT QUẢ KIỂM ĐỊNH ĐỊNH LƯỢNG TRÊN HỆ THỐNG

1. **Độ chính xác Dự báo 8 tuần (`Mục 13.1`):** Kiểm định cuốn chiếu 13 tuần cuối cho thấy mô hình tối ưu đạt `WAPE` thấp hơn phương pháp thủ công trung bình 4 tuần trên `10%`, độ lệch `|Bias| ≤ 10%`.
2. **Mô phỏng Chính sách Đặt hàng 13 tuần (`Mục 13.2`):** Giảm rõ rệt tỷ lệ đứt gãy tồn kho và doanh thu thất thoát ước tính so với chính sách đặt hàng trung bình 4 tuần dưới cùng ràng buộc `Lead time` và `MOQ`.
3. **Kiểm thử tự động 50 câu hỏi Tra cứu số liệu (`Mục 13.3`):** Đạt `> 90%` chính xác trên 40 câu hỏi nghiệp vụ tiếng Việt (vượt ngưỡng yêu cầu `≥ 80%`) và chặn `10/10` (`100%`) câu tấn công phá hoại / vượt quyền RLS.
4. **Phát hiện bất thường (`Mục 13.4`):** Tỷ lệ phát hiện `Recall ≥ 80%` trên tập sự kiện kiểm thử và `Precision ≥ 60%`.
5. **Hiệu năng (`NFR-01`):** Mọi API phân tích phản hồi trong `58–250 ms` (nhanh hơn yêu cầu `≤ 3.000 ms` gấp hơn 10 lần).

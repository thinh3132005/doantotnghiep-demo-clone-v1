# Kịch bản Bảo vệ Đồ án Tốt nghiệp & Kiến trúc Hệ thống Bán lẻ Hợp nhất

> **Bộ giải pháp gồm 3 phân hệ vận hành đồng bộ trên VPS Ubuntu 24.04 (`217.216.37.150`) có HTTPS (Let's Encrypt) và ứng dụng Android POS (`v1.0.006`).**

---

## 1. Sơ đồ Kiến trúc Triển khai & Đồng bộ 3 Phân hệ

```mermaid
flowchart LR
    subgraph Client["Người dùng & Thiết bị"]
        WebPOS["Trình duyệt POS<br/>https://pos.217-216-37-150.sslip.io"]
        ApkPOS["App Android POS v1.0.006<br/>(Capacitor APK)"]
        WebBI["Trình duyệt SIA-Lite BI<br/>https://bi.217-216-37-150.sslip.io"]
        WebKho["Trình duyệt Kho Trung Tâm<br/>https://kho.217-216-37-150.sslip.io"]
    end

    subgraph VPS["VPS Ubuntu 24.04 · 217.216.37.150"]
        Nginx["Nginx Reverse Proxy<br/>TLS/HTTPS (Let's Encrypt)<br/>Port 443 + Port 80/5173/8000"]

        subgraph Services["Dịch vụ Systemd (Auto-restart)"]
            POS["1. RetailPro POS<br/>FastAPI :8010<br/>retail_pos.db"]
            BI["2. SIA-Lite BI<br/>FastAPI :8001<br/>sialite.db"]
            KHO["3. Kho Trung Tâm v0.74<br/>Django + Gunicorn :8020<br/>warehouse.sqlite3"]
        end

        Sync["Đồng bộ 3 hệ thống<br/>retailpro-sync.timer (30s)"]
        Backup["Sao lưu tự động 02:30/ngày<br/>daily_backup.py (14 bản gần nhất)"]
    end

    WebPOS & ApkPOS --> Nginx
    WebBI --> Nginx
    WebKho --> Nginx

    Nginx --> POS
    Nginx --> BI
    Nginx --> KHO

    POS -- "Webhook sự kiện bán / trả hàng (real-time)" --> BI
    POS -- "Sync tồn kho & danh mục 1-1 (30s)" --> Sync
    Sync --> KHO
    KHO -- "Analytics Read-only API" --> BI
    POS & BI & KHO -. "SQLite Backup API" .-> Backup
```

---

## 2. Luồng Dữ liệu Khép kín giữa 3 Hệ thống (Sequence)

```mermaid
sequenceDiagram
    actor Cashier as Thu ngân / Chủ shop (POS)
    participant POS as RetailPro POS (Web/APK)
    participant KHO as Kho Trung Tâm (v0.74)
    participant BI as SIA-Lite BI & AI

    Cashier->>POS: 1. Tạo hóa đơn bán hàng (Tiền mặt / VietQR)
    POS->>POS: Trừ tồn kho cửa hàng, sinh event_id chống trùng
    POS-->>BI: 2. Đẩy sự kiện bán hàng real-time (Webhook)
    POS-->>KHO: 3. Đồng bộ tồn kho cửa hàng về điểm tồn POS-*-LOC (30s)
    BI->>BI: Cập nhật Doanh thu, Lợi nhuận, DOH, Cảnh báo ROP
    Cashier->>BI: 4. Hỏi Trợ lý AI: "Doanh thu hôm nay là bao nhiêu?"
    BI-->>Cashier: Sinh SQL chỉ đọc (sqlglot + RLS cửa hàng) → trả số liệu chuẩn
    Cashier->>KHO: 5. Lập PO → Nhận hàng → QC mở khóa lô → Điều chuyển về shop
```

---

## 3. Liên kết Truy cập Trình chiếu (HTTPS chuẩn ổ khóa xanh)

| Phân hệ | Đường dẫn HTTPS (Ưu tiên trình chiếu) | Đường dẫn IP dự phòng |
|---|---|---|
| **1. Bán hàng POS** | https://pos.217-216-37-150.sslip.io | http://217.216.37.150 |
| **2. SIA-Lite BI & AI** | https://bi.217-216-37-150.sslip.io | http://217.216.37.150:5173 |
| **3. Kho Trung Tâm (v0.74)** | https://kho.217-216-37-150.sslip.io | http://217.216.37.150:8000 |
| **Tải App Android POS** | https://pos.217-216-37-150.sslip.io/api/download-apk | `RetailPro-POS-v1.0.006.apk` |
| **Mã nguồn GitHub** | https://github.com/thinh3132005/doantotnghiep-demo-clone-v1 | Release `v1.0.006` |

---

## 4. Kịch bản Demo Live trước Hội đồng (6 – 7 phút)

> **Chuẩn bị trước giờ chiếu:** Mở sẵn 3 tab trình duyệt (POS, SIA-Lite BI, Kho Trung Tâm) ở 3 đường dẫn HTTPS và cài sẵn `RetailPro-POS-v1.0.006.apk` trên điện thoại (nếu trình chiếu song song).

### Phần A — Luồng 1: Bán hàng POS → Đồng bộ Kho & Phân tích BI (~2 phút)
1. **Đăng nhập POS (`https://pos.217-216-37-150.sslip.io`):** Dùng `nguyentruongthinh` / `123456`.
   - Giới thiệu nhanh Tổng quan (biểu đồ doanh thu 14 ngày, tỷ trọng danh mục đa màu) và thanh điều hướng 3 nhóm (`Bán hàng & Kinh doanh`, `Kho & Đối tác`, `Báo cáo & Nhân sự`).
2. **Bán 1 hóa đơn tại quầy POS (`/pos`):**
   - Chọn khách hàng `Trần Minh Cường`, thêm 2 sản phẩm (`Sữa chua uống Probi 130ml`, `Xúc xích Mạnh Cường`), chọn thanh toán Tiền mặt / Chuyển khoản → Hoàn tất & xem mẫu hóa đơn in.
3. **Kiểm chứng đồng bộ sang SIA-Lite BI (`https://bi.217-216-37-150.sslip.io`):**
   - Đăng nhập bằng `nthihprod@gmail.com` / `123456` (cổng Quản lý cửa hàng).
   - Chỉ ra **chỉ hiển thị đúng cửa hàng `POS_NGUYENTRUO` (cách ly RLS 1–1)**, doanh thu & tồn kho vừa cập nhật.
   - Mở mục **Tra cứu số liệu (`/assistant`)** → gõ *"Doanh thu thuần hôm nay là bao nhiêu?"* → AI trả lời kèm giải thích dữ liệu.
4. **Kiểm chứng đồng bộ sang Kho Trung Tâm (`https://kho.217-216-37-150.sslip.io`):**
   - Đăng nhập `admin` / `admin123` → mở **Kho — Vận hành → Xem tồn kho** → chọn điểm tồn `POS-NGUYENTRUO-LOC` → chỉ ra số tồn đã đồng bộ từ POS.

### Phần B — Luồng 2: Vận hành Chuỗi cung ứng Kho Trung Tâm v0.74 (~2 phút)
1. Trên **Kho Trung Tâm (`admin` / `admin123`)**:
   - Mở **Danh mục Kho** (đủ 5 danh mục chuẩn v0.74: `Kho & điểm tồn`, `Cửa hàng`, `Nhà cung cấp`, `Sản phẩm (SKU)`, `Đơn vị tính`).
   - Mở **Đơn mua hàng & Bảng giá** → chỉ ra quy trình Bảng giá NCC duyệt theo phiên bản & PO gắn snapshot giá.
   - Mở **Kiểm tra chất lượng (QC)** → giới thiệu 3 tab (`Tổng quan lô hàng`, `Hồ sơ & phê duyệt`, `Cấu hình QC`) — hàng nhập mới phải qua QC mở khóa mới chuyển từ `Cách ly` sang `Khả dụng`.
   - Mở **Điều chuyển**, **Cảnh báo hạn dùng** và **Dự báo nhu cầu / Gợi ý nhập & Bổ sung**.

### Phần C — Luồng 3: Phân quyền RBAC & Quản trị Hệ thống (~2 phút)
1. **Trên POS (`nguyentruongthinh` vs `chucmungthanglon`):**
   - Đăng nhập Thu ngân `chucmungthanglon` / `123456` → chỉ thấy 3 mục được cấp (`Bán hàng POS`, `Hóa đơn & Trả hàng`, `Khách hàng`), không xem được Giá vốn, Báo cáo lợi nhuận hay Nhân viên.
2. **Trên SIA-Lite BI (4 vai trò RBAC chuẩn):**
   - **Cửa hàng trưởng (`cht.ch01.sialite@gmail.com` / `Store@2026`):** Chỉ thấy cửa hàng `CH01` và **tự động ẩn toàn bộ cột Giá vốn & Lợi nhuận gộp**.
   - **Nhân viên kế hoạch (`planner.sialite@gmail.com` / `Planner@2026`):** Xem `CH01`–`CH05`, được phép chỉnh sửa & gửi duyệt đề xuất đặt hàng (`/replenishment`), nhưng không được tự phê duyệt.
   - **Quản trị viên (`alohapoker1992@gmail.com` / `admin123`):** Mở **Người dùng & Tham số (`/admin/settings`)** → trình bày 3 tab: phân quyền RLS từng cửa hàng, cấu hình ngưỡng SS/ROP/ABC-XYZ + SMTP OTP (bảo mật mật khẩu ứng dụng), và **Kiểm toán SQL của Trợ lý AI (`Xem SQL`)**.

---

## 5. Bộ Câu hỏi Phản biện Thường gặp & Gợi ý Trả lời

1. **Tại sao tách thành 3 hệ thống thay vì viết gộp chung 1 ứng dụng?**
   - *Trả lời:* Tách ranh giới rõ giữa **Tác nghiệp quầy bán lẻ (POS — tốc độ cao, chạy cả web & Android APK)**, **Quản trị Kho Trung Tâm (vận hành lô, QC, điều chuyển, kiểm kê theo chuẩn v0.74)** và **Phân tích dữ liệu (SIA-Lite BI — chỉ đọc, không ghi ngược làm sai lệch sổ tồn)**. Ba phân hệ kết nối qua REST API & Webhook chống trùng (`event_id`).
2. **Trợ lý AI có rủi ro tự sinh câu lệnh SQL xóa/sửa dữ liệu hoặc lộ dữ liệu cửa hàng khác không?**
   - *Trả lời:* Không. Mọi câu lệnh SQL sinh ra đều bị kiểm duyệt cú pháp AST bằng `sqlglot` (chỉ cho phép `SELECT` trên 5 SQL Views chỉ đọc), tự động tiêm bộ lọc `store_code IN (...)` theo đúng quyền RLS của người đăng nhập, và lưu toàn bộ câu hỏi + SQL vào bảng kiểm toán tại `/admin/settings` để Admin giám sát.
3. **Dữ liệu có đảm bảo an toàn khi triển khai thực tế không?**
   - *Trả lời:* Toàn bộ 3 phân hệ chạy qua HTTPS (Let's Encrypt tự động gia hạn), mật khẩu băm PBKDF2-SHA256, xác thực OTP 6 số qua SMTP Gmail khi đăng ký/đổi email/quên mật khẩu, tự động khởi động lại qua systemd và có cron sao lưu toàn bộ 3 CSDL SQLite hàng ngày lúc 02:30 (lưu 14 bản gần nhất).

# Hướng dẫn Deploy miễn phí 24/7 (Render.com + Neon PostgreSQL) & Build APK vĩnh viễn

Sau khi hoàn tất 3 bước bên dưới (khoảng 3–5 phút, **0đ chi phí**), cả **Web POS** lẫn **App Android APK** sẽ chạy **24/7 trên mọi mạng 4G/5G/Wi-Fi kể cả khi tắt máy tính hoàn toàn**, với toàn bộ tài khoản (`nguyentruongthinh`, `chucmungthanglon`, ...) và sản phẩm/hóa đơn được tự động nạp sẵn vào PostgreSQL!

---

## Bước 1 — Tạo Database PostgreSQL miễn phí trên Neon.tech (1 phút)

1. Mở https://neon.tech → chọn **Sign in with GitHub**.
2. Bấm **Create Project**:
   - **Project name:** `retailpro-pos`
   - **Region:** chọn `Asia Pacific (Singapore)` (nhanh nhất cho Việt Nam).
   - Bấm **Create Project**.
3. Ở màn hình **Connection Details**, bấm **Copy** chuỗi **Connection string** (dạng `postgresql://neondb_owner:...@ep-xxx.ap-southeast-1.aws.neon.tech/neondb?sslmode=require`).

---

## Bước 2 — Deploy Web + Backend 1-Click lên Render.com (2 phút)

1. Mở https://dashboard.render.com → chọn **Sign in with GitHub**.
2. Bấm **New +** → chọn **Blueprint**.
3. Chọn repository **`thinh3132005/doantotnghiep-demo-clone-v1`** → bấm **Connect**.
4. Render sẽ tự đọc file `render.yaml` ở thư mục gốc và hiện ô nhập biến môi trường `DATABASE_URL`:
   - Dán chuỗi **Connection string Neon** vừa copy ở Bước 1 vào ô **`DATABASE_URL`**.
5. Bấm **Apply** (chờ ~3–4 phút cho lần build Docker đầu tiên).
6. Khi trạng thái chuyển sang **Live**, bạn sẽ nhận được 1 đường link HTTPS cố định vĩnh viễn dạng:
   ```
   https://retailpro-pos-web-xxxx.onrender.com
   ```
   - Mở link đó trên trình duyệt: vào thẳng Web POS với đầy đủ tài khoản `nguyentruongthinh`, `chucmungthanglon` và dữ liệu sản phẩm/hóa đơn (được `bootstrap_pg.py` tự động chuyển từ `retail_pos.db` sang Neon ở lần chạy đầu tiên!).

---

## Bước 3 — Build bản APK trỏ vĩnh viễn vào link Render

Sau khi có link `https://retailpro-pos-web-xxxx.onrender.com`, gửi lại link đó (hoặc chạy 1 lệnh trên máy tính):

```powershell
cd retail-pos-web
$env:VITE_DEFAULT_SERVER_URL = "https://retailpro-pos-web-xxxx.onrender.com"
.\build-apk.ps1
```

File `RetailPro-POS.apk` mới build ra sẽ kết nối **vĩnh viễn** vào server Cloud HTTPS đó — dùng 4G/Wi-Fi ở bất kỳ đâu, kể cả khi máy tính đã tắt nguồn!

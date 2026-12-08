# SIA-Lite Standalone Backend (FastAPI)

Backend **100% độc lập** dành riêng cho đề tài **Hệ thống Phân tích & Trực quan hóa Dữ liệu Bán hàng – Tồn kho (SIA-Lite)**, tách biệt hoàn toàn khỏi mã nguồn của các bạn cùng nhóm để bạn chủ động phát triển, chạy thử và bảo vệ đồ án ngay lập tức, đồng thời tích hợp sẵn cổng nối liên đề tài khi ghép nhóm sau này.

---

## 1. Chạy ngay trên máy (Không cần bật Docker)

```powershell
cd c:\datn\datn-retail-management-system\sialite-backend
.\run_server.ps1
```

- **API Server:** `http://127.0.0.1:8000` (tự động kết nối thẳng với Frontend React tại `http://localhost:5173`)
- **Swagger UI (Tài liệu API trực quan):** `http://127.0.0.1:8000/docs`
- **Tự động khởi tạo lần đầu:** Tự tạo CSDL SQLite cục bộ (`sialite.db`), tạo 5 SQL Views, nạp bộ dữ liệu chuẩn 400 ngày (5 cửa hàng × 20 SKU) và 4 tài khoản phân quyền:
  - Quản trị (`ADMIN`): `admin01` / `SIALite@2026`
  - Quản lý chuỗi (`MANAGER`): `manager01` / `SIALite@2026`
  - Nhân viên kế hoạch (`PLANNER`): `planner01` / `SIALite@2026`
  - Cửa hàng trưởng CH01 (`STORE_MANAGER` – kiểm soát RLS & ẩn giá vốn): `cht_ch01` / `SIALite@2026`

---

## 2. Chuyển sang PostgreSQL 17 (Có Row-Level Security gốc)

Khi cần chạy trên PostgreSQL 17 (hoặc đóng gói 4 container `db`, `backend`, `worker`, `frontend`):
- **Cách 1:** Đổi dòng `DATABASE_URL` trong `.env` sang `postgresql+psycopg://...`
- **Cách 2:** Chạy một lệnh Docker Compose duy nhất:
  ```powershell
  docker compose up -d --build
  ```

---

## 3. Cách kết nối với đề tài của bạn cùng nhóm sau này (`app/integrations/teammate_connector.py`)

Khi nhóm của bạn ghép đề tài **Bán hàng (POS)** và **Quản lý Kho**, bạn **không cần sửa lại bất kỳ màn hình hay thuật toán nào**, chỉ chọn 1 trong 3 cách trong file `.env`:

1. **Cách A — Kéo dữ liệu qua REST API của bạn cùng nhóm:**
   Điền `TEAMMATE_SALES_API_URL` và `TEAMMATE_INVENTORY_API_URL` vào `.env`, sau đó bấm nút **"Đồng bộ Sổ tồn Kho"** trên màn `Nhập liệu & Đồng bộ` (`/admin/data`) hoặc để `worker` tự kéo định kỳ.
2. **Cách B — Bạn cùng nhóm bắn Webhook thời gian thực sang Backend của bạn:**
   Đề tài của bạn cùng nhóm gọi `POST http://127.0.0.1:8000/api/integrations/webhook/` kèm header `X-SIA-Webhook-Secret: sialite-shared-webhook-2026` và JSON đơn bán / tồn kho:
   ```json
   {
     "sales": [
       {"date": "2026-12-06", "store_code": "CH01", "sku": "SP001", "quantity_sold": 12, "net_revenue": 432000}
     ],
     "inventory": [
       {"date": "2026-12-06", "location_code": "CH01", "sku": "SP001", "closing_stock": 154, "unit_cost": 25500}
     ]
   }
   ```
3. **Cách C — Đọc trực tiếp từ Database PostgreSQL chung của nhóm:**
   Điền `TEAMMATE_DATABASE_URL=postgresql+psycopg://...` vào `.env`.

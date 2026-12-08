# Hướng dẫn Triển khai RetailPro All-in-One lên VPS bằng Docker

Hệ thống đã được đóng gói thành 3 container trong `compose.yaml`:
- `retailpro-db`: **PostgreSQL 17 Alpine** (lưu dữ liệu bền vững trong volume `retailpro_pgdata`)
- `retailpro-backend`: **FastAPI + SQLAlchemy + Psycopg 3** (tự khởi tạo bảng & dữ liệu mẫu lần đầu)
- `retailpro-frontend`: **Nginx + React Production Build** (tự reverse-proxy `/api/` sang `backend:8000`)

---

## Bước 1: Cài Docker trên VPS (Ubuntu 22.04 / 24.04)
```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER
newgrp docker
docker compose version
```

## Bước 2: Đẩy mã nguồn `retail-web-app` lên VPS
Bạn có thể dùng `git clone` hoặc `scp`:
```bash
scp -r retail-web-app root@<IP_VPS>:/opt/retail-web-app
```

## Bước 3: Cấu hình biến môi trường `.env`
```bash
cd /opt/retail-web-app
cp .env.example .env
nano .env
```
Đổi các giá trị quan trọng:
- `WEB_PORT=80` (nếu muốn truy cập thẳng `http://<IP_VPS>`)
- `POSTGRES_PASSWORD=<mật khẩu mạnh>`
- `JWT_SECRET=<chuỗi bí mật dài ngẫu nhiên>`
- `CORS_ORIGINS=http://<IP_VPS>,https://<domain-cua-ban>`

## Bước 4: Build & Khởi chạy toàn hệ thống
```bash
docker compose up -d --build
```
Kiểm tra trạng thái 3 container:
```bash
docker compose ps
docker compose logs -f backend
```
Truy cập ngay tại `http://<IP_VPS>` (hoặc `http://localhost:8080` khi test trên máy cá nhân).

## Bước 5 (Tùy chọn): Gắn tên miền & HTTPS miễn phí
Nếu bạn có tên miền (ví dụ `pos.tenmien.vn`), chỉ cần trỏ bản ghi DNS `A` về `<IP_VPS>`, để `WEB_PORT=8080` trong `.env` và dùng **Caddy** hoặc **Nginx + Certbot** reverse-proxy `https://pos.tenmien.vn` → `http://127.0.0.1:8080`.

## Lệnh quản trị hay dùng trên VPS
```bash
# Xem log
docker compose logs -f

# Cập nhật code mới & build lại
docker compose up -d --build

# Sao lưu CSDL PostgreSQL
docker exec retailpro-db pg_dump -U retailpro retailpro_db > backup_$(date +%Y%m%d).sql

# Dừng hệ thống (vẫn giữ nguyên dữ liệu PostgreSQL)
docker compose down
```

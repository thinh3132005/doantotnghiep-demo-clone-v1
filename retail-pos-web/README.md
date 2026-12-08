# RetailPro — Hệ thống Web Quản lý Bán hàng & Kho

Hệ thống Web quản lý bán lẻ toàn diện (Frontend + Backend + Database) được thiết kế độc lập cho Đồ án Tốt nghiệp.

## 1. Công nghệ sử dụng
- **Frontend:** React 19 + TypeScript + Vite + Tailwind CSS v4 + Recharts + Lucide Icons
- **Backend:** Python FastAPI + SQLAlchemy 2.0 + Pydantic v2 + JWT Auth (HS256) + PBKDF2-SHA256 + `openpyxl`
- **Database:** SQLite mặc định (`retail_pos.db`, tự động khởi tạo bảng & dữ liệu mẫu khi chạy lần đầu). Dễ dàng chuyển sang **PostgreSQL** chỉ bằng cách đổi biến `DATABASE_URL` trong `.env`.

## 2. 7 Phân hệ nghiệp vụ chính
1. **Tổng quan (Dashboard):** KPI doanh thu/lợi nhuận ngày & tháng, biểu đồ doanh thu – lợi nhuận 14 ngày, tỷ trọng danh mục, hóa đơn gần đây và cảnh báo hàng sắp hết.
2. **Bán hàng (POS):** Giao diện toàn màn hình tốc độ cao, hỗ trợ nhiều tab đơn hàng song song, tìm/quét mã vạch, chiết khấu, 4 phương thức thanh toán (Tiền mặt, Chuyển khoản/QR, Thẻ, Ghi công nợ), tự tính tiền thừa và in hóa đơn chuẩn K80.
3. **Hàng hóa:** CRUD sản phẩm & danh mục, mã SKU, mã vạch, giá vốn, giá bán, định mức tồn tối thiểu, lọc sắp hết hàng.
4. **Kho hàng:** Nhập kho từ NCC (cộng tồn, cập nhật giá vốn bình quân gia quyền, ghi công nợ NCC), Kiểm kho cân bằng tồn và **Thẻ kho (Stock Ledger)** truy vết mọi biến động.
5. **Hóa đơn & Trả hàng:** Tra cứu, lọc, in lại hóa đơn, hủy hóa đơn (tự hoàn tồn) và tạo phiếu trả hàng hoàn tiền.
6. **Khách hàng & Nhà cung cấp:** Quản lý thông tin, tích điểm thành viên, theo dõi và thu/trả công nợ.
7. **Nhân viên & Phân quyền + Báo cáo:** Phân quyền 4 vai trò (`ADMIN`, `MANAGER`, `CASHIER`, `WAREHOUSE`), báo cáo kinh doanh theo khoảng ngày và **Xuất báo cáo Excel (`.xlsx`)** nhiều sheet.

## 3. Tài khoản dùng thử (có sẵn sau khi chạy)
| Vai trò | Tên đăng nhập | Mật khẩu |
|---|---|---|
| Quản trị viên (`ADMIN`) | `admin` | `admin123` |
| Quản lý (`MANAGER`) | `manager` | `manager123` |
| Thu ngân (`CASHIER`) | `cashier` | `cashier123` |
| Thủ kho (`WAREHOUSE`) | `warehouse` | `warehouse123` |

## 4. Cách chạy hệ thống

### Cách 1: Chạy nhanh 1 lệnh trên Windows PowerShell
```powershell
cd retail-web-app
.\start.ps1
```

### Cách 2: Chạy thủ công từng terminal
**Terminal 1 — Backend (http://127.0.0.1:8000, Swagger docs: http://127.0.0.1:8000/docs):**
```powershell
cd retail-web-app\backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

**Terminal 2 — Frontend (http://localhost:5173):**
```powershell
cd retail-web-app\frontend
npm run dev
```

## 5. Chạy kiểm thử tự động Backend
```powershell
cd retail-web-app\backend
.\.venv\Scripts\python.exe -m pytest -v
```

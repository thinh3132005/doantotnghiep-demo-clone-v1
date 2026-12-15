# Hệ Thống Quản Lý Bán Lẻ Đa Nền Tảng Ứng Dụng Trí Tuệ Nhân Tạo (`doantotnghiep-demo-clone-v1`)

**MartVi Insight** · [Tải bộ cài Windows cho VPS Ubuntu](https://github.com/thinh3132005/doantotnghiep-demo-clone-v1/releases/download/martvi-setup-v1.0.0/MartVi-Setup.exe) · [Hướng dẫn dùng qua SSH riêng](installer/README.md)

Monorepo tổng hợp 3 hệ thống web đồng bộ dữ liệu thời gian thực (bán hàng tại quầy POS + ứng dụng Android APK, quản lý kho trung tâm, và phân tích kinh doanh thông minh SIA-Lite BI) phục vụ đồ án tốt nghiệp.

## Kiến trúc tổng thể (3 Hệ thống đồng bộ)

| Thư mục | Hệ thống | Frontend | Backend | Vai trò chính |
| :--- | :--- | :--- | :--- | :--- |
| `retail-pos-web/` | **RetailPro Counter POS & Android APK** | React + Vite + TypeScript + Capacitor (`:5174`) | FastAPI + SQLAlchemy + scikit-learn (`:8010`) | Bán hàng POS đa tab, quét mã vạch (APK), quản lý sản phẩm, nhân viên theo cửa hàng, hóa đơn, công nợ, báo cáo & AI bán hàng |
| `warehouse-web/` | **Kho Trung Tâm & Điều Phối** | React + Vite + TypeScript (`:8000`) | Django + DRF (`:8020`) | Quản lý danh mục kho, nhập/xuất/tồn kho trung tâm, lịch sử phiếu kho & đồng bộ tồn |
| `sialite-bi-web/` | **SIA-Lite Business Intelligence (BI)** | React + Vite + TypeScript + ApexCharts (`:5173`) | FastAPI + SQLAlchemy (`:8001`) | Phân tích doanh thu, lợi nhuận, dự báo nhu cầu, cảnh báo tồn kho & đồng bộ tự động từ POS và Kho |

## Các tính năng AI / Machine Learning tích hợp

1. **Gợi ý bán kèm thông minh (Cross-Sell Recommendations)** — `retail-pos-web/backend/app/services/ai_sales_service.py`
   - Kết hợp **Market Basket Association Rules** (`Support`, `Confidence`, `Lift`) và **TF-IDF + Cosine Similarity** (`scikit-learn`) gợi ý sản phẩm mua kèm trực tiếp trên màn hình POS.
2. **Phân khúc & phân hạng khách hàng tự động (RFM + K-Means)** — `retail-pos-web`
   - Tính chỉ số **Recency – Frequency – Monetary (RFM)**, chuẩn hóa bằng `StandardScaler` và phân cụm bằng **`KMeans`** (`scikit-learn`) để phân loại *Khách VIP, Trung thành, Tiềm năng, Cần chăm sóc, Khách mới* kèm gợi ý ưu đãi tại quầy.
3. **Phát hiện hóa đơn bất thường / Chống thất thoát (Loss Prevention)** — `retail-pos-web`
   - Dùng **`IsolationForest`** (`scikit-learn`) kết hợp phân tích **Z-score** phát hiện hóa đơn có chiết khấu cao bất thường, tổng tiền dị biệt hoặc dấu hiệu rủi ro trên trang Hóa đơn.
4. **Phân tích & Dự báo kinh doanh thông minh** — `sialite-bi-web`
   - Tổng hợp dữ liệu bán hàng & tồn kho đa nguồn, phân tích xu hướng, cảnh báo thiếu hàng và trợ lý hỏi đáp dữ liệu kinh doanh.

## Hướng dẫn cài đặt & chạy nhanh

> **Lưu ý dữ liệu:** Repository đã đính kèm sẵn 3 cơ sở dữ liệu SQLite đồng bộ (`retail-pos-web/backend/retail_pos.db`, `sialite-bi-web/backend/sialite.db`, `warehouse-web/.local_github_db.sqlite3`) để có thể chạy và đăng nhập trực tiếp bằng tài khoản demo/chủ cửa hàng ngay sau khi `git clone` hoặc `git pull`. Toàn bộ file `.env`, `node_modules/`, `.venv/` và file build đã được loại trừ — bạn có thể sao chép `.env.example` thành `.env` nếu muốn cấu hình thêm SMTP hoặc Gemini API Key.

### 1. RetailPro POS (`retail-pos-web`)
```bash
# Backend (port 8010)
cd retail-pos-web/backend
python -m venv .venv
.venv/Scripts/activate   # Windows
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --host 0.0.0.0 --port 8010

# Frontend (port 5174)
cd retail-pos-web/frontend
npm install
npm run dev -- --port 5174
```

### 2. Kho Trung Tâm (`warehouse-web`)
```bash
# Backend Django (port 8020)
cd warehouse-web/backend
python -m venv .venv
.venv/Scripts/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 127.0.0.1:8020

# Frontend (port 8000)
cd warehouse-web/frontend
npm install
npm run dev -- --port 8000
```

### 3. SIA-Lite BI (`sialite-bi-web`)
```bash
# Backend FastAPI (port 8001)
cd sialite-bi-web/backend
python -m venv .venv
.venv/Scripts/activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --host 127.0.0.1 --port 8001

# Frontend (port 5173)
cd sialite-bi-web
npm install
npm run dev -- --port 5173
```

## Tài liệu bổ sung
- Đặc tả nghiệp vụ: [`docs/BA_Do_an_SIA_Lite_Hoan_Chinh.md`](docs/BA_Do_an_SIA_Lite_Hoan_Chinh.md)
- Hướng dẫn triển khai VPS POS: [`retail-pos-web/DEPLOY_VPS.md`](retail-pos-web/DEPLOY_VPS.md)

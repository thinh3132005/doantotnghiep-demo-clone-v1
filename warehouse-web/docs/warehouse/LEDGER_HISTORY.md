# Tra cứu lịch sử giao dịch kho

## Phạm vi PR

Màn `/warehouse/history` đọc các bản ghi `StockLedgerEntry` đã có tại điểm tồn được cấp quyền. PR này không tạo sổ giao dịch mới, không thay đổi số dư và không mở nghiệp vụ ghi tồn. Nguồn yêu cầu: `docs/specs/00-unified-specification.md` v0.73, `docs/design/05-implementation-backlog.md` và `docs/design/18-inventory-stock-ledger-foundation.md`.

API `GET /api/inventory/ledger/?location=<mã điểm>` yêu cầu phiên nhân viên, hồ sơ có action `inventory.view_stock` và grant đúng điểm tồn. Có thể lọc theo SKU, mã lô nội bộ, loại biến động số dư, ngày UTC; sắp xếp tăng hoặc giảm theo thời gian và phân trang 20 dòng. `movement` chỉ phân loại delta của tồn thực tế, lượng giữ và lượng cách ly; model hiện chưa có loại chứng từ nghiệp vụ chuẩn.

Giao diện hiển thị bộ lọc, thời gian, điểm tồn, SKU/lô, các delta, tham chiếu, lý do và tác nhân; có trạng thái tải, lỗi, không có dữ liệu và điều hướng trang. Menu chỉ hỗ trợ truy cập; backend luôn kiểm tra lại quyền theo điểm.

Kiểm thử API trong `backend/inventory/test_ledger_history.py` gồm quyền, điểm tồn khác, bộ lọc, phân trang, thứ tự, dữ liệu rỗng, tham số sai và xác nhận truy vấn không ghi sổ/số dư. Các quy trình nhập, xuất, kiểm kê và điều chỉnh sẽ được triển khai trong các đầu việc riêng.

## Kiểm tra độc lập trên nhánh PR 1

- Bộ backend theo GitHub Actions (`sales inventory access_audit integrations`): 91 test qua trên database test cô lập.
- Django `check` và `makemigrations --check --dry-run`: qua, không phát sinh migration.
- Frontend `npm ci --offline`, lint và build: qua.
- Analytics cài gói từ `./analytics` và import `retail_analytics`: qua.
- `git diff --check`: qua.

Các kết quả trên chỉ áp dụng cho mã của PR lịch sử giao dịch kho; những chức năng mua hàng đang được giữ trong nhánh sao lưu cục bộ và không nằm trong PR này.

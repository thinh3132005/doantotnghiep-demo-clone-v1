# Thiết kế kiểm kê và điều chỉnh tồn

**Cập nhật:** 2026-11-30. Triển khai cục bộ tại worktree `stocktake`, nhánh `feat/inventory-stocktake-foundation`, từ main `6b8c949` sau PR #37. Người phụ trách đã yêu cầu đưa vào review ngày 30/11; bằng chứng commit/PR được ghi tại TASK_PROGRESS.md sau khi phát hành. Không sửa đặc tả chung.

## Nguồn và quyết định

Đặc tả v0.73 FR-01–04, FR-12, FR-24–25 quy định kiểm kê/điều chỉnh theo điểm–lô, đơn vị chung, quyền theo phạm vi và giao dịch có tác nhân/thời điểm/lý do/tham chiếu. Thiết kế 03, 13, 17 và 18 cung cấp nền quyền, lượng, giao dịch đồng thời và hợp đồng với Bán hàng.

Người phụ trách xác nhận riêng ngày 28/11:

1. Không đóng băng hoạt động Bán hàng trong suốt đợt đếm. Chụp số dư; có giao dịch tồn mới tại lô trước duyệt thì chặn, đối chiếu và đếm lại lô liên quan. Không lấy số đếm cũ ghi đè số dư mới.
2. Nhân viên lập/đếm/gửi; quản lý có quyền tại điểm khác người lập hoặc bất kỳ người đếm nào mới được duyệt/từ chối. Chỉ duyệt mới ghi chênh lệch, chống lặp.
3. Thiếu chỉ giảm phần không giữ/cách ly. Nếu ảnh hưởng lượng giữ/cách ly thì chặn để đối soát riêng. Thừa đã xác minh SKU/lô tăng vật lý và cách ly; chưa thành khả dụng. Hàng chưa rõ SKU/lô chỉ có hồ sơ riêng ngoài số dư. Giải phóng lượng cách ly kiểm kê chưa thuộc lát này vì QC hiện gắn nhận PO.

## Phạm vi và trạng thái

Lát đầu chọn lô đã có `StockPosition` ở điểm được giao, kể cả vị thế đã về 0. Không tạo Product/lô từ kiểm kê và không kiểm kê hàng đang vận chuyển như tồn vật lý đích. Hàng chưa có vị thế/lô chưa rõ ghi trong `StocktakeObservation`, không có FK Product và không ghi sổ.

`DRAFT` (đang kiểm đếm) → `SUBMITTED` (chờ duyệt) → `APPROVED` hoặc `REJECTED`. Nhân viên có quyền đếm được rút `SUBMITTED` về `DRAFT` để đếm lại; người lập có quyền lập được hủy `DRAFT`. Phiếu đã duyệt không có sửa/hủy/đảo sổ. Từ chối giữ nguyên lịch sử; cần lập phiếu mới khi xử lý tiếp.

Mỗi dòng có số thực đếm chưa nhập hoặc một lượng rõ ràng. Trống không phải 0. Lưu nhiều dòng trong một giao dịch; dòng lỗi rollback toàn lần lưu. Kết quả đếm, người đếm, căn cứ, ảnh chụp trước/sau và quyết định có audit; đếm lại không xóa lịch sử audit cũ.

## Ảnh chụp và ghi sổ

Ảnh chụp lưu vật lý/giữ/cách ly, thời điểm và id giao dịch sổ gần nhất của điểm–lô. Tại duyệt, khóa các vị thế theo thứ tự pk ổn định rồi kiểm tra cả số dư lẫn dấu giao dịch. Giữ rồi giải phóng trở lại số cũ vẫn làm ảnh chụp hết hiệu lực. Thao tác đọc/chụp/duyệt chỉ giữ khóa ngắn trong giao dịch; không thay logic giữ/giải phóng/bàn giao của Bán hàng.

Chụp lại là thao tác xác nhận riêng tại lần lưu đếm lại, cần kết quả và căn cứ, không tự cập nhật ảnh chụp chỉ vì bấm Làm mới. Lô khác trên phiếu giữ nguyên ảnh chụp; duyệt chỉ thành công khi mọi dòng đều còn hiệu lực.

| Chênh lệch | Vật lý | Giữ | Cách ly | Khả dụng |
|---|---:|---:|---:|---:|
| Thiếu dương x, không chạm phần được bảo vệ | -x | 0 | 0 | -x |
| Thừa đã xác minh x | +x | 0 | +x | 0 |
| Khớp số đếm | 0 | 0 | 0 | 0 |
| Hàng chưa rõ | 0 | 0 | 0 | 0 |

Tái sử dụng `apply_stock_change`, khóa vị thế và audit hiện có; tham chiếu `STOCKTAKE:<id>`. Lượng dùng Decimal/chuỗi đơn vị cơ sở, kiểm tra bước lượng từ SKU Bán hàng. Duyệt khớp số không tạo dòng sổ delta 0, nhưng vẫn có quyết định/audit. Lỗi một dòng không ghi một phần phiếu.

## Quyền và API

- `inventory.stocktake.view`: Vận hành tại điểm hoặc Quản lý, có phạm vi điểm.
- `inventory.stocktake.create`: Vận hành; lập/hủy phiếu nháp của mình.
- `inventory.stocktake.count`: Vận hành; đếm, gửi, rút về đếm lại, ghi quan sát ngoài sổ.
- `inventory.stocktake.approve`: Quản lý; duyệt/từ chối, tách người lập/đếm. Người từng đếm ở các lần trước vẫn bị loại khỏi người duyệt, tra lịch sử audit; đếm lại bằng người khác không xóa xung đột này.

`GET /api/inventory/stocktakes/` trả danh sách theo phạm vi, q/status/location/page (20/trang); `?id=` trả chi tiết; `?positions=1&location=` trả lô chọn từ điểm được xem. Phiếu ngoài phạm vi trả 403. `POST` nhận `{action,event_id,data}` với create/count/submit/reopen/approve/reject/cancel/observe. Session/CSRF và quyền kiểm tra phía server. Kết quả theo `(stocktake:<actor>,event_id)`; cùng nội dung trả lại kết quả, khác nội dung bị chặn, quyền vẫn kiểm tra lại khi gửi lại.

Session thêm `stocktake_access`, menu `/warehouse/stocktakes` và tùy chọn cấp quyền Admin. Không tự có quyền từ is_staff/is_superuser. Không seed tài khoản/quyền mặc định. Lát này không sửa mã/model/API Bán hàng hoặc hợp đồng số dư hiện có.

## Giao diện và kiểm chứng

Danh sách/tìm kiếm/lọc/phân trang; lập phiếu chọn điểm/lô; hồ sơ có ảnh chụp và thực đếm/căn cứ/xác minh thừa; lưu các dòng đã nhập trong một lần; gửi/rút/duyệt/từ chối/hủy có hộp xác nhận; quan sát ngoài sổ tách riêng. Nháp theo từng phiếu và dòng, giữ qua tab, không lưu qua đăng xuất/tải lại. Ghi xong nhưng đọc đồng bộ lỗi phải khóa ghi và thông báo đã ghi, không báo thất bại giả. Không tự đánh dấu đã đếm hoặc đã xác minh.

Bộ hồi quy backend 210 test đạt ngày 28/11; ngày 29/11 chạy lại 13 test kiểm kê cùng frontend lint/build, 9 test QC hiện có và Django/migration check. API localhost kiểm tra thiếu/thừa, chống lặp, quyền, chặn ảnh chụp cũ và đếm lại. Ngày 29/11 đã thao tác UI bằng tài khoản lâu dài: danh sách/trống, lập phiếu lô #8, giữ nháp qua tab, lỗi số đếm, lưu/gửi/duyệt khớp số, Escape, thiếu quyền, hủy nháp và phục hồi sau GET 502. Tablet ngang/dọc không tràn toàn trang. Sửa hiển thị ô số đếm và thông báo theo tab/lần tải. Ngày 30/11 đã kiểm tra UI thiếu 1, chặn ảnh chụp cũ, rút/đếm lại/chụp lại, từ chối duyệt thừa chưa xác minh và duyệt thừa 2 sau xác minh; sổ và audit khớp, 8 vị thế cũ không đổi. Dòng thừa chỉ đọc hiển thị nhãn xác minh. Chưa thử UI trang thứ hai trên 20 phiếu hoặc lưu nhiều dòng cùng phiếu; những phần này có test backend, không coi đó là bằng chứng thao tác UI. Chi tiết tại TASK_PROGRESS.md.

## Giới hạn

Chưa có nhập số đếm từ tệp/máy quét, blind count, đếm nhiều vòng độc lập hoặc đóng băng kho. Chưa có upload bằng chứng riêng, xử lý kết thúc hồ sơ hàng chưa rõ, giải phóng/hoàn trả/hủy phần thừa cách ly, hay xử lý mất hàng ảnh hưởng giữ/cách ly. Không tự hủy đơn, thay phân bổ lô, sửa số giữ hoặc nới cổng QC để làm khớp kiểm kê. Các quy trình đó cần thiết kế riêng.


## Rà soát trước review ngày 30/11

- Bổ sung test duyệt một phiếu nhiều lô vừa thiếu vừa thừa: giảm phần tự do của lô thiếu, tăng vật lý/cách ly của lô thừa, hai dòng sổ, một quyết định; gửi lại cùng event không ghi thêm.
- Bổ sung test đếm lại chỉ chụp mới dòng được chọn, giữ snapshot và kết quả dòng khác; duyệt khớp sau đếm lại không tạo dòng sổ.
- Mở rộng test phân trang 21 phiếu với bộ lọc SKU/điểm/trạng thái, hai lô cùng SKU không nhân đôi phiếu, tìm mã riêng và chặn trang không hợp lệ. Dữ liệu trong database test cô lập; không tạo hàng loạt hồ sơ localhost.
- Điểm cần thành viên khác review: session/menu/Admin thêm quyền kiểm kê; migration 0024 sau 0023; khóa vị thế, dấu sổ và chống lặp; người từng đếm không duyệt; bảo vệ giữ/cách ly và thừa chưa khả dụng. Không đổi hợp đồng dữ liệu Bán hàng hoặc quy tắc giữ/xuất.
- Sẵn sàng đưa lát kiểm kê vào review trong phạm vi đã nêu. Chưa xác nhận nghiệm thu toàn bộ phân hệ Kho; chưa có PR cho lát này. Các kiểm tra API/test không thay thế những thao tác UI còn thiếu ghi ở mục Giao diện và kiểm chứng.

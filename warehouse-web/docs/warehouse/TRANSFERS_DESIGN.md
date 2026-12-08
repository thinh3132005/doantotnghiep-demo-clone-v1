# Thiết kế điều chuyển kho trung tâm → cửa hàng

**Ngày rà soát:** 2026-11-28. **Trạng thái:** ba quy tắc mục 3 đã được người phụ trách đồng ý ngày 2026-11-26; model/API/UI đã triển khai và kiểm thử cục bộ, đang review tại [Draft PR #37](https://github.com/DoCuong2611/datn-retail-management-system/pull/37). Không thay đặc tả chung v0.73.

## 1. Nền và ranh giới

PR #36 đã merge vào main tại `ec503e9`; nền nhận hàng, QC từng phần, cảnh báo hạn và sổ tồn được kế thừa. Đầu việc mới ở worktree `F:\ĐATN\.worktrees\transfers`, nhánh `codex/warehouse-transfers-foundation`, từ origin/main. Receiving giữ nguyên.

Nguồn yêu cầu: đặc tả FR-03–06, FR-09–12, FR-24, mục 9 và 11; thiết kế 02 (trạng thái), 03 (quyền), 13 (lượng/giữ), 15 (cửa hàng–điểm tồn), 16 (lô), 17 (Bán hàng–Kho), 18 (sổ tồn) và 19 (khu giao diện).

Lát đầu dự kiến chỉ trung tâm → điểm tồn có ánh xạ Store. Điều chuyển cửa hàng–cửa hàng thuộc MVP tổng thể nhưng để lát sau, không tự mở các tuyến chưa được cấu hình/phê duyệt. Không thay Product, đơn vị, đơn bán, thanh toán hoặc API Bán hàng.

## 2. Quy tắc đặc tả đã xác nhận

- Có nguồn, đích, SKU/lô, lượng và người có quyền duyệt trước xuất; không duyệt tự động bằng AI.
- Chỉ lấy lượng trung tâm đã giải phóng QC, còn khả dụng, còn hạn. Không lấy lượng giữ cho nghiệp vụ khác hoặc cách ly.
- Xuất mới giảm vật lý nguồn; đích chỉ tăng sau xác nhận thực nhận. Lượng đang vận chuyển không phải vật lý đích.
- Mỗi bước có chứng từ/tham chiếu, tác nhân, thời điểm, lý do, sổ và audit; xử lý gửi lại an toàn.
- Không làm nguồn xuống dưới nhu cầu dự báo và tồn an toàn đã cấu hình. Không suy ra mức an toàn bằng 0 khi thiếu dữ liệu.
- Bước lượng và đơn vị cơ sở từ SKU Bán hàng; dùng Decimal/NUMERIC(18,6), không tự quy đổi hoặc làm tròn.
- Nguồn trung tâm ưu tiên cho cửa hàng thiếu; việc đề xuất bổ sung không tự thành phiếu điều chuyển đã duyệt.

## 3. Ba quy tắc được người phụ trách xác nhận

Người phụ trách trả lời đồng ý sau khi nhận ba câu hỏi ngày 2026-11-26. Các quy tắc dưới đã được dùng cho triển khai:

1. **Giữ tại duyệt:** duyệt phân bổ và giữ theo FEFO nhưng không giảm vật lý; xuất giảm vật lý và bỏ giữ; hủy trước xuất giải phóng giữ. Người lập không tự duyệt. Giữ này không dùng hạn 10 phút của giỏ online.
2. **Nhận và sai lệch:** nhận nhiều đợt; chưa nhận tiếp tục đang vận chuyển; hỏng thực nhận vào cách ly; thừa/sai SKU giữ riêng ngoài số dư. Chỉ kết thúc phần thiếu không còn giao sau quản lý khác người ghi xác nhận, không tự cộng tồn hoặc tự ghi giảm.
3. **Bảo vệ nguồn trước khi có AI:** quản lý nhập nhu cầu phân phối kế hoạch và tồn an toàn có hiệu lực, lý do và audit; không gọi kế hoạch đó là dự báo AI. Thiếu cấu hình thì chặn duyệt/xuất. Dự báo thật được nối ở giai đoạn sau theo hợp đồng có phiên bản.

## 4. Tái sử dụng và phần cần bổ sung

| Thành phần | Sử dụng dự kiến | Ranh giới |
|---|---|---|
| `Store` / `StockLocation` | Nguồn trung tâm, đích ánh xạ cửa hàng | Không tạo bộ mã cửa hàng riêng |
| `sales.Product`, validate_sku_quantity | SKU và lượng cơ sở | Không sửa danh mục Bán hàng |
| `StockLot` | Giữ nguyên lot_id và hạn hiệu lực khi di chuyển | Lô có thể có số dư tại nhiều điểm; không giả lập phiếu nhận nhà cung cấp mới |
| `StockPosition` | Vật lý, giữ, cách ly theo điểm–lô | Mọi delta qua dịch vụ sổ, khóa vị thế |
| `apply_stock_change` | Giữ/xuất/nhận/giải phóng giữ | Không mở primitive thành endpoint công khai |
| `business_date` | Ngày Việt Nam để kiểm tra hạn ở duyệt/xuất/nhận | Không đổi TIME_ZONE hoặc logic Bán hàng |
| Quyền và `AuditEntry` | Thao tác có hồ sơ và phạm vi rõ | Không tự cấp quyền cho tài khoản hiện có |
| `InventoryCommandResult` | Cơ chế kết quả lệnh chống lặp nếu phù hợp | Operation/source riêng; không giả làm lệnh Sales |

Không gọi `reserve_cart` cho điều chuyển: dịch vụ chỉ nhận source=sales, yêu cầu Store/order_ref và tạo hạn 10 phút. Cần phân bổ điều chuyển riêng, cùng cập nhật tổng reserved qua sổ để không có hai cách hiểu khả dụng. Giữ tại lúc duyệt theo quyết định 1 đã xác nhận.

## 5. Hồ sơ và chuyển trạng thái dự kiến

Chi tiết model triển khai tại transfer_models.py; các hồ sơ gồm:

- Phiếu điều chuyển: mã, nguồn/đích, người lập, lý do, trạng thái và các mốc duyệt/xuất/nhận; nội dung đã duyệt được khóa.
- Dòng yêu cầu: SKU, lượng cơ sở được duyệt; phân bổ theo lot_id sau kiểm tra tồn/FEFO.
- Phân bổ nguồn: điểm–lô, lượng được giữ/xuất, truy vết về phần nguồn đã đủ điều kiện. Không nhân bản QC hoặc sửa quyết định QC.
- Phiếu nhận điều chuyển: từng đợt nhận theo phiếu đã xuất, lượng thực nhận đạt/hỏng theo lô, người nhận và thời điểm.
- Hồ sơ sai lệch vận chuyển: thiếu/thừa/sai SKU/hỏng, lượng và vị trí giữ thực tế, bằng chứng, người ghi/người xác nhận và kết quả. Không tái dùng QCDiscrepancy của PO nhà cung cấp bằng cách tạo PO giả.
- Chính sách bảo vệ nguồn: chỉ thêm nếu quyết định 3 được xác nhận; có hiệu lực, dữ liệu kế hoạch/tồn an toàn và audit.

Luồng mục tiêu: Nháp → Chờ duyệt → Đã duyệt → Đang vận chuyển → Nhận một phần / Chờ đối soát → Hoàn tất. Từ chối/hủy trước xuất có lý do; không hồi tố xuất hoặc tự đảo sổ sau khi đã xuất. Quyền chỉnh sửa, rút duyệt và kết thúc thiếu phải được mô tả rõ trước triển khai bước đó.

## 6. Biến động lượng theo phương án đề xuất

Giả sử nguồn 100 khả dụng, yêu cầu 20; bảng này theo quyết định 1–2 đã xác nhận:

| Mốc | Nguồn vật lý / giữ / khả dụng | Đang vận chuyển | Đích tăng |
|---|---|---:|---|
| Nháp | 100 / 0 / 100 | 0 | Không |
| Duyệt và giữ 20 | 100 / 20 / 80 | 0 | Không |
| Xuất đủ 20 | 80 / 0 / 80 | 20 | Không |
| Đích nhận 15 đạt + 2 hỏng | 80 / 0 / 80 | 3 chưa nhận | Vật lý +17, cách ly +2, khả dụng +15 |
| Đích nhận nốt 3 đạt | Không đổi | 0 | Vật lý/khả dụng +3 |

Thiếu chưa nhận không tự biến thành mất hàng. Nếu xác nhận mất/không giao tiếp, hồ sơ vận chuyển phải có kết quả được duyệt và sổ theo dõi lượng, không tự nhập lượng thiếu vào đích hoặc trừ nguồn lần hai. Quy trình chứng từ kết thúc chi tiết chỉ chốt sau quyết định 2.

Không thay công thức số dư `available = physical - reserved - quarantined`. Tồn đang về cần phân biệt dự kiến đã duyệt với đã xuất/đang vận chuyển; phải chốt ý nghĩa trường API trước khi cộng vào `incoming`, tránh cộng một phiếu hai lần. API hiện chỉ tính PO chưa nhận tại trung tâm; chưa bao gồm điều chuyển.

## 7. Phạm vi quyền dự kiến

- Người lập: Vận hành có action lập tại nguồn; chỉ chọn tuyến và đích được phép, không lộ số dư điểm khác.
- Người duyệt: Quản lý có action duyệt và phạm vi nguồn–đích; không tự duyệt nếu quyết định 1 được xác nhận.
- Xuất: Vận hành có quyền tại nguồn; kiểm tra lại điều kiện, hạn và lượng giữ trước khi xuất.
- Nhận: Vận hành có quyền tại đích; chỉ nhận phiếu đã xuất đến chính điểm đó.
- Xác nhận sai lệch: Quản lý có phạm vi phù hợp, khác người ghi, có căn cứ; không được dùng quyền PO cấp chuỗi thay quyền điều chuyển.
- Xem: tách quyền xem chứng từ với quyền xem số dư nguồn/đích; không suy ra quyền xuyên kho từ một menu hoặc is_staff/is_superuser.

Tên mã action và tuyến được phép là hợp đồng cần review trong đầu việc, không cấp tự động. Trước khi mở ghi trên localhost cần có tài khoản/phạm vi điểm đích hợp lệ; không sửa quyền hoặc tạo cửa hàng giả dưới danh nghĩa kiểm tra.

## 8. Kiểm soát và kiểm thử phải có

- Chỉ lượng sau QC đủ điều kiện; không chọn cách ly, hết hạn, sai bước hoặc lượng đã giữ. Hàng không hạn dùng phải có căn cứ chính sách, không suy đoán từ ngày trống.
- Chặn thiếu một SKU trên phiếu nhiều dòng mà không ghi giữ/xuất một phần ngoài chủ đích; khóa vị thế theo thứ tự ổn định và cùng giao dịch cho toàn bộ bước.
- Kiểm tra lại hạn lúc xuất; lô đã giữ quá hạn thì từ chối toàn bước, không tự đổi lô. Cách xử lý phần đang đi quá hạn khi nhận cần được ghi rõ trong thiết kế tiếp theo, không tự thành khả dụng.
- Hai phiếu tranh cùng lượng, hai người duyệt/nhận đồng thời, gửi lại cùng yêu cầu và cùng khóa khác nội dung; lỗi giữa chừng rollback cả số dư/sổ/audit.
- Nhận không vượt lượng đã xuất còn lại theo lô, không nhận trước xuất, không cộng tồn hai lần, không tự đổi SKU/lô để làm khớp.
- Thiếu/hỏng/từng đợt, hủy trước xuất, quyền nguồn/đích và tách người quyết định; tồn bảo vệ nguồn cấu hình thiếu/hết hiệu lực.
- Hồi quy giữ/xuất đơn bán, nhận hàng nhà cung cấp, QC và cảnh báo hạn. Không sửa Sales để làm test đạt.

## 9. Thứ tự triển khai sau xác nhận

1. Chốt ba quy tắc mục 3 và các trường hợp liên quan; mô tả quyền/trạng thái/chứng từ.
2. Model/migration, dịch vụ giao dịch và chống lặp; API read/write theo quyền; kiểm thử trên database cô lập.
3. Giao diện khu Kho: danh sách, chi tiết phiếu, phân bổ/xuất/nhận và sai lệch theo quyền; không thêm nút giả.
4. Kiểm tra localhost với dữ liệu mới được cho phép, không sửa/xóa số dư hoặc chứng từ hiện có; backup trước migration.
5. Backend test/check/migration check, frontend test/lint/build; cập nhật tiến độ với bằng chứng. Chỉ mở PR sau khi được yêu cầu cho đầu việc mới.

## 10. Điểm nối triển khai và giới hạn hiện tại

- Model: `transfer_models.py`, migration 0023; nghiệp vụ `transfers.py`; quyền `transfer_permissions.py`; API `transfer_views.py`; UI `/warehouse/transfers` tại `TransfersPage.tsx`.
- `TransferSourcePlan` là cấu hình kế hoạch do người quản lý nhập, không phải AI. Chọn bản hiệu lực có ngày bắt đầu mới nhất, cùng ngày dùng id mới nhất; không sửa/xóa lịch sử. Kiểm lại tại duyệt và xuất, chụp căn cứ trong phiếu/audit. Không seed tham số mặc định. API số dư bổ sung trường `transfer_incoming` cho đã xuất chưa thực nhận/đối soát kết thúc, không đổi trường PO `incoming` cũ.
- Quyền: action `inventory.transfer.view/create/approve/dispatch/receive/resolve/configure` theo hồ sơ và điểm. Đọc chứng từ phải có view ở nguồn hoặc đích; configure riêng không cho đọc chứng từ. Tạo tuyến cần scope hai đầu; quản lý duyệt/đối soát cần cả hai điểm, người khác người lập/ghi; xuất cần nguồn, nhận cần đích.
- Enum thực tế: DRAFT (chờ duyệt), APPROVED (đã giữ), IN_TRANSIT, PARTIAL, REVIEW, COMPLETED, CLOSED (kết thúc có thiếu), CANCELLED và REJECTED. Chưa có bước submit/edit riêng cho DRAFT. Hủy trước xuất/lập phiếu mới thay cho sửa phiếu đã ghi; reject chỉ khi DRAFT. Xuất toàn phiếu một lần, nhận được nhiều đợt.
- Hàng quá hạn trên đường đi được ghi vào vật lý/cách ly lúc nhận, không tự trở thành khả dụng. Sai lệch DAMAGE chưa giải phóng hoặc hủy hàng; chỉ xác nhận hồ sơ. Thiếu được quản lý xác nhận kết thúc chỉ đóng lượng theo dõi vận chuyển, không ghi thêm giảm nguồn.
- Chưa có upload bằng chứng riêng, quy trình hủy/hoàn trả/giải phóng hàng cách ly đích hoặc tuyến cửa hàng–cửa hàng. Không tái sử dụng tệp QC bằng cách giả chứng từ PO. Căn cứ sai lệch hiện là văn bản có người ghi/duyệt và audit. Các phần mở rộng phải được thiết kế riêng.
- Bằng chứng kiểm thử và localhost tại TASK_PROGRESS.md. Lượt 28/11 đã kiểm tra UI desktop/tablet: danh sách/trống, giữ nháp, lập/hủy, duyệt/giữ FEFO/xuất/nhận đủ, chặn nhận vượt, hộp xác nhận và bàn phím, lỗi SKU và giới hạn vai trò. Dùng đúng 1 đơn vị lô giả lập #7 và kế hoạch 1/1 chỉ hiệu lực 28/11 theo hai xác nhận riêng. Trang thứ hai chưa được thao tác qua UI; API phân trang 21 phiếu có test cô lập. Nhận nhiều đợt/hỏng/đối soát có bằng chứng API và backend test, không đánh đồng với đã thao tác toàn bộ trường hợp qua UI.

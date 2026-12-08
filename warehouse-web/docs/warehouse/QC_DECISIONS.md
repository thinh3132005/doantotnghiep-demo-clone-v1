# Thiết kế QC hàng nhà cung cấp tại kho trung tâm

**Trạng thái:** quyết định nghiệp vụ được người phụ trách Kho xác nhận ngày 2026-11-21. Tài liệu cục bộ này cụ thể hóa FR-13–14, FR-24 và `docs/design/03-access-control-and-qc-design.md`; không thay đổi đặc tả thống nhất.

## Ranh giới dữ liệu và trạng thái

- PO và phiếu nhận đã ghi là bất biến. Mỗi dòng thực nhận tạo một `StockLot` nội bộ và tăng `physical` cùng `quarantined`; `available` chưa tăng. PO chưa giao đủ tiếp tục `incoming`.
- SKU và nhóm hàng do Bán hàng quản lý. Người phụ trách xác nhận Bán hàng sẽ bổ sung nhóm chuẩn vào `Product`; Kho tham chiếu SKU chung và sở hữu chính sách QC. Hiện `sales.Product` chưa có nhóm chuẩn; cấu hình riêng theo SKU hoạt động, chính sách nhóm chỉ được áp dụng sau khi hợp đồng nhóm hàng với Bán hàng có dữ liệu chuẩn. Thiếu chính sách hiệu lực thì chặn giải phóng.
- Hàng thừa PO hoặc sai SKU được ghi ở hồ sơ sai lệch gắn PO đã duyệt, kể cả khi chưa có phiếu nhận hợp lệ; lưu lượng, đơn vị kiểm đếm, SKU quan sát được và vị trí vật lý đang giữ. Chưa cộng vào số dư tồn chính thức, không sửa PO và không khả dụng. Sai lệch lượng trong phạm vi PO của lô đã nhận vẫn ở tồn cách ly.

## Cấu hình và checklist

- Cấu hình ngưỡng số ngày còn lại theo SKU hoặc nhóm hàng, ưu tiên SKU. SKU không áp dụng hạn dùng phải được khai báo rõ. Không có ngưỡng mặc định; phiên bản chính sách và ngưỡng hiệu lực được chụp vào quyết định QC.
- Cấu hình rõ tiêu chí được phép `Không áp dụng`, loại chứng từ bắt buộc, giới hạn dung lượng tệp, thời hạn lưu bằng chứng và múi giờ ngày nghiệp vụ. Khi thiếu cấu hình cần thiết, chặn giải phóng. Không tự đặt giá trị thay nhóm. SKU không áp dụng hạn dùng cần chính sách riêng theo SKU, không suy ra chỉ từ nhóm.
- Mỗi phần hàng QC ghi `Đạt`, `Không đạt` hoặc `Không áp dụng` và ghi chú bắt buộc cho SKU/tên, lượng thực nhận, bao bì, niêm phong, tình trạng ngoài, nhãn, mã lô, hạn dùng, chứng từ. Ô trống không đạt. SKU, lượng và chứng từ luôn phải kiểm tra đạt; `Không áp dụng` chỉ hợp lệ cho mục được cấu hình trước và có lý do.
- Thiếu hoặc không đọc được mã lô/hạn dùng tiếp tục cách ly. Có thể bổ sung bằng chứng ảnh nhãn/chứng từ/xác nhận viết; QC có quyền xác minh trong hồ sơ riêng. Giữ nguyên dữ liệu gốc trên phiếu nhận; dữ liệu đã xác minh là hiệu lực cho FEFO và có lịch sử/audit.

## Đối soát, ngoại lệ và quyết định

- Đối chiếu PO, chứng từ giao và thực nhận theo lô/phần; ghi riêng thiếu, thừa, sai SKU, chứng từ. Nhân viên kho ghi nhận; quản lý có quyền tại kho trung tâm xác nhận xử lý và phải khác người ghi nhận. Lô hợp lệ khác trong cùng PO tiếp tục QC.
- Sai lệch giá thuộc quy trình ngoại lệ mua hàng, không được QC sửa giá hoặc PO. Sai lệch liên quan chưa được xác nhận xử lý sẽ chặn giải phóng phần hàng đó.
- Có thể tách một lô nhận thành nhiều phần QC có lượng xác định. Chỉ lượng đạt checklist, ngưỡng hoặc ngoại lệ dưới ngưỡng được duyệt, chứng từ và sai lệch đã xử lý mới được giải phóng. Phần chưa đạt tiếp tục cách ly.
- Ngoại lệ dưới ngưỡng có lý do và bằng chứng, do quản lý có phạm vi tại kho trung tâm duyệt, khác người yêu cầu. Ngoại lệ không thay checklist hoặc xác nhận sai lệch.
- Bằng chứng lỗi chất lượng, ngoại lệ và nhãn/lô không đọc được là bắt buộc. Chỉ nhận JPG/PNG/PDF; lưu ngoài thư mục công khai, tải qua endpoint kiểm tra quyền. Không dùng AI kết luận QC.
- Mọi thay đổi cấu hình, checklist, bằng chứng, sai lệch, xác minh, ngoại lệ, quyết định và số dư đều có actor, thời điểm, lý do, trước/sau trong audit. Giải phóng chỉ gọi dịch vụ sổ tồn nội bộ với `quarantined_delta` âm; chống giải phóng lặp trong giao dịch có khóa.

## Ngưỡng đầu vào được xác nhận ngày 2026-11-22

| Loại hàng đã xác minh | Số ngày còn lại tối thiểu |
|---|---:|
| Thực phẩm khô, bánh kẹo | 90 |
| Đồ uống đóng gói | 60 |
| FMCG khác có hạn sử dụng | 90 |
| Hàng không có hạn dùng | Khai báo Không áp dụng riêng theo SKU |

- Đây là cấu hình khởi đầu của đồ án, có thể điều chỉnh theo SKU/nhóm hoặc điều kiện hợp đồng bằng phiên bản chính sách hiệu lực. Không phải tiêu chuẩn ngành và không tự gán cho SKU chưa phân loại. Mẫu trên giao diện chỉ điền ngưỡng khi người quản lý chủ động chọn, không tạo nhóm hàng hay chính sách tự động.
- Ưu tiên chính sách SKU, sau đó nhóm chuẩn do Bán hàng sở hữu. Hiện chưa có nhóm chuẩn trên Product nên không seed chính sách nhóm hoặc suy đoán phân loại từ tên SKU. Hợp đồng đề xuất: Product tham chiếu một nhóm có mã ổn định; Kho chỉ đọc mã nhóm để tra chính sách, không ghi danh mục Bán hàng.
- `remaining_days = effective_expires_on - ngày Việt Nam tại quyết định QC`; bằng ngưỡng được coi là đạt tiêu chí hạn dùng. Dưới ngưỡng cần ngoại lệ được người đủ quyền khác người yêu cầu phê duyệt; vẫn phải đạt mọi điều kiện QC còn lại.
- Audit quyết định giữ chính sách/phiên bản/ngưỡng, ngày quyết định, múi giờ, hạn hiệu lực và số ngày còn lại. Không dùng ngưỡng này cho cảnh báo cận hạn; cảnh báo 30/7 ngày được triển khai riêng theo EXPIRY_ALERTS.md.

- Xác nhận bổ sung ngày 2026-11-22: ngày nghiệp vụ QC dùng giờ Việt Nam, mã `Asia/Ho_Chi_Minh` (UTC+7), áp dụng cho Hà Nội và TP.HCM. Lưu timestamp có timezone; tính ngày/ngưỡng và hiển thị QC theo múi giờ này. Không đổi múi giờ chung của phân hệ Bán hàng.

## Bằng chứng và chứng từ được xác nhận bổ sung 2026-11-23

- Cấu hình khởi đầu được duyệt: tối đa 10 MiB/tệp (10485760 byte), thời gian lưu thông thường 365 ngày sau đóng hồ sơ, ngày Việt Nam. Các con số lưu trong `QCEvidenceSettings` có phiên bản/audit, không gắn cố định vào logic kiểm tra tệp hoặc thời hạn lưu.
- Mọi đợt nhận giữ số/ngày chứng từ giao hàng và cần ảnh/PDF `DOCUMENT:DELIVERY_NOTE` còn lưu trước giải phóng QC. Số/ngày đã ghi không thay tệp đính kèm. Hóa đơn/CO/CQ chỉ bắt buộc nếu chính sách SKU/nhóm/hợp đồng yêu cầu.
- Hồ sơ bằng chứng của một phiếu nhận chỉ coi là đóng khi mọi phần hàng của mọi lô đã giải phóng hợp lệ, tổng lượng các phần bằng thực nhận, các sai lệch/xác minh/ngoại lệ liên quan đã quyết định. Phần không đạt chưa có quy trình xử lý đích thì tiếp tục giữ bằng chứng. Mốc đóng là thời điểm xử lý cuối cùng. Bằng chứng sai lệch ngoài PO chưa có phiếu nhận dùng thời điểm xác nhận xử lý sai lệch. Tệp tải bổ sung muộn được giữ ít nhất cùng thời hạn tính từ lúc tải.
- `retention_hold` và lý do lưu riêng hỗ trợ tranh chấp/yêu cầu giữ lâu hơn; `retain_until` đặt mốc lưu tối thiểu bổ sung. Chỉ quản lý có quyền cấu hình tại điểm được sửa các thông tin này; có audit, không sửa chứng từ gốc. Hồ sơ đang xử lý hoặc có cờ giữ không được đưa vào danh sách đủ thời hạn.
- `document_retention_days` là cấu hình thời hạn riêng theo mã chứng từ. Chứng từ chưa có thời hạn riêng tiếp tục giữ; không suy đoán thời hạn pháp lý của hóa đơn hoặc chứng từ khác. Khi có cả thời hạn chung và riêng, dùng thời hạn dài hơn. Chỉ cấu hình nghĩa vụ riêng sau khi nhóm cung cấp căn cứ tương ứng.
- `purge_qc_evidence` trên localhost chỉ dry run, không xóa tệp; `--apply` bị từ chối. Đủ 365 ngày chỉ là điều kiện xem trước, không tự động xóa hoặc lên lịch xóa. Không thay dữ liệu Bán hàng.

## Giá trị và hợp đồng còn mở

- Ánh xạ SKU/nhóm thực tế vào các loại hàng trên; hợp đồng mã nhóm hàng chuẩn từ Bán hàng (không tạo bản sao danh mục tại Kho). Người dùng cho phép chính sách SKU riêng 90 ngày cho `DEMO-SKU` để kiểm thử giả lập trên localhost; không coi là phân loại hàng thực tế.
- Thời hạn có nghĩa vụ riêng cho từng loại chứng từ (ví dụ hóa đơn) cần căn cứ do nhóm xác nhận; thiếu thời hạn riêng thì giữ chứng từ. Thiếu cấu hình bắt buộc hoặc tệp giao hàng vẫn chặn giải phóng.

## Bổ sung kiểm soát được xác nhận 2026-11-25

- Không giải phóng hàng đã quá hạn (ngày còn lại âm), kể cả có ngoại lệ cũ; không yêu cầu hoặc duyệt ngoại lệ để vượt cổng này. Ngày hết hạn hôm nay vẫn theo quy tắc hợp lệ trong ngày; các điều kiện khác không đổi.
- Thay chính sách vô thời hạn bằng phiên bản tương lai: người có quyền cấu hình chọn đúng bản cuối cùng cùng phạm vi và nhập lý do. Bản cũ kết thúc ngày liền trước bản mới trong một giao dịch có audit, không sửa hồi tố quyết định/snapshot đã ghi. Màn thay ngưỡng giữ nguyên checklist/chứng từ của bản nguồn; tạo bộ chính sách khác dùng API cấu hình có cùng kiểm soát thay thế.
- Sai lệch QUALITY có thể gắn một phần QC đang chờ nếu xác định rõ lượng, SKU/đơn vị và vị trí; chỉ chặn phần đó, không chặn các phần không liên quan. QUALITY toàn lô vẫn chặn cả lô. Chỉ QUALITY được gắn phần; sai lệch thiếu/thừa chứng từ, sai SKU, nhận diện lô, hạn và chứng từ chung giữ phạm vi toàn lô/phiếu/PO phù hợp. Hàng thừa ngoài PO/sai SKU giữ riêng, không cộng tồn. Xác nhận QUALITY cần bằng chứng và quản lý khác người ghi; không thay checklist hoặc quyết định giải phóng.
- Migration 0022 thêm part tùy chọn, không tự thu hẹp phạm vi của bất kỳ sai lệch cũ nào. Các hành vi ảnh hưởng số dư vẫn qua dịch vụ sổ tồn, không sửa dữ liệu Bán hàng.

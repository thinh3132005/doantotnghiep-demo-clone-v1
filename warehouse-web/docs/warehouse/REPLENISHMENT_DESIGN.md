# Gợi ý bổ sung hàng

**Trạng thái:** Đã triển khai cấu hình, xem trước thiếu hụt, phân bổ nguồn, hồ sơ đề xuất điều chuyển và quyết định của quản lý trên dự báo giả lập.

## Quy tắc đã chốt trong v0.73

- FR-09, FR-10, D-06 và mục 11 yêu cầu lưu căn cứ đề xuất, ưu tiên chuyển lượng dư đã giải phóng QC từ trung tâm, xét nguồn khác theo quyền và đề xuất mua phần thiếu toàn chuỗi. Mua hàng vẫn theo quy trình lập/duyệt PO. Quản lý có phạm vi chấp nhận, điều chỉnh hoặc từ chối đề xuất.
- Điểm đặt hàng lại bằng dự báo cộng dồn trong thời gian giao cộng tồn an toàn. Vị thế tồn bằng khả dụng cộng lượng đã xác nhận đang về. Thiếu hụt lấy phần dương của hiệu số. Mô hình chỉ tạo dự báo. Gợi ý được tính bằng quy tắc nghiệp vụ và giữ nguồn dự báo đi kèm.
- Có thể áp dụng MOQ và bội đóng gói khi đã có cấu hình. Kho trung tâm lấy nhu cầu phân phối và hàng đang về từ kế hoạch/chứng từ, không tạo chuỗi doanh số bán tại kho trung tâm.

## Lát đầu đề xuất

1. Xem trước thiếu hụt theo SKU và cửa hàng. Hiện dự báo đã chọn, ngày đánh giá, nhu cầu trong thời gian giao, tồn an toàn, khả dụng, đang về và thiếu hụt. Khả dụng phải phản ánh hàng bán được theo quy tắc hạn dùng hiện có. Số tồn vật lý, giữ và cách ly hiển thị riêng để đối chiếu. Dùng `transfer_incoming_quantity` cho lượng đã xuất chưa nhận, tránh đếm phiếu chưa xuất hoặc phần đã đóng thiếu.
2. Đề xuất điều chuyển từ trung tâm trong giới hạn hàng đủ điều kiện lô/QC, sau khi trừ nhu cầu kế hoạch và tồn an toàn theo `TransferSourcePlan`. Tái sử dụng kiểm tra hiện hành của điều chuyển khi tạo phiếu. Khi nhiều cửa hàng cùng yêu cầu một SKU, cần một quy tắc phân bổ chung để không tính một lượng dư cho nhiều đề xuất.
3. Lưu hồ sơ và căn cứ đã dùng. Quản lý xem lại số liệu hiện hành trước quyết định, có lý do khi điều chỉnh hoặc từ chối. Quy trình tạo phiếu điều chuyển và lập PO tiếp nối quyết định của người dùng. Việc tính hoặc duyệt đề xuất không ghi sổ tồn.
4. Đề xuất mua trung tâm và chuyển giữa cửa hàng làm sau khi lát trung tâm → cửa hàng có kiểm chứng. Cần tránh cộng trùng nhu cầu đã có kế hoạch, lượng đã cam kết và hàng đang về ở các cấp.

## Quyết định và phạm vi

| Nội dung | Phạm vi đã chốt hoặc cần chốt |
|---|---|
| Thời gian giao nội bộ và tồn an toàn | Đã chốt cấu hình có hiệu lực theo SKU–cửa hàng, chỉ dùng giá trị đã cấu hình. Lát đầu dùng ngày nguyên 1–30. Thiếu cấu hình, thiếu lịch sử hoặc không đủ ngày dự báo thì báo lý do và dừng tính cho dòng đó. |
| Ngày dùng dự báo | Tính từ ngày sau ngày đánh giá theo lịch Việt Nam. Dùng bản giả lập có ngày chốt gần nhất không vượt ngày đánh giá, tại đúng điểm tồn. Nếu bản đã chọn thiếu lịch sử hoặc không đủ kỳ thì báo lý do. Ngưỡng tuổi tối đa chưa được đặt. |
| Dữ liệu giả lập | Đã chốt cho phép xem trước trên môi trường giả lập có nhãn. Chuyển sang phiếu nghiệp vụ cần quyết định riêng. |
| Phân bổ lượng điều chuyển | Đã chốt làm tròn xuống theo bước lượng SKU, cho phép đáp ứng một phần và giữ số lượng còn thiếu để theo dõi. Khi cùng thiếu, ưu tiên ngày dự kiến hết hàng sớm nhất. |
| Quyền quyết định | Đã chốt quyền lập và quyết định riêng, áp dụng tại nguồn và toàn bộ điểm đích. Khi căn cứ đổi, lưu phiên bản mới trước khi chấp nhận. |

## Cấu hình và xem trước trên localhost

- Migration 0029 lưu cấu hình theo SKU–cửa hàng. Từ ngày hiệu lực, dùng phiên bản gần nhất đã đến ngày. Mức tồn an toàn 0 phải được cấu hình rõ như các giá trị khác. Lệnh tạo phiên bản lưu căn cứ và audit; nhập lại đúng nội dung cùng ngày dùng lại phiên bản. Màn hiện chỉ có quyền đọc theo `inventory.view_stock` tại điểm cửa hàng. Quyền sửa cấu hình trên giao diện chưa thuộc lát này.
- Sau khi áp dụng migration trên môi trường thử được chọn, dùng `python manage.py configure_store_replenishment --sku <SKU> --store <STORE> --effective-from <YYYY-MM-DD> --lead-time-days <1-30> --safety-stock <lượng> --reason <căn-cứ>` với mã đã có. Nạp dự báo giả lập theo `DEMAND_FORECAST_DESIGN.md` có ngày chốt và chân trời phù hợp với ngày nghiệp vụ.
- Mở **Kho → Xem trước thiếu hụt** tại `/warehouse/replenishment`. API đọc `GET /api/inventory/replenishment/preview/?sku=...&store=...`. `replenishment_math.py` tính trên cửa sổ đủ ngày. Hiển thị hàng vật lý, giữ, cách ly và lượng quá hạn đã loại. Đang về là lượng đã xuất trừ đã nhận và đã đóng thiếu từ hợp đồng điều chuyển hiện hành.
- Khi cửa hàng có thiếu hụt, màn hình xem trước khả năng điều chuyển từ trung tâm. Phải có quyền xem tồn tại cả điểm đích và kho trung tâm mới thấy mã điểm, kế hoạch và số liệu nguồn. Thiếu kế hoạch nguồn hiệu lực thì báo lý do, không suy ra lượng dư bằng 0. Dùng cùng điều kiện lô với điều chuyển, cộng khả dụng sau khi loại giữ chỗ và cách ly, sau đó trừ nhu cầu kế hoạch và tồn an toàn. Nếu hiệu số âm thì lượng dư bằng 0. Lấy số nhỏ hơn giữa lượng dư và thiếu hụt để tính lượng có thể đáp ứng, rồi hiện phần thiếu còn lại.
- Chế độ **Phân bổ theo SKU**, API đọc `GET /api/inventory/replenishment/allocation-preview/?sku=...`, dùng một lượng dư trung tâm cho các cửa hàng trong phạm vi xem. Với từng cửa hàng có căn cứ và thiếu hụt dương, lấy số nhỏ hơn giữa thiếu hụt và lượng dư còn lại, làm tròn xuống theo bước lượng SKU, rồi trừ lượng này khỏi số dư dùng cho dòng sau. Giữ cả dòng phân bổ 0 để thấy phần chưa được đáp ứng. Thiếu bước lượng hoặc kế hoạch nguồn thì dừng tính.
- Ngày dự kiến hết hàng là ngày đầu tiên nhu cầu dự báo lũy kế dùng hết lượng khả dụng hiện tại, hoặc ngày đánh giá nếu lượng khả dụng đã bằng 0. Lượng đang về vẫn tính trong vị thế tồn, nhưng thiếu ngày đến nên không dùng để ước tính ngày hết hàng. Nếu chưa thấy hết hàng trong phần dự báo còn lại, xếp sau các ngày đã xác định. Nếu cùng ngày, xếp theo mã cửa hàng để xem lại cùng dữ liệu theo cùng thứ tự.
- Kết quả là số xem trước. Trước khi phân bổ hoặc quyết định đề xuất phải đọc lại căn cứ và kiểm tra tồn nguồn dưới khóa của luồng tương ứng. Bước này không tạo phiếu hay ghi sổ tồn.

## Hồ sơ đề xuất điều chuyển

- Một hồ sơ lưu một lượt phân bổ theo SKU từ kho trung tâm, gồm phạm vi cửa hàng, ngày nghiệp vụ, phiên bản dự báo, cấu hình cửa hàng, kế hoạch bảo vệ nguồn, bước lượng, số dư dùng để tính, thứ tự ưu tiên, lượng đề xuất và phần còn thiếu. Máy chủ tính lại trước khi lưu. Giữ nguyên căn cứ gốc để tra cứu và lưu các quyết định có người thực hiện, thời điểm và lý do.
- Dùng quyền riêng `inventory.replenishment.create` để lập hồ sơ và `inventory.replenishment.review` cho hồ sơ Quản lý quyết định. Khi đọc cần quyền xem tồn tại nguồn và toàn bộ điểm thuộc hồ sơ. Khi lập hoặc quyết định, kiểm tra thêm quyền thao tác tương ứng tại các điểm đó. Người lập không tự quyết định hồ sơ của mình.
- Phạm vi của hồ sơ giữ theo các điểm tại thời điểm lập, kể cả cửa hàng chưa đủ căn cứ tính. Nếu cửa hàng chuyển sang điểm mới, quyền tại điểm mới không cấp quyền đọc hồ sơ cũ. Điểm cũ còn được hồ sơ tham chiếu nên không thể xóa qua model.
- Hồ sơ bắt đầu ở trạng thái chờ xem xét. Quản lý có thể chấp nhận, giảm lượng theo bước SKU kèm lý do hoặc từ chối kèm lý do. Phần giảm tiếp tục hiển thị là thiếu, không tự phân sang cửa hàng khác. Trước khi chấp nhận hoặc điều chỉnh, khóa xử lý theo nguồn và tính lại trên phạm vi gốc. Nếu đổi căn cứ hiệu lực, thứ tự ưu tiên hoặc hạn mức phân bổ, báo các thay đổi và yêu cầu tính lại thành phiên bản mới. Từ chối có thể thực hiện trên hồ sơ đã cũ. Gửi lại cùng một yêu cầu trả cùng kết quả, quyết định đã ghi không bị ghi đè.
- Chấp nhận đề xuất là ghi nhận quyết định quản lý. Nhân viên có quyền lập điều chuyển thực hiện thao tác riêng để tạo tối đa một phiếu nháp liên kết cho mỗi dòng được chấp nhận có lượng dương. Tái kiểm tra lượng có thể điều chuyển trước khi lập phiếu và dùng quy trình điều chuyển hiện có để duyệt, giữ lô FEFO, xuất và nhận. Số lượng được chấp nhận hoặc có phiếu nháp vẫn là dự kiến. Nếu nhiều hồ sơ cùng dùng một nguồn, phiếu nào hết lượng đủ điều kiện ở bước duyệt phải quay lại đối soát.
- Migration 0030 lưu hồ sơ và liên kết phiếu. API `/api/inventory/replenishment/proposals/` dùng session/CSRF và phân trang. Trên localhost đã áp dụng migration ở môi trường thử, mở **Kho → Xem trước thiếu hụt → Phân bổ theo SKU**, rồi **Lập hồ sơ đề xuất**. Vai trò quản lý xem và quyết định tại **Hồ sơ đề xuất**. Nếu nhận thông báo căn cứ đổi, tài khoản có quyền lập trong phạm vi dùng **Tính lại căn cứ**. Sau khi chấp nhận, dùng **Tạo phiếu nháp** và tra mã phiếu tại **Kho → Điều chuyển**. Cấp hai quyền đề xuất qua mục Quản lý truy cập, cùng quyền xem tồn và phạm vi đã được phân công.

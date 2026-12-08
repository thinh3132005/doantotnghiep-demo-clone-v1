# Nền PO làm nguồn hàng đang về

**Trạng thái:** PR #33, #34 và #35 đã merge vào `main`; PR #35 thêm gửi PO qua email/PDF, phản hồi nhà cung cấp và migration `0013`. Các quyết định bổ sung về phiếu nhận nhiều đợt được người dùng xác nhận ngày 2026-11-17 dưới đây. Không sửa [đặc tả thống nhất](../specs/00-unified-specification.md) v0.73. Ngoại lệ giá và QC vẫn cần triển khai riêng; các mục mở khác của đặc tả 18.2 vẫn giữ nguyên.

## Căn cứ

- Đặc tả mục 6, FR-03, FR-09–10, FR-13–14, mục 8.1, 9, 11 và 18.2.
- [Backlog](../design/05-implementation-backlog.md) mục 2–3; [ma trận quyền](../design/03-access-control-and-qc-design.md) mục 2.1; [hợp đồng dữ liệu](../design/04-data-dictionary-and-logical-contracts.md) mục 2; [nền sổ tồn](../design/18-inventory-stock-ledger-foundation.md).

## Ranh giới nguồn dữ liệu

Kho sở hữu nhà cung cấp, phiên bản bảng giá/hợp đồng, PO và phiếu nhận. PO dùng `sales.Product` và đơn vị cơ sở chung; không tạo danh mục SKU riêng. Hàng nhà cung cấp chỉ dự kiến về kho trung tâm. PO đã duyệt và chưa nhận đủ là nguồn của lượng **đang về** theo SKU tại kho trung tâm; lượng này không nằm trong `StockPosition` theo lô, không tăng `physical` hay `available`. Phiếu nhận đang triển khai đối chiếu PO/chứng từ, ghi lượng thực nhận vào trạng thái cách ly và tính lại lượng còn đang về theo phần thực nhận. Một lô mới không tự thành hàng khả dụng.

## Các cổng đã chốt

1. Nhân viên Mua hàng lập PO theo giá của phiên bản bảng giá/hợp đồng đã được duyệt và còn hiệu lực. SKU, lượng theo bước SKU và giá nguồn phải được lưu ở dòng PO. Không âm thầm dùng giá tự nhập thay cho giá hiệu lực.
2. Quản lý có quyền trên phạm vi mua hàng cấp chuỗi, khác người lập, duyệt PO trước khi phát hành. PO đã duyệt khóa SKU, số lượng và giá mua; hành động duyệt phải có audit.
3. Giá ngoài mức hiệu lực bị chặn cho đến khi có ngoại lệ kèm chứng từ và được Quản lý có quyền khác người lập ngoại lệ duyệt. Không cho người lập tự duyệt.
4. Chỉ PO đã duyệt mới tạo dự kiến hàng về. Đơn mua chưa duyệt, bị từ chối hoặc chưa có giá hiệu lực không được tính vào `incoming`.
5. Nhận hàng, QC và điều chuyển là các luồng riêng; không dùng API lịch sử/số dư hoặc primitive `apply_stock_change` như lệnh nhận hàng công khai.

## Danh mục nhà cung cấp

- Nhân viên có quyền `inventory.purchase.create` trong hồ sơ Mua hàng được xem danh sách/chi tiết, tạo và cập nhật nhà cung cấp. Quyền được kiểm tra ở backend qua `StaffProfileGrant`/`StaffActionGrant`; quyền theo điểm tồn không thay thế quyền mua hàng cấp chuỗi.
- API: `GET/POST /api/inventory/suppliers/` và `GET/PUT /api/inventory/suppliers/<code>/`. Mã nhà cung cấp duy nhất không phân biệt chữ hoa/thường là định danh chống tạo trùng; email, người liên hệ, số điện thoại và địa chỉ là tùy chọn. API chuẩn hóa email, từ chối email sai định dạng và yêu cầu lý do để ghi audit trước/sau.
- Màn quản lý được mở từ tab **Nhà cung cấp** tại `/warehouse/purchase-orders`; PO hiện tại giữ nguyên giao diện và luồng thao tác.
- Các thuộc tính liên hệ là trường tùy chọn của hồ sơ nhà cung cấp. Đặc tả mục 18.2 vẫn để mở bộ trường bắt buộc và cách tham chiếu chứng từ nhà cung cấp; không coi phần này đã chốt các trường đó.

## Quyết định và luồng phiên bản bảng giá (người dùng xác nhận 2026-11-16)

- Quyền lập/gửi duyệt phiên bản giá `inventory.purchase-price.create` phải được gán rõ vào hồ sơ **Mua hàng**; quyền duyệt `inventory.purchase-price.approve` phải gán rõ vào hồ sơ **Quản lý**. Đây là hai action cấp chuỗi riêng, độc lập với `inventory.purchase.create`, `inventory.purchase.approve` và phạm vi điểm tồn; cả hai dùng `StaffProfileGrant`/`StaffActionGrant` và dịch vụ grant/revoke có audit hiện có.
- Người tạo phiên bản không được tự duyệt phiên bản đó. Quyền duyệt PO hoặc quyền quản lý kho trung tâm không mặc nhiên cấp quyền duyệt bảng giá.
- Khoảng hiệu lực gồm cả ngày bắt đầu và kết thúc. Với cùng nhà cung cấp/SKU, phiên bản được duyệt mới không được chồng lấn; ngày bắt đầu của phiên bản kế tiếp phải sau ngày kết thúc phiên bản trước. Ví dụ kết thúc ngày 15 thì bắt đầu ngày 16 hợp lệ. Cùng SKU ở nhà cung cấp khác nhau không xung đột.
- Kiểm tra chồng lấn tại lúc gửi duyệt và kiểm tra lại lúc phê duyệt. Lưu bản nháp được chỉnh sửa; bản đang chờ duyệt/đã duyệt không được sửa. Không tự sửa hoặc vô hiệu hóa giá đã duyệt để giải quyết xung đột. Duyệt được tuần tự hóa theo cặp nhà cung cấp/SKU để hai lượt duyệt đồng thời không cùng vượt qua kiểm tra.
- Chỉ giá ở trạng thái **đã duyệt** và còn hiệu lực tại ngày lập PO mới được chọn. Dòng PO lưu bản sao đơn giá và tham chiếu phiên bản nguồn; phiên bản giá mới không cập nhật giá của PO đã lập hợp lệ. Khi duyệt PO, kiểm tra phiên bản nguồn vẫn đã duyệt và đơn giá snapshot khớp; không từ chối chỉ vì phiên bản nguồn đã hết hạn sau khi PO được lập.
- API: `GET/POST /api/inventory/supplier-price-versions/`, `GET/PUT /api/inventory/supplier-price-versions/<id>/`, và các thao tác `/submit/`, `/approve/`, `/withdraw/`, `/reject/`, `/draft-from-rejected/`. Người có một trong hai action giá có thể xem; mỗi thao tác ghi luôn kiểm tra riêng quyền và trạng thái ở backend.
- Màn hình **Bảng giá** nằm tại `/warehouse/purchase-orders`. Bản giá ghi người lập/thời điểm tạo, người gửi/thời điểm gửi, người duyệt/thời điểm duyệt và người từ chối/thời điểm/lý do; tạo/sửa/gửi/rút/duyệt/từ chối/sao chép bản bị từ chối đều ghi audit trạng thái trước/sau và lý do.
- Phiên bản cũ được tạo trước workflow có thể không lưu được người lập hoặc thời điểm tạo/gửi. Các giá trị đó để trống/hiển thị “Không lưu trong dữ liệu cũ”; không suy đoán người lập từ người duyệt.

## Quyết định bổ sung: vòng đời phê duyệt bảng giá (người dùng xác nhận 2026-11-16)

- Người lập có quyền `inventory.purchase-price.create` chỉ được rút yêu cầu duyệt của chính mình khi phiên bản đang **Chờ duyệt**. Thao tác đưa phiên bản về **Bản nháp**, xóa người/thời điểm gửi hiện hành để có thể gửi lại; audit giữ bản trạng thái và người gửi trước khi rút. Người khác không được rút thay. Phiên bản **Đã duyệt** không thể rút.
- Người có hồ sơ **Quản lý** và quyền `inventory.purchase-price.approve` được từ chối phiên bản đang chờ; lý do từ chối bắt buộc. Phiên bản chuyển sang trạng thái kết thúc **Đã từ chối**, lưu người quyết định, thời điểm và lý do, không bị sửa/ghi đè. Giao diện hiển thị lý do và thông tin audit.
- Người lập không được tự phê duyệt hoặc tự từ chối phiên bản của mình, kể cả khi đồng thời có hồ sơ Mua hàng, hồ sơ Quản lý và quyền duyệt bảng giá. Chỉ một người Quản lý khác có `inventory.purchase-price.approve` mới được quyết định. Nếu cần sửa/hủy yêu cầu đang chờ, người lập dùng chức năng rút yêu cầu duyệt; không sửa trực tiếp trạng thái.
- Người lập phiên bản bị từ chối có thể tạo bản nháp mới từ dữ liệu của phiên bản đó, chỉnh sửa và gửi lại. Mã phiên bản mới phải duy nhất trong cùng nhà cung cấp/SKU theo ràng buộc hiện có; bản bị từ chối được giữ nguyên. Audit của bản nháp mới tham chiếu ID phiên bản bị từ chối.
- Phê duyệt, từ chối và rút đều khóa phiên bản và kiểm tra lại quyền/trạng thái trong cùng giao dịch. Nếu các thao tác cạnh tranh, chỉ thao tác đầu tiên chuyển trạng thái thành công; các thao tác đến sau bị từ chối. Các quy tắc chống chồng lấn, tính bất biến của giá đã duyệt và snapshot giá trên PO không thay đổi.

## Quyết định phạm vi mua hàng cấp chuỗi (người dùng xác nhận 2026-11-14)

- Quyền lập PO `inventory.purchase.create` chỉ có hiệu lực khi được gán rõ vào hồ sơ **Mua hàng**. Quyền duyệt PO `inventory.purchase.approve` chỉ có hiệu lực khi được gán rõ vào hồ sơ **Quản lý**. Hai quyền cấp chuỗi không phụ thuộc `StaffLocationGrant`; chúng tái sử dụng `StaffProfileGrant`, `StaffActionGrant` và dịch vụ cấp/thu hồi có audit hiện có.
- Người lập PO không được tự duyệt, kể cả khi có cả hai hồ sơ và hai quyền. Hồ sơ Quản trị, Quản lý kho trung tâm, cờ `is_staff` hoặc `is_superuser` không tự tạo quyền duyệt PO.
- Quyền xem/thao tác theo điểm của tồn, nhận hàng và QC tiếp tục dùng `StaffLocationGrant` cùng mã thao tác tương ứng. Nhân viên kho trung tâm nhận/QC phải có quyền tại điểm đó; quyền PO cấp chuỗi không cấp quyền nhận/QC.
- API phiên trả `purchase_actions` để điều hướng đến màn PO cho tài khoản được gán quyền; endpoint PO kiểm tra lại quyền phía máy chủ. Việc hiện menu không tạo quyền.

## Thiết kế đã xác nhận và triển khai qua PR #35: gửi PO nhà cung cấp qua email và PDF (2026-11-16)

- FR-13/D-18/D-19 yêu cầu Quản lý có quyền duyệt PO trước khi phát hành, nhưng đặc tả v0.73 không định nghĩa kênh phát hành, nội dung PDF, gửi lại email hoặc ghi nhận xác nhận nhà cung cấp. Email kèm PDF là thiết kế bổ sung này; không cập nhật đặc tả chung.
- Quyền cấp chuỗi riêng `inventory.purchase.send` được gán cho hồ sơ **Mua hàng** qua `StaffProfileGrant`/`StaffActionGrant`, độc lập quyền lập/duyệt PO và quyền theo điểm tồn. Không cấp quyền này ngầm qua quyền duyệt PO hoặc quản lý kho trung tâm. Backend vẫn kiểm tra quyền mỗi lần xem/gửi/ghi phản hồi.
- Chỉ PO **đã duyệt** mới xuất PDF hoặc gửi email. Nhân viên có quyền gửi xác nhận email nhà cung cấp hợp lệ; email nhận được lưu snapshot trên từng lần gửi. Gửi PO không đổi trạng thái duyệt PO, dòng hàng/giá snapshot, tồn, số dư hay sổ giao dịch.
- Ngày giao yêu cầu và ghi chú của người mua được lưu trên PO trước khi duyệt và khóa cùng PO đã duyệt. Phản hồi nhà cung cấp là bản ghi riêng, chỉ thêm, gồm nội dung phản hồi, ngày giao nhà cung cấp xác nhận (nếu có), người ghi nhận và thời điểm; không sửa PO đã duyệt.
- PDF lấy mã PO, ngày lập/duyệt, thông tin bên đặt hàng, nhà cung cấp, mã và tên SKU, đơn vị, lượng, đơn giá snapshot, thành tiền, tổng, kho nhận/địa chỉ, ngày giao yêu cầu và ghi chú. Giá không được tra lại từ phiên bản bảng giá hiện thời. Tiền hiển thị bằng VND.
- Địa chỉ kho nhận được lấy từ `StockLocation.address`, có thể dùng `PO_DESTINATION_ADDRESS` cho cấu hình localhost. Tên và địa chỉ bên đặt hàng lấy từ `PO_BUYER_NAME`/`PO_BUYER_ADDRESS`; điện thoại và mã số thuế là tùy chọn (`PO_BUYER_PHONE`, `PO_BUYER_TAX_CODE`). `PO_BUYER_EMAIL` được hiển thị nếu có và cũng có thể làm người gửi mặc định; nếu bỏ trống thì phải cấu hình `DEFAULT_FROM_EMAIL`. Thiếu tên/địa chỉ bên đặt hàng, địa chỉ kho hoặc địa chỉ người gửi thì thao tác tương ứng báo lỗi rõ ràng; không dùng dữ liệu pháp nhân giả.
- Mỗi lần gửi có bản ghi riêng gồm người gửi, thời điểm, email nhận, trạng thái, mã thư, hash PDF và chi tiết lỗi. Trạng thái gửi tách khỏi trạng thái duyệt PO. Lần gửi đang chạy, đã thành công hoặc kết quả chưa xác định chặn gửi trùng; chỉ lần thất bại xác định được mới cho thử lại. Lỗi timeout/mất kết nối có thể xảy ra sau khi phía nhận đã nhận thư nên được đánh dấu **Chưa xác định**, cần đối soát thủ công trước khi thao tác gửi khác.
- Trong `DJANGO_DEBUG=1`, Django dùng file email backend và lưu thư RFC822 vào tệp `.log` tại `.local_emails/`; không mở SMTP hoặc gửi thư thật. Kiểm thử dùng backend trong bộ nhớ và xác minh cả tệp email cục bộ. Production có thể cấu hình SMTP bằng biến môi trường; không commit thông tin đăng nhập/API key.
- Backend dùng ReportLab và DejaVu Sans/DejaVu Sans Bold (kèm giấy phép); font có thể thay bằng đường dẫn `PO_PDF_FONT_PATH`/`PO_PDF_FONT_BOLD_PATH`. API: `GET /api/inventory/purchase-orders/<code>/`, `GET /api/inventory/purchase-orders/<code>/pdf/`, `POST /api/inventory/purchase-orders/<code>/send/`, `POST /api/inventory/purchase-orders/<code>/supplier-responses/`.
- Trên giao diện mua hàng, PO hiển thị thông tin nhà cung cấp, trạng thái/lịch sử gửi, PDF, phản hồi và ngày giao xác nhận. Nút gửi/thử lại hiện theo quyền và trạng thái; backend là cổng bảo vệ cuối cùng.
- Cấu hình công ty thật, người gửi email và địa chỉ kho hiện chưa có trong `.env` localhost. Cần khai báo `PO_BUYER_NAME`, `PO_BUYER_ADDRESS`, `PO_DESTINATION_ADDRESS` cùng `DEFAULT_FROM_EMAIL` hoặc `PO_BUYER_EMAIL` trước khi gửi PDF/email thành công; không thay bằng dữ liệu doanh nghiệp tưởng tượng.

## Quyết định bổ sung: nhận hàng theo nhiều đợt (2026-11-17)

- Mỗi phiếu nhận phải tham chiếu PO đã duyệt tại kho trung tâm, nhà cung cấp của PO, số chứng từ giao hàng, ngày giao và số lượng thực nhận. Tệp đính kèm chứng từ là tùy chọn trong MVP. Không chấp nhận PO chưa duyệt hoặc giao vào điểm cửa hàng.
- Mỗi dòng chứng từ phải ghi số lượng nhà cung cấp khai báo cho SKU tương ứng; phiếu nhận lưu riêng số lượng thực nhận và sai lệch giữa hai số. Sai lệch được giữ để đối soát theo từng đợt, không tự kết luận QC hoặc sửa PO đã duyệt.
- Một SKU có thể có nhiều dòng lô trong cùng phiếu nhận; từng dòng giữ lượng chứng từ, lượng thực nhận, mã lô/hạn dùng riêng. Giới hạn PO được kiểm tra trên tổng thực nhận của tất cả dòng cùng SKU và các phiếu trước đó.
- Cho phép nhiều phiếu nhận cho một PO. Tổng lượng thực nhận của mỗi SKU không vượt lượng PO đã duyệt; phần còn lại tiếp tục là lượng đang về, không tự đóng PO khi giao thiếu. Cần khóa/kiểm tra lượng còn lại trong giao dịch để chống hai đợt nhận đồng thời vượt PO.
- Hàng thực nhận tăng tồn vật lý tại kho trung tâm nhưng toàn bộ ở trạng thái cách ly chờ QC; không tăng tồn khả dụng. Mỗi dòng nhận tạo định danh lô nội bộ riêng, kể cả khi mã lô ngoài giống đợt trước. Thiếu mã lô hoặc hạn dùng cần quản lý không được tự tạo giá trị giả hay giải phóng.
- Quyền nhận theo điểm tồn dùng cơ chế `StaffProfileGrant`, `StaffActionGrant`, `StaffLocationGrant` hiện có; quyền mua hàng cấp chuỗi không tự cấp quyền nhận hàng. Người nhận không được sửa giá, SKU, lượng PO đã duyệt.
- Người phụ trách Kho đã xác nhận checklist và nguyên tắc giải phóng QC ngày 2026-11-21; giá trị ngưỡng theo SKU/nhóm vẫn phải cấu hình. Phiếu nhận không tự động đánh dấu đạt QC; xem `QC_DECISIONS.md`.

## Lát triển khai dự kiến

1. Model và ràng buộc cho nhà cung cấp, phiên bản giá/hợp đồng, PO và dòng PO; không lưu giá trị tham số mặc định mang ý nghĩa nghiệp vụ. Thiết kế quy tắc sửa/khóa dữ liệu sau duyệt và audit.
2. Dịch vụ và API cho lập PO, xem PO, duyệt/từ chối theo quyền; frontend khu Kho cho các tác vụ tương ứng. Cần phân biệt hồ sơ Mua hàng và Quản lý, mã thao tác, phạm vi mua hàng cấp chuỗi và người lập khác người duyệt.
3. Từ PO đã duyệt, tính lượng đang về theo SKU tại kho trung tâm và hiển thị riêng với tồn thực tế/khả dụng; kiểm tra quyền đọc theo phạm vi. Chỉ trừ lượng đang về khi có chứng từ nhận/xử lý trong luồng nhận hàng. Không sửa `StockPosition` để chứa hàng chưa nhận.
4. Nối phiếu nhận/đợt giao và đối chiếu PO/chứng từ theo quyết định 2026-11-17; QC/giải phóng là giai đoạn riêng sau khi chốt các tiêu chí còn mở.

## Phần còn thiếu của quy trình đầy đủ

- Ngoại lệ mua giá ngoài bảng giá/hợp đồng hiệu lực có chứng từ và người duyệt khác người yêu cầu chưa triển khai. Thiếu giá nguồn hợp lệ thì không thể lập PO; không nhập giá tùy ý từ trình duyệt.
- Nhà cung cấp đã có CRUD, nhưng chống trùng dựa trên mã định danh; quy tắc xác định trùng theo tên/đăng ký kinh doanh chưa được đặc tả.
- Hồ sơ nhà cung cấp và ngoại lệ giá mua còn mở. Cấu hình khởi đầu QC đã được người dùng chốt trong `QC_DECISIONS.md`: ngưỡng 60/90 ngày theo loại hàng đã xác minh, giờ Việt Nam, 10 MiB/tệp, 365 ngày sau đóng hồ sơ, bắt buộc số/ngày và tệp chứng từ giao hàng. Các giá trị lưu qua cấu hình; thời hạn chứng từ có nghĩa vụ riêng vẫn cần căn cứ của nhóm, thiếu thời hạn riêng thì giữ tệp. Localhost chỉ xem trước, không tự xóa bằng chứng.
- Nếu một bản giá đang chờ duyệt trở thành xung đột vì một lượt duyệt đồng thời khác hoàn tất trước, lượt duyệt bị chặn và bản vẫn chờ xử lý. Người lập có thể rút yêu cầu về nháp hoặc quản lý có thể từ chối với lý do; sau đó người lập tạo bản nháp mới với khoảng hiệu lực phù hợp.
- API/màn nhận hàng và API/màn xem tồn tính lượng còn đang về tại kho trung tâm từ PO đã duyệt trừ tổng thực nhận; con số này tách khỏi số dư vật lý và không gắn giả vào lô. Luồng QC/đối soát theo lô đã có nền cục bộ trên worktree receiving, chưa merge; chỉ giải phóng khi cấu hình và các cổng kiểm soát đầy đủ.

Không đánh dấu luồng PO, nhận hàng hoặc `incoming` là hoàn thành cho đến khi có model/dịch vụ/API/giao diện và kiểm thử nghiệp vụ/quyền phù hợp.

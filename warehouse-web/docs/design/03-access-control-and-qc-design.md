# 03 — Ma trận quyền và thiết kế nhận hàng/QC

**Trạng thái:** Ma trận hồ sơ quyền, thao tác, phạm vi điểm phụ trách và ánh xạ thẩm quyền duyệt tại mục 2 đã được xác nhận làm baseline thiết kế ngày 28/10/2026. Checklist QC chi tiết vẫn mở.  
**Nguồn chuẩn:** [Đặc tả thống nhất v0.74](../specs/00-unified-specification.md).

Tài liệu cụ thể hóa nhiệm vụ vai trò, phạm vi điểm phụ trách, phân tách người lập/người duyệt và cổng nhận hàng/QC. Nhóm xác nhận gom các nhiệm vụ nội bộ thành hồ sơ quyền gọn; tài khoản được gán hồ sơ quyền và phạm vi kho/cửa hàng theo phân công. Các quy tắc quyền và phê duyệt tại mục 2 là quyết định thiết kế được xác nhận ngày 28/10/2026 để cụ thể hóa mục 18.2; không thay đổi vai trò/nghiệp vụ nguồn. Các nội dung khác còn yêu cầu thiết kế chi tiết được giữ mở.

**Ranh giới:** tài liệu này quy định QC hàng nhà cung cấp tại kho trung tâm và nguyên tắc quyền nội bộ. Trả hàng tại quầy được thiết kế theo hợp đồng Bán hàng–Kho.

## 1. Quy ước phân quyền

1. Web Bán hàng và Web Quản lý kho áp dụng quyền theo chức năng và điểm phụ trách. Trang tổng quan Admin chỉ đọc theo quyền/phạm vi; mục quản lý tài khoản/phân quyền trong Admin dành cho Quản trị viên. Phê duyệt nằm trong khu nghiệp vụ tương ứng; không mặc định mọi nhân viên có quyền toàn hệ thống. (FR-25, D-43–D-44.)
2. Quyền được xét theo tổ hợp **tài khoản cá nhân – hồ sơ quyền – thao tác – phạm vi điểm phụ trách**. Một hồ sơ quyền có thể gán cho nhiều tài khoản; phạm vi dữ liệu được gán riêng cho từng tài khoản. Không dùng chung tài khoản giữa nhiều người. (FR-02, FR-12, FR-25, mục 18.2.)
3. Các hồ sơ quyền là cách gom nhiệm vụ của các vai trò tại mục 4.3, không làm mất thao tác chuyên biệt. Với hồ sơ Vận hành tại điểm, quyền thao tác cụ thể được cấp theo nhiệm vụ được giao; không mặc định mọi nhân viên tại điểm có toàn bộ quyền kho và cửa hàng.
4. Phân tách quyền lập và duyệt là ràng buộc; hồ sơ Quản lý và phạm vi chịu trách nhiệm duyệt được ánh xạ tại mục 2.1. (FR-13–14, mục 8.1, D-18–D-20, mục 14, mục 18.2; xác nhận nhóm ngày 28/10/2026.)

## 2. Ma trận vai trò và phạm vi

| Hồ sơ quyền | Nhiệm vụ/thao tác cốt lõi đã xác nhận | Phạm vi dữ liệu | Ranh giới kiểm soát |
|---|---|---|---|
| Quản trị | Quản lý tài khoản, quyền và cấu hình. | Theo quyền quản trị. | Quyền nghiệp vụ phải được cấp theo trách nhiệm. |
| Quản lý | Theo dõi tồn, kiểm kê, tiếp nhận và xử lý đề xuất ở điểm được giao; quản lý chuỗi có thể theo dõi nhiều kho/cửa hàng và duyệt đề xuất nhập/điều chuyển theo nhiệm vụ. | Một hoặc nhiều kho/cửa hàng được phân công. Quản lý kho tổng và quản lý từng kho dùng cùng hồ sơ quyền nhưng được gán phạm vi tương ứng. | Các quyền duyệt được phân theo từng nghiệp vụ tại bảng 2.1; không có quyền duyệt chung ngoài các quyền đã liệt kê. Quyền xem audit toàn hệ thống cần phạm vi toàn chuỗi. |
| Mua hàng | Quản lý bảng giá/hợp đồng nhà cung cấp đã duyệt; lập/ghi nhận PO theo giá hiệu lực; phối hợp nhà cung cấp và theo dõi hàng đang về. | Nghiệp vụ mua hàng thuộc phạm vi chuỗi/điểm được giao. | Tách người lập và người duyệt PO; người mua không sửa giá/điều khoản hồi tố hoặc tự duyệt ngoại lệ giá. |
| Vận hành tại điểm | Thao tác Kho theo nhiệm vụ. Tại cửa hàng, lập, hoàn tất giao dịch, ghi nhận thanh toán và xử lý trả theo quyền. | Điểm được gán. | Chỉ có thao tác được cấp. Nhân viên nhận hàng không sửa giá PO hoặc tự duyệt QC. |
| Kiểm tra chất lượng (QC) | Ghi checklist/bằng chứng; giải phóng lô đạt điều kiện hoặc cách ly/từ chối theo quyền được cấp; gửi yêu cầu ngoại lệ khi cần. | Điểm nhận/QC được giao, mặc định là kho trung tâm đối với hàng nhà cung cấp. | Tách quyền với nhận hàng khi có thể. Người yêu cầu ngoại lệ không tự duyệt; người duyệt ngoại lệ phải là người có quyền khác. |

Một tài khoản được gán hồ sơ quyền và phạm vi điểm theo phân công cá nhân; cùng một hồ sơ có thể được gán cho nhiều nhân viên với phạm vi khác nhau. Việc một người kiêm nhiệm nhiều hồ sơ chỉ áp dụng khi không vi phạm nguyên tắc tách người lập/người duyệt và các kiểm soát tại bảng 2.1. Ma trận này gom hồ sơ quyền, không gộp hoặc bỏ nhiệm vụ chuyên biệt tại mục 4.3.  
Căn cứ nhiệm vụ và quyền: mục 4.3; FR-02, FR-12–14, FR-22, FR-24–25; mục 14; D-03, D-18–D-20, D-38, D-40, D-43.

### 2.1. Ma trận các quyết định duyệt

| Nghiệp vụ duyệt | Người yêu cầu/lập | Người quyết định | Phân tách và phạm vi đã chốt | Căn cứ |
|---|---|---|---|---|
| Đề xuất điều chuyển/mua bổ sung | Người dùng hoặc hệ thống lập đề xuất | Quản lý chuỗi trong phạm vi được giao; được chấp nhận, điều chỉnh hoặc từ chối đề xuất. | Hệ thống không tự duyệt và không tự phát hành PO. Quản lý chỉ thao tác trên các kho/cửa hàng thuộc phạm vi. | FR-09–10, mục 4.3, D-04, D-18, xác nhận 28/10/2026 |
| PO | Nhân viên Mua hàng lập/ghi nhận theo giá hiệu lực | Quản lý có quyền trên phạm vi mua hàng của chuỗi duyệt PO trước khi phát hành. | Người lập không tự duyệt PO của mình; PO chỉ được khóa SKU, số lượng và giá sau khi duyệt. Không đặt ngưỡng giá trị riêng trong baseline này. | FR-13, mục 4.3, D-18, xác nhận 28/10/2026 |
| Giá mua ngoài bảng giá/hợp đồng hiệu lực | Người có nhu cầu lập ngoại lệ kèm chứng từ | Quản lý chuỗi có quyền trên phạm vi mua hàng, khác người lập ngoại lệ. | Người lập ngoại lệ không tự duyệt; phải có chứng từ và lưu audit. | FR-13, mục 8.1, D-19, xác nhận 28/10/2026 |
| Giải phóng QC lô đạt điều kiện | Nhân viên QC hoàn thành checklist/yêu cầu giải phóng | Nhân viên có hồ sơ QC tại điểm nhận. | Chỉ giải phóng khi checklist đầy đủ, điều kiện QC và ngưỡng hạn dùng đạt; tách người nhận hàng với QC khi có thể. | FR-14, mục 8.1, D-20, D-39, xác nhận 28/10/2026 |
| Ngoại lệ lô dưới ngưỡng hạn sử dụng | Người dùng gửi yêu cầu có lý do | Quản lý có phạm vi tại kho trung tâm, khác người yêu cầu. | Người tạo không tự duyệt; yêu cầu, lý do, người yêu cầu/người duyệt và quyết định phải audit. | FR-14, FR-24, mục 8.1, D-20, D-38–D-39, xác nhận 28/10/2026 |
| Trả và hoàn tiền tại quầy | Nhân viên có quyền tại cửa hàng lập hồ sơ trả. | Quyền quyết định theo thiết kế chi tiết. | Lưu liên kết giao dịch gốc và audit. | FR-22, FR-24, mục 18 |
| Xem audit | Không áp dụng | Quản lý được phân quyền xem audit trong phạm vi của mình; quản lý có phạm vi toàn chuỗi xem toàn hệ thống. | Nhân viên chỉ xem audit thuộc kho/cửa hàng được phân công. Nhật ký không được sửa/xóa qua ứng dụng. | FR-24, mục 14, D-38, xác nhận 28/10/2026 |

Căn cứ: FR-10, FR-13–14, FR-22, FR-24, mục 8.1, mục 14, D-03, D-18–D-20, D-38–D-40.

### 2.2. Phạm vi điểm phụ trách và kiểm soát dùng chung

- Nhân viên chỉ xem/thao tác dữ liệu trong phạm vi được phân quyền; đăng nhập ứng dụng nội bộ hoặc thấy một đường dẫn không tạo thêm quyền xuyên kho. Trang tổng quan Admin không chứa nút duyệt nghiệp vụ; người có quyền duyệt mở hồ sơ trong khu Bán hàng/Kho và vẫn chịu kiểm tra quyền tại backend. (FR-12, FR-25, D-44, mục 14.)
- Quản lý được phân quyền có thể xem nhật ký toàn hệ thống; nhân viên chỉ xem nhật ký điểm mình phụ trách. Nhật ký không được sửa/xóa qua ứng dụng và không ghi mật khẩu, OTP hoặc bí mật xác thực. (FR-24, mục 14, D-38.)
- Mọi thao tác quan trọng thay đổi tồn, đơn/thanh toán, phê duyệt, QC, quyền hoặc cấu hình nghiệp vụ phải ghi tác nhân, thời điểm, hành động, đối tượng/mã giao dịch, giá trị trước/sau, lý do và người yêu cầu/người quyết định nếu có. (FR-24, mục 14.)
- Quản trị viên được giao quản lý tài khoản, gán/thu hồi hồ sơ quyền và phạm vi kho/cửa hàng theo phân công; một tài khoản có thể được gán một hoặc nhiều điểm. Thay đổi phân quyền phải được ghi audit. Phân công nhân sự cụ thể là dữ liệu cấu hình khi triển khai, không phải vai trò mới. (FR-02, FR-24–25, mục 4.3, D-38, D-43; xác nhận 28/10/2026.)

## 3. Luồng nhận hàng và QC

### 3.1. Trình tự nghiệp vụ

| Bước | Người/miền chịu trách nhiệm | Xử lý và cổng kiểm soát | Trạng thái tồn/kết quả | Căn cứ |
|---|---|---|---|---|
| 1. Chuẩn bị đợt giao | Kho / mua hàng | Lấy PO đã duyệt, tạo đợt giao dự kiến tại kho trung tâm. Tham chiếu PO và chứng từ liên quan. | Chưa tăng tồn. | FR-13–14, mục 8.1, D-04, D-18–D-19 |
| 2. Ghi nhận hàng đến | Nhân viên nhận hàng trung tâm | Ghi SKU, số lượng thực tế, lô/hạn sử dụng, tham chiếu chứng từ; quét mã khi hỗ trợ, nếu không nhập vào trường có kiểm soát và đính kèm bằng chứng cần thiết. | Hàng nhận ở trạng thái chờ kiểm tra/cách ly; chưa khả dụng. | FR-13–14, mục 8.1, D-18, D-20 |
| 3. Đối chiếu | Hệ thống Kho; nhân viên xử lý theo quyền | So thực nhận với PO đã duyệt và mức giá hiệu lực; phát hiện SKU/giá/chứng từ/lô/hạn/dữ liệu thiếu hoặc sai lệch số lượng. | Phần liên quan có sai lệch tiếp tục chờ xử lý/cách ly; không sửa hồi tố PO hoặc giá. | FR-13–14, mục 8.1, D-18–D-19 |
| 4. Checklist theo lô | Nhân viên QC | Hoàn thành checklist; lưu ảnh/kết quả quét khi áp dụng; hệ thống so hạn còn lại với ngưỡng SKU/nhóm. Thiếu trường bắt buộc thì không gửi được yêu cầu giải phóng. | Chờ quyết định giải phóng hoặc cách ly/từ chối; chưa khả dụng. | FR-14, mục 8.1, D-20, D-39 |
| 5. Quyết định QC | Người có quyền QC; người có quyền duyệt ngoại lệ khi cần | Lượng đạt checklist và ngưỡng có thể được giải phóng. Lô dưới ngưỡng chỉ được giải phóng sau ngoại lệ có lý do được người có quyền khác duyệt. | Chỉ lượng được giải phóng mới tăng tồn khả dụng trung tâm và đủ điều kiện điều chuyển. | FR-14, mục 8.1, D-20, D-38–D-39 |
| 6. Lưu dấu vết | Kho / audit | Ghi người nhận, người QC, người yêu cầu/duyệt ngoại lệ, lý do, quyết định, thời điểm, trước/sau và tham chiếu chứng từ phù hợp. | Sổ giao dịch/audit truy vết được; không sửa/xóa nhật ký qua ứng dụng. | FR-04, FR-24, mục 14, D-18, D-38 |

Nhận hàng nhà cung cấp bắt buộc tại kho trung tâm; không nhập thẳng vào cửa hàng. Từ khi nhận đến khi giải phóng QC, hàng không được coi là khả dụng để bán hay điều chuyển. Căn cứ: mục 4.1, FR-13–14, mục 8.1, D-04, D-18, D-20.

### 3.2. Nội dung checklist QC được đặc tả

Mỗi lô phải hoàn thành checklist điện tử gồm các hạng mục sau. Hạng mục “nhãn” và “chứng từ áp dụng” được nêu tại mục 8.1; không tự mở rộng thành phép thử hoặc tiêu chí chất lượng mới.

| Hạng mục | Yêu cầu hiện hành | Nội dung còn cần nhóm xác nhận |
|---|---|---|
| SKU/mặt hàng | Đối chiếu đúng SKU/mặt hàng với dữ liệu nhận/PO. | Cách biểu diễn trường hợp mã hàng không quét được đã nêu là nhập có kiểm soát; quy tắc so khớp thủ công cụ thể cần xác định. |
| Số lượng | Đối chiếu lượng thực nhận với PO; thiếu/vượt là sai lệch phải xử lý, không âm thầm ghi nhận. | Cách ghi lượng giao nhiều lần hoặc chênh lệch theo phần/lô cần chốt trong thiết kế. |
| Bao bì/niêm phong và tình trạng nhìn thấy được | Ghi nhận kiểm tra theo lô; không dùng AI hoặc kiểm nghiệm phòng thí nghiệm để thay kết luận QC. | Tiêu chí đạt/không đạt cụ thể, thuật ngữ tình trạng và bằng chứng cần chốt. **[CẦN XÁC NHẬN]** |
| Nhãn | Kiểm tra nhãn theo quy trình nhận hàng/QC. | Trường nhãn nào bắt buộc, cách xử lý nhãn thiếu/sai chưa được chỉ rõ. **[CẦN XÁC NHẬN]** |
| Mã lô | Ghi nhận mã lô cho từng lô nhận. | Chuẩn/độ dài/định dạng mã và xử lý mã không rõ cần chốt. **[CẦN XÁC NHẬN]** |
| Hạn sử dụng | Ghi ngày hết hạn; so sánh hạn còn lại với ngưỡng tối thiểu được cấu hình theo SKU/nhóm hàng. | Giá trị ngưỡng cụ thể và quy tắc áp dụng khi thiếu/không đọc được hạn cần chốt. **[CẦN XÁC NHẬN]** |
| Chứng từ áp dụng | Ghi tham chiếu chứng từ giao hàng/hóa đơn nhà cung cấp để so với PO. | Loại chứng từ, trường tham chiếu và trường hợp chứng từ không áp dụng cần chốt; không giả định tích hợp xác minh điện tử. **[CẦN XÁC NHẬN]** |
| Ảnh hoặc kết quả quét | Lưu khi áp dụng. | Điều kiện nào bắt buộc ảnh/quét và bằng chứng tối thiểu cần nhóm xác nhận. **[CẦN XÁC NHẬN]** |

Căn cứ checklist: FR-13–14, mục 8.1, D-18–D-20, D-39, mục 18.2.

### 3.3. Kết quả QC và xử lý ngoại lệ

| Kết quả | Điều kiện | Tác động |
|---|---|---|
| Đủ điều kiện giải phóng | Checklist đầy đủ; hạng mục đạt; hạn còn lại đạt ngưỡng. | Người có quyền QC giải phóng lượng đạt; chỉ sau đó tăng tồn khả dụng. |
| Cách ly/chờ xử lý | Có dữ liệu bắt buộc thiếu/chưa rõ, sai lệch PO, vấn đề chất lượng hoặc hạn còn lại dưới ngưỡng chưa có ngoại lệ duyệt. | Không tăng tồn khả dụng; phần hàng liên quan tiếp tục cách ly/chờ xử lý. |
| Từ chối | Hàng không đạt/không xác minh được theo quyết định có quyền. | Không tăng tồn khả dụng; lưu quyết định và bằng chứng theo quy trình. |
| Giải phóng theo ngoại lệ hạn dùng | Checklist các phần bắt buộc đã hoàn tất; lô dưới ngưỡng có lý do và được quản lý/người có quyền khác duyệt. | Chỉ lượng nằm trong quyết định ngoại lệ được giải phóng; người yêu cầu không tự duyệt; audit yêu cầu và quyết định. |

Phê duyệt ngoại lệ dưới ngưỡng không thay thế checklist QC còn thiếu hoặc bỏ qua sai lệch chưa xử lý; chỉ lượng có checklist đầy đủ, đạt các điều kiện khác và đạt ngưỡng hoặc có ngoại lệ được duyệt mới được giải phóng. Căn cứ: FR-14, mục 8.1, D-20, D-38–D-39.

### 3.4. Chứng từ, audit và bằng chứng

- PO đã duyệt và bảng giá/hợp đồng hiệu lực là nguồn đối chiếu giá; người nhận không sửa giá/điều khoản đã duyệt. Sai lệch giá cần ngoại lệ có chứng từ và người khác duyệt. (FR-13, mục 8.1, D-18–D-19.)
- Phiếu nhận giữ tham chiếu PO và chứng từ giao hàng/hóa đơn nhà cung cấp. Tên/loại chứng từ, số hiệu, trường bắt buộc, cách đính kèm và cách xử lý trường hợp nhà cung cấp giao nhiều lần cần xác định. **[CẦN XÁC NHẬN]** (FR-13, mục 8.1, mục 18.2.)
- Audit ngoại lệ QC ghi lý do, quyết định duyệt/từ chối, người yêu cầu/người duyệt và thời điểm; mọi thay đổi liên quan theo FR-24 giữ giá trị trước/sau và tham chiếu. (FR-14, FR-24, D-20, D-38–D-39.)
- Quy trình kiểm soát dữ liệu/bằng chứng không chứng minh tuyệt đối sự thật vật lý. Kiểm nghiệm phòng thí nghiệm ngoài MVP; không dùng AI thay kết luận QC. (Mục 8.1, D-18, D-20.)

## 4. Các điểm cần nhóm hoàn thiện

### 4.1. Cấu hình và nội dung còn mở

1. Phân công tài khoản nhân sự cụ thể theo danh sách kho/cửa hàng thực tế và thiết lập cấp/thu hồi phân quyền khi thay đổi nhiệm vụ; quy tắc hồ sơ quyền, người quản lý cấp quyền và phạm vi đã chốt tại mục 2.2. Đây là dữ liệu/cấu hình triển khai. (FR-02, FR-12, FR-24–25, mục 18.2.)
2. Xác định checklist QC chi tiết, trường bắt buộc, tiêu chí đạt/không đạt và các điều kiện lưu ảnh/quét; giữ nguyên tập hạng mục đã nêu trong FR-14, mục 8.1 và D-20. **[CẦN XÁC NHẬN]** (mục 18.2.)
3. Chốt giá trị ngưỡng hạn dùng theo SKU/nhóm hàng và quy tắc xử lý ngày hạn thiếu/không rõ. **[CẦN XÁC NHẬN]** (FR-14, D-39, mục 18.2.)
4. Chốt tham chiếu chứng từ nhà cung cấp và trường hồ sơ/kiểm tra dữ liệu bắt buộc có liên quan. **[CẦN XÁC NHẬN]** (FR-13, mục 8.1, mục 18.2.)

### 4.2. Truy vết

| Thành phần thiết kế | Truy vết đặc tả |
|---|---|
| Hồ sơ quyền gọn, thao tác cốt lõi và phạm vi theo điểm (xác nhận 28/10/2026) | Mục 4.3, FR-02, FR-12, FR-25, mục 18.2; xác nhận nhóm ngày 28/10/2026 |
| Nhiệm vụ từng vai trò nội bộ | Mục 4.3 |
| Tách quyền mua/duyệt/nhận/QC | FR-13–14, mục 8.1, mục 14, D-18–D-20 |
| Checklist và điều kiện giải phóng theo lô | FR-14, mục 8.1, D-20, D-39 |
| Ngoại lệ hạn sử dụng, duyệt khác người yêu cầu | FR-14, FR-24, D-20, D-38–D-39 |
| PO, chứng từ và sai lệch giá/nhận hàng | FR-13, mục 8.1, D-18–D-19 |
| Audit và giới hạn xem nhật ký | FR-24, mục 14, D-38, D-40 |
| Gán tài khoản vào hồ sơ quyền/điểm cụ thể; checklist, ngưỡng QC và chứng từ nhà cung cấp | Mục 18.2; quy tắc hồ sơ quyền và phạm vi tại mục 2 đã được xác nhận ngày 28/10/2026 |

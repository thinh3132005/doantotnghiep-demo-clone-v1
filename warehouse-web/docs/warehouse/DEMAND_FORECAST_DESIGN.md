# Dự báo nhu cầu theo SKU và cửa hàng

**Trạng thái:** Đã đánh giá baseline và hai mô hình thống kê trên M5. Trung bình 28 ngày được dùng cho lát thử nghiệm FR-08 trên dữ liệu giả lập. Căn cứ đặc tả v0.73, FR-08–11, D-05, D-37 và mục 10–11, 18.2.

## Nguồn dữ liệu

| Ứng viên | Độ phù hợp | Điều cần kiểm tra |
|---|---|---|
| [Favorita Store Sales](https://www.kaggle.com/competitions/store-sales-time-series-forecasting/data), nguồn dự kiến trong đặc tả | Có ngày, cửa hàng và doanh số theo `family`. Phù hợp cho thử nghiệm cấp nhóm hàng, thiếu mã sản phẩm riêng cho dự báo cấp SKU. | Dữ liệu tải xuống theo điều lệ cuộc thi. Không ánh xạ `family` thành SKU để báo cáo kết quả FR-08. |
| [M5 Forecasting Accuracy](https://www.kaggle.com/c/m5-forecasting-accuracy/data?select=sales_train_validation.csv) | Có lượng bán theo ngày, sản phẩm và cửa hàng. Ban tổ chức công bố lịch sử qua `d_1941`. Có thể tự cắt các đợt đánh giá 30 ngày trong lịch sử dù kỳ thi dùng 28 ngày. | Ưu tiên xác minh điều kiện dùng trong đồ án và kiểm tra tệp từ [ban tổ chức](https://github.com/Mcompetitions/M5-methods). Dữ liệu bán lẻ nước ngoài và lượng bán quan sát có giới hạn khi suy ra nhu cầu thực. |
| [Favorita Grocery Sales](https://www.kaggle.com/competitions/favorita-grocery-sales-forecasting/rules), cuộc thi khác của Favorita | Có khả năng dùng ở cấp mặt hàng–cửa hàng–ngày. [Bài mô tả của đội thắng](https://www.kaggle.com/c/favorita-grocery-sales-forecasting/discussion/47582) dùng khóa cửa hàng và mặt hàng. | Cần xác minh tệp, điều lệ, ý nghĩa ngày thiếu và lượng âm do trả hàng. |

Khuyến nghị khảo sát tệp M5 trước. Nếu nhóm dùng nguồn khác, giữ phương án đã chốt: dữ liệu công khai để đánh giá dự báo và dữ liệu vận hành mô phỏng có nhãn riêng để demo Kho. Không đưa tệp nguồn vào Git trước khi xác minh quyền sử dụng và phân phối.

Bài [tổng kết của ban tổ chức M5, mục 2.6](https://researchportal.bath.ac.uk/files/233855891/IJF_2022_M5_Conclusions_post_print_.pdf#page=4) mô tả dữ liệu M-competitions có thể tải để tái lập và nghiên cứu thêm. Thử nghiệm dùng [bản lưu Zenodo 12636070](https://zenodo.org/records/12636070) và checksum do bản lưu công bố. Tệp gốc và tệp chuẩn hóa lưu ngoài Git. Phạm vi khảo sát là nghiên cứu đồ án. Điều kiện chia sẻ lại hoặc sử dụng ngoài phạm vi này cần xem riêng.

## Chuẩn đầu vào và đầu ra đề xuất

- Chuỗi đánh giá tối thiểu gồm `sku_ref`, `store_ref`, `date`, `quantity_sold`, nguồn và phiên bản dữ liệu. Giữ mã bộ dữ liệu công khai riêng với mã Product/Store vận hành. Phân biệt ngày quan sát không bán và ngày thiếu dữ liệu. Ghi riêng giới hạn khuyến mãi, hết hàng hoặc trả hàng nếu dữ liệu không đủ.
- Khi có dữ liệu Bán hàng thật, nhãn bán theo ngày dùng các dòng đơn giao thành công. Trả hàng theo dõi riêng. Không gộp đơn hủy, đang giao hay thất bại vào doanh số hoàn tất. Kho trung tâm là điểm phân phối, nhu cầu bổ sung được suy ra từ cửa hàng.
- Mỗi lần dự báo lưu ngày chốt dữ liệu, nguồn/phiên bản, mã mô hình, phạm vi lịch sử và trạng thái chất lượng. Kết quả có 30 ngày từ sau ngày chốt và tổng 7/14/30. Chuỗi thiếu lịch sử cần nhãn chất lượng và phương án xử lý riêng.

## Đợt đánh giá đầu tiên đề xuất

1. Kiểm tra trường, khoảng ngày, độ phủ khóa mặt hàng–cửa hàng, tính duy nhất, số âm và số ngày thiếu. Giữ biên bản xử lý dữ liệu và điều kiện sử dụng.
2. Dùng dự báo lặp giá trị của cùng thứ trong tuần gần nhất làm mốc. Chia đánh giá cuốn chiếu theo thời gian. Ở mỗi mốc chỉ dùng dữ liệu đến ngày chốt, chấm 30 ngày sau và tổng 7/14/30 ngày. Đề xuất báo MAE và WAPE ở cấp tổng hợp có mẫu số dương, báo riêng chuỗi nhu cầu bằng 0.
3. Sau khi có mốc, chọn tối đa hai mô hình ứng viên và so cùng mẫu, ngày chốt và chỉ số. Đặt quyết định chọn mô hình sau khi có kết quả. Quy tắc gợi ý bổ sung và duyệt nhập hoặc điều chuyển triển khai riêng trên kết quả dự báo.

## Thực hiện baseline ngoại tuyến

`weekly-naive-v1` lặp 7 ngày quan sát cuối cùng cho 30 ngày sau ngày chốt. Tách các cửa sổ hoàn chỉnh và báo số bị loại do thiếu lịch sử hoặc thực tế. MAE theo ngày lấy trung bình lỗi tuyệt đối của mọi ngày được chấm. MAE 7/14/30 lấy trung bình lỗi tuyệt đối trên tổng lượng mỗi chuỗi và cửa sổ. WAPE chia tổng các lỗi tuyệt đối đó cho tổng lượng thực tế. Cửa sổ có tổng thực tế bằng 0 được đếm riêng, WAPE tổng hợp chỉ có giá trị khi mẫu số dương.

`m5_input` nối cột `d_*` với `calendar.csv`, lọc theo cửa hàng, ngành hàng và khoảng ngày, rồi xuất CSV đầu vào cho baseline. Cách chạy và kiểm thử có trong `analytics/README.md`.

### Kết quả M5 lần đầu

Bản lưu có 48.009.163 byte, MD5 `86f57416a314197f40a17cc6fc60cbb4` khớp công bố. Mẫu gồm toàn bộ 216 chuỗi của `CA_1` × `FOODS_1`, từ 01/01 đến 22/05/2016, với 30.888 quan sát và 15.748 ngày–SKU ghi lượng bán 0. Chuẩn hóa kiểm tra không có khóa trùng, lượng âm hoặc ngày thiếu trong mẫu. Ngày không bán có thể phản ánh nhiều nguyên nhân, trong đó có giới hạn khả năng bán. Tệp được chọn không có nhãn đủ để quy tất cả số 0 thành không có nhu cầu.

Chấm ba cửa sổ 30 ngày sau các mốc 01/02, 02/03 và 01/04/2016. Có 648 cặp chuỗi–cửa sổ đủ dữ liệu, trong đó 36 cửa sổ có tổng thực tế bằng 0. MAE theo ngày là **1,52 đơn vị**.

| Tổng theo chân trời | MAE (đơn vị mỗi chuỗi–cửa sổ) | WAPE |
|---|---:|---:|
| 7 ngày | 4,93 | 49,98% |
| 14 ngày | 9,59 | 47,28% |
| 30 ngày | 20,55 | 46,81% |

Đây là mốc trên một nhóm hàng tại một cửa hàng Walmart. Thử nghiệm mở rộng dùng các cửa hàng khác.

## So sánh mở rộng ngày 2026-12-02

- Mẫu có 3.438 chuỗi SKU–cửa hàng và 725.418 quan sát từ 2015-10-01 đến 2016-04-28. Gồm ba cửa hàng `CA_2`, `TX_2`, `WI_3` và ba ngành hàng `FOODS_1`, `FOODS_2`, `HOUSEHOLD_1`. Có 383.059 ngày–SKU–cửa hàng ghi lượng bán 0.
- Giữ `weekly-naive-v1` làm mốc. `daily-mean-28d-v1` dùng một mức trung bình từ 28 ngày gần nhất. `weekday-mean-4w-v1` dùng bảy mức trung bình theo thứ từ cùng 28 ngày. Mỗi mốc chỉ dùng lịch sử đến ngày chốt. Cả ba chấm trên cùng tập chuỗi có đủ 28 ngày lịch sử và 30 ngày thực tế. RMSE là căn bậc hai của trung bình bình phương sai số. Cách tách theo mốc dự báo tham khảo [Forecasting: Principles and Practice](https://otexts.com/fpp3/tscv.html).
- Dùng WAPE 30 ngày để chọn ứng viên vì chỉ số đo sai số trên lượng cộng dồn. Ba mốc chọn là 2015-10-31, 2015-11-30 và 2015-12-30, với 10.314 cặp chuỗi–cửa sổ và 884 cửa sổ thực tế bằng 0. WAPE 30 ngày là 40,67% cho baseline, 31,58% cho trung bình 28 ngày và 31,68% cho trung bình theo thứ. Chọn trung bình 28 ngày trước khi chấm giai đoạn kiểm tra.
- Giai đoạn kiểm tra dùng các mốc 2016-01-29, 2016-02-28 và 2016-03-29. Các ngày được chấm ở hai giai đoạn không giao nhau. Mỗi mô hình có 10.314 cặp chuỗi–cửa sổ được chấm, gồm 504 cửa sổ thực tế bằng 0. Không có cửa sổ bị loại do dữ liệu thiếu.

| Mô hình | MAE ngày | RMSE ngày | WAPE 7 ngày | WAPE 14 ngày | WAPE 30 ngày |
|---|---:|---:|---:|---:|---:|
| Tuần gần nhất | 1,287 | 2,391 | 41,01% | 38,15% | 37,53% |
| Trung bình 28 ngày | 1,090 | 1,893 | 36,23% | 31,33% | 29,39% |
| Trung bình theo thứ trong bốn tuần | 1,132 | 1,986 | 36,23% | 31,33% | 29,41% |

| Cửa hàng | Số chuỗi | WAPE 30 ngày của baseline | WAPE 30 ngày của trung bình 28 ngày |
|---|---:|---:|---:|
| `CA_2` | 1.146 | 33,798% | 25,468% |
| `TX_2` | 1.146 | 39,232% | 32,168% |
| `WI_3` | 1.146 | 40,063% | 31,065% |

Hai phương pháp trung bình cho cùng tổng 7 và 14 ngày vì tổng một tuần của cả hai bằng nhau. Phương pháp theo thứ có thể phân bổ lượng khác nhau trong tuần. Kết quả đo lượng bán quan sát của Walmart trong ba ngành hàng. Các mô hình chỉ dùng lịch sử bán, chưa xét giá, khuyến mãi, ngày lễ hoặc cờ hết hàng. Chênh lệch giữa hai ứng viên nhỏ và chưa có ước lượng độ bất định. Kết quả này là căn cứ thử nghiệm mô hình thống kê trong lát FR-08 dưới đây. Dữ liệu lịch sử Bán hàng thật và quy tắc bổ sung vẫn là các bước riêng.


## FR-08 thử nghiệm trong Kho

Dự báo được tạo ngoại tuyến bằng `daily-mean-28d-v1`, dùng 28 quan sát theo ngày đến ngày chốt. Lịch sử không đủ 28 ngày liên tục có kết quả thiếu lịch sử và không có lượng dự báo. Đầu ra 30 ngày dùng mã SKU và cửa hàng chuẩn của ứng dụng với nguồn `synthetic`. Dữ liệu nghiên cứu M5 thuộc luồng riêng.

Migration 0028 lưu lần dự báo, thời điểm nhập, khoảng lịch sử yêu cầu, ngày chốt, nguồn/phiên bản, mô hình và kết quả của từng SKU–cửa hàng. Lệnh nhập đối chiếu Product và Store hiện có, chặn trùng chuỗi, kiểm tra đủ 30 ngày liên tục và làm tròn lượng đến sáu chữ số thập phân trước khi lưu. Tổng 7/14/30 là tổng của các giá trị đã lưu. Nhập lại cùng nội dung chuẩn hóa dùng lại cùng lần dự báo. Không làm tròn theo bước lượng giao dịch vì lượng dự báo là giá trị kỳ vọng.

`GET /api/inventory/demand-forecasts/` phân trang, nhận bộ lọc `sku`, `store` hoặc `id` để đọc 30 ngày. Quyền đọc dùng `inventory.view_stock` tại điểm tồn được lưu theo chuỗi dự báo. Trình duyệt vào **Kho → Dự báo nhu cầu** tại `/warehouse/demand-forecasts`. Màn hiển thị nhãn Giả lập, trạng thái dữ liệu, mã mô hình, ngày chốt và tổng 7/14/30.

### Chạy thử với dữ liệu giả lập

1. Dùng database test hoặc demo đã có migration 0028. Chuẩn bị CSV UTF-8 theo `analytics/README.md` với mã SKU/cửa hàng trong database và ngày đầy đủ. Gắn nhãn giả lập, dùng giá trị 0 cho ngày quan sát không bán và để thiếu quan sát ở chuỗi thử thiếu lịch sử.
2. Chạy `python -m retail_analytics.forecast_baseline synthetic.csv --source demo --source-version v1 --kind synthetic --model daily-mean-28d-v1 --forecast-as-of YYYY-MM-DD`, lưu JSON UTF-8 ngoài Git. Ví dụ trong PowerShell dùng `| Set-Content -Encoding utf8 synthetic-forecast.json` và kiểm tra mã thoát trước khi nhập.
3. Từ thư mục backend đã nạp cấu hình database, chạy `python manage.py import_synthetic_forecast synthetic-forecast.json`. Đăng nhập tài khoản có quyền xem tồn ở điểm cửa hàng để tra mã SKU/cửa hàng, mở chi tiết và đối chiếu tổng.

Dữ liệu đơn giao thành công, xác minh chất lượng nguồn vận hành, đường tích hợp Phân tích và quy tắc gợi ý mua/điều chuyển thuộc bước tiếp theo. Lát này chỉ ghi bảng dự báo.

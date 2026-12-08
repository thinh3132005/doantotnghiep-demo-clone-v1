# AI/Phân tích

Khu vực Python cho chuẩn bị dữ liệu, KPI/Data Mart và pipeline dự báo SKU–cửa hàng–ngày. Phân tích chỉ đọc nguồn nghiệp vụ, dùng mã khách giả danh; Kho là chủ sở hữu nghiệp vụ của dự báo và gợi ý bổ sung. Căn cứ: mục 6, 10–13, 15; FR-08–11, FR-23; D-16–D-17, D-36–D-37, D-42 của đặc tả.

Package chạy trên Python 3.13 và dùng thư viện chuẩn cho các mô hình hiện có. Từ thư mục gốc, cài bằng `python -m pip install -e ./analytics` hoặc thêm `analytics/src` vào `PYTHONPATH`.

## Dự báo 30 ngày và so sánh mô hình

`forecast_baseline` đọc CSV UTF-8 có `sku_ref,store_ref,date,quantity_sold`. Mỗi SKU–cửa hàng có tối đa một dòng mỗi ngày. Số lượng phải không âm. Chỉ ghi 0 khi nguồn xác định ngày đó không có lượng bán. Báo cáo theo mốc đếm các chuỗi bị loại do thiếu lịch sử hoặc thiếu ngày thực tế.

Mặc định, `weekly-naive-v1` lặp số lượng của cùng thứ trong tuần gần nhất. Chọn `--model weekday-mean-4w-v1` để dùng trung bình cùng thứ của bốn tuần gần nhất, hoặc `--model daily-mean-28d-v1` để dùng trung bình chung của 28 ngày gần nhất. `--compare` chấm cả ba trên cùng tập chuỗi có đủ 28 ngày lịch sử và 30 ngày thực tế sau mỗi `--cutoff`.

Báo cáo có MAE/RMSE theo ngày và MAE/RMSE/WAPE trên tổng 7, 14 và 30 ngày. JSON biểu diễn các chỉ số Decimal bằng chuỗi. WAPE là tỷ lệ và nhận `null` khi tổng thực tế bằng 0. Tùy chọn `--forecast-as-of` xuất 30 giá trị ngày và ba tổng theo từng chuỗi đủ lịch sử cho mô hình, hoặc trạng thái thiếu lịch sử cho chuỗi còn lại. Mã nguồn dữ liệu và phiên bản bắt buộc để lưu dấu lần chạy.

Với một bản M5 đã kiểm checksum và lưu ngoài Git, chạy trong PowerShell. Dùng `--output` để thay tệp CSV sau khi kiểm tra đủ các cặp cửa hàng–ngành hàng. Nếu lệnh lỗi, giữ tệp cũ và dừng trước khi chấm:

```powershell
python -m retail_analytics.m5_input F:/data/m5-forecasting-accuracy.zip --store CA_1 --department FOODS_1 --start 2016-01-01 --end 2016-05-22 --output F:/data/m5-ca1-foods1.csv
if ($LASTEXITCODE -ne 0) { throw 'Chuẩn hóa M5 thất bại' }
python -m retail_analytics.forecast_baseline F:/data/m5-ca1-foods1.csv --source M5 --source-version zenodo-12636070 --kind public_research --cutoff 2016-02-01 --cutoff 2016-03-02 --cutoff 2016-04-01
python -m unittest discover -s analytics/tests -v
```

Để tái lập phép so sánh mở rộng:

```powershell
python -m retail_analytics.m5_input F:/data/m5-forecasting-accuracy.zip --store CA_2 --store TX_2 --store WI_3 --department FOODS_1 --department FOODS_2 --department HOUSEHOLD_1 --start 2015-10-01 --end 2016-04-28 --output F:/data/m5-comparison-2015-2016.csv
if ($LASTEXITCODE -ne 0) { throw 'Chuẩn hóa M5 thất bại' }
python -m retail_analytics.forecast_baseline F:/data/m5-comparison-2015-2016.csv --source M5 --source-version zenodo-12636070 --kind public_research --compare --cutoff 2015-10-31 --cutoff 2015-11-30 --cutoff 2015-12-30
python -m retail_analytics.forecast_baseline F:/data/m5-comparison-2015-2016.csv --source M5 --source-version zenodo-12636070 --kind public_research --compare --cutoff 2016-01-29 --cutoff 2016-02-28 --cutoff 2016-03-29
```

Dùng một `--store` khi cần tái lập chỉ số riêng cho từng cửa hàng. Chọn `--kind synthetic` cho dữ liệu giả lập. Nguồn, các giai đoạn đánh giá và kết quả M5 nằm trong [thiết kế dự báo](../docs/warehouse/DEMAND_FORECAST_DESIGN.md).

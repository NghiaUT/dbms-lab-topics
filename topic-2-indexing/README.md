# Topic 2 · Thực nghiệm Indexing trên MySQL và MongoDB

Bộ thực nghiệm khảo sát cách index ảnh hưởng đến đường truy cập, lượng dữ liệu phải đọc, sắp xếp và chi phí ghi. Hai hệ dùng cùng **100.000 sản phẩm**, đã đối chiếu nội dung từng trường. Các lượt đo công bố dùng **MySQL 8.4.13 / InnoDB** và **MongoDB 8.0.34 / WiredTiger**. E1–E7 gồm **34 cấu hình, 226 số đo**. E5b/E6b bổ sung **60 lượt ghi và 112 số đo truy vấn**. [Dữ liệu và schema](DATASET.md) · [Môi trường lượt đo chính](evidence/20261024T095013.411115Z-e99a87/environment.public.json) · [Môi trường lượt đo bổ sung](evidence/20261025T082058.060021Z-883008/environment.public.json)

## Thí nghiệm và kết quả chính

| Bài | Thiết kế thực nghiệm | Kết quả quan sát |
|---|---|---|
| **E1 · Tìm một SKU** | Tìm cùng một SKU khi chưa có và khi đã tạo index `sku`. | MySQL chuyển từ `ALL` sang `ref`. MongoDB chuyển từ quét 100.000 document sang đọc 1 key và 1 document. |
| **E2 · Index đơn và index ghép** | Tìm Electronics có giá 100–200, so `(category)` với `(category, price)`. | Cùng trả 967 sản phẩm. Số document MongoDB đọc giảm từ 10.000 xuống 967. |
| **E3 · Thứ tự cột trong index ghép** | Lấy 50 sản phẩm Electronics mới nhất trong khoảng giá 100–900, đổi thứ tự `price` và `created_at` sau `category`. | Ưu tiên ngày bỏ bước sort. Trên MongoDB, cấu hình đó đọc 57 key so với 7.997 key khi ưu tiên giá. |
| **E4 · Covering index** | Trả `name, price` cho Books, so `(category, price)` với `(category, price, name)`. | MySQL hiện `Covering index lookup` khi thêm `name`. MongoDB bỏ `FETCH` và đọc 0 document. |
| **E5 · Chi phí ghi** | Nạp cùng 50.000 sản phẩm vào đích rỗng với 0, 1 hoặc 4 index phụ. | Với 4 index phụ, thời gian ghi trung vị là 1,363× mốc trên MySQL và 1,296× trên MongoDB. |
| **E5b · Chi phí ghi theo block** | Lặp lại ba cấu hình E5 trong 10 block mỗi hệ, xáo thứ tự bằng seed cố định. | Median một index phụ cao hơn mốc ở cả hai hệ. Các khoảng Q1–Q3 vẫn chồng lấn. |
| **E6 · Độ chọn lọc** | Giữ index `status` và đổi giá trị lọc để trả 1%, 4%, 15% hoặc 80% dataset. | Cả hai planner vẫn chọn index ở cả bốn mức trong lượt đo này. |
| **E6b · Plan tự nhiên và quét ép** | Đo cùng bốn vị từ E6 với plan tự nhiên và quét ép. | Xác nhận đủ 8 plan quét ép. Bốn mức đã đo chưa xác lập ngưỡng ổn định để chuyển sang scan. |
| **E7 · Index trên phần tử mảng** | Tìm sản phẩm có tag `gaming`. So scan với MySQL Multi-Valued Index và MongoDB multikey index. | Hai hệ đều chuyển sang dùng index và vẫn trả 19.981 sản phẩm. |

Xem bảng chi tiết để đối chiếu từng cấu hình, thời gian và execution plan.

- **Lượt chính.** [Kết quả E1–E7](benchmark/docs/BENCHMARK_RESULTS.md) · [Báo cáo gốc](evidence/20261024T095013.411115Z-e99a87/report.md) · [CSV](evidence/20261024T095013.411115Z-e99a87/summary.csv) · [JSON từng lần đo](evidence/20261024T095013.411115Z-e99a87/summary.json)
- **Lượt bổ sung.** [Kết quả E5b/E6b](benchmark/docs/SUPPLEMENTARY_RESULTS.md) · [CSV](evidence/20261025T082058.060021Z-883008/summary.csv) · [JSON từng lần đo](evidence/20261025T082058.060021Z-883008/summary.json) · [Dữ liệu raw](evidence/20261025T082058.060021Z-883008/)

## Tái lập protocol đầy đủ

Trên Windows, cài Git, Python 3.11 và Docker Desktop. Mở Docker Desktop và đợi Linux engine sẵn sàng. Lần chạy đầu cần kết nối mạng để cài thư viện và tải image Docker đã khóa bằng digest. Dùng PowerShell, từ thư mục muốn đặt bản clone:

```powershell
git clone https://github.com/tiennam-nguyen/topic-2-indexing.git
cd topic-2-indexing
py -3.11 -m venv benchmark/.venv
$Python = '.\benchmark\.venv\Scripts\python.exe'
& $Python -m pip install -r benchmark/requirements.txt
& $Python benchmark/bench.py full
```

`full` bật hai DBMS trên cổng cục bộ `13306` và `27018`, kiểm tra checksum, nạp lại `benchmark_db.products` và chạy E1–E7. Sau đó lệnh nạp lại bảng và collection `products` về index mặc định để chạy E5b/E6b. Mỗi cấu hình đọc lưu execution plan, làm nóng 3 lượt và đo 7 lượt. E5 đo 5 lượt ghi mỗi cấu hình, E5b đo 10 lượt mỗi cấu hình. Thời gian đo phía client tính đến khi đọc hết kết quả. [Giao thức E1–E7](benchmark/docs/BENCHMARK_PROTOCOL.md) · [Giao thức E5b/E6b](benchmark/docs/SUPPLEMENTARY.md)

Terminal in `Evidence directory:` cho lượt chính và `Supplementary evidence:` cho lượt bổ sung. Mỗi đường dẫn là một thư mục riêng trong `benchmark/results/` với `summary.csv`, `summary.json` và dữ liệu raw. Lượt chính có thêm `report.md`. Có thể chạy riêng hai nhóm hoặc một bài:

```powershell
& $Python benchmark/bench.py all                         # Chỉ E1–E7
& $Python benchmark/supplementary.py --prepare           # Chỉ E5b/E6b, nạp lại products trước khi đo
& $Python benchmark/bench.py experiment --e 4            # Chỉ E4, sau khi đã nạp dataset
```

Để kiểm tra lại số liệu đã công bố, chạy lệnh sau từ thư mục gốc. Bước này đọc các file đã lưu và đối chiếu số đo, số bản ghi cùng cấu hình index.

```powershell
& $Python benchmark/audit_results.py evidence/20261024T095013.411115Z-e99a87 --full
& $Python benchmark/audit_supplementary.py evidence/20261025T082058.060021Z-883008 --published
```

Các kết luận áp dụng cho truy vấn, dữ liệu và phiên bản đã đo. Phân tích đối chiếu A/B trong từng DBMS, dựa vào plan và lượng công việc quan sát được. [Tái lập và xử lý lỗi](benchmark/docs/REPRODUCING.md)

[Kịch bản trình chiếu](presentation/README.md)

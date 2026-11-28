# Kết quả benchmark đầy đủ E1–E7

Hai bài mở rộng của lượt đo ngày 25/10 được trình bày trong [kết quả E5b và E6b](SUPPLEMENTARY_RESULTS.md).

Lượt đo ngày **24/10/2026**, mã `20261024T095013.411115Z-e99a87`. Hai hệ dùng cùng 100.000 sản phẩm đã đối chiếu từng trường. MySQL **8.4.13** chạy InnoDB, MongoDB **8.0.34** chạy WiredTiger trên Docker Engine **28.5.2**. Có **34 cấu hình, 226 số đo**. Bản ghi [CSV](../../evidence/20261024T095013.411115Z-e99a87/summary.csv), [JSON](../../evidence/20261024T095013.411115Z-e99a87/summary.json), [môi trường](../../evidence/20261024T095013.411115Z-e99a87/environment.public.json) và [báo cáo `report.md` gốc](../../evidence/20261024T095013.411115Z-e99a87/report.md) nằm cùng các plan trong thư mục `evidence/`.

Mỗi cấu hình đọc có 3 lượt làm nóng và 7 lượt đo, kèm execution plan. Thời gian trong tài liệu này là **median phía client**, gồm đọc hết kết quả, truyền giữa client và container, và giải mã. Các bảng dưới đây liệt kê đủ 34 cấu hình. Cột **Từng lượt** mở toàn bộ 5 hoặc 7 số đo của cấu hình. Cột **Raw** dẫn tới execution plan và số đo riêng, hoặc dữ liệu từng lượt nạp của E5. Dấu `—` chỉ bộ đếm key/document không áp dụng cho MySQL. Số dòng thực tế của iterator MySQL nằm trong `EXPLAIN ANALYZE`. Các bảng dùng dấu phẩy phân cách hàng nghìn và dấu chấm thập phân. E5 đo 5 lần nạp 50.000 dòng vào đích mới tạo cho mỗi cấu hình. Thời gian A/B trên terminal demo lấy từ **một lần chạy plan** và thuộc một thang đo khác. Chi tiết trong [giao thức benchmark](BENCHMARK_PROTOCOL.md).

## E1 · Index SKU giảm phạm vi tìm kiếm

Truy vấn `sku = 'SKU-0054321'` trả đúng một sản phẩm trong cả hai cấu hình. MySQL dùng `ALL` khi chưa có index SKU. Iterator quét bảng chuyển 100.000 dòng vào bước lọc. Khi thêm `sku`, plan dùng `ref` và lookup trực tiếp. MongoDB chuyển từ `COLLSCAN` đọc 100.000 document sang `IXSCAN` đọc 1 key và 1 document. Median A → B lần lượt là **41,83 → 2,21 ms** trên MySQL và **35,02 → 2,48 ms** trên MongoDB. [MySQL scan](../../evidence/20261024T095013.411115Z-e99a87/e1/mysql/scan/raw/explain_analyze.json) · [MongoDB index](../../evidence/20261024T095013.411115Z-e99a87/e1/mongodb/sku/raw/explain_executionStats.json)

| Hệ | Cấu hình | Trả về | Key / document đã đọc | Min (ms) | Median (ms) | Max (ms) | Số đo |
|---|---|---:|---:|---:|---:|---:|---|
| MySQL | Chưa có index SKU | 1 | — | 32.4877 | 41.8316 | 52.4555 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e1/mysql/scan/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e1/mysql/scan/raw/) |
| MySQL | `(sku)` | 1 | — | 1.6002 | 2.2137 | 3.3941 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e1/mysql/sku/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e1/mysql/sku/raw/) |
| MongoDB | Chưa có index SKU | 1 | 0 / 100,000 | 33.6545 | 35.0155 | 40.4188 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e1/mongodb/scan/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e1/mongodb/scan/raw/) |
| MongoDB | `(sku)` | 1 | 1 / 1 | 2.0952 | 2.4831 | 2.7030 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e1/mongodb/sku/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e1/mongodb/sku/raw/) |

[Đối chiếu plan E1 trong báo cáo gốc](../../evidence/20261024T095013.411115Z-e99a87/e1/comparison.md)

## E2 · Thêm `price` thu hẹp ứng viên trong cùng danh mục

Truy vấn Electronics giá 100–200 trả 967 sản phẩm. Index `(category)` đưa 10.000 ứng viên cùng danh mục tới bước lọc giá. Với `(category, price)`, MySQL dùng range scan và iterator trả 967 dòng. MongoDB giảm từ 10.000 key và 10.000 document xuống 967 key và 967 document. Median MySQL **44,55 → 32,96 ms**. MongoDB **22,65 → 17,27 ms**. [MySQL compound](../../evidence/20261024T095013.411115Z-e99a87/e2/mysql/category_price/raw/explain_analyze.json) · [MongoDB compound](../../evidence/20261024T095013.411115Z-e99a87/e2/mongodb/category_price/raw/explain_executionStats.json)

| Hệ | Cấu hình | Trả về | Key / document đã đọc | Min (ms) | Median (ms) | Max (ms) | Số đo |
|---|---|---:|---:|---:|---:|---:|---|
| MySQL | `(category)` | 967 | — | 37.5995 | 44.5520 | 53.9230 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e2/mysql/category/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e2/mysql/category/raw/) |
| MySQL | `(category, price)` | 967 | — | 30.1705 | 32.9578 | 35.7477 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e2/mysql/category_price/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e2/mysql/category_price/raw/) |
| MongoDB | `(category)` | 967 | 10,000 / 10,000 | 20.8025 | 22.6522 | 29.6110 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e2/mongodb/category/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e2/mongodb/category/raw/) |
| MongoDB | `(category, price)` | 967 | 967 / 967 | 14.7654 | 17.2717 | 22.0545 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e2/mongodb/category_price/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e2/mongodb/category_price/raw/) |

[Đối chiếu plan E2 trong báo cáo gốc](../../evidence/20261024T095013.411115Z-e99a87/e2/comparison.md)

## E3 · Vì sao 57 key và 7.997 key đều cho 50 dòng?

Truy vấn lấy 50 sản phẩm Electronics mới nhất trong khoảng giá 100–900. Hãy hình dung mọi key của Electronics đứng liền nhau. Trong đoạn đó:

| Index | Cách tìm 50 mới nhất | Điều thấy trong plan |
|---|---|---|
| `(category, created_at DESC, price)` | Đi từ ngày mới nhất, xét giá trên key, dừng khi đã tìm đủ 50. Có key được chạm tới nhưng không trở thành kết quả. | MySQL không sort. MongoDB đọc **57 key / 50 document**. |
| `(category, price, created_at DESC)` | Đi thẳng đến khoảng giá. Trong một mức giá, ngày có thứ tự, nhưng muốn biết 50 sản phẩm mới nhất **giữa mọi mức giá** phải xét tất cả ứng viên và chọn top 50. | MySQL có **7.997 dòng vào sort**. MongoDB đọc **7.997 key**, sort top 50 từ key rồi mới FETCH **50 document**. |

Median từ ưu tiên ngày → ưu tiên khoảng giá là **3,19 → 22,42 ms** trên MySQL và **3,15 → 19,78 ms** trên MongoDB. Với truy vấn này, khả năng dừng sớm sau `LIMIT 50` quyết định lượng công việc. Nếu khoảng giá hẹp hơn hoặc truy vấn cần nhiều kết quả hơn, cần đo lại trên workload đó. [MySQL sort](../../evidence/20261024T095013.411115Z-e99a87/e3/mysql/range_first/raw/explain_analyze.json) · [MongoDB range-first](../../evidence/20261024T095013.411115Z-e99a87/e3/mongodb/range_first/raw/explain_executionStats.json)

| Hệ | Cấu hình | Trả về | Key / document đã đọc | Min (ms) | Median (ms) | Max (ms) | Số đo |
|---|---|---:|---:|---:|---:|---:|---|
| MySQL | Ưu tiên ngày | 50 | — | 2.8238 | 3.1923 | 3.3334 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e3/mysql/sort_first/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e3/mysql/sort_first/raw/) |
| MySQL | Ưu tiên khoảng giá | 50 | — | 18.8610 | 22.4194 | 26.8586 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e3/mysql/range_first/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e3/mysql/range_first/raw/) |
| MongoDB | Ưu tiên ngày | 50 | 57 / 50 | 2.2801 | 3.1535 | 4.1873 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e3/mongodb/sort_first/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e3/mongodb/sort_first/raw/) |
| MongoDB | Ưu tiên khoảng giá | 50 | 7,997 / 50 | 12.8263 | 19.7823 | 24.8955 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e3/mongodb/range_first/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e3/mongodb/range_first/raw/) |

[Đối chiếu plan E3 trong báo cáo gốc](../../evidence/20261024T095013.411115Z-e99a87/e3/comparison.md)

## E4 · Cùng tra index, khác nơi lấy `name`

`SELECT name, price … WHERE category = 'Books'` trả 10.000 dòng trong cả hai cấu hình. Với `(category, price)`, MySQL tìm được dòng nào thuộc Books, nhưng phải lấy bản ghi InnoDB để đọc `name`. Plan hiện `Index lookup`. Khi index chứa thêm `name`, plan hiện `Covering index lookup` và `Using index`. MongoDB cũng chuyển từ `FETCH` đọc 10.000 document sang `PROJECTION_COVERED` đọc 0 document, vẫn đọc 10.000 key. MySQL ghi nhận **165,92 → 139,80 ms**. MongoDB ghi nhận **34,06 → 39,73 ms**. Plan cho thấy coverage dù median client của MongoDB trong lượt này tăng. [MySQL trước](../../evidence/20261024T095013.411115Z-e99a87/e4/mysql/noncovering/raw/explain_analyze.json) · [MySQL sau](../../evidence/20261024T095013.411115Z-e99a87/e4/mysql/covering/raw/explain_analyze.json) · [MongoDB sau](../../evidence/20261024T095013.411115Z-e99a87/e4/mongodb/covering/raw/explain_executionStats.json)

| Hệ | Cấu hình | Trả về | Key / document đã đọc | Min (ms) | Median (ms) | Max (ms) | Số đo |
|---|---|---:|---:|---:|---:|---:|---|
| MySQL | Index thiếu `name` | 10,000 | — | 145.2729 | 165.9181 | 201.1743 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e4/mysql/noncovering/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e4/mysql/noncovering/raw/) |
| MySQL | Index có `name` | 10,000 | — | 61.4913 | 139.8018 | 161.5615 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e4/mysql/covering/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e4/mysql/covering/raw/) |
| MongoDB | Index thiếu `name` | 10,000 | 10,000 / 10,000 | 26.2786 | 34.0573 | 60.6393 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e4/mongodb/noncovering/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e4/mongodb/noncovering/raw/) |
| MongoDB | Index có `name` | 10,000 | 10,000 / 0 | 28.6055 | 39.7340 | 42.6967 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e4/mongodb/covering/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e4/mongodb/covering/raw/) |

[Đối chiếu plan E4 trong báo cáo gốc](../../evidence/20261024T095013.411115Z-e99a87/e4/comparison.md)

## E5 · Đổi chi phí ghi lấy index phục vụ đọc

Mỗi lượt nạp cùng các ID 1–50.000 vào đích rỗng, theo batch 1.000. So sánh theo từng hệ, lấy cấu hình chỉ có PK/`_id` làm mốc. Bốn index phụ là `sku`, `category`, `price`, `created_at`.


Với bốn index phụ, cả hai median đều tăng. Các khoảng đo của mốc và cấu hình một index chồng lên nhau, nên hai tỷ lệ dưới 1× chưa cho biết một index giúp ghi nhanh hơn. Cách gửi batch và xử lý kết quả khác nhau giữa driver, vì vậy so chi phí tăng theo mốc riêng của từng hệ. [Các lượt ghi E5](../../evidence/20261024T095013.411115Z-e99a87/e5)

| Hệ | Cấu hình | Số bản ghi | Tỷ lệ với mốc | Min (ms) | Median (ms) | Max (ms) | Số đo |
|---|---|---:|---:|---:|---:|---:|---|
| MySQL | 0 index phụ | 50,000 | 1.000× | 2875.5471 | 3760.8400 | 6684.8560 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e5/mysql/baseline/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e5/mysql/baseline/raw/) |
| MySQL | 1 index phụ | 50,000 | 0.982× | 3387.7205 | 3694.1059 | 6053.9239 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e5/mysql/one_index/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e5/mysql/one_index/raw/) |
| MySQL | 4 index phụ | 50,000 | 1.363× | 4529.0556 | 5126.8829 | 6764.1645 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e5/mysql/four_indexes/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e5/mysql/four_indexes/raw/) |
| MongoDB | 0 index phụ | 50,000 | 1.000× | 927.4237 | 1096.3782 | 1195.0875 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e5/mongodb/baseline/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e5/mongodb/baseline/raw/) |
| MongoDB | 1 index phụ | 50,000 | 0.910× | 878.7788 | 997.9616 | 1223.5159 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e5/mongodb/one_index/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e5/mongodb/one_index/raw/) |
| MongoDB | 4 index phụ | 50,000 | 1.296× | 1345.9556 | 1420.5124 | 1504.6556 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e5/mongodb/four_indexes/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e5/mongodb/four_indexes/raw/) |

[Đối chiếu plan E5 trong báo cáo gốc](../../evidence/20261024T095013.411115Z-e99a87/e5/comparison.md)

## E6 · Index vẫn được chọn ở cả 80% trong lượt đo này

Giữ index `status`, đổi giá trị lọc. Cả MySQL và MongoDB dùng index ở bốn mức. Với MongoDB, số key và document đã đọc bằng số sản phẩm trả về trong từng cấu hình. Kết quả cho thấy lựa chọn thực tế của planner trên bộ dữ liệu và phiên bản này. Các giá trị có số dòng trả về rất khác nhau, nên thời gian còn phản ánh chi phí trả dữ liệu về client.


[Các plan E6](../../evidence/20261024T095013.411115Z-e99a87/e6)

| Hệ | Cấu hình | Trả về | Key / document đã đọc | Min (ms) | Median (ms) | Max (ms) | Số đo |
|---|---|---:|---:|---:|---:|---:|---|
| MySQL | `DRAFT` (1%) | 1,000 | — | 30.0980 | 32.6665 | 34.5170 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e6/mysql/DRAFT/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e6/mysql/DRAFT/raw/) |
| MySQL | `DISCONTINUED` (4%) | 4,000 | — | 95.8105 | 104.4030 | 188.3989 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e6/mysql/DISCONTINUED/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e6/mysql/DISCONTINUED/raw/) |
| MySQL | `INACTIVE` (15%) | 15,000 | — | 459.4797 | 520.8686 | 555.0049 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e6/mysql/INACTIVE/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e6/mysql/INACTIVE/raw/) |
| MySQL | `ACTIVE` (80%) | 80,000 | — | 1883.8990 | 2520.0897 | 2871.0065 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e6/mysql/ACTIVE/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e6/mysql/ACTIVE/raw/) |
| MongoDB | `DRAFT` (1%) | 1,000 | 1,000 / 1,000 | 14.6819 | 17.8378 | 43.4709 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e6/mongodb/DRAFT/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e6/mongodb/DRAFT/raw/) |
| MongoDB | `DISCONTINUED` (4%) | 4,000 | 4,000 / 4,000 | 41.1301 | 44.3771 | 55.2359 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e6/mongodb/DISCONTINUED/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e6/mongodb/DISCONTINUED/raw/) |
| MongoDB | `INACTIVE` (15%) | 15,000 | 15,000 / 15,000 | 130.0184 | 138.7490 | 194.9516 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e6/mongodb/INACTIVE/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e6/mongodb/INACTIVE/raw/) |
| MongoDB | `ACTIVE` (80%) | 80,000 | 80,000 / 80,000 | 641.9315 | 742.0790 | 792.1408 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e6/mongodb/ACTIVE/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e6/mongodb/ACTIVE/raw/) |

[Đối chiếu plan E6 trong báo cáo gốc](../../evidence/20261024T095013.411115Z-e99a87/e6/comparison.md)

## E7 · Index trên phần tử của mảng `tags`

Hai hệ đều trả **19.981** sản phẩm có tag `gaming`. MySQL quét 100.000 dòng ở mốc A. Với Multi-Valued Index `CAST(tags AS CHAR(32) ARRAY)`, `MEMBER OF` dùng index lookup và iterator trả 19.981 ứng viên. Đây là số dòng do iterator phát ra. MongoDB tạo index `{tags: 1}` và xác nhận `isMultiKey: true`. Plan đổi từ 100.000 document đã đọc sang 19.981 key và 19.981 document đã đọc. Truy vấn trả bản ghi đầy đủ, nên ghép với dữ liệu gốc vẫn là một phần công việc. Median MySQL **693,24 → 664,34 ms**. MongoDB **249,09 → 231,25 ms**. [MySQL MVI](../../evidence/20261024T095013.411115Z-e99a87/e7/mysql/array_index/raw/explain_analyze.json) · [MongoDB multikey](../../evidence/20261024T095013.411115Z-e99a87/e7/mongodb/array_index/raw/explain_executionStats.json)

| Hệ | Cấu hình | Trả về | Key / document đã đọc | Min (ms) | Median (ms) | Max (ms) | Số đo |
|---|---|---:|---:|---:|---:|---:|---|
| MySQL | Chưa có index tags | 19,981 | — | 548.3446 | 693.2438 | 770.8762 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e7/mysql/scan/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e7/mysql/scan/raw/) |
| MySQL | Index phần tử tags | 19,981 | — | 519.7590 | 664.3403 | 714.2576 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e7/mysql/array_index/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e7/mysql/array_index/raw/) |
| MongoDB | Chưa có index tags | 19,981 | 0 / 100,000 | 179.7176 | 249.0917 | 312.8589 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e7/mongodb/scan/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e7/mongodb/scan/raw/) |
| MongoDB | Index phần tử tags | 19,981 | 19,981 / 19,981 | 187.4780 | 231.2512 | 292.6429 | [Từng lượt](../../evidence/20261024T095013.411115Z-e99a87/e7/mongodb/array_index/summary.json) · [Raw](../../evidence/20261024T095013.411115Z-e99a87/e7/mongodb/array_index/raw/) |

[Đối chiếu plan E7 trong báo cáo gốc](../../evidence/20261024T095013.411115Z-e99a87/e7/comparison.md)

## Kiểm tra dữ liệu công bố

Kiểm tra snapshot đã công bố bằng PowerShell ở thư mục gốc:

```powershell
.\benchmark\.venv\Scripts\python.exe benchmark/audit_results.py evidence/20261024T095013.411115Z-e99a87 --full
```

Các plan được chọn tự nhiên trên một máy, với thứ tự chạy cố định và cache đã làm nóng. Dùng số đo để mô tả lượt chạy này. Khi đổi máy, workload hoặc optimizer, chạy lại và đọc plan mới trước khi kết luận.

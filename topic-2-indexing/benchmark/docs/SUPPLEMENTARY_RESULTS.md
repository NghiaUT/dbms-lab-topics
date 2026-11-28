# Kết quả E5b và E6b

Lượt đo ngày **25/10/2026** dùng cùng dataset 100.000 sản phẩm và cùng phiên bản MySQL 8.4.13, MongoDB 8.0.34 với lượt chính. Các bảng trình bày số liệu của lượt đo bổ sung đã dùng trong báo cáo. [CSV](../../evidence/20261025T082058.060021Z-883008/summary.csv) · [JSON từng lượt](../../evidence/20261025T082058.060021Z-883008/summary.json) · [Môi trường](../../evidence/20261025T082058.060021Z-883008/environment.public.json)

## E5b · Chi phí chèn theo số index trong 10 block

Mỗi block chạy đủ ba cấu hình theo lịch xáo dùng seed **2612026**. Mỗi trial bắt đầu với đích rỗng, có sẵn index và nạp cùng 50.000 ID đầu theo batch 1.000. Hai hệ dùng cùng lịch, đo tuần tự. Có **60 trial**. [Lịch từng block](../../evidence/20261025T082058.060021Z-883008/e5b/design.json)

| DBMS | Index phụ | Median (ms) | Q1–Q3 (ms) | IQR (ms) | Min–max (ms) | Tỷ lệ với mốc | Trial |
|---|---:|---:|---:|---:|---:|---:|---|
| mysql | 0 | 2561.5 | 2378.6–3026.6 | 648.0 | 2095.0–5036.3 | 1.000× | [Raw](../../evidence/20261025T082058.060021Z-883008/e5b/mysql/) |
| mysql | 1 | 2744.4 | 2547.1–3189.2 | 642.0 | 2135.6–5728.8 | 1.071× | [Raw](../../evidence/20261025T082058.060021Z-883008/e5b/mysql/) |
| mysql | 4 | 4467.1 | 2961.9–5991.7 | 3029.7 | 2332.5–9219.2 | 1.744× | [Raw](../../evidence/20261025T082058.060021Z-883008/e5b/mysql/) |
| mongodb | 0 | 491.6 | 456.3–541.6 | 85.3 | 433.1–669.0 | 1.000× | [Raw](../../evidence/20261025T082058.060021Z-883008/e5b/mongodb/) |
| mongodb | 1 | 547.0 | 506.5–633.4 | 126.9 | 474.6–740.1 | 1.113× | [Raw](../../evidence/20261025T082058.060021Z-883008/e5b/mongodb/) |
| mongodb | 4 | 889.8 | 844.6–936.9 | 92.3 | 811.2–1112.8 | 1.810× | [Raw](../../evidence/20261025T082058.060021Z-883008/e5b/mongodb/) |

Trong E5b, median của một index phụ cao hơn mốc ở cả hai hệ. Xét theo cặp trong từng block, một index phụ chậm hơn mốc ở 7/10 block MySQL và 8/10 block MongoDB. Q1–Q3 của mốc và một index vẫn giao nhau, nên biến động giữa các lượt đo còn đáng kể. Bốn index cho median cao hơn mốc, với tỷ lệ 1.744× trên MySQL và 1.810× trên MongoDB.

## E6b · Plan tự nhiên và quét ép theo độ chọn lọc

Với mỗi hệ và mỗi vị từ, chạy plan tự nhiên trước rồi quét ép. MySQL dùng `IGNORE INDEX (bench_e6b_status)`. MongoDB dùng hint `{$natural: 1}`. Mỗi cấu hình có 3 warm-up và 7 lần đo client đọc hết kết quả. Có **112 số đo** trên 16 cấu hình và 8 plan quét ép đã được kiểm tra.

Cột **Server** lấy từ lần explain riêng. Công việc MySQL tính theo số dòng thực tế iterator scan/lookup phát ra. Công việc MongoDB lấy từ `totalKeysExamined` và `totalDocsExamined`.

### MySQL

| Tỷ lệ khớp | Chế độ | Plan | Công việc | Client median [min–max] (ms) | Server (ms) | Bằng chứng |
|---:|---|---|---:|---:|---:|---|
| 1% | Tự nhiên | `ref` | 1,000 dòng | 18.8 [12.4–23.6] | 4.6 | [Plan và số đo](../../evidence/20261025T082058.060021Z-883008/e6b/mysql/DRAFT/natural/) |
| 1% | Ép quét | `ALL` | 100,000 dòng | 47.4 [41.1–50.3] | 47.7 | [Plan và số đo](../../evidence/20261025T082058.060021Z-883008/e6b/mysql/DRAFT/forced_scan/) |
| 4% | Tự nhiên | `ref` | 4,000 dòng | 51.4 [42.7–57.7] | 5.2 | [Plan và số đo](../../evidence/20261025T082058.060021Z-883008/e6b/mysql/DISCONTINUED/natural/) |
| 4% | Ép quét | `ALL` | 100,000 dòng | 50.5 [46.9–63.3] | 47.9 | [Plan và số đo](../../evidence/20261025T082058.060021Z-883008/e6b/mysql/DISCONTINUED/forced_scan/) |
| 15% | Tự nhiên | `ref` | 15,000 dòng | 160.3 [152.9–196.0] | 39.1 | [Plan và số đo](../../evidence/20261025T082058.060021Z-883008/e6b/mysql/INACTIVE/natural/) |
| 15% | Ép quét | `ALL` | 100,000 dòng | 159.6 [151.3–195.5] | 37.5 | [Plan và số đo](../../evidence/20261025T082058.060021Z-883008/e6b/mysql/INACTIVE/forced_scan/) |
| 80% | Tự nhiên | `ref` | 80,000 dòng | 807.5 [791.2–908.7] | 146.0 | [Plan và số đo](../../evidence/20261025T082058.060021Z-883008/e6b/mysql/ACTIVE/natural/) |
| 80% | Ép quét | `ALL` | 100,000 dòng | 858.4 [797.2–949.1] | 39.8 | [Plan và số đo](../../evidence/20261025T082058.060021Z-883008/e6b/mysql/ACTIVE/forced_scan/) |

### MongoDB

| Tỷ lệ khớp | Chế độ | Plan | Công việc | Client median [min–max] (ms) | Server (ms) | Bằng chứng |
|---:|---|---|---:|---:|---:|---|
| 1% | Tự nhiên | `IXSCAN` | 1,000 key / 1,000 doc | 8.7 [8.3–9.3] | 2.0 | [Plan và số đo](../../evidence/20261025T082058.060021Z-883008/e6b/mongodb/DRAFT/natural/) |
| 1% | Ép quét | `COLLSCAN` | 0 key / 100,000 doc | 35.6 [34.8–36.4] | 27.0 | [Plan và số đo](../../evidence/20261025T082058.060021Z-883008/e6b/mongodb/DRAFT/forced_scan/) |
| 4% | Tự nhiên | `IXSCAN` | 4,000 key / 4,000 doc | 28.9 [28.1–30.6] | 4.0 | [Plan và số đo](../../evidence/20261025T082058.060021Z-883008/e6b/mongodb/DISCONTINUED/natural/) |
| 4% | Ép quét | `COLLSCAN` | 0 key / 100,000 doc | 53.4 [49.6–57.9] | 30.0 | [Plan và số đo](../../evidence/20261025T082058.060021Z-883008/e6b/mongodb/DISCONTINUED/forced_scan/) |
| 15% | Tự nhiên | `IXSCAN` | 15,000 key / 15,000 doc | 102.5 [97.3–110.8] | 10.0 | [Plan và số đo](../../evidence/20261025T082058.060021Z-883008/e6b/mongodb/INACTIVE/natural/) |
| 15% | Ép quét | `COLLSCAN` | 0 key / 100,000 doc | 125.3 [109.8–159.6] | 28.0 | [Plan và số đo](../../evidence/20261025T082058.060021Z-883008/e6b/mongodb/INACTIVE/forced_scan/) |
| 80% | Tự nhiên | `IXSCAN` | 80,000 key / 80,000 doc | 542.6 [507.2–564.4] | 54.0 | [Plan và số đo](../../evidence/20261025T082058.060021Z-883008/e6b/mongodb/ACTIVE/natural/) |
| 80% | Ép quét | `COLLSCAN` | 0 key / 100,000 doc | 531.9 [502.7–568.1] | 28.0 | [Plan và số đo](../../evidence/20261025T082058.060021Z-883008/e6b/mongodb/ACTIVE/forced_scan/) |

Ở mức 80%, MongoDB có median client 542.6 ms với index và 531.9 ms khi quét ép. Khoảng min–max của hai cấu hình chồng lấn. MySQL tại cùng mức có thứ tự khác nhau giữa một lần explain phía server và median phía client. Các quan sát này cho thấy cần phân biệt thước đo và chưa xác lập ngưỡng chuyển ổn định.

Cách tái lập và kiểm toán nằm trong [giao thức bổ sung](SUPPLEMENTARY.md).

# Mã nguồn thực nghiệm Concurrency Control

Tài liệu trình bày yêu cầu môi trường, quy trình thực hiện và tiêu chí đánh giá các thực nghiệm kiểm soát đồng thời trên MySQL và MongoDB. Các nhãn B1, B2 và B3 trong mã nguồn và giao diện dòng lệnh (CLI) tương ứng với E1, E2 và E3 trong báo cáo.

MySQL và MongoDB được triển khai bằng Docker Compose; chương trình Python chạy trên Windows. Các lệnh trong tài liệu được thực hiện bằng PowerShell tại thư mục `source_code`, sau khi hoàn thành cấu hình môi trường.

## Cấu trúc mã nguồn

| Thành phần | Tệp hoặc thư mục |
| --- | --- |
| CLI chung | `experiments/concurrency_control/run.py` |
| E1: hai yêu cầu mua sản phẩm cuối | `experiments/concurrency_control/b1.py` |
| E2: Lock Wait, Deadlock và Write Conflict | `experiments/concurrency_control/b2.py`, `b2_mysql.py` |
| E3: Throughput và Latency | `experiments/concurrency_control/b3.py` |
| Kết nối, cấu hình và xuất kết quả | `experiments/concurrency_control/common/` |
| Khởi tạo DB | `experiments/concurrency_control/setup/` |
| Hướng dẫn đọc từng hàm và luồng gọi | [CODE_READING_GUIDE.md](experiments/concurrency_control/CODE_READING_GUIDE.md) |
| Lệnh DBMS, điểm dừng và cách thu bằng chứng E2 | [B2_GUIDE.md](experiments/concurrency_control/B2_GUIDE.md) |

Các tệp `.env` và `config.yaml` chứa thông tin xác thực và không được đưa vào gói mã nguồn công khai. Dữ liệu sử dụng trong báo cáo được lưu tại `../outputs/`; kết quả phát sinh khi thực hiện các lệnh dưới đây được lưu tại `experiments/concurrency_control/results/`.

## Yêu cầu môi trường

Môi trường thực thi gồm Python 3.13, Docker Desktop ở chế độ Linux containers và Docker Compose v2. Tạo môi trường Python và cài đặt các thư viện theo phiên bản sau:

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install "PyMySQL[rsa]==1.2.3" "pymongo==4.19.0" "PyYAML==6.0.3" "tzdata==2026.5"
```

## Cấu hình và Docker

Đối với volume cơ sở dữ liệu đã tồn tại, thông tin xác thực trong `.env` và `config.yaml` phải khớp với cấu hình đã sử dụng khi khởi tạo volume. Lệnh `init-config` chỉ áp dụng cho môi trường mới. Quy trình sử dụng volume độc lập được mô tả tại [kiểm thử tự động](#kiểm-thử-tự-động).

Quy trình khởi tạo môi trường mới:

1. Tạo cấu hình và mật khẩu:

```powershell
.venv/Scripts/python.exe -X utf8 experiments/concurrency_control/run.py init-config
```

2. Khởi động MySQL và MongoDB standalone cho E1/E3, chờ các dịch vụ đạt trạng thái `healthy`:

```powershell
docker compose up -d --wait --wait-timeout 240
```

3. Khởi động và khởi tạo MongoDB Replica Set cho E2:

```powershell
docker compose -f docker-compose.b2.yml up -d --wait --wait-timeout 240 mongodb
docker compose -f docker-compose.b2.yml exec -T mongodb mongosh --quiet --host 127.0.0.1 --file /opt/b2/setup-mongodb.js
```

Kết quả khởi tạo hợp lệ có các trường `replicaSet: 'rsB2'` và `primary: true`. Script hỗ trợ thực thi lại trên Replica Set đã được khởi tạo.

4. Kiểm tra dữ liệu và kết nối ban đầu:

```powershell
.venv/Scripts/python.exe -X utf8 experiments/concurrency_control/run.py check --db both
```

Trên volume mới, kết quả hợp lệ gồm `PASS mysql`, `PASS mongodb` và hai sản phẩm trong mỗi cơ sở dữ liệu, với tồn kho lần lượt là `1` và `10`. Lệnh `check` sử dụng MongoDB standalone. Trạng thái Replica Set được xác nhận tại bước 3 và trong quá trình thực hiện E2.

| Dịch vụ | Địa chỉ kết nối từ Windows | Thực nghiệm |
| --- | --- | --- |
| MySQL InnoDB | `127.0.0.1:3307` | E1, E2, E3 |
| MongoDB standalone | `127.0.0.1:27018` | E1, E3 |
| MongoDB Replica Set `rsB2` | `127.0.0.1:27019` | E2 |

Lệnh `init-config` tạo tệp `source_code/.env` và `experiments/concurrency_control/config/config.yaml`. Hai cấu hình Compose sử dụng tên project `dbms-experiments` và `dbms-b2`; các container và volume được quản lý theo tên project tương ứng.

## Quy trình thực nghiệm

Các thực nghiệm phải được thực hiện tuần tự. Trước mỗi lượt, chương trình khởi tạo lại dữ liệu trong bảng hoặc collection thực nghiệm, sau đó khởi chạy các luồng xử lý (worker). Tham số `--save` bật chức năng lưu kết quả và nhật ký.

Đối với E1/E2, tham số `--pause` cho phép dừng trước khi các worker thực thi và sau khi kết thúc mỗi lượt để quan sát hoặc chụp trạng thái dữ liệu. Nhấn Enter để tiếp tục tại mỗi điểm dừng.

### E1 — Hai yêu cầu mua sản phẩm cuối

#### Mục tiêu và thiết lập

Đánh giá khả năng ngăn ngừa bán vượt tồn kho bằng cập nhật có điều kiện. Mỗi lượt tạo một sản phẩm có `stock=1` và hai worker cùng yêu cầu giảm tồn kho một đơn vị. MySQL sử dụng `UPDATE ... WHERE stock>=1`; MongoDB sử dụng `update_one` với điều kiện tồn kho và toán tử `$inc` trong cùng thao tác.

#### Lệnh thực hiện

```powershell
.venv/Scripts/python.exe -X utf8 experiments/concurrency_control/run.py safe --db both --repetitions 20 --save
```

Lệnh thực hiện 20 lượt trên MySQL và 20 lượt trên MongoDB. Tham số `--db mysql` hoặc `--db mongodb` giới hạn phạm vi thực hiện trên một hệ quản trị.

#### Tiêu chí đánh giá

| Chỉ tiêu | Giá trị yêu cầu |
| --- | --- |
| Tồn kho | `stock_before=1`, `stock_after=0` |
| Yêu cầu thành công | `success_count=1` |
| Yêu cầu bị từ chối vì hết hàng | `out_of_stock_count=1` |
| Lỗi / kết quả không xác định | `error_count=0`, `unknown_outcome_count=0` |
| Kết luận | `DEMO PASS`, `INVARIANT PASS`, `scenario_pass=true` |

Worker thực hiện cập nhật thành công có thể là W1 hoặc W2. Trạng thái `OUT_OF_STOCK` của worker còn lại biểu thị yêu cầu bị từ chối do hết hàng. Tồn kho phải không âm và thỏa mãn bất biến: `stock_before - stock_after = success_count`.

### E2.1 — Hai transaction cập nhật cùng sản phẩm (`wait`)

#### Mục tiêu và thiết lập

Khảo sát cơ chế chờ khóa của MySQL và xử lý WriteConflict của MongoDB khi hai transaction cập nhật cùng một sản phẩm. Tồn kho ban đầu của hai sản phẩm là `(10, 10)`. Transaction A cập nhật sản phẩm 1 và giữ transaction mở; transaction B yêu cầu cập nhật cùng sản phẩm.

#### Lệnh thực hiện

Thực hiện lần lượt trên MySQL và MongoDB:

```powershell
.venv/Scripts/python.exe -X utf8 experiments/concurrency_control/run.py b2 --db mysql --variant wait --repetitions 3 --save
.venv/Scripts/python.exe -X utf8 experiments/concurrency_control/run.py b2 --db mongodb --variant wait --repetitions 3 --save
```

#### Tiêu chí đánh giá

| DBMS | Hành vi | Commit / abort mỗi lượt | Stock đầu → cuối |
| --- | --- | --- | --- |
| MySQL | B chờ khóa do A giữ; A commit rồi B tiếp tục | 2 / 0 | `(10, 10)` → `(8, 10)` |
| MongoDB | B nhận WriteConflict `112` và abort; A commit | 1 / 1 | `(10, 10)` → `(9, 10)` |

Nhật ký MySQL phải có sự kiện `SERVER_LOCK_WAIT_CONFIRMED`; nhật ký MongoDB phải có `WRITE_CONFLICT_112_ABORTED`. Kết luận mỗi lượt phải là `DEMO PASS` và `INVARIANT PASS`. Nhãn `wait` xác định tình huống thực nghiệm trong CLI; cơ chế xử lý của từng DBMS được đánh giá theo bảng trên.

Để thu bằng chứng chờ khóa MySQL, bổ sung `--hold-seconds 60 --pause`. Tại điểm dừng đầu, ghi nhận tồn kho `(10, 10)`. Sau khi tiếp tục, truy vấn `performance_schema.data_lock_waits` trong khoảng thời gian giữ khóa. Tại điểm dừng cuối, ghi nhận tồn kho `(8, 10)`. Khoảng giữ khóa được sử dụng cho quan sát, không được đưa vào phép đo hiệu năng.

### E2.2 — Hai transaction cập nhật theo thứ tự ngược nhau (`detect`)

#### Mục tiêu và thiết lập

Khảo sát deadlock trên MySQL và write conflict trên MongoDB trong transaction cập nhật nhiều sản phẩm. Tồn kho ban đầu là `(10, 10)`. Transaction A cập nhật sản phẩm theo thứ tự 1 → 2; transaction B cập nhật theo thứ tự 2 → 1. Transaction bị hủy phải rollback toàn bộ cập nhật đã thực hiện.

#### Lệnh thực hiện

```powershell
.venv/Scripts/python.exe -X utf8 experiments/concurrency_control/run.py b2 --db mysql --variant detect --repetitions 3 --save
.venv/Scripts/python.exe -X utf8 experiments/concurrency_control/run.py b2 --db mongodb --variant detect --repetitions 3 --save
```

#### Tiêu chí đánh giá

| DBMS | Hành vi | Commit / abort mỗi lượt | Stock đầu → cuối |
| --- | --- | --- | --- |
| MySQL | Một transaction nhận deadlock `1213`; transaction còn lại commit | 1 / 1 | `(10, 10)` → `(9, 9)` |
| MongoDB | A nhận WriteConflict `112`, B cập nhật tiếp và commit | 1 / 1 | `(10, 10)` → `(9, 9)` |

Nhật ký MySQL phải có `DEADLOCK_1213_ROLLED_BACK` và `DEADLOCK_TRACE relevant=True`; transaction bị chọn làm victim có thể là A hoặc B. Nhật ký MongoDB phải có `WRITE_CONFLICT_112_ABORTED`. Mã lỗi 1213 và 112 là các sự kiện dự kiến trong tình huống này. Kết quả được đánh giá bằng tồn kho cuối, số transaction commit/abort và các trường `scenario_pass`, `invariant_pass`. WriteConflict 112 và deadlock 1213 là hai loại sự kiện khác nhau.

#### Thu thập bằng chứng DBMS

Chương trình truy vấn thông tin chờ khóa MySQL và lưu InnoDB Status khi thực hiện biến thể `detect`. Đối với MongoDB, lệnh `b2` lưu thông tin do driver trả về; việc thu nhật ký gốc từ `system.profile` yêu cầu bật profiler trước khi thực hiện, xuất các bản ghi trong khoảng thời gian tương ứng và khôi phục cấu hình profiler sau khi hoàn tất. Quy trình và các truy vấn SQL/mongosh được trình bày tại [B2_GUIDE.md](experiments/concurrency_control/B2_GUIDE.md). Bộ kiểm thử tự động cũng thực hiện thu thập nhật ký profiler.

### E2 bổ sung — Retry toàn transaction

Biến thể `retry` thực hiện lại toàn bộ transaction bị hủy đúng một lần trong tình huống cập nhật hai sản phẩm:

```powershell
.venv/Scripts/python.exe -X utf8 experiments/concurrency_control/run.py b2 --db both --variant retry --repetitions 3 --save
```

Mỗi lượt phải ghi nhận một lần abort do lỗi 1213/112 và một lần thực hiện lại thành công. Tổng số lần thử gồm 2 commit và 1 abort; tồn kho cuối là `(8, 8)`. Cơ chế thực hiện lại được điều phối ở cấp ứng dụng.

### E3 — Throughput và Latency

#### Mục tiêu và thiết lập

Đo thông lượng và độ trễ khi thay đổi số worker và phân bố truy cập. Mỗi yêu cầu giảm tồn kho bằng một cập nhật có điều kiện trên một sản phẩm.

#### Lệnh thực hiện

```powershell
.venv/Scripts/python.exe -X utf8 experiments/concurrency_control/run.py benchmark --db both --workload both --workers 1 10 50 100 --total-operations 1000 --warmup 100 --repetitions 1 --save
```

Ma trận thực nghiệm gồm 16 cấu hình: 2 DBMS × 2 workload × 4 mức worker. Mỗi cấu hình gồm 100 yêu cầu warm-up và 1.000 yêu cầu trong pha đo. Dữ liệu được khởi tạo lại trước mỗi pha. Các yêu cầu warm-up được loại khỏi phép tính thông lượng và độ trễ của pha đo.

| Workload | Dữ liệu đầu pha đo | Phân phối request | Kết quả tồn kho đúng với N=1.000 |
| --- | --- | --- | --- |
| `hotspot` | 1 sản phẩm, stock=1.000 | Cả 1.000 request cập nhật sản phẩm 1 | Stock cuối=0 |
| `distributed` | 1.000 sản phẩm, mỗi sản phẩm stock=1.000 | Mỗi sản phẩm nhận đúng 1 request, thứ tự được trộn theo seed | Mỗi sản phẩm còn 999 |

#### Tiêu chí đánh giá

Mỗi cấu hình phải ghi nhận `success=1000/1000`, `hết hàng=0`, `error=0`, `unknown=0` và kết luận `VALID`. Trong kết quả JSON, các trường `valid_run`, `requests_complete` và `invariant_pass` phải bằng `true`. Số yêu cầu bị thiếu và số lỗi vòng đời worker phải bằng 0. Mã thoát của bộ thực nghiệm phải bằng `0`.

- **Throughput (ops/s):** số yêu cầu thành công chia cho thời gian xử lý của pha đo.
- **Median (ms):** trung vị độ trễ của các yêu cầu thành công trong pha đo.
- **p95 (ms):** phân vị 95% độ trễ của các yêu cầu thành công, được xác định bằng phần tử ở vị trí `ceil(0.95 × N)` trong dãy đã sắp tăng dần.

#### Kết quả tham chiếu

Bảng dưới được tổng hợp từ [summary.csv](experiments/concurrency_control/results/20261120T101523758820-b3-python-benchmark-suite-mysql-mongodb-a8d0d7/tables/summary.csv); các giá trị được làm tròn đến hai chữ số thập phân. Bộ dữ liệu gồm 16 cấu hình hợp lệ, 16.000 yêu cầu trong pha đo và 1.600 yêu cầu warm-up thành công.

| Workload | Worker | MySQL ops/s | MySQL p95 (ms) | MongoDB ops/s | MongoDB p95 (ms) |
| --- | --- | --- | --- | --- | --- |
| hotspot | 1 | 73.55 | 26.68 | 103.33 | 12.49 |
| hotspot | 10 | 121.20 | 263.50 | 485.39 | 24.66 |
| hotspot | 50 | 112.42 | 718.01 | 1433.77 | 135.32 |
| hotspot | 100 | 97.04 | 1386.23 | 1468.27 | 143.00 |
| distributed | 1 | 121.37 | 22.62 | 281.09 | 5.17 |
| distributed | 10 | 839.37 | 15.03 | 1871.11 | 7.82 |
| distributed | 50 | 2151.50 | 28.98 | 1524.56 | 33.19 |
| distributed | 100 | 3291.38 | 38.79 | 2017.66 | 153.58 |

Nguồn số liệu của bảng độc lập với bộ dữ liệu báo cáo tại [../outputs/E3/](../outputs/E3/). Thông tin môi trường thực thi được lưu trong tệp `metadata.json` tương ứng. Mỗi cấu hình có một lần đo; kết quả phản ánh điều kiện CPU, RAM, Docker và tải nền của môi trường đó, không đại diện cho so sánh hiệu năng tổng quát giữa hai DBMS.

## Vị trí kết quả

Các lệnh có tham số `--save` tạo thư mục kết quả riêng tại `experiments/concurrency_control/results/`. Đường dẫn của lượt thực hiện được xuất sau nhãn `Evidence:`.

| Tệp trong thư mục kết quả | Cách sử dụng |
| --- | --- |
| `metadata.json` | Phiên bản Python/driver/DBMS, cấu hình lượt chạy và runtime |
| `summary.json` | Kết luận bộ thực nghiệm qua trường `ok` và kết quả từng lượt |
| E1/E2: `tables/trials.csv` | Stock đầu/cuối, số thành công hoặc commit/abort, `scenario_pass`, `invariant_pass` |
| E1/E2: `raw/trials.jsonl`, `raw/events.log` | Worker, mã lỗi, thứ tự sự kiện và diagnostic đã thu |
| E2 MySQL: `raw/innodb-status-detect-<lượt>.txt` | Trace gốc lấy từ `SHOW ENGINE INNODB STATUS` |
| E3 suite: `tables/summary.csv` | Tổng hợp các cấu hình, throughput, median, p95 và đường dẫn trial |
| E3 từng trial: `raw/measurements.csv` | Một dòng/request; lọc `phase=measured` để tính lại số đo |
| E3 từng trial: `raw/stocks.json` | Tồn kho trước/sau từng pha để đối chiếu số cập nhật |

Mã thoát được đọc qua `$LASTEXITCODE` ngay sau lệnh Python. Giá trị `0` biểu thị bộ thực nghiệm đạt yêu cầu; giá trị khác `0` biểu thị lỗi hoặc bộ thực nghiệm chưa đạt. Khi xuất hiện `DEMO FAIL`, `INVALID`, `unknown>0` hoặc thiếu lượt, cần lưu giữ bằng chứng trước khi thực hiện lại vì dữ liệu sẽ được khởi tạo lại ở lượt tiếp theo. Trạng thái `ok=false` của bộ chưa hoàn tất phải được phân biệt với kết quả của từng lượt đã lưu.

## Kiểm thử tự động

Sau khi hoàn tất cài đặt môi trường và khởi động Docker Desktop, thực hiện bộ kiểm thử tích hợp bằng lệnh:

```powershell
.venv/Scripts/python.exe -X utf8 qa/verify_docker.py
```

Bộ kiểm thử tạo project và volume riêng. Các cổng `3307`, `27018` và `27019` phải khả dụng; không thực hiện đồng thời với các thực nghiệm khác. Phạm vi kiểm tra gồm khởi tạo môi trường, E1, E2 kèm MongoDB profiler, E3, kiểm tra tham số đầu vào và khả năng thực hiện lại sau khi khởi động lại container.

Khi hoàn tất, các container kiểm thử được dừng; volume và kết quả được giữ lại. Cấu hình do bộ kiểm thử tạo mới được chuyển vào thư mục kết quả tương ứng. Tệp `qa/runs/<timestamp>/validation.json` lưu kết luận từng bước, mã thoát và đường dẫn bằng chứng. Quy trình chi tiết được mô tả tại [qa/README.md](qa/README.md). Phạm vi dữ liệu sử dụng trong báo cáo được mô tả tại [README của hồ sơ](../README.md).

## Xử lý sự cố và dừng môi trường

| Hiện tượng | Kiểm tra |
| --- | --- |
| Không kết nối được Docker Engine | Bật Docker Desktop, chờ Engine hoạt động, chạy `docker version` |
| Báo thiếu `.env` / `config.yaml` | Chuẩn bị cấu hình như hướng dẫn; với volume đã có, dùng đúng mật khẩu cũ |
| DB không healthy hoặc không đăng nhập được | Chạy `docker compose ps` và `docker compose logs --tail 100`; kiểm tra cổng và mật khẩu volume |
| E2 MongoDB không thấy primary `rsB2` | Kiểm tra stack `docker-compose.b2.yml` và chạy lại script khởi tạo Replica Set ở bước 3 |
| `check --db both` trả khác `0` sau một lượt thực nghiệm | Lệnh `check` so sánh cả dữ liệu giữa hai DBMS. Cần kiểm tra kết nối và dữ liệu của từng DBMS để xác định nguyên nhân |

Dừng các dịch vụ và giữ nguyên volume để tái sử dụng:

```powershell
docker compose stop
docker compose -f docker-compose.b2.yml stop
```

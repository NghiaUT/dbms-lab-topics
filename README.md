# Hướng Dẫn Chạy Demo Thực Nghiệm 5 Topics (CO3021 — MySQL InnoDB vs. MongoDB WiredTiger)

Thư mục này chứa toàn bộ mã nguồn thực nghiệm cho **Chương 3 (So sánh hai DBMS theo từng Topic)** và **Phụ lục C.1–C.5** trong báo cáo Bài tập lớn Hệ Quản Trị Cơ Sở Dữ Liệu (HK261).

Script điều phối tổng hợp [`run_demo.ps1`](./run_demo.ps1) giúp chạy từng Topic hoặc lần lượt nhiều Topic, kiểm tra cổng và dọn môi trường giữa các lượt. Lệnh `prepare` tải image và cài thư viện trước buổi trình bày.

---

## 1. Cấu trúc thư mục

```text
dbms-lab-topics/
├── run_demo.ps1                              # Script PowerShell điều phối chạy Demo tổng hợp (Menu + CLI)
├── README.md                                 # Tài liệu hướng dẫn sử dụng và danh mục các bài test mặc định
├── topic-1-data-storage-and-management/      # Topic 1: Lưu trữ, nén, ghi hàng loạt & thu hồi không gian
├── topic-2-indexing/                         # Topic 2: Chỉ mục B+Tree, thứ tự cột, Covering Index & Array Index
├── topic-3-query-processing/                 # Topic 3: Xử lý truy vấn Filter, JOIN ($lookup), Aggregation
├── topic-4-transaction/                      # Topic 4: ACID, các mức cô lập, Anomaly (Lost Update, Write Skew) & Crash Recovery
└── topic-5-concurrency/                      # Topic 5: Kiểm soát đồng thời, Lock Wait/Deadlock vs. WriteConflict & Throughput
```

---

## 2. Yêu cầu trước khi chạy

1. Cài **Git**, **Python 3.11+**, **PowerShell 7** và **Docker Desktop** trên máy dùng demo. Mở Docker Desktop, chọn **Linux containers** (cấp tối thiểu 4 GB RAM).
2. Mở **PowerShell 7**. `git --version`, `python --version` và `docker info` phải chạy được. Các lệnh bên dưới dành cho Windows.
3. Các cổng `3306`, `3307`, `13306`, `27017–27019` phải trống. Nếu máy có MySQL ở cổng 3306, xem chế độ tùy chọn `-Rehearsal` ở mục 3.3.

---

## 3. Cách sử dụng `run_demo.ps1`

Mở **PowerShell**. Nếu chưa có repo trên máy:

```powershell
git clone https://github.com/NghiaUT/dbms-lab-topics.git
cd dbms-lab-topics
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass

# Làm trước buổi demo, khi có Internet:
.\run_demo.ps1 prepare
```

`prepare` cài thư viện đúng theo cấu hình từng Topic, tạo cấu hình Topics 2/5 nếu chưa có, tải image và build Topic 4. Lệnh này **không chạy thí nghiệm, không khởi động DB và không xóa volume**. Nếu cài bị ngắt, chạy lại cùng lệnh; `.venv` chỉ được đánh dấu sẵn sàng sau khi cài thành công. Chạy `prepare` lại sau khi `git pull` để cập nhật thư viện/image trước buổi trình bày.

**Hôm demo:** mở PowerShell tại thư mục repo, mở Docker Desktop, rồi dùng menu hoặc chọn một Topic ở dưới. Dữ liệu vẫn được sinh/nạp trực tiếp khi chạy thí nghiệm. Cả 5 Topic có thể kéo dài hơn 10 phút; xem [kết quả diễn tập](docs/DEMO_VERIFICATION.md) để chọn thời lượng phù hợp.

### 3.1. Chạy qua Menu tương tác (Khuyên dùng khi thuyết trình)

```powershell
.\run_demo.ps1
```

Các tùy chọn trong Menu:
- Nhập **`1`**, **`2`**, **`3`**, **`4`**, hoặc **`5`**: Chạy riêng Topic tương ứng.
- Nhập **chuỗi thứ tự cách nhau bằng dấu phẩy** (ví dụ: **`1,4,5`** hoặc **`2,3`**): Chạy liên tục và lần lượt đúng các Topic đã chọn theo thứ tự.
- Nhập **`A`**: Chạy liên tục toàn bộ 5 Topics từ `1 -> 2 -> 3 -> 4 -> 5`.
- Nhập **`P`**: Chuẩn bị thư viện và image trước buổi demo, tương đương lệnh `prepare`.
- Nhập **`F`**: Chuyển đổi qua lại giữa chế độ **Fast Live Demo** (mặc định, tối ưu thời gian khi bảo vệ) và **Full Benchmark** (chạy đủ số vòng lặp như khi thu thập số liệu báo cáo).
- Nhập **`C`**: Dọn sạch toàn bộ Docker containers và volumes của cả 5 Topics.
- Nhập **`Q`**: Thoát chương trình.

### 3.2. Chạy trực tiếp bằng tham số dòng lệnh (CLI)

```powershell
# Chuẩn bị trước khi chạy demo trên máy mới
.\run_demo.ps1 prepare

# Chạy riêng một Topic ở chế độ Fast Live Demo (ví dụ Topic 4)
.\run_demo.ps1 4

# Chạy liên tục cả 5 Topics ở chế độ Fast Live Demo
.\run_demo.ps1 all

# Chạy một Topic ở chế độ Full Benchmark (đầy đủ số lượt lặp như trong báo cáo)
.\run_demo.ps1 5 -FullBenchmark

# Chạy đủ E1-E7 và E5b/E6b của Topic 2
.\run_demo.ps1 2 -FullBenchmark

# Dọn sạch toàn bộ Docker containers & volumes của cả 5 Topics
.\run_demo.ps1 clean
```

### 3.3. Diễn tập trên máy đang có dữ liệu Docker

```powershell
# Mở Docker Desktop, chờ docker info chạy được rồi chạy một lượt trước ngày demo.
docker info
.\run_demo.ps1 prepare -Rehearsal
.\run_demo.ps1 all -Rehearsal

# Hôm demo, mở menu để chọn Topic hoặc nhập chuỗi như 2,3,5.
.\run_demo.ps1 -Rehearsal
```

`-Rehearsal` dùng project Docker riêng cho từng Topic, chỉ dừng container của lượt đó sau khi chạy và **giữ volume**. Topic 5 có hai project riêng cho MongoDB standalone và replica set. MySQL của Topics 1/3/4 dùng cổng **23306**, nên không cần tắt MySQL cục bộ ở cổng 3306. Các cổng `3307`, `13306`, `23306`, `27017–27019` phải trống. Các bài thử vẫn tạo lại dữ liệu thí nghiệm trong project diễn tập.

Lượt đầu tự cài thư viện và tải/build image, nên cần chạy trước khi thuyết trình. Lượt sau dùng lại môi trường Python và image đã tải; script in tổng thời gian từng Topic. Đây là chế độ diễn tập, không phải phép đo thay thế số liệu full benchmark. Lệnh không có `-Rehearsal` vẫn xóa volume như mô tả ở mục 4.

---

## 4. Cơ chế cô lập dữ liệu giữa các Topics và giữa các Tests

Khi chạy liên tục từ Topic này sang Topic khác, `run_demo.ps1` đảm bảo **dữ liệu của các Topic trước hoàn toàn không ảnh hưởng đến Topic sau** thông qua 2 lớp cô lập:

1. **Cô lập cấp Container & Volume giữa các Topics (`Stop-AllTopicsEnvironment`)**:
   - Các Topic sử dụng các phiên bản DBMS, cấu hình (Standalone vs. Replica Set 1 node / 3 node) và ánh xạ cổng khác nhau (nhiều Topic cùng dùng cổng `3306`, `27017`, `27018`, `27019`).
   - Trước khi bắt đầu và ngay sau khi kết thúc mỗi Topic, script tự động chạy `docker compose down -v --remove-orphans` cho toàn bộ các stack.
   - Cờ `-v` xóa bỏ hoàn toàn Docker Volume, giải phóng cổng mạng và làm sạch bộ nhớ đệm (InnoDB Buffer Pool / WiredTiger Cache).
2. **Cô lập cấp Schema / Dữ liệu giữa các Tests trong cùng một Topic**:
   - Trong từng Topic, mỗi kịch bản hoặc mỗi lượt đo (trial) đều gọi hàm khởi tạo lại dữ liệu gốc (`DROP`/`CREATE` bảng hoặc collection, xóa index phụ cũ, nạp lại seed chuẩn) trước khi thực thi.

---

## 5. Chi tiết các bài Test mặc định trong từng Topic (Đối chiếu với Báo cáo)

Dưới đây là danh sách các bài test mặc định được `run_demo.ps1` thực thi ở từng Topic, đối chiếu trực tiếp với các bảng và hình trong **Chương 3** của báo cáo:

### Topic 1 — Data Storage & Management (`Mục 3.1` & `Phụ lục C.1`)
- **Dữ liệu**: 1.000 khách hàng, 500 sản phẩm, 10.000 đơn hàng (~30.000 dòng chi tiết đơn hàng), sinh cố định bằng `seed=42`. MySQL thiết kế chuẩn hóa 3NF (4 bảng), MongoDB thiết kế nhúng `items[]` và `shipping_address` vào `orders` (3 collection).
- **Các bài test mặc định được chạy**:
  1. **Kịch bản B (`scenario_b.py` — Bảng 3.2)**:
     - Nạp 10.000 đơn hàng, chạy `ANALYZE TABLE` / `fsync`, đo dung lượng dữ liệu logic, dung lượng đĩa (`.ibd` Page 16KB không nén vs. `.wt` nén khối 32KB Snappy) và kích thước chỉ mục mặc định.
     - Tạo 2 secondary index `idx_cust_date (customer_id, order_date)` và `idx_status (status)` trên cả hai hệ rồi đo lại tổng dung lượng đĩa và kích thước chỉ mục (Prefix Compression của WiredTiger so với secondary index kèm PK của InnoDB).
  2. **Kịch bản C (`scenario_c.py` — Bảng 3.3 & Bảng C.1)**:
     - Đo thời gian **Bulk INSERT** 10.000 đơn hàng (theo lô 1.000).
     - Đo thời gian **UPDATE** hàng loạt ~2.500 đơn từ `PENDING` sang `PROCESSING`.
     - Đo thời gian **DELETE** ~1.500 đơn có trạng thái `CANCELLED` (MySQL xóa qua `JOIN` trên 2 bảng `order_items` và `orders`; MongoDB xóa trên 1 collection).
     - Đo dung lượng tệp và vùng trống nội bộ chờ tái sử dụng ngay sau khi xóa (`Data_free` trên InnoDB vs. `file bytes available for reuse` / *avail list* do *Copy-on-Write* trên WiredTiger).
     - Thực thi thu hồi không gian bằng `OPTIMIZE TABLE` (MySQL) và `compact` (MongoDB), sau đó đo lại dung lượng đĩa.
     - *(Ở chế độ `Fast Live Demo`, Kịch bản C chạy 1 lượt chi tiết từng bước 1→6; ở chế độ `-FullBenchmark`, Kịch bản C chạy 1 lượt warm-up + 5 lượt đo lấy trung bình ± độ lệch chuẩn).*

---

### Topic 2 — Indexing (`Mục 3.2` & `Phụ lục C.2`)
- **Dữ liệu**: 100.000 sản phẩm (`seed=2612026`) nạp vào `benchmark_db.products` trên cả MySQL 8.4.13 (cổng `13306`) và MongoDB 8.0.34 (cổng `27018`).
- **Các bài test mặc định được chạy** (sử dụng bộ kịch bản trình chiếu `benchmark/live_demo.ps1`):
  1. **Khởi tạo & Kiểm tra (`prepare`, `doctor`, `dataset`)**: Kiểm tra đúng 100.000 bản ghi trên mỗi hệ và in bản ghi mẫu để so sánh cột JSON `tags` (MySQL) với mảng BSON `tags` (MongoDB).
  2. **Thực nghiệm E1 (`live_demo.ps1 1` — Bảng 3.5 & C.3)**: Tra cứu điểm theo `sku`. Quan sát MySQL chuyển từ `ALL` (quét 100.000 dòng) sang `ref` (1 dòng), và MongoDB chuyển từ `COLLSCAN` (100.000 docs) sang `IXSCAN` (1 key, 1 doc).
  3. **Thực nghiệm E3 (`live_demo.ps1 3` — Bảng 3.5 & C.5)**: Truy vấn lọc khoảng giá `100..900` trong một `category` kết hợp sắp xếp `created_at DESC LIMIT 50`. Đối chiếu thứ tự cột `(category, price, created_at)` (phải đọc 7.997 keys rồi `SORT`) với `(category, created_at, price)` (tuân theo quy tắc ESR, bỏ bước `SORT`, dừng sớm sau 57 keys).
  4. **Thực nghiệm E4 (`live_demo.ps1 4` — Trọng tâm chính văn, Bảng 3.6)**: **Covering Index** khi truy vấn lấy `name, price` của danh mục `'Books'`. Đối chiếu index `(category, price)` với index bao phủ `(category, price, name)`: MySQL chuyển sang `Using index` (`Covering index lookup`), MongoDB chuyển sang `PROJECTION_COVERED` (loại bỏ hoàn toàn stage `FETCH`, `totalDocsExamined = 0`).
  5. **Thực nghiệm E7 (`live_demo.ps1 7` — Bảng 3.5 & C.10)**: Tìm các sản phẩm chứa phần tử `'gaming'` trong mảng `tags` (19.981 sản phẩm). Đối chiếu quét tuần tự với **Multi-Valued Index** (`CAST(tags AS CHAR(32) ARRAY)`) trên MySQL và **Multikey Index** (`isMultiKey = true`) trên MongoDB.

Ở chế độ `-FullBenchmark`, Topic 2 gọi `benchmark/bench.py full` để đo **E1–E7 rồi E5b/E6b**. E5b chạy 10 block mỗi DBMS với thứ tự cấu hình xáo theo seed cố định. E6b so sánh plan tự nhiên và quét ép ở bốn mức độ chọn lọc. Kết quả mới được lưu trong các thư mục riêng dưới `topic-2-indexing/benchmark/results/`.

Phần Topic 2 được đồng bộ từ [topic-2-indexing tại commit `94e2ab1`](https://github.com/tiennam-nguyen/topic-2-indexing/tree/94e2ab1aeda47b2e0ffab49a5f9e60c784ecc503). Xem [kết quả thực nghiệm đầy đủ](topic-2-indexing/README.md) và [kịch bản trình chiếu](topic-2-indexing/presentation/README.md).

---

### Topic 3 — Query Processing (`Mục 3.3` & `Phụ lục C.3`)
- **Dữ liệu**: 1.000 khách hàng, 500 sản phẩm, 10.000 đơn hàng và ~20.000 chi tiết đơn hàng trong database `ecommerce`.
- **4 truy vấn khảo sát**:
  1. *Filter*: Lọc sản phẩm có `price > 500` (259 dòng).
  2. *JOIN*: Kết hợp toàn bộ 10.000 đơn hàng với thông tin khách hàng (`INNER JOIN` trên MySQL vs. `$lookup` + `$unwind` trên MongoDB).
  3. *Aggregation*: Tính tổng doanh thu theo từng khách hàng (`GROUP BY` + `SUM` vs. `$group` + `$sum`).
  4. *Customer Filter*: Tìm các đơn hàng của khách hàng `customer_id = 100` (10 dòng).
- **Các bài test mặc định được chạy**:
  1. **Pha 1 — Cấu hình ban đầu (`--phase baseline`, Bảng C.11)**: MySQL có sẵn index khóa chính và khóa ngoại; MongoDB chỉ có index `_id` mặc định. Ghi nhận hiện tượng `$lookup` của MongoDB phải thực hiện 10.000 lần collection scan (`10.000.000` documents examined).
  2. **Tối ưu chỉ mục (`benchmark/indexes.py`, Bảng 3.8)**: Tạo bổ sung 2 chỉ mục `customer_id` trên collection `customers` và `orders` của MongoDB.
  3. **Pha 2 — Cấu hình sau tối ưu (`--phase indexed`, Bảng 3.9)**: Đo lại cả 4 truy vấn và xuất execution plan mới, chứng minh số `totalDocsExamined` của `$lookup` giảm 99,9% (từ `10.000.000` xuống `10.000`) và thời gian JOIN trên MongoDB giảm hơn 80% nhưng MySQL vẫn giữ lợi thế ở phép JOIN quan hệ.
  - *(Chế độ `Fast Live Demo` chạy 1 warm-up + 5 lượt đo/pha để giảm thời gian trình bày; tổng thời gian còn gồm khởi động và nạp dữ liệu; chế độ `-FullBenchmark` chạy 5 warm-up + 30 lượt đo/pha đúng như báo cáo).*

---

### Topic 4 — Transaction (`Mục 3.4` & `Phụ lục C.4`)
- **Dữ liệu & Môi trường**: Sử dụng **nguyên văn lược đồ 16 bảng của ứng dụng bán nội thất Luxury** (`schema.sql` & `indexes.sql`) trên MySQL 8.4.2 (`tx-mysql`) và ánh xạ sang **8 collection** kèm JSON Schema Validator trên cụm **MongoDB 8.0.23 Replica Set 3 node** (`tx-lab`).
- **Các bài test mặc định được chạy**:
  - **Ở chế độ `Fast Live Demo`**: launcher truyền `--reps 3 --orders 150 --warmup 40 --threads 4 --per-thread 40`. Chạy **22/24 test**, gồm **18 test Kịch bản A & B** cộng với **4 test C2/C3** trên hai DBMS; hai test C1 được đánh dấu SKIP. Thời gian phụ thuộc máy và có thể kéo dài vài phút:
    - **A1 (Bảng 3.11)**: Đặt đơn gồm sofa + 2 bàn Venice khi Showroom Q1 chỉ còn 1 bàn → Kiểm chứng tính nguyên tử (`OUT_OF_STOCK` / CHECK `3819` trên MySQL và Validator `121` trên MongoDB hoàn tác toàn bộ lượt giữ chỗ sofa trước đó; hiện tượng "đơn ma" nếu MongoDB không dùng multi-document transaction).
    - **A2 (Bảng 3.11)**: Lỗi giữa giao dịch nhưng code tự quản lý bỏ qua lỗi rồi vẫn `COMMIT` → MySQL chỉ rollback câu lệnh lỗi và lưu "đơn ma" 580 triệu (nếu không bọc trong `withTransaction` / `EXIT HANDLER`), trong khi MongoDB tự hủy toàn bộ transaction (`NoSuchTransaction 251`).
    - **A3 & A4 (Bảng C.15)**: Xử lý đổi kho xuất từng phần bằng `SAVEPOINT` (MySQL hỗ trợ, MongoDB không có savepoint) và hành vi DDL (`CREATE TABLE` ngầm commit trên MySQL vs. `createIndex` bị từ chối trong transaction trên MongoDB).
    - **B1 & B2 (Bảng 3.10 & C.16)**: Kiểm chứng *Dirty Read*, *Non-Repeatable Read* và *Phantom Read* qua các mức cô lập `READ UNCOMMITTED`, `READ COMMITTED`, `REPEATABLE READ` (InnoDB) và `Snapshot` (WiredTiger).
    - **B3 (Bảng 3.12)**: **Lost Update** khi 2 khách cùng đặt chiếc sofa Lawson 240 — đối chiếu đọc-rồi-ghi bị mất lượt với `SELECT ... FOR UPDATE`, `optimistic version` và cơ chế `atomic conditional UPDATE` hiện tại của ứng dụng trên MySQL, cùng cơ chế tự phát hiện `WriteConflict (112)` trên MongoDB.
    - **B4 (Bảng 3.12)**: **Write Skew** khi 2 nhân viên cùng lập lịch thanh toán khoản final 294,5 triệu cho đơn #1 — đối chiếu lỗi vượt tổng tiền ở `REPEATABLE READ` / collection rời với cách khóa dòng cha `orders` bằng `FOR UPDATE` (MySQL) và cách nhúng mảng `payments[]` vào cùng document `orders` (MongoDB).
    - **B5 (Bảng C.16)**: Deadlock `1213` khi khóa ngược chiều vs. cách sắp xếp dòng hàng theo `variant_id` để triệt tiêu deadlock; sự khác biệt khi hết `innodb_lock_wait_timeout` (`1205`).
    - **C2 & C3 (Bảng C.18, C.19 & Hình 3.6)**: So sánh thông lượng đặt hàng tuần tự và thông lượng dưới tranh chấp cao (nhiều luồng cùng mua một mẫu sofa, đảm bảo không bán vượt tồn kho).
  - **Ở chế độ `Full Benchmark` (`-FullBenchmark` -> `python run.py --allow-crash`)**: Chạy đủ **24/24 test** với 5 vòng lặp chuẩn (1.000 đơn ở C2, 8 luồng × 100 đơn ở C3) và chạy thêm **C1 (`kill -9` database server ngay giữa giao dịch)** để trích xuất nhật ký phục hồi 3 pha ARIES (Redo/Undo) của MySQL và quá trình bầu chọn Primary mới (Failover) của MongoDB Replica Set.

---

### Topic 5 — Concurrency Control (`Mục 3.5` & `Phụ lục C.5`)
- **Dữ liệu & Môi trường**: MySQL 8.4.13 (`127.0.0.1:3307`), MongoDB 8.0.34 Standalone (`127.0.0.1:27018` cho E1, E3) và MongoDB 8.0.34 Replica Set `rsB2` (`127.0.0.1:27019` cho E2).
- **Các bài test mặc định được chạy**:
  1. **Thực nghiệm E1 (`run.py safe --repetitions 20` — Bảng 3.14 & C.21)**:
     - Khởi tạo sản phẩm có `stock = 1`, cho 2 luồng đồng thời gửi yêu cầu mua hàng lặp lại qua 20 lượt trên cả MySQL (`UPDATE ... WHERE stock >= 1`) và MongoDB (`update_one({"stock": {"$gte": 1}}, {"$inc": {"stock": -1}})`).
     - Kiểm chứng 20/20 lượt có đúng 1 yêu cầu thành công (`success_count = 1`), 1 yêu cầu báo hết hàng (`out_of_stock_count = 1`), tồn kho cuối `stock_after = 0` (`DEMO PASS`, `INVARIANT PASS`).
  2. **Thực nghiệm E2.1 (`run.py b2 --variant wait --repetitions 3` — Bảng 3.16 & C.22)**:
     - Hai giao dịch A và B cùng cập nhật sản phẩm 1 từ tồn kho ban đầu `(10, 10)`.
     - Kiểm chứng MySQL buộc B chờ khóa `X,REC_NOT_GAP` của A rồi cả hai cùng commit đạt tồn kho cuối **`(8, 10)`** (`SERVER_LOCK_WAIT_CONFIRMED`), trong khi MongoDB trả lỗi `WriteConflict (112)` hủy B ngay lập tức và chỉ A commit nên tồn kho cuối là **`(9, 10)`** (`WRITE_CONFLICT_112_ABORTED`).
  3. **Thực nghiệm E2.2 (`run.py b2 --variant detect --repetitions 3` — Bảng 3.15, 3.16 & C.23)**:
     - Giao dịch A cập nhật sản phẩm theo thứ tự `1 -> 2`, giao dịch B cập nhật theo thứ tự ngược lại `2 -> 1` từ tồn kho `(10, 10)`.
     - Kiểm chứng MySQL phát hiện bế tắc vòng tròn (`Deadlock 1213`), chọn 1 giao dịch làm nạn nhân để rollback toàn bộ và cho giao dịch kia hoàn tất (`DEADLOCK_1213_ROLLED_BACK`); MongoDB phát hiện `WriteConflict (112)` khi chạm tài liệu thứ hai và hủy 1 giao dịch. Cả hai DBMS đều bảo toàn tính nguyên tử với tồn kho cuối **`(9, 9)`**.
  4. **Thực nghiệm E3 (`run.py benchmark` — Hình 3.7 & Bảng C.25, C.26)**:
     - Đo thông lượng (`ops/s`) và độ trễ phân vị (`median`, `p95`) trên 2 kịch bản tải: **Tải tập trung (`hotspot` — 1 sản phẩm)** và **Tải phân tán (`distributed` — 1.000 sản phẩm)**.
     - *(Ở chế độ `Fast Live Demo`, E3 chạy ở 2 mức đồng thời đại diện `1` và `50` workers với `300` operations để hoàn tất nhanh trong buổi thuyết trình; ở chế độ `-FullBenchmark`, E3 chạy đầy đủ ma trận 16 cấu hình `1, 10, 50, 100` workers × `1.000` operations + `100` warm-up như trong báo cáo).*

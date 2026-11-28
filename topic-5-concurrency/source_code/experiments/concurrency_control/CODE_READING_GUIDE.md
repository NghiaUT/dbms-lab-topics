# Hướng dẫn đọc mã nguồn Concurrency Control

## 1. Cấu trúc

| Thực nghiệm trong báo cáo | File chạy |
| --- | --- |
| E1 — Sản phẩm cuối | [b1.py](b1.py) |
| E2 — Tranh chấp Transaction | [b2.py](b2.py), [b2_mysql.py](b2_mysql.py) |
| E3 — Hiệu suất | [b3.py](b3.py) |

Tên file và nhãn B1/B2/B3 trong mã nguồn được giữ nguyên để đối chiếu output. Chúng tương ứng E1/E2/E3 trong báo cáo.

Phần dùng chung cho cả ba bài:

- [run.py](run.py): đọc tham số và gọi đúng thực nghiệm.
- [common/config.py](common/config.py): cấu hình và kiểm tra database thực nghiệm.
- [common/database.py](common/database.py): mở kết nối, tạo fixture, reset, đọc dữ liệu và thông tin server.
- [common/output.py](common/output.py): log, JSON/CSV và lọc thông báo lỗi.
- `setup/`, Compose và cấu hình YAML: chuẩn bị môi trường, không điều phối thread.

## 2. B1 — Đọc một file

Mở [b1.py](b1.py), đọc theo thứ tự:

1. `run_workers()` → hàm lồng `worker(index)`: một thread đại diện một khách.
2. Nhánh MySQL: connection riêng, `cursor.execute("UPDATE products ...")` gửi SQL thật đến MySQL. Nhánh MongoDB: `update_one()` trên client dùng chung.
3. `ready.wait()`: đợi các worker sẵn sàng rồi cùng gửi update. DBMS thực hiện việc bảo vệ cập nhật; barrier Python chỉ điều phối thời điểm.
4. `changed_count`: bằng 1 mới được báo thành công; bằng 0 là hết hàng trong fixture đã xác nhận tồn tại.
5. `evaluate()`: đủ kết quả worker, stock giảm đúng số thành công, không có lỗi/kết quả ghi chưa rõ.
6. `run_suite()`: reset trước mỗi lượt → đọc BEFORE → chạy worker → đọc AFTER → kiểm tra → in/lưu kết quả.

```text
run.py safe
  → b1.run_suite()
    → reset và đọc stock
    → b1.run_workers()
      → worker W1 / W2 → SQL hoặc update_one
    → b1.evaluate() → log và kết quả
```

Các nhánh `ready.abort()`, timeout và `finally` bảo đảm lỗi một worker không để worker khác chờ vô hạn và connection được đóng. Bản race cố ý lỗi không còn là action hay module chạy.

## 3. B2 — Hai file, chia theo cơ chế DBMS

Bắt đầu ở [b2.py](b2.py) → `run_trial()`:

1. Reset `b2_products` về 10/10, đọc BEFORE.
2. Gọi `mysql_workers()` hoặc `mongodb_workers()` tùy DBMS.
3. Với MySQL deadlock, lấy trace và đối chiếu connection ID.
4. Với biến thể `retry`, sau lượt xung đột mới chạy lại toàn transaction bị hủy.
5. Đọc AFTER và gọi `evaluate()`; `run_suite()` chịu trách nhiệm lặp và lưu kết quả.

### MySQL

Mở [b2_mysql.py](b2_mysql.py) → `mysql_workers()` → `worker(name)`.

- Mỗi worker mở connection riêng, bắt đầu transaction và gửi SQL `UPDATE b2_products ...`.
- `wait`: A cập nhật sản phẩm 1 rồi giữ transaction mở; B thử cập nhật cùng sản phẩm. Luồng điều phối đọc `data_lock_waits`, xác nhận B chờ A, rồi phát `release` để A commit.
- `detect`/`retry`: A cập nhật theo thứ tự 1→2; B theo thứ tự 2→1. `first_updates` hẹn cả hai sau update đầu để dựng vòng chờ. Lỗi 1213 được ghi nhận là transaction bị rollback.
- `--hold-seconds` mở khoảng quan sát MySQL wait; read timeout và lock timeout được tăng theo khoảng giữ để không cắt ngang phép thử.
- `DockerDiagnostics` đọc diagnostic bằng tài khoản quản trị trong container; worker dùng tài khoản thực nghiệm. UUID được kiểm tra trước reset.
- `deadlock_trace_matches()` chỉ nhận trace có đúng connection ID của lượt đang chạy.

### MongoDB

Trong [b2.py](b2.py), đọc `mongodb_workers()` → `worker(name)`.

- Hai worker dùng session riêng và transaction tường minh; không dùng callback tự retry.
- `wait`: A cập nhật sản phẩm 1, B cập nhật cùng document; B gặp code 112 thì abort, A tiếp tục commit.
- `detect`/`retry`: mỗi bên cập nhật sản phẩm đầu khác nhau. A thử document B đang sửa và bị hủy vì write conflict; B tiếp tục cập nhật document còn lại rồi commit.
- `comment="B2:<variant>:<worker>"` gắn nhãn cho lệnh update, giúp tìm trong profiler MongoDB. Mã lỗi trong `system.profile` do server ghi.
- Các `Event` biểu diễn lịch A/B. `failed` và timeout hủy lịch nếu một bước không hoàn tất.

```text
run.py b2
  → b2.run_suite() → b2.run_trial()
    → b2_mysql.mysql_workers() hoặc b2.mongodb_workers()
    → tùy chọn retry toàn transaction
    → b2.evaluate() → log, CSV và diagnostic
```

Hướng dẫn chạy, điểm dừng chụp ảnh và kết quả dự kiến: [B2_GUIDE.md](B2_GUIDE.md).

## 4. B3 — Luồng đo và metrics trong cùng file

Mở [b3.py](b3.py), đọc theo thứ tự:

1. `workload_requests()`: list product ID; hotspot luôn ID=1, distributed xoay vòng 1–1.000 rồi shuffle.
2. `run_requests()` → `worker(index)`: mỗi worker xử lý các chỉ số `index, index+workers, ...`.
3. Connection/handle được chuẩn bị trước `ready.wait()`. `start_timer()` ghi mốc xuất phát của pha đo.
4. Nhánh MySQL gửi SQL conditional UPDATE; nhánh MongoDB gửi `update_one()` với `w=1, j=true`. Latency được đo quanh lời gọi DB.
5. `finished[index]`: mốc kết thúc request cuối của worker, trước cleanup connection.
6. `run_trial()`: warm-up và pha đo gọi `run_requests()` riêng, reset trước từng pha, kiểm tra stock sau từng pha.
7. `evaluate_benchmark()`, `latency_stats()`: đủ request/đúng phân công, đúng stock từng sản phẩm, throughput, median, p95 nearest-rank.
8. `run_suite()`: lặp workload/worker/DBMS/lượt; dừng nếu một lượt invalid.

```text
run.py benchmark
  → b3.run_suite() → b3.run_trial()
    → sinh requests
    → reset → run_requests() → kiểm tra [warm-up]
    → reset → run_requests() → kiểm tra [đo]
    → lưu measurements, stocks và summary
```

B3 không sleep giữa request, không retry phép trừ khi kết quả ghi chưa rõ và không in log từng request trong pha đo. N=1.000 distributed chỉ có một request/sản phẩm; số worker không đồng nghĩa số socket MongoDB đã đo.

## 5. File kết quả

B2 sử dụng output lệnh trong Workbench/Compass làm bằng chứng chính; events log Python là hỗ trợ. Query và cách xuất output được mô tả trong [B2_GUIDE.md](B2_GUIDE.md).

`--save` in đường dẫn `Evidence:`. B1/B2 có events log, trial JSONL và CSV; B2 MySQL có thêm trace khi deadlock. B3 có measurements CSV, stock JSON và summary CSV. Cấu trúc chi tiết nằm trong [README](../../README.md).

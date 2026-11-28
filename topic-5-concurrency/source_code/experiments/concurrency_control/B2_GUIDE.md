# E2 — Quan sát và lưu bằng chứng trực tiếp từ DBMS

Tên CLI, file và nhãn comment B2 được giữ nguyên theo mã nguồn. Quy trình dưới đây hướng dẫn lượt chạy mới; số lượt đã hoàn tất trong báo cáo được ghi tại [README của hồ sơ](../../../README.md).

## 1. Bằng chứng cần thu

Python điều phối hai transaction A/B. Kết quả lệnh trong Workbench/Compass là bằng chứng chính; thông báo `PASS`, `COMMITTED` hoặc `WRITE_CONFLICT_112_ABORTED` do Python in chỉ là thông tin hỗ trợ.

| Tình huống | DBMS | Bằng chứng trực tiếp | Stock đầu → cuối (sản phẩm 1, 2) |
| --- | --- | --- | --- |
| Cùng sản phẩm (`wait`) | MySQL | Query `performance_schema.data_lock_waits` trong lúc B chờ A | 10/10 → 8/10 |
| Hai sản phẩm (`detect`) | MySQL | `SHOW ENGINE INNODB STATUS`, phần `LATEST DETECTED DEADLOCK` | 10/10 → 9/9 |
| Cùng sản phẩm (`wait`) | MongoDB | Query `system.profile` thấy `errCode: 112`, `errName: "WriteConflict"` | 10/10 → 9/10 |
| Hai sản phẩm (`detect`) | MongoDB | Query `system.profile` thấy lỗi 112 và các update trong transaction | 10/10 → 9/9 |

Mỗi trường hợp chạy ba lượt. Mỗi lượt lưu output DBMS; ảnh có thể chọn lượt 1 đại diện. Đặt tên file có DBMS, tình huống và số lượt. Các giá trị trong bảng là tiêu chí cần kiểm chứng, không phải kết quả mặc định.

## 2. Chuẩn bị màn hình

Giữ Docker hoạt động. Mở terminal ở root dự án để chạy Python và nhấn Enter. Không cập nhật hoặc reset dữ liệu từ GUI khi Python đang chạy.

- Workbench: kết nối `127.0.0.1:3307`, user `root`, mật khẩu `DBMS_MYSQL_ROOT_PASSWORD` từ `.env`. Kết nối quản trị dùng để quan sát Performance Schema và InnoDB status; worker Python vẫn dùng `dbms_user`.
- Compass: kết nối MongoDB B2 cổng 27019 bằng `dbms_admin`, mật khẩu `DBMS_MONGO_ROOT_PASSWORD`, Authentication Database `admin`. Mở shell `mongosh` trong Compass. Tài khoản quản trị dùng bật/đọc profiler; worker Python vẫn dùng tài khoản thực nghiệm.

URI Compass, nhập mật khẩu riêng trong Authentication:

```text
mongodb://127.0.0.1:27019/?directConnection=true&replicaSet=rsB2&authSource=admin
```

B2 dùng bảng/collection `dbms_concurrency.b2_products`. MongoDB standalone cổng 27018 thuộc B1/B3, không dùng ở đây.

Mỗi lệnh Python dưới đây tạo thư mục và in `Thư mục kết quả:`. Mở thư mục đó trong File Explorer; lưu output DBMS vào `raw/` và ảnh vào `screenshots/`. Không ghi đè các file Python đã tạo.

## 3. MySQL — Cùng một sản phẩm, quan sát chờ khóa

### Bước 1 — Chuẩn bị hai query trong Workbench

Query dữ liệu:

```sql
SELECT id, name, stock
FROM dbms_concurrency.b2_products
ORDER BY id;
```

Query bằng chứng chờ khóa:

```sql
SELECT
    w.REQUESTING_ENGINE_TRANSACTION_ID AS waiting_trx,
    w.BLOCKING_ENGINE_TRANSACTION_ID AS blocking_trx,
    l.OBJECT_SCHEMA, l.OBJECT_NAME,
    l.LOCK_TYPE, l.LOCK_MODE, l.LOCK_DATA
FROM performance_schema.data_lock_waits AS w
JOIN performance_schema.data_locks AS l
  ON l.ENGINE = w.ENGINE
 AND l.ENGINE_LOCK_ID = w.REQUESTING_ENGINE_LOCK_ID
WHERE l.OBJECT_SCHEMA = 'dbms_concurrency'
  AND l.OBJECT_NAME = 'b2_products';
```

### Bước 2 — Chạy Python và chụp dữ liệu đầu

```powershell
.venv/Scripts/python.exe -X utf8 experiments/concurrency_control/run.py b2 --db mysql --variant wait --hold-seconds 60 --repetitions 3 --pause --save
```

Ở lời nhắc đầu tiên, Python đã reset nhưng chưa chạy worker. Chạy query dữ liệu trong Workbench: stock=10/10. Lưu ảnh `mysql-wait-r1-before.png`, xuất Result Grid thành `raw/mysql-wait-r1-before.csv`.

### Bước 3 — Chụp bằng chứng chờ khóa trong 60 giây

Nhấn Enter ở terminal rồi chuyển ngay sang Workbench, chạy query chờ khóa. Nếu chạy quá sớm chưa có hàng, chạy lại sau một giây.

Trong lúc B bị chặn, query phải có hàng cho `b2_products`, gồm transaction đang chờ và transaction giữ khóa. `LOCK_DATA` xác định dữ liệu khóa được server báo. Chụp cả query và Result Grid: `mysql-wait-r1-lock-wait.png`; xuất kết quả thành `raw/mysql-wait-r1-lock-wait.csv`.

Python giữ khóa 60 giây sau khi xác nhận chờ khóa rồi mới cho A commit. Có thể dùng `--hold-seconds 120` nếu cần hai phút. Không dùng khoảng giữ khóa này làm số đo hiệu suất.

### Bước 4 — Chụp dữ liệu cuối

Khi Python dừng sau lượt, chạy query dữ liệu: stock=8/10. Lưu `mysql-wait-r1-after.png` và `raw/mysql-wait-r1-after.csv`.

Nhấn Enter để sang lượt 2, thực hiện lại quy trình. Đổi `r1` thành `r2`/`r3` khi lưu. Query chờ khóa sau khi worker kết thúc thường không còn hàng; phải thu ở bước 3.

## 4. MySQL — Hai sản phẩm, quan sát deadlock

Chạy:

```powershell
.venv/Scripts/python.exe -X utf8 experiments/concurrency_control/run.py b2 --db mysql --variant detect --repetitions 3 --pause --save
```

1. Ở điểm dừng đầu, chạy SELECT trong Workbench, lưu stock=10/10.
2. Nhấn Enter cho Python dựng lịch hai transaction. Đợi điểm dừng sau lượt.
3. Trong Workbench chạy lệnh dưới đây, mở toàn bộ nội dung cột `Status`:

   ```sql
   SHOW ENGINE INNODB STATUS;
   ```

4. Tìm `LATEST DETECTED DEADLOCK`: lưu phần hai transaction, câu UPDATE, khóa giữ/chờ và `WE ROLL BACK TRANSACTION`. Chụp `mysql-detect-r1-deadlock.png`; copy nguyên nội dung `Status` thành `raw/mysql-detect-r1-status.txt`.
5. Chạy SELECT, lưu stock=9/9. Sau khi lưu xong mới nhấn Enter sang lượt tiếp theo.

Đây là trace do InnoDB cung cấp. Victim không cố định là A hay B. Đối chiếu `MySQL thread id` với connection ID của lượt chạy trong dữ liệu hỗ trợ Python. Trace gần nhất có thể bị lượt sau thay thế, nên lấy ngay sau từng lượt.

Python cũng tự lưu `raw/innodb-status-detect-<lượt>.txt`, lấy từ chính `SHOW ENGINE INNODB STATUS`. Đây là bản sao diagnostic server, khác với thông báo trạng thái do ứng dụng tự đặt tên.

## 5. MongoDB — Thu lỗi gốc từ profiler trong Compass

### Bước 1 — Bật profiler trước khi chạy

Trong shell Compass của kết nối quản trị B2, chạy:

```javascript
var b2db = db.getSiblingDB("dbms_concurrency");
var b2ProfileBefore = b2db.getProfilingStatus();
b2db.setProfilingLevel(2, {
  filter: { ns: "dbms_concurrency.b2_products" }
});
```

Giữ nguyên shell này tới khi khôi phục cấu hình ở bước cuối. Profiler chỉ lọc thao tác trên collection B2. Các bản ghi được MongoDB ghi vào `system.profile`, không do Python tạo. Không dùng profiler trong phép đo B3.

### Bước 2 — Chạy tình huống cùng một sản phẩm

```powershell
.venv/Scripts/python.exe -X utf8 experiments/concurrency_control/run.py b2 --db mongodb --variant wait --repetitions 3 --pause --save
```

Ở điểm dừng đầu của mỗi lượt, trong Compass chạy:

```javascript
var b2Start = new Date();
b2db.b2_products.find({}, { _id: 1, name: 1, stock: 1 }).sort({ _id: 1 }).toArray();
```

Chụp output stock=10/10: `mongodb-wait-r1-before.png`. Biến `b2Start` đánh dấu lượt đang quan sát để không lấy nhầm log cũ. Cập nhật biến này ở đầu từng lượt.

Nhấn Enter ở terminal. Khi Python dừng sau lượt, chạy trong Compass:

```javascript
b2db.system.profile.find(
  {
    ts: { $gte: b2Start },
    ns: "dbms_concurrency.b2_products",
    op: "update"
  },
  {
    _id: 0, ts: 1, ns: 1, command: 1,
    errCode: 1, errName: 1, errMsg: 1, writeConflicts: 1
  }
).sort({ ts: 1 }).toArray();
```

Lưu toàn bộ output của query vào `raw/mongodb-wait-r1-profiler.txt` hoặc JSON; chụp query và bản ghi có `errCode: 112`, `errName: "WriteConflict"`, `errMsg`. Các trường lỗi này do MongoDB ghi. `command.comment` là nhãn worker do ứng dụng gửi kèm để đối chiếu A/B, không phải kết luận của server.

Chạy lại query dữ liệu, chụp stock=9/10. Nhấn Enter sang lượt 2, lặp lại; giữ đủ output ba lượt. Profiler là collection capped, cần xuất bản ghi ngay sau từng lượt trước khi dữ liệu cũ bị ghi đè.

### Bước 3 — Chạy tình huống hai sản phẩm

Giữ profiler đang bật, chạy:

```powershell
.venv/Scripts/python.exe -X utf8 experiments/concurrency_control/run.py b2 --db mongodb --variant detect --repetitions 3 --pause --save
```

Lặp đúng bước 2, đổi `wait` thành `detect` trong tên file. Stock đầu=10/10; cuối=9/9. Profiler có update đầu của mỗi worker, lỗi WriteConflict 112 của A và update tiếp theo của B.

Một bản ghi update thành công trong profiler chưa có nghĩa transaction đã commit. Đối chiếu toàn bộ thao tác, lỗi và stock cuối để kiểm chứng cập nhật đầu của transaction bị hủy không còn tồn tại. Không gọi WriteConflict 112 là deadlock 1213 của MySQL.

### Bước 4 — Khôi phục profiler sau khi lưu xong

Trong cùng shell Compass:

```javascript
b2db.setProfilingLevel(b2ProfileBefore.was, {
  slowms: b2ProfileBefore.slowms,
  sampleRate: b2ProfileBefore.sampleRate,
  filter: b2ProfileBefore.filter || "unset"
});
b2db.getProfilingStatus();
```

Khi cấu hình đầu là mặc định, kết quả phải về mức `was: 0` và không còn filter. Giữ các bản ghi đã xuất; không xóa log để chuẩn bị lượt mới.

`db.currentOp()` là quan sát tức thời, không phải lịch sử lỗi. Có thể dùng thêm khi transaction còn mở; một kết quả rỗng sau thực nghiệm không bác bỏ write conflict đã được profiler ghi nhận.

## 6. Lưu và trình bày

Mỗi trường hợp có ba bộ output dữ liệu đầu/cuối và diagnostic DBMS, nằm trong thư mục `Evidence:` tương ứng. Ảnh nên có cả câu lệnh và kết quả, tên file chứa số lượt.

| Trường hợp | Output gốc phải giữ |
| --- | --- |
| MySQL wait | SELECT đầu/cuối và Result Grid query chờ khóa |
| MySQL detect | SELECT đầu/cuối và nội dung InnoDB Status |
| MongoDB wait/detect | Query dữ liệu đầu/cuối và bản ghi profiler, gồm lỗi 112 |

Ảnh có thể lấy một lượt đại diện, nhưng phải giữ output của đủ ba lượt. `metadata.json`, `summary.json`, `raw/events.log`, `raw/trials.jsonl`, `tables/trials.csv` của Python là tài liệu hỗ trợ đối chiếu; không dùng ảnh `DEMO PASS` thay cho diagnostic DBMS.

Bảng báo cáo ghi DBMS, tình huống, số lượt thực hiện/đạt, hành vi server, stock đầu/cuối và tên thư mục bằng chứng. Không dùng số giả định hoặc tự viết một dòng lỗi mẫu làm log thực nghiệm.

## 7. Phần bổ sung và môi trường

`retry` là phần bổ sung, chạy sau bốn trường hợp chính. Stock cuối dự kiến 8/8 sau một lần Python chạy lại toàn transaction đã bị hủy. Muốn trình bày phần này cũng lấy dữ liệu và diagnostic trực tiếp, ghi rõ retry là hành vi ứng dụng.

Nếu container dừng hoặc chưa khởi tạo MongoDB B2, từ root dự án chạy:

```powershell
docker compose start mysql
docker compose -f docker-compose.b2.yml up -d --wait --wait-timeout 60 --pull never mongodb
docker compose -f docker-compose.b2.yml exec -T mongodb mongosh --quiet --host 127.0.0.1 --file /opt/b2/setup-mongodb.js
```

Lệnh cuối cần trả `replicaSet: 'rsB2'`, `primary: true`. Chỉ thực hiện một thực nghiệm tại một thời điểm và đóng transaction tự mở trong GUI trước khi chạy.

Nguồn: [MySQL data_lock_waits](https://dev.mysql.com/doc/refman/8.4/en/performance-schema-data-lock-waits-table.html), [MySQL SHOW ENGINE](https://dev.mysql.com/doc/refman/8.4/en/show-engine.html), [MongoDB Database Profiler](https://www.mongodb.com/docs/v8.0/reference/database-profiler/).

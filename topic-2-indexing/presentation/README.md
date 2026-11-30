# Kịch bản trình chiếu Indexing

Cùng 100.000 sản phẩm trên MySQL/InnoDB và MongoDB/WiredTiger. Phần trình chiếu đi từ dữ liệu thật đến bốn thay đổi index có thể đọc ngay trên terminal. Chạy các lệnh PowerShell từ thư mục gốc đã clone. [Kết quả đo đầy đủ E1–E7](../benchmark/docs/BENCHMARK_RESULTS.md)

## 1. Chuẩn bị trên máy Windows, trước buổi trình bày

1. Cài **Git**, **Python 3.11** và **Docker Desktop**. Mở Docker Desktop và chờ Linux engine chạy. Dùng PowerShell để chạy lần lượt các lệnh sau.
2. Tải repo về, tạo môi trường Python và cài thư viện. Nếu đã clone repo, vào thư mục đó và chạy `git pull` trước khi cài thư viện.

```powershell
git clone https://github.com/tiennam-nguyen/topic-2-indexing.git
cd topic-2-indexing
py -3.11 -m venv benchmark/.venv
.\benchmark\.venv\Scripts\python.exe -m pip install -r benchmark/requirements.txt
```

3. Bật hai container và nạp dữ liệu gốc. Lần đầu cần mạng để tải hai image đã khóa bằng digest. `prepare` tạo cấu hình đăng nhập cục bộ và nạp lại `benchmark_db.products` trên cả hai hệ.

```powershell
.\benchmark\live_demo.ps1 prepare
.\benchmark\live_demo.ps1 doctor
```

Khi `doctor` hiện **100,000 products** ở cả MySQL và MongoDB, thử cả kịch bản một lượt. Hai cổng cục bộ dành cho bài là **13306** và **27018**. Nếu PowerShell chặn chạy `.ps1`, chạy lệnh sau trong cửa sổ PowerShell hiện tại rồi thử lại.

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

## 2. Hôm demo, chạy từng lệnh theo thứ tự

Mở Docker Desktop và PowerShell ở thư mục clone. Tăng cỡ chữ, đóng các lượt benchmark khác. Lệnh `up` bật lại container với dữ liệu đã nạp, sau đó `doctor` kiểm tra kết nối và số bản ghi.

```powershell
.\benchmark\.venv\Scripts\python.exe benchmark/bench.py up
.\benchmark\live_demo.ps1 doctor
```

**Mở đầu bằng dataset.** Chỉ vào `sku`, `category`, `price`, `created_at` và mảng `tags`. MySQL lưu một sản phẩm thành một dòng có cột JSON, còn MongoDB lưu sản phẩm thành một document có mảng `tags`.

```powershell
.\benchmark\live_demo.ps1 dataset
```

**E1 · Tìm một SKU.** Cùng trả đúng một sản phẩm. Chỉ vào MySQL `ALL → ref` và MongoDB `COLLSCAN → IXSCAN`, từ 100.000 document xuống một document. `bench_0` là tên index được tạo lại cho cấu hình đang hiện; dòng `DB index state` đọc lại trực tiếp trạng thái index phụ thực tế từ DBMS ngay sau khi cấu hình mỗi phương án A/B.

```powershell
.\benchmark\live_demo.ps1 1
```

**E3 · Lấy 50 sản phẩm mới nhất trong một khoảng giá.** Với `category` cố định, index ưu tiên ngày đọc theo thứ tự cần trả, kiểm tra giá rồi dừng khi đủ 50. Index ưu tiên giá đọc các key trong khoảng giá trước. Ngày chỉ có thứ tự trong từng nhóm giá nên cần chọn và sắp top 50. Chỉ vào `SORT` và số key/dòng đầu vào thực tế.

```powershell
.\benchmark\live_demo.ps1 3
```

**E4 · Trả `name, price` của Books.** Hai plan MySQL đều có thể tra index theo category. Index A thiếu `name` nên phải lấy bản ghi InnoDB. Index B trả luôn hai cột, thể hiện qua `Using index` và `Covering index lookup`. MongoDB thể hiện rõ ở `FETCH` biến mất và số document đã đọc về 0.

```powershell
.\benchmark\live_demo.ps1 4
```

**E7 · Tìm tag `gaming` trong mảng.** Cùng trả 19.981 sản phẩm. Chỉ vào MySQL chuyển từ quét 100.000 dòng để lọc sang lookup trên `CAST(tags AS CHAR(32) ARRAY)`. MongoDB dùng index `tags` thường, plan báo `isMultiKey=true`. Cả hai vẫn phải lấy dữ liệu sản phẩm đầy đủ cho kết quả.

```powershell
.\benchmark\live_demo.ps1 7
```

Mỗi trạng thái A/B in thêm dòng `DB index state` đọc lại trực tiếp từ DB, và dòng `Thời gian thực thi DBMS` A → B **trong từng DBMS** là thời gian thực thi của một lượt executing-plan (không phải trung vị benchmark). Khi thuyết trình, luôn dùng đường truy cập, số key/document và bước SORT/FETCH để giải thích cơ chế trước khi nhìn thời gian. Dùng `core` để diễn tập bốn bài liền, hoặc `tight` để thu gọn còn E1 → E4 → E7.

## 3. Khi giảng viên muốn xem thêm

```powershell
.\benchmark\live_demo.ps1 3 -Engine mongodb -Raw  # Xem LIMIT/SORT, indexBounds và FETCH
.\benchmark\live_demo.ps1 4 -Engine mysql -Raw    # So Index lookup với Covering index lookup
.\benchmark\live_demo.ps1 7 -Engine mysql -Raw    # Xem biểu thức MVI và iterator trả dòng
.\benchmark\live_demo.ps1 7 -Engine mongodb -Raw  # Xem isMultiKey và executionStats
```

Thêm `-Step` để dừng giữa A và B. Nếu ngắt bằng Ctrl+C, đợi lệnh kết thúc rồi chạy lại bài đang chiếu. Mỗi bài dựng lại index của bài. Nếu không kết nối được, kiểm tra Docker rồi chạy lại `up` và `doctor`. Nếu thiếu dữ liệu, dùng `prepare` trước khi trình bày.

[Cách đọc các trường trên terminal và câu hỏi thường gặp](TERMINAL_REFERENCE.md)

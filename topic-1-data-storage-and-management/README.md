# Data Storage & Management Benchmark (MySQL vs. MongoDB)

Repository thực nghiệm cho **Topic 1 — Data Storage & Management** (môn Hệ quản trị Cơ sở dữ liệu — CO3021), so sánh cơ chế lưu trữ, dung lượng đĩa, hiệu năng ghi hàng loạt và thu hồi không gian giữa **MySQL 8.0 (InnoDB)** và **MongoDB 7.0 (WiredTiger)**.

## Cấu trúc thư mục

- `docker-compose.yml`: Khởi tạo 2 container `bench_mysql` (port `3306`, user `root` / pass `a1234`) và `bench_mongo` (port `27017`).
- `main.py`: Script điều phối chính, đợi 2 database sẵn sàng rồi chạy tuần tự Kịch bản A → B → C.
- `common.py`: Sinh dữ liệu giả lập (`1.000` customers, `500` products, `10.000` orders với tỷ lệ `25/25/35/15`), kết nối DB và hàm in bảng kết quả.
- `schema.sql`: Lược đồ 3NF cho MySQL (`customers`, `products`, `orders`, `order_items`).
- `scenario_a.py`: **Kịch bản A** — Benchmark Bulk INSERT `10.000` đơn hàng (batch `1.000`).
- `scenario_b.py`: **Kịch bản B** — Đo dung lượng dữ liệu và index trước/sau khi tạo 2 secondary index (`idx_cust_date`, `idx_status`), in **Bảng 3.2**.
- `scenario_c.py`: **Kịch bản C** — Đo thời gian Bulk INSERT, UPDATE (`PENDING` → `PROCESSING`), DELETE (`CANCELLED`) và thu hồi không gian (`OPTIMIZE TABLE` / `compact`), in **Bảng 3.3**, (các test được chạy 1 lần warm up và 5 lần chính thức).

## Cách chạy

### 1. Khởi động Database bằng Docker

```powershell
docker compose up -d
```

### 2. Cài đặt thư viện Python (nếu chưa có `.venv`)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Chạy toàn bộ thực nghiệm

```powershell
.\.venv\Scripts\python.exe main.py
```

Hoặc chạy riêng từng kịch bản:

```powershell
.\.venv\Scripts\python.exe scenario_a.py
.\.venv\Scripts\python.exe scenario_b.py
.\.venv\Scripts\python.exe scenario_c.py
```

## Kiểm tra file lưu trữ trực tiếp trên Docker

Xem kích thước tệp `.ibd` (InnoDB) trong MySQL:

```powershell
docker exec bench_mysql ls -lh /var/lib/mysql/benchmark_mysql/
```

Xem kích thước tệp `.wt` (WiredTiger) trong MongoDB:

```powershell
docker exec bench_mongo ls -lh /data/db/
```

Dừng và xóa container (giữ nguyên volume dữ liệu):

```powershell
docker compose down
```

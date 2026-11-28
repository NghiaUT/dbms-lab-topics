# Kiểm thử tích hợp Docker E1–E3

Chạy từ `source_code` sau khi cài các thư viện Python trong README chính:

```powershell
.venv/Scripts/python.exe -X utf8 qa/verify_docker.py
```

Docker Desktop phải hoạt động. Cần cho phép Docker truy cập Engine và tải image nếu chưa có. Các cổng `3307`, `27018`, `27019` phải trống. Không chạy thực nghiệm khác đồng thời.

Runner tạo hai project Compose có tên `topic5-qa-<UTC timestamp>` và `topic5-qa-<UTC timestamp>-b2`, dùng volume riêng, không thay đổi volume của `dbms-experiments` hoặc `dbms-b2`. Python chạy trên Windows; Docker chạy MySQL, MongoDB standalone và MongoDB Replica Set. Bộ này không kiểm thử Python chạy bên trong container.

Các bước chạy tuần tự:

- Kiểm tra Compose, khởi tạo volume mới, healthcheck và kết nối hai DBMS.
- Chạy lại setup và khởi tạo Replica Set để kiểm tra tính lặp lại.
- E1: 20 lượt/DBMS với hai worker, thêm ca tồn kho bằng 0 và một worker.
- E2: 3 lượt cho mỗi DBMS và mỗi biến thể `wait`, `detect`, `retry`. Thu lock wait/InnoDB Status qua mã thực nghiệm, đồng thời thu lỗi WriteConflict 112 trực tiếp từ MongoDB profiler và khôi phục profiler.
- E3: 16 cấu hình (2 DBMS × 2 workload × 4 mức worker), N=1.000, warm-up=100. Kiểm tra độc lập số lượng và ID request, trạng thái thành công, tồn kho từng sản phẩm và p95 từ CSV.
- Kiểm tra mã thoát cho tham số không hợp lệ và bảo vệ cấu hình khỏi ghi đè.
- Dừng/khởi động lại container có giữ volume, chạy lại E1 và E2.

`qa/runs/<timestamp>/validation.json` lưu kết luận từng bước, mã thoát, thời gian, lệnh chạy và SHA-256 mã thực nghiệm. File `.log` cùng thư mục lưu stdout/stderr. `*-evidence` chỉ đến các kết quả chi tiết trong `experiments/concurrency_control/results/`.

Cuối lượt, runner dừng các container QA, giữ volume và kết quả để đối chiếu. Nếu runner tạo mới `.env` và `config.yaml`, nó chuyển hai tệp này vào thư mục lượt chạy dưới tên `compose.env` và `config.yaml` sau khi dừng container. Đây là mật khẩu của volume QA; không dùng chúng với volume thực nghiệm cũ và không công khai hai tệp này. Cấu hình có sẵn trước khi chạy được giữ nguyên.

Kết quả hiệu năng chỉ xác nhận luồng thực thi và tính nhất quán dữ liệu. Một lượt/cấu hình không đủ để kết luận hệ quản trị nào nhanh hơn. Không kiểm thử thao tác GUI, chụp ảnh thủ công, mất mạng, crash recovery hoặc tải vượt 100 worker.

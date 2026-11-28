# Công cụ benchmark

Từ thư mục gốc, làm theo [README chính](../README.md) để cài thư viện và chạy protocol đầy đủ. [Kết quả benchmark E1–E7](docs/BENCHMARK_RESULTS.md) mô tả lượt đo công bố.

| Lệnh Python | Công dụng |
|---|---|
| `benchmark/bench.py up` | Bật hai container, giữ volume hiện có. |
| `benchmark/bench.py full` | Chạy E1–E7 rồi E5b/E6b, lưu hai lượt đo riêng. |
| `benchmark/bench.py all` | Nạp lại dữ liệu, chạy E1–E7 và ghi kết quả mới. |
| `benchmark/supplementary.py --prepare` | Nạp lại `products` và chạy E5b/E6b. |
| `benchmark/bench.py reset` | Nạp lại bảng và collection `products` về index mặc định. |
| `benchmark/bench.py experiment --e 4` | Đo đầy đủ một thí nghiệm, đổi số thành 1–7. |
| `benchmark/bench.py report --run benchmark/results/<run-id>` | Tạo lại tóm tắt từ kết quả đã lưu. |
| `benchmark/bench.py down` | Dừng container của bài, giữ volume và dữ liệu. |

Gọi lệnh Python bằng `.\benchmark\.venv\Scripts\python.exe` từ thư mục gốc. Các lệnh trình chiếu được ghi riêng trong [kịch bản](../presentation/README.md). Script `demo.ps1` in từng lượt đo của benchmark lên terminal.

Xem [giao thức đo](docs/BENCHMARK_PROTOCOL.md) và [tái lập kết quả](docs/REPRODUCING.md).

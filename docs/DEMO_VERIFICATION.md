# Kiểm tra khả năng chạy demo

Kiểm tra ngày 01/12/2026, trên Windows (build 26200), Python 3.11.9, PowerShell 7.6.9 và Docker Engine 28.5.2 chạy Linux containers. Docker có 12 CPU và khoảng 5,7 GiB RAM.

Đây là kiểm tra luồng trình diễn. Kết quả và cách chạy **full benchmark** vẫn nằm trong tài liệu từng Topic, chẳng hạn [Topic 2](../topic-2-indexing/README.md).

## Kết quả đã chạy

Luồng `run_demo.ps1 all -Rehearsal` đã hoàn thành với mã thoát **0**. Chế độ này dùng nhóm container riêng và cổng MySQL 23306 để kiểm tra trên máy có dịch vụ khác; các bài thí nghiệm vẫn chạy theo cấu hình live demo mặc định.

| Topic | Phần đã kiểm tra | Kết quả | Thời gian tham khảo |
|---|---|---|---|
| 1 — Storage | B: dung lượng/chỉ mục; C: INSERT, UPDATE, DELETE, OPTIMIZE/compact | Hoàn tất trên hai DBMS; chạy lại với đúng `requirements.txt` cũng thành công | 119 giây ở lượt chạy lại |
| 2 — Indexing | Dataset 100.000 sản phẩm; E1/E3/E4/E7 trên hai DBMS | Đúng số kết quả và các khác biệt trong execution plan | 46 giây |
| 3 — Query processing | 4 truy vấn × 2 pha trước/sau thêm index; mỗi pha 1 warm-up + 5 lượt đo | Dữ liệu trả về khớp giữa hai DBMS; kiểm tra đủ 80 dòng số liệu | 51 giây |
| 4 — Transaction | 18 test A/B và 4 test C2/C3 | **22 PASS, 2 SKIP, 0 FAIL, 0 ERROR**; hai test C1 được bỏ qua đúng chế độ demo | 388 giây |
| 5 — Concurrency | E1: 40 lượt; E2: 12 lượt; E3: 8 cấu hình, mỗi cấu hình 300 yêu cầu | Tất cả đúng điều kiện dữ liệu; E3 có 300/300 thành công ở mỗi cấu hình, không có lỗi hay kết quả không xác định | 149 giây, gồm cài thư viện lần đầu |

Thời gian gồm khởi động, nạp dữ liệu và dọn container. Một lượt liên tục đã mất khoảng 12 phút 32 giây. Đây là số đo để canh thời gian trình bày, không bảo đảm máy khác sẽ nhanh tương tự và không thay thế số liệu full protocol.

Topic 1 còn được kiểm tra bằng truy vấn đọc độc lập sau khi chạy: cả hai DBMS có **8.500 đơn**, gồm 5.000 `PROCESSING` và 3.500 `COMPLETED`; MySQL không có `order_items` trỏ tới đơn đã xóa.

C3 được chạy lại riêng trên hai DBMS sau khi sửa nhãn: **2/2 PASS**, cấu hình 4 luồng × 40 = 160 đơn, một lần lặp; log ghi đúng đơn vượt tồn là đơn thứ 161. Tiêu chí kiểm tra dữ liệu giữ nguyên, chỉ bỏ các nhãn 800/801 vốn thuộc cấu hình full benchmark.

## Kiểm tra việc chuẩn bị trên bản sao sạch

Đã tạo bản sao chỉ gồm 1.195 file được Git quản lý, đặt trong đường dẫn có dấu cách. Không sao chép `.env`, cấu hình riêng, thư viện đã cài hay kết quả phát sinh của lượt kiểm tra.

- `run_demo.ps1 prepare` cài được đủ bốn môi trường Python, tạo cấu hình Topics 2/5, tải image và build Topic 4. Danh sách container trước/sau giữ nguyên.
- Với Topic 1, cố ý tạo sẵn `.venv` chưa cài thư viện; `prepare` vẫn cài tiếp và hoàn tất. Chỉ có thư mục `.venv` không còn bị coi là đã chuẩn bị xong.
- Bốn môi trường đã chuẩn bị được dùng lại mà không gọi `pip`. Thay đổi file requirements làm mất hiệu lực dấu đánh dấu cũ để lượt sau cài lại.
- Cặp cấu hình Topic 5 có sẵn được giữ nguyên. Thiếu một trong hai file `.env`/`config.yaml` thì dừng trước khi khởi động DB.
- Nhánh lỗi cổng bận đã được thử: dừng trước khi chạy thí nghiệm và khôi phục các biến môi trường của PowerShell gọi script.
- **26/26 unit test Topic 2** chạy thành công trong môi trường Python của bản sao sạch.

Topics 1/3 dùng digest Docker cố định; Topic 3 dùng cùng image MySQL 8.4.13 và MongoDB 8.0.34 đã đo, đồng thời dùng chung image với Topics 2/5. Topic 1 dùng đúng file requirements vốn có; thư viện chính Topic 3 được chốt theo phiên bản đã kiểm tra.

## Cách dùng trên máy demo

Làm theo [README, mục 2–3](../README.md#2-yêu-cầu-trước-khi-chạy): cài công cụ, clone repo, mở Docker Desktop và chạy `prepare` trước buổi trình bày. Sau khi pull bản cập nhật, chạy `prepare` lại.

Hôm demo mở PowerShell tại repo và chạy `run_demo.ps1`, chọn từng Topic hoặc chuỗi như `2,3,5`. Chọn cả 5 Topic thì cần dành đủ thời gian, đặc biệt Topic 4. Dữ liệu được sinh/nạp trong lúc chạy, không lấy số liệu có sẵn trong tài liệu để in ra terminal.

Topic 1/2 in kết quả trực tiếp. Topic 3 ghi thêm CSV/plan vào `topic-3-query-processing/runs/`; Topic 4 ghi `results/<thời điểm>/`; Topic 5 ghi `source_code/experiments/concurrency_control/results/<thời điểm>/`. Đây là các thư mục phát sinh trên máy chạy.

Lượt kiểm tra này **không chạy lại `-FullBenchmark`**, không chạy crash recovery C1 và không thay đổi quy trình full protocol E5b/E6b của Topic 2.

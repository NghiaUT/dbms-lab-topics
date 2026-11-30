# Ghi chú khi trình chiếu Indexing

Các lệnh từ cài đặt đến E7 nằm ở [kịch bản trình chiếu](README.md). Phần này dùng khi tập nói hoặc trả lời câu hỏi.

| Dòng trên terminal | Đọc như thế nào? |
|---|---|
| `DB index state` | Trạng thái index phụ thực tế được đọc lại trực tiếp từ DBMS sau khi cấu hình (`SHOW INDEX` trên MySQL, `list_indexes` trên MongoDB; bỏ qua `PRIMARY`/`_id_`). Hiện `none` khi không có index phụ, giữ đúng thứ tự cột, chiều `DESC` và biểu thức MVI. |
| `bench_0` | Tên dùng lại cho index phụ trong mỗi cấu hình. Cột hoặc biểu thức thực tế hiện ở dòng `DB index state` (và trong ngoặc vuông ở dòng A/B). |
| `ALL`, `COLLSCAN` | Quét bảng MySQL hoặc collection MongoDB. |
| `ref`, `range`, `IXSCAN` | MySQL tra theo giá trị hoặc khoảng index. MongoDB đi qua các key của index. |
| `key` và `document` đã đọc | Hai bộ đếm MongoDB `totalKeysExamined` và `totalDocsExamined`. Khi cùng đọc 50 document, một plan vẫn có thể xét nhiều key hơn plan kia. |
| Dòng quét/lookup phát ra, dòng vào sort | Số dòng thực tế của iterator MySQL. Một dòng phát ra là một ứng viên ở bước đó. |
| `Using index` | MySQL cho biết index chứa đủ dữ liệu cần trả. `Using index condition` là đẩy điều kiện lọc vào tầng index và có nghĩa khác. |
| `FETCH`, `PROJECTION_COVERED` | MongoDB lần lượt lấy document gốc hoặc trả projection từ index. Với E4, xác nhận coverage bằng plan có `PROJECTION_COVERED`, không có `FETCH`, và số document đã đọc bằng 0. |

**Thời gian thực thi DBMS (A → B).** Đây là thời gian thực thi của một lượt executing-plan cho mỗi trạng thái (không phải thời gian lập kế hoạch optimizer, và không phải trung vị của benchmark lặp). MySQL lấy thời điểm kết thúc thực tế của iterator gốc từ `EXPLAIN ANALYZE`; MongoDB lấy `executionStats.executionTimeMillis` theo đơn vị nguyên mili giây (truy vấn rất ngắn có thể hiện `0 ms`). Việc tạo index và thời gian khởi động tiến trình nằm ngoài số A/B. Khi trình bày, so A/B trong từng hệ và giải thích bằng plan shape cùng bộ đếm công việc trước khi nhìn thời gian. [Kết quả đo lặp E1–E7](../benchmark/docs/BENCHMARK_RESULTS.md)

**Câu hỏi hay gặp**

- **E3, sao 7.997 key nhưng chỉ 50 document?** Ở plan MongoDB quan sát được, key đã có `created_at`. Engine có thể sort key và lấy top 50 trước, rồi FETCH đúng 50 document. Dùng `3 -Engine mongodb -Raw` để chỉ thứ tự các stage.
- **E4, sao MySQL vẫn là `ref`?** `ref` mô tả cách tìm nhóm Books. Sau khi tìm được, A đọc bản ghi để lấy `name`, B đọc đủ `name, price` ngay từ index. Dùng `4 -Engine mysql -Raw` và chỉ hai dòng iterator.
- **E7, sao lookup có thể không nhanh hơn lần quét?** `gaming` khớp gần 20% dữ liệu và truy vấn lấy sản phẩm đầy đủ. Plan lookup thay cách tìm ứng viên, sau đó vẫn phải lấy dữ liệu cho 19.981 kết quả. Dùng `7 -Engine mysql -Raw` để chỉ biểu thức MVI và số dòng của hai iterator.

Các ví dụ rút gọn ở trên dùng với `.\benchmark\live_demo.ps1`. Lệnh đầy đủ để copy có trong kịch bản trình chiếu.

Diễn tập ngày 19/11/2026 trên MySQL 8.4.13 và MongoDB 8.0.34: `dataset` mất 1,42 giây, `core` 5,46 giây, `tight` 4,08 giây. Đây là thời gian đo bằng stopwatch PowerShell bên ngoài cho cả phiên diễn tập khi hai container đang chạy — không phải output mặc định của live demo và không phải metric đo truy vấn. Phần nói và thời gian chuẩn bị trước buổi nằm ngoài các số này.

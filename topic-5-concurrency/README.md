# Kiểm soát đồng thời trên MySQL và MongoDB

Dự án khảo sát tính nhất quán dữ liệu và hiệu năng của MySQL và MongoDB khi xử lý các yêu cầu cập nhật đồng thời.

## Phạm vi thực nghiệm

| Thực nghiệm | Nội dung |
| --- | --- |
| E1 | Cập nhật có điều kiện và kiểm soát tồn kho |
| E2 | Chờ khóa, deadlock, write conflict và thực hiện lại transaction |
| E3 | Đo thông lượng và độ trễ theo số worker và phân bố truy cập |

## Cấu trúc dự án

| Thư mục | Nội dung |
| --- | --- |
| [source_code/](source_code/) | Mã nguồn Python, cấu hình Docker Compose và công cụ kiểm thử |
| [outputs/](outputs/) | Dữ liệu thực nghiệm, nhật ký và hình ảnh kết quả |

## Hướng dẫn sử dụng

Môi trường thực thi gồm Python 3.13 và Docker Desktop với Docker Compose v2. MySQL và MongoDB chạy trong container; chương trình điều phối chạy trên máy chủ.

Quy trình cài đặt, lệnh thực hiện và tiêu chí đánh giá được trình bày tại [hướng dẫn thực nghiệm](source_code/README.md).

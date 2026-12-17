# Bước gateway tiếp theo: khóa layout ID-2 bằng kiểm thử tổng hợp

## Bằng chứng dùng được

Phần khảo sát xác định gateway Windows đăng ký ID 1 và chuyển request login thành ID 2 dài 208 byte để gửi manager. Handler đọc vùng account ở offset 2, password bytes ở 53 và device ID ở 151; manager format 16 byte password thành 32 ký tự hex thường. Khi dựng ID-2, gateway chép các vùng client đã quan sát, gắn session ID và một số giá trị trạng thái từ context.

Đây là căn cứ đủ để kiểm tra phép ánh xạ byte thuần túy, nhưng không đủ để kết luận ý nghĩa mọi trường, xác thực thành công hay phản hồi cuối tới client. Code vẫn giữ tính thử nghiệm và không nhận thông tin đăng nhập để cấp quyền.

## Thay đổi

`linux-server/protocol/test_manager_login.py` kiểm tra chiều dài và các offset của request ID-2, dữ liệu session/context, việc chuyển MD5 dạng 16 byte thành hex, cắt chuỗi tại NUL và che dữ liệu nhạy cảm khỏi `repr`. Các giá trị trong test là dữ liệu giả lập, không phải traffic capture.

## Kiểm tra và giới hạn

Đã chạy `py -3 -m unittest protocol.test_manager_login -v` từ `linux-server`; cả 3 test đều qua. Lệnh `python` gọi alias Microsoft Store trên máy này, nên dùng Python launcher `py -3`.

Bước phân tích kế tiếp cần bằng chứng từ nhánh manager quanh `0x49ee10`: khôi phục đầy đủ tham số và kết quả các stored procedure, xác định các trường trạng thái/timestamp, rồi mới có thể thiết kế adapter truy vấn. Cần xác minh database schema và procedure trên bản MySQL phục hồi trước khi triển khai xác thực. Không suy ra kết quả đăng nhập từ status ID-3 bằng 0; binary chỉ cho thấy nhánh không lỗi tại bước đó và còn tải dữ liệu nhân vật sau.

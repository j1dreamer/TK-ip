# Mục tiêu: server Linux và client tiếng Việt

- Khảo sát bộ server trong RAR và các client APK, IPA được cung cấp; xác định khả năng tương thích và các địa chỉ kết nối.
- Xây dựng bộ mã nguồn server chạy native trên Linux cho VPS, gồm dữ liệu, cấu hình, hướng dẫn build và triển khai; không triển khai trên Windows.
- Chuẩn bị chức năng quản trị riêng cho chủ server.
- Chỉnh APK và IPA tiếng Việt để kết nối tới server riêng; bàn giao các bản có thể cài và chơi sau khi kiểm chứng.
- IPA v14 hiện có kết nối đến server của người khác; APK offline và bộ client Trung Quốc là các nguồn đối chiếu.

Các vấn đề còn mở: khả năng phục hồi logic server từ tài liệu được cung cấp, cơ chế ký/cài lại client và khả năng tương thích giao thức đầy đủ. Không coi bản build thử hay server tương thích một phần là hoàn thành.

## Môi trường đã xác nhận

- VPS đích: Ubuntu 22.04.5 LTS, x86_64, IP công khai `103.232.122.74`; Docker đã cài.
- Không tìm thấy mã nguồn C/C++ hoặc dự án build server trong RAR. Gói chỉ có binary Windows và cấu hình/dữ liệu. Vì vậy server Linux cần được viết lại từ giao thức quan sát được; không thể biên dịch lại binary Windows thành Linux.
- Cấu hình gateway gốc khai báo cổng công khai `8902` và `SGW-NetEncrypt=0`. Các cổng nội bộ trong cấu hình gốc không đồng nghĩa chúng đã được triển khai trên VPS.

## Kiểm chứng đã hoàn tất trên bản sao cô lập

- Khôi phục dump MySQL 5.5.62 từ bản sao riêng; database và procedure được nạp lại thành công với `lower_case_table_names=1`.
- Tài khoản tổng hợp qua procedure đăng nhập: mật khẩu đúng trả thành công, mật khẩu sai bị từ chối; tài khoản thử được xóa.
- Procedure tạo nhân vật trả một hàng `t_player` gồm 47 cột. Tra cứu theo `PLAYER_ID` trả một hàng; cả tám bảng phụ (`item`, `quest`, `pve`, `activity`, `pet_recently`, `friendrequest`, `train`, `guild`) đều có một hàng. Tài khoản thử đã được xóa.
- Đây chỉ là kiểm chứng database trên container không có mạng, chưa phải kiểm thử gateway, server production hay IPA.

## Điều kiện để hoàn thành mục tiêu

1. Viết và chạy được gateway/game services native Linux, có cấu hình an toàn cho VPS và kết nối database riêng.
2. Khôi phục đúng giao thức client, gồm framing, đăng nhập, chọn/tạo nhân vật và payload trạng thái nhân vật; không phát dữ liệu giả để đánh dấu đăng nhập thành công.
3. Chỉnh endpoint của IPA tiếng Việt sang `103.232.122.74`, dựng endpoint danh sách máy chủ và đăng nhập tương thích; kiểm tra IPA đã ký/cài được.
4. Kiểm thử thực tế từ IPA: đăng nhập, vào thế giới game, tải được nhân vật và hoàn tất một luồng chơi cơ bản.
5. Bàn giao lệnh triển khai VPS và hướng dẫn quản trị riêng. Không đánh dấu hoàn tất trước khi đạt bước 4.

## Trạng thái hiện tại

Chưa có gateway/game service Linux chạy được. ID đăng nhập ban đầu và một phần ánh xạ DB đã được khảo sát; bố cục gói ID `0x12` mà client dùng cho dữ liệu đăng nhập nhân vật vẫn đang được giải mã. Vì vậy hiện chưa có lệnh deploy server chơi được và chưa thể xác nhận IPA vào game.

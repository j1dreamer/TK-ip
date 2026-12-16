# Tiến trình

**Mục tiêu:** IPA vào sảnh và chơi PvE qua server Linux.

## ● Đã làm

- IPA tải tài nguyên và hiện `Vietnam-demecia`.
- IPA kết nối tới `8902`; gateway chuyển yêu cầu đăng nhập tới manager.
- Đã khôi phục giới hạn gateway `10000`; Wine core chạy lại và các cổng `8400`, `8902` đang nghe.
- Log live xác nhận manager gọi `P_LOGINSERVER_CHECKACCOUNT2` khi đăng nhập.

## ◐ Đang xử lí

- Log manager hiện lỗi SQL `1146`: thiếu `hp_game_head.T_ACCOUNT`; đăng nhập dừng ở bước kiểm tra tài khoản.
- Đối chiếu database gốc cho thấy procedure dùng cả `T_ACCOUNT` và `t_account`; Linux phân biệt chữ hoa/thường.
- Đã chuẩn bị script sửa view an toàn, giữ nguyên bảng account và chỉ kiểm tra procedure bằng tài khoản giả.

## ○ Chưa làm

- Chạy sửa view trên MariaDB đang dùng bởi Wine và thử đăng nhập lại IPA.
- Xác minh tạo nhân vật, vào sảnh và chơi PvE.
- Hoàn thiện backend game native Linux; hiện game core vẫn chạy bằng Wine.

**Trạng thái:** IPA tới được manager, nhưng đăng nhập chưa qua vì thiếu view account trong database live.

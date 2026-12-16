# Tiến trình

**Mục tiêu:** IPA vào sảnh và chơi PvE qua server Linux.

## ● Đã làm

- IPA tải tài nguyên và hiện `Vietnam-demecia`.
- IPA kết nối tới `8902`; gateway chuyển yêu cầu đăng nhập tới manager.
- Đã khôi phục giới hạn gateway `10000`; Wine core chạy lại và các cổng `8400`, `8902` đang nghe.
- Log live xác nhận manager gọi `P_LOGINSERVER_CHECKACCOUNT2` khi đăng nhập.
- VPS xác nhận view và hai procedure truy vấn được sau khi sửa; IPA chuyển từ lỗi SQL sang báo sai tài khoản/mật khẩu.

## ◐ Đang xử lí

- IdentityService từng được cấu hình với container clone `tk-mysql55-case-check`, còn Wine manager đọc MariaDB live trên host; hai bước đăng nhập có thể đang lệch database.
- Đã chuẩn bị script chuyển IdentityService và cả hai route auth/handoff sang MariaDB game live.

## ○ Chưa làm

- Cùng một tài khoản được đăng ký và xác thực trong MariaDB live; xác nhận đăng nhập IPA.
- Xác minh tạo nhân vật, vào sảnh và chơi PvE.
- Hoàn thiện backend game native Linux; hiện game core vẫn chạy bằng Wine.

**Trạng thái:** IPA tới được login flow; cần đồng bộ IdentityService với database live trước khi xác minh gameplay.

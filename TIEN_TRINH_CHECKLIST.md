# Tiến trình

**Mục tiêu:** IPA vào sảnh và chơi PvE qua server Linux.

## ● Đã làm

- IPA tải tài nguyên và hiện `Vietnam-demecia`.
- IPA kết nối tới `8902`; gateway chuyển yêu cầu đăng nhập tới manager.
- Đã khôi phục giới hạn gateway `10000`; Wine core chạy lại và các cổng `8400`, `8902` đang nghe.
- Log live xác nhận manager gọi `P_LOGINSERVER_CHECKACCOUNT2` khi đăng nhập.
- VPS xác nhận view và hai procedure truy vấn được sau khi sửa; IPA chuyển từ lỗi SQL sang báo sai tài khoản/mật khẩu.
- IdentityService live chạy qua Unix socket; Caddy đã route handoff tới service này.
- Tài khoản `admin` không có trong `hp_account_head.t_mall_account` live (`rows_found=0`).

## ◐ Đang xử lí

- IPA tạo `/loginproxy/auth.php` từ URL `ucloginproxy`; route HTTP IP này vẫn đi qua nginx backend cũ, không phải IdentityService.
- Đã sửa helper Caddy để chuyển cả auth và handoff HTTP IP về IdentityService live.

## ○ Chưa làm

- Deploy route auth HTTP IP; xác nhận đăng ký tạo dòng trong MariaDB live và đăng nhập IPA.
- Xác minh tạo nhân vật, vào sảnh và chơi PvE.
- Hoàn thiện backend game native Linux; hiện game core vẫn chạy bằng Wine.

**Trạng thái:** IPA tới được login flow; cần đồng bộ IdentityService với database live trước khi xác minh gameplay.

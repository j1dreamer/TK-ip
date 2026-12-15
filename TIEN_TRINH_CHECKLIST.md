# Tiến trình

**Mục tiêu:** IPA tiếng Việt vào game và chơi PvE trên Linux.

## ● Xong

- DB clone: đăng nhập/player; 7 blob PvE ghi và đọc lại.
- Server list, thông báo, patch và CRC tải đúng.
- Tài khoản thử đăng ký/đăng nhập qua service Linux; HTTPS handoff trả thành công.
- Checklist và source đã lên GitHub.
- Capture client mới: có kết nối web `80`, patch `8089`, HTTPS `443`; không có SYN tới game `8902`.
- IPA đọc được server list `Vietnam-demecia`; cùng một server hiện ở mục gần đây và danh sách đầy đủ.

## ◐ Đang làm

- IPA tạo được tài khoản nhưng vào game bị timeout.
- Windows SYN tới VPS; VPS trả RST vì chưa có tiến trình nghe `8902`.
- IdentityService ghi nhận `/auth.php`: login thành công (`code=0`), tạo mới thành công (`code=0`), tài khoản trùng (`code=3`).
- Nhật ký IdentityService chỉ có `/auth.php`; chưa thấy `login_query.php` sau thao tác vào game.
- Server list có một record `103.232.122.74:8902`; IPA hiện `Vietnam-demecia`. Giao diện lặp record ở mục đăng nhập gần đây và danh sách tất cả.
- IPA báo timeout; probe không thấy client đến `8902`, và VPS hiện không có listener ở cổng này.
- IPA unsigned mới trỏ `game_server_list` tới `http://103.232.122.74/server_apk.xml?rev=demecia-20261215` và auth fallback tới HTTPS `/auth.php`; ZIP/URL đã kiểm tra.
- Tĩnh IPA có parser/copy trường server và hàm TCP `ConnectToServer`; chưa chứng minh thao tác Start gọi tới hàm đó.

## Hạ tầng đang chạy

- Caddy `80/443`, Nginx/API `8088`, patch HTTP `8089`.
- IdentityService loopback `8444`; auth thử nghiệm dùng MySQL clone cô lập.
- Không có gateway game Linux trên `8902`; dịch vụ Wine cũ đã tắt.
- Gateway, bắt tay, guard, bootstrap, sảnh và PvE Linux chưa hoàn tất.

## ○ Còn lại

- Dựng gateway/session/bootstrap Linux theo protocol IPA.
- Vào sảnh, chơi PvE, relog bằng IPA.
- APK local và trang quản trị.

# Tiến trình

**Mục tiêu:** IPA tiếng Việt vào game và chơi PvE trên Linux.

## ● Xong

- DB clone: đăng nhập/player; 7 blob PvE ghi và đọc lại.
- Server list, thông báo, patch và CRC tải đúng.
- Tài khoản thử đăng ký/đăng nhập qua service Linux; HTTPS handoff trả thành công.
- Checklist và source đã lên GitHub.

## ◐ Đang làm

- IPA tạo được tài khoản nhưng vào game bị timeout.
- Windows SYN tới VPS; VPS trả RST vì chưa có tiến trình nghe `8902`.
- IdentityService ghi nhận `/auth.php`: login thành công (`code=0`), tạo mới thành công (`code=0`), tài khoản trùng (`code=3`).
- Chưa có log `login_query.php` và probe `8902` chưa thấy kết nối IPA; đang dừng sau auth, trước handoff/TCP game.
- Cần xác minh IPA nhận đúng server list (`url`, `port`, `ucloginproxy`) và đích TCP nó thực sự gọi.
- Gateway Linux, handshake, guard, bootstrap và gameplay chưa có.

## ○ Còn lại

- Dựng gateway/session/bootstrap Linux theo protocol IPA.
- Vào sảnh, chơi PvE, relog bằng IPA.
- APK local và trang quản trị.

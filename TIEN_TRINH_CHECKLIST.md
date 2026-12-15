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
- Capture ghi nhận tải `/server_apk.xml`, patch qua `8089`, auth qua TLS `443`; chưa thấy `login_query.php` hoặc kết nối `8902`.
- Server list quảng bá `103.232.122.74:8902`; IPA đã hiện tên sau khi đổi `area`/`name` thành `demecia`.
- Tạo IPA unsigned mới từ bản gốc, trỏ `game_server_list` tới `http://103.232.122.74/server_apk.xml?rev=demecia-20261215` và auth fallback tới HTTPS `/auth.php`; ZIP/URL đã kiểm tra. Cần ký/cài lại để xác minh.
- Ảnh từ IPA mới xác nhận server hiện ra và báo timeout sau khi chọn; danh sách lặp mục gần đây và mục tất cả, còn nhãn `demecia demecia` do `area`/`name` giống nhau.
- Chưa thấy handoff qua service Linux hoặc TCP game; gateway Linux, handshake, guard, bootstrap và gameplay chưa có.
- Gateway Linux, handshake, guard, bootstrap và gameplay chưa có.

## ○ Còn lại

- Dựng gateway/session/bootstrap Linux theo protocol IPA.
- Vào sảnh, chơi PvE, relog bằng IPA.
- APK local và trang quản trị.

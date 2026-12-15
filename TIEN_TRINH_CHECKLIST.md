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
- Capture trước đó chưa thấy kết nối xác nhận từ IPA tới `8902`.
- IdentityService trước đây tắt log request; đang thêm log route an toàn để kiểm tra IPA có gọi auth/handoff không.
- Cần bắt 6 byte đầu từ một lần đăng nhập IPA để xác nhận client có gọi gateway và nhận diện framing.
- Gateway Linux, handshake, guard, bootstrap và gameplay chưa có.

## ○ Còn lại

- Dựng gateway/session/bootstrap Linux theo protocol IPA.
- Vào sảnh, chơi PvE, relog bằng IPA.
- APK local và trang quản trị.

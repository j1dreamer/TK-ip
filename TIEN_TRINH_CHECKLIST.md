# Tiến trình

**Mục tiêu:** IPA tiếng Việt vào game và chơi PvE trên Linux.

## ● Xong

- DB cô lập: login/player; 7 blob PvE ghi và đọc lại qua kết nối mới.
- VPS trả server list qua HTTP `:80`; IPA đã thấy server.
- `patch.xml` và `notice.txt` trả HTTP 200.
- Hai file `.rvp` trả đúng kích thước và CRC trong manifest.
- Service handoff Linux chạy ở loopback; truy vấn giả tới MySQL trả `error=2` đúng nhánh từ chối.
- Tài khoản giả đăng ký và đăng nhập được qua IdentityService trên loopback.
- Auth và handoff HTTPS công khai đều trả success cho tài khoản giả; IPA báo tài khoản đã tồn tại sau lần tạo đầu.
- Người dùng báo auth log có user/pass và `log ok`.
- Source đã lên GitHub.

## ◐ Đang làm

- IPA đã tạo được user nhưng đăng nhập timeout ở bước vào game.
- `ttyx-wine-core.service` đã tắt; hiện chưa có gateway/game server Linux chạy ở `8902`.
- Capture 90 giây lúc thử IPA ghi nhận 0 packet tới `8902`; cần đối chiếu với kết nối thử từ Windows để phân biệt client không gọi TCP với firewall ngoài VPS.
- Auth/handoff đã được định tuyến qua service Linux; handshake game TCP vẫn chưa quan sát được.
- Handoff và account mới dùng DB clone; cần capture IPA xem request đã tới `8902` chưa.
- Handoff `login_query.php` trả `error=2` với centerType giả. Script gốc `a4399` xác thực SID qua dịch vụ 4399 bên ngoài, khác đăng nhập tài khoản/mật khẩu trực tiếp.
- Xác minh route HTTPS công khai và thử lại IPA; capture xem client đã tới `8902` chưa.
- Connect: map tĩnh `0xda`→`0xdb`→`0xdc`→`0xdd`; chiều `0xdd` chưa rõ.
- Login/guard/bootstrap chưa chạy qua IPA đến sảnh.
- Gateway gốc: cổng `8902`, dùng DLL N3; framing/mã hóa chưa xác minh.

## ○ Còn lại

- Dựng listener Linux; xác minh tải đủ tài nguyên; thử login/sảnh/PvE/relog bằng IPA.
- APK local và trang quản trị.

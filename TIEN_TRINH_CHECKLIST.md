# Tiến trình

**Mục tiêu:** IPA tiếng Việt vào game và chơi PvE trên Linux.

## ● Xong

- DB cô lập: login/player; 7 blob PvE ghi và đọc lại qua kết nối mới.
- VPS trả server list qua HTTP `:80`; IPA đã thấy server.
- `patch.xml` và `notice.txt` trả HTTP 200.
- Hai file `.rvp` trả đúng kích thước và CRC trong manifest.
- Service handoff Linux chạy ở loopback; truy vấn giả tới MySQL trả `error=2` đúng nhánh từ chối.
- Người dùng báo auth log có user/pass và `log ok`.
- Source đã lên GitHub.

## ◐ Đang làm

- IPA timeout sau auth; probe cổng `8902` không thấy client kết nối.
- `ttyx-wine-core.service` đã tắt; hiện chưa có gateway/game server Linux chạy ở `8902`.
- Capture lúc thử IPA ghi nhận 0 packet tới `8902`.
- Hiện auth cũ báo sai mật khẩu/đăng ký thất bại; service Linux đang chạy bản chưa hỗ trợ đăng ký MySQL.
- Đã thêm đăng ký qua `P_CREATE_ACCOUNT` và kiểm tra hash; chưa deploy bản mới hoặc thử bằng IPA.
- Caddy cần chuyển auth và handoff về cùng service/DB clone sau khi cập nhật service.
- Handoff `login_query.php` trả `error=2` với centerType giả. Script gốc `a4399` xác thực SID qua dịch vụ 4399 bên ngoài, khác đăng nhập tài khoản/mật khẩu trực tiếp.
- Xác minh route HTTPS công khai và thử lại IPA; capture xem client đã tới `8902` chưa.
- Connect: map tĩnh `0xda`→`0xdb`→`0xdc`→`0xdd`; chiều `0xdd` chưa rõ.
- Login/guard/bootstrap chưa chạy qua IPA đến sảnh.
- Gateway gốc: cổng `8902`, dùng DLL N3; framing/mã hóa chưa xác minh.

## ○ Còn lại

- Dựng listener Linux; xác minh tải đủ tài nguyên; thử login/sảnh/PvE/relog bằng IPA.
- APK local và trang quản trị.

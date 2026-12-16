# Tiến trình

**Mục tiêu:** IPA vào sảnh và chơi PvE qua server Linux.

## ● Đã làm

- IPA tải tài nguyên và hiện `Vietnam-demecia`.
- Auth HTTPS đăng ký/đăng nhập chạy trên IdentityService và MySQL clone.
- Đã xác nhận XML có một server; giao diện hiện trùng ở hai mục.
- XML mới trỏ handoff HTTP tới VPS; Caddy trả `error=2` cho tài khoản chẩn đoán giả.
- IPA đã mở TCP tới `8902`; capture nhận 204 byte: prefix `200` + 200 byte frame body.
- `OnNetEventConnect` gửi bản tin ID `1` dài 196 byte; 4 byte transport header khớp chênh lệch `200 - 196`.
- Đã xác định cả hai từ 16-bit trong capture là ciphertext; transform đổi 198 byte đầu và để nguyên 2 byte cuối.
- Capture mới giải mã thành công: ID `1`, dài 196 byte, control `0x524a`, sequence `1`, đúng một ứng viên; payload không được ghi.
- Trace tĩnh gateway gốc: ID `0x01` phải đúng 196 byte; gateway chuyển đăng nhập thành ID `0x02`/208 byte gửi manager.
- Probe mới xác nhận IPA vào được listener `8902`, gửi ID `0x01` dài 196 byte; probe gửi gói giả rồi IPA đóng socket.
- `Session stopped` là probe một lần kết thúc sau khi client đóng socket; không phải VPS/SSH bị tắt.
- Lần chạy dùng commit cũ `6b17240`; commit hiện tại đã đổi kết quả giao thức chưa hoàn tất thành exit code 0, nhưng probe vẫn kết thúc sau một client.
- Log VPS ngày 16/12 báo Wine compatibility services đã khởi động.
- Wine core hiện chạy; `8400` (manager nội bộ) và `8902` (gateway game) đang lắng nghe.
- IPA giờ báo chờ hoặc đổi server thay vì timeout; đây là tiến triển kết nối, chưa chứng minh đăng nhập thành công.
- IPA chỉ gửi guard `0x26` khi cờ nội bộ `+0x33f8` khác 0; nếu cờ bằng 0, client đi nhánh khác.
- Chưa biết IPA đóng vì transform, sequence hay nội dung event; cần phản hồi thật từ backend.

## ◐ Đang xử lí

- Lấy phản hồi ID `0x01` thật từ gateway/manager; hiện 8902 chưa có game server native.
- Đọc log ứng dụng trong `/var/log/ttyx-wine` và xác minh nhánh từ chối đăng nhập; `journalctl` không có log mới.
- VPS xác nhận manager `max_online=6000`; hai file gateway/core có `sgw-max-user-count=REPLACE_ME`, còn cấu hình gốc đặt `10000`.
- Disassembly xác nhận gateway đọc khóa này dạng số; nhánh thiếu/không hợp lệ giữ giới hạn ở `0` rồi khởi tạo bảng capacity với `0` slot. Đây là nguyên nhân rất có khả năng gây báo đầy; cần xác nhận bằng lần đăng nhập sau khi sửa.
- Log manager ghi thiếu `weeklyrank.xml` và đường dẫn script Windows không nhận; cần đánh giá sau khi sửa giới hạn gateway.
- Dựng game gateway Linux chạy lâu dài; cổng `8902` hiện chưa có server game native.
- Xác minh transport và luồng đăng nhập bằng phản hồi thật, không dùng gói giả lập.
- Đã chuẩn bị `linux-server/deploy/repair-wine-gateway-limit.sh`: backup, khôi phục `sgw-max-user-count=10000`, restart Wine core; sau đó thử lại IPA.
- HTTP công khai được chấp nhận tạm thời theo yêu cầu; `sid` có thể lộ mật khẩu.

## ○ Chưa làm

- Viết gateway Linux thật sau khi xác minh handshake: đăng nhập, guard, sảnh, dữ liệu người chơi và PvE.
- Tương thích guard: IPA gửi ID `0x26`/20 byte; binary server cũ đăng ký ID `0x27` và đọc vượt kích thước đó.
- Build, ký và cài IPA mới; xác minh bằng capture tới cổng game.

**Trạng thái:** IPA chưa vào game. Probe chỉ chứng minh client gửi được gói đầu đã giải mã; probe không phải server chơi game.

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
- Probe gửi ID `0x01` toàn byte 0 và dùng control chưa xác minh; IPA đóng trước guard `0x26`.
- Probe kết thúc với mã `2`; do lệnh chạy sau `set -e`, shell cũng đóng. VPS không bị dừng.
- IPA chỉ gửi guard `0x26` khi cờ nội bộ `+0x33f8` khác 0; nguồn bật cờ chưa rõ.

## ◐ Đang xử lí

- Khôi phục nội dung ID `0x01` hợp lệ từ luồng gateway/manager; gói byte 0 không được client chấp nhận.
- Dựng game gateway Linux chạy lâu dài; cổng `8902` hiện chưa có server game native.
- Xác minh transport và luồng đăng nhập bằng phản hồi thật, không dùng gói giả lập.
- HTTP công khai được chấp nhận tạm thời theo yêu cầu; `sid` có thể lộ mật khẩu.

## ○ Chưa làm

- Viết gateway Linux thật sau khi xác minh handshake: đăng nhập, guard, sảnh, dữ liệu người chơi và PvE.
- Tương thích guard: IPA gửi ID `0x26`/20 byte; binary server cũ đăng ký ID `0x27` và đọc vượt kích thước đó.
- Build, ký và cài IPA mới; xác minh bằng capture tới cổng game.

**Trạng thái:** IPA chưa vào game. Probe chỉ chứng minh client gửi được gói đầu đã giải mã; probe không phải server chơi game.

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
- Đã chuẩn bị probe một kết nối để kiểm tra client có gửi guard `0x26` sau phản hồi giả lập hay không.

## ◐ Đang xử lí

- Chạy probe trên VPS và xem IPA có đi tiếp sau gói ID `0x01` và phản hồi guard giả lập không.
- Xác minh state mã hóa khi server trả gói; các phản hồi hiện tại chỉ là ứng viên kiểm tra, chưa được IPA xác nhận.
- HTTP công khai được chấp nhận tạm thời theo yêu cầu; `sid` có thể lộ mật khẩu.

## ○ Chưa làm

- Viết gateway Linux thật sau khi xác minh handshake: đăng nhập, guard, sảnh, dữ liệu người chơi và PvE.
- Tương thích guard: IPA gửi ID `0x26`/20 byte; binary server cũ đăng ký ID `0x27` và đọc vượt kích thước đó.
- Build, ký và cài IPA mới; xác minh bằng capture tới cổng game.

**Trạng thái:** IPA chưa vào game. Gói đầu đã giải mã được; bước kế tiếp là chạy probe một lần trên VPS. Probe không xác thực tài khoản và không phải server chơi game.

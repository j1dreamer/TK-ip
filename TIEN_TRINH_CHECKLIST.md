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
- Đã thêm decoder cho frame đầu, dùng hai bảng trích từ đúng executable IPA; chỉ báo ID/độ dài, không ghi payload.

## ◐ Đang xử lí

- Chạy decoder mới trên VPS để xác minh frame đầu giải mã thành ID `1`, dài 196 byte với state ban đầu bằng 0.
- Đọc tiếp phản hồi server sau khi xác nhận gói login; capture hiện tại cố ý không lưu payload chứa thông tin đăng nhập.
- HTTP công khai được chấp nhận tạm thời theo yêu cầu; `sid` có thể lộ mật khẩu.

## ○ Chưa làm

- VPS hiện không có gateway Linux nghe cổng `8902`; capture listener đóng kết nối và game sẽ timeout.
- Viết native gateway sau khi giải mã được gói đầu và các phản hồi bắt buộc: bắt tay, đăng nhập, sảnh, dữ liệu người chơi, PvE.
- Tương thích guard: IPA gửi ID `0x26`/20 byte; binary server cũ đăng ký ID `0x27` và đọc vượt kích thước đó.
- Build, ký và cài IPA mới; xác minh bằng capture tới cổng game.

**Trạng thái:** chưa có IPA chơi được; gateway Linux `8902` chưa có. Decoder gói đầu an toàn nằm tại `linux-server/protocol/ipa_v14_transport.py`; công cụ capture ở `linux-server/protocol/tcp_capture_first_frame.py`.

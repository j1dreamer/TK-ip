# Tiến trình

**Mục tiêu:** IPA vào sảnh và chơi PvE qua server Linux.

## ● Đã làm

- IPA tải tài nguyên và hiện `Vietnam-demecia`.
- Auth HTTPS đăng ký/đăng nhập chạy trên IdentityService và MySQL clone.
- Đã xác nhận XML có một server; giao diện hiện trùng ở hai mục.
- XML mới trỏ handoff HTTP tới VPS; Caddy trả `error=2` cho tài khoản chẩn đoán giả.

## ◐ Đang xử lí

- Xác minh handoff từ IPA thật; request chẩn đoán giả chưa xác nhận đăng nhập client.
- HTTP công khai được chấp nhận tạm thời theo yêu cầu; `sid` có thể lộ mật khẩu.

## ○ Chưa làm

- VPS hiện không có gateway Linux nghe cổng `8902`; game chưa thể vào.
- Viết native gateway: bắt tay, đăng nhập, sảnh, dữ liệu người chơi, PvE.
- Tương thích guard: IPA gửi ID `0x26`/20 byte; binary server cũ đăng ký ID `0x27` và đọc vượt kích thước đó.
- Build, ký và cài IPA mới; xác minh bằng capture tới cổng game.

**Trạng thái:** chưa có IPA chơi được; gateway Linux `8902` chưa có.

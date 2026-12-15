# Tiến trình

**Mục tiêu:** IPA vào sảnh và chơi PvE qua server Linux.

## ● Đã làm

- IPA tải tài nguyên và hiện `Vietnam-demecia`.
- Auth HTTPS đăng ký/đăng nhập chạy trên IdentityService và MySQL clone.
- Đã xác nhận XML có một server; giao diện hiện trùng ở hai mục.
- Capture: có web/patch/auth; chưa có kết nối game TCP.

## ◐ Đang xử lí

- Handoff: IPA có vẻ chỉ phân tích `http://`, XML đang trỏ `https://`.
- Theo yêu cầu hiện tại, chuyển handoff sang HTTP công khai; chưa deploy lên VPS.

## ○ Chưa làm

- VPS hiện không có gateway Linux nghe cổng `8902`.
- Viết native gateway: bắt tay, đăng nhập, sảnh, dữ liệu người chơi, PvE.
- Tương thích guard: IPA gửi ID `0x26`/20 byte; binary server cũ đăng ký ID `0x27` và đọc vượt kích thước đó.
- Build, ký và cài IPA mới; xác minh bằng capture tới cổng game.

**Trạng thái:** chưa có IPA chơi được; gateway Linux `8902` chưa có.

# Tiến trình

**Mục tiêu:** IPA tiếng Việt vào game và chơi PvE trên Linux.

## ● Xong

- DB cô lập: login/player; 7 blob PvE ghi và đọc lại qua kết nối mới.
- Source đã lên GitHub.

## ◐ Đang làm

- Connect: map tĩnh `0xda`→`0xdb`→`0xdc`→`0xdd`; chiều `0xdd` chưa rõ.
- Login/guard/bootstrap chưa chạy qua IPA.
- IPA phải tải server list qua HTTP `:80` hoặc `:8888`; chưa xác minh web endpoint.
- Gateway gốc: cổng `8902`, dùng DLL N3; framing/mã hóa chưa xác minh.

## ○ Còn lại

- Listener Linux, server list tới VPS, deploy; thử login/sảnh/PvE/relog bằng IPA.
- APK local và trang quản trị.

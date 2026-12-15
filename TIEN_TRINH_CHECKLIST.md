# Tiến trình

**Mục tiêu:** IPA vào game và chơi PvE trên Linux.

## ● Xong

- DB cô lập: login/player; schema và ghi/đọc lại 7 blob PvE qua kết nối mới.
- Map login/guard, bootstrap và lưu PvE IPA.
- Source đã lên GitHub.

## ◐ Đang làm

- Guard `0x26`/20 byte, reply đúng `0x26`, lỗi `0x29`; field reply chưa rõ.
- `DATAOK` callback đã map; độ dài gói và listener/bootstrap chưa rõ/chưa chạy.
- HTTPS, trận PvE thật và relog chưa thử qua IPA.

## ○ Còn lại

- IPA đăng nhập, vào sảnh, chơi PvE và tải lại tiến trình.
- Deploy server; sau đó APK và trang quản trị.

# Tiến trình

**Mục tiêu:** IPA vào game bằng tài khoản riêng; hiển thị tên tướng đúng; xử lý vùng Dynamic Island khi có mã nguồn iOS thật.

## ● Đã làm

- IPA tải tài nguyên và hiện server `Vietnam-demecia`.
- Đăng ký và đăng nhập đã đi qua IdentityService tới database game.
- Tìm ra nguyên nhân tên tướng `???`: patch `2.4.52` ghi tên Trung vào `/config/job.xml`, còn font trong IPA không có glyph CJK.
- Đã tạo patch `2.4.63` thay tên Trung bằng tên trong IPA gốc; không cần build lại IPA.
- Đã thêm `2.4.63` vào allowlist, build lại `route_api`; endpoint trả file đúng SHA-256.

## ◐ Đang làm

- Thoát hẳn rồi mở lại IPA để tải patch `2.4.63` và kiểm tra tên ở đội trưởng, rương, màn ải.

## ○ Chưa làm

- Chưa thêm viền đen/thu nhỏ vùng game cho Dynamic Island. IPA hiện có là binary; `ios-port/ios-app` chỉ là prototype, không có mã nguồn giao diện/engine của game để sửa vùng vẽ và tọa độ chạm.
- Chưa xác nhận hoàn tất PvE trên server.

**Tiếp theo:** thoát hẳn rồi mở lại IPA để tải patch và xác minh tên tướng trong game.

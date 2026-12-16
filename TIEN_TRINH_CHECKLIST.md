# Tiến trình

**Mục tiêu mới:** làm web GM tại `loltk.teck.io.vn/gm` trước; sau đó retarget APK về VPS; xử lý safe area IPA nếu có thể từ binary/source hiện có.

## ● Đã làm

- IPA tải tài nguyên và hiện server `Vietnam-demecia`.
- Đăng ký và đăng nhập đã đi qua IdentityService tới database game.
- Tìm ra nguyên nhân tên tướng `???`: patch `2.4.52` ghi tên Trung vào `/config/job.xml`, còn font trong IPA không có glyph CJK.
- Đã tạo patch `2.4.63` thay tên Trung bằng tên trong IPA gốc; không cần build lại IPA.
- Đã thêm `2.4.63` vào allowlist, build lại `route_api`; endpoint trả file đúng SHA-256.

## ◐ Đang làm

- Web GM bản đầu: đăng nhập riêng, tra cứu hồ sơ người chơi, chỉnh chỉ số có giới hạn.
- Cài web GM lên VPS, kiểm tra đăng nhập và quyền database.

## ○ Chưa làm

- Chưa retarget/build APK mới để kết nối VPS.
- Chưa xử lý vùng Dynamic Island trong IPA. IPA hiện có là binary; `ios-port/ios-app` chỉ là prototype, không có mã nguồn giao diện/engine của game để sửa vùng vẽ và tọa độ chạm.
- Chưa kiểm tra patch `2.4.63` hiển thị tên tướng trong IPA.
- Chưa xác nhận hoàn tất PvE trên server.

**Tiếp theo:** deploy `linux-server/deploy/install-gm-web.sh` trên VPS rồi đăng nhập tại `https://loltk.teck.io.vn/gm`.

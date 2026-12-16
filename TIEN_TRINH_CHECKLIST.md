# Tiến trình

**Mục tiêu mới:** làm web GM tại `loltk.teck.io.vn/gm` trước; sau đó retarget APK về VPS; xử lý safe area IPA nếu có thể từ binary/source hiện có.

## ● Đã làm

- IPA tải tài nguyên và hiện server `Vietnam-demecia`.
- Đăng ký và đăng nhập đã đi qua IdentityService tới database game.
- Tìm ra nguyên nhân tên tướng `???`: patch `2.4.52` ghi tên Trung vào `/config/job.xml`, còn font trong IPA không có glyph CJK.
- Đã tạo patch `2.4.63` thay tên Trung bằng tên trong IPA gốc; không cần build lại IPA.
- Đã thêm `2.4.63` vào allowlist, build lại `route_api`; endpoint trả file đúng SHA-256.
- Đã làm web GM tiếng Việt: đăng nhập riêng, tra cứu và chỉnh hồ sơ bằng quyền DB giới hạn.
- Đã có installer VPS cho `https://loltk.teck.io.vn/gm`; code đã đẩy lên branch GitHub.
- Đã chuẩn bị script retarget/ký APK trên VPS; APK nguồn là build `2.2.0`, chưa xác nhận tương thích server `2.4.52`.

## ◐ Đang làm

- Cài web GM lên VPS, kiểm tra đăng nhập và quyền database.
- Retarget APK về danh sách máy chủ VPS rồi cài thử trên Android.

## ○ Chưa làm

- Chưa retarget/build APK mới để kết nối VPS.
- Chưa xử lý vùng Dynamic Island trong IPA. IPA hiện có là binary; `ios-port/ios-app` chỉ là prototype, không có mã nguồn giao diện/engine của game để sửa vùng vẽ và tọa độ chạm.
- Chưa kiểm tra patch `2.4.63` hiển thị tên tướng trong IPA.
- Chưa xác nhận hoàn tất PvE trên server.
- Game core hiện vẫn là các EXE Windows chạy qua Wine; chưa được viết lại native Linux.

**Tiếp theo:** cài GM bằng lệnh trong `linux-server/gm_web/README.md`; sau đó build APK theo `client-tools/APK_VPS_BUILD.md`.

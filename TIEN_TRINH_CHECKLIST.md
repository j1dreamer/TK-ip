# Tiến trình

**Mục tiêu mới:** làm web GM tại `loltk.teck.io.vn/gm` trước; sau đó retarget APK về VPS; xử lý safe area IPA nếu có thể từ binary/source hiện có.

## ● Đã làm

- IPA tải tài nguyên và hiện server `Vietnam-demecia`.
- Đăng ký và đăng nhập đã đi qua IdentityService tới database game.
- Tìm ra nguyên nhân tên tướng `???`: patch `2.4.52` ghi tên Trung vào `/config/job.xml`, còn font trong IPA không có glyph CJK.
- Đã tạo patch `2.4.63` thay tên Trung bằng tên trong IPA gốc; không cần build lại IPA.
- Đã thêm `2.4.63` vào allowlist, build lại `route_api`; endpoint trả file đúng SHA-256.
- Đã làm web GM tiếng Việt: đăng nhập riêng, tra cứu và chỉnh hồ sơ bằng quyền DB giới hạn.
- Đã cài GM lên VPS: service `tk-gm-web` active, Caddy `/gm` trả HTTP 200, query DB bằng user GM giới hạn quyền đã qua.
- Đã chuẩn bị script retarget/ký APK trên VPS; APK nguồn là build `2.2.0`, chưa xác nhận tương thích server `2.4.52`.

## ◐ Đang làm

- Đăng nhập GM, thử tra cứu và sửa một nhân vật đang offline.
- Retarget APK về danh sách máy chủ VPS rồi cài thử trên Android.

## ○ Chưa làm

- Chưa xử lý vùng Dynamic Island trong IPA. IPA hiện có là binary; `ios-port/ios-app` chỉ là prototype, không có mã nguồn giao diện/engine của game để sửa vùng vẽ và tọa độ chạm.
- Chưa kiểm tra patch `2.4.63` hiển thị tên tướng trong IPA.
- Chưa xác nhận hoàn tất PvE trên server.
- Game core hiện vẫn là các EXE Windows chạy qua Wine; chưa được viết lại native Linux.

**Tiếp theo:** đăng nhập tại `https://loltk.teck.io.vn/gm`; sau đó chép APK nguồn lên VPS và build theo `client-tools/APK_VPS_BUILD.md`.

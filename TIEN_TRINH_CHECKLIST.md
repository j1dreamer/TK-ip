# Tiến trình

- ● GM `/gm`: danh sách tài khoản và tạo mã vật phẩm đã chạy trên VPS.
- ● Cấp đăng nhập GM dùng thử; đăng nhập API đã xác nhận.
- ● GM `/gm` đã cập nhật: mã tùy chỉnh, tìm vật phẩm, 12 phần thưởng, kim cương/EXP/điểm kỹ năng; lịch và quà Baron.
- ◐ Patch `.63/.64/.65`: 52 tên tướng, 466 tên vật phẩm, 827 dòng kỹ năng đã rà không còn `??`; client cần xác nhận đã tải và áp dụng.
- ● Patch server hiện có 52 ID tướng; dữ liệu client/nguồn có 61, trong đó 9 ID chưa có trong patch: 46, 52, 56, 57, 58, 61, 68, 69, 70. Chưa xác minh 9 ID này chạy được trong game.
- ◐ Thư item đã vào `T_MAIL`; quyền đọc và thư biên nhận đã cập nhật. Cần thử đổi mã thật trong IPA và mở thư.
- ◐ Đổi mã trả `error=0` khi thành công; cần xác nhận IPA hiện thông báo. Log: `journalctl -u tk-gm-web.service -f -o cat`.
- ◐ Socket Baron đọc được 3 cấu hình, 2 mẫu quà; chọn giờ/quà rồi lưu và restart core trong GM để áp dụng.
- ◐ Auto PvE: cho phép chuyển auto ở ải sau hướng dẫn sau khi đạt 3 sao; cần xác nhận trong client.
- ◐ Cần mở lại client sau cập nhật `.65` để xác nhận tên kỹ năng/vật phẩm; ảnh vẫn còn `?`.
- ● APK đã đổi server và ký lại; [tải APK 2.4.65](https://gofile.is/d/ihd_vX), cần thử trên Android.
- ○ IPA v14: chưa thể sửa Dynamic Island từ binary hiện có; thiếu source client iOS thật.
- ○ Chưa có game core Linux native; core hiện vẫn là EXE Windows chạy qua Wine.

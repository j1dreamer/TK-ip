# Tiến trình

- ● GM `/gm`: danh sách tài khoản và tạo mã vật phẩm đã chạy trên VPS.
- ● Cấp đăng nhập GM dùng thử; đăng nhập API đã xác nhận.
- ● GM `/gm` đã cập nhật: mã tùy chỉnh, tìm vật phẩm, 12 phần thưởng, kim cương/EXP/điểm kỹ năng; lịch và quà Baron.
- ● Patch `.66` đã deploy; manifest và endpoint trả đúng file 179127 byte. Log HTTP ghi nhận client đã tải patch.
- ◐ `.66` có 61/61 cấu hình tướng và tên skill Xin Zhao bằng tiếng Việt; IPA vẫn hiện `???`, cần xử lý bước client mount/cache.
- ◐ Patch chỉ cung cấp cấu hình/tên, không cấp sở hữu hay mảnh tướng; cần mã mảnh để triệu hồi Annie/Braum. Ba ID ma hóa là biến thể.
- ● Trần tích điểm kỹ năng VIP0 là 10; ảnh đang đầy điểm. Nút `Mua` mua điểm, không nâng cấp skill. Slot xanh/lam/tím cần tiến hóa; lý do skill đang mở không tăng cấp cần kiểm tra request thực tế.
- ◐ Thư item đã vào `T_MAIL`; quyền đọc và thư biên nhận đã cập nhật. Cần thử đổi mã thật trong IPA và mở thư.
- ◐ Đổi mã trả `error=0` khi thành công; cần xác nhận IPA hiện thông báo. Log: `journalctl -u tk-gm-web.service -f -o cat`.
- ◐ Socket Baron đọc được 3 cấu hình, 2 mẫu quà; chọn giờ/quà rồi lưu và restart core trong GM để áp dụng.
- ◐ Auto PvE: cho phép chuyển auto ở ải sau hướng dẫn sau khi đạt 3 sao; cần xác nhận trong client.
- ◐ Cần xác nhận tên vật phẩm trên client sau khi tải patch; ảnh mới vẫn có `???` ở tên skill.
- ● APK đã đổi server và ký lại; [tải APK 2.4.65](https://gofile.is/d/ihd_vX), cần thử trên Android.
- ○ IPA v14: chưa thể sửa Dynamic Island từ binary hiện có; thiếu source client iOS thật.
- ○ Chưa có game core Linux native; core hiện vẫn là EXE Windows chạy qua Wine.

## Patch va nang cap skill - 2026-12-17
- ● VPS phat patch .66 dung kich thuoc, SHA va CRC.
- ● IPA goc la data 2.4.50; patch .66 tai runtime, khong nhung trong IPA.
- ● .66 co skillbase tieng Viet tai /config/skillbase.xml va .bin.
- ● Client/core co PET_SKILL_LEVELUP; P_UPDATE_PET luu SKILL0..3.
- ● 10 diem la muc tich tru toi da; khong chan viec tieu diem nang skill.
- ○ Skill van hien ???; chua xac nhan client da mount skillbase .66.
- ○ Tap skill dang mo va doi chieu SKILLPOINT, SKILL0..3 truoc/sau.

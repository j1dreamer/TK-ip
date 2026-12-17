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
- ● IPA goc la data 2.4.50; .66 la patch runtime, khong nam trong IPA.
- ● VPS tung phat .66 dung kich thuoc, SHA va CRC; log ghi client tai file, nhung chua chung minh game da mount bang du lieu.
- ● Item/skill da Viet hoa co trong .64-.66; .66 rieng chi gui 4 bang, co the bo sot patch cu neu updater chi lay ban moi nhat.
- ● Da tao .67 gom 27 tai nguyen tu .64-.66, bat reboot=true: 368365 byte, CRC 611B9C8F.
- ● Da push source va patch .67 len branch linux-client-work-20261214 (commit 3ebc19a); cho deploy VPS, roi xac nhan IPA tai .67 va hien ten thay cho ???.
- ● Binary client co request PET_SKILL_LEVELUP; core co chuoi xu ly va database co P_UPDATE_PET luu SKILL0..3. Day la dau vet module, chua phai xac nhan xu ly thanh cong tren VPS.
- ● VIP0 tich toi da 10 diem skill; anh hien day diem, khong chung minh viec tieu diem bi chan.
- ○ Chua co runtime delta cua SKILLPOINT va SKILL0..3 khi bam nang skill; can xac nhan bang client va DB.
- ● UI co nut `pettrain.skill.levelup.add` tren tung dong skill; nut `Mua` rieng la mua them diem skill.

## Kiem tra mount patch - 2026-12-17
- ● Log VPS ghi IPA tai `.67` dung `368365` byte; build label `Build(2.4.52)` la build goc trong IPA, khong doi theo patch.
- ● Da xac nhan `.67` co ten/dich trong `item.xml`, `skillbase.xml` va `skillbase.bin`; chua co dau hieu client da mount.
- ● Da deploy patch chanary `.68`, URL file truc tiep khong query; endpoint local va public tra dung `368383` byte, CRC32 `EBF34812`, SHA-256 `7960c40e085e26cde0bcf45ab9a14071465cd57a60314bddfcf9bf0599eb5ccc`.
- ◐ Mo lai IPA va xem dong phien ban co hien `[PATCH 2.4.68 OK]` khong; day la dau hieu xac nhan `stringres.xml` da mount.
- ● DB game co `P_UPDATE_PET`/`P_UPDATE_PET2` luu `SKILL0..3`; bang `T_PLAYER_PET` da co view tuong thich chu hoa. Chua xac nhan thay doi diem va cap skill sau lan bam trong IPA.

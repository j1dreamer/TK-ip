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

## IPA rebuild - 2026-12-17
- ✗ Lan nhung dau tien lam sai so luong resource; user bao man hinh den. Khong dung goi `embedded-unsigned.ipa` cu.
- ✗ IPA v2 giu record/index nhung vao toi sanh roi tu thoat; khong dung goi `embedded-v2-unsigned.ipa` nua.
- ✗ IPA v3 da duoc thu tren iPhone nhung van thoat o sanh; ban nay chua dung duoc.
- ● V3 merge 25 resource vao XML goc iOS de giu cac ID rieng; skill binary dich 303 slot khop voi id.
- ● Xac nhan 8.274 record vat ly, 8.273 index, archive va IPA doc duoc; executable giu nguyen.
- ● Crash report 2026-12-17: `EXC_BAD_ACCESS` tai `0x8`, main thread `showDlg -> DlgSingletonEx::resetStageDlg -> SetGameStage`; day la loi null dialog khi chuyen stage.
- ● Executable cua IPA retarget truoc day va v3 co cung SHA-256 `3AC9C487...`; `data.rvp` khac nhau. V3 crash sau khi doi resource archive, nen quay lai IPA goc va phat patch rieng de khoanh vung.
- ● Crash report 2026-12-12 la loi rieng: nhan Cancel o `get_patch_error`, sau do thread TCP crash trong luc dong app.
- ◐ V3 van giu `apk_data_ver.cfg=2.4.50` va `vi_resource_rev.cfg=2.4.52-vi-vps-20261207-arm64-soha-v14`; manifest `.68` co `reboot=true`, nen can xac minh client co tai/apply lai patch server luc khoi dong hay khong.
- ○ Dung lai base retarget truoc do `artifacts/client-demecia-103.232.122.74-20261215-unsigned.ipa`; giu nguyen `data.rvp` va tach patch iOS thanh cac buoc nho.
- ○ IPA v3 chua ky: `artifacts/client-demecia-103.232.122.74-2.4.68-merged-v3-unsigned.ipa`.
- ○ Chua the build APK ARM64: chi co thu vien ELF32/ARM, khong co source engine hay thu vien `arm64-v8a`. Can xin source hoac bo binary ARM64 tu nha cung cap.

## Kiem tra APK thoat o sanh - 2026-12-17
- ● So sanh APK goc voi `tk-vps-signed-20261216.apk`: manifest, DEX, `data.rvp`, `libhpclient.so` va `libn3_engine.so` giong het; ban retarget chi doi `assets/thinclient.xml` va ky lai.
- ● Cac thu vien game trong APK la ARM 32-bit (`armeabi`/`armeabi-v7a`); khong co source engine hay `arm64-v8a` de build engine 64-bit.
- ● Da co dau vet tinh ve lech giao thuc: APK Viet gui goi gateway ID 1 dai 192 byte; gateway Windows hien co kiem tra dung 196 byte. Khong duoc tu chen 4 byte vi chua biet truong nao bi thieu.
- ◐ APK hien tai co the vao toi man hinh sanh roi thoat; nguyen nhan runtime chua duoc xac dinh tu file tinh.
- ○ Chua build lai APK. Can Android crash logcat va log gateway cua cung lan thu de xac dinh goi ID 1 bi tu choi hay process crash trong engine.

## IPA stability follow-up - 2026-12-17
- ● Crash log moi nhat: loi native `EXC_BAD_ACCESS` o `showDlg -> resetStageDlg -> SetGameStage`; khong co iOS source de sua truc tiep ham nay.
- ● Da tao lai IPA tu ban v14 goc, chi retarget server list va auth URL; `data.rvp` giu SHA-256 goc `8518F8D7...`, engine hash `3AC9C487...`.
- ● IPA candidate: `D:\Dev\TK\artifacts\client-demecia-ipa-stable-base-20261217-unsigned.ipa` (141,716,689 bytes; SHA-256 `5939B519...`). Goi chua ky.
- ◐ Candidate giu man hinh landscape full-screen; chua them khoang den cho Dynamic Island va chua xac nhan tren iPhone.
- ● VPS hien con phuc vu `.51/.52` va `.63-.70`; `.71` da duoc go khoi manifest sau khi khong co tac dung hien thi va IPA nhung patch crash.
- ● Backup trang thai chi co `.51/.52`: `/opt/loltk/native-prototype/www/patch.xml.bak-baseline-before-restore-20261217T060945Z`.
- ● IPA da upload GoFile, trang tra HTTP 200, kich thuoc khop. Link tam: `https://gofile.is/d/KL9j7x`.
- ○ Script thao tac co sao luu manifest: `linux-server/deploy/stage-ipa-stability-baseline.sh`.
- ◐ Neu IPA vao sanh va choi on dinh tren bo tai nguyen nen, them lai ban dich theo tung patch iOS-compatible de tim patch gay loi ma khong can sua engine.
- ○ APK van la engine ARM32; ban signed hien co chua duoc chung minh vao duoc gameplay. Uu tien IPA truoc; APK chi tiep tuc sau khi co logcat cua cung lan mo game.

## Kiem tra roster tuong - 2026-12-17
- ● APK 2.4.52, patch `.68` va nguon client `.2.6.9` deu co 61 ID tuong nguoi choi; `.2.6.9` khong co them ID tuong moi.
- ● Annie, Braum, Jinx, Nami, Vladimir, Lulu, Anivia, Volibear va ba dang Ma Hoa da co trong roster patch `.68`.
- ● Da tao patch `.69` phat lai 27 tai nguyen tu `.68`, sua `Alista` thanh `Alistar`, va them canary `[PATCH 2.4.69 HERO DATA]`.
- ● Patch `.69`: 368390 bytes, CRC32 `2F6D94C5`; builder giu timestamp resource de build lap lai cho cung ket qua.
- ● Da push commit `4c6b844` va deploy `.69` len VPS; endpoint local tra dung 368390 bytes, CRC32 `2F6D94C5`, SHA-256 khop.
- ● Nginx ghi nhan client ben ngoai da tai manifest va `/patch/cn.2.4.69.rvp` thanh cong (HTTP 200, 368390 bytes).
- ◐ Client hien `2.4.69` nhung item/skill/tuong van cu. Day chi xac nhan so phien ban updater; chua chung minh resource duoc mount.
- ◐ Canary `.69` nam trong `CLIENT_VERSION`, khong phai mot dau hieu hien thi da duoc xac nhan tren man hinh. Binary co nhan GUI rieng `login.label.version`; khong dung canary nay de ket luan mount.
- ● Da tao `.70` probe: giu 27 resource cumulative va gan `[PATCH 2.4.70]` vao nut Dang nhap trong `/gui/login.xml`; day la dau hieu truc tiep de kiem tra GUI VFS.
- ● `.70` probe da push commit `1b19be1` va deploy len VPS; manifest/allowlist co `.70`, endpoint tra 368406 bytes va SHA-256 khop `5579df861651dbf92073ae057978ce4027e55433a71c7dd4923f1139ac30009b`.
- ◐ Can mo lai IPA toi man hinh dang nhap va xem nut co hien `Đăng nhập [PATCH 2.4.70]` khong. Neu co ma item/skill van `???`, GUI da mount; tiep tuc kiem tra mount/uu tien/cache cua resource config.
- ● Da sua nhan tong ket installer `.70` bi in nham `.69`; chua chay lai installer vi chi la loi dong log.
- ● User xac nhan da ap dung `.70` va vao game; item/skill van `???`, hero roster khong doi. Probe `.70` khong sua duoc du lieu.
- ● Tim thay `skillbase.bin` trong patch full `.70` (362145 bytes, SHA `57a552...`) khac resource iOS goc (358260 bytes, SHA `5f9ea7...`).
- ● IPA v14 goc va stable-base cung co `data.rvp` SHA-256 `8518f8d7b554528186909509c06ce6a120ef7611b2e38533534cd9c04eb5363f`.
- ● Tao overlay iOS `.71` tu dung base nay: 25 resource da merge theo ID/index, `skillbase.bin` duoc ghep lai tu binary iOS; 368222 bytes, CRC32 `AA76B56C`, SHA-256 `81f6daf9590774c9c0022583f9b5772f1fac346eadf1ce8480339c998727415f`.
- ● `.71` da push len GitHub va deploy tren VPS; server xac nhan manifest va file patch khop size `368222`, CRC32 `AA76B56C`, SHA-256 `81f6daf9590774c9c0022583f9b5772f1fac346eadf1ce8480339c998727415f`.
- ● User da thu `.71`: chi so patch thay doi, item va skill van khong doi. Patch XML co chu Viet, nhung dieu nay xac nhan du lieu chua hien ra trong game.
- ● Dung lai full `data.rvp` tu base IPA va 25 resource cua `.71`, giu 8274 ban ghi vat ly; SHA-256 `9cbdcb43e7269a68ca7143c3dda9aecf477c7d5a1d8b95f19ee1a1c9e4e73964`.
- ● Dong goi IPA nhung `data.rvp` moi: `D:\Dev\TK\artifacts\client-demecia-ipa-ios-data-2.4.71-requires-signing.ipa`; SHA-256 `39eff888a89f94e710e58bc74419e0ba9aa1c139a2befaf83267bb7d9b17d4fe`; goi unsigned, can ky lai truoc khi cai.
- ● User cai IPA nhung `.71` va gui crash: `EXC_BAD_ACCESS` tai `showDlg -> resetStageDlg -> SetGameStage`, null pointer `0x8`; cung stack voi log crash truoc.
- ● Da tat entry `.71` tren manifest VPS, rebuild route-api va xac nhan manifest dung o `.70`; backup `/opt/loltk/native-prototype/www/patch.xml.bak-disable-2.4.71-20261217T083840Z`.
- ● Khong tiep tuc dung IPA nhung `.71`; phan executable khong doi, resource `data.rvp` la thay doi chinh va dang bi nghi ngo gay crash.
- ◐ Can quay lai IPA stable base, sau do phan tich/loc resource nao trong overlay gay loi truoc khi build lai.
- ◐ Roster `.69` co du ID tuong, nhung patch khong cap quyen so huu; neu sau khi mount van thieu, kiem tra du lieu so huu trong `t_player_pet`.
- ○ Tuong moi ngoai 61 ID can bo resource client moi (model, icon, skill va du lieu server); nguon hien co khong chua cac tai nguyen do.

## Goi du lieu iOS + roster - 2026-12-17
- ● Da tao IPA candidate tu IPA nen v14 on dinh; nhung du lieu `/config` va giao dien tu 25 resource iOS, giu nguyen executable.
- ✗ Khong dung IPA v5: user bao crash ngay luc mo app, `EXC_BAD_ACCESS` tai `showDlg -> resetStageDlg -> SetGameStage`, fault `0x8`.
- ● Build validator xac nhan 522 muc item ghep theo ID, 56 override, khong con Han/`??` trong ten va mo ta item cuoi.
- ◐ Skill XML co 827/827 ID khop; ten/mo ta khong con Han/`??`. Binary iOS chi co 239 nhom chuoi/305 slot de ghep; runtime chua xac nhan.
- ● Roster client co du 61 ID, gom Annie, Braum, Jinx, Nami, Vladimir, Lulu, Anivia, Volibear va ba Ma Hoa.
- ● GM source co danh sach 61 tuong va nut gui tuong con thieu qua thu, moi thu toi da 12 tuong, co ledger tranh gui lap.
- ○ IPA chua ky; may nay khong co cong cu/chung chi Apple de tao ban cai dat. Chua cai thu tren iPhone, nen chua the xac nhan het crash hoac het `???` runtime.
- ● GM source da deploy len VPS; vao `/gm`, chon nhan vat, bam `Gui tuong con thieu`, sau do nhan thu trong game de mo khoa tuong.
- ● Commit `efdb6b5` da push va deploy len VPS; `tk-gm-web` va socket worldboss active, `/gm` HTTPS tra 200, roster API yeu cau dang nhap (401 khi chua co session).
- ● IPA v5: 141,709,555 bytes; SHA-256 `816613b55fb8eb4e822c41bd19ffb523edb4e9aea3479ad5cd8d8b41cf93cde9`; embedded RVP khop SHA va 25/25 resource.
- ● Crash v5 dung cung executable goc SHA-256 `3ac9c48739f2231e31cc742e627f2b3dae961d6474425650d7067504e25e2065`; so sanh IPA cho thay chi `data.rvp` khac ban nen.
- ● Ca 24 XML trong overlay parse duoc; chua co bang chung static chi ra resource nao lam dialog bi null. V5 da bi rut lai, khong goi la ban choi duoc.
- ◐ Ban quay lui co `data.rvp` goc: `artifacts/client-demecia-ipa-stable-base-20261217-unsigned.ipa`; can ky lai va thu tren may, chua duoc user xac nhan.

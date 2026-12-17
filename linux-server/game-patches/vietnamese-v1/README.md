# Bản Việt hóa 2.4.65

`cn.2.4.64.rvp` dịch item, ải, quái, kỹ năng, nhiệm vụ, giao diện, VIP và tên mô hình. Bản này bổ sung `skillbase.bin`, nguồn kỹ năng nhị phân mà client iOS/Android dùng song song với XML; 1.220 chuỗi thuộc 827 kỹ năng được chuyển sang tiếng Việt. Bản `.65` cũng gửi lại `item.xml`, `skillbase.xml` và tên tướng của `.63` để giữ nguyên các bản dịch trước đó. Tổng số bản vá hiện có 466 item đã dịch.

PvE: ải đầu (`1001`) giữ chế độ thường để hoàn tất hướng dẫn. Các ải sau bật quyền chuyển auto sau khi đạt 3 sao (`auto=0` theo ý nghĩa trường trong XML gốc); không ép tự động ngay lần đánh đầu.

## Đóng gói

Trên máy có Node.js và thư mục nguồn giải nén:

```sh
node build-vietnamese-patch.mjs \
  --assets /path/to/extracted-rvp \
  --item-xml /path/to/extracted-rvp/asset_00769.xml
```

## Deploy lên VPS

Đặt repo đã giải nén tại `/root/tk-work-<commit>` rồi chạy:

```sh
bash /root/tk-work-<commit>/linux-server/deploy/install-vietnamese-patch-2.4.65.sh
```

Installer sao lưu manifest và route API, thêm patch `.65`, rebuild `route_api`, rồi đối chiếu dung lượng và CRC32 trên endpoint HTTP.

## Bản build 2.4.65

- Kích thước: `178168` byte
- CRC32: `90B15BF2`
- SHA-256: `5c886ee24edf5e929b05bd8edb3bf525250b854dc200f117d366eaaf936faaf4`

## Bản danh sách tướng 2.4.66

`.65` tiếp tục phát lại bảng tướng không đầy đủ của `.63`, nên còn thiếu 9 tướng có trong cấu hình gốc và 2 dạng Lulu. Builder `.66` lấy toàn bộ `/config/job.xml` từ `ios-port/extracted-rvp/asset_00771.xml`, giữ tên Latin hiện có, bổ sung Annie, Braum, Vladimir, Lulu, Anivia, Volibear, ba tướng ma hóa và hai dòng Lulu biến hình. Bản mới có 61/61 ID tướng người chơi và gửi lại item/kỹ năng đã Việt hóa để tương thích với client đã tải `.65`.

Build trên máy có Node.js và resource nguồn đã giải nén:

```sh
node linux-server/game-patches/vietnamese-v1/build-hero-list-patch-2.4.66.mjs
```

Deploy:

```sh
bash linux-server/deploy/install-vietnamese-patch-2.4.66.sh
```

Installer thêm `.66` vào manifest và allowlist, rebuild `route_api`, rồi kiểm tra kích thước, CRC32 và SHA-256 tải qua HTTP.

- Kích thước: `179127` byte
- CRC32: `47036674`
- SHA-256: `74b6fc650d9a4d133033963b6ad7191be3d763dc45216e76bd7dcb13da125c93`

## Bản gộp tài nguyên 2.4.67

Client báo phiên bản `.66` nhưng vẫn hiện tên `???`. Để không phụ thuộc việc updater có phát lại `.64` và `.65` hay không, `.67` gộp 27 tài nguyên từ `.64`, `.65` và `.66`, ưu tiên bản mới nhất theo từng đường dẫn. Manifest bật `reboot="true"` để client nạp lại tài nguyên sau khi tải. Patch chứa bản dịch item, màn hình, nhiệm vụ, ải, quái, skill, bảng tướng đầy đủ và `skillbase.bin`.

Build:

```sh
node linux-server/game-patches/vietnamese-v1/build-cumulative-patch-2.4.67.mjs
```

Deploy trên VPS Ubuntu:

```sh
bash /root/tk-work-<commit>/linux-server/deploy/install-vietnamese-patch-2.4.67.sh
```

Installer sao lưu manifest và route API, thêm `.67` vào allowlist, rebuild `route_api`, rồi kiểm tra kích thước, CRC32 và SHA-256 của file qua HTTP.

- Kích thước: `368365` byte
- CRC32: `611B9C8F`
- SHA-256: `0673674ab35291f2e507fbad1c1703942a96661cbb560736bad231d8663e4377`

## Phát lại roster và skill 2.4.69

Audit APK 2.4.52, patch `.68` và gói client `.2.6.9` trong nguồn Trung Quốc đều cho cùng 61 ID tướng người chơi. Các ID Annie, Braum, Jinx, Nami, Vladimir, Lulu, Anivia, Volibear và ba dạng Ma Hóa đã có trong roster; `.2.6.9` không thêm ID tướng chơi được. Patch `.69` phát lại nguyên bộ 27 tài nguyên từ `.68` để buộc client kiểm tra lại, cập nhật canary và sửa tên ID 25 từ `Alista` thành `Alistar`.

Build và kiểm tra:

```sh
node linux-server/game-patches/vietnamese-v1/build-patch-mount-canary-2.4.69.mjs
```

Deploy trên VPS Ubuntu sau khi lấy commit có patch `.69`:

```sh
bash /root/tk-work-<commit>/linux-server/deploy/install-patch-mount-canary-2.4.69.sh
```

Patch có `reboot="true"`. Canary `[PATCH 2.4.69 HERO DATA]` được đặt trong `CLIENT_VERSION`, nhưng chưa xác nhận chuỗi này là nhãn phiên bản đang hiển thị: giao diện đăng nhập có control riêng `login.label.version`, còn client có thể tự đặt nội dung động. Vì vậy, canary vắng mặt và số `2.4.69` đều không đủ để kết luận resource đã mount. Tướng mới ngoài 61 ID cần resource client mới có model, icon và dữ liệu skill; thêm ID vào `job.xml` một mình không đủ.

- Kích thước: `368390` byte
- CRC32: `2F6D94C5`
- SHA-256: `06c7ea126b52525891e7bb86c2b78e1687b9cac1c20c88a35228d5418d2eab7b`

## Kiểm tra GUI patch mount 2.4.70

Canary `.69` nằm trong `CLIENT_VERSION`; client dùng control đăng nhập riêng để hiển thị phiên bản nên chuỗi này không phải phép đo mount đáng tin cậy. Patch `.70` giữ nguyên 27 tài nguyên cumulative, đổi marker của `CLIENT_VERSION`, đồng thời đổi caption nút đăng nhập trong `/gui/login.xml` thành `Đăng nhập [PATCH 2.4.70]`. Marker này chỉ xác nhận GUI resource đã mount; nó không tự chứng minh `item.xml`, `job.xml` hay `skillbase.bin` đã được nạp.

Build:

```sh
node linux-server/game-patches/vietnamese-v1/build-visible-mount-canary-2.4.70.mjs
```

Deploy trên VPS sau khi tải commit có `.70`:

```sh
bash /root/tk-work-<commit>/linux-server/deploy/install-patch-mount-canary-2.4.70.sh
```

Kiểm tra nút `Đăng nhập [PATCH 2.4.70]` ở màn hình đăng nhập. Nếu marker xuất hiện mà tên item/skill vẫn là `???`, GUI đã mount; tiếp tục kiểm tra riêng đường mount, thứ tự ưu tiên và cache của các resource config.

## Overlay tài nguyên tương thích iOS 2.4.71

Patch `.70` full-resource vẫn không đổi dữ liệu trong IPA. Audit cho thấy `data.rvp` của IPA v14 và stable-base có cùng SHA-256 `8518f8d7b554528186909509c06ce6a120ef7611b2e38533534cd9c04eb5363f`, còn `skillbase.bin` trong patch full khác binary iOS gốc. `.71` là overlay đã merge theo `id`/`index` vào đúng resource iOS; nó chỉ thay các trường đã dịch và tạo lại `skillbase.bin` từ binary iOS.

- Kích thước: `368222` byte
- CRC32: `AA76B56C`
- SHA-256: `81f6daf9590774c9c0022583f9b5772f1fac346eadf1ce8480339c998727415f`

Build artifact version `.71` từ overlay iOS-compatible do `merge_ipa_patch_compat.mjs` tạo:

```sh
node linux-server/game-patches/vietnamese-v1/build-ios-compatible-patch-2.4.71.mjs /path/to/ios-compatible-overlay.rvp
```

Deploy:

```sh
bash /root/tk-work-<commit>/linux-server/deploy/install-ios-compatible-patch-2.4.71.sh
```

Overlay này được tạo cho đúng base IPA SHA nêu trên. Nó dịch các chuỗi có trong bảng ghép; những skill không có chuỗi/slot tương ứng trong binary iOS vẫn cần xử lý riêng.

## IPA nhúng dữ liệu 2.4.71

Người dùng đã thử patch server `.71`: số phiên bản đổi nhưng tên vật phẩm/kỹ năng trong game không đổi. Vì vậy đã tạo một `data.rvp` hoàn chỉnh mới bằng cách nhúng 25 resource của `.71` vào đúng archive iOS gốc, giữ nguyên các bản ghi còn lại. Công cụ kiểm tra đủ 8274 bản ghi và xác nhận cả 25 resource đã được thay.

Tạo archive đầy đủ:

```sh
node client-tools/embed_rvp_patch.mjs \
  /path/to/stable-base-data.rvp \
  linux-server/game-patches/vietnamese-v1/cn.2.4.71.rvp \
  /path/to/output-data.rvp
```

Archive đầy đủ có kích thước `134572633` byte và SHA-256 `9cbdcb43e7269a68ca7143c3dda9aecf477c7d5a1d8b95f19ee1a1c9e4e73964`.

IPA candidate đã đóng gói tại `artifacts/client-demecia-ipa-ios-data-2.4.71-requires-signing.ipa` (141709706 byte; SHA-256 `39eff888a89f94e710e58bc74419e0ba9aa1c139a2befaf83267bb7d9b17d4fe`). Người dùng cài thử và gặp crash `EXC_BAD_ACCESS` tại `showDlg -> resetStageDlg -> SetGameStage`. Không dùng candidate này. Entry `.71` đã được gỡ khỏi manifest VPS, backup nằm tại `/opt/loltk/native-prototype/www/patch.xml.bak-disable-2.4.71-20261217T083840Z`. Cần quay lại IPA stable base và cô lập resource gây crash trước khi build tiếp.

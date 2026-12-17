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

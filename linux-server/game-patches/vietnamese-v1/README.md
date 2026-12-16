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

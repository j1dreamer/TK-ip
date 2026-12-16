# Bản Việt hóa 2.4.64

`cn.2.4.64.rvp` thay tên và mô tả trong item, ải, quái, kỹ năng, nhiệm vụ, giao diện, VIP và tên mô hình. Nguồn dùng cấu hình của client v14; 466 item đang có trong bản này được dịch. File `.63` hiện có tiếp tục giữ tên tướng.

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
bash /root/tk-work-<commit>/linux-server/deploy/install-vietnamese-patch.sh
```

Installer sao lưu manifest và route API, thêm patch `.64`, rebuild `route_api`, rồi đối chiếu dung lượng và CRC32 trên endpoint HTTP.

## Bản build hiện tại

- Kích thước: `303232` byte
- CRC32: `46A9E85F`
- SHA-256: `eb0aee5bfb3ef8770a24da0d1bd63d153ce97dd208ce4c183f2e915cd66a43b6`

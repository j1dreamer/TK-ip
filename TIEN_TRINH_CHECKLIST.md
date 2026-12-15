# Tiến trình và checklist: Server Linux + client IPA/APK

![Infographic tổng quan tiến trình](TIEN_TRINH_OVERVIEW.png)

**Cập nhật:** 2026-12-15
**Trạng thái:** Đang phân tích giao thức. Chưa có game server Linux chạy được; IPA chưa đăng nhập/chơi với server riêng.

## Mục tiêu

- Viết lại server native Linux cho VPS Ubuntu `103.232.122.74`; không chạy server game trên Windows.
- Ưu tiên IPA v14 tiếng Việt: đăng nhập, vào sảnh, chơi một trận PvE và tải lại được kết quả.
- Bàn giao IPA retarget để chủ máy tự ký/cài bằng sideload.
- Sau khi IPA chơi được, chuyển endpoint sang APK và hoàn thiện admin riêng.

## Tiến độ

| Hạng mục | Trạng thái | Đã xác nhận | Còn thiếu |
|---|---|---|---|
| Tài nguyên server | Đã khảo sát | RAR có binary Windows và dữ liệu | Không có source C/C++; cần viết lại Linux |
| VPS/database | Đã kiểm tra riêng | Ubuntu 22.04.5 x86_64, Docker; MySQL 5.5.62 restore trong container cô lập; login procedure và tạo nhân vật chạy với dữ liệu thử | Chưa kết nối service Linux hoặc database production |
| IPA retarget | Bản thử | IPA chưa ký trỏ server-list/auth `:8888`, gateway `:8902`; gói ZIP hợp lệ | Chưa cài/chạy; endpoint chưa được server phục vụ |
| Guard/login | Mismatch, impact chưa rõ | IPA gửi ID `0x26`, gói 20 byte; server gốc đăng ký `0x27`; callback không kiểm tra success | Xác định semantics/reply; không kết luận đây là hard gate nếu chưa kiểm chứng |
| Bootstrap/sảnh | Chưa triển khai | Ánh xạ tĩnh: `0x04` login, `0x14` team, `0x10` item, `0x11` quest, `0x12` PvE | Tạo payload từ DB và xác minh trên IPA |
| PvE | Đã lần ra luồng tĩnh | Tương tác: `0x32 → 0x33 → 0x3a → 0x3b`; saver chuyển snapshot sang queue | Xác nhận status/reward và DB commit; chưa chứng minh thắng/lưu bền |
| Linux services | Chưa hoàn tất | Có module thử nghiệm auth/DB/protocol | Listener, session/router, bootstrap và xử lý game end-to-end |
| Deploy VPS | Chưa làm | VPS/Docker đã kiểm tra; production chưa bị thay đổi | Đóng gói, secret, health check, deploy staging |
| IPA thực tế | Chưa làm | — | Cài, đăng nhập, vào sảnh, hoàn tất PvE, đăng nhập lại để xác nhận lưu |
| APK/admin | Chưa làm | APK có sẵn để đối chiếu | Chuyển endpoint sau IPA; admin sau khi service nền ổn định |

## Blocker chi tiết

### Guard `0x26`

- IPA gửi request 20 byte, ID `0x26`. Các server binary trong workspace chỉ có handler `0x27`; gateway giữ nguyên ID.
- Helper cũ đọc tới `+0x1b`, vượt cuối gói IPA tại `+0x13`. Chỉ đổi ID hoặc gọi helper đó với buffer 20 byte đều không an toàn.
- Request `+0x0c` lấy từ incoming buffer `+0x4c`; request `+0x10` lấy từ client state `+0x4614`. Ý nghĩa hai giá trị chưa rõ.
- IPA đăng ký response `0x26` là `GMM2C_PLAYER_LOGIN_GUARD_PWD`, callback `CLogin::OnL2CLoginGuardPwd`; validator client zero-init và callback cần tối thiểu 20 byte để đọc.
- Callback `CLogin::OnL2CLoginGuardPwd` chép dword `+8` vào client state và dword `+0x10` vào global state, ẩn loading và xóa cờ; nó không kiểm tra success/failure.
- Quét tĩnh không thấy read trực tiếp các state fields này hoặc lời gọi thẳng tới bootstrap từ callback; vẫn có thể có đường dùng gián tiếp. Tác động lên login và schema/ý nghĩa reply chưa rõ.

### Lưu PvE

- Manager nhận `0x3a`, cập nhật state trong bộ nhớ, đánh dấu dirty và trả `0x3b` khi battle flag còn bật.
- Batch saver đọc dirty flag và chuyển snapshot qua queue `0x42b3c0`.
- Chưa có bằng chứng handler kết quả gọi saver trực tiếp hoặc queue consumer commit xuống MySQL.

## Checklist tiếp theo

1. [ ] Xác định semantics request/reply `0x26` bằng dataflow hoặc staging runtime trace.
2. [ ] Xác nhận callback `0x26` có phải gate login không; sau đó viết handler Linux 20 byte nếu luồng cần nó.
3. [ ] Hoàn tất gateway, framing, session, auth/server-list và kết nối MySQL nội bộ.
4. [ ] Phát bootstrap từ DB thật và xác minh IPA vào sảnh.
5. [ ] Hoàn tất PvE tương tác; xác nhận status, reward và save/reload.
6. [ ] Chạy staging trên VPS với health check; không public MySQL trực tiếp.
7. [ ] Retarget/đóng gói IPA; chủ máy sideload và kiểm tra trên iPhone.
8. [ ] Sau khi IPA chơi được, chuyển APK và hoàn thiện admin riêng.
9. [ ] Bàn giao lệnh deploy Linux và hướng dẫn quản trị.

## Điều kiện hoàn tất

- Server native Linux chạy trên VPS với database riêng.
- IPA đăng nhập, vào sảnh, tải nhân vật, hoàn tất PvE và vẫn thấy kết quả sau đăng nhập lại.
- APK trỏ về server riêng; admin và hướng dẫn deploy được bàn giao.

## Repo và tài liệu

- Nhánh: `linux-client-work-20261214`
- Lấy commit mới nhất bằng `git log -1` trên nhánh trên.
- [Mục tiêu và kế hoạch chi tiết](MUC_TIEU_LINUX_VA_CLIENT.md)
- [Bản đồ giao thức IPA v14](client-tools/gateway-next/ios-v14-protocol-map.md)
- [Phân tích framing/guard server gốc](client-tools/gateway-next/PROTOCOL_NEXT.md)
- Push chỉ gồm source/tài liệu; không có IPA, APK hay dump database.

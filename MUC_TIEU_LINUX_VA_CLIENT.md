# Mục tiêu: server Linux và client tiếng Việt

- Khảo sát bộ server trong RAR và các client APK, IPA được cung cấp; xác định khả năng tương thích và các địa chỉ kết nối.
- Xây dựng bộ mã nguồn server chạy native trên Linux cho VPS, gồm dữ liệu, cấu hình, hướng dẫn build và triển khai; không triển khai trên Windows.
- Chuẩn bị chức năng quản trị riêng cho chủ server.
- Chỉnh APK và IPA tiếng Việt để kết nối tới server riêng; bàn giao các bản có thể cài và chơi sau khi kiểm chứng.
- IPA v14 hiện có kết nối đến server của người khác; APK offline và bộ client Trung Quốc là các nguồn đối chiếu.

Các vấn đề còn mở: khả năng phục hồi logic server từ tài liệu được cung cấp, cơ chế ký/cài lại client và khả năng tương thích giao thức đầy đủ. Không coi bản build thử hay server tương thích một phần là hoàn thành.

## Môi trường đã xác nhận

- VPS đích: Ubuntu 22.04.5 LTS, x86_64, IP công khai `103.232.122.74`; Docker đã cài.
- Không tìm thấy mã nguồn C/C++ hoặc dự án build server trong RAR. Gói chỉ có binary Windows và cấu hình/dữ liệu. Vì vậy server Linux cần được viết lại từ giao thức quan sát được; không thể biên dịch lại binary Windows thành Linux.
- Cấu hình gateway gốc khai báo cổng công khai `8902` và `SGW-NetEncrypt=0`. Các cổng nội bộ trong cấu hình gốc không đồng nghĩa chúng đã được triển khai trên VPS.

## Kiểm chứng đã hoàn tất trên bản sao cô lập

- Khôi phục dump MySQL 5.5.62 từ bản sao riêng; database và procedure được nạp lại thành công với `lower_case_table_names=1`.
- Tài khoản tổng hợp qua procedure đăng nhập: mật khẩu đúng trả thành công, mật khẩu sai bị từ chối; tài khoản thử được xóa.
- Procedure tạo nhân vật trả một hàng `t_player` gồm 47 cột. Tra cứu theo `PLAYER_ID` trả một hàng; cả tám bảng phụ (`item`, `quest`, `pve`, `activity`, `pet_recently`, `friendrequest`, `train`, `guild`) đều có một hàng. Tài khoản thử đã được xóa.
- Đây chỉ là kiểm chứng database trên container không có mạng, chưa phải kiểm thử gateway, server production hay IPA.

## Điều kiện để hoàn thành mục tiêu

1. Viết và chạy được gateway/game services native Linux, có cấu hình an toàn cho VPS và kết nối database riêng.
2. Khôi phục đúng giao thức client, gồm framing, đăng nhập, chọn/tạo nhân vật và payload trạng thái nhân vật; không phát dữ liệu giả để đánh dấu đăng nhập thành công.
3. Chỉnh endpoint của IPA tiếng Việt sang `103.232.122.74`, dựng endpoint danh sách máy chủ và đăng nhập tương thích; bàn giao IPA retarget có cấu trúc hợp lệ để chủ máy tự ký/cài bằng công cụ sideload.
4. Kiểm thử thực tế từ IPA: đăng nhập, vào thế giới game, tải được nhân vật và hoàn tất một luồng chơi cơ bản.
5. Bàn giao lệnh triển khai VPS và hướng dẫn quản trị riêng. Không đánh dấu hoàn tất trước khi đạt bước 4.

## Trạng thái hiện tại

Chưa có gateway/game service Linux chạy được. Bản đồ hiện tại lấy IPA v14 arm64 làm chuẩn; các báo cáo Android trước đây chỉ dùng để đối chiếu.

IPA ứng viên chưa ký đã được tạo tại workspace, trỏ server-list/auth tới `103.232.122.74:8888` và gateway tới `103.232.122.74:8902`. ZIP hợp lệ; đã thay URL cũ và bỏ chữ ký gốc. IPA chưa được cài/chạy thử.

Đã đối chiếu trực tiếp executable IPA với serializer manager gốc: ID `0x04` là login success, `0x14` team, `0x10` item, `0x11` quest, `0x12` PvE state. Kích thước serializer manager khớp các receiver iOS. Lưu ý: báo cáo Android cũ gán `0x12` thành player login; ánh xạ đó không đúng cho IPA này. Xem [ios-v14-protocol-map.md](client-tools/gateway-next/ios-v14-protocol-map.md).

Guard vẫn là blocker đăng nhập: IPA gửi ID `0x26`, nhưng các binary server gốc trong workspace chỉ đăng ký guard `0x27`; gateway giữ nguyên ID và dispatcher tra chính xác. Không có handler `0x26` trong server binaries đã rà. Handler `0x27` không đặt giới hạn độ dài; helper nhận cùng base payload và đọc `+0x14..+0x1b`, vượt ngoài gói IPA khai báo 20 byte, nên không thể chỉ alias ID rồi gọi helper này. Đã lần được request `+0x0c` về incoming buffer `+0x4c`, request `+0x10` về client state `+0x4614`, và callback `0x26` chép hai dword vào client/global state mà không kiểm tra success. Ý nghĩa các trường và schema reply vẫn chưa rõ. PvE: hai UI callsite tạo `DlgEmbattle` mode 1; serializer đặt `0x32 +0x18=0`, manager đặt cờ active battle rồi gửi `0x33`. Client gửi `0x3a`; manager gọi builder `0x3b` khi cờ còn bật, cập nhật session/player trong bộ nhớ và đánh dấu dirty. Saver độc lập chuyển snapshot trạng thái vào queue, nhưng chưa xác nhận callgraph nối result handler tới saver hay queue consumer ghi SQL. Hàm `0x444040` chỉ xóa scratch của trận. Ý nghĩa status và persist bền vẫn chưa xác minh.

## Goal update — 2026-12-15

Ưu tiên hoàn tất IPA v14 tiếng Việt trước, rồi đưa cấu hình tương ứng sang APK. Định nghĩa “chơi được” cho đợt này: từ iPhone đăng nhập vào server riêng, tạo/chọn nhân vật, vào được sảnh, hoàn thành ít nhất một trận PvE và thấy kết quả được lưu sau khi đăng nhập lại. Server chạy native Linux trên VPS; không dùng Windows runtime để thay cho bản viết lại.

## Plan

1. **Đăng nhập IPA:** xác minh request auth của IPA, framing tại cổng gateway, session ID và chuyển tiếp auth tới game login. Giải quyết payload guard `0x26` gồm độ dài, challenge, vùng byte chưa khởi tạo và response class; không đổi sang `0x27` theo suy đoán.
2. **Bootstrap/sảnh:** mã hóa response iOS theo thứ tự `0x04`, `0x14`, `0x10`, `0x11`, `0x12`; điền trạng thái từ DB cùng 13 loader đã map. Trace callback/layout trường bắt buộc của từng receiver. `0x112` chỉ triển khai nếu xác minh IPA thực sự đăng ký hoặc chờ nó.
3. **Dịch vụ native Linux:** triển khai listener gateway TCP 8902, endpoint auth/server-list theo cách IPA thực sự gọi, session/router và DB riêng trên mạng nội bộ; đóng gói Docker/systemd có secret bên ngoài repo và không public MySQL 3306.
4. **PvE:** xử lý tuyến tương tác của `DlgEmbattle`: mode 1 gửi `0x32` với byte `+0x18 = 0`, khác nút `tryBattle` ghi `1/1` và nhận ngay `0x3b`. Xác minh manager trả `0x33`, client mô phỏng trận rồi gửi `0x3a`; lần theo điều kiện thắng/thua, reward và dirty state tới thao tác DB. Chỉ hỗ trợ một trận cơ bản sau khi các trường và persist đã được xác nhận; không dùng nhánh đánh nhanh làm bằng chứng thắng.
5. **IPA và triển khai:** retarget IPA sau khi protocol/cổng ổn định, đóng gói và kiểm tra cấu trúc; chủ máy tự ký/cài bằng công cụ sideload như đã yêu cầu. Chỉ đưa lệnh triển khai VPS sau khi gói server được kiểm tra trên DB sao lưu và có health/readiness check.
6. **Kiểm chứng kết thúc:** IPA được cài và đăng nhập từ iPhone, tạo/chọn nhân vật, vào sảnh, hoàn tất một PvE, thoát/đăng nhập lại vẫn thấy kết quả đã lưu. Sau đó mới kiểm tra APK và hoàn thiện phần quản trị.

## Tiến độ và bước kế tiếp

- **Đã làm:** xác nhận database/procedure đăng nhập và tạo nhân vật trên bản sao cô lập; nhận diện ID/độ dài bootstrap IPA; tìm serializer `0x33` và `0x3b`; thêm parser chỉ kiểm tra cấu trúc, không tạo packet giả. Chín kiểm tra cục bộ cho kích thước/offset đã qua; đây không phải kiểm thử client/server.
- **Đang làm:** lần consumer của dirty byte `+0x456b` và queue `0x42b3c0` tới DB, xác nhận điều kiện status/reward, đồng thời giải quyết guard `0x26`. Đã xác nhận UI tạo mode 1, request `+0x18=0`, client chạy tuyến `0x33 → 0x3a`, manager trả `0x3b` khi battle flag còn bật; queue handoff có bằng chứng nhưng DB commit chưa.
- **Tiếp theo:** hoàn tất một luồng PvE tương tác từ request tới save/reload; song song khép guard `0x26`/phiên đăng nhập và bootstrap. Khi các payload được xác nhận, triển khai listener Linux, auth/server-list, router và DB adapter; sau đó kiểm tra IPA thực tế.
- **Sau khi protocol server chạy:** nối payload PvE với dữ liệu game, kiểm tra save/reload, retarget/ký IPA, triển khai staging có health check rồi kiểm tra trên iPhone thật. Sau đó chuyển cấu hình sang APK và làm quản trị.

Bằng chứng và giới hạn protocol được ghi tại [ios-v14-protocol-map.md](client-tools/gateway-next/ios-v14-protocol-map.md). Chưa có server game Linux chạy được, chưa triển khai lên VPS production, và chưa thể đưa lệnh deploy để IPA chơi.

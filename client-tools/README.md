# Chỉnh địa chỉ server cho client

`retarget.py` tạo bản sao APK hoặc IPA với URL danh sách server mới trong `thinclient.xml`, giữ các tham số phiên bản và nền tảng còn lại. Với IPA v14, script còn thay URL xác thực cố định trong executable và cập nhật độ dài CFString tương ứng; URL mới phải dài tối đa 41 byte để giữ nguyên kích thước binary. Ví dụ:

```text
python client-tools/retarget.py "lol truyền kỳ update_btd.apk" client-moi.apk http://YOUR_HOST/server_apk.xml
python client-tools/retarget.py LOLTruyenKy_iOS_v14_FullScreen.ipa client-moi.ipa https://YOUR_HOST/server_apk.xml --ios-auth-url https://YOUR_SHORT_HOST/a
```

Hai file đầu ra chưa ký và chưa dùng được để cài trực tiếp. APK cần căn chỉnh và ký bằng Android SDK; IPA cần ký với provisioning phù hợp. Chữ ký cũ của ứng dụng không còn hợp lệ sau khi sửa. Với IPA, URL fallback được ghi tại `/a` để vừa giới hạn CFString cố định vừa dùng HTTPS; URL trong `ucloginproxy` của server-list sẽ tạo đường dẫn `/loginproxy/auth.php` và `/loginproxy/login_query.php` riêng.

`linux-server/identity/service.py` hiện có hai route JSON `/loginproxy/auth.php` và `/a`, cùng route text `/loginproxy/login_query.php`. Route game-proxy tắt mặc định; chỉ bật với legacy MySQL backend và danh sách `centerType` cho phép. Đây là phần identity/handoff, chưa phải gateway/game server hoàn chỉnh và chưa chứng minh IPA vào sảnh hoặc chơi được.

IPA v14's handoff parser appears to accept `http://` only. The safer option is the WireGuard route in `linux-server/deploy/WIREGUARD_HANDOFF.md`. The operator has also authorized a temporary public HTTP handoff; that route may expose `sid` and is documented in `linux-server/deploy/PUBLIC_HTTP_HANDOFF.md`.

APK còn chứa URL của SDK Soha, dịch vụ đăng nhập và thanh toán trong `classes.dex`; script hiện không chỉnh chúng. Chưa xác định đường code thực sự gọi mọi URL đó.

Script không sửa file gốc và không ghi đè file đầu ra đã tồn tại. Cần bảo vệ các đường dẫn và tài nguyên chứa thông tin đăng nhập khi triển khai server.

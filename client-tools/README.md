# Chỉnh địa chỉ server cho client

`retarget.py` tạo bản sao APK hoặc IPA với URL danh sách server mới trong `thinclient.xml`, giữ các tham số phiên bản và nền tảng còn lại. Với IPA v14, script còn thay URL xác thực cố định trong executable và cập nhật độ dài CFString tương ứng; URL mới phải dài tối đa 41 byte để giữ nguyên kích thước binary. Ví dụ:

```text
python client-tools/retarget.py "lol truyền kỳ update_btd.apk" client-moi.apk http://YOUR_HOST/server_apk.xml
python client-tools/retarget.py LOLTruyenKy_iOS_v14_FullScreen.ipa client-moi.ipa http://YOUR_HOST/server_apk.xml --ios-auth-url http://YOUR_HOST/loginproxy/auth.php
```

Hai file đầu ra chưa ký và chưa dùng được để cài trực tiếp. APK cần căn chỉnh và ký bằng Android SDK; IPA cần ký với provisioning phù hợp. Chữ ký cũ của ứng dụng không còn hợp lệ sau khi sửa. Khi thay bằng địa chỉ thực, cần cấu hình dịch vụ danh sách server, đăng nhập và gateway tương thích; thay URL không chứng minh client có thể chơi.

APK còn chứa URL của SDK Soha, dịch vụ đăng nhập và thanh toán trong `classes.dex`; script hiện không chỉnh chúng. Chưa xác định đường code thực sự gọi mọi URL đó. Server gốc trong workspace không có `loginproxy/auth.php` tương ứng IPA; cần phục hồi dịch vụ này trước khi đăng nhập trên server riêng.

Script không sửa file gốc và không ghi đè file đầu ra đã tồn tại. Cần bảo vệ các đường dẫn và tài nguyên chứa thông tin đăng nhập khi triển khai server.

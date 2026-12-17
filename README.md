# Công việc khôi phục server Linux và client

Đây là mã và tài liệu khảo sát đang thực hiện. Server game native Linux, các dịch vụ đăng nhập và bộ client chơi được **chưa hoàn thành và chưa được kiểm chứng**; không có lệnh deploy game hoàn chỉnh ở đây.

- `linux-server/`: các hàm giao thức thử nghiệm và công cụ chuẩn bị, xuất dữ liệu MySQL.
- `client-tools/`: công cụ chỉnh địa chỉ và bằng chứng phân tích client. Bản đồ giao thức iOS v14 ở `client-tools/gateway-next/ios-v14-protocol-map.md`. Công cụ chỉnh địa chỉ tạo gói chưa ký, không chứng minh client chơi được.
- `linux-server/protocol/ios_v14.py`: kiểm tra cấu trúc một số gói iOS đã truy được; chưa phải listener/game server.
- `MUC_TIEU_LINUX_VA_CLIENT.md`: mục tiêu và giới hạn của công việc.

Repo không chứa các gói IPA, APK hoặc dữ liệu game gốc. Không chạy các module thử nghiệm làm dịch vụ production.

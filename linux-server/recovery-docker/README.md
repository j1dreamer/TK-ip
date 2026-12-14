# Phục hồi MySQL 5.5 trong Docker trên Linux

Bộ công cụ thử nghiệm ngoại tuyến cho VPS Ubuntu 22.04 x86_64. Không deploy và không dùng datadir Windows làm nguồn duy nhất.

## Image đã xác minh

Docker Hub vẫn liệt kê image **Docker Official Image** `mysql:5.5.62`, `linux/amd64`. Tag này là MySQL 5.5.62, không phải 5.5.20. Tag đã được publish nhiều năm trước; đây là image legacy chỉ dùng trong vùng cô lập để thử đọc bản sao dữ liệu. Không dùng nó làm dịch vụ chạy lâu dài.

Trước khi chạm dữ liệu trên VPS, tải image và ghi nhận digest thực tế:

```sh
docker pull mysql:5.5.62
docker image inspect mysql:5.5.62 --format '{{index .RepoDigests 0}}'
docker image inspect mysql:5.5.62 --format '{{.Os}}/{{.Architecture}}'
```

Kiểm tra kết quả là `linux/amd64`. Dùng digest đã ghi để tái lập thử nghiệm; nếu tag không còn lấy được, dừng lại và đánh giá image archive đã xác minh riêng. Không đổi sang MySQL 8/MariaDB cho lần mở datadir đầu tiên.

## Điều kiện trước khi chạy

- Dừng sạch dịch vụ MySQL Windows và mọi writer; copia nguồn datadir sang ổ Linux đủ dung lượng.
- Chuyển bản sao bằng cơ chế đã xác minh và giữ nguyên Windows source. Datadir Windows **chưa được chứng minh tương thích** Linux; việc chạy Docker Linux không tự chuyển đổi định dạng/OS.
- Trên Linux, tạo một clone riêng từ bản sao đã dừng bằng `prepare_mysql_datadir.py` theo `../DATABASE_EXPORT.md`. Clone phải chứa `ibdata1`, `ib_logfile0`, `ib_logfile1`, thư mục `mysql` và đủ các schema. Không chỉ copy thư mục schema: InnoDB dùng shared tablespace.
- 81 GB dung lượng VPS cần được kiểm tra thực tế trước khi copy: datadir, thêm clone, image, log và dump đều cần chỗ. Đừng dựa vào tổng dung lượng ổ đĩa.
- Docker engine hoạt động và image tải thành công. Xác minh `lower_case_table_names` từ Windows `my.ini`/bản chạy gốc và đối chiếu cách viết hoa/thường tên file schema trước khi khởi động. Lệnh dưới đặt `1` theo khuyến nghị MySQL 5.5 cho chuyển InnoDB Windows sang Linux; vẫn cần kiểm chứng với bản sao thực tế.

## Khởi chạy clone

Từ thư mục này trên VPS:

```sh
chmod 700 run-mysql55.sh
chmod 600 /srv/mysql-recovery/mysql-client.cnf
./run-mysql55.sh /srv/mysql-recovery/clone mysql55-recovery-01 /srv/mysql-recovery/mysql-client.cnf
```

Script chỉ chấp nhận datadir hiện hữu có `ibdata1` và `mysql/`, không theo symlink, không ghi đè container cùng tên, và không xóa/tạo/copy dữ liệu. Container dùng `--network none`, `--skip-networking`, socket Unix, không có `-p` hay `--publish`. Docker entrypoint/server có thể chỉnh sửa datadir đã mount khi khởi động; vì vậy đường dẫn đầu vào bắt buộc phải là clone bỏ được. Chạy foreground và lưu log:

```sh
docker logs mysql55-recovery-01
docker inspect mysql55-recovery-01 --format '{{json .HostConfig.NetworkMode}} {{json .HostConfig.PortBindings}}'
```

Nếu server không khởi động, dừng tại đó; giữ nguyên log và clone bị lỗi để điều tra. Không lặp lại startup trên clone đó và không chạy `chown` hay recovery option lên source. Tạo clone mới từ source bất biến sau khi xác định hướng thử tiếp theo.

## Export khi socket đã sẵn sàng

Tài khoản và grant hiện hữu có thể khác; xác minh trên VPS bằng cách đọc cấu hình lịch sử, không đặt lại mật khẩu hoặc sửa hệ thống grant một cách tùy tiện. Tạo option file `[client]` chứa user/password, quyền `600`. Truyền file này làm đối số thứ ba cho `run-mysql55.sh`; script mount nó read-only vào container. Không đưa mật khẩu qua command line.

Theo `../export_legacy_database.py`, `export-via-docker.py` export bốn schema `hp_account_head`, `hp_game_head`, `hp_gm_head`, `hp_log_head` với routines, triggers, events và hex blob bằng mysqldump trong container. Helper xác nhận container đang chạy, network mode là none và không publish port; tạo output mới với mode `600`, từ chối ghi đè và xóa output chưa hoàn tất nếu mysqldump lỗi.

```sh
python3 export-via-docker.py --container mysql55-recovery-01 \
  --defaults-file /srv/mysql-recovery/mysql-client.cnf \
  --output /srv/mysql-recovery/game-backup.sql
```

Thao tác trên VPS vẫn cần xác minh login/schema và kiểm tra output thực tế. Dump có thể chứa account/hash nên tiếp tục bảo vệ tương đương datadir.

Sau export, restore vào database thử nghiệm cô lập rồi đối chiếu schema, procedures, triggers, events, row counts và hành vi game như `DATABASE_EXPORT.md` yêu cầu. Chỉ có dump thành công chưa chứng minh tương thích ứng dụng.

## Các kiểm chứng bắt buộc trên VPS

1. Xác nhận source là bản sao hoàn chỉnh và bất biến; so sánh manifest/checksum của source trước và sau toàn bộ thao tác.
2. Xác nhận image architecture/digest; thử `mysqld --version` và khởi chạy trên clone riêng.
3. Kiểm tra tên bảng/case, log InnoDB, lỗi redo log, quyền filesystem, bộ nhớ và dung lượng trước khi đánh giá kết quả.
4. Xác nhận không có port mapping và không có interface mạng container; socket là đường kết nối duy nhất.
5. Export/restore, so sánh kết quả và giữ dump/log với quyền hạn chế.

Đã thử trên VPS Ubuntu 22.04 x86_64: clone khởi động trên MySQL 5.5.62 trong container cô lập, export thành công, và dump được nạp vào container 5.5.62 mới. Lỗi truy vấn bảng chữ hoa gặp với `lower_case_table_names=0` không còn xuất hiện trong thử nghiệm với giá trị `1`; một procedure đăng nhập đã chạy với tài khoản thử không tồn tại. Xem kết quả và giới hạn chi tiết ở `../DATABASE_EXPORT.md`. Đây chưa phải kiểm chứng toàn bộ dữ liệu, nâng cấp database hay server game production; `mysql:5.5.62` khác bản gốc 5.5.20 và cần thử riêng với mỗi bản sao.

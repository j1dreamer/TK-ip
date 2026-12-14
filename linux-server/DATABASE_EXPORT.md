# Xuất database gốc trên Linux

`export_legacy_database.py` xuất bốn schema game cùng stored procedure, trigger và event từ một MySQL tương thích đã khởi động, qua Unix socket. Công cụ không tự khởi động MySQL, không chuyển đổi file InnoDB thô và không cài phần mềm. Bản gốc là MySQL 5.5.20; cần xác minh phiên bản MySQL và cách khởi động bản sao dữ liệu tương thích trước. Đừng chạy MySQL mới trực tiếp trên thư mục dữ liệu duy nhất.

Chuẩn bị một instance cô lập từ **bản sao** dữ liệu, dừng các tiến trình ghi, và tạo option file chỉ chủ sở hữu đọc được với mục `[client]` chứa `user` và `password`. Dùng `chmod 600` cho file này. Sau đó chạy trên Linux:

```sh
python3 export_legacy_database.py --socket /path/to/mysql.sock \
  --defaults-file /secure/path/mysql-client.cnf --output game-backup.sql
```

Nếu `mysqldump` không nằm trên PATH, thêm `--mysqldump /path/to/mysqldump`. File output không được tồn tại trước. Script xóa file chưa hoàn tất khi lệnh export thất bại; file thành công được tạo với quyền `600`. Dump có thể chứa tài khoản và hash mật khẩu, cần bảo vệ tương tự dữ liệu gốc.

Việc export thành công chưa chứng minh tương thích với MySQL/MariaDB mới. Cần kiểm tra nội dung, khôi phục vào database thử cô lập, đối chiếu schema, procedure, số lượng bản ghi và hành vi game. Dữ liệu MyISAM không có snapshot giao dịch nhất quán giữa các bảng; giữ tất cả tiến trình ghi dừng trong suốt lần export.

## Findings from the available Windows copy

The inspected copy is `recovery-test/mysql/data`, from the bundled MySQL 5.5.20 distribution. It contains the four game schemas and the MySQL system schemas. Its shared InnoDB files are `ibdata1` (18 MiB), `ib_logfile0` (5 MiB), and `ib_logfile1` (5 MiB). Across the four game schemas there are 118 `.frm` table definitions, while 32 tables have `.MYD`/`.MYI` MyISAM data/index files. No per-table `.ibd` files were found. This layout means the InnoDB data depends on the shared tablespace; copying schema folders alone is not a complete recovery method.

The Windows-copy check report records `CHECK TABLE` status OK for all 118 tables. This is evidence from the Windows test copy only. Booting this datadir on Linux, exporting from it on Linux, and restoring the resulting dump have **not** been tested. Keep the inspected copy unchanged; make a separate clone before attempting startup, and do not point a newer MySQL/MariaDB instance at the only copy. Prefer a compatible isolated MySQL 5.5.20 Linux instance for the first attempt, with application writers stopped and networking disabled, then export through the socket using the helper above. Restore into a separate test database and compare schema and row counts before considering migration complete.

### Đối chiếu tên bảng khi chuyển Windows sang Ubuntu

VPS được cung cấp là Ubuntu 22.04.5 x86_64. `TTYXServer/mysql/my.ini` không khai báo `lower_case_table_names`; cần xác minh giá trị đã dùng trên bản MySQL Windows và đối chiếu tên file thực tế trước khi chọn cấu hình cho bản sao Linux. Tài liệu MySQL 5.5 khuyến nghị `lower_case_table_names=1` khi chuyển InnoDB giữa Windows và Linux; không tự đổi tên file hay khởi động MySQL mới trực tiếp trên nguồn. Tham khảo [MySQL 5.5 Reference Manual, Moving or Copying InnoDB Tables](https://downloads.mysql.com/docs/refman-5.5-en.pdf#page=1745). Việc đặt tùy chọn này và khả năng chạy MySQL 5.5 trên Ubuntu 22.04 chưa được kiểm thử với bộ dữ liệu hiện có.
## Chuẩn bị bản sao datadir trên Linux

`prepare_mysql_datadir.py` tạo một bản sao mới, riêng tư của datadir đã dừng. Công cụ yêu cầu Linux/POSIX có `O_NOFOLLOW`, từ chối đích đã tồn tại, symlink và special file. File thường được tạo mode `600`, thư mục `700`; bản sao thuộc user chạy script. Hãy chạy bằng user dịch vụ MySQL dự kiến hoặc chủ động đổi ownership trước khi khởi động.

Dừng sạch `mysqld` và mọi writer trước; giữ nguyên bản gốc và chọn ổ đĩa đủ dung lượng:

```sh
python3 prepare_mysql_datadir.py /path/to/original-datadir /path/to/recovery-copy
```

Nếu copy lỗi hoặc bị ngắt, đích có thể chứa dữ liệu dở dang. Kiểm tra và tự xóa riêng thư mục đích mới đó trước khi thử lại. Xác nhận các file InnoDB dùng chung và thư mục schema đều hiện diện. Chỉ khởi động trên bản sao trong môi trường Linux cô lập, tắt mạng. Script này và việc khởi động datadir trên server Linux chưa được kiểm thử; kết quả kiểm tra bản Windows không chứng minh tính tương thích Linux. Ưu tiên MySQL tương thích với datadir gốc 5.5.20, rồi export qua socket bằng `export_legacy_database.py`.

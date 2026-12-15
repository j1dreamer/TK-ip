# IPA direct-account handoff

The IPA performs two separate login steps. `/loginproxy/auth.php` accepts a
JSON `{status,msg}` response for the username/password screen. After that,
the selected server's `ucloginproxy` URL receives `userId`, `sid`,
`centerType`, and `version`, and its response is parsed as
`error=0;<account>;<password>;<extra-info>`. A successful first step does not
complete the second.

The legacy `login_query_a4399.php` validates `sid` with the external 4399
service. That does not match direct username/password accounts. The Linux
identity service instead validates `userId` and `sid` against the legacy MySQL
login procedure and emits the response shape expected by the IPA. Registration
uses `P_CREATE_ACCOUNT`, serializes concurrent requests through a MySQL named
lock, and confirms the stored password digest before returning success.

## Private service

Install this repository under `/opt/loltk/linux-server` and install PyMySQL
for the system Python (`apt-get install python3-pymysql` on Ubuntu). Create
`/etc/loltk/identity.env` with mode `0600`:

```ini
TK_MYSQL_CONTAINER=tk-mysql55-case-check
TK_MYSQL_OPTIONS=/etc/loltk/mysql-client.cnf
TK_MYSQL_SOCKET_IN_CONTAINER=/tmp/mysql.sock
TK_CENTER_TYPE=a4399
```

`mysql-client.cnf` must be owned by root with mode `0600`. The launcher derives
the current container PID and uses its Unix socket. The service binds only to
`127.0.0.1:8444`; do not publish that port from Docker or open it in a firewall.
The `a4399` value is based on the IPA's platform implementation and the legacy
server configuration; verify it against a live client request before changing
the allow-list.

Install and start the unit:

```sh
install -m 0644 deploy/identity-handoff.service /etc/systemd/system/identity-handoff.service
systemctl daemon-reload
systemctl enable --now identity-handoff.service
systemctl status identity-handoff.service --no-pager
```

In the HTTPS `loltk.teck.io.vn` Caddy site, route auth and handoff endpoints
before the existing catch-all client routes:

```caddyfile
@ipaIdentityHandoff path /auth.php /login_query.php /loginproxy/auth.php /loginproxy/login_query.php
handle @ipaIdentityHandoff {
    reverse_proxy 127.0.0.1:8444
}
```

The repository helper `sh deploy/enable-identity-handoff-caddy.sh` inserts the
public HTTPS auth route before the existing catch-all, backs up the current
site file, validates Caddy, and reloads it. The IPA v14 handoff downloader
appears to accept only `http://`. Public HTTP is not the secure default because
`sid` may contain the password. The operator has explicitly chosen this
temporary route to prioritize the game connection; see
[`PUBLIC_HTTP_HANDOFF.md`](PUBLIC_HTTP_HANDOFF.md). The WireGuard alternative
remains available. Registration continues to use the public HTTPS auth route
and the same MySQL database.
This route does not implement the native game gateway on port `8902`, player
bootstrap, battle, lobby, or PvE services.
This is a compatibility-test service without production rate limiting or
account recovery. Do not treat it as the finished public identity service. The
MySQL source must be the intended account database; the isolated recovery copy
is for compatibility checks only.

Request logging must stay disabled for these endpoints because the IPA sends
the password in the `sid` query parameter. Do not enable Caddy access logs,
tracing, or shell tracing for the identity handoff.

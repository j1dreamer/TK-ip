# Linux identity service

`linux-server/identity/service.py` now serves the two statically observed IPA
login paths over HTTPS:

- `GET /loginproxy/auth.php?action=login&user=...&pass=...` returns JSON with
  `status` and `msg`. `/a` is a short fallback alias for the fixed-size URL in
  the IPA executable.
- `GET /loginproxy/login_query.php?sid=...&userId=...&centerType=...&version=...`
  returns the legacy `error=...;...` body consumed by the game-login callback.
  This route is disabled unless explicit center types are configured.

Both routes use the same identity store. The MySQL adapter checks MD5 of the
raw UTF-8 password against the restored legacy login procedure. The operator
verified this rule with a synthetic account on the isolated database. The
IPA's live request behavior and password transformation still need on-device
verification. Registration against legacy MySQL remains disabled; create only
disposable accounts through the isolated recovery procedure during testing.

## Local synthetic run

From `linux-server` on Linux, with a mode-600 MySQL client options file and a
trusted TLS certificate:

```sh
python3 -m pip install -r identity/requirements.txt
python3 -m identity.service --backend legacy-mysql-test \
  --mysql-options /secure/path/mysql-client.cnf \
  --enable-game-proxy --allow-center-type a4399 \
  --cert /etc/ssl/certs/ipa-identity.pem \
  --key /etc/ssl/private/ipa-identity.key \
  --host 127.0.0.1 --port 8443
```

`a4399` is the current static-analysis candidate for IPA `centerType`, not a
captured device value. Keep the service on loopback behind a TLS reverse proxy.
Use a certificate trusted by iOS for the hostname in the server-list origin;
do not use a self-signed certificate on the phone. Disable reverse-proxy access
logs and tracing for these routes because credentials are in the query string.
The MySQL account needs only the required `SELECT` and `EXECUTE` grants. Keep
MySQL private and use its Unix socket or authenticated TLS.

The server-list XML must use the same HTTPS origin and set `ucloginproxy` under
`/loginproxy/`; IPA derives `/loginproxy/auth.php` from that value. The patched
fallback URL can be a short trusted hostname URL ending in `/a`, which fits the
IPA's in-place CFString limit. Retargeting does not sign the IPA.

## Boundary

This implements identity and the login-proxy handoff only. It does not provide
the native Linux game gateway, player-bootstrap messages, battle service, or
durable PvE save. The endpoint work has not yet been exercised through the
actual IPA. The recovered MySQL instance on the VPS is an isolated test copy,
not a production database. Do not point a public IPA at this service until the
gateway is complete and the full login flow has been captured and verified.

The service emits a sanitized `identity_access` line with the route, auth
action, and result code. It never logs query strings, usernames, passwords, or
SIDs. The HTTP server's default request logger remains disabled. It sends
`no-store` headers and binds to loopback by default; it has no rate limiting or
password recovery and is not a production-ready account service.

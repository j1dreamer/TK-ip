# Experimental Linux identity service

`linux-server/identity/service.py` is a local-only HTTPS experiment for the IPA
v14 request shape documented in `README.md`: `GET /loginproxy/auth.php?action=...&user=...&pass=...`
and a JSON response with `status` and `msg`. The `sqlite-test` backend has its
own SQLite identity database and PBKDF2-HMAC-SHA256 passwords. The
`legacy-mysql-test` backend checks a legacy account through
`P_LOGINSERVER_CHECKACCOUNT2`; registration is deliberately disabled for that
backend.

The MySQL backend uses MD5 of the raw UTF-8 request password as an explicit
compatibility hypothesis. The IPA's missing `auth.php` password transformation
is not known, so success through that backend does not establish IPA
interoperability. It only shows that this bridge's chosen transformation
matches the restored database procedure for the test account. A returned row
is accepted only when the observed procedure result shape is exact, expiry and
lock fields are null, phone lock is off, and the account has no device ID. This
is a conservative synthetic-account gate; it is not a complete interpretation
of legacy account policy. Status zero is the only response value established
as the IPA success branch. Nonzero statuses and message text are unverified.

## Run

On Linux, from `linux-server`, for a local synthetic-account check only:

```sh
python3 -m identity.service --database /var/lib/ipa-identity/users.sqlite3 \
  --cert /etc/ssl/certs/ipa-identity.pem --key /etc/ssl/private/ipa-identity.key \
  --host 127.0.0.1 --port 8443
```

The opt-in MySQL backend requires PyMySQL and a mode-600 MySQL client option
file. Use only the isolated restored database and synthetic rows:

```sh
python3 -m pip install -r identity/requirements.txt
python3 -m identity.service --backend legacy-mysql-test \
  --mysql-options /secure/path/mysql-client.cnf \
  --cert /etc/ssl/certs/ipa-identity.pem --key /etc/ssl/private/ipa-identity.key
```

The configured DB user needs `SELECT` on `hp_account_head.t_mall_account` and
`EXECUTE` on `hp_game_head.P_LOGINSERVER_CHECKACCOUNT2`. The bridge never calls
`P_CREATE_ACCOUNT`; the procedure's duplicate/race result is not reliable
enough for safe registration. For a fuller check, invoke the login procedure
with a disposable synthetic account and remove that account after the test.
Use a local Unix socket or configure authenticated TLS for the database
connection in the client option file.

Use a certificate trusted by the iOS client for the hostname in its auth URL.
Restrict the private key and database to the service account. TLS 1.2 or newer
is required. Put the service behind a proxy only if the proxy also uses TLS to
the service; disable access logs and tracing that record request targets,
because this legacy client protocol puts the password in the URL query.
The service itself suppresses HTTP request logging and sends `no-store`
headers. Do not expose it over plain HTTP.

The service defaults to loopback. Do not change its bind address or point a
real client at it. Neither backend is validated end-to-end against the IPA:
the SQLite backend has a separate account namespace, and the MySQL backend's
password rule and failure contract are unverified. Do not deploy this as the
IPA auth service.

There is no password reset, account deletion, rate limiting, or game-account
provisioning. These backends are for controlled synthetic-account validation,
not production readiness or a claim of legacy account interoperability.

## Safe synthetic check

On 2026-12-14, the operator ran `identity.probe_https_mysql` on the Ubuntu VPS
against the isolated restored MySQL 5.5 container. The loopback HTTPS probe
returned status 0 for a correct synthetic password and status 1 for an
incorrect password, then deleted its synthetic account. This demonstrates
the experimental HTTP handler and MySQL adapter work together for that test;
it does not validate IPA runtime behavior, game login or production security.

The operator also tested commit `9705483` against the isolated restored MySQL
using a synthetic account. `identity.proxy_bridge.handle_query` returned a
parseable success response for the correct password, rejected the incorrect
password, and the synthetic account was deleted. This is an in-process proxy
handoff check; the proxy is not an HTTP service and no real IPA or gateway
was connected in this test.

Point the service at a fresh temporary SQLite file with a local trusted test
certificate. Send a registration request with a synthetic username/password,
then a login request with the same pair, then an incorrect password and a
duplicate registration. Expected service outcomes are status 0, 0, nonzero,
nonzero respectively. Never use real account credentials during validation.

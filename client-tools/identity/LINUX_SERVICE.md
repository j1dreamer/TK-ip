# Experimental Linux identity service

`linux-server/identity/service.py` is a local-only HTTPS experiment for the IPA
v14 request shape documented in `README.md`: `GET /loginproxy/auth.php?action=...&user=...&pass=...`
and a JSON response with `status` and `msg`. It is a separate identity
database, stored in SQLite, and uses PBKDF2-HMAC-SHA256 with a random 16-byte
salt and 310,000 iterations. Registration creates an account in this service;
login checks that account and its password.

This gives a synthetic request a real authentication decision for users
registered with this service. It does not authenticate accounts restored from the game's
MySQL database, provision game rows, or establish that the game accepts the
new account. The extracted legacy procedure compares a supplied MD5-like
password value, but the IPA's missing `auth.php` password transformation and
full client failure semantics remain unverified. In particular, only status
zero is established as the IPA success branch; nonzero values are this
service's defined failures and need client validation before claiming exact
compatibility.

## Run

On Linux, from `linux-server`, for a local synthetic-account check only:

```sh
python3 -m identity.service --database /var/lib/ipa-identity/users.sqlite3 \
  --cert /etc/ssl/certs/ipa-identity.pem --key /etc/ssl/private/ipa-identity.key \
  --host 127.0.0.1 --port 8443
```

Use a certificate trusted by the iOS client for the hostname in its auth URL.
Restrict the private key and database to the service account. TLS 1.2 or newer
is required. Put the service behind a proxy only if the proxy also uses TLS to
the service; disable access logs and tracing that record request targets,
because this legacy client protocol puts the password in the URL query.
The service itself suppresses HTTP request logging and sends `no-store`
headers. Do not expose it over plain HTTP.

The service defaults to loopback. Do not change its bind address or point a
real client at it: it is not backed by game accounts, so it rejects existing
users and accepts only accounts in its private SQLite file. Do not deploy this
as the IPA auth service.

There is no password reset, account deletion, rate limiting, or integration
with game-account provisioning yet. The service is suitable for controlled
synthetic-account validation, not a claim of production readiness or legacy
account interoperability.

## Safe synthetic check

Point the service at a fresh temporary SQLite file with a local trusted test
certificate. Send a registration request with a synthetic username/password,
then a login request with the same pair, then an incorrect password and a
duplicate registration. Expected service outcomes are status 0, 0, nonzero,
nonzero respectively. Never use real account credentials during validation.

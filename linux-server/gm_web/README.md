# Web GM

This is a small, private GM console served at `https://loltk.teck.io.vn/gm`.
It is separate from the archived PHP GM pages, which use obsolete PHP APIs and
unsafe SQL construction.

## First version

- Sign in with the GM login created by the installer.
- Search `hp_game_head.t_player` by player ID, account, or character name.
- View the selected profile and update level, experience, gold, food, friend
  points, shop points, VIP, stamina, lock time, and chat restriction time.
- Write an audit record for each successful update to the systemd journal.

The web app binds only to `127.0.0.1:8091`; Caddy serves it over HTTPS under
`/gm`. It has no public MySQL port. The app uses a dedicated database account
with column-level `SELECT` and `UPDATE` grants on `t_player`. Passwords are
stored as PBKDF2-SHA256 hashes, sessions use HttpOnly/Secure/SameSite cookies,
and writes require a CSRF token plus the configured same-origin header.

## Install on the VPS

Run `linux-server/deploy/install-gm-web.sh` as root on the existing Ubuntu VPS.
The installer checks the live MySQL socket and player schema, asks for a new
GM username and password without echoing the password, creates a restricted
database user, installs the systemd service, inserts a Caddy route, validates
the Caddy configuration, and checks the HTTPS path.

After it prints `GM_WEB_DEPLOYED`, open `https://loltk.teck.io.vn/gm` and sign
in with the credentials entered during installation. Service and audit logs:

```sh
journalctl -u tk-gm-web.service -f -o cat
```

The initial version edits only the listed scalar fields. It does not expose
SQL, password resets, mail attachments, GM command queues, or archived PHP
pages.

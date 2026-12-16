# Web GM

This is a small, private GM console served at `https://loltk.teck.io.vn/gm`.
It is separate from the archived PHP GM pages, which use obsolete PHP APIs and
unsafe SQL construction.

## Features

- Sign in with the GM login created by the installer.
- Browse every registered account from `hp_account_head.t_mall_account` with
  pagination, including accounts that do not have a character yet.
- Search by player ID, account, or character name.
- View the selected profile and update level, experience, gold, food, friend
  points, shop points, VIP, stamina, lock time, and chat restriction time.
- Write an audit record for each successful update to the systemd journal.
- Create limited-use item codes with optional expiry. The code is stored as a
  SHA-256 digest and the full code is shown once.
- Browse the translated item catalog and the full registered-account list.

The web app binds only to `127.0.0.1:8091`; Caddy serves it over HTTPS under
`/gm`. It has no public MySQL port. The app uses a dedicated database account
with limited column and table grants. Passwords are
stored as PBKDF2-SHA256 hashes, sessions use HttpOnly/Secure/SameSite cookies,
and writes require a CSRF token plus the configured same-origin header.

## Install on the VPS

Download and extract the current repo branch on the VPS, then run the installer
as root. This command uses a fresh temporary directory so it does not mix with
an older checkout:

```sh
set -e
WORK="$(mktemp -d /root/tk-gm-deploy.XXXXXX)"
curl -fL "https://github.com/j1dreamer/TK-ip/archive/refs/heads/linux-client-work-20261214.tar.gz" \
  -o "$WORK/repo.tar.gz"
tar -xzf "$WORK/repo.tar.gz" --strip-components=1 -C "$WORK"
bash "$WORK/linux-server/deploy/install-gm-web.sh"
```

The installer checks the live MySQL socket and player schema, asks for a new
GM username and password without echoing the password, creates a restricted
database user, installs the systemd service, inserts a Caddy route, validates
the Caddy configuration, and checks the HTTPS path.

After it prints `GM_WEB_DEPLOYED`, open `https://loltk.teck.io.vn/gm` and sign
in with the credentials entered during installation. Service and audit logs:

```sh
journalctl -u tk-gm-web.service -f -o cat
```

Player edits update the listed scalar fields directly in the game database.
Try changes on an offline test character first; a running game process may
hold player state in memory. Item codes use the complete client item ID list
and Vietnamese names. The server endpoint can attach the selected item to
in-game mail through `P_CREATE_MAIL_WEB2`, at
`/loginproxy/gift.php?user=<PLAYER_ID>&code=<CODE>`. The client 2.4.52 has not
yet been confirmed to expose a code-entry screen that calls this endpoint, so
code creation works in GM while in-game redemption integration remains open.

## Update an installed portal

After extracting the current archive on the VPS, run:

```sh
cd /root/tk-work-latest/linux-server
sh deploy/update-gm-web.sh
```

This updates the app, creates the code tables and grants, and adds the game
redemption routes without changing the GM login.

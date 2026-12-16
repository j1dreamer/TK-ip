#!/bin/sh
set -eu
umask 077

BASE=/opt/loltk
SERVER_ROOT="$BASE/linux-server"
APP_SOURCE=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
APP_DEST="$SERVER_ROOT/gm_web"
OPTIONS_FILE=/etc/loltk/gm-web.cnf
ENV_FILE=/etc/loltk/gm-web.env
SERVICE_FILE=/etc/systemd/system/tk-gm-web.service
CADDY_ROUTE_FILE=/etc/caddy/loltk.caddy
MYSQL_USER=tk_gm_web

if [ "$(id -u)" -ne 0 ]; then
    echo 'Run this installer as root.' >&2
    exit 1
fi
if [ ! -d "$BASE/backend" ] || [ ! -f "$CADDY_ROUTE_FILE" ]; then
    echo 'Expected the existing /opt/loltk backend and /etc/caddy/loltk.caddy.' >&2
    exit 1
fi
if ! id www-data >/dev/null 2>&1; then
    echo 'The www-data service account is missing.' >&2
    exit 1
fi

if command -v mariadb >/dev/null 2>&1; then
    DBCLI=$(command -v mariadb)
elif command -v mysql >/dev/null 2>&1; then
    DBCLI=$(command -v mysql)
else
    echo 'Install MariaDB/MySQL client before running this installer.' >&2
    exit 1
fi
if ! command -v openssl >/dev/null 2>&1 || ! command -v curl >/dev/null 2>&1; then
    echo 'OpenSSL and curl are required.' >&2
    exit 1
fi
if ! python3 -c 'import pymysql' >/dev/null 2>&1; then
    apt-get update
    apt-get install -y python3-pymysql
fi

db_query() {
    "$DBCLI" --protocol=socket --user=root --batch --skip-column-names "$@"
}

mysql_socket=$(db_query -e 'SELECT @@socket')
case "$mysql_socket" in
    /*) ;;
    *) echo 'MariaDB returned an invalid Unix socket path.' >&2; exit 1 ;;
esac
if [ ! -S "$mysql_socket" ]; then
    echo "MariaDB socket is unavailable: $mysql_socket" >&2
    exit 1
fi

player_table=$(db_query -e "SELECT COUNT(*) FROM information_schema.tables WHERE TABLE_SCHEMA='hp_game_head' AND TABLE_NAME='t_player' AND TABLE_TYPE='BASE TABLE'")
if [ "$player_table" != 1 ]; then
    echo 'hp_game_head.t_player was not found; no GM account was created.' >&2
    exit 1
fi
required_columns=$(db_query -e "SELECT COUNT(*) FROM information_schema.columns WHERE TABLE_SCHEMA='hp_game_head' AND TABLE_NAME='t_player' AND COLUMN_NAME IN ('PLAYER_ID','ACCOUNT','PLAYER_NAME','LV','EXP','GOLD','FOOD','FRIENDPOINT','MALLPOINT','VIP','CLIENT_BUILD','STA','PVPRANK','CREATE_TIME','LAST_LOGIN','LAST_LOGOUT','LOCK_TIME','NO_SPEAKING_TIME')")
if [ "$required_columns" != 18 ]; then
    echo 'The player table does not match the GM field map; no GM account was created.' >&2
    exit 1
fi

printf 'GM login name (3-50 chars, letters/numbers/._@-): '
IFS= read -r admin_user
case "$admin_user" in
    ''|*[!A-Za-z0-9_.@-]*) echo 'Invalid GM login name.' >&2; exit 1 ;;
esac
if [ "${#admin_user}" -lt 3 ] || [ "${#admin_user}" -gt 50 ]; then
    echo 'GM login name must be 3 to 50 characters.' >&2
    exit 1
fi
password_hash=$(python3 - <<'PY'
import getpass
import hashlib
import os
import secrets
import sys

password = getpass.getpass("GM password (minimum 14 characters): ")
confirm = getpass.getpass("Confirm GM password: ")
if password != confirm:
    sys.exit("Passwords do not match.")
if len(password) < 14:
    sys.exit("GM password must be at least 14 characters.")
salt = secrets.token_bytes(16)
iterations = 310_000
digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt,
                             iterations, dklen=32)
print("pbkdf2_sha256$%d$%s$%s" %
      (iterations, salt.hex(), digest.hex()))
PY
)

db_password=$(openssl rand -hex 32)
{
    printf "CREATE USER IF NOT EXISTS '%s'@'localhost' IDENTIFIED BY '%s';\n" "$MYSQL_USER" "$db_password"
    printf "ALTER USER '%s'@'localhost' IDENTIFIED BY '%s';\n" "$MYSQL_USER" "$db_password"
    printf "REVOKE ALL PRIVILEGES, GRANT OPTION FROM '%s'@'localhost';\n" "$MYSQL_USER"
    printf "GRANT SELECT (PLAYER_ID, ACCOUNT, PLAYER_NAME, LV, EXP, GOLD, FOOD, FRIENDPOINT, MALLPOINT, VIP, CLIENT_BUILD, STA, PVPRANK, CREATE_TIME, LAST_LOGIN, LAST_LOGOUT, LOCK_TIME, NO_SPEAKING_TIME) ON hp_game_head.t_player TO '%s'@'localhost';\n" "$MYSQL_USER"
    printf "GRANT UPDATE (LV, EXP, GOLD, FOOD, FRIENDPOINT, MALLPOINT, VIP, STA, LOCK_TIME, NO_SPEAKING_TIME) ON hp_game_head.t_player TO '%s'@'localhost';\n" "$MYSQL_USER"
} | "$DBCLI" --protocol=socket --user=root

install -d -m 0750 -o root -g www-data /etc/loltk
install -d -m 0755 -o root -g root "$SERVER_ROOT"
install -d -m 0755 -o root -g root "$APP_DEST"
cp -a "$APP_SOURCE/gm_web/." "$APP_DEST/"
find "$APP_DEST" -type d -exec chmod 0755 {} +
find "$APP_DEST" -type f -exec chmod 0644 {} +

stamp=$(date -u +%Y%m%dT%H%M%SZ)
for target in "$OPTIONS_FILE" "$ENV_FILE" "$SERVICE_FILE"; do
    if [ -e "$target" ]; then
        cp -a "$target" "$target.bak-$stamp"
    fi
done
options_tmp=$(mktemp /etc/loltk/gm-web.cnf.XXXXXX)
{
    printf '[client]\n'
    printf 'user=%s\n' "$MYSQL_USER"
    printf 'password=%s\n' "$db_password"
} > "$options_tmp"
chown root:www-data "$options_tmp"
chmod 0640 "$options_tmp"
mv -f "$options_tmp" "$OPTIONS_FILE"
unset db_password

env_tmp=$(mktemp /etc/loltk/gm-web.env.XXXXXX)
{
    printf 'GM_ADMIN_USER=%s\n' "$admin_user"
    printf 'GM_ADMIN_PASSWORD_HASH=%s\n' "$password_hash"
    printf 'GM_MYSQL_SOCKET=%s\n' "$mysql_socket"
} > "$env_tmp"
chown root:www-data "$env_tmp"
chmod 0640 "$env_tmp"
mv -f "$env_tmp" "$ENV_FILE"
unset password_hash

"$DBCLI" --defaults-extra-file="$OPTIONS_FILE" --protocol=socket --socket="$mysql_socket" \
    --batch --skip-column-names -e \
    'SELECT PLAYER_ID, ACCOUNT, PLAYER_NAME, LV, EXP, GOLD, FOOD, FRIENDPOINT, MALLPOINT, VIP, CLIENT_BUILD, STA, PVPRANK, CREATE_TIME, LAST_LOGIN, LAST_LOGOUT, LOCK_TIME, NO_SPEAKING_TIME FROM hp_game_head.t_player LIMIT 0' >/dev/null

install -m 0644 -o root -g root "$APP_SOURCE/deploy/tk-gm-web.service" "$SERVICE_FILE"
systemctl daemon-reload
systemctl enable --now tk-gm-web.service
if ! systemctl is-active --quiet tk-gm-web.service; then
    systemctl status tk-gm-web.service --no-pager >&2 || true
    echo 'GM service failed to start; the web route was not changed.' >&2
    exit 1
fi

route_backup=$(python3 - "$CADDY_ROUTE_FILE" <<'PY'
from pathlib import Path
import shutil
import sys
import time

path = Path(sys.argv[1])
text = path.read_text(encoding="utf-8")
route = '''\n\t@tkGmPortal path /gm /gm/*\n\thandle @tkGmPortal {\n\t\treverse_proxy 127.0.0.1:8091\n\t}\n'''
if "@tkGmPortal path /gm /gm/*" in text:
    if "reverse_proxy 127.0.0.1:8091" not in text:
        raise SystemExit("Existing GM Caddy matcher has no expected upstream; stopped.")
    print("ALREADY_CONFIGURED")
    raise SystemExit(0)
marker = "loltk.teck.io.vn {"
if text.count(marker) != 1:
    raise SystemExit("Could not uniquely locate the loltk.teck.io.vn Caddy site; stopped.")
backup = path.with_name(path.name + ".bak-gm-" + time.strftime("%Y%m%d-%H%M%S", time.gmtime()))
shutil.copy2(path, backup)
updated = text.replace(marker, marker + route, 1)
temporary = path.with_name(path.name + ".tmp-gm")
temporary.write_text(updated, encoding="utf-8")
shutil.copystat(path, temporary)
temporary.replace(path)
print(backup)
PY
)

if ! caddy validate --config /etc/caddy/Caddyfile; then
    case "$route_backup" in
        /etc/caddy/loltk.caddy.bak-gm-*) cp -a "$route_backup" "$CADDY_ROUTE_FILE" ;;
    esac
    echo 'Caddy validation failed; restored its pre-GM route file.' >&2
    exit 1
fi
systemctl reload caddy
curl -fsS --max-time 5 http://127.0.0.1:8091/gm -o /dev/null
curl --fail --silent --show-error --max-time 12 --resolve loltk.teck.io.vn:443:127.0.0.1 \
    -o /dev/null -w 'GM_PUBLIC_HTTP=%{http_code}\n' https://loltk.teck.io.vn/gm

echo 'GM_WEB_DEPLOYED'
echo 'Open https://loltk.teck.io.vn/gm and sign in with the GM credentials entered above.'
echo 'Audit entries are written to: journalctl -u tk-gm-web.service'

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
account_column=$(db_query -e "SELECT COUNT(*) FROM information_schema.columns WHERE TABLE_SCHEMA='hp_account_head' AND TABLE_NAME='t_mall_account' AND COLUMN_NAME='ACCOUNT'")
if [ "$account_column" != 1 ]; then
    echo 'hp_account_head.t_mall_account.ACCOUNT was not found; full account browsing cannot be enabled.' >&2
    exit 1
fi
required_columns=$(db_query -e "SELECT COUNT(*) FROM information_schema.columns WHERE TABLE_SCHEMA='hp_game_head' AND TABLE_NAME='t_player' AND COLUMN_NAME IN ('PLAYER_ID','ACCOUNT','PLAYER_NAME','LV','EXP','GOLD','FOOD','FRIENDPOINT','MALLPOINT','VIP','CLIENT_BUILD','STA','PVPRANK','CREATE_TIME','LAST_LOGIN','LAST_LOGOUT','LOCK_TIME','NO_SPEAKING_TIME')")
if [ "$required_columns" != 18 ]; then
    echo 'The player table does not match the GM field map; no GM account was created.' >&2
    exit 1
fi
skillpoint_column=$(db_query -e "SELECT COUNT(*) FROM information_schema.columns WHERE TABLE_SCHEMA='hp_game_head' AND TABLE_NAME='t_player' AND COLUMN_NAME='SKILLPOINT' AND DATA_TYPE='smallint'")
if [ "$skillpoint_column" != 1 ]; then
    echo 'hp_game_head.t_player.SKILLPOINT is missing or is not SMALLINT; GM reward setup stopped.' >&2
    exit 1
fi
mail_columns=$(db_query -e "SELECT COUNT(*) FROM information_schema.columns WHERE TABLE_SCHEMA='hp_game_head' AND TABLE_NAME='T_MAIL_WEB' AND COLUMN_NAME IN ('MailID','RecverID','SenderName','Title','SendTime','Content','Attach0','AttachNum0','Attach1','AttachNum1','Attach2','AttachNum2','Attach3','AttachNum3','Attach4','AttachNum4','Attach5','AttachNum5','Attach6','AttachNum6','Attach7','AttachNum7','Attach8','AttachNum8','Attach9','AttachNum9','Attach10','AttachNum10','Attach11','AttachNum11')")
game_mail_columns=$(db_query -e "SELECT COUNT(*) FROM information_schema.columns WHERE TABLE_SCHEMA='hp_game_head' AND TABLE_NAME='T_MAIL' AND COLUMN_NAME IN ('MailID','RecverID','SenderName','Title','SendTime','Content','Attach0','AttachNum0','Attach1','AttachNum1','Attach2','AttachNum2','Attach3','AttachNum3','Attach4','AttachNum4','Attach5','AttachNum5','Attach6','AttachNum6','Attach7','AttachNum7','Attach8','AttachNum8','Attach9','AttachNum9','Attach10','AttachNum10','Attach11','AttachNum11')")
gift_procedure=$(db_query -e "SELECT COUNT(*) FROM information_schema.routines WHERE ROUTINE_SCHEMA='hp_game_head' AND ROUTINE_NAME='P_CREATE_MAIL_WEB2' AND ROUTINE_TYPE='PROCEDURE'")
pet_columns=$(db_query -e "SELECT COUNT(*) FROM information_schema.columns WHERE TABLE_SCHEMA='hp_game_head' AND TABLE_NAME='t_player_pet' AND COLUMN_NAME IN ('PLAYER_ID','SLOT','LV','EXP','EVOLVE','STAR','EQUIP','SKILL0','SKILL1','SKILL2','SKILL3','ENCHANT0','ENCHANT1','ENCHANT2','ENCHANT3','ENCHANT4','ENCHANT5','CURSKIN','SKIN0','SKIN1','SKIN2','SKIN3')")
pet_update_procedure=$(db_query -e "SELECT COUNT(*) FROM information_schema.routines WHERE ROUTINE_SCHEMA='hp_game_head' AND ROUTINE_NAME='P_UPDATE_PET2' AND ROUTINE_TYPE='PROCEDURE'")
if [ "$mail_columns" != 30 ] || [ "$game_mail_columns" != 30 ] || [ "$gift_procedure" != 1 ] || [ "$pet_columns" != 22 ] || [ "$pet_update_procedure" != 1 ]; then
    echo 'The game mail schema, pet columns, or P_UPDATE_PET2 procedure is missing; GM setup stopped.' >&2
    exit 1
fi

db_query -e "CREATE TABLE IF NOT EXISTS hp_gm_head.tk_gift_code (
    code_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    code_hash BINARY(32) NOT NULL,
    code_hint CHAR(6) NOT NULL,
    item_id SMALLINT UNSIGNED NOT NULL,
    quantity SMALLINT UNSIGNED NOT NULL,
    max_claims INT UNSIGNED NOT NULL,
    claim_count INT UNSIGNED NOT NULL DEFAULT 0,
    expires_at DATETIME NULL,
    created_by VARCHAR(50) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code_id),
    UNIQUE KEY uq_tk_gift_code_hash (code_hash),
    KEY ix_tk_gift_code_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS hp_gm_head.tk_gift_claim (
    code_id BIGINT UNSIGNED NOT NULL,
    player_id INT NOT NULL,
    status ENUM('processing','delivered') NOT NULL,
    stats_applied TINYINT(1) NOT NULL DEFAULT 0,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    delivered_at DATETIME NULL,
    mail_id BIGINT NULL,
    PRIMARY KEY (code_id,player_id),
    KEY ix_tk_gift_claim_player (player_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS hp_gm_head.tk_hero_grant (
    player_id INT NOT NULL,
    hero_id SMALLINT UNSIGNED NOT NULL,
    batch_token CHAR(32) NOT NULL,
    status ENUM('processing','delivered','claimed') NOT NULL,
    mail_id BIGINT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (player_id,hero_id),
    KEY ix_tk_hero_grant_batch (player_id,batch_token)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;"

has_reward_bundle=$(db_query -e "SELECT COUNT(*) FROM information_schema.columns WHERE TABLE_SCHEMA='hp_gm_head' AND TABLE_NAME='tk_gift_code' AND COLUMN_NAME='reward_bundle'")
if [ "$has_reward_bundle" = 0 ]; then
    db_query -e "ALTER TABLE hp_gm_head.tk_gift_code ADD COLUMN reward_bundle MEDIUMTEXT NULL AFTER quantity"
fi
has_stats_applied=$(db_query -e "SELECT COUNT(*) FROM information_schema.columns WHERE TABLE_SCHEMA='hp_gm_head' AND TABLE_NAME='tk_gift_claim' AND COLUMN_NAME='stats_applied'")
if [ "$has_stats_applied" = 0 ]; then
    db_query -e "ALTER TABLE hp_gm_head.tk_gift_claim ADD COLUMN stats_applied TINYINT(1) NOT NULL DEFAULT 0 AFTER status"
fi
has_mail_id=$(db_query -e "SELECT COUNT(*) FROM information_schema.columns WHERE TABLE_SCHEMA='hp_gm_head' AND TABLE_NAME='tk_gift_claim' AND COLUMN_NAME='mail_id'")
if [ "$has_mail_id" = 0 ]; then
    db_query -e "ALTER TABLE hp_gm_head.tk_gift_claim ADD COLUMN mail_id BIGINT NULL AFTER delivered_at"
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
    printf "GRANT UPDATE (LV, EXP, GOLD, FOOD, FRIENDPOINT, MALLPOINT, VIP, STA, LOCK_TIME, NO_SPEAKING_TIME, SKILLPOINT) ON hp_game_head.t_player TO '%s'@'localhost';\n" "$MYSQL_USER"
    printf "GRANT SELECT (ACCOUNT) ON hp_account_head.t_mall_account TO '%s'@'localhost';\n" "$MYSQL_USER"
    printf "GRANT SELECT (PLAYER_ID,SLOT,LV,EXP,EVOLVE,STAR,EQUIP,SKILL0,SKILL1,SKILL2,SKILL3,ENCHANT0,ENCHANT1,ENCHANT2,ENCHANT3,ENCHANT4,ENCHANT5,CURSKIN,SKIN0,SKIN1,SKIN2,SKIN3) ON hp_game_head.t_player_pet TO '%s'@'localhost';\n" "$MYSQL_USER"
    printf "GRANT SELECT, INSERT, UPDATE, DELETE ON hp_gm_head.tk_hero_grant TO '%s'@'localhost';\n" "$MYSQL_USER"
    printf "GRANT SELECT, INSERT, UPDATE ON hp_gm_head.tk_gift_code TO '%s'@'localhost';\n" "$MYSQL_USER"
    printf "GRANT SELECT, INSERT, UPDATE ON hp_gm_head.tk_gift_claim TO '%s'@'localhost';\n" "$MYSQL_USER"
    printf "GRANT SELECT (MailID, RecverID, SenderName, Title, SendTime, Content, Attach0, AttachNum0, Attach1, AttachNum1, Attach2, AttachNum2, Attach3, AttachNum3, Attach4, AttachNum4, Attach5, AttachNum5, Attach6, AttachNum6, Attach7, AttachNum7, Attach8, AttachNum8, Attach9, AttachNum9, Attach10, AttachNum10, Attach11, AttachNum11) ON hp_game_head.T_MAIL_WEB TO '%s'@'localhost';\n" "$MYSQL_USER"
    printf "GRANT SELECT (MailID, RecverID, SenderName, Title, SendTime, Content, Attach0, AttachNum0, Attach1, AttachNum1, Attach2, AttachNum2, Attach3, AttachNum3, Attach4, AttachNum4, Attach5, AttachNum5, Attach6, AttachNum6, Attach7, AttachNum7, Attach8, AttachNum8, Attach9, AttachNum9, Attach10, AttachNum10, Attach11, AttachNum11) ON hp_game_head.T_MAIL TO '%s'@'localhost';\n" "$MYSQL_USER"
    printf "GRANT EXECUTE ON PROCEDURE hp_game_head.P_CREATE_MAIL_WEB2 TO '%s'@'localhost';\n    printf "GRANT EXECUTE ON PROCEDURE hp_game_head.P_UPDATE_PET2 TO '%s'@'localhost';\n" "$MYSQL_USER"\n" "$MYSQL_USER"
} | "$DBCLI" --protocol=socket --user=root

install -d -m 0750 -o root -g www-data /etc/loltk
install -d -m 0755 -o root -g root "$SERVER_ROOT"
install -d -m 0755 -o root -g root "$APP_DEST"
cp -a "$APP_SOURCE/gm_web/." "$APP_DEST/"
find "$APP_DEST" -type d -exec chmod 0755 {} +
find "$APP_DEST" -type f -exec chmod 0644 {} +
python3 -c 'import xml.etree.ElementTree as e; e.parse("/opt/loltk/Server/servermanager/config/mob.xml")'
install -o root -g www-data -m 0640 /opt/loltk/Server/servermanager/config/mob.xml "$APP_DEST/mob-snapshot.xml"
sh "$APP_SOURCE/deploy/install-tk-gm-worldboss-control.sh"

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
def add_route(source, marker, route, route_marker):
    if source.count(marker) != 1:
        raise SystemExit(f"Could not uniquely locate Caddy site: {marker}")
    start = source.index(marker) + len(marker) - 1
    depth = 0
    end = None
    for index in range(start, len(source)):
        if source[index] == "{": depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                end = index
                break
    if end is None:
        raise SystemExit(f"Unclosed Caddy site: {marker}")
    if route_marker in source[start:end + 1]:
        return source
    return source[:start + 1] + route + source[start + 1:]

updated = add_route(
    text, "loltk.teck.io.vn {",
    '\n\thandle /loginproxy/gift.php {\n\t\treverse_proxy 127.0.0.1:8091\n\t}\n',
    "handle /loginproxy/gift.php")
updated = add_route(
    updated, "http://103.232.122.74 {",
    '\n\thandle /loginproxy/gift.php {\n\t\treverse_proxy 127.0.0.1:8091\n\t}\n',
    "handle /loginproxy/gift.php")
if updated == text:
    print("ALREADY_CONFIGURED")
    raise SystemExit(0)
backup = path.with_name(path.name + ".bak-gm-" + time.strftime("%Y%m%d-%H%M%S", time.gmtime()))
shutil.copy2(path, backup)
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
    -o /dev/null -w 'GM_DOMAIN_HTTPS=%{http_code}\n' https://loltk.teck.io.vn/gm

echo 'GM_WEB_DEPLOYED'
echo 'Open https://loltk.teck.io.vn/gm and sign in with the GM credentials entered above.'
echo 'Audit entries are written to: journalctl -u tk-gm-web.service'


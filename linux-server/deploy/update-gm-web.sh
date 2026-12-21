#!/bin/sh
set -eu
umask 077

BASE=/opt/loltk
APP_SOURCE=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
APP_DEST="$BASE/linux-server/gm_web"
CADDY_ROUTE_FILE=/etc/caddy/loltk.caddy
MYSQL_USER=tk_gm_web
SERVICE_FILE=/etc/systemd/system/tk-gm-web.service

if [ "$(id -u)" -ne 0 ]; then
    echo 'Run this updater as root.' >&2
    exit 1
fi
if [ ! -f /etc/systemd/system/tk-gm-web.service ] || [ ! -f /etc/loltk/gm-web.cnf ]; then
    echo 'The GM portal is not installed; run install-gm-web.sh first.' >&2
    exit 1
fi
if [ ! -f "$CADDY_ROUTE_FILE" ] || ! id www-data >/dev/null 2>&1; then
    echo 'Expected the existing Caddy route and www-data service account.' >&2
    exit 1
fi
if command -v mariadb >/dev/null 2>&1; then DBCLI=$(command -v mariadb)
elif command -v mysql >/dev/null 2>&1; then DBCLI=$(command -v mysql)
else echo 'Install the MariaDB/MySQL client first.' >&2; exit 1
fi

db_query() {
    "$DBCLI" --protocol=socket --user=root --batch --skip-column-names "$@"
}
mail_columns=$(db_query -e "SELECT COUNT(*) FROM information_schema.columns WHERE TABLE_SCHEMA='hp_game_head' AND TABLE_NAME='T_MAIL_WEB' AND COLUMN_NAME IN ('MailID','RecverID','SenderName','Title','SendTime','Content','Attach0','AttachNum0','Attach1','AttachNum1','Attach2','AttachNum2','Attach3','AttachNum3','Attach4','AttachNum4','Attach5','AttachNum5','Attach6','AttachNum6','Attach7','AttachNum7','Attach8','AttachNum8','Attach9','AttachNum9','Attach10','AttachNum10','Attach11','AttachNum11')")
game_mail_columns=$(db_query -e "SELECT COUNT(*) FROM information_schema.columns WHERE TABLE_SCHEMA='hp_game_head' AND TABLE_NAME='T_MAIL' AND COLUMN_NAME IN ('MailID','RecverID','SenderName','Title','SendTime','Content','Attach0','AttachNum0','Attach1','AttachNum1','Attach2','AttachNum2','Attach3','AttachNum3','Attach4','AttachNum4','Attach5','AttachNum5','Attach6','AttachNum6','Attach7','AttachNum7','Attach8','AttachNum8','Attach9','AttachNum9','Attach10','AttachNum10','Attach11','AttachNum11')")
gift_procedure=$(db_query -e "SELECT COUNT(*) FROM information_schema.routines WHERE ROUTINE_SCHEMA='hp_game_head' AND ROUTINE_NAME='P_CREATE_MAIL_WEB2' AND ROUTINE_TYPE='PROCEDURE'")
skillpoint_column=$(db_query -e "SELECT COUNT(*) FROM information_schema.columns WHERE TABLE_SCHEMA='hp_game_head' AND TABLE_NAME='t_player' AND COLUMN_NAME='SKILLPOINT' AND DATA_TYPE='smallint'")
pet_columns=$(db_query -e "SELECT COUNT(*) FROM information_schema.columns WHERE TABLE_SCHEMA='hp_game_head' AND TABLE_NAME='t_player_pet' AND COLUMN_NAME IN ('PLAYER_ID','SLOT','LV','EXP','EVOLVE','STAR','EQUIP','SKILL0','SKILL1','SKILL2','SKILL3','ENCHANT0','ENCHANT1','ENCHANT2','ENCHANT3','ENCHANT4','ENCHANT5','CURSKIN','SKIN0','SKIN1','SKIN2','SKIN3')")
pet_update_procedure=$(db_query -e "SELECT COUNT(*) FROM information_schema.routines WHERE ROUTINE_SCHEMA='hp_game_head' AND ROUTINE_NAME='P_UPDATE_PET2' AND ROUTINE_TYPE='PROCEDURE'")
if [ "$mail_columns" != 30 ] || [ "$game_mail_columns" != 30 ] || [ "$gift_procedure" != 1 ] || [ "$skillpoint_column" != 1 ] || [ "$pet_columns" != 22 ] || [ "$pet_update_procedure" != 1 ]; then
    echo 'The game mail schema, pet columns, P_UPDATE_PET2 procedure, or SMALLINT skill point field is missing; GM update stopped.' >&2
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

# Extend existing gift tables safely; MySQL 5.5 does not support
# ADD COLUMN IF NOT EXISTS, so inspect the schema before each ALTER.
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

db_query -e "GRANT SELECT,INSERT,UPDATE ON hp_gm_head.tk_gift_code TO '$MYSQL_USER'@'localhost';
GRANT SELECT,INSERT,UPDATE ON hp_gm_head.tk_gift_claim TO '$MYSQL_USER'@'localhost';
GRANT SELECT,INSERT,UPDATE,DELETE ON hp_gm_head.tk_hero_grant TO '$MYSQL_USER'@'localhost';
GRANT SELECT (ACCOUNT) ON hp_account_head.t_mall_account TO '$MYSQL_USER'@'localhost';
GRANT SELECT (PLAYER_ID,SLOT,LV,EXP,EVOLVE,STAR,EQUIP,SKILL0,SKILL1,SKILL2,SKILL3,ENCHANT0,ENCHANT1,ENCHANT2,ENCHANT3,ENCHANT4,ENCHANT5,CURSKIN,SKIN0,SKIN1,SKIN2,SKIN3) ON hp_game_head.t_player_pet TO '$MYSQL_USER'@'localhost';
GRANT SELECT (MailID,RecverID,SenderName,Title,SendTime,Content,Attach0,AttachNum0,Attach1,AttachNum1,Attach2,AttachNum2,Attach3,AttachNum3,Attach4,AttachNum4,Attach5,AttachNum5,Attach6,AttachNum6,Attach7,AttachNum7,Attach8,AttachNum8,Attach9,AttachNum9,Attach10,AttachNum10,Attach11,AttachNum11) ON hp_game_head.T_MAIL_WEB TO '$MYSQL_USER'@'localhost';
GRANT SELECT (MailID,RecverID,SenderName,Title,SendTime,Content,Attach0,AttachNum0,Attach1,AttachNum1,Attach2,AttachNum2,Attach3,AttachNum3,Attach4,AttachNum4,Attach5,AttachNum5,Attach6,AttachNum6,Attach7,AttachNum7,Attach8,AttachNum8,Attach9,AttachNum9,Attach10,AttachNum10,Attach11,AttachNum11) ON hp_game_head.T_MAIL TO '$MYSQL_USER'@'localhost';
GRANT UPDATE (MALLPOINT,EXP,SKILLPOINT) ON hp_game_head.t_player TO '$MYSQL_USER'@'localhost';
GRANT EXECUTE ON PROCEDURE hp_game_head.P_CREATE_MAIL_WEB2 TO '$MYSQL_USER'@'localhost';
GRANT EXECUTE ON PROCEDURE hp_game_head.P_UPDATE_PET2 TO '$MYSQL_USER'@'localhost';"

stamp=$(date -u +%Y%m%dT%H%M%SZ)
if [ -d "$APP_DEST" ]; then cp -a "$APP_DEST" "$APP_DEST.bak-$stamp"; fi
unit_backup="$SERVICE_FILE.bak-$stamp"
cp -a "$SERVICE_FILE" "$unit_backup"
install -d -m 0755 -o root -g root "$APP_DEST"
cp -a "$APP_SOURCE/gm_web/." "$APP_DEST/"
find "$APP_DEST" -type d -exec chmod 0755 {} +
find "$APP_DEST" -type f -exec chmod 0644 {} +
python3 -c 'import xml.etree.ElementTree as e; e.parse("/opt/loltk/Server/servermanager/config/mob.xml")'
install -o root -g www-data -m 0640 /opt/loltk/Server/servermanager/config/mob.xml "$APP_DEST/mob-snapshot.xml"
if ! python3 -m py_compile "$APP_DEST/app.py"; then
    cp -a "$APP_DEST.bak-$stamp/." "$APP_DEST/"
    echo 'GM code did not compile; restored the previous application files.' >&2
    exit 1
fi
sh "$APP_SOURCE/deploy/install-tk-gm-worldboss-control.sh"
install -m 0644 -o root -g root "$APP_SOURCE/deploy/tk-gm-web.service" "$SERVICE_FILE"
systemctl daemon-reload

route_backup=$(python3 - "$CADDY_ROUTE_FILE" <<'PY'
from pathlib import Path
import shutil
import sys
import time

path = Path(sys.argv[1])
text = path.read_text(encoding="utf-8")
def add_route(source, marker):
    if source.count(marker) != 1:
        raise SystemExit("Could not uniquely locate Caddy site: " + marker)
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
        raise SystemExit("Unclosed Caddy site: " + marker)
    if "handle /loginproxy/gift.php" in source[start:end + 1]:
        return source
    route = '\n\thandle /loginproxy/gift.php {\n\t\treverse_proxy 127.0.0.1:8091\n\t}\n'
    return source[:start + 1] + route + source[start + 1:]

updated = add_route(text, "loltk.teck.io.vn {")
updated = add_route(updated, "http://103.232.122.74 {")
if updated == text:
    print("ALREADY_CONFIGURED")
    raise SystemExit(0)
backup = path.with_name(path.name + ".bak-gift-code-" + time.strftime("%Y%m%d-%H%M%S", time.gmtime()))
shutil.copy2(path, backup)
temporary = path.with_name(path.name + ".tmp-gift-code")
temporary.write_text(updated, encoding="utf-8")
shutil.copystat(path, temporary)
temporary.replace(path)
print(backup)
PY
)

if ! caddy validate --config /etc/caddy/Caddyfile; then
    case "$route_backup" in /etc/caddy/loltk.caddy.bak-gift-code-*) cp -a "$route_backup" "$CADDY_ROUTE_FILE" ;; esac
    echo 'Caddy validation failed; restored the previous route.' >&2
    exit 1
fi
systemctl reload caddy
systemctl restart tk-gm-web.service
if ! systemctl is-active --quiet tk-gm-web.service; then
    systemctl status tk-gm-web.service --no-pager >&2 || true
    cp -a "$APP_DEST.bak-$stamp/." "$APP_DEST/"
    cp -a "$unit_backup" "$SERVICE_FILE"
    systemctl daemon-reload
    systemctl restart tk-gm-web.service || true
    echo 'GM service failed to start; restored the previous application files.' >&2
    exit 1
fi
attempt=0
until curl -fsS --max-time 2 http://127.0.0.1:8091/gm -o /dev/null; do
    attempt=$((attempt + 1))
    if [ "$attempt" -ge 20 ]; then
        systemctl status tk-gm-web.service --no-pager >&2 || true
        journalctl -u tk-gm-web.service -n 40 --no-pager -o cat >&2 || true
        echo 'GM local health endpoint did not become ready.' >&2
        exit 1
    fi
    sleep 1
done
curl --fail --silent --show-error --max-time 12 --resolve loltk.teck.io.vn:443:127.0.0.1 \
    -o /dev/null -w 'GM_DOMAIN_HTTPS=%{http_code}\n' https://loltk.teck.io.vn/gm
echo 'GM_WEB_UPDATED'
echo 'Account browsing, gift-code rewards, and event management are installed.'
echo 'The game client still needs a confirmed code-entry flow to redeem a code.'


#!/usr/bin/env bash
set -euo pipefail
umask 077

BASE=/opt/loltk
SOURCE_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
APP_SOURCE="$SOURCE_DIR/gm_web"
APP_DEST="$BASE/linux-server/gm_web"
MOB_CONFIG="$BASE/Server/servermanager/config/mob.xml"
SERVICE=tk-gm-web.service
HELPER_SOCKET=tk-gm-worldboss-control.socket

if [ "$(id -u)" -ne 0 ]; then
    echo 'Run this updater as root.' >&2
    exit 1
fi
if [ ! -f "/etc/systemd/system/$SERVICE" ] || [ ! -d "$APP_DEST" ]; then
    echo 'The GM web service is not installed; refusing to replace a partial install.' >&2
    exit 1
fi
if [ ! -f "$MOB_CONFIG" ] || ! id www-data >/dev/null 2>&1; then
    echo 'The game mob config or www-data account is missing.' >&2
    exit 1
fi
if ! systemctl is-active --quiet "$HELPER_SOCKET"; then
    echo 'The root-owned game refresh helper socket is not active.' >&2
    exit 1
fi
python3 - "$MOB_CONFIG" <<'PY'
import sys
import xml.etree.ElementTree as ET
ET.parse(sys.argv[1])
PY

stamp=$(date -u +%Y%m%dT%H%M%SZ)
backup="$APP_DEST.bak-$stamp"
cp -a "$APP_DEST" "$backup"
rollback() {
    cp -a "$backup/." "$APP_DEST/"
    systemctl restart "$SERVICE" || true
}

install -d -m 0755 -o root -g root "$APP_DEST"
tar -C "$APP_SOURCE" --exclude='__pycache__' -cf - . | tar -C "$APP_DEST" -xf -
install -o root -g www-data -m 0640 "$MOB_CONFIG" "$APP_DEST/mob-snapshot.xml"
find "$APP_DEST" -type d -exec chmod 0755 {} +
find "$APP_DEST" -type f -exec chmod 0644 {} +
chown root:www-data "$APP_DEST/mob-snapshot.xml"
chmod 0640 "$APP_DEST/mob-snapshot.xml"

if ! python3 -m py_compile "$APP_DEST/app.py" "$APP_DEST/hero_equipment.py"; then
    rollback
    echo 'GM code did not compile; the previous application was restored.' >&2
    exit 1
fi
if ! systemctl restart "$SERVICE" || ! systemctl is-active --quiet "$SERVICE"; then
    systemctl status "$SERVICE" --no-pager >&2 || true
    journalctl -u "$SERVICE" -n 40 --no-pager -o cat >&2 || true
    rollback
    echo 'GM web did not start; the previous application was restored.' >&2
    exit 1
fi

attempt=0
until curl -fsS --max-time 3 http://127.0.0.1:8091/gm/assets/app.js \
    | grep 'refresh_now' >/dev/null; do
    attempt=$((attempt + 1))
    if [ "$attempt" -ge 20 ]; then
        systemctl status "$SERVICE" --no-pager >&2 || true
        journalctl -u "$SERVICE" -n 40 --no-pager -o cat >&2 || true
        rollback
        echo 'GM refresh control failed its local health check; the previous application was restored.' >&2
        exit 1
    fi
    sleep 1
done

echo 'GM_HERO_REFRESH_UPDATED'
echo "Backup: $backup"
echo 'The GM web service restarted; the game core was not restarted.'

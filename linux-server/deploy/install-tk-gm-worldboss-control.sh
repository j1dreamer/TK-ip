#!/bin/sh
set -eu
umask 077

DEPLOY_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
SOURCE="$DEPLOY_DIR/tk-gm-worldboss-control.py"
SERVICE_SOURCE="$DEPLOY_DIR/tk-gm-worldboss-control@.service"
SOCKET_SOURCE="$DEPLOY_DIR/tk-gm-worldboss-control.socket"
HELPER=/usr/local/sbin/tk-gm-worldboss-control
SERVICE_DEST=/etc/systemd/system/tk-gm-worldboss-control@.service
SOCKET_DEST=/etc/systemd/system/tk-gm-worldboss-control.socket
SUDOERS=/etc/sudoers.d/tk-gm-worldboss-control

if [ "$(id -u)" -ne 0 ]; then
    echo 'Run this installer as root.' >&2
    exit 1
fi
if [ ! -f "$SOURCE" ] || [ ! -f "$SERVICE_SOURCE" ] || [ ! -f "$SOCKET_SOURCE" ] \
    || ! id www-data >/dev/null 2>&1; then
    echo 'Worldboss helper sources or www-data account are missing.' >&2
    exit 1
fi
python3 - "$SOURCE" <<'PY'
import ast
from pathlib import Path
import sys

ast.parse(Path(sys.argv[1]).read_text(encoding="utf-8"))
PY

stamp=$(date -u +%Y%m%dT%H%M%SZ)
for target in "$HELPER" "$SERVICE_DEST" "$SOCKET_DEST"; do
    if [ -e "$target" ]; then cp -a "$target" "$target.bak-$stamp"; fi
done
install -o root -g root -m 0755 "$SOURCE" "$HELPER"
install -o root -g root -m 0644 "$SERVICE_SOURCE" "$SERVICE_DEST"
install -o root -g root -m 0644 "$SOCKET_SOURCE" "$SOCKET_DEST"

if [ -e "$SUDOERS" ]; then
    expected='www-data ALL=(root) NOPASSWD: /usr/local/sbin/tk-gm-worldboss-control ""'
    actual=$(cat "$SUDOERS")
    if [ "$actual" != "$expected" ]; then
        echo 'Unexpected old GM sudoers rule; refusing to remove it.' >&2
        exit 1
    fi
    cp -a "$SUDOERS" "$SUDOERS.bak-socket-$stamp"
    rm -f "$SUDOERS"
fi

systemctl daemon-reload
systemctl enable --now tk-gm-worldboss-control.socket
if ! systemctl is-active --quiet tk-gm-worldboss-control.socket; then
    systemctl status tk-gm-worldboss-control.socket --no-pager >&2 || true
    echo 'Worldboss helper socket failed to start.' >&2
    exit 1
fi
echo 'Installed root-owned worldboss helper behind a www-data-only systemd socket.'

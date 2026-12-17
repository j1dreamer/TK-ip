#!/bin/sh
set -eu
umask 077

SOURCE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)/tk-gm-worldboss-control.py
HELPER=/usr/local/sbin/tk-gm-worldboss-control
SUDOERS=/etc/sudoers.d/tk-gm-worldboss-control

if [ "$(id -u)" -ne 0 ]; then
    echo 'Run this helper installer as root.' >&2
    exit 1
fi
if [ ! -f "$SOURCE" ] || ! id www-data >/dev/null 2>&1; then
    echo 'Worldboss helper source or www-data account is missing.' >&2
    exit 1
fi
python3 - "$SOURCE" <<'PY'
import ast
from pathlib import Path
import sys

ast.parse(Path(sys.argv[1]).read_text(encoding="utf-8"))
PY
if ! command -v sudo >/dev/null 2>&1 || ! command -v visudo >/dev/null 2>&1; then
    echo 'Install sudo before enabling the GM event editor.' >&2
    exit 1
fi

stamp=$(date -u +%Y%m%dT%H%M%SZ)
if [ -e "$HELPER" ]; then cp -a "$HELPER" "$HELPER.bak-$stamp"; fi
install -o root -g root -m 0755 "$SOURCE" "$HELPER"

temporary=$(mktemp /etc/sudoers.d/.tk-gm-worldboss-control.XXXXXX)
trap 'rm -f "$temporary"' EXIT HUP INT TERM
printf '%s\n' 'www-data ALL=(root) NOPASSWD: /usr/local/sbin/tk-gm-worldboss-control ""' > "$temporary"
chmod 0440 "$temporary"
visudo -cf "$temporary" >/dev/null
if [ -e "$SUDOERS" ]; then cp -a "$SUDOERS" "$SUDOERS.bak-$stamp"; fi
mv -f "$temporary" "$SUDOERS"
trap - EXIT HUP INT TERM
visudo -cf "$SUDOERS" >/dev/null
echo 'Installed fixed-path worldboss helper and no-argument sudo rule for www-data.'

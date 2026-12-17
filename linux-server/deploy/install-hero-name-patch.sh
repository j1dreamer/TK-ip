#!/usr/bin/env bash
set -euo pipefail

BASE=/opt/loltk
BACKEND="$BASE/backend"
SOURCE="$BASE/native-prototype"
PATCH="$SOURCE/www/ttyx/cmge/file/cn.2.4.63.rvp"
MANIFEST="$SOURCE/www/patch.xml"
MAIN="$SOURCE/main.cpp"
EXPECTED_SHA256=00816C75CE0F664A6B9F59EED59AF62DE0F92891967C759F039393ED8A7288BB

test -f "$PATCH"
test -f "$MANIFEST"
test -f "$MAIN"
test -f "$BACKEND/compose.yaml"
printf '%s  %s\n' "$EXPECTED_SHA256" "$PATCH" | sha256sum -c -
grep -Fq 'value="2.4.63"' "$MANIFEST"
grep -Fq 'crc="92C6F521"' "$MANIFEST"

BACKUP="$MAIN.bak-before-hero-name-patch"
if [[ ! -e "$BACKUP" ]]; then
    cp -a "$MAIN" "$BACKUP"
fi

python3 - "$MAIN" <<'PY'
from pathlib import Path
import os
import stat
import sys

path = Path(sys.argv[1])
text = path.read_text()
old = 'if (file == "cn.2.4.51.rvp" || file == "cn.2.4.52.rvp") {'
new = 'if (file == "cn.2.4.51.rvp" || file == "cn.2.4.52.rvp" || file == "cn.2.4.63.rvp") {'
if new in text:
    print("Patch 2.4.63 is already allowed by route-api.")
elif text.count(old) == 1:
    text = text.replace(old, new, 1)
    text = text.replace(
        "// Serve only the two verified update files needed to reach build 2.4.52.",
        "// Serve only verified client update files.",
        1,
    )
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text)
    os.chmod(temporary, stat.S_IMODE(path.stat().st_mode))
    os.replace(temporary, path)
    print("Enabled patch 2.4.63 in route-api.")
else:
    raise SystemExit("Could not locate the expected route-api patch allowlist; stopped.")
PY

cd "$BACKEND"
docker compose build route_api
docker compose up -d --no-deps route_api

curl -fsS http://127.0.0.1:8089/patch/patch.xml | grep -A2 'value="2.4.63"'
TEMP_PATCH=$(mktemp)
trap 'rm -f "$TEMP_PATCH"' EXIT
curl -fsS --max-time 20 \
    -o "$TEMP_PATCH" \
    'http://127.0.0.1:8089/patch/patch.xml?file=cn.2.4.63.rvp'
printf '%s  %s\n' "$EXPECTED_SHA256" "$TEMP_PATCH" | sha256sum -c -
echo 'HERO_NAME_PATCH_DEPLOYED'

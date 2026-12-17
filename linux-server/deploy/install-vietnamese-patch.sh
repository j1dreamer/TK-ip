#!/usr/bin/env bash
set -euo pipefail
umask 077

PATCH_DIR="$(cd -- "$(dirname -- "$0")/../game-patches/vietnamese-v1" && pwd)"
PATCH="$PATCH_DIR/cn.2.4.64.rvp"
ENTRY="$PATCH_DIR/patch-entry.xml"
STATIC_ROOT=/opt/loltk/native-prototype
PATCH_ROOT="$STATIC_ROOT/www/ttyx/cmge/file"
MANIFEST="$STATIC_ROOT/www/patch.xml"
ROUTE_SOURCE="$STATIC_ROOT/main.cpp"
COMPOSE_DIR=/opt/loltk/backend

if [[ "$(id -u)" -ne 0 ]]; then
  echo 'Run this installer as root.' >&2
  exit 1
fi
for file in "$PATCH" "$ENTRY" "$MANIFEST" "$ROUTE_SOURCE" "$COMPOSE_DIR/compose.yaml"; do
  if [[ ! -f "$file" ]]; then
    echo "Required file not found: $file" >&2
    exit 1
  fi
done

read -r size crc < <(python3 - "$PATCH" <<'PY'
import pathlib, sys, zlib
data = pathlib.Path(sys.argv[1]).read_bytes()
if data[:4] != b'RVP\x02':
    raise SystemExit('Patch header is not RVP v2.')
print(len(data), f'{zlib.crc32(data) & 0xffffffff:08X}')
PY
)
grep -Fq "totalsize=\"$size\"" "$ENTRY"
grep -Fq "size=\"$size\" crc=\"$crc\"" "$ENTRY"

stamp=$(date -u +%Y%m%dT%H%M%SZ)
cp -a "$MANIFEST" "$MANIFEST.bak-vietnamese-$stamp"
cp -a "$ROUTE_SOURCE" "$ROUTE_SOURCE.bak-vietnamese-$stamp"
install -d -m 0755 "$PATCH_ROOT"
install -m 0644 "$PATCH" "$PATCH_ROOT/cn.2.4.64.rvp"

python3 - "$MANIFEST" "$ROUTE_SOURCE" "$ENTRY" <<'PY'
from pathlib import Path
import re, sys
manifest_path, source_path, entry_path = map(Path, sys.argv[1:])
manifest = manifest_path.read_text(encoding='utf-8')
entry = entry_path.read_text(encoding='utf-8').strip()
if 'value="2.4.64"' not in manifest:
    if not re.search(r'</root>\s*$', manifest):
        raise SystemExit('Patch manifest has no final </root>.')
    manifest = re.sub(r'</root>\s*$', entry + '\n</root>\n', manifest)
manifest_tmp = manifest_path.with_suffix('.xml.tmp')
manifest_tmp.write_text(manifest, encoding='utf-8')
manifest_tmp.replace(manifest_path)

source = source_path.read_text(encoding='utf-8')
condition = 'file == "cn.2.4.64.rvp"'
if condition not in source:
    anchor = 'file == "cn.2.4.63.rvp"'
    if anchor not in source:
        raise SystemExit('Current route API allowlist does not contain the expected .63 patch.')
    source = source.replace(anchor, anchor + ' || ' + condition, 1)
source_tmp = source_path.with_suffix('.cpp.tmp')
source_tmp.write_text(source, encoding='utf-8')
source_tmp.replace(source_path)
PY

# The route API runs as an unprivileged user in the container.  The restrictive
# installer umask must not leave its public static files unreadable there.
chmod 0644 "$MANIFEST" "$ROUTE_SOURCE"

cd "$COMPOSE_DIR"
docker compose build route_api
docker compose up -d route_api

expected="$size:$crc"
actual=$(curl -fsS --max-time 15 'http://127.0.0.1:8089/patch/patch.xml?file=cn.2.4.64.rvp' -o /tmp/cn.2.4.64.rvp.check && \
  python3 - /tmp/cn.2.4.64.rvp.check <<'PY'
import pathlib, sys, zlib
data = pathlib.Path(sys.argv[1]).read_bytes()
print(f'{len(data)}:{zlib.crc32(data) & 0xffffffff:08X}')
PY
)
rm -f /tmp/cn.2.4.64.rvp.check
if [[ "$actual" != "$expected" ]]; then
  echo "Patch download verification failed: expected $expected, got $actual" >&2
  exit 1
fi
curl -fsS --max-time 10 'http://127.0.0.1:8089/patch/patch.xml' | grep -F 'value="2.4.64"' >/dev/null
echo "VIETNAMESE_PATCH_DEPLOYED size=$size crc32=$crc"

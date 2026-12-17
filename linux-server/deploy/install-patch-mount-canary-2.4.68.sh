#!/usr/bin/env bash
set -euo pipefail
umask 077

if [[ "$(id -u)" -ne 0 ]]; then
  echo 'Run this installer as root.' >&2
  exit 1
fi

SCRIPT_DIR="$(cd -- "$(dirname -- "$0")" && pwd)"
PATCH_DIR="$(cd -- "$SCRIPT_DIR/../game-patches/vietnamese-v1" && pwd)"
PATCH="$PATCH_DIR/cn.2.4.68.rvp"
ENTRY="$PATCH_DIR/patch-entry-2.4.68.xml"
STATIC=/opt/loltk/native-prototype
ROUTE="$STATIC/main.cpp"
MANIFEST="$STATIC/www/patch.xml"
GAME_HTTP=/opt/loltk/backend/game-http.conf

for file in "$PATCH" "$ENTRY" "$ROUTE" "$MANIFEST" "$GAME_HTTP"; do
  [[ -f "$file" ]] || { echo "Required file not found: $file" >&2; exit 1; }
done

read -r size crc sha < <(python3 - "$PATCH" <<'PY'
import hashlib, pathlib, sys, zlib
b = pathlib.Path(sys.argv[1]).read_bytes()
if b[:4] != b'RVP\x02': raise SystemExit('Patch is not RVP v2.')
print(len(b), f'{zlib.crc32(b) & 0xffffffff:08X}', hashlib.sha256(b).hexdigest())
PY
)
grep -Fq "value=\"2.4.68\" reboot=\"true\" totalsize=\"$size\"" "$ENTRY"
grep -Fq "size=\"$size\" crc=\"$crc\"" "$ENTRY"

stamp=$(date -u +%Y%m%dT%H%M%SZ)
cp -a "$ROUTE" "$ROUTE.bak-mount-canary-2.4.68-$stamp"
cp -a "$MANIFEST" "$MANIFEST.bak-mount-canary-2.4.68-$stamp"
cp -a "$GAME_HTTP" "$GAME_HTTP.bak-mount-canary-2.4.68-$stamp"
install -d -m 0755 "$STATIC/www/ttyx/cmge/file"
install -m 0644 "$PATCH" "$STATIC/www/ttyx/cmge/file/cn.2.4.68.rvp"

python3 - "$ROUTE" "$MANIFEST" "$GAME_HTTP" "$ENTRY" <<'PY'
from pathlib import Path
import sys
route_path, manifest_path, http_path, entry_path = map(Path, sys.argv[1:])
route = route_path.read_text(encoding='utf-8')
anchor = 'file == "cn.2.4.67.rvp"'
extra = ' || file == "cn.2.4.68.rvp"'
if 'file == "cn.2.4.68.rvp"' not in route:
    if anchor not in route: raise SystemExit('Route allowlist has no .67 anchor.')
    route = route.replace(anchor, anchor + extra, 1)
route_path.write_text(route, encoding='utf-8')

manifest = manifest_path.read_text(encoding='utf-8')
entry = entry_path.read_text(encoding='utf-8').strip()
if 'value="2.4.68"' not in manifest:
    if not manifest.rstrip().endswith('</root>'):
        raise SystemExit('Patch manifest has no closing </root>.')
    manifest = manifest.rstrip()[:-7] + entry + '\n</root>\n'
manifest_path.write_text(manifest, encoding='utf-8')

http = http_path.read_text(encoding='utf-8')
if '/patch/cn.2.4.68.rvp' not in http:
    anchor = '    location = /patch/patch.xml {'
    stanza = '''    location = /patch/cn.2.4.68.rvp {
        proxy_pass http://route_api:8080/patch/patch.xml?file=cn.2.4.68.rvp;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

'''
    if anchor not in http: raise SystemExit('Game HTTP config has no patch.xml location.')
    http = http.replace(anchor, stanza + anchor, 1)
http_path.write_text(http, encoding='utf-8')
PY

cd /opt/loltk/backend
docker compose build route_api
docker compose up -d route_api
docker exec backend-game_http-1 nginx -t
docker exec backend-game_http-1 nginx -s reload

check_file=$(mktemp /tmp/cn.2.4.68.check.XXXXXX)
trap 'rm -f "$check_file"' EXIT
ready=false
for _ in $(seq 1 30); do
  if curl -fsS --max-time 3 'http://127.0.0.1:8089/patch/cn.2.4.68.rvp' -o "$check_file" 2>/dev/null; then
    ready=true
    break
  fi
  sleep 1
done
[[ "$ready" == true ]] || { echo 'Patch endpoint did not become ready.' >&2; exit 1; }
actual=$(python3 - "$check_file" <<'PY'
import hashlib, pathlib, sys, zlib
b = pathlib.Path(sys.argv[1]).read_bytes()
print(f'{len(b)}:{zlib.crc32(b) & 0xffffffff:08X}:{hashlib.sha256(b).hexdigest()}')
PY
)
[[ "$actual" == "$size:$crc:$sha" ]] || {
  echo "Direct patch endpoint mismatch: expected $size:$crc:$sha; got $actual" >&2
  exit 1
}
curl -fsS --max-time 10 http://127.0.0.1:8089/patch/patch.xml | grep -F 'value="2.4.68"' >/dev/null
echo "PATCH_MOUNT_CANARY_2_4_68_DEPLOYED size=$size crc32=$crc sha256=$sha"

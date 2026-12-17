#!/usr/bin/env bash
set -euo pipefail
umask 077

if [[ "$(id -u)" -ne 0 ]]; then
  echo 'Run this script as root.' >&2
  exit 1
fi

STATIC=/opt/loltk/native-prototype
MANIFEST="$STATIC/www/patch.xml"
PATCH_DIR="$STATIC/www/ttyx/cmge/file"
[[ -f "$MANIFEST" ]] || { echo "Missing patch manifest: $MANIFEST" >&2; exit 1; }

for spec in 'cn.2.4.51.rvp:549899:5BE0131B' 'cn.2.4.52.rvp:5043:75C8B9F3'; do
  IFS=: read -r name expected_size expected_crc <<< "$spec"
  file="$PATCH_DIR/$name"
  [[ -f "$file" ]] || { echo "Missing baseline patch: $file" >&2; exit 1; }
  actual=$(python3 - "$file" <<'PY'
import pathlib, sys, zlib
b = pathlib.Path(sys.argv[1]).read_bytes()
print(f'{len(b)}:{zlib.crc32(b) & 0xffffffff:08X}')
PY
)
  [[ "$actual" == "$expected_size:$expected_crc" ]] || {
    echo "Baseline patch mismatch for $name: $actual" >&2
    exit 1
  }
done

stamp=$(date -u +%Y%m%dT%H%M%SZ)
backup="$MANIFEST.bak-ipa-stability-$stamp"
cp -a "$MANIFEST" "$backup"

python3 - "$MANIFEST" <<'PY'
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

path = Path(sys.argv[1])
root = ET.parse(path).getroot()
versions = root.findall('version')
values = [node.get('value') for node in versions]
for required in ('2.4.51', '2.4.52', '2.4.68'):
    if values.count(required) != 1:
        raise SystemExit(f'Expected one {required} entry in patch manifest; found {values.count(required)}')
for node in versions:
    if node.get('value') not in {'2.4.51', '2.4.52'}:
        root.remove(node)
path.write_bytes(ET.tostring(root, encoding='utf-8', xml_declaration=True) + b'\n')
PY

served=$(mktemp /tmp/tk-patch-manifest.XXXXXX)
if ! curl -fsS --max-time 5 http://127.0.0.1:8089/patch/patch.xml -o "$served"; then
  cp -a "$backup" "$MANIFEST"
  echo 'Patch endpoint did not serve the updated manifest; restored the backup.' >&2
  rm -f "$served"
  exit 1
fi
if ! python3 - "$served" <<'PY'
import sys
import xml.etree.ElementTree as ET
values = [node.get('value') for node in ET.parse(sys.argv[1]).getroot().findall('version')]
if values != ['2.4.51', '2.4.52']:
    raise SystemExit(f'Unexpected versions served: {values}')
PY
then
  cp -a "$backup" "$MANIFEST"
  echo 'Patch endpoint did not serve only baseline versions; restored the backup.' >&2
  rm -f "$served"
  exit 1
fi
rm -f "$served"

echo "Manifest now offers only the verified 2.4.51 and 2.4.52 baseline patches."
echo "The experimental 2.4.63-2.4.68 patches remain on disk but are not advertised."
echo "Manifest: $MANIFEST"
echo "Backup: $backup"

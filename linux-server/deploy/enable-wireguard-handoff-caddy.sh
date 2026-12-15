#!/bin/sh
set -eu

config=/etc/caddy/loltk.caddy
server_list=/opt/loltk/public/server_apk.xml
backup="${config}.bak-wireguard-$(date +%Y%m%d%H%M%S)"

if [ ! -f "$config" ] || [ ! -f "$server_list" ]; then
    echo 'Caddy config or generated server list is missing.' >&2
    exit 1
fi
if ! ip -4 -o addr show dev wg0 | grep -q '10\.77\.0\.1/24'; then
    echo 'wg0 must be up with 10.77.0.1/24 before adding its listener.' >&2
    exit 1
fi

cp -a "$config" "$backup"
if ! python3 - "$config" <<'PY'
from pathlib import Path
import re
import sys

path = Path(sys.argv[1])
text = path.read_text(encoding='utf-8')
host = re.search(r'(?m)^http://103\.232\.122\.74\s*\{\s*$', text)
if not host:
    print('Could not find the existing public IP site block.', file=sys.stderr)
    raise SystemExit(1)

depth = 1
block_end = None
for index, character in enumerate(text[host.end():], start=host.end()):
    if character == '{':
        depth += 1
    elif character == '}':
        depth -= 1
        if depth == 0:
            block_end = index
            break
if block_end is None:
    print('The public IP site block is incomplete.', file=sys.stderr)
    raise SystemExit(1)

if '@wgServerList' not in text[host.end():block_end]:
    public_block = text[host.end():block_end]
    matcher = re.search(r'(?m)^([ \t]*)@ipaRoutes path ([^\r\n]*)$', public_block)
    if not matcher:
        print('Could not find the IP site route matcher.', file=sys.stderr)
        raise SystemExit(1)
    start = host.end() + matcher.start()
    end = host.end() + matcher.end()
    indent, paths = matcher.group(1), matcher.group(2).split()
    if '/server_apk.xml' not in paths:
        print('The existing IP route does not include /server_apk.xml.', file=sys.stderr)
        raise SystemExit(1)
    remaining = [route for route in paths if route != '/server_apk.xml']
    if not remaining:
        print('Refusing to remove an empty route matcher.', file=sys.stderr)
        raise SystemExit(1)
    replacement = indent + '@ipaRoutes path ' + ' '.join(remaining)
    route = (
        f'{indent}@wgServerList path /server_apk.xml\n'
        f'{indent}handle @wgServerList {{\n'
        f'{indent}    root * /opt/loltk/public\n'
        f'{indent}    file_server\n'
        f'{indent}}}\n'
    )
    text = text[:start] + route + replacement + text[end:]

if '@wgIPAHandOff' not in text:
    text = text.rstrip() + '''\n\nhttp://10.77.0.1:8080 {
    bind 10.77.0.1
    @wgIPAHandOff path /loginproxy/auth.php /loginproxy/login_query.php
    handle @wgIPAHandOff {
        reverse_proxy 127.0.0.1:8444
    }
    handle {
        respond "Not found" 404
    }
}
'''

path.write_text(text, encoding='utf-8')
print('Added private WireGuard handoff and server-list routes.')
PY
then
    cp -a "$backup" "$config"
    exit 1
fi

if ! caddy validate --config /etc/caddy/Caddyfile; then
    cp -a "$backup" "$config"
    exit 1
fi
if ! systemctl reload caddy; then
    cp -a "$backup" "$config"
    caddy validate --config /etc/caddy/Caddyfile && systemctl reload caddy || true
    exit 1
fi

echo "Private handoff and server-list routes enabled. Backup: $backup"

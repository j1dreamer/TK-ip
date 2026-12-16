#!/bin/sh
set -eu

config=/etc/caddy/loltk.caddy
server_list=/opt/loltk/public/server_apk.xml
backup="${config}.bak-public-handoff-$(date +%Y%m%d%H%M%S)"

if [ ! -f "$config" ] || [ ! -f "$server_list" ]; then
    echo 'Caddy config or generated server list is missing.' >&2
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

public_block = text[host.end():block_end]
if '@ipaPublicHandoff' not in public_block:
    matcher = re.search(r'(?m)^([ \t]*)@ipaRoutes path ([^\r\n]*)$', public_block)
    if not matcher:
        print('Could not find the IP site route matcher.', file=sys.stderr)
        raise SystemExit(1)
    start = host.end() + matcher.start()
    end = host.end() + matcher.end()
    indent, paths = matcher.group(1), matcher.group(2).split()
    for route in ('/loginproxy/login_query.php', '/login_query.php'):
        paths = [path for path in paths if path != route]
    if '/server_apk.xml' not in paths:
        print('The existing IP route does not include /server_apk.xml.', file=sys.stderr)
        raise SystemExit(1)
    remaining = [route for route in paths if route != '/server_apk.xml']
    if not remaining:
        print('Refusing to remove an empty route matcher.', file=sys.stderr)
        raise SystemExit(1)
    replacement = indent + '@ipaRoutes path ' + ' '.join(remaining)
    route_block = (
        f'{indent}@ipaServerList path /server_apk.xml\n'
        f'{indent}handle @ipaServerList {{\n'
        f'{indent}    root * /opt/loltk/public\n'
        f'{indent}    file_server\n'
        f'{indent}}}\n'
        f'{indent}@ipaPublicHandoff path /loginproxy/login_query.php /login_query.php\n'
        f'{indent}handle @ipaPublicHandoff {{\n'
        f'{indent}    reverse_proxy 127.0.0.1:8444\n'
        f'{indent}}}\n'
    )
    text = text[:start] + route_block + replacement + text[end:]

# Make reruns repair an accidentally redirected handoff instead of trusting
# only the matcher name.
host = re.search(r'(?m)^http://103\.232\.122\.74\s*\{\s*$', text)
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
public_block = text[host.end():block_end]
matcher = re.search(r'(?m)^([ \t]*)@ipaPublicHandoff path .*$', public_block)
handler = re.search(r'(?m)^([ \t]*)handle @ipaPublicHandoff \{\s*$', public_block)
if not matcher or not handler:
    print('Public HTTP handoff matcher or handler is missing.', file=sys.stderr)
    raise SystemExit(1)
indent = matcher.group(1)
desired_matcher = indent + '@ipaPublicHandoff path /loginproxy/login_query.php /login_query.php'
absolute_matcher_start = host.end() + matcher.start()
absolute_matcher_end = host.end() + matcher.end()
text = text[:absolute_matcher_start] + desired_matcher + text[absolute_matcher_end:]

# Re-scan after changing the matcher line.
host = re.search(r'(?m)^http://103\.232\.122\.74\s*\{\s*$', text)
public_block = text[host.end():]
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
handler = re.search(r'(?m)^([ \t]*)handle @ipaPublicHandoff \{\s*$', public_block)
if not handler:
    print('Public HTTP handoff handler is missing.', file=sys.stderr)
    raise SystemExit(1)
handler_start = host.end() + handler.start()
open_brace = text.find('{', handler_start, host.end() + handler.end())
depth = 0
handler_end = None
for index in range(open_brace, len(text)):
    if text[index] == '{':
        depth += 1
    elif text[index] == '}':
        depth -= 1
        if depth == 0:
            handler_end = index + 1
            break
if handler_end is None or handler_end > block_end:
    print('Public HTTP handoff handler is incomplete.', file=sys.stderr)
    raise SystemExit(1)
desired_handler = (
    f'{indent}handle @ipaPublicHandoff {{\n'
    f'{indent}    reverse_proxy 127.0.0.1:8444\n'
    f'{indent}}}'
)
text = text[:handler_start] + desired_handler + text[handler_end:]

path.write_text(text, encoding='utf-8')
print('Added public server-list and HTTP handoff routes.')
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

echo "Public HTTP handoff enabled. Backup: $backup"

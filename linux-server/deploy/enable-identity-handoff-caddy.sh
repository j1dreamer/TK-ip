#!/bin/sh
set -eu

config=/etc/caddy/loltk.caddy
backup="${config}.bak-identity-handoff-$(date +%Y%m%d%H%M%S)"
if [ ! -f "$config" ]; then
    echo "Caddy site config not found: $config" >&2
    exit 1
fi

cp -a "$config" "$backup"
if ! python3 - "$config" <<'PY'
from pathlib import Path
import re
import sys

path = Path(sys.argv[1])
text = path.read_text(encoding='utf-8')
marker = re.search(r'(?m)^([ \t]*)handle @clientRoutes \{', text)
route_lines = list(re.finditer(r'(?m)^([ \t]*)@ipaIdentityHandoff path .*$', text))
if len(route_lines) > 1:
    print('Multiple identity handoff matchers found; no change made.', file=sys.stderr)
    raise SystemExit(1)
if route_lines:
    match = route_lines[0]
    desired = (match.group(1) + '@ipaIdentityHandoff path /auth.php /login_query.php '
               '/loginproxy/auth.php /loginproxy/login_query.php')
    if text[match.start():match.end()] == desired:
        print('Identity handoff route already exists.')
    else:
        text = text[:match.start()] + desired + text[match.end():]
        path.write_text(text, encoding='utf-8')
        print('Updated Caddy to leave auth and registration routes on the existing backend.')
elif not marker:
    print('Could not find the client route insertion point; no change made.', file=sys.stderr)
    raise SystemExit(1)
else:
    indent = marker.group(1)
    nested = indent + '    '
    block = (
        f'{indent}@ipaIdentityHandoff path /auth.php /login_query.php '
        '/loginproxy/auth.php /loginproxy/login_query.php\n'
        f'{indent}handle @ipaIdentityHandoff {{\n'
        f'{nested}reverse_proxy 127.0.0.1:8444\n'
        f'{indent}}}\n\n'
    )
    text = text[:marker.start()] + block + text[marker.start():]
    path.write_text(text, encoding='utf-8')
    print('Inserted identity handoff routes.')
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

echo "Caddy identity handoff route enabled. Backup: $backup"

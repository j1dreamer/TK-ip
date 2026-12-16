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
handle_lines = list(re.finditer(r'(?m)^([ \t]*)handle @ipaIdentityHandoff \{\s*$', text))
if len(route_lines) > 1:
    print('Multiple identity handoff matchers found; no change made.', file=sys.stderr)
    raise SystemExit(1)
if len(handle_lines) > 1:
    print('Multiple identity handoff handlers found; no change made.', file=sys.stderr)
    raise SystemExit(1)
if not route_lines and not marker:
    print('Could not find the client route insertion point; no change made.', file=sys.stderr)
    raise SystemExit(1)

if route_lines:
    route = route_lines[0]
    indent = route.group(1)
    start = route.start()
    end = route.end()
    if handle_lines:
        handler = handle_lines[0]
        if handler.start() < route.end() or text[route.end():handler.start()].strip():
            print('Identity matcher and handler are not adjacent; no change made.', file=sys.stderr)
            raise SystemExit(1)
        open_brace = text.find('{', handler.start(), handler.end())
        depth = 0
        block_end = None
        for index in range(open_brace, len(text)):
            if text[index] == '{':
                depth += 1
            elif text[index] == '}':
                depth -= 1
                if depth == 0:
                    block_end = index + 1
                    break
        if block_end is None:
            print('Identity handler block is incomplete; no change made.', file=sys.stderr)
            raise SystemExit(1)
        end = block_end
else:
    indent = marker.group(1)
    start = marker.start()
    end = marker.start()

nested = indent + '    '
block = (
    f'{indent}@ipaIdentityHandoff path /auth.php /login_query.php '
    '/loginproxy/auth.php /loginproxy/login_query.php\n'
    f'{indent}handle @ipaIdentityHandoff {{\n'
    f'{nested}reverse_proxy 127.0.0.1:8444\n'
    f'{indent}}}\n\n'
)
text = text[:start] + block + text[end:]

# Keep this handler ahead of the broad client catch-all so both login phases
# use the same IdentityService and its configured account database.
route = re.search(r'(?m)^([ \t]*)@ipaIdentityHandoff path .*$', text)
marker = re.search(r'(?m)^([ \t]*)handle @clientRoutes \{', text)
if not route or not marker:
    print('Could not verify identity route order; no change made.', file=sys.stderr)
    raise SystemExit(1)
if route.start() > marker.start():
    route_start = route.start()
    handler = re.search(r'(?m)^([ \t]*)handle @ipaIdentityHandoff \{\s*$', text)
    if not handler:
        print('Could not find identity handler after route update.', file=sys.stderr)
        raise SystemExit(1)
    open_brace = text.find('{', handler.start(), handler.end())
    depth = 0
    block_end = None
    for index in range(open_brace, len(text)):
        if text[index] == '{':
            depth += 1
        elif text[index] == '}':
            depth -= 1
            if depth == 0:
                block_end = index + 1
                break
    if block_end is None:
        print('Identity handler block is incomplete.', file=sys.stderr)
        raise SystemExit(1)
    route_block = text[route_start:block_end]
    text = text[:route_start] + text[block_end:]
    marker = re.search(r'(?m)^([ \t]*)handle @clientRoutes \{', text)
    text = text[:marker.start()] + route_block + '\n\n' + text[marker.start():]

path.write_text(text, encoding='utf-8')
print('Auth and handoff routes now use IdentityService at 127.0.0.1:8444.')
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

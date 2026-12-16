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

# The IPA derives /loginproxy/auth.php from the selected server's
# ucloginproxy URL. Route that HTTP auth request to the same service/database
# as its subsequent login_query.php handoff, not the legacy nginx backend.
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

# Remove auth paths from the legacy catch-all matcher so Caddy cannot send
# them to nginx 8088. Preserve any unrelated routes and their handler.
legacy_matchers = list(re.finditer(r'(?m)^([ \t]*)@ipaRoutes path ([^\r\n]*)$', public_block))
if len(legacy_matchers) > 1:
    print('Multiple legacy IP route matchers found; no change made.', file=sys.stderr)
    raise SystemExit(1)
if legacy_matchers:
    legacy = legacy_matchers[0]
    legacy_indent, legacy_paths = legacy.group(1), legacy.group(2).split()
    remaining = [route for route in legacy_paths
                 if route not in ('/auth.php', '/loginproxy/auth.php')]
    legacy_start = host.end() + legacy.start()
    legacy_end = host.end() + legacy.end()
    if remaining:
        replacement = legacy_indent + '@ipaRoutes path ' + ' '.join(remaining)
        text = text[:legacy_start] + replacement + text[legacy_end:]
    else:
        legacy_handlers = list(re.finditer(r'(?m)^([ \t]*)handle @ipaRoutes \{\s*$', public_block))
        if len(legacy_handlers) != 1:
            print('Could not identify the legacy IP route handler; no change made.', file=sys.stderr)
            raise SystemExit(1)
        old_handler = legacy_handlers[0]
        open_brace = text.find('{', host.end() + old_handler.start(), host.end() + old_handler.end())
        depth = 0
        old_handler_end = None
        for index in range(open_brace, len(text)):
            if text[index] == '{':
                depth += 1
            elif text[index] == '}':
                depth -= 1
                if depth == 0:
                    old_handler_end = index + 1
                    break
        if old_handler_end is None or old_handler_end > block_end:
            print('Legacy IP route handler is incomplete; no change made.', file=sys.stderr)
            raise SystemExit(1)
        handler_start = host.end() + old_handler.start()
        text = text[:handler_start] + text[old_handler_end:]
        text = text[:legacy_start] + text[legacy_end:]

# Replace or add one explicit auth route before the remaining public-IP routes.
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
auth_matchers = list(re.finditer(r'(?m)^([ \t]*)@ipaPublicIdentity path .*$', public_block))
auth_handlers = list(re.finditer(r'(?m)^([ \t]*)handle @ipaPublicIdentity \{\s*$', public_block))
if len(auth_matchers) > 1 or len(auth_handlers) > 1 or bool(auth_matchers) != bool(auth_handlers):
    print('Public HTTP identity route is ambiguous; no change made.', file=sys.stderr)
    raise SystemExit(1)
if auth_matchers:
    auth_matcher = auth_matchers[0]
    auth_handler = auth_handlers[0]
    if auth_handler.start() < auth_matcher.end() or public_block[auth_matcher.end():auth_handler.start()].strip():
        print('Public HTTP identity matcher and handler are not adjacent.', file=sys.stderr)
        raise SystemExit(1)
    auth_indent = auth_matcher.group(1)
    auth_start = host.end() + auth_matcher.start()
    open_brace = text.find('{', host.end() + auth_handler.start(), host.end() + auth_handler.end())
    depth = 0
    auth_end = None
    for index in range(open_brace, len(text)):
        if text[index] == '{':
            depth += 1
        elif text[index] == '}':
            depth -= 1
            if depth == 0:
                auth_end = index + 1
                break
    if auth_end is None or auth_end > block_end:
        print('Public HTTP identity handler is incomplete.', file=sys.stderr)
        raise SystemExit(1)
else:
    auth_indent = '    '
    candidates = [m.start() for pattern in (
        r'(?m)^([ \t]*)@ipaServerList path ',
        r'(?m)^([ \t]*)@ipaPublicHandoff path ',
        r'(?m)^([ \t]*)@ipaRoutes path ',
        r'(?m)^([ \t]*)handle \{',
    ) if (m := re.search(pattern, public_block))]
    auth_start = host.end() + min(candidates) if candidates else block_end
    auth_end = auth_start

auth_block = (
    f'{auth_indent}@ipaPublicIdentity path /auth.php /loginproxy/auth.php\n'
    f'{auth_indent}handle @ipaPublicIdentity {{\n'
    f'{auth_indent}    reverse_proxy 127.0.0.1:8444\n'
    f'{auth_indent}}}\n'
)
text = text[:auth_start] + auth_block + text[auth_end:]

path.write_text(text, encoding='utf-8')
print('Public server-list, auth, and handoff routes now target their configured services.')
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

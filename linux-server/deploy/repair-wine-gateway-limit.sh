#!/bin/sh
set -eu

server_root=${1:-/opt/loltk/Server}
service=ttyx-wine-core.service
gateway_config=$server_root/servergateway/coreconfig.xml
common_config=$server_root/coreconfig.xml
placeholder='name="sgw-max-user-count" value="REPLACE_ME"'
expected='name="sgw-max-user-count" value="10000"'
# The original TTYXServer configs use 10000 for this gateway limit.

if [ "$(id -u)" -ne 0 ]; then
    echo 'Run this script as root.' >&2
    exit 1
fi

for config in "$gateway_config" "$common_config"; do
    if [ ! -f "$config" ]; then
        echo "Missing config: $config" >&2
        exit 1
    fi

    placeholder_count=$(grep -F -c "$placeholder" "$config" || true)
    expected_count=$(grep -F -c "$expected" "$config" || true)
    if [ "$placeholder_count" -eq 1 ] && [ "$expected_count" -eq 0 ]; then
        :
    elif [ "$placeholder_count" -eq 0 ] && [ "$expected_count" -eq 1 ]; then
        :
    else
        echo "Unexpected sgw-max-user-count value in $config; no files changed." >&2
        exit 1
    fi
done

backup_stamp=$(date -u +%Y%m%dT%H%M%SZ)
for config in "$gateway_config" "$common_config"; do
    if grep -Fq "$placeholder" "$config"; then
        backup="$config.bak-$backup_stamp"
        cp -a "$config" "$backup"
        sed -i "s/$placeholder/$expected/" "$config"
        echo "Updated $config; backup: $backup"
    else
        echo "Already configured: $config"
    fi
done

echo 'Restarting Wine game core to reload the gateway configuration.'
systemctl restart "$service"
sleep 5
systemctl is-active --quiet "$service"
echo 'Wine game core is active.'
ss -ltnp 'sport = :8400 or sport = :8902'

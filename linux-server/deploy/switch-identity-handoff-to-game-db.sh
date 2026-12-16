#!/bin/sh
set -eu
umask 077

service=identity-handoff.service
env_file=/etc/loltk/identity.env
options_file=/etc/loltk/identity-live.cnf
server_root=/opt/loltk/linux-server

if [ "$(id -u)" -ne 0 ]; then
    echo 'Run this script as root.' >&2
    exit 1
fi
if [ ! -f "$env_file" ]; then
    echo "Identity environment file is missing: $env_file" >&2
    exit 1
fi

if command -v mariadb >/dev/null 2>&1; then
    dbcli=$(command -v mariadb)
elif command -v mysql >/dev/null 2>&1; then
    dbcli=$(command -v mysql)
else
    echo 'Neither mariadb nor mysql client is installed.' >&2
    exit 1
fi
if ! command -v openssl >/dev/null 2>&1; then
    echo 'openssl is required to generate the database service password.' >&2
    exit 1
fi

db_query() {
    "$dbcli" --protocol=socket --user=root --batch --skip-column-names "$@"
}

account_table=$(db_query -e "SELECT COUNT(*) FROM information_schema.tables WHERE TABLE_SCHEMA='hp_account_head' AND TABLE_NAME='t_mall_account' AND TABLE_TYPE='BASE TABLE'")
login_view=$(db_query -e "SELECT COUNT(*) FROM information_schema.tables WHERE TABLE_SCHEMA='hp_game_head' AND TABLE_NAME='t_account' AND TABLE_TYPE='VIEW'")
login_procedure=$(db_query -e "SELECT COUNT(*) FROM information_schema.routines WHERE ROUTINE_SCHEMA='hp_game_head' AND ROUTINE_NAME='P_LOGINSERVER_CHECKACCOUNT2' AND ROUTINE_TYPE='PROCEDURE'")
mysql_socket=$(db_query -e 'SELECT @@socket')
if [ "$account_table" != 1 ] || [ "$login_view" != 1 ] || [ "$login_procedure" != 1 ]; then
    echo 'The live game database is missing its account table, login view, or login procedure; no configuration changed.' >&2
    exit 1
fi
case "$mysql_socket" in
    /*) ;;
    *) echo 'MariaDB returned an invalid Unix socket path; no configuration changed.' >&2; exit 1 ;;
esac
if [ ! -S "$mysql_socket" ]; then
    echo "MariaDB Unix socket is unavailable: $mysql_socket" >&2
    exit 1
fi

db_query -e 'SELECT 1 FROM hp_account_head.t_mall_account LIMIT 0'
db_query -e "CALL hp_game_head.P_LOGINSERVER_CHECKACCOUNT2('__tk_live_db_probe__','00000000000000000000000000000000','__tk_live_db_probe__')" >/dev/null

install -d -m 700 /etc/loltk
password=$(openssl rand -hex 32)
{
    printf "CREATE USER IF NOT EXISTS 'tk_ipa_identity'@'localhost' IDENTIFIED BY '%s';\n" "$password"
    printf "ALTER USER 'tk_ipa_identity'@'localhost' IDENTIFIED BY '%s';\n" "$password"
    printf "REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'tk_ipa_identity'@'localhost';\n"
    printf "GRANT SELECT, INSERT ON hp_account_head.t_mall_account TO 'tk_ipa_identity'@'localhost';\n"
    printf "GRANT EXECUTE ON PROCEDURE hp_game_head.P_LOGINSERVER_CHECKACCOUNT2 TO 'tk_ipa_identity'@'localhost';\n"
} | "$dbcli" --protocol=socket --user=root

options_tmp=$(mktemp /etc/loltk/identity-live.cnf.XXXXXX)
{
    printf '[client]\n'
    printf 'user=tk_ipa_identity\n'
    printf 'password=%s\n' "$password"
} > "$options_tmp"
chmod 600 "$options_tmp"
mv -f "$options_tmp" "$options_file"
unset password

"$dbcli" --defaults-extra-file="$options_file" --protocol=socket --socket="$mysql_socket" --batch --skip-column-names \
    -e 'SELECT 1 FROM hp_account_head.t_mall_account LIMIT 0' >/dev/null
"$dbcli" --defaults-extra-file="$options_file" --protocol=socket --socket="$mysql_socket" --batch --skip-column-names \
    -e "CALL hp_game_head.P_LOGINSERVER_CHECKACCOUNT2('__tk_live_db_probe__','00000000000000000000000000000000','__tk_live_db_probe__')" >/dev/null

center_type=$(sed -n 's/^TK_CENTER_TYPE=//p' "$env_file" | tail -n 1)
center_type=${center_type:-a4399}
case "$center_type" in
    ''|*[!A-Za-z0-9_.-]*)
        echo 'Unexpected TK_CENTER_TYPE value; database account was configured, but identity settings were not changed.' >&2
        exit 1
        ;;
esac

stamp=$(date -u +%Y%m%dT%H%M%SZ)
env_backup="$env_file.bak-game-db-$stamp"
cp -a "$env_file" "$env_backup"
cat > "$env_file" <<EOF
TK_MYSQL_MODE=game-db
TK_MYSQL_OPTIONS=$options_file
TK_MYSQL_SOCKET=$mysql_socket
TK_CENTER_TYPE=$center_type
EOF
chmod 600 "$env_file"

if ! systemctl restart "$service" || ! systemctl is-active --quiet "$service"; then
    cp -a "$env_backup" "$env_file"
    systemctl restart "$service" || true
    echo "Could not start $service with the live game database; restored $env_backup." >&2
    exit 1
fi

sh "$server_root/deploy/enable-identity-handoff-caddy.sh"
if [ -f /opt/loltk/public/server_apk.xml ]; then
    sh "$server_root/deploy/enable-public-http-handoff-caddy.sh"
fi

echo 'IDENTITY_AND_GAME_DATABASE_MATCH'
echo 'Registration and login handoff now use the live MariaDB Unix socket and game account database.'
echo "Saved previous identity settings: $env_backup"
echo 'No existing account rows or player data were changed.'

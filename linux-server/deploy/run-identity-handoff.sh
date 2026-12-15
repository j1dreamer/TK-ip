#!/bin/sh
set -eu

: "${TK_MYSQL_CONTAINER:?Set TK_MYSQL_CONTAINER in the protected environment file}"
: "${TK_MYSQL_OPTIONS:?Set TK_MYSQL_OPTIONS in the protected environment file}"

container_pid=$(docker inspect --format '{{.State.Pid}}' "$TK_MYSQL_CONTAINER")
case "$container_pid" in
    ''|0|*[!0-9]*)
        echo "MySQL container is not running: $TK_MYSQL_CONTAINER" >&2
        exit 1
        ;;
esac

container_socket=${TK_MYSQL_SOCKET_IN_CONTAINER:-/tmp/mysql.sock}
case "$container_socket" in
    /*) ;;
    *) echo 'TK_MYSQL_SOCKET_IN_CONTAINER must be an absolute path' >&2; exit 1 ;;
esac
mysql_socket="/proc/$container_pid/root$container_socket"
if [ ! -S "$mysql_socket" ]; then
    echo "MySQL socket is unavailable: $mysql_socket" >&2
    exit 1
fi

center_type=${TK_CENTER_TYPE:-a4399}
exec /usr/bin/python3 -m identity.service \
    --backend legacy-mysql-test \
    --mysql-options "$TK_MYSQL_OPTIONS" \
    --mysql-socket "$mysql_socket" \
    --enable-game-proxy \
    --allow-center-type "$center_type" \
    --http --host 127.0.0.1 --port 8444

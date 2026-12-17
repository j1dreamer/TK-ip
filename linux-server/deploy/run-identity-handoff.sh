#!/bin/sh
set -eu

: "${TK_MYSQL_OPTIONS:?Set TK_MYSQL_OPTIONS in the protected environment file}"

mysql_mode=${TK_MYSQL_MODE:-container}
case "$mysql_mode" in
    container)
        : "${TK_MYSQL_CONTAINER:?Set TK_MYSQL_CONTAINER in the protected environment file}"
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
        ;;
    game-db)
        if [ -n "${TK_MYSQL_CONTAINER:-}" ]; then
            echo 'Remove TK_MYSQL_CONTAINER when TK_MYSQL_MODE=game-db.' >&2
            exit 1
        fi
        if [ ! -f "$TK_MYSQL_OPTIONS" ]; then
            echo "MySQL options file is missing: $TK_MYSQL_OPTIONS" >&2
            exit 1
        fi
        if [ -n "${TK_MYSQL_SOCKET:-}" ] && [ ! -S "$TK_MYSQL_SOCKET" ]; then
            echo "MySQL socket is unavailable: $TK_MYSQL_SOCKET" >&2
            exit 1
        fi
        ;;
    *)
        echo "Unsupported TK_MYSQL_MODE: $mysql_mode" >&2
        exit 1
        ;;
esac

center_type=${TK_CENTER_TYPE:-a4399}
set -- --backend legacy-mysql-test \
    --mysql-options "$TK_MYSQL_OPTIONS" \
    --enable-game-proxy \
    --allow-center-type "$center_type" \
    --http --host 127.0.0.1 --port 8444
if [ "$mysql_mode" = container ]; then
    set -- "$@" --mysql-socket "$mysql_socket"
elif [ -n "${TK_MYSQL_SOCKET:-}" ]; then
    set -- "$@" --mysql-socket "$TK_MYSQL_SOCKET"
fi
exec /usr/bin/python3 -m identity.service "$@"

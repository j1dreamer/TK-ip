#!/usr/bin/env bash
set -Eeuo pipefail

# Start only against a separately prepared recovery copy. This script never
# creates, copies, removes, or overwrites datadir contents.
if [[ $# -lt 2 || $# -gt 3 ]]; then
  echo "Usage: $0 /absolute/path/to/recovery-copy container-name [mysql-client.cnf]" >&2
  exit 2
fi

datadir=$(realpath -e -- "$1")
name=$2
image='mysql:5.5.62'

if [[ ! -d "$datadir" || -L "$1" ]]; then
  echo "Datadir must be an existing real directory (not a symlink)." >&2
  exit 2
fi
if [[ "$datadir" == / || "$datadir" == /var/lib/mysql ]]; then
  echo "Refusing unsafe datadir path: $datadir" >&2
  exit 2
fi
if [[ ! -f "$datadir/ibdata1" || ! -d "$datadir/mysql" ]]; then
  echo "Expected shared InnoDB tablespace and mysql system schema are missing." >&2
  exit 2
fi
if [[ ! "$name" =~ ^[a-zA-Z0-9][a-zA-Z0-9_.-]*$ ]]; then
  echo "Container name may contain only letters, numbers, dot, underscore, hyphen." >&2
  exit 2
fi
if docker container inspect "$name" >/dev/null 2>&1; then
  echo "Container '$name' already exists; refusing to replace it." >&2
  exit 2
fi

secret_mount=()
if [[ $# -eq 3 ]]; then
  credentials=$(realpath -e -- "$3")
  if [[ ! -f "$credentials" || -L "$3" ]]; then
    echo "Credentials must be an existing regular file (not a symlink)." >&2
    exit 2
  fi
  permissions=$(stat -c '%a' "$credentials")
  if (( (8#$permissions & 077) != 0 )); then
    echo "Credentials file must have mode 600 or stricter." >&2
    exit 2
  fi
  secret_mount=(--mount "type=bind,source=$credentials,target=/run/secrets/mysql-client.cnf,readonly")
fi

echo "Starting $image against recovery copy: $datadir"
echo "No TCP port is published. Docker network mode is none."
echo "MySQL can modify this recovery copy during startup; the source must remain elsewhere untouched."
exec docker run --name "$name" --network none --init \
  --mount "type=bind,source=$datadir,target=/var/lib/mysql" \
  "${secret_mount[@]}" \
  "$image" --skip-networking --socket=/var/run/mysqld/mysqld.sock \
  --lower_case_table_names=1

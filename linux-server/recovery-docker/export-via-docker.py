#!/usr/bin/env python3
"""Export the legacy schemas through mysqldump inside an isolated container."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

SCHEMAS = ('hp_account_head', 'hp_game_head', 'hp_gm_head', 'hp_log_head')
CONTAINER_CREDENTIALS = '/run/secrets/mysql-client.cnf'
SOCKET = '/var/run/mysqld/mysqld.sock'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--container', required=True, help='running isolated MySQL container')
    parser.add_argument('--defaults-file', required=True, type=Path,
                        help='host path to the credential file mounted read-only at startup')
    parser.add_argument('--output', required=True, type=Path, help='new SQL output file')
    args = parser.parse_args()
    if not args.defaults_file.is_file():
        parser.error('defaults file does not exist')
    if args.defaults_file.stat().st_mode & 0o077:
        parser.error('defaults file must not be readable or writable by group/others')
    try:
        inspected = subprocess.run(['docker', 'inspect', args.container], check=True,
                                    stdout=subprocess.PIPE, text=True)
        config = json.loads(inspected.stdout)[0]
    except (OSError, subprocess.CalledProcessError, IndexError, ValueError) as error:
        parser.error(f'could not inspect container: {error}')
    if config.get('State', {}).get('Status') != 'running':
        parser.error('container is not running')
    host_config = config.get('HostConfig', {})
    if host_config.get('NetworkMode') != 'none' or host_config.get('PortBindings'):
        parser.error('container must have network mode none and no published ports')
    expected_credentials = str(args.defaults_file.resolve())
    mounts = [mount for mount in config.get('Mounts', [])
              if mount.get('Destination') == CONTAINER_CREDENTIALS]
    if (len(mounts) != 1 or mounts[0].get('Type') != 'bind'
            or mounts[0].get('RW') is not False
            or mounts[0].get('Source') != expected_credentials):
        parser.error('container must have the specified credential file mounted read-only')
    try:
        fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        parser.error('output already exists')

    command = ['docker', 'exec', args.container, 'mysqldump',
               f'--defaults-extra-file={CONTAINER_CREDENTIALS}',
               '--protocol=socket', f'--socket={SOCKET}', '--routines', '--triggers',
               '--events', '--hex-blob', '--databases', *SCHEMAS]
    try:
        with os.fdopen(fd, 'wb') as output:
            subprocess.run(command, stdout=output, check=True)
    except BaseException:
        args.output.unlink(missing_ok=True)
        raise
    print(f'Export written to {args.output}; verify restoration on an isolated database.')


if __name__ == '__main__':
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        print(f'Export failed: {error}', file=sys.stderr)
        sys.exit(1)

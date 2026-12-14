#!/usr/bin/env python3
"""Export legacy schemas from an operator-provided MySQL instance via socket."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

SCHEMAS = ('hp_account_head', 'hp_game_head', 'hp_gm_head', 'hp_log_head')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--socket', required=True, help='socket of an isolated compatible MySQL instance')
    parser.add_argument('--defaults-file', required=True, type=Path, help='private MySQL option file with credentials')
    parser.add_argument('--output', required=True, type=Path, help='new SQL output file')
    parser.add_argument('--mysqldump', default='mysqldump', help='path to a compatible mysqldump')
    args = parser.parse_args()
    if os.name != 'posix':
        parser.error('this export helper requires Linux/POSIX')
    if not args.defaults_file.is_file():
        parser.error('defaults file does not exist')
    if args.defaults_file.stat().st_mode & 0o077:
        parser.error('defaults file must not be readable or writable by group/others')
    executable = shutil.which(args.mysqldump)
    if not executable:
        parser.error('mysqldump executable not found')
    command = [executable, f'--defaults-extra-file={args.defaults_file.resolve()}',
               '--protocol=socket', f'--socket={args.socket}', '--routines', '--triggers',
               '--events', '--hex-blob', '--databases', *SCHEMAS]
    try:
        # Exclusive creation prevents overwriting an earlier export. Restrict access
        # because account data and password hashes may be present in the dump.
        fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        parser.error('output already exists')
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

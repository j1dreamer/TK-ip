#!/usr/bin/env python3
"""Create a private, no-overwrite copy of a stopped MySQL datadir."""
import argparse
import os
import shutil
import stat
import sys
from pathlib import Path


def copy_tree(source_fd, destination_fd, display):
    for name in sorted(os.listdir(source_fd)):
        info = os.stat(name, dir_fd=source_fd, follow_symlinks=False)
        if stat.S_ISDIR(info.st_mode):
            os.mkdir(name, 0o700, dir_fd=destination_fd)
            child_src = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                                dir_fd=source_fd)
            child_dst = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                                dir_fd=destination_fd)
            try:
                copy_tree(child_src, child_dst, f'{display}/{name}')
            finally:
                os.close(child_src)
                os.close(child_dst)
        elif stat.S_ISREG(info.st_mode):
            src = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=source_fd)
            try:
                current = os.fstat(src)
                if not stat.S_ISREG(current.st_mode) or current.st_ino != info.st_ino:
                    raise RuntimeError(f'{display}/{name} changed during copy')
                dst = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                              0o600, dir_fd=destination_fd)
                with os.fdopen(dst, 'wb') as output, os.fdopen(os.dup(src), 'rb') as input_file:
                    shutil.copyfileobj(input_file, output, 1024 * 1024)
            finally:
                os.close(src)
        else:
            raise RuntimeError(f'refusing symlink or special file: {display}/{name}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='existing, stopped MySQL datadir')
    parser.add_argument('destination', type=Path, help='new directory for the recovery copy')
    args = parser.parse_args()
    if os.name != 'posix' or not hasattr(os, 'O_NOFOLLOW'):
        parser.error('this helper requires Linux/POSIX O_NOFOLLOW support')
    try:
        source_lstat = args.source.lstat()
        if not stat.S_ISDIR(source_lstat.st_mode):
            parser.error('source must be a directory, not a symlink')
        source = args.source.resolve(strict=True)
        destination = args.destination.absolute()
        if source == destination.resolve(strict=False) or source in destination.resolve(strict=False).parents:
            parser.error('destination must not be inside the source datadir')
        source_fd = os.open(source, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        os.mkdir(destination, 0o700)
        destination_fd = os.open(destination, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            copy_tree(source_fd, destination_fd, str(source))
        finally:
            os.close(source_fd)
            os.close(destination_fd)
    except FileExistsError:
        parser.error('destination already exists; refusing to overwrite')
    except (OSError, RuntimeError) as error:
        print(f'Copy incomplete; destination may contain partial data: {error}', file=sys.stderr)
        return 1
    print(f'Private datadir copy created at {destination}; verify it before startup.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

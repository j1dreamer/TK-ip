#!/usr/bin/env python3
"""Create unsigned client packages with a new server-list URL."""
import argparse
import plistlib
import re
import struct
import sys
import urllib.parse
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

IOS_AUTH_ORIGINAL = b'http://163.223.210.52/loginproxy/auth.php'


def patch_ios_auth(binary: bytes, auth: bytes) -> bytes:
    """Replace the known literal and update its Mach-O CFString length."""
    if not isinstance(auth, bytes) or not 1 <= len(auth) <= len(IOS_AUTH_ORIGINAL) or b'\0' in auth:
        raise ValueError('invalid in-place authentication string')
    needle = IOS_AUTH_ORIGINAL + b'\0'
    if binary.count(needle) != 1:
        raise ValueError('expected one known, NUL-terminated IPA authentication URL')
    if len(binary) < 32 or struct.unpack_from('<I', binary)[0] != 0xfeedfacf:
        raise ValueError('expected a thin 64-bit little-endian Mach-O executable')
    literal_offset = binary.index(needle)
    command_count, command_bytes = struct.unpack_from('<II', binary, 16)
    command_end = 32 + command_bytes
    if command_count > 4096 or command_end > len(binary):
        raise ValueError('invalid Mach-O load commands')
    segments = []
    cfstrings = []
    cursor = 32
    for _ in range(command_count):
        if cursor + 8 > command_end:
            raise ValueError('truncated Mach-O load command')
        kind, size = struct.unpack_from('<II', binary, cursor)
        if size < 8 or cursor + size > command_end:
            raise ValueError('invalid Mach-O load command size')
        if kind == 0x19:
            if size < 72:
                raise ValueError('truncated Mach-O segment')
            vmaddr, _, fileoff, filesize = struct.unpack_from('<QQQQ', binary, cursor + 24)
            nsects, = struct.unpack_from('<I', binary, cursor + 64)
            if nsects > (size - 72) // 80:
                raise ValueError('invalid Mach-O sections')
            segments.append((vmaddr, fileoff, filesize))
            for index in range(nsects):
                section = cursor + 72 + 80 * index
                name = binary[section:section + 16].rstrip(b'\0')
                _, section_size, section_offset = struct.unpack_from('<QQI', binary, section + 32)
                if name == b'__cfstring':
                    if section_offset + section_size > len(binary) or section_size % 32:
                        raise ValueError('invalid CFString section')
                    cfstrings.append((section_offset, section_size))
        cursor += size
    matches = [vm + literal_offset - offset for vm, offset, size in segments if offset <= literal_offset < offset + size]
    if len(matches) != 1:
        raise ValueError('cannot map authentication string to one Mach-O segment')
    literal_address = matches[0]
    records = []
    for offset, size in cfstrings:
        for record in range(offset, offset + size, 32):
            pointer, length = struct.unpack_from('<QQ', binary, record + 16)
            if pointer == literal_address:
                if length != len(IOS_AUTH_ORIGINAL):
                    raise ValueError('unexpected CFString length')
                flags, = struct.unpack_from('<Q', binary, record + 8)
                if flags != 0x7c8:
                    raise ValueError('unexpected CFString representation')
                records.append(record)
    if len(records) != 1:
        raise ValueError('expected exactly one matching authentication CFString')
    patched = bytearray(binary)
    patched[literal_offset:literal_offset + len(needle)] = auth + b'\0' * (len(needle) - len(auth))
    struct.pack_into('<Q', patched, records[0] + 24, len(auth))
    return bytes(patched)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("url", help="HTTP(S) URL of the server-list endpoint")
    parser.add_argument('--ios-auth-url', help='replacement for the hard-coded IPA authentication URL')
    args = parser.parse_args()
    parsed = urllib.parse.urlsplit(args.url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or any(c in args.url for c in ';"\'<> \r\n'):
        parser.error("URL must be an HTTP(S) URL without spaces, semicolons or XML delimiters")
    if args.source.resolve() == args.output.resolve() or args.output.exists():
        parser.error("output must be a new file distinct from the source")
    suffix = args.source.suffix.lower()
    if suffix not in (".apk", ".ipa") or args.output.suffix.lower() != suffix:
        parser.error("source and output must have matching .apk or .ipa extensions")
    if suffix == '.ipa' and not args.ios_auth_url:
        parser.error('IPA requires --ios-auth-url because the executable contains a separate authentication URL')
    if suffix == '.apk' and args.ios_auth_url:
        parser.error('--ios-auth-url is only supported for IPA')

    with zipfile.ZipFile(args.source) as src:
        names = src.namelist()
        targets = [n for n in names if (n == "assets/thinclient.xml" if suffix == ".apk" else re.fullmatch(r"Payload/[^/]+\.app/thinclient\.xml", n))]
        if len(targets) != 1 or len(names) != len(set(names)):
            raise ValueError("Expected exactly one thinclient.xml and no duplicate ZIP entries")
        target = targets[0]
        original = src.read(target)
        replacement = b"game_server_list=" + escape(args.url).encode("utf-8")
        modified, count = re.subn(rb"game_server_list=[^;\"\s]+", lambda _: replacement, original)
        if count != 1:
            raise ValueError("Expected exactly one game_server_list value")
        binary_name = None
        patched_binary = None
        if suffix == '.ipa':
            auth = urllib.parse.urlsplit(args.ios_auth_url)
            if auth.scheme not in ('http', 'https') or not auth.hostname or auth.username or auth.password or auth.query or auth.fragment or '?' in args.ios_auth_url or '#' in args.ios_auth_url or any(ord(c) < 33 or ord(c) > 126 for c in args.ios_auth_url):
                raise ValueError('authentication URL must be ASCII HTTP(S) without whitespace, credentials, query or fragment')
            auth_bytes = args.ios_auth_url.encode('ascii')
            if len(auth_bytes) > len(IOS_AUTH_ORIGINAL):
                raise ValueError(f'authentication URL exceeds the in-place limit of {len(IOS_AUTH_ORIGINAL)} bytes')
            app_dir = target.rsplit('/', 1)[0]
            plist = plistlib.loads(src.read(app_dir + '/Info.plist'))
            executable = plist.get('CFBundleExecutable')
            if not isinstance(executable, str) or '/' in executable or '\\' in executable:
                raise ValueError('invalid app executable name')
            binary_name = app_dir + '/' + executable
            binary = src.read(binary_name)
            patched_binary = patch_ios_auth(binary, auth_bytes)
        created = False
        try:
            with args.output.open('xb') as output:
              created = True
              with zipfile.ZipFile(output, "w") as dst:
                dst.comment = src.comment
                for item in src.infolist():
                    upper = item.filename.upper()
                    if suffix == ".apk" and upper.startswith("META-INF/") and (upper.endswith((".SF", ".RSA", ".DSA", ".EC")) or upper == "META-INF/MANIFEST.MF"):
                        continue
                    if suffix == ".ipa" and ("/_CodeSignature/" in item.filename or item.filename.endswith("/embedded.mobileprovision")):
                        continue
                    with src.open(item) as source, dst.open(item, "w") as destination:
                        if item.filename == target:
                            destination.write(modified)
                        elif item.filename == binary_name:
                            destination.write(patched_binary)
                        else:
                            while chunk := source.read(1024 * 1024):
                                destination.write(chunk)
        except BaseException:
            if created:
                args.output.unlink(missing_ok=True)
            raise
    print(f"Created unsigned {suffix.upper()[1:]}: {args.output}")
    print("The package needs appropriate signing before installation. Server compatibility is not established.")
    if suffix == '.apk':
        print('APK login/billing SDK endpoints may still point to third-party services; they were not modified.')


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, zipfile.BadZipFile) as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)

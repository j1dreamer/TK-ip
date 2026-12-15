#!/usr/bin/env python3
"""Locate and disassemble iOS v14 DATAOK symbols from the supplied IPA.

Static analysis only. This reports symbols and instructions; it does not run
the app or claim that a DATAOK packet was accepted at runtime.
"""
from __future__ import annotations

import argparse
import hashlib
import plistlib
import struct
import sys
import zipfile
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(WORKSPACE / "analysis-deps"))
from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs  # noqa: E402

EXPECTED_SHA256 = "10af693413aac7792e6498ad2673a742bfd0c77135ba8887dce6ef1685638550"
TERMS = ("PLAYER_DATAOK", "OnSmDataOk", "DataOk")


def read_executable(path: Path) -> bytes:
    if path.is_dir():
        info = plistlib.loads((path / "Info.plist").read_bytes())
        return (path / info["CFBundleExecutable"]).read_bytes()
    if path.suffix.lower() == ".ipa":
        with zipfile.ZipFile(path) as archive:
            plist_names = [name for name in archive.namelist()
                           if name.startswith("Payload/") and name.endswith(".app/Info.plist")]
            if len(plist_names) != 1:
                raise ValueError("expected exactly one Payload app Info.plist")
            plist_name = plist_names[0]
            bundle = plist_name.rsplit("/", 1)[0]
            info = plistlib.loads(archive.read(plist_name))
            return archive.read(f"{bundle}/{info['CFBundleExecutable']}")
    return path.read_bytes()


def mach_segments_and_symbols(data: bytes):
    if len(data) < 32 or struct.unpack_from("<I", data)[0] != 0xFEEDFACF:
        raise ValueError("expected a thin 64-bit Mach-O executable")
    ncmds = struct.unpack_from("<I", data, 16)[0]
    pos = 32
    segments = []
    symtab = None
    for _ in range(ncmds):
        command, command_size = struct.unpack_from("<II", data, pos)
        if command_size < 8 or pos + command_size > len(data):
            raise ValueError("invalid Mach-O load command")
        if command == 0x19:  # LC_SEGMENT_64
            name = data[pos + 8:pos + 24].split(b"\0", 1)[0].decode("ascii", "replace")
            vmaddr, vmsize, fileoff, filesize = struct.unpack_from("<QQQQ", data, pos + 24)
            segments.append((name, vmaddr, vmsize, fileoff, filesize))
        elif command == 0x2:  # LC_SYMTAB
            symtab = struct.unpack_from("<IIII", data, pos + 8)
        pos += command_size
    if symtab is None:
        raise ValueError("Mach-O has no LC_SYMTAB")
    symoff, nsyms, stroff, strsize = symtab
    strings = data[stroff:stroff + strsize]
    symbols = []
    for index in range(nsyms):
        string_index, n_type, section, desc, value = struct.unpack_from("<IBBHQ", data, symoff + index * 16)
        if string_index >= len(strings):
            continue
        end = strings.find(b"\0", string_index)
        if end < 0:
            continue
        name = strings[string_index:end].decode("utf-8", "replace")
        if name and value:
            symbols.append((name, value, n_type, section, desc))
    return segments, symbols


def file_offset(segments, address: int) -> int:
    for _name, vmaddr, _vmsize, fileoff, filesize in segments:
        if vmaddr <= address < vmaddr + filesize:
            return fileoff + address - vmaddr
    raise ValueError(f"unmapped Mach-O address {address:#x}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path, help="supplied IPA, extracted executable, or .app")
    args = parser.parse_args()
    data = read_executable(args.executable)
    digest = hashlib.sha256(data).hexdigest()
    if digest != EXPECTED_SHA256:
        raise SystemExit(f"unexpected IPA executable SHA-256: {digest}")
    segments, symbols = mach_segments_and_symbols(data)
    matches = list({(item[0], item[1]): item for item in symbols
                    if any(term in item[0] for term in TERMS)}.values())
    if not matches:
        raise SystemExit("no DATAOK-related symbols found")

    print(f"IPA executable SHA-256: {digest}")
    for name, address, n_type, section, _desc in matches:
        print(f"symbol {address:#x} type={n_type:#x} section={section}: {name}")

    selected = [item for item in matches if "OnSmDataOk" in item[0] or "PLAYER_DATAOK7process" in item[0]]
    engine = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    for name, address, _n_type, _section, _desc in selected:
        if "OnSmDataOk" in name:
            address += 0x130  # Focus on the callback's later state and completion paths.
            span = 0x200
            limit = 80
        else:
            span = 0x180
            limit = 48
        offset = file_offset(segments, address)
        print(f"\n--- {name} at {address:#x} ---")
        for index, ins in enumerate(engine.disasm(data[offset:offset + span], address)):
            if index >= limit:
                print(f"... truncated after {limit} instructions")
                break
            print(f"{ins.address:#x}: {ins.mnemonic:8} {ins.op_str}")


if __name__ == "__main__":
    main()

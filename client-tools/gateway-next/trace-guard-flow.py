#!/usr/bin/env python3
"""Trace the iOS v14 guard request, receive registration, and callback.

Static analysis only. Pass the supplied IPA, its extracted arm64 executable,
or an extracted .app directory. Capstone is loaded from ../analysis-deps.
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
CALLBACK = 0x100038AA8
GUARD_PROCESS = 0x1000476AC
WRONG_GUARD_PROCESS = 0x100047828
LOGIN_EVENT_PROCESS = 0x10012A620
PLAYER_LOGIN = 0x1001333A8
SET_ONLINE_CLIENT = 0x1000DA2AC
SEND_GUARD_PASSWORD = 0x1000DA034
GUARD_VTABLE = 0x1004EC280
LOGIN_EVENT_VTABLE = 0x1004F1E00


def read_executable(path: Path) -> bytes:
    if path.is_dir():
        info = plistlib.loads((path / "Info.plist").read_bytes())
        return (path / info["CFBundleExecutable"]).read_bytes()
    if path.suffix.lower() == ".ipa":
        with zipfile.ZipFile(path) as archive:
            candidates = [name for name in archive.namelist()
                          if name.startswith("Payload/") and name.endswith(".app/Info.plist")]
            if len(candidates) != 1:
                raise ValueError("expected exactly one Payload app Info.plist")
            info_name = candidates[0]
            bundle = info_name.rsplit("/", 1)[0]
            info = plistlib.loads(archive.read(info_name))
            return archive.read(f"{bundle}/{info['CFBundleExecutable']}")
    return path.read_bytes()


def parse_segments(data: bytes) -> list[tuple[int, int, int, int]]:
    if len(data) < 32 or struct.unpack_from("<I", data)[0] != 0xFEEDFACF:
        raise ValueError("expected a thin 64-bit Mach-O executable")
    ncmds = struct.unpack_from("<I", data, 16)[0]
    pos = 32
    segments = []
    for _ in range(ncmds):
        if pos + 8 > len(data):
            raise ValueError("truncated Mach-O load command")
        command, command_size = struct.unpack_from("<II", data, pos)
        if command_size < 8 or pos + command_size > len(data):
            raise ValueError("invalid Mach-O load command size")
        if command == 0x19:  # LC_SEGMENT_64
            vmaddr, _vmsize, fileoff, filesize = struct.unpack_from("<QQQQ", data, pos + 24)
            segments.append((vmaddr, fileoff, filesize, command_size))
        pos += command_size
    return segments


def file_offset(segments: list[tuple[int, int, int, int]], address: int) -> int:
    for vmaddr, offset, size, _command_size in segments:
        if vmaddr <= address < vmaddr + size:
            return offset + address - vmaddr
    raise ValueError(f"unmapped Mach-O address {address:#x}")


def disassemble(data: bytes, segments, address: int, size: int):
    start = file_offset(segments, address)
    engine = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    return list(engine.disasm(data[start:start + size], address))


def instruction_at(instructions, address: int):
    for instruction in instructions:
        if instruction.address == address:
            return instruction
    raise ValueError(f"instruction not found at {address:#x}")


def show(instructions, addresses):
    for address in addresses:
        instruction = instruction_at(instructions, address)
        print(f"{instruction.address:#x}: {instruction.mnemonic} {instruction.op_str}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path,
                        help="the supplied IPA, extracted arm64 executable, or .app directory")
    args = parser.parse_args()
    data = read_executable(args.executable)
    digest = hashlib.sha256(data).hexdigest()
    if digest != EXPECTED_SHA256:
        raise SystemExit(f"unexpected IPA executable SHA-256: {digest}")
    segments = parse_segments(data)

    print(f"IPA executable SHA-256: {digest}")
    print("Incoming guard receiver / callback:")
    process = disassemble(data, segments, GUARD_PROCESS, 0x150)
    show(process, [0x1000476AC, 0x100047764, 0x10004778C])
    registration = disassemble(data, segments, 0x100048AEC, 0x10)
    show(registration, [0x100048AEC, 0x100048AF4])
    table_offset = file_offset(segments, GUARD_VTABLE)
    process_target = struct.unpack_from("<Q", data, table_offset)[0]
    if process_target != GUARD_PROCESS:
        raise SystemExit(f"guard receiver vtable mismatch: {process_target:#x}")
    print(f"registration constructor 0x100048af4 sets ID 0x26; vtable target: {process_target:#x}")
    wrong_registration = disassemble(data, segments, 0x100048B18, 0x10)
    show(wrong_registration, [0x100048B18, 0x100048B20])
    wrong_vtable = file_offset(segments, 0x1004EC2B0)
    wrong_target = struct.unpack_from("<Q", data, wrong_vtable)[0]
    if wrong_target != WRONG_GUARD_PROCESS:
        raise SystemExit(f"wrong-guard receiver vtable mismatch: {wrong_target:#x}")
    wrong_process = disassemble(data, segments, WRONG_GUARD_PROCESS, 0x110)
    show(wrong_process, [0x100047828, 0x10004792C])
    print(f"wrong-guard registration sets ID 0x29; vtable target: {wrong_target:#x}")

    login_registration = disassemble(data, segments, 0x100132524, 0x10)
    show(login_registration, [0x100132524, 0x10013252C])
    login_vtable = file_offset(segments, LOGIN_EVENT_VTABLE)
    login_target = struct.unpack_from("<Q", data, login_vtable)[0]
    if login_target != LOGIN_EVENT_PROCESS:
        raise SystemExit(f"player-login receiver vtable mismatch: {login_target:#x}")
    login_process = disassemble(data, segments, LOGIN_EVENT_PROCESS, 0x150)
    show(login_process, [0x10012A620, 0x10012A700, 0x10012A718])
    print(f"login event registration sets ID 0x01; vtable target: {login_target:#x}")

    print("incoming player-login event -> outgoing guard request:")
    login = disassemble(data, segments, PLAYER_LOGIN, 0x90)
    show(login, [0x1001333D8, 0x1001333DC, 0x1001333F8, 0x100133430])
    online = disassemble(data, segments, SET_ONLINE_CLIENT, 0xD8)
    show(online, [0x1000DA2AC, 0x1000DA348, 0x1000DA350])

    request = disassemble(data, segments, SEND_GUARD_PASSWORD, 0x148)
    show(request, [0x1000DA07C, 0x1000DA08C, 0x1000DA090,
                   0x1000DA124, 0x1000DA150])
    tail = disassemble(data, segments, 0x1000DA154, 0x28)
    show(tail, [0x1000DA158, 0x1000DA170])

    print("guard reply callback reads:")
    callback = disassemble(data, segments, CALLBACK, 0x54)
    show(callback, [0x100038AB8, 0x100038AD0, 0x100038AD4, 0x100038AE8, 0x100038AEC])
    wrong_callback = disassemble(data, segments, 0x100038B00, 0x24)
    show(wrong_callback, [0x100038B08, 0x100038B0C, 0x100038B14])
    print("Static trace does not recover the meanings of the reply fields.")


if __name__ == "__main__":
    main()

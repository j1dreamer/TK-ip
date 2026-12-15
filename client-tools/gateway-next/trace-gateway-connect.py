#!/usr/bin/env python3
"""Inspect the legacy gateway's ID-0xda connect procedurer vtable.

Static Capstone analysis of the exact gateway binary identified in
PROTOCOL_NEXT.md. The scan does not execute the Windows server.
"""
from __future__ import annotations

import hashlib
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "analysis-deps"))
from capstone import CS_ARCH_X86, CS_MODE_32, Cs  # noqa: E402

IMAGE = ROOT / "TTYXServer/Server/bin/hp_servergateway.exe"
EXPECTED_SHA256 = "c833a300598f648b798a26fe9a838ac0797f77957521564d965fb2c1584334f3"
VTABLE = 0x40E500  # GMC2GW_PLAYER_CONNECT, registration ID 218 / 0xda.


def image_info(data: bytes):
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    image_base = struct.unpack_from("<I", data, pe + 24 + 28)[0]
    section_count = struct.unpack_from("<H", data, pe + 6)[0]
    optional_size = struct.unpack_from("<H", data, pe + 20)[0]
    sections = []
    for index in range(section_count):
        pos = pe + 24 + optional_size + index * 40
        name = data[pos:pos + 8].split(b"\0", 1)[0].decode("ascii", "replace")
        virtual_size, rva, raw_size, raw = struct.unpack_from("<IIII", data, pos + 8)
        sections.append((rva, max(virtual_size, raw_size), raw_size, raw, name))

    def file_offset(address: int) -> int:
        rva = address - image_base
        for start, span, raw_size, raw, _name in sections:
            if start <= rva < start + min(span, raw_size):
                return raw + rva - start
        raise ValueError(f"unmapped PE address {address:#x}")

    return image_base, sections, file_offset


def main() -> None:
    data = IMAGE.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != EXPECTED_SHA256:
        raise SystemExit(f"unexpected gateway SHA-256: {digest}")
    _base, _sections, file_offset = image_info(data)
    vtable_offset = file_offset(VTABLE)
    procedure = struct.unpack_from("<I", data, vtable_offset)[0]
    print(f"gateway SHA-256: {digest}")
    print(f"ID 0xda vtable: {VTABLE:#x}")
    print(f"first procedure pointer: {procedure:#x}")

    engine = Cs(CS_ARCH_X86, CS_MODE_32)
    offset = file_offset(procedure)
    print(f"\n--- procedure at {procedure:#x} ---")
    for ins in engine.disasm(data[offset:offset + 0x100], procedure):
        print(f"{ins.address:08x}: {ins.mnemonic:8} {ins.op_str}")
    for address in (0x4088F0, 0x402FE0, 0x402B60, 0x402180, 0x4034E0):
        offset = file_offset(address)
        print(f"\n--- helper at {address:#x} ---")
        for ins in engine.disasm(data[offset:offset + 0x100], address):
            print(f"{ins.address:08x}: {ins.mnemonic:8} {ins.op_str}")
    for object_address in (0x412C10, 0x412C18):
        vtable = struct.unpack_from("<I", data, file_offset(object_address))[0]
        procedure = struct.unpack_from("<I", data, file_offset(vtable))[0]
        offset = file_offset(procedure)
        print(f"\n--- registered object {object_address:#x}, vtable {vtable:#x}, first procedure {procedure:#x} ---")
        for ins in engine.disasm(data[offset:offset + 0x100], procedure):
            print(f"{ins.address:08x}: {ins.mnemonic:8} {ins.op_str}")


if __name__ == "__main__":
    main()

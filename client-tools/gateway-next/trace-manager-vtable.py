#!/usr/bin/env python3
"""Disassemble slots from a vtable in the matching legacy manager PE."""
from __future__ import annotations

import argparse
import hashlib
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "analysis-deps"))
from capstone import CS_ARCH_X86, CS_MODE_32, Cs  # noqa: E402

IMAGE = ROOT / "TTYXServer/Server/bin/hp_servermanager.exe"
EXPECTED_SHA256 = "4a067fe3ce2bd005e180167a29ea6aeccbca5b337f8d3c290bc69072532c0b5f"


def file_offset(data: bytes, address: int) -> int:
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    image_base = struct.unpack_from("<I", data, pe + 24 + 28)[0]
    count = struct.unpack_from("<H", data, pe + 6)[0]
    optional_size = struct.unpack_from("<H", data, pe + 20)[0]
    rva = address - image_base
    for index in range(count):
        pos = pe + 24 + optional_size + index * 40
        virtual_size, section_rva, raw_size, raw = struct.unpack_from("<IIII", data, pos + 8)
        if section_rva <= rva < section_rva + min(max(virtual_size, raw_size), raw_size):
            return raw + rva - section_rva
    raise ValueError(f"unmapped manager address {address:#x}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vtable", required=True, type=lambda value: int(value, 0))
    parser.add_argument("--slots", type=int, default=3)
    args = parser.parse_args()
    if not 1 <= args.slots <= 16:
        parser.error("slots must be between 1 and 16")
    data = IMAGE.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != EXPECTED_SHA256:
        raise SystemExit(f"unexpected manager SHA-256: {digest}")
    engine = Cs(CS_ARCH_X86, CS_MODE_32)
    print(f"manager SHA-256: {digest}")
    for slot in range(args.slots):
        address = args.vtable + slot * 4
        try:
            target = struct.unpack_from("<I", data, file_offset(data, address))[0]
        except ValueError:
            print(f"vtable slot {slot} is outside mapped PE sections")
            break
        print(f"\n--- vtable[{slot}] {address:#x} -> {target:#x} ---")
        try:
            offset = file_offset(data, target)
        except ValueError:
            print(f"target {target:#x} is outside mapped PE sections")
            break
        for ins in engine.disasm(data[offset:offset + 0x100], target):
            print(f"{ins.address:08x}: {ins.mnemonic:8} {ins.op_str}")


if __name__ == "__main__":
    main()

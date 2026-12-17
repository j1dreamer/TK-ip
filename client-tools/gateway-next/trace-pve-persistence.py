"""Reproduce manager PvE save/load callbacks and queue dispatch sites."""
from __future__ import annotations

import hashlib
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKSPACE = ROOT.parent
sys.path.insert(0, str(WORKSPACE / "analysis-deps"))
from capstone import CS_ARCH_X86, CS_MODE_32, Cs

IMAGE = WORKSPACE / "TTYXServer/Server/bin/hp_servermanager.exe"
EXPECTED_SHA256 = "4a067fe3ce2bd005e180167a29ea6aeccbca5b337f8d3c290bc69072532c0b5f"


def main() -> None:
    data = IMAGE.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != EXPECTED_SHA256:
        raise SystemExit(f"unexpected manager hash: {digest}")

    pe = struct.unpack_from("<I", data, 0x3C)[0]
    image_base = struct.unpack_from("<I", data, pe + 24 + 28)[0]
    section_count = struct.unpack_from("<H", data, pe + 6)[0]
    optional_size = struct.unpack_from("<H", data, pe + 20)[0]
    section_table = pe + 24 + optional_size
    sections = []
    for index in range(section_count):
        pos = section_table + index * 40
        virtual_size, rva, raw_size, raw = struct.unpack_from("<IIII", data, pos + 8)
        sections.append((rva, max(virtual_size, raw_size), raw_size, raw))

    def file_offset(va: int, size: int = 1) -> int:
        rva = va - image_base
        for start, span, raw_size, raw in sections:
            if start <= rva < start + span and rva - start + size <= raw_size:
                return raw + rva - start
        raise ValueError(f"unmapped VA {va:#x}")

    def c_string(va: int) -> str:
        offset = file_offset(va)
        end = data.index(b"\0", offset)
        return data[offset:end].decode("latin1")

    md = Cs(CS_ARCH_X86, CS_MODE_32)
    print(f"manager_sha256={digest}")
    for va in (0x5188E4, 0x51894C, 0x51C1B8):
        print(f"string[{va:#x}]={c_string(va)}")

    windows = (
        ("batch-saver", 0x452C40, 0x452E8D),
        ("pve-db-callback", 0x4A0F80, 0x4A10F9),
        ("activity-db-callback", 0x4A1330, 0x4A1476),
        ("pve-db-load-query", 0x4A4880, 0x4A4A19),
    )
    for label, start, end in windows:
        print(f"\n--- {label} [{start:#x}, {end:#x}) ---")
        offset = file_offset(start, end - start)
        for ins in md.disasm(data[offset:offset + end - start], start):
            print(f"{ins.address:08x}: {ins.mnemonic:8} {ins.op_str}")

    print("\n--- DatabaseThread queue dispatch ---")
    print("IAT 0x4dc664=tsMemoryQueueEx::read; 0x4dc668=tsMemoryQueueEx::write")
    focus = {
        0x42A5D0, 0x42A654, 0x42A743, 0x42A747, 0x42A749,
        0x42A754, 0x42A75A, 0x42A767, 0x42A770, 0x42A776,
        0x42A797, 0x42A79D, 0x42A7A6, 0x42A86F, 0x42A873,
        0x42A879, 0x42A87B, 0x42AF66, 0x42AFBF,
    }
    for start, end in ((0x42A5D0, 0x42A880), (0x42AF50, 0x42B0E0)):
        offset = file_offset(start, end - start)
        for ins in md.disasm(data[offset:offset + end - start], start):
            if ins.address in focus:
                print(f"{ins.address:08x}: {ins.mnemonic:8} {ins.op_str}")

    print("\n--- dirty flags in ID-0x3b result builder ---")
    offset = file_offset(0x44B9E0, 0x44E89B - 0x44B9E0)
    for ins in md.disasm(data[offset:offset + 0x44E89B - 0x44B9E0], 0x44B9E0):
        if "0x4569" in ins.op_str or "0x456b" in ins.op_str:
            print(f"{ins.address:08x}: {ins.mnemonic:8} {ins.op_str}")


if __name__ == "__main__":
    main()

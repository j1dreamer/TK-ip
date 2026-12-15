"""Reproduce selected manager login-data copy and message-construction sites."""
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

    def file_offset(va: int) -> int:
        rva = va - image_base
        for start, span, _raw_size, raw in sections:
            if start <= rva < start + span:
                return raw + rva - start
        raise ValueError(f"unmapped VA {va:#x}")

    md = Cs(CS_ARCH_X86, CS_MODE_32)
    windows = (
        ("manager-message-buffer-constructor", 0x45BF40, 0x45BF90),
        ("manager-send-wrapper", 0x45BE20, 0x45BE60),
        ("manager-startup-login-success-builder", 0x443670, 0x4438B0),
        ("player-load-copy", 0x4A59B2, 0x4A5AD9),
        ("post-load-callback", 0x4A5C19, 0x4A5C8F),
        ("manager-to-gateway-player-login", 0x443B22, 0x443B8C),
        ("callers-that-trigger-player-sync", 0x44458E, 0x444593),
        ("second-player-sync-caller", 0x4A874E, 0x4A8767),
    )
    print(f"sha256={digest}")
    for label, start, end in windows:
        print(f"\n--- {label} [{start:#x}, {end:#x}) ---")
        offset = file_offset(start)
        size = end - start
        for ins in md.disasm(data[offset:offset + size], start):
            print(f"{ins.address:08x}: {ins.mnemonic:8} {ins.op_str}")

    print("\n--- startup message size 0x1e4 call sites ---")
    start, end = 0x443670, 0x444023
    offset = file_offset(start)
    instructions = list(md.disasm(data[offset:offset + end - start], start))
    matches = [index for index, ins in enumerate(instructions) if "0x1e4" in ins.op_str.lower()]
    for index in matches:
        for ins in instructions[max(0, index - 8):min(len(instructions), index + 9)]:
            print(f"{ins.address:08x}: {ins.mnemonic:8} {ins.op_str}")
        print()


if __name__ == "__main__":
    main()

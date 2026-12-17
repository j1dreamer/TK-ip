#!/usr/bin/env python3
"""Search the legacy manager for the N3 procedure registrar and ID 0xdd.

Static analysis only. Immediate arguments are reported as candidates; each
registration still needs call-site review before assigning protocol meaning.
"""
from __future__ import annotations

import hashlib
import argparse
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "analysis-deps"))
from capstone import CS_ARCH_X86, CS_MODE_32, Cs  # noqa: E402

IMAGE = ROOT / "TTYXServer/Server/bin/hp_servermanager.exe"
EXPECTED_SHA256 = "4a067fe3ce2bd005e180167a29ea6aeccbca5b337f8d3c290bc69072532c0b5f"
REGISTRAR_IAT = 0x4DC660


def load_text(data: bytes):
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    image_base = struct.unpack_from("<I", data, pe + 24 + 28)[0]
    section_count = struct.unpack_from("<H", data, pe + 6)[0]
    optional_size = struct.unpack_from("<H", data, pe + 20)[0]
    for index in range(section_count):
        pos = pe + 24 + optional_size + index * 40
        name = data[pos:pos + 8].split(b"\0", 1)[0]
        virtual_size, rva, raw_size, raw_offset = struct.unpack_from("<IIII", data, pos + 8)
        if name == b".text":
            return image_base + rva, data[raw_offset:raw_offset + raw_size]
    raise ValueError("PE .text section not found")


def immediates(ins) -> set[int]:
    values = set()
    for token in re.findall(r"(?<![A-Za-z0-9_])(?:0x[0-9a-fA-F]+|\d+)", ins.op_str):
        try:
            values.add(int(token, 0))
        except ValueError:
            pass
    return values


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", type=lambda value: int(value, 0), default=0xDD,
                        help="candidate message ID to search near registrar calls (default: 0xdd)")
    parser.add_argument("--address", type=lambda value: int(value, 0),
                        help="also print disassembly around this PE address")
    args = parser.parse_args()
    data = IMAGE.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != EXPECTED_SHA256:
        raise SystemExit(f"unexpected manager SHA-256: {digest}")
    base, text = load_text(data)
    engine = Cs(CS_ARCH_X86, CS_MODE_32)
    engine.skipdata = True
    instructions = list(engine.disasm(text, base))
    calls = [index for index, ins in enumerate(instructions)
             if ins.mnemonic == "call" and f"[{REGISTRAR_IAT:#x}]" in ins.op_str.lower()]
    candidates = []
    for index in calls:
        start = max(0, index - 16)
        window = instructions[start:index + 2]
        if any(args.id in immediates(ins) for ins in window[:-2]):
            candidates.append((index, window))
    print(f"manager SHA-256: {digest}")
    print(f"registrar IAT calls at {REGISTRAR_IAT:#x}: {len(calls)}")
    print(f"calls with immediate {args.id:#x} in preceding 16 instructions: {len(candidates)}")
    if args.address is not None:
        near = [ins for ins in instructions if args.address <= ins.address < args.address + 0x100]
        print(f"\n--- disassembly at {args.address:#x} ---")
        for ins in near:
            print(f"{ins.address:08x}: {ins.mnemonic:8} {ins.op_str}")
    for _index, window in candidates:
        print("\n--- candidate registration window ---")
        for ins in window:
            print(f"{ins.address:08x}: {ins.mnemonic:8} {ins.op_str}")


if __name__ == "__main__":
    main()

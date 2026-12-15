#!/usr/bin/env python3
"""Search the legacy gateway for N3 message-procedurer registrations."""
from __future__ import annotations

import argparse
import hashlib
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "analysis-deps"))
from capstone import CS_ARCH_X86, CS_MODE_32, Cs  # noqa: E402

IMAGE = ROOT / "TTYXServer/Server/bin/hp_servergateway.exe"
EXPECTED_SHA256 = "c833a300598f648b798a26fe9a838ac0797f77957521564d965fb2c1584334f3"
REGISTRAR_IAT = 0x40C26C
PROCEDURER_CONSTRUCTOR_IAT = 0x40C260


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
    return {int(token, 0) for token in re.findall(
        r"(?<![A-Za-z0-9_])(?:0x[0-9a-fA-F]+|\d+)", ins.op_str)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", type=lambda value: int(value, 0),
                        help="message ID to match (default: 0xdd)")
    parser.add_argument("--all", action="store_true",
                        help="show every direct-ID registration candidate")
    args = parser.parse_args()
    if not args.all and args.id is None:
        args.id = 0xDD
    data = IMAGE.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != EXPECTED_SHA256:
        raise SystemExit(f"unexpected gateway SHA-256: {digest}")
    base, text = load_text(data)
    engine = Cs(CS_ARCH_X86, CS_MODE_32)
    engine.skipdata = True
    instructions = list(engine.disasm(text, base))
    calls = [i for i, ins in enumerate(instructions)
             if ins.mnemonic == "call" and f"[{REGISTRAR_IAT:#x}]" in ins.op_str.lower()]
    candidates = []
    for index in calls:
        start = max(0, index - 8)
        constructor = next((i for i in range(index - 1, start - 1, -1)
                            if instructions[i].mnemonic == "call"
                            and f"[{PROCEDURER_CONSTRUCTOR_IAT:#x}]"
                            in instructions[i].op_str.lower()), None)
        if constructor is None:
            continue
        window = instructions[max(start, constructor - 2):index + 1]
        ids = sorted({value for ins in window[:constructor - max(start, constructor - 2)]
                      for value in immediates(ins) if 0 <= value <= 0xFFFF})
        if args.all or args.id in ids:
            candidates.append((ids, window))
    print(f"gateway SHA-256: {digest}")
    print(f"registrar IAT calls at {REGISTRAR_IAT:#x}: {len(calls)}")
    label = "all direct-ID" if args.all else f"immediate {args.id:#x}"
    print(f"calls with {label} candidate: {len(candidates)}")
    for ids, window in candidates:
        print(f"\n--- candidate ID(s) {', '.join(hex(v) for v in ids)} ---")
        for ins in window:
            print(f"{ins.address:08x}: {ins.mnemonic:8} {ins.op_str}")


if __name__ == "__main__":
    main()

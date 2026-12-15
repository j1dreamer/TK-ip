#!/usr/bin/env python3
"""Trace direct packet reads and registration for iOS v14 login success.

Static Capstone analysis only; this does not execute the IPA or prove that a
server-built response is accepted at runtime.
"""
from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
DATAOK_PATH = HERE / "trace-ios-dataok.py"
SPEC = importlib.util.spec_from_file_location("trace_ios_dataok", DATAOK_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("could not load shared Mach-O helpers")
DATAOK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(DATAOK)

WORKSPACE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(WORKSPACE / "analysis-deps"))
from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs  # noqa: E402

CALLBACK_NAME = "OnSmLoginSuccess"
PROCESS_NAME = "GMM2C_PLAYER_LOGIN7process"


def disassemble_input_reads(data: bytes, segments, start: int, end: int) -> list[tuple[int, str]]:
    offset = DATAOK.file_offset(segments, start)
    engine = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    instructions = list(engine.disasm(data[offset:offset + min(end - start, 0x4000)], start))
    aliases = {"x2": 0}
    found = []
    for ins in instructions:
        operands = [part.strip() for part in ins.op_str.split(",")]
        if ins.mnemonic == "mov" and len(operands) == 2:
            dest, source = operands
            if source in aliases:
                aliases[dest] = aliases[source]
            else:
                aliases.pop(dest, None)
            continue
        if ins.mnemonic == "add" and len(operands) == 3:
            dest, source, immediate = operands
            if source in aliases:
                match = re.fullmatch(r"#(?:0x([0-9a-f]+)|(\d+))", immediate.lower())
                if match:
                    delta = int(match.group(1), 16) if match.group(1) else int(match.group(2))
                    aliases[dest] = aliases[source] + delta
                    continue
            aliases.pop(dest, None)
        memory = re.search(r"\[(x\d+)(?:,\s*#(0x[0-9a-f]+|\d+))?\]", ins.op_str.lower())
        if memory and memory.group(1) in aliases and ins.mnemonic.startswith(("ldr", "ldur")):
            displacement = int(memory.group(2), 0) if memory.group(2) else 0
            packet_offset = aliases[memory.group(1)] + displacement
            found.append((ins.address, f"packet+{packet_offset:#x}: {ins.mnemonic} {ins.op_str}"))
        # A destination written by another instruction is no longer a known
        # alias; callee-saved x19..x28 aliases survive direct calls.
        if ins.mnemonic not in ("mov", "add") and operands:
            dest = operands[0]
            if dest in aliases and ins.mnemonic not in ("ldr", "ldur"):
                aliases.pop(dest, None)
        if ins.mnemonic == "bl":
            for register in tuple(aliases):
                if register.startswith("x") and register[1:].isdigit() and int(register[1:]) <= 18:
                    aliases.pop(register, None)
    return found


def find_registration(data: bytes, segments, symbols, text_section,
                      class_prefix: str = "GMM2C_PLAYER_LOGIN"):
    proc = next(((name, value) for name, value, *_ in symbols
                 if class_prefix in name and "_procedurerE" in name), None)
    if proc is None or text_section is None:
        return []
    _name, address = proc
    text_address, text_size, text_offset = text_section
    engine = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    instructions = list(engine.disasm(data[text_offset:text_offset + text_size], text_address))
    target_page, target_offset = address & ~0xFFF, address & 0xFFF
    refs = []
    for index, ins in enumerate(instructions):
        if ins.mnemonic != "adrp":
            continue
        try:
            page = int(ins.op_str.split(",", 1)[1].strip().lstrip("#"), 16)
        except (IndexError, ValueError):
            continue
        if page == target_page and any(
            f"#0x{target_offset:x}" in candidate.op_str.lower()
            for candidate in instructions[index + 1:index + 10]
        ):
            refs.append((ins.address, instructions[max(0, index - 2):index + 12]))
    return refs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path, help="supplied IPA, extracted executable, or .app")
    args = parser.parse_args()
    data = DATAOK.read_executable(args.executable)
    digest = __import__("hashlib").sha256(data).hexdigest()
    if digest != DATAOK.EXPECTED_SHA256:
        raise SystemExit(f"unexpected IPA executable SHA-256: {digest}")
    segments, symbols, text_section = DATAOK.mach_segments_and_symbols(data)
    callback = next(((name, value) for name, value, *_ in symbols if CALLBACK_NAME in name), None)
    process = next(((name, value) for name, value, *_ in symbols if PROCESS_NAME in name), None)
    print(f"IPA executable SHA-256: {digest}")
    print(f"process: {process}")
    print(f"callback: {callback}")
    if callback:
        callback_end = min(
            (value for _name, value, _type, section, _desc in symbols
             if section == 1 and value > callback[1]),
            default=callback[1] + 0x4000,
        )
        print(f"callback scan end: {callback_end:#x} (next section-1 symbol)")
        print("\nDirect reads through the callback's packet-pointer argument x2:")
        for address, description in disassemble_input_reads(data, segments, callback[1], callback_end):
            print(f"{address:#x}: {description}")
    print("\nRegistration-site candidates:")
    for address, instructions in find_registration(data, segments, symbols, text_section):
        print(f"candidate at {address:#x}:")
        for ins in instructions:
            print(f"  {ins.address:#x}: {ins.mnemonic:8} {ins.op_str}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Trace iOS v14 connect/login callbacks and the connect acknowledgement.

Static Capstone analysis only; this does not capture live gateway traffic.
"""
from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
LOGIN_TRACE_PATH = HERE / "trace-ios-login-success.py"
SPEC = importlib.util.spec_from_file_location("trace_ios_login_success", LOGIN_TRACE_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("could not load shared iOS Mach-O trace helpers")
LOGIN_TRACE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(LOGIN_TRACE)
from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs  # noqa: E402

CONNECT_PROCESS = "GMC2GW_PLAYER_CONNECT7process"
CONNECT_CALLBACK = "onClPlayerConnect"
CONNECT_PROCEDURER = "GMC2GW_PLAYER_CONNECT"  # Static object symbol is found by its class-name prefix.
CONNECT_REPLY_SEND = 0x1000D8B54
PLAYER_LOGIN_CALLBACK = 0x1001333A8


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path, help="supplied IPA, extracted executable, or .app")
    args = parser.parse_args()
    data = LOGIN_TRACE.DATAOK.read_executable(args.executable)
    digest = __import__("hashlib").sha256(data).hexdigest()
    if digest != LOGIN_TRACE.DATAOK.EXPECTED_SHA256:
        raise SystemExit(f"unexpected IPA executable SHA-256: {digest}")
    segments, symbols, text_section = LOGIN_TRACE.DATAOK.mach_segments_and_symbols(data)
    process = next(((name, value) for name, value, *_ in symbols if CONNECT_PROCESS in name), None)
    callback = next(((name, value) for name, value, *_ in symbols if CONNECT_CALLBACK in name), None)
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
        for address, description in LOGIN_TRACE.disassemble_input_reads(data, segments, callback[1], callback_end):
            print(f"{address:#x}: {description}")
        print("\nCallback instructions:")
        offset = LOGIN_TRACE.DATAOK.file_offset(segments, callback[1])
        for ins in Cs(CS_ARCH_ARM64, CS_MODE_ARM).disasm(data[offset:offset + callback_end - callback[1]], callback[1]):
            print(f"{ins.address:#x}: {ins.mnemonic:8} {ins.op_str}")
    print("\nPlayer-login callback instructions:")
    login_offset = LOGIN_TRACE.DATAOK.file_offset(segments, PLAYER_LOGIN_CALLBACK)
    for ins in Cs(CS_ARCH_ARM64, CS_MODE_ARM).disasm(data[login_offset:login_offset + 0xB8], PLAYER_LOGIN_CALLBACK):
        print(f"{ins.address:#x}: {ins.mnemonic:8} {ins.op_str}")
    send_names = [name for name, value, *_ in symbols if value == CONNECT_REPLY_SEND]
    print(f"\n0xdd send target {CONNECT_REPLY_SEND:#x}: {send_names}")
    send_offset = LOGIN_TRACE.DATAOK.file_offset(segments, CONNECT_REPLY_SEND)
    for ins in Cs(CS_ARCH_ARM64, CS_MODE_ARM).disasm(data[send_offset:send_offset + 0x100], CONNECT_REPLY_SEND):
        print(f"{ins.address:#x}: {ins.mnemonic:8} {ins.op_str}")
    print("\nRegistration-site candidates:")
    refs = LOGIN_TRACE.find_registration(data, segments, symbols, text_section,
                                         CONNECT_PROCEDURER)
    for address, instructions in refs:
        print(f"candidate at {address:#x}:")
        for ins in instructions:
            print(f"  {ins.address:#x}: {ins.mnemonic:8} {ins.op_str}")


if __name__ == "__main__":
    main()

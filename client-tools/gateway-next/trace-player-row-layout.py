"""Reconstruct ordered t_player column bindings into the manager row buffer."""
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
SELECT_COLUMNS = """PLAYER_ID PLAYER_NAME LV EXP GOLD FOOD FRIENDPOINT MALLPOINT
CLIENT_BUILD GUILD_POSITION_ID STR AGI INT ADD_POINT STREX AGIEX INTEX STA
PVPSCORE PVPRANK PVPBONUSRANK SKILLPOINT DAILY_RESET_TIME ACCOUNT INVITER_ID
SWITCH TITLE_SWITCH FRAME_SWITCH CAPSKILL_SLOT ICON FRIEND_SLOT LAST_LOGOUT
BATTLE_ASSIST_GAIN RECV_LIKE PLAYER_TAG INVITEE0 INVITEE1 INVITEE2 INVITEE3
VIP LOCK_TIME NO_SPEAKING_TIME PEAKPVPSCORE PEAKPVPRANK PEAKPVPBONUSRANK
PEAKPVPBONUSBALANCE PEAKPVPBONUSTIME""".split()


def main() -> None:
    data = IMAGE.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != EXPECTED_SHA256:
        raise SystemExit(f"unexpected manager hash: {digest}")

    pe = struct.unpack_from("<I", data, 0x3C)[0]
    image_base = struct.unpack_from("<I", data, pe + 24 + 28)[0]
    count = struct.unpack_from("<H", data, pe + 6)[0]
    optional_size = struct.unpack_from("<H", data, pe + 20)[0]
    section_table = pe + 24 + optional_size
    sections = []
    for index in range(count):
        pos = section_table + index * 40
        vsize, rva, raw_size, raw = struct.unpack_from("<IIII", data, pos + 8)
        sections.append((rva, max(vsize, raw_size), raw))

    def file_offset(va: int) -> int:
        rva = va - image_base
        for start, span, raw in sections:
            if start <= rva < start + span:
                return raw + rva - start
        raise ValueError(f"unmapped VA {va:#x}")

    start, end = 0x4A3CA0, 0x4A40F3
    offset = file_offset(start)
    instructions = Cs(CS_ARCH_X86, CS_MODE_32).disasm(data[offset:offset + end - start], start)
    registers: dict[str, str] = {}
    pushes: list[tuple[str, str]] = []
    bindings = []
    for ins in instructions:
        op = ins.op_str
        if ins.mnemonic == "mov":
            left, right = (part.strip() for part in op.split(",", 1))
            if left in {"eax", "ecx", "edx"}:
                if right == "dword ptr [ebp + 0xc]":
                    registers[left] = "row+0"
                elif right == "dword ptr [ebp + 0x10]":
                    registers[left] = "optional_string_output"
                else:
                    registers[left] = registers.get(right, "unknown")
        elif ins.mnemonic == "add":
            left, right = (part.strip() for part in op.split(",", 1))
            if left in registers and registers[left].startswith("row+"):
                base_offset = int(registers[left].split("+", 1)[1], 0)
                registers[left] = f"row+{base_offset + int(right, 0):#x}"
            else:
                registers[left] = "unknown"
        elif ins.mnemonic in {"neg", "sbb", "and"}:
            register = op.split(",", 1)[0].strip()
            if op.startswith("edx, 0x33"):
                registers[register] = "length(0 or 0x33)"
            else:
                registers[register] = "unknown"
        elif ins.mnemonic == "push":
            value = op.strip()
            if value in registers:
                value = registers[value]
            elif value.lstrip("-").startswith("0x") or value.lstrip("-").isdigit():
                value = str(int(value, 0))
            elif value == "dword ptr [ebp + 0x10]":
                value = "optional_string_output"
            else:
                value = "unknown"
            pushes.append((value, op.strip()))
        elif ins.mnemonic == "call":
            if op.strip() == "0x402fb0":
                args = list(reversed(pushes[-4:]))
                if len(args) != 4:
                    raise RuntimeError(f"cannot recover bind arguments at {ins.address:#x}")
                type_code, destination, width, _column_selector = (arg[0] for arg in args)
                ordinal = len(bindings) + 1
                if SELECT_COLUMNS[ordinal - 1] == "ACCOUNT":
                    # 0x4a4240 passes a null optional account-output pointer.
                    destination, width = "null (caller)", "0 (caller)"
                bindings.append((ordinal, SELECT_COLUMNS[ordinal - 1], type_code,
                                 destination, width, ins.address))
                pushes.clear()
            else:
                pushes.clear()

    if len(bindings) != len(SELECT_COLUMNS):
        raise SystemExit(f"recovered {len(bindings)} bindings for {len(SELECT_COLUMNS)} SQL columns")

    print(f"sha256={digest}")
    print("ordinal column type_code destination width_bytes bind_call")
    for ordinal, column, type_code, destination, width, call in bindings:
        print(f"{ordinal:02} {column:24} {type_code:20} {destination:20} {width:20} {call:#x}")


if __name__ == "__main__":
    main()

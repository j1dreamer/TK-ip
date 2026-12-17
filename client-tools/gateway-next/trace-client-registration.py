"""Reproduce the ARM ELF facts behind client-id123.md.

Run from the repository root with Python and analysis-deps installed locally:
    py client-tools/gateway-next/trace-client-registration.py

This deliberately reports the registration gap instead of guessing an ID from
the procedure's semantic name.
"""
import hashlib
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis-deps"))
from capstone import CS_ARCH_ARM, CS_MODE_ARM, Cs
from elftools.elf.elffile import ELFFile

ARTIFACTS = (
    ("VN", ROOT / "client-tools/vietnam-libhpclient.so", 0x214394),
    ("original", ROOT / "ios-port/android-libs/libhpclient.so", 0x23DC20),
)
PROC_FRAGMENT = "rvNMsgProcedurer_GMM2C_PLAYER_LOGIN7process"
REG_FRAGMENT = "rvNMsgDispatcher16registProcedurer"
DEFAULT_FRAGMENT = "rvNMsgDispatcher23registDefaultProcedurer"


def symbol(elf, fragment):
    for section in elf.iter_sections():
        if section.name in (".dynsym", ".symtab"):
            for sym in section.iter_symbols():
                if fragment in sym.name:
                    return sym
    return None


for label, path, expected_va in ARTIFACTS:
    raw = path.read_bytes()
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        proc = symbol(elf, PROC_FRAGMENT)
        print(f"{label}: {path.relative_to(ROOT)} sha256={hashlib.sha256(raw).hexdigest()}")
        if proc is None:
            print("  process symbol missing")
            continue
        print(f"  {proc.name} VA=0x{proc['st_value']:x} size={proc['st_size']} expected=0x{expected_va:x}")

        imports = []
        relplt = elf.get_section_by_name(".rel.plt")
        dynsym = elf.get_section(relplt["sh_link"])
        plt = elf.get_section_by_name(".plt")
        for index, rel in enumerate(relplt.iter_relocations()):
            name = dynsym.get_symbol(rel["r_info_sym"]).name
            if REG_FRAGMENT in name or DEFAULT_FRAGMENT in name:
                imports.append((name, plt["sh_addr"] + 0x20 + index * 12))
        for name, address in imports:
            print(f"  imported {name} PLT=0x{address:x}")

        text = elf.get_section_by_name(".text")
        offset = proc["st_value"] - text["sh_addr"]
        dis = Cs(CS_ARCH_ARM, CS_MODE_ARM)
        print("  wrapper call sites:")
        for ins in dis.disasm(text.data()[offset:offset + proc["st_size"]], proc["st_value"]):
            if ins.mnemonic in ("bl", "blx"):
                print(f"    0x{ins.address:x}: {ins.mnemonic} {ins.op_str}")

        # Report constructor direct calls into the imported registration PLT.
        # A direct hit on the default registrar alone does not establish an ID
        # for this named procedure.
        init = elf.get_section_by_name(".init_array")
        init_vas = struct.unpack("<%dI" % (len(init.data()) // 4), init.data())
        registration_plt = {addr for name, addr in imports if REG_FRAGMENT in name}
        default_plt = {addr for name, addr in imports if DEFAULT_FRAGMENT in name}
        found = []
        for va in init_vas:
            if not va:
                continue
            off = va - text["sh_addr"]
            for ins in dis.disasm(text.data()[off:off + 256], va):
                if ins.mnemonic == "bl" and ins.op_str.startswith("#0x"):
                    target = int(ins.op_str[1:], 16)
                    if target in registration_plt | default_plt:
                        found.append((va, ins.address, target))
        print("  init-array registrar calls (first 256 bytes per constructor):")
        for va, call, target in found:
            kind = "registProcedurer" if target in registration_plt else "registDefaultProcedurer"
            print(f"    ctor=0x{va:x} call=0x{call:x} {kind}")
        print("  verdict: numeric ID/payload length binding for this process is NOT established by this scan")

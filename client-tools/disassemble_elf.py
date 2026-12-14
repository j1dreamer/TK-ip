#!/usr/bin/env python3
"""Disassemble named exported ARM ELF functions for protocol investigation."""
import argparse
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
from elftools.elf.elffile import ELFFile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('elf')
parser.add_argument('symbol_fragment')
args = parser.parse_args()
with open(args.elf, 'rb') as source:
    elf = ELFFile(source)
    if elf.header['e_machine'] != 'EM_ARM':
        parser.error('expected an ARM ELF')
    seen = set()
    for section in elf.iter_sections():
        if section['sh_type'] not in ('SHT_DYNSYM', 'SHT_SYMTAB'):
            continue
        for sym in section.iter_symbols():
            if args.symbol_fragment not in sym.name or sym['st_info']['type'] != 'STT_FUNC' or not sym['st_size'] or sym['st_shndx'] == 'SHN_UNDEF':
                continue
            address = sym['st_value'] & ~1
            if (address, sym.name) in seen:
                continue
            seen.add((address, sym.name))
            code_section = elf.get_section(sym['st_shndx'])
            offset = address - code_section['sh_addr']
            code = code_section.data()[offset:offset + sym['st_size']]
            mode = CS_MODE_THUMB if sym['st_value'] & 1 else CS_MODE_ARM
            print(f'\n{sym.name} at 0x{address:x}, {len(code)} bytes, {"Thumb" if sym["st_value"] & 1 else "ARM"}')
            for insn in Cs(CS_ARCH_ARM, mode).disasm(code, address):
                print(f'{insn.address:08x}  {insn.mnemonic:8} {insn.op_str}')
    if not seen:
        parser.error('no matching defined function with a known size')

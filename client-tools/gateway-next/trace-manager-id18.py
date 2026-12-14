"""Reproduce the manager-side ID 0x12 packet copy at VA 0x443b22."""
import hashlib
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis-deps"))
from capstone import CS_ARCH_X86, CS_MODE_32, Cs

path = ROOT / "TTYXServer/Server/bin/hp_servermanager.exe"
data = path.read_bytes()
pe = struct.unpack_from("<I", data, 0x3C)[0]
image_base = struct.unpack_from("<I", data, pe + 24 + 28)[0]
section_count = struct.unpack_from("<H", data, pe + 6)[0]
optional_size = struct.unpack_from("<H", data, pe + 20)[0]
table = pe + 24 + optional_size
sections = []
for i in range(section_count):
    p = table + 40 * i
    vsize, rva, rawsize, raw = struct.unpack_from("<IIII", data, p + 8)
    name = data[p:p + 8].split(b"\0")[0].decode("ascii", "replace")
    sections.append((rva, max(vsize, rawsize), rawsize, raw, name))

def file_offset(va):
    rva = va - image_base
    for start, span, _, raw, _ in sections:
        if start <= rva < start + span:
            return raw + rva - start
    raise ValueError(f"unmapped VA {va:#x}")

print(f"sha256={hashlib.sha256(data).hexdigest()}")
md = Cs(CS_ARCH_X86, CS_MODE_32)
for start, size in ((0x443B22, 0x70), (0x45BE20, 0x20)):
    print(f"\n--- {start:#x} ---")
    offset = file_offset(start)
    for ins in md.disasm(data[offset:offset + size], start):
        print(f"{ins.address:08x}: {ins.mnemonic:8} {ins.op_str}")

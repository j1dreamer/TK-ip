#!/usr/bin/env python3
"""Extract a narrowly scoped registration pattern from this Windows gateway.

The adjacent labels are evidence, not guaranteed C++ object names. This tool
is intentionally specific to the supplied gateway binary and its import slots.
"""
import json
import re
import struct
from pathlib import Path

path = Path(__file__).resolve().parent.parent / 'TTYXServer/Server/bin/hp_servergateway.exe'
data = path.read_bytes()
pattern = re.compile(rb'\x68(.{4})(?:\x6a(.)|\x68(.{4}))\xff\x15\x60\xc2\x40\x00\x8b\xc8\xff\x15\x6c\xc2\x40\x00', re.S)
records = []


def va_offset(address):
    rva = address - 0x400000
    for start, raw, size in ((0x1000, 0x400, 0xa400), (0xc000, 0xa800, 0x5e00), (0x12000, 0x10600, 0xe00)):
        if start <= rva < start + size:
            return raw + rva - start
    raise ValueError('address outside file-backed sections')


for match in pattern.finditer(data[0x400:0xa800]):
    obj = struct.unpack('<I', match[1])[0]
    msg_id = match[2][0] if match[2] else struct.unpack('<I', match[3])[0]
    obj_offset = obj - 0x412000 + 0x10600
    if not 0 <= obj_offset <= len(data) - 4:
        continue
    vtable = struct.unpack_from('<I', data, obj_offset)[0]
    label_offset = vtable - 0x40c000 + 0xa800 + 4
    label = None
    if 0 <= label_offset < len(data):
        end = data.find(b'\0', label_offset, min(len(data), label_offset + 128))
        if end >= 0:
            candidate = data[label_offset:end].decode('ascii', 'replace')
            if re.fullmatch(r'GM[A-Z0-9_]+', candidate):
                label = candidate
    class_name = None
    try:
        locator, = struct.unpack_from('<I', data, va_offset(vtable - 4))
        signature, _, _, type_descriptor, _ = struct.unpack_from('<IIIII', data, va_offset(locator))
        start = va_offset(type_descriptor) + 8
        end = data.index(b'\0', start, min(start + 256, len(data)))
        candidate = data[start:end].decode('ascii')
        if signature == 0 and candidate.startswith('.?AUrvNMsgProcedurer_') and candidate.endswith('@@'):
            class_name = candidate.removeprefix('.?AUrvNMsgProcedurer_').removesuffix('@@')
    except (ValueError, UnicodeDecodeError, struct.error):
        pass
    records.append({'id': msg_id, 'object_va': hex(obj), 'vtable_va': hex(vtable), 'rtti_class': class_name,
                    'adjacent_label': label, 'registration_va': hex(match.start() + 0x401000)})
print(json.dumps({'source': str(path), 'records': records}, indent=2))

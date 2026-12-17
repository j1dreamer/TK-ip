#!/usr/bin/env python3
"""Recover duplicated SQL body signatures; not a complete MyISAM reader."""
from pathlib import Path
import hashlib
import json
import re
import struct

source = Path(__file__).resolve().parent.parent / 'TTYXServer/mysql/data/mysql/proc.MYD'
data = source.read_bytes()
records = []
header_pattern = re.compile(rb'(hp_[a-z_]+)(.)(P_[A-Z0-9_]{3,})\x02(.)\3\x01\x01\x02\x02')
for record in header_pattern.finditer(data):
    name = record[3]
    if record[2][0] != len(name) or record[4][0] != len(name):
        continue
    # Empty parameter lists omit the length field in the observed records.
    # Try both layouts and accept only one with an identical second body.
    candidates = []
    for has_parameters in (False, True):
        cursor = record.end()
        param_raw = b''
        if has_parameters:
            if cursor + 2 > len(data):
                continue
            length, = struct.unpack_from('<H', data, cursor)
            if not 0 < length <= 4096 or cursor + 2 + length > len(data):
                continue
            param_raw = data[cursor + 2:cursor + 2 + length]
            cursor += 2 + length
        if cursor + 4 > len(data):
            continue
        size, = struct.unpack_from('<I', data, cursor)
        start = cursor + 4
        if not 3 <= size <= 65536 or start + size > len(data):
            continue
        body = data[start:start + size]
        duplicate = data.find(struct.pack('<I', size) + body, start + size,
                              min(len(data), start + 2 * size + 512))
        if duplicate >= 0:
            candidates.append((start, size, body, param_raw, duplicate))
    if len(candidates) != 1:
        continue
    start, size, body, param_raw, duplicate = candidates[0]
    try:
        text = body.decode('utf-8')
        params = param_raw.decode('utf-8')
    except UnicodeDecodeError:
        continue
    records.append({'candidate_schema': record[1].decode('ascii'), 'candidate_name': name.decode('ascii'),
                    'candidate_parameters': params, 'offset': start,
                    'size': size, 'sha256': hashlib.sha256(body).hexdigest(),
                    'duplicate_offset': duplicate + 4, 'body': text})

print(json.dumps({'source_sha256': hashlib.sha256(data).hexdigest(),
                  'limitations': 'Partial signature scan, not a logical database dump; names and schema require MySQL validation.',
                  'records': records}, ensure_ascii=False, indent=2))

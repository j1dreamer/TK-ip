#!/usr/bin/env python3
"""Recover two known procedure bodies as evidence from a MySQL 5.5 MyISAM file.

This is a narrow signature-based reader, not a general MyISAM parser or SQL dump.
Do not use the output to restore a database without validating an official dump.
"""
import hashlib
import json
from pathlib import Path
import struct

source = Path(__file__).resolve().parent.parent / 'TTYXServer/mysql/data/mysql/proc.MYD'
data = source.read_bytes()
records = []
for name in (b'P_LOGINSERVER_CHECKACCOUNT2', b'P_LOGINSERVER_CHECKDEVICEID'):
    start = data.find(name)
    if start < 0:
        raise ValueError(f'{name!r}: procedure name missing')
    body_start = data.find(b'BEGIN\r\n', start, start + 512)
    if body_start < 4:
        raise ValueError(f'{name!r}: body start missing')
    size, = struct.unpack_from('<I', data, body_start - 4)
    if not 1 <= size <= 8192:
        raise ValueError(f'{name!r}: invalid body length')
    body = data[body_start:body_start + size]
    if len(body) != size or not body.endswith(b'END'):
        raise ValueError(f'{name!r}: truncated or unrecognized body')
    duplicate = data.find(struct.pack('<I', size) + body, body_start + size, body_start + 2 * size + 512)
    if duplicate < 0:
        raise ValueError(f'{name!r}: duplicate body not found')
    records.append({'name': name.decode('ascii'), 'body_offset': body_start, 'body_size': size,
                    'body_sha256': hashlib.sha256(body).hexdigest(),
                    'duplicate_offset': duplicate + 4, 'body': body.decode('utf-8')})
print(json.dumps({'source_sha256': hashlib.sha256(data).hexdigest(), 'procedures': records,
                  'limitations': 'Signature-based extraction; validate with MySQL SHOW CREATE PROCEDURE.'},
                 ensure_ascii=False, indent=2))

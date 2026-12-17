#!/usr/bin/env python3
"""Extract view definitions from textual legacy MySQL .frm files as evidence."""
from pathlib import Path
import hashlib
import json

root = Path(__file__).resolve().parent.parent / 'TTYXServer/mysql/data'
records = []
for schema in ('hp_account_head', 'hp_game_head', 'hp_gm_head', 'hp_log_head'):
    for path in sorted((root / schema).glob('*.frm')):
        raw = path.read_bytes()
        if not raw.startswith(b'TYPE=VIEW\n'):
            continue
        entries = {}
        for line in raw.decode('utf-8').splitlines():
            key, separator, value = line.partition('=')
            if separator:
                entries[key] = value
        if 'query' not in entries:
            raise ValueError(f'View query missing: {path}')
        records.append({'schema': schema, 'name': path.stem, 'file_sha256': hashlib.sha256(raw).hexdigest(),
                        'query': entries['query'], 'definer_user': entries.get('definer_user'),
                        'definer_host': entries.get('definer_host'), 'security_mode': entries.get('suid')})
print(json.dumps({'views': records, 'limitations': 'Offline metadata; verify SHOW CREATE VIEW and database compatibility.'},
                 ensure_ascii=False, indent=2))

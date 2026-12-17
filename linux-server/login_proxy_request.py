"""Parse the proxy query constructed by IPA v14; does not authenticate."""
from dataclasses import dataclass, field
import re
from urllib.parse import parse_qsl


@dataclass(frozen=True)
class ProxyRequest:
    user_id: str = field(repr=False)
    sid: str = field(repr=False)
    center_type: str
    version: str


def parse_proxy_query(query: str) -> ProxyRequest:
    if not isinstance(query, str) or len(query) > 2048 or re.search(r'%(?![0-9a-fA-F]{2})', query):
        raise ValueError('invalid proxy query')
    try:
        pairs = parse_qsl(query.replace('+', '%2B'), keep_blank_values=True,
                          strict_parsing=True, max_num_fields=4,
                          encoding='utf-8', errors='strict')
    except (UnicodeError, ValueError):
        raise ValueError('invalid proxy query') from None
    if len(pairs) != 4 or {key for key, _ in pairs} != {'sid', 'userId', 'centerType', 'version'}:
        raise ValueError('unexpected proxy fields')
    values = dict(pairs)
    for key in ('sid', 'userId'):
        value = values[key]
        if not 1 <= len(value) <= 512 or any(ord(c) < 32 or ord(c) == 127 for c in value):
            raise ValueError('invalid proxy credential field')
    if not re.fullmatch(r'[A-Za-z0-9_]{1,64}', values['centerType']):
        raise ValueError('invalid platform')
    if not re.fullmatch(r'[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,5}', values['version']):
        raise ValueError('invalid version')
    return ProxyRequest(values['userId'], values['sid'], values['centerType'], values['version'])

"""Parse the query shape observed in IPA v14; this does not authenticate."""
from dataclasses import dataclass, field
import re
from urllib.parse import parse_qsl


@dataclass(frozen=True)
class AuthRequest:
    action: str
    username: str = field(repr=False)
    password: str = field(repr=False)


def parse_auth_query(query: str) -> AuthRequest:
    """Parse one bounded request; never include query values in error messages."""
    if not isinstance(query, str) or len(query) > 2048 or re.search(r'%(?![0-9a-fA-F]{2})', query):
        raise ValueError('invalid query')
    try:
        # IPA builds a URL query, not an HTML form: preserve literal '+'.
        pairs = parse_qsl(query.replace('+', '%2B'), keep_blank_values=True, strict_parsing=True,
                          max_num_fields=3, encoding='utf-8', errors='strict')
    except (UnicodeError, ValueError):
        raise ValueError('invalid query encoding or field count') from None
    if len(pairs) != 3 or {key for key, _ in pairs} != {'action', 'user', 'pass'}:
        raise ValueError('expected action, user and pass exactly once')
    fields = dict(pairs)
    action, username, password = fields['action'], fields['user'], fields['pass']
    if action not in ('login', 'register'):
        raise ValueError('unsupported action')
    if not 1 <= len(username) <= 50 or not username.strip() or any(ord(c) < 32 or ord(c) == 127 for c in username):
        raise ValueError('invalid username')
    if not 1 <= len(password) <= 128 or any(ord(c) < 32 or ord(c) == 127 for c in password):
        raise ValueError('invalid password')
    return AuthRequest(action, username, password)

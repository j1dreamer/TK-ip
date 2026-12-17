"""Serialize the legacy proxy response; this does not verify credentials."""


def encode_success(account: str, password: str, extra: str = '') -> bytes:
    """Encode data only after the caller has independently authorized it."""
    for label, value, limit in (('account', account, 128), ('password', password, 256),
                                ('extra', extra, 1024)):
        if not isinstance(value, str) or len(value) > limit:
            raise ValueError(f'invalid {label}')
        if any(ord(c) < 32 or ord(c) == 127 or c == ';' for c in value):
            raise ValueError(f'invalid {label}')
    if not account or not password:
        raise ValueError('account and password must be nonempty')
    return f'error=0;{account};{password};{extra}'.encode('utf-8')


def encode_error(code: int) -> bytes:
    if isinstance(code, bool) or not isinstance(code, int) or not 1 <= code <= 999:
        raise ValueError('invalid error code')
    return f'error={code};'.encode('ascii')

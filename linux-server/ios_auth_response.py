"""Encode the response shape observed in the IPA auth callback.

This is not an authentication endpoint: only verified authentication code
may decide which status to return. No account or credential is logged here.
"""
import json


def encode_auth_response(status: int, message: str = '') -> bytes:
    if isinstance(status, bool) or not isinstance(status, int) or not 0 <= status <= 2147483647:
        raise ValueError('status must be a nonnegative 32-bit integer')
    if not isinstance(message, str) or len(message) > 512:
        raise ValueError('invalid message')
    return json.dumps({'status': status, 'msg': message}, ensure_ascii=False,
                      separators=(',', ':')).encode('utf-8')

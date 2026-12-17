"""Bridge observed IPA login requests to the legacy account lookup.

The result is only a database lookup, not an authentication decision. Legacy
MD5 of UTF-8 is a compatibility hypothesis: the recovered procedure compares
MD5-format values, but the missing IPA auth.php's password rules are unknown.
"""
import hashlib

from account_repository import lookup_account
from ios_auth_request import AuthRequest


def lookup_login_candidates(connection, request: AuthRequest):
    if not isinstance(request, AuthRequest) or request.action != 'login':
        raise ValueError('expected a login request')
    digest = hashlib.md5(request.password.encode('utf-8'), usedforsecurity=False).hexdigest()
    # The observed IPA auth request does not contain a device ID. Do not invent
    # one: the stored procedure's NULL-device behavior remains explicit.
    return lookup_account(connection, request.username, digest, None)

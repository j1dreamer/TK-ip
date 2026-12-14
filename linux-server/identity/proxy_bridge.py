"""Experimental local handoff from an IPA-shaped query to legacy game login.

The IPA's sid-as-password behavior is supported by static analysis, but has
not been verified on a device. This is not an HTTP endpoint and must not be
exposed as a public authentication service.
"""
from login_proxy_request import parse_proxy_query
from login_proxy_response import encode_error, encode_success


def handle_query(store, query: str, *, allowed_center_types: frozenset[str]) -> bytes:
    """Check a synthetic proxy query before emitting a legacy-shaped result.

    This experimental scheme uses the same account and password for identity
    and game login. It deliberately does not create or mutate game accounts.
    A caller must configure the allowed platform and protect the transport.
    """
    try:
        request = parse_proxy_query(query)
    except ValueError:
        return encode_error(1)
    if request.center_type not in allowed_center_types:
        return encode_error(2)
    try:
        valid = store.verify(request.user_id, request.sid)
    except Exception:
        return encode_error(3)
    if not valid:
        return encode_error(2)
    try:
        return encode_success(request.user_id, request.sid)
    except ValueError:
        return encode_error(1)

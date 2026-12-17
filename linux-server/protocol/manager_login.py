"""Experimental gateway-to-manager login translation; not an authenticator.

Conversion of the 192-byte layout is experimental: the caller must supply the
unobserved extra word. Buffer gaps are zero-filled; original stack contents at
those positions are unverified.
Input and output may contain credentials and must not be logged.
"""
from dataclasses import dataclass, field
import struct


@dataclass(frozen=True)
class AccountQueryFields:
    account: bytes = field(repr=False)
    password_md5_hex: str = field(repr=False)
    device_id: bytes = field(repr=False)


def extract_account_query_fields(manager_message: bytes) -> AccountQueryFields:
    """Extract observed procedure inputs; callers must validate/authorize them.

    The manager copies the 16 bytes at offset 53 and formats them as lowercase
    hexadecimal. Text is kept as bytes because the legacy encoding is unknown.
    """
    if len(manager_message) != 208 or struct.unpack_from('<H', manager_message)[0] != 2:
        raise ValueError('expected observed 208-byte ID-2 manager message')
    account = bytes(manager_message[2:53]).split(b'\0', 1)[0]
    device_id = bytes(manager_message[151:202]).split(b'\0', 1)[0]
    return AccountQueryFields(account, bytes(manager_message[53:69]).hex(), device_id)


def normalize_android_192(client_message: bytes, missing_word: int) -> bytes:
    """Insert a caller-supplied word at offset 88; semantics are unverified."""
    if len(client_message) != 192 or struct.unpack_from('<H', client_message)[0] != 1:
        raise ValueError('expected observed 192-byte ID-1 client message')
    if not 0 <= missing_word <= 0xffffffff:
        raise ValueError('missing word must be an unsigned 32-bit integer')
    return client_message[:88] + struct.pack('<I', missing_word) + client_message[88:]


def build_manager_request(client_message: bytes, session_id: bytes, peer_word: int,
                          extra_word: int) -> bytes:
    if len(client_message) != 196 or struct.unpack_from('<H', client_message)[0] != 1:
        raise ValueError('expected observed 196-byte ID-1 client message')
    if len(session_id) != 8:
        raise ValueError('session ID must be eight bytes')
    if not 0 <= peer_word <= 0xffffffff or not 0 <= extra_word <= 0xffffffff:
        raise ValueError('context words must be unsigned 32-bit integers')
    result = bytearray(208)
    struct.pack_into('<H', result, 0, 2)
    result[2:53] = client_message[2:53]
    result[52] = 0  # gateway stores a terminating NUL after at most 50 bytes
    result[53:73] = client_message[53:73]
    result[73] = 0
    result[76:80] = client_message[76:80]
    result[80:84] = client_message[84:88]
    struct.pack_into('<I', result, 84, peer_word)
    result[88:92] = client_message[88:92]
    result[92:100] = session_id
    result[100:151] = client_message[92:143]
    result[151:202] = client_message[143:194]
    result[201] = 0
    struct.pack_into('<I', result, 204, extra_word)
    return bytes(result)

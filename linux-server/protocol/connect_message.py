"""Experimental parsing of observed client ID-1 connection messages.

Field meanings and client/server compatibility need runtime confirmation.
Do not log parsed bytes: these may contain credentials or device identifiers.
"""
from dataclasses import dataclass, field
import struct


@dataclass(frozen=True)
class ConnectMessage:
    layout: str
    raw: bytes = field(repr=False)

    def field_bytes(self, start: int, end: int) -> bytes:
        return self.raw[start:end]

    @property
    def first_string_bytes(self) -> bytes:
        return self.field_bytes(2, 53).split(b'\0', 1)[0]

    @property
    def second_field_bytes(self) -> bytes:
        return self.field_bytes(53, 73)

    @property
    def trailing_string_bytes(self) -> bytes:
        start = 139 if self.layout == 'android-192' else 143
        return self.raw[start:].split(b'\0', 1)[0]


def parse_connect(message: bytes) -> ConnectMessage:
    if len(message) not in (192, 196):
        raise ValueError('unsupported ID-1 message length')
    if struct.unpack_from('<H', message)[0] != 1:
        raise ValueError('unexpected message ID')
    return ConnectMessage('android-192' if len(message) == 192 else 'client-196', bytes(message))

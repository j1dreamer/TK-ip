"""Experimental parsing/building for observed connection-alive messages."""
from dataclasses import dataclass
import struct

_REQUEST = struct.Struct('<H2xII')


@dataclass(frozen=True)
class ConnectionAlive:
    value_at_4: int
    value_at_8: int


def parse_request(message: bytes) -> ConnectionAlive:
    if len(message) != _REQUEST.size:
        raise ValueError('connection-alive request must be 12 bytes')
    message_id, value_at_4, value_at_8 = _REQUEST.unpack(message)
    if message_id != 218:
        raise ValueError('unexpected connection-alive message ID')
    return ConnectionAlive(value_at_4, value_at_8)


def encode_response_words(values: tuple[int, int, int, int, int]) -> bytes:
    """Encode observed ID-221/24-byte layout; callers must establish values."""
    if len(values) != 5:
        raise ValueError('expected five 32-bit values')
    return struct.pack('<H2xIIIII', 221, *values)


def experimental_response(request: ConnectionAlive, manager_tick: int, gateway_sent_tick: int,
                          gateway_received_tick: int, gateway_value: int, manager_value: int) -> bytes:
    """Reproduce observed field flow; time sources and session state are unresolved."""
    elapsed = (gateway_received_tick - gateway_sent_tick) & 0xffffffff
    return encode_response_words((manager_tick & 0xffffffff, request.value_at_8,
                                  elapsed, gateway_value & 0xffffffff, manager_value & 0xffffffff))

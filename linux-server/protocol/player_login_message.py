"""Android-only opaque ID-18 message layout recovered from the legacy manager.

The ID/class binding was inferred from Android artifacts. IPA v14 registers
ID 0x12 as PvE data, so this module must not be used to build the IPA login
response. No fields in this experimental Android layout are interpreted.
"""
from dataclasses import dataclass, field
import struct

MESSAGE_ID = 18
BODY_SIZE = 0xA10
MESSAGE_SIZE = 0xA14


@dataclass(frozen=True)
class PlayerLoginMessage:
    unknown_header: bytes = field(repr=False)
    opaque_player_data: bytes = field(repr=False)


def decode(message: bytes) -> PlayerLoginMessage:
    if len(message) != MESSAGE_SIZE or struct.unpack_from('<H', message)[0] != MESSAGE_ID:
        raise ValueError('expected a 2580-byte ID-18 message')
    return PlayerLoginMessage(bytes(message[2:4]), bytes(message[4:]))


def encode(message: PlayerLoginMessage) -> bytes:
    if len(message.unknown_header) != 2 or len(message.opaque_player_data) != BODY_SIZE:
        raise ValueError('invalid ID-18 raw fields')
    return struct.pack('<H', MESSAGE_ID) + message.unknown_header + message.opaque_player_data

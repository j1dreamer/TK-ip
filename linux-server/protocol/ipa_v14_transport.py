"""Bounded decoder for the first iOS v14 gateway message.

The client transport adds an encrypted 4-byte header, transforms all but the
last two bytes, then wraps the result in the N3 length prefix. The first
message is sent before the guard reply initializes the transport state, so a
new connection starts with zero state words. This decoder only reports the
control word, sequence, message ID, and length; it never returns or logs the
message body.
"""
from __future__ import annotations

from dataclasses import dataclass

try:
    from .ipa_v14_transport_tables import INVERSE_SUBSTITUTION, SUBSTITUTION, XOR_STREAM
except ImportError:  # direct execution from protocol/ on the VPS
    from ipa_v14_transport_tables import INVERSE_SUBSTITUTION, SUBSTITUTION, XOR_STREAM


@dataclass(frozen=True)
class DecodedFirstMessage:
    control_word: int
    sequence: int
    message_id: int
    message_length: int
    candidate_count: int


@dataclass(frozen=True)
class DecodeAttempt:
    status: str
    candidate_count: int
    decoded: DecodedFirstMessage | None = None


def _decrypt_byte(value: int, offset: int, key1: int, key2: int) -> int:
    mixed = value ^ XOR_STREAM[(key2 + offset) & 0x3FF]
    return INVERSE_SUBSTITUTION[(mixed + key1) & 0xFF]


def decode_first_message(body: bytes, seed0: int = 0, seed1: int = 0,
                         expected_message_id: int = 0x0001
                         ) -> DecodeAttempt:
    """Find and validate a control word without exposing decrypted payload.

    `body` excludes the 4-byte N3 length prefix. The transform leaves the last
    two bytes clear and derives both table offsets from the plaintext control
    word and the two per-connection seed words. The first send occurs before
    the ID-0x26 guard reply sets those seed words, so this path defaults to 0.
    """
    if not isinstance(body, (bytes, bytearray, memoryview)) or len(body) < 8:
        return DecodeAttempt("invalid_frame", 0)
    if len(SUBSTITUTION) != 256 or len(set(SUBSTITUTION)) != 256:
        raise RuntimeError("invalid iOS v14 substitution table")
    if len(XOR_STREAM) != 1024:
        raise RuntimeError("invalid iOS v14 XOR table")

    encrypted = bytes(body)
    candidates: list[tuple[int, int, int]] = []
    seed0 &= 0xFFFFFFFF
    seed1 &= 0xFFFFFFFF

    # The control word is itself encrypted. Brute-force only its 16-bit domain,
    # and reject candidates after decoding the 16-bit control and message ID.
    for control in range(0x10000):
        key1 = (3 * (seed0 + control) + seed1) & 0xFF
        key2 = (seed1 + 4 * seed0 + 3 * control) & 0x3FF
        decoded_prefix = bytes(
            _decrypt_byte(encrypted[offset], offset, key1, key2)
            for offset in range(6)
        )
        if int.from_bytes(decoded_prefix[0:2], "little") != control:
            continue
        if int.from_bytes(decoded_prefix[4:6], "little") != expected_message_id:
            continue
        candidates.append((control, key1, key2))

    if not candidates:
        return DecodeAttempt("no_match", 0)
    if len(candidates) != 1:
        return DecodeAttempt("ambiguous", len(candidates))

    control, key1, key2 = candidates[0]
    decoded_header = bytes(
        _decrypt_byte(encrypted[offset], offset, key1, key2)
        for offset in range(6)
    )
    message_length = len(encrypted) - 4
    return DecodeAttempt(
        "ok",
        len(candidates),
        DecodedFirstMessage(
            control_word=control,
            sequence=int.from_bytes(decoded_header[2:4], "little"),
            message_id=int.from_bytes(decoded_header[4:6], "little"),
            message_length=message_length,
            candidate_count=len(candidates),
        ),
    )

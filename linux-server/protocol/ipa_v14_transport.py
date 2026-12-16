"""Bounded decoder for the first iOS v14 gateway message.

The client transforms the 4-byte transport header and application message with
two per-connection state words. A VPS capture shows that assuming zero state is
not valid for every session, so this diagnostic searches the effective table
offsets and accepts only the statically observed 196-byte ID-1 message shape.
Decrypted fields stay in memory and are never returned or logged.
"""
from __future__ import annotations

from dataclasses import dataclass

try:
    from .ipa_v14_transport_tables import INVERSE_SUBSTITUTION, SUBSTITUTION, XOR_STREAM
except ImportError:  # direct execution from protocol/ on the VPS
    from ipa_v14_transport_tables import INVERSE_SUBSTITUTION, SUBSTITUTION, XOR_STREAM


TRANSPORT_HEADER_LENGTH = 4
FIRST_APPLICATION_MESSAGE_LENGTH = 196
FIRST_FRAME_BODY_LENGTH = TRANSPORT_HEADER_LENGTH + FIRST_APPLICATION_MESSAGE_LENGTH
TRANSFORMED_LENGTH = FIRST_FRAME_BODY_LENGTH - 2

# C-string destinations observed in CClientNetIO::OnNetEventConnect. These
# bounds validate the packet shape without exposing any field contents.
_FIRST_MESSAGE_CSTRINGS = ((2, 50), (53, 20), (92, 50), (143, 46))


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


def _has_first_message_shape(message: bytes, expected_message_id: int) -> bool:
    if len(message) != FIRST_APPLICATION_MESSAGE_LENGTH:
        return False
    if int.from_bytes(message[:2], "little") != expected_message_id:
        return False
    return all(
        message.find(b"\0", start, start + capacity + 1) >= 0
        for start, capacity in _FIRST_MESSAGE_CSTRINGS
    )


def decode_first_message(body: bytes,
                         expected_message_id: int = 0x0001) -> DecodeAttempt:
    """Infer the effective transform keys and validate the first ID-1 packet.

    ``body`` excludes the 4-byte N3 length prefix. The last two bytes are not
    transformed by the client. Candidate decrypted bytes, including all login
    fields, are checked only in memory and never returned to the caller.
    """
    if not isinstance(body, (bytes, bytearray, memoryview)) or len(body) != FIRST_FRAME_BODY_LENGTH:
        return DecodeAttempt("invalid_frame", 0)
    if len(SUBSTITUTION) != 256 or len(set(SUBSTITUTION)) != 256:
        raise RuntimeError("invalid iOS v14 substitution table")
    if len(INVERSE_SUBSTITUTION) != 256 or len(XOR_STREAM) != 1024:
        raise RuntimeError("invalid iOS v14 inverse/XOR table")

    encrypted = bytes(body)
    candidates: list[tuple[int, int, int]] = []

    # The 8-bit and 10-bit effective offsets cover every possible pair of
    # transport state words. For each pair, check the encrypted control word,
    # message ID, and the four bounded C-string terminators from the known
    # OnNetEventConnect layout. No candidate payload is retained after return.
    for key2 in range(0x400):
        x0 = XOR_STREAM[key2]
        x1 = XOR_STREAM[(key2 + 1) & 0x3FF]
        x4 = XOR_STREAM[(key2 + 4) & 0x3FF]
        x5 = XOR_STREAM[(key2 + 5) & 0x3FF]
        for key1 in range(0x100):
            control = (
                INVERSE_SUBSTITUTION[((encrypted[0] ^ x0) + key1) & 0xFF]
                | (INVERSE_SUBSTITUTION[((encrypted[1] ^ x1) + key1) & 0xFF] << 8)
            )
            message_id = (
                INVERSE_SUBSTITUTION[((encrypted[4] ^ x4) + key1) & 0xFF]
                | (INVERSE_SUBSTITUTION[((encrypted[5] ^ x5) + key1) & 0xFF] << 8)
            )
            if message_id != expected_message_id:
                continue

            decoded = bytearray(FIRST_FRAME_BODY_LENGTH)
            for offset in range(TRANSFORMED_LENGTH):
                decoded[offset] = _decrypt_byte(encrypted[offset], offset, key1, key2)
            decoded[TRANSFORMED_LENGTH:] = encrypted[TRANSFORMED_LENGTH:]
            application_message = bytes(decoded[TRANSPORT_HEADER_LENGTH:])
            if not _has_first_message_shape(application_message, expected_message_id):
                continue

            sequence = decoded[2] | (decoded[3] << 8)
            # Keep only numeric metadata; discard the decrypted message now.
            candidates.append((control, sequence, message_id))

    if not candidates:
        return DecodeAttempt("no_match", 0)
    if len(candidates) != 1:
        return DecodeAttempt("ambiguous", len(candidates))

    control, sequence, message_id = candidates[0]
    return DecodeAttempt(
        "ok",
        1,
        DecodedFirstMessage(
            control_word=control,
            sequence=sequence,
            message_id=message_id,
            message_length=FIRST_APPLICATION_MESSAGE_LENGTH,
            candidate_count=1,
        ),
    )

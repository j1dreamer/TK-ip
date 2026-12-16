"""Bounded decoder for the first iOS v14 gateway message.

The client transforms the 4-byte transport header and application message with
two per-connection state words. A VPS capture shows that assuming zero state is
not valid for every session, so this diagnostic searches the effective table
offsets and accepts only the statically observed 196-byte ID-1 message shape.
Decrypted fields stay in memory and are never returned or logged.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import struct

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
class TransportState:
    """Affine key bases inferred for one connection; keep out of repr/logs."""

    key1_base: int = field(repr=False)
    key2_base: int = field(repr=False)

    def with_state_word1(self, value: int) -> "TransportState":
        """Apply the client-observed update to NetInfo state word s1."""
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 0xFFFFFFFF:
            raise ValueError("state word must be an unsigned 32-bit integer")
        # The bases are (3*s0+s1) mod 256 and (4*s0+s1) mod 1024.
        # Their difference gives s0 mod 256, sufficient because 4*256=1024.
        state0_low = (self.key2_base - self.key1_base) & 0xFF
        return TransportState(
            key1_base=(3 * state0_low + value) & 0xFF,
            key2_base=(4 * state0_low + value) & 0x3FF,
        )


@dataclass(frozen=True)
class DecodedFirstMessage:
    control_word: int
    sequence: int
    message_id: int
    message_length: int
    candidate_count: int
    transport_state: TransportState = field(repr=False, compare=False)


@dataclass(frozen=True)
class DecodeAttempt:
    status: str
    candidate_count: int
    decoded: DecodedFirstMessage | None = None


@dataclass(frozen=True)
class DecodedClientMessage:
    control_word: int
    sequence: int
    message_id: int
    application_message: bytes = field(repr=False, compare=False)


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
    candidates: list[tuple[int, int, int, int, int]] = []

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
            key1_base = (key1 - 3 * control) & 0xFF
            key2_base = (key2 - 3 * control) & 0x3FF
            candidates.append((control, sequence, message_id, key1_base, key2_base))

    if not candidates:
        return DecodeAttempt("no_match", 0)
    if len(candidates) != 1:
        return DecodeAttempt("ambiguous", len(candidates))

    control, sequence, message_id, key1_base, key2_base = candidates[0]
    return DecodeAttempt(
        "ok",
        1,
        DecodedFirstMessage(
            control_word=control,
            sequence=sequence,
            message_id=message_id,
            message_length=FIRST_APPLICATION_MESSAGE_LENGTH,
            candidate_count=1,
            transport_state=TransportState(key1_base, key2_base),
        ),
    )


def decode_client_message(body: bytes, state: TransportState,
                          expected_message_id: int | None = None
                          ) -> DecodedClientMessage | None:
    """Decrypt a later client message in memory; never log its payload.

    The first packet supplies the affine key bases. The control word remains
    encrypted, so this searches its 16-bit domain and accepts a unique match.
    """
    if not isinstance(body, (bytes, bytearray, memoryview)) or len(body) < 8:
        return None
    if not isinstance(state, TransportState):
        raise TypeError("state must be TransportState")
    if expected_message_id is not None and not 0 <= expected_message_id <= 0xFFFF:
        raise ValueError("expected message ID must be an unsigned 16-bit integer")

    encrypted = bytes(body)
    matches: list[tuple[int, int, int]] = []
    for control in range(0x10000):
        key1 = (state.key1_base + 3 * control) & 0xFF
        key2 = (state.key2_base + 3 * control) & 0x3FF
        header = tuple(_decrypt_byte(encrypted[i], i, key1, key2) for i in range(6))
        if header[0] | (header[1] << 8) != control:
            continue
        message_id = header[4] | (header[5] << 8)
        if expected_message_id is not None and message_id != expected_message_id:
            continue
        sequence = header[2] | (header[3] << 8)
        matches.append((control, sequence, message_id))

    if len(matches) != 1:
        return None

    control, sequence, message_id = matches[0]
    key1 = (state.key1_base + 3 * control) & 0xFF
    key2 = (state.key2_base + 3 * control) & 0x3FF
    plain = bytearray(len(encrypted))
    for offset in range(len(encrypted) - 2):
        plain[offset] = _decrypt_byte(encrypted[offset], offset, key1, key2)
    plain[-2:] = encrypted[-2:]
    application_message = bytes(plain[4:])
    if len(application_message) < 2 or int.from_bytes(application_message[:2], "little") != message_id:
        return None
    return DecodedClientMessage(control, sequence, message_id, application_message)


def encode_server_message(application_message: bytes, state: TransportState,
                          control_word: int, sequence: int) -> bytes:
    """Encrypt one short server message using the inferred client state.

    The returned bytes are the transport body without the outer N3 length
    prefix; pass them to ``protocol.transport.write_message``. This encoder is
    a protocol probe until a live IPA accepts a server reply.
    """
    if not isinstance(application_message, (bytes, bytearray, memoryview)):
        raise TypeError("application_message must be bytes-like")
    if not isinstance(state, TransportState):
        raise TypeError("state must be TransportState")
    if len(application_message) < 2 or len(application_message) > 0x7FFC:
        raise ValueError("application message must fit one N3 frame")
    for name, value in (("control_word", control_word), ("sequence", sequence)):
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 0xFFFF:
            raise ValueError(f"{name} must be an unsigned 16-bit integer")

    plain = bytearray(struct.pack("<HH", control_word, sequence) + bytes(application_message))
    key1 = (state.key1_base + 3 * control_word) & 0xFF
    key2 = (state.key2_base + 3 * control_word) & 0x3FF
    for offset in range(len(plain) - 2):
        plain[offset] = ((SUBSTITUTION[plain[offset]] - key1) & 0xFF) ^ XOR_STREAM[(key2 + offset) & 0x3FF]
    return bytes(plain)

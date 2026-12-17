"""Structure checks for the supplied iOS v14 client protocol.

This module only handles fields whose offsets and lengths were recovered
from the IPA and the matching legacy manager. The ID-only DATA_READY helper is
a static candidate; login/battle responses and live authentication are not
implemented, and this module does not claim a service is playable.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import struct


LOGIN_EVENT = 0x01
LOGIN_SUCCESS = 0x04
ITEM_LIST = 0x10
QUEST_DATA = 0x11
PVE_DATA = 0x12
TEAM_LIST = 0x14
DATA_READY = 0x18
SERVER_CONNECT = 0xDA
CLIENT_CONNECT_ACK = 0xDD
GUARD_PASSWORD = 0x26
GUARD_PASSWORD_REPLY = 0x26
GUARD_PASSWORD_WRONG = 0x29
BATTLE_START = 0x32
BATTLE_DATA = 0x33
BATTLE_END = 0x3A
BATTLE_RESULT = 0x3B

# Total message sizes emitted by hp_servermanager.exe for the matching startup
# sequence. The first word (message ID) is included in each size.
LEGACY_BOOTSTRAP_TOTAL_LENGTHS = {
    LOGIN_SUCCESS: 0x1E4,
    TEAM_LIST: 0x112,
    ITEM_LIST: 0x602,
    QUEST_DATA: 0x7C,
    PVE_DATA: 0xA14,
}

_U16 = struct.Struct('<H')
_BATTLE_END_PREFIX = 0x14
_BATTLE_END_EVENT_SIZE = 6
_BATTLE_DATA_PREFIX = 0x1C
_BATTLE_DATA_PRIMARY_SIZE = 0x18
_BATTLE_DATA_AUXILIARY_SIZE = 0x0C
_BATTLE_RESULT_PREFIX = 0x78


@dataclass(frozen=True)
class OpaqueServerMessage:
    """A length-checked startup message whose application fields are opaque."""

    message_id: int
    raw: bytes = field(repr=False)


@dataclass(frozen=True)
class LoginEvent:
    """The observed ID-0x01 event with its guard-input dword left opaque."""

    opaque_guard_dword: int
    raw: bytes = field(repr=False)


@dataclass(frozen=True)
class ConnectAck:
    """The 24-byte ID-0xDD client reply; both dwords remain opaque."""

    client_value: int
    echoed_server_value: int
    raw: bytes = field(repr=False)


@dataclass(frozen=True)
class BattleStartRequest:
    """The 28-byte client request with only observed scalar offsets decoded."""

    word_02: int
    byte_17: int
    byte_18: int
    byte_19: int
    raw: bytes = field(repr=False)


@dataclass(frozen=True)
class BattleDataResponse:
    """Length-checked battle layout; record fields remain opaque."""

    primary_count: int
    auxiliary_count: int
    prefix: bytes = field(repr=False)
    primary_records: tuple[bytes, ...] = field(repr=False)
    auxiliary_records: tuple[bytes, ...] = field(repr=False)


@dataclass(frozen=True)
class BattleResultResponse:
    """Length-checked result payload with three opaque record lists."""

    count_21: int
    count_22: int
    count_23: int
    prefix: bytes = field(repr=False)
    list_21_records: tuple[bytes, ...] = field(repr=False)
    list_22_records: tuple[bytes, ...] = field(repr=False)
    list_23_records: tuple[bytes, ...] = field(repr=False)


@dataclass(frozen=True)
class BattleEndRequest:
    """Structurally decoded client report; event records remain opaque."""

    result_byte: int
    event_count: int
    event_area: bytes = field(repr=False)
    event_records: tuple[bytes, ...] = field(repr=False)
    prefix: bytes = field(repr=False)


@dataclass(frozen=True)
class GuardPasswordRequest:
    """The fixed-size IPA guard request; dword meanings remain opaque."""

    selected_indices: tuple[int, int, int, int]
    reserved: bytes = field(repr=False)
    opaque_login_dword: int
    opaque_client_dword: int
    raw: bytes = field(repr=False)


@dataclass(frozen=True)
class GuardServerMessage:
    """A guard reply ID with opaque bytes and observed success fields, if any."""

    message_id: int
    field_at_8: int | None
    field_at_16: int | None
    raw: bytes = field(repr=False)


def _message_id(raw: bytes) -> int:
    if not isinstance(raw, (bytes, bytearray, memoryview)) or len(raw) < 2:
        raise ValueError('message must contain a 16-bit ID')
    return _U16.unpack_from(raw)[0]


def build_data_ready_candidate() -> bytes:
    """Build the statically supported ID-only DATAOK candidate.

    The IPA registers ID 0x18 with zero length/type-mask settings and its
    callback does not inspect the body. Live acceptance is still unverified.
    """
    return _U16.pack(DATA_READY)


def build_connect_event_candidate(server_value: int) -> bytes:
    """Build a 12-byte ID-0xDA event containing the field read by the IPA.

    The receiver directly reads a dword at packet offset +8. Other fields and
    live acceptance of this minimal packet remain unknown.
    """
    if isinstance(server_value, bool) or not isinstance(server_value, int) or not 0 <= server_value <= 0xFFFFFFFF:
        raise ValueError('server value must be an unsigned 32-bit integer')
    packet = bytearray(0x0C)
    _U16.pack_into(packet, 0, SERVER_CONNECT)
    struct.pack_into('<I', packet, 8, server_value)
    return bytes(packet)


def decode_connect_ack(raw: bytes) -> ConnectAck:
    """Decode the client's observed 24-byte ID-0xDD connect acknowledgement."""
    if _message_id(raw) != CLIENT_CONNECT_ACK:
        raise ValueError('unexpected connect-acknowledgement ID')
    if len(raw) != 0x18:
        raise ValueError('connect acknowledgement must be 0x18 bytes')
    return ConnectAck(
        client_value=struct.unpack_from('<I', raw, 4)[0],
        echoed_server_value=struct.unpack_from('<I', raw, 8)[0],
        raw=bytes(raw),
    )


def decode_guard_password_request(raw: bytes) -> GuardPasswordRequest:
    """Decode the observed 20-byte ID-0x26 request without guessing field meaning."""
    if _message_id(raw) != GUARD_PASSWORD:
        raise ValueError('unexpected guard-password request ID')
    if len(raw) != 0x14:
        raise ValueError('guard-password request must be 0x14 bytes')
    indices = tuple(raw[2:6])
    if any(index >= 48 for index in indices):
        raise ValueError('guard-password index is outside the observed 0..47 range')
    if len(set(indices)) != 4:
        raise ValueError('guard-password indices must be distinct')
    opaque_login_dword, = struct.unpack_from('<I', raw, 0x0C)
    opaque_client_dword, = struct.unpack_from('<I', raw, 0x10)
    return GuardPasswordRequest(
        selected_indices=indices,
        reserved=bytes(raw[6:8]),
        opaque_login_dword=opaque_login_dword,
        opaque_client_dword=opaque_client_dword,
        raw=bytes(raw),
    )


def decode_login_event(raw: bytes) -> LoginEvent:
    """Validate the observed ID-0x01 packet span read by the IPA callback."""
    if _message_id(raw) != LOGIN_EVENT:
        raise ValueError('unexpected player-login event ID')
    if len(raw) < 0xC2:
        raise ValueError('player-login event is shorter than the observed read span')
    opaque_guard_dword, = struct.unpack_from('<I', raw, 0x4C)
    return LoginEvent(opaque_guard_dword=opaque_guard_dword, raw=bytes(raw))


def decode_guard_server_message(raw: bytes) -> GuardServerMessage:
    """Decode the observed 0x26 success or 0x29 wrong-guard response shape.

    The iOS success callback reads dwords at +8 and +0x10, so its packet must
    cover those bytes. The values are returned without assigning semantics.
    The wrong-guard callback does not read response fields in the traced path.
    """
    message_id = _message_id(raw)
    if message_id == GUARD_PASSWORD_REPLY:
        if len(raw) < 0x14:
            raise ValueError('guard-password reply must cover the observed fields through byte 0x13')
        field_at_8, = struct.unpack_from('<I', raw, 8)
        field_at_16, = struct.unpack_from('<I', raw, 0x10)
        return GuardServerMessage(message_id, field_at_8, field_at_16, bytes(raw))
    if message_id == GUARD_PASSWORD_WRONG:
        return GuardServerMessage(message_id, None, None, bytes(raw))
    raise ValueError('unexpected guard-server message ID')


def validate_bootstrap_message(raw: bytes) -> OpaqueServerMessage:
    """Check a known iOS bootstrap ID against the legacy total send length."""
    message_id = _message_id(raw)
    expected = LEGACY_BOOTSTRAP_TOTAL_LENGTHS.get(message_id)
    if expected is None:
        raise ValueError('message ID is not a mapped iOS bootstrap response')
    if len(raw) != expected:
        raise ValueError('bootstrap message length does not match the mapped send size')
    return OpaqueServerMessage(message_id=message_id, raw=bytes(raw))


def decode_battle_start(raw: bytes) -> BattleStartRequest:
    """Validate only the observed ID and fixed 0x1c-byte request size."""
    if _message_id(raw) != BATTLE_START:
        raise ValueError('unexpected battle-start message ID')
    if len(raw) != 0x1C:
        raise ValueError('battle-start request must be 0x1c bytes')
    return BattleStartRequest(
        word_02=struct.unpack_from('<H', raw, 2)[0],
        byte_17=raw[0x17],
        byte_18=raw[0x18],
        byte_19=raw[0x19],
        raw=bytes(raw),
    )


def decode_battle_data(raw: bytes) -> BattleDataResponse:
    """Validate the ID-0x33 layout emitted by the legacy manager.

    The IPA consumes a 0x1c-byte prefix, 24-byte primary records and 12-byte
    auxiliary records. Scalar meanings and gameplay validity are not inferred.
    """
    if _message_id(raw) != BATTLE_DATA:
        raise ValueError('unexpected battle-data message ID')
    if len(raw) < _BATTLE_DATA_PREFIX:
        raise ValueError('battle-data response is shorter than its prefix')

    primary_count = raw[0x18]
    auxiliary_count = raw[0x1A]
    expected = (_BATTLE_DATA_PREFIX
                + primary_count * _BATTLE_DATA_PRIMARY_SIZE
                + auxiliary_count * _BATTLE_DATA_AUXILIARY_SIZE)
    if primary_count > 5:
        raise ValueError('battle-data primary count exceeds the observed maximum')
    if len(raw) != expected:
        raise ValueError('battle-data response length does not match its counts')

    primary_end = _BATTLE_DATA_PREFIX + primary_count * _BATTLE_DATA_PRIMARY_SIZE
    primary = tuple(
        bytes(raw[offset:offset + _BATTLE_DATA_PRIMARY_SIZE])
        for offset in range(_BATTLE_DATA_PREFIX, primary_end,
                            _BATTLE_DATA_PRIMARY_SIZE)
    )
    auxiliary = tuple(
        bytes(raw[offset:offset + _BATTLE_DATA_AUXILIARY_SIZE])
        for offset in range(primary_end, expected, _BATTLE_DATA_AUXILIARY_SIZE)
    )
    return BattleDataResponse(
        primary_count=primary_count,
        auxiliary_count=auxiliary_count,
        prefix=bytes(raw[:_BATTLE_DATA_PREFIX]),
        primary_records=primary,
        auxiliary_records=auxiliary,
    )


def decode_battle_result(raw: bytes) -> BattleResultResponse:
    """Validate the manager's observed ID-0x3b total-length equation."""
    if _message_id(raw) != BATTLE_RESULT:
        raise ValueError('unexpected battle-result message ID')
    if len(raw) < _BATTLE_RESULT_PREFIX:
        raise ValueError('battle-result response is shorter than its fixed prefix')

    count_21, count_22, count_23 = raw[0x21], raw[0x22], raw[0x23]
    if count_21 > 20 or count_22 > 2:
        raise ValueError('battle-result list count exceeds the observed maximum')
    expected = (_BATTLE_RESULT_PREFIX + 4 * count_21
                + 4 * count_22 + 8 * count_23)
    if len(raw) != expected:
        raise ValueError('battle-result length does not match its count fields')
    list_21_end = _BATTLE_RESULT_PREFIX + 4 * count_21
    list_22_end = list_21_end + 4 * count_22
    return BattleResultResponse(
        count_21=count_21,
        count_22=count_22,
        count_23=count_23,
        prefix=bytes(raw[:_BATTLE_RESULT_PREFIX]),
        list_21_records=tuple(
            bytes(raw[offset:offset + 4])
            for offset in range(_BATTLE_RESULT_PREFIX, list_21_end, 4)
        ),
        list_22_records=tuple(
            bytes(raw[offset:offset + 4])
            for offset in range(list_21_end, list_22_end, 4)
        ),
        list_23_records=tuple(
            bytes(raw[offset:offset + 8])
            for offset in range(list_22_end, expected, 8)
        ),
    )


def decode_battle_end(raw: bytes) -> BattleEndRequest:
    """Apply the legacy manager's exact ID-0x3a length equation.

    The verified equation is `0x14 + raw[4] + 6 * raw[3]`. Bytes in the
    six-byte event records are deliberately not assigned gameplay meanings.
    """
    if _message_id(raw) != BATTLE_END:
        raise ValueError('unexpected battle-end message ID')
    if len(raw) < _BATTLE_END_PREFIX:
        raise ValueError('battle-end request is shorter than its fixed prefix')

    event_count = raw[3]
    event_area_size = raw[4]
    expected = (_BATTLE_END_PREFIX + event_area_size
                + _BATTLE_END_EVENT_SIZE * event_count)
    if len(raw) != expected:
        raise ValueError('battle-end request length does not match its count fields')

    event_area_end = _BATTLE_END_PREFIX + event_area_size
    records = tuple(
        bytes(raw[offset:offset + _BATTLE_END_EVENT_SIZE])
        for offset in range(event_area_end, expected, _BATTLE_END_EVENT_SIZE)
    )
    return BattleEndRequest(
        result_byte=raw[2],
        event_count=event_count,
        event_area=bytes(raw[_BATTLE_END_PREFIX:event_area_end]),
        event_records=records,
        prefix=bytes(raw[:_BATTLE_END_PREFIX]),
    )

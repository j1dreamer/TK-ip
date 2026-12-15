"""Database mapping for the legacy player's PvE state.

The column order, blob widths, and client payload span are recovered from the
matching Windows manager and iOS v14 client. This module handles persistence
and byte placement only; it does not calculate battle outcomes or rewards.
"""
from __future__ import annotations

from dataclasses import dataclass
import struct

from account_repository import _query

PVE_DATA_ID = 0x12
PVE_CLIENT_BODY_SIZE = 0xA10
PVE_CLIENT_PACKET_SIZE = 0xA14

_DB_FIELDS = (
    ('LEVEL_SCORE', 'level_score', 0xA0),
    ('STAT_ONCE', 'stat_once', 0x278),
    ('STAT_DAILY', 'stat_daily', 0x278),
    ('TOKEN', 'token', 0x40),
    ('COMBOSK', 'combosk', 0x40),
    ('STAT_WEEKLY', 'stat_weekly', 0x284),
    ('STAT_MARKET', 'stat_market', 0x284),
)

# The legacy loader zeroes the 0xa10-byte client state before binding columns.
# These offsets preserve the observed gaps instead of concatenating blobs.
_CLIENT_FIELDS = (
    ('level_score', 0x000, 0xA0),
    ('stat_once', 0x0A0, 0x278),
    ('stat_daily', 0x318, 0x278),
    ('token', 0x990, 0x40),
    ('combosk', 0x9D0, 0x40),
)


@dataclass(frozen=True)
class PveState:
    level_score: bytes
    stat_once: bytes
    stat_daily: bytes
    token: bytes
    combosk: bytes
    stat_weekly: bytes
    stat_market: bytes


def _player_id(value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 2147483647:
        raise ValueError('invalid player ID')
    return value


def _load_blob(value, size: int, name: str) -> bytes:
    # The legacy callback clears its destination first. SQL NULL and shorter
    # blobs therefore leave a zero-filled tail in the recovered output buffer.
    if value is None:
        return bytes(size)
    if not isinstance(value, (bytes, bytearray, memoryview)):
        raise TypeError(f'{name} must be a binary database value')
    data = bytes(value)
    if len(data) > size:
        raise ValueError(f'{name} exceeds its observed legacy width')
    return data.ljust(size, b'\0')


def load_pve_state(connection, player_id: int) -> PveState | None:
    """Load one player's seven persisted PvE blobs in the legacy column order."""
    player_id = _player_id(player_id)
    columns = ', '.join(column for column, _, _ in _DB_FIELDS)
    rows = _query(
        connection,
        f'SELECT {columns} FROM hp_game_head.t_player_pve WHERE PLAYER_ID = %s',
        (player_id,),
    )
    if not rows:
        return None
    if len(rows) != 1 or len(rows[0]) != len(_DB_FIELDS):
        raise RuntimeError('unexpected PvE database result shape')
    values = {
        attr: _load_blob(value, size, column)
        for (column, attr, size), value in zip(_DB_FIELDS, rows[0])
    }
    return PveState(**values)


def save_pve_state(connection, player_id: int, state: PveState) -> None:
    """Persist a full legacy PvE snapshot; partial or malformed blobs are rejected."""
    player_id = _player_id(player_id)
    if not isinstance(state, PveState):
        raise TypeError('state must be PveState')
    blobs = []
    for _column, attr, size in _DB_FIELDS:
        value = getattr(state, attr)
        if not isinstance(value, bytes) or len(value) != size:
            raise ValueError(f'{attr} must be exactly {size} bytes')
        blobs.append(value)
    placeholders = ', '.join(['%s'] * (len(blobs) + 1))
    _query(
        connection,
        f'CALL hp_game_head.P_UPDATE_PLAYER_PVE2({placeholders})',
        (player_id, *blobs),
    )
    if load_pve_state(connection, player_id) != state:
        raise RuntimeError('PvE database write did not match the submitted state')


def encode_pve_data_message(state: PveState) -> bytes:
    """Encode the observed iOS ID-0x12 payload from persisted player state."""
    if not isinstance(state, PveState):
        raise TypeError('state must be PveState')
    body = bytearray(PVE_CLIENT_BODY_SIZE)
    for attr, offset, size in _CLIENT_FIELDS:
        value = getattr(state, attr)
        if not isinstance(value, bytes) or len(value) != size:
            raise ValueError(f'{attr} must be exactly {size} bytes')
        body[offset:offset + size] = value
    # The iOS receiver copies from packet + 4; bytes +2..+3 are not consumed.
    packet = struct.pack('<H', PVE_DATA_ID) + b'\0\0' + body
    if len(packet) != PVE_CLIENT_PACKET_SIZE:
        raise AssertionError('invalid iOS PvE packet size')
    return packet

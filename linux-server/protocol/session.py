"""Experimental gateway login sequencing; no networking or authentication."""
from enum import Enum, auto

from .manager_login import build_manager_request, normalize_android_192
from .manager_status import parse_manager_login_status


class State(Enum):
    CONNECTED = auto()
    WAIT_MANAGER = auto()
    WAIT_PLAYER = auto()
    CLOSED = auto()


class LoginSession:
    def __init__(self, session_id: bytes):
        if len(session_id) != 8:
            raise ValueError('session ID must be eight bytes')
        self._session_id = bytes(session_id)
        self._manager_value = None
        self.state = State.CONNECTED

    def make_manager_request(self, message: bytes, *, peer_word: int, extra_word: int,
                             android_missing_word: int | None = None) -> bytes:
        if self.state is not State.CONNECTED:
            raise ValueError('login is not expected in this state')
        if len(message) == 192:
            if android_missing_word is None:
                raise ValueError('192-byte compatibility requires an explicit experimental word')
            message = normalize_android_192(message, android_missing_word)
        request = build_manager_request(message, self._session_id, peer_word, extra_word)
        self.state = State.WAIT_MANAGER
        return request

    def accept_manager_status(self, message: bytes) -> int:
        if self.state is not State.WAIT_MANAGER:
            raise ValueError('manager status is not expected in this state')
        result = parse_manager_login_status(message)
        if result.session != self._session_id:
            raise ValueError('manager status belongs to a different session')
        self._manager_value = result.manager_value
        self.state = State.WAIT_PLAYER if result.manager_reported_no_error else State.CLOSED
        return result.status

    def close(self):
        self._manager_value = None
        self.state = State.CLOSED

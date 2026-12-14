"""Experimental manager ID-3 status parsing based on gateway disassembly."""
from dataclasses import dataclass, field
import struct


@dataclass(frozen=True)
class ManagerLoginStatus:
    session: bytes = field(repr=False)
    manager_value: bytes = field(repr=False)
    status: int
    extra: bytes = field(repr=False)

    @property
    def manager_reported_no_error(self) -> bool:
        """Indicate manager's zero-error branch, not completed client login."""
        return self.status == 0


def parse_manager_login_status(message: bytes) -> ManagerLoginStatus:
    # The supplied manager constructs a 24-byte ID-3 message. Other builds
    # remain unverified, as does the semantic meaning of all fields.
    if len(message) != 24:
        raise ValueError('expected observed 24-byte ID-3 message')
    if struct.unpack_from('<H', message)[0] != 3:
        raise ValueError('unexpected message ID')
    status, = struct.unpack_from('<H', message, 20)
    return ManagerLoginStatus(bytes(message[4:12]), bytes(message[12:20]), status, bytes(message[22:]))


def encode_manager_login_status(session: bytes, manager_value: bytes, status: int) -> bytes:
    """Build the observed layout; caller supplies session IDs and status."""
    if len(session) != 8 or len(manager_value) != 8:
        raise ValueError('session and manager value must each be eight bytes')
    if not 0 <= status <= 0xffff:
        raise ValueError('status must be an unsigned 16-bit value')
    return struct.pack('<H2x8s8sH2x', 3, session, manager_value, status)

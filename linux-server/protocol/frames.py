"""Experimental N3 transport primitives recovered from an ARM client.

Encryption is not implemented; real traffic compatibility remains unverified.
"""
import struct

MAX_SINGLE_LENGTH = 32768
CONTINUATION = 0x80000000
MAX_MESSAGE_LENGTH = 8 * 1024 * 1024


def encode_frame(message: bytes) -> bytes:
    """Wrap bytes beginning with the two-byte message ID in a single frame."""
    if not 2 <= len(message) <= MAX_SINGLE_LENGTH:
        raise ValueError("message must contain an ID and fit in one frame")
    return struct.pack('<I', len(message)) + message


def encode_message(message: bytes) -> bytes:
    """Split with repeated IDs; multi-fragment sender behavior is unverified."""
    if not 2 <= len(message) <= MAX_MESSAGE_LENGTH:
        raise ValueError('invalid message length')
    message_id, body = message[:2], message[2:]
    chunk_size = MAX_SINGLE_LENGTH - 2
    if not body:
        return encode_frame(message)
    parts = []
    for offset in range(0, len(body), chunk_size):
        fragment = message_id + body[offset:offset + chunk_size]
        more = offset + chunk_size < len(body)
        parts.append(struct.pack('<I', len(fragment) | (CONTINUATION if more else 0)) + fragment)
    return b''.join(parts)


class FrameReader:
    def __init__(self):
        self._buffer = bytearray()
        self._partial = None

    def feed(self, data: bytes) -> list[bytes]:
        self._buffer.extend(data)
        messages = []
        while len(self._buffer) >= 4:
            word, = struct.unpack_from('<I', self._buffer)
            more = bool(word & CONTINUATION)
            length = word & ~CONTINUATION
            if not 2 <= length <= MAX_SINGLE_LENGTH:
                raise ValueError('invalid frame length')
            if len(self._buffer) < length + 4:
                break
            fragment = bytes(self._buffer[4:4 + length])
            del self._buffer[:4 + length]
            if self._partial is None:
                if more:
                    self._partial = bytearray(fragment)
                else:
                    messages.append(fragment)
            else:
                if fragment[:2] != self._partial[:2]:
                    raise ValueError('fragment message ID changed')
                if len(self._partial) + len(fragment) - 2 > MAX_MESSAGE_LENGTH:
                    raise ValueError('reassembled message too large')
                self._partial.extend(fragment[2:])
                if not more:
                    messages.append(bytes(self._partial))
                    self._partial = None
        return messages

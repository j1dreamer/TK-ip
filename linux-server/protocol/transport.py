"""Asyncio transport for the observed N3 length-prefixed framing.

This handles framing only. It does not decrypt traffic, authenticate accounts,
or establish that a peer is a compatible game client or manager.
"""
import asyncio
import struct

from .frames import CONTINUATION, MAX_MESSAGE_LENGTH, MAX_SINGLE_LENGTH, encode_message


async def read_message(reader: asyncio.StreamReader) -> bytes:
    """Read one complete message, including any continuation fragments."""
    assembled = None
    while True:
        header = await reader.readexactly(4)
        word, = struct.unpack('<I', header)
        more = bool(word & CONTINUATION)
        length = word & ~CONTINUATION
        if not 2 <= length <= MAX_SINGLE_LENGTH:
            raise ValueError('invalid frame length')
        fragment = await reader.readexactly(length)

        if assembled is None:
            if not more:
                return fragment
            assembled = bytearray(fragment)
        else:
            if fragment[:2] != assembled[:2]:
                raise ValueError('fragment message ID changed')
            if len(assembled) + len(fragment) - 2 > MAX_MESSAGE_LENGTH:
                raise ValueError('reassembled message too large')
            assembled.extend(fragment[2:])
            if not more:
                return bytes(assembled)


async def write_message(writer: asyncio.StreamWriter, message: bytes) -> None:
    """Write one framed message and wait until asyncio flushes its buffer."""
    writer.write(encode_message(message))
    await writer.drain()

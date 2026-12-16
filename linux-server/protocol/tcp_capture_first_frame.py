#!/usr/bin/env python3
"""Capture the first game TCP write without printing payload bytes.

This is a bounded diagnostic listener, not a game gateway. It records framing
metadata and attempts to decode only the first iOS v14 message ID. Payload
contents (which may include login fields) are never printed or saved. The
listener closes after the client goes idle.
"""
from __future__ import annotations

import argparse
import asyncio
import struct

try:
    from .ipa_v14_transport import decode_first_message
except ImportError:  # direct execution from protocol/ on the VPS
    from ipa_v14_transport import decode_first_message


async def run(bind: str, port: int, timeout: float, idle: float,
             max_bytes: int) -> int:
    received = asyncio.Event()
    server: asyncio.AbstractServer | None = None
    result = {"connected": False, "bytes": 0}

    async def handle(reader: asyncio.StreamReader,
                     writer: asyncio.StreamWriter) -> None:
        if received.is_set():
            writer.close()
            await writer.wait_closed()
            return
        result["connected"] = True
        data = bytearray()
        try:
            deadline = asyncio.get_running_loop().time() + timeout
            while len(data) < max_bytes:
                remaining = deadline - asyncio.get_running_loop().time()
                if remaining <= 0:
                    break
                try:
                    chunk = await asyncio.wait_for(
                        reader.read(min(4096, max_bytes - len(data))),
                        timeout=min(idle, remaining),
                    )
                except asyncio.TimeoutError:
                    break
                if not chunk:
                    break
                data.extend(chunk)
        finally:
            result["bytes"] = len(data)
            if len(data) < 4:
                print(f"TCP_BYTES_RECEIVED={len(data)}")
                print("NO_COMPLETE_4_BYTE_PREFIX")
            else:
                word, = struct.unpack_from("<I", data)
                declared = word & 0x7fffffff
                body = data[4:4 + min(declared, len(data) - 4)]
                body_bytes = len(data) - 4
                encrypted_word0 = struct.unpack_from("<H", body)[0] if len(body) >= 2 else None
                encrypted_word1 = struct.unpack_from("<H", body, 2)[0] if len(body) >= 4 else None
                print(f"TCP_BYTES_RECEIVED={len(data)}")
                print(f"PREFIX_U32_LE={word}")
                print(f"PREFIX_LENGTH_31BIT={declared}")
                print(f"BYTES_AFTER_4_BYTE_PREFIX={body_bytes}")
                print(f"PREFIX_EQUALS_REMAINING={declared == body_bytes}")
                print(f"PREFIX_MINUS_4_EQUALS_REMAINING={declared >= 4 and declared - 4 == body_bytes}")
                print(f"FRAME_BODY_BYTES_AVAILABLE={len(body)}")
                print("FRAME_TRUNCATED=" + str(len(body) < declared))
                if encrypted_word0 is not None:
                    print(f"ENCRYPTED_HEADER_WORD0_U16_LE=0x{encrypted_word0:04x}")
                if encrypted_word1 is not None:
                    print(f"ENCRYPTED_HEADER_WORD1_U16_LE=0x{encrypted_word1:04x}")
                print(f"APPLICATION_MESSAGE_BYTES_AFTER_TRANSPORT_HEADER={max(0, len(body) - 4)}")
                attempt = decode_first_message(body) if len(body) == declared else None
                if attempt is None:
                    print("DECODE_STATUS=TRUNCATED_FRAME")
                elif attempt.status != "ok":
                    print(f"DECODE_STATUS={attempt.status.upper()}_WITH_INFERRED_KEYS")
                    print(f"DECODE_CANDIDATES={attempt.candidate_count}")
                else:
                    decoded = attempt.decoded
                    assert decoded is not None
                    print("DECODE_STATUS=OK_WITH_INFERRED_KEYS")
                    print(f"DECODED_CONTROL_WORD_U16_LE=0x{decoded.control_word:04x}")
                    print(f"DECODED_SEQUENCE_U16_LE={decoded.sequence}")
                    print(f"APPLICATION_MESSAGE_ID=0x{decoded.message_id:04x}")
                    print(f"APPLICATION_MESSAGE_LENGTH={decoded.message_length}")
                    print(f"DECODE_CANDIDATES={decoded.candidate_count}")
                print("PAYLOAD_NOT_LOGGED")
        writer.close()
        await writer.wait_closed()
        received.set()

    server = await asyncio.start_server(handle, bind, port)
    print(f"CAPTURE_LISTENING {bind}:{port} timeout={timeout:g}s idle={idle:g}s")
    try:
        await asyncio.wait_for(received.wait(), timeout=timeout)
    except asyncio.TimeoutError:
        print("NO_CLIENT_CONNECTION")
    finally:
        server.close()
        await server.wait_closed()
    return 0 if result["connected"] else 2


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8902)
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument("--idle", type=float, default=1.5)
    parser.add_argument("--max-bytes", type=int, default=65536)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be in 1..65535")
    if not 1 <= args.timeout <= 600 or not 0.1 <= args.idle <= 30:
        parser.error("timeout must be 1..600 and idle must be 0.1..30 seconds")
    if not 4 <= args.max_bytes <= 1024 * 1024:
        parser.error("max-bytes must be 4..1048576")
    raise SystemExit(asyncio.run(run(args.bind, args.port, args.timeout,
                                    args.idle, args.max_bytes)))


if __name__ == "__main__":
    main()

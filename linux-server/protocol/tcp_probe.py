#!/usr/bin/env python3
"""One-shot TCP probe for the first six bytes sent by the iOS client.

Only integer interpretations are printed; payload bytes are never logged.
The listener closes after one connection or the configured timeout.
"""
from __future__ import annotations

import argparse
import asyncio


async def run(bind: str, port: int, timeout: float) -> int:
    received = asyncio.Event()
    server = None
    result = {"got_bytes": False}

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if received.is_set():
            writer.close()
            await writer.wait_closed()
            return
        server.close()
        try:
            raw = await asyncio.wait_for(reader.readexactly(6), timeout=5)
            result["got_bytes"] = True
            print(f"first_u16_le={int.from_bytes(raw[:2], 'little')}")
            print(f"first_u32_le={int.from_bytes(raw[:4], 'little')}")
            print(f"u16_at_plus4_le={int.from_bytes(raw[4:6], 'little')}")
            print(f"candidate_length_31bit={int.from_bytes(raw[:4], 'little') & 0x7fffffff}")
        except asyncio.IncompleteReadError as exc:
            print(f"only_{len(exc.partial)}_bytes_received")
        except asyncio.TimeoutError:
            print("connected_but_no_bytes_within_5s")
        finally:
            writer.close()
            await writer.wait_closed()
            received.set()

    server = await asyncio.start_server(handle, bind, port)
    print(f"PROBE_LISTENING {bind}:{port} timeout={timeout:g}s")
    try:
        await asyncio.wait_for(received.wait(), timeout=timeout)
    except asyncio.TimeoutError:
        print("NO_CLIENT_CONNECTION")
    finally:
        server.close()
        await server.wait_closed()
    return 0 if result["got_bytes"] else 2


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8902)
    parser.add_argument("--timeout", type=float, default=120)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be in 1..65535")
    if not 1 <= args.timeout <= 600:
        parser.error("timeout must be in 1..600 seconds")
    raise SystemExit(asyncio.run(run(args.bind, args.port, args.timeout)))


if __name__ == "__main__":
    main()

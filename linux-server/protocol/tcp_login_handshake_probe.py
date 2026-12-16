#!/usr/bin/env python3
"""One-shot IPA login/guard protocol probe; not a production game gateway.

This accepts one client, decodes the first packet in memory, sends the
smallest statically bounded ID-1 login event, and if the IPA emits a valid
20-byte ID-0x26 request, sends a zero-filled ID-0x26 reply. It never checks
credentials, writes the database, logs packet contents, or persists traffic.
The synthetic replies test transport and callback progression only.
"""
from __future__ import annotations

import argparse
import asyncio
import struct
import sys
from pathlib import Path

try:
    from .ios_v14 import decode_guard_password_request, decode_login_event
    from .ipa_v14_transport import (
        decode_client_message,
        decode_first_message,
        encode_server_message,
    )
    from .transport import read_message, write_message
except ImportError:  # direct execution from protocol/ on the VPS
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from protocol.ios_v14 import decode_guard_password_request, decode_login_event
    from protocol.ipa_v14_transport import (
        decode_client_message,
        decode_first_message,
        encode_server_message,
    )
    from protocol.transport import read_message, write_message


LOGIN_EVENT_ID = 0x0001
LOGIN_EVENT_MINIMUM_LENGTH = 0xC2
GUARD_ID = 0x0026
GUARD_MESSAGE_LENGTH = 0x14


def _candidate_login_event() -> bytes:
    message = bytearray(LOGIN_EVENT_MINIMUM_LENGTH)
    struct.pack_into("<H", message, 0, LOGIN_EVENT_ID)
    candidate = bytes(message)
    decode_login_event(candidate)
    return candidate


def _candidate_guard_reply() -> bytes:
    message = bytearray(GUARD_MESSAGE_LENGTH)
    struct.pack_into("<H", message, 0, GUARD_ID)
    # Client callback reads dwords at +8 and +0x10. The probe sets both to 0.
    return bytes(message)


async def run(bind: str, port: int, timeout: float,
              phase_timeout: float) -> int:
    accepted = False
    completed = asyncio.Event()
    server: asyncio.AbstractServer | None = None
    outcome = {"connected": False, "guard_reply_sent": False}

    async def handle(reader: asyncio.StreamReader,
                     writer: asyncio.StreamWriter) -> None:
        nonlocal accepted
        if accepted:
            writer.close()
            await writer.wait_closed()
            return
        accepted = True
        outcome["connected"] = True
        try:
            first_body = await asyncio.wait_for(read_message(reader), timeout=phase_timeout)
            attempt = decode_first_message(first_body)
            if attempt.status != "ok" or attempt.decoded is None:
                print(f"FIRST_DECODE_STATUS={attempt.status.upper()}", flush=True)
                return

            first = attempt.decoded
            if first.message_id != LOGIN_EVENT_ID or first.message_length != 196:
                print("FIRST_DECODE_STATUS=UNEXPECTED_MESSAGE_SHAPE", flush=True)
                return
            state = first.transport_state
            control = first.control_word
            print("CLIENT_FIRST_MESSAGE_ID=0x0001", flush=True)
            print("CLIENT_FIRST_MESSAGE_LENGTH=196", flush=True)
            print("CLIENT_FIRST_MESSAGE_DECODE=UNIQUE", flush=True)

            event = _candidate_login_event()
            encrypted_event = encode_server_message(event, state, control, sequence=1)
            await write_message(writer, encrypted_event)
            print("SENT_SYNTHETIC_LOGIN_EVENT_ID=0x0001 LENGTH=194 SEQUENCE=1", flush=True)

            guard_body = await asyncio.wait_for(read_message(reader), timeout=phase_timeout)
            guard = decode_client_message(guard_body, state, expected_message_id=GUARD_ID)
            if guard is None:
                print("CLIENT_GUARD_DECODE=NO_UNIQUE_MATCH", flush=True)
                return
            if len(guard.application_message) != GUARD_MESSAGE_LENGTH:
                print(f"CLIENT_MESSAGE_ID=0x{guard.message_id:04x}", flush=True)
                print(f"CLIENT_MESSAGE_LENGTH={len(guard.application_message)}", flush=True)
                print("CLIENT_GUARD_SHAPE=UNEXPECTED", flush=True)
                return
            try:
                decode_guard_password_request(guard.application_message)
            except ValueError:
                print("CLIENT_GUARD_SHAPE=INVALID", flush=True)
                return

            print("CLIENT_GUARD_MESSAGE_ID=0x0026", flush=True)
            print("CLIENT_GUARD_MESSAGE_LENGTH=20", flush=True)
            print("CLIENT_GUARD_SHAPE=VALID", flush=True)
            reply = _candidate_guard_reply()
            encrypted_reply = encode_server_message(reply, state, control, sequence=2)
            await write_message(writer, encrypted_reply)
            outcome["guard_reply_sent"] = True
            print("SENT_SYNTHETIC_GUARD_REPLY_ID=0x0026 LENGTH=20 SEQUENCE=2", flush=True)

            next_state = state.with_state_word1(0)
            try:
                next_body = await asyncio.wait_for(read_message(reader), timeout=phase_timeout)
            except asyncio.TimeoutError:
                print("CLIENT_AFTER_GUARD=NO_PACKET_IN_WINDOW", flush=True)
                return
            next_message = decode_client_message(next_body, next_state)
            used_state = "UPDATED"
            if next_message is None:
                next_message = decode_client_message(next_body, state)
                used_state = "UNCHANGED"
            if next_message is None:
                print("CLIENT_AFTER_GUARD=PACKET_UNDECODED", flush=True)
            else:
                print(f"CLIENT_AFTER_GUARD_KEY_STATE={used_state}", flush=True)
                print(f"CLIENT_AFTER_GUARD_MESSAGE_ID=0x{next_message.message_id:04x}", flush=True)
                print(f"CLIENT_AFTER_GUARD_MESSAGE_LENGTH={len(next_message.application_message)}", flush=True)
        except asyncio.TimeoutError:
            print("PROBE_PHASE_TIMEOUT", flush=True)
        except (asyncio.IncompleteReadError, ConnectionError):
            print("CLIENT_CLOSED_CONNECTION", flush=True)
        except (ValueError, OSError):
            print("PROBE_PROTOCOL_OR_SOCKET_ERROR", flush=True)
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except ConnectionError:
                pass
            completed.set()

    server = await asyncio.start_server(handle, bind, port)
    print(f"PROBE_LISTENING {bind}:{port} timeout={timeout:g}s one_connection=true", flush=True)
    try:
        await asyncio.wait_for(completed.wait(), timeout=timeout)
    except asyncio.TimeoutError:
        if not outcome["connected"]:
            print("NO_CLIENT_CONNECTION", flush=True)
        else:
            print("PROBE_TIMEOUT", flush=True)
    finally:
        server.close()
        await server.wait_closed()
    # A one-shot diagnostic often ends because the IPA rejects a synthetic
    # reply and closes its socket. That is a protocol result, not a probe
    # execution failure. Keep the caller's interactive shell alive when it
    # uses `set -e`; report protocol progress in stdout instead of the exit
    # status. Bind/setup errors still raise and exit nonzero.
    result = "GUARD_REPLY_SENT" if outcome["guard_reply_sent"] else "INCOMPLETE"
    print(f"PROBE_RESULT={result}", flush=True)
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8902)
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument("--phase-timeout", type=float, default=12)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be in 1..65535")
    if not 1 <= args.timeout <= 600 or not 1 <= args.phase_timeout <= 60:
        parser.error("timeouts must be timeout 1..600 and phase-timeout 1..60 seconds")
    raise SystemExit(asyncio.run(run(args.bind, args.port, args.timeout,
                                    args.phase_timeout)))


if __name__ == "__main__":
    main()

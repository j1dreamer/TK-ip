# Read the first IPA game packet

`tcp_capture_first_frame.py` is a one-connection diagnostic listener. It is
not a game gateway and deliberately closes the connection after the client
goes idle. It prints framing metadata and uses the IPA v14 transport tables to
infer the first packet's effective transform keys. It only prints decoded
metadata, never packet or login bytes.

On the VPS, after updating `/opt/loltk/linux-server` from this repository and
confirming port 8902 is free:

```sh
cd /opt/loltk/linux-server
python3 protocol/tcp_capture_first_frame.py --port 8902 --timeout 120
```

While it says `CAPTURE_LISTENING`, open the IPA, select `Vietnam-demecia`, and
attempt login once. Copy the framing fields, `DECODE_STATUS`, and the decoded
ID/length lines. Do not copy packet contents or share account credentials.

The latest capture returned 204 TCP bytes: a 4-byte N3 length of 200 followed
by 200 transport bytes. The IPA's `OnNetEventConnect` builds a 196-byte ID-1
message. The transport prepends two encrypted 16-bit words and transforms the
first 198 bytes, leaving the last two bytes clear. The captured `0x4a20` and
`51619` values are encrypted on-wire words; neither should be interpreted as
the plaintext control or sequence.

`ipa_v14_transport.py` searches the effective transform offsets instead of
assuming the connection state starts at zero. It accepts only the observed
196-byte ID-1 layout and checks its four bounded C-string terminators in
memory. It reports no key values or message contents. A successful diagnostic
should report `DECODE_STATUS=OK_WITH_INFERRED_KEYS`, message ID `0x0001`, and
length `196`. The latest VPS capture did so with control `0x524a`, sequence
`1`, and one candidate. This verifies decoding of the first client packet
only. The listener still closes the socket, so it is not a gateway and cannot
make the IPA log in.

## One-connection login/guard probe

`tcp_login_handshake_probe.py` is a temporary protocol probe, not a playable
gateway. It accepts one connection, checks the first packet, sends a minimal
zero-filled server ID-1 event, and replies to a structurally valid client
ID-0x26 guard request with a zero-filled ID-0x26 packet. It has no database
connection, does not authenticate an account, and does not log packet fields.
The ID-1 and guard replies are synthetic candidates whose acceptance is not
known. The probe is useful only to find out whether the IPA advances to another
client message after those replies.

After updating `/opt/loltk/linux-server` and confirming that no process owns
port 8902, run:

```sh
cd /opt/loltk/linux-server
python3 -m protocol.tcp_login_handshake_probe --port 8902 --timeout 120
```

While it says `PROBE_LISTENING`, open the IPA and attempt one login. Copy only
the `CLIENT_*`, `SENT_SYNTHETIC_*`, and timeout/close status lines. Do not copy
payload bytes or account credentials. Then stop the probe with Ctrl+C if it is
still waiting. After one client connection the probe ends by design.
`CLIENT_CLOSED_CONNECTION` means the IPA closed that socket after the synthetic
response; it does not mean the VPS or SSH service stopped. It prints
`PROBE_RESULT=INCOMPLETE` and exits with status 0 for this expected diagnostic
outcome. If a remote terminal was started with only this command, its session
will show as stopped when the one-shot process exits; that is normal process
completion. A decoded first packet or guard exchange does not mean login
succeeded. Also, ID `0x26` is a conditional follow-up: the IPA sends it only
when its internal guard flag is set. A real backend response is needed to
continue the handshake reliably.

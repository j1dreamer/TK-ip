# Read the first IPA game packet

`tcp_capture_first_frame.py` is a one-connection diagnostic listener. It is
not a game gateway and deliberately closes the connection after the client
goes idle. It prints framing metadata and uses the IPA v14 transport tables to
try decoding the first message with zero-initialized connection state. It only
prints the decoded message ID and length, never packet or login bytes.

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
make the IPA log in. Do not try guessed server replies; the next step is to
trace and implement the IPA login-event/guard response safely.

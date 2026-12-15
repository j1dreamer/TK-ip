# Read the first IPA game packet

`tcp_capture_first_frame.py` is a one-connection diagnostic listener. It is
not a game gateway and deliberately closes the connection after the client
goes idle. It prints framing metadata and offsets where `0x0001` appears in
the message area after a 4-byte transport header; it never prints or saves
packet bytes.

On the VPS, after updating `/opt/loltk/linux-server` from this repository and
confirming port 8902 is free:

```sh
cd /opt/loltk/linux-server
python3 protocol/tcp_capture_first_frame.py --port 8902 --timeout 120
```

While it says `CAPTURE_LISTENING`, open the IPA, select `Vietnam-demecia`, and
attempt login once. Copy the framing fields and `ID_0x0001_OFFSETS_IN_MESSAGE`
line. Do not copy packet contents or share account credentials.

The full bounded read returned 204 TCP bytes: a 4-byte length of 200 followed
by 200 bytes. The IPA's `OnNetEventConnect` builds a 196-byte ID-1 message;
the client transport code adds a 4-byte header before sending. Those lengths
match exactly. The first 16-bit transport word varies between captures, and
the client has a conditional packet-transform path. This is consistent with
an encrypted transport wrapper, but the active runtime flag and server-side
decode have not yet been verified. The current Linux `read_message` function
cannot parse the message until that wrapper is decoded.

The latest capture utility also reports the second 16-bit transport field and
scans the full message area for ID 1. It still never prints or saves login
fields. No guessed reply is sent; gateway replies must follow the recovered
protocol.

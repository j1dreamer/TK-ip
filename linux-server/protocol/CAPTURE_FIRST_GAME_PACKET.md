# Read the first IPA game packet

`tcp_capture_first_frame.py` is a one-connection diagnostic listener. It is
not a game gateway and deliberately closes the connection after the client
goes idle. It prints only length/header interpretations and offsets where
`0x0001` appears in the first 64 bytes; it never prints or saves packet bytes.

On the VPS, after updating `/opt/loltk/linux-server` from this repository and
confirming port 8902 is free:

```sh
cd /opt/loltk/linux-server
python3 protocol/tcp_capture_first_frame.py --port 8902 --timeout 120
```

While it says `CAPTURE_LISTENING`, open the IPA, select `Vietnam-demecia`, and
attempt login once. Copy the resulting `TCP_BYTES_RECEIVED`, prefix and
`ID_0x0001_OFFSETS_IN_FIRST_64` lines. Do not copy packet contents or share
account credentials.

The earlier six-byte probe established that the IPA reaches port 8902, but it
closed the socket before a gateway could parse the first application message.
The full bounded read determines whether the 4-byte prefix includes the header
and whether an ID-1 login message is visible in the expected area. No guessed
reply is sent; the server response must be based on the recovered protocol.

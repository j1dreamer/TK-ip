# Gateway transport: dependency trace

- `hp_servergateway.exe` (`c833a300...`) imports its TCP send/connect methods from `hp_common.dll`.
- `n3_netio.dll` (`2efa8f57...`) exports `NetTCP::checkFirstPacket`, `rvNMsgDispatcher::checkPacket`, `NetTCP::combineLogicMessage`, `MsgBuffer::fetch`, and the TCP listen/send/receive methods.
- The legacy gateway config binds `0.0.0.0:8902` and points at manager `127.0.0.1:8400`; `wwwroot/server_apk.xml` still advertises the private `10.0.2.2` address for game, patch, and login URLs.
- The same config sets `SGW-NetEncrypt=0`; `gconfig.xml` has separate allowed-version and no-encryption-version settings. Their effect on this iOS v14 client is not verified.
- These names show the legacy wire path depends on N3 framing and packet validation. They do not establish the byte format or encryption behavior.

## Static connect path

- Gateway registers internal ID `0xda` at `0x40b075` and ID `0xdc` at `0x40b095`. Their handlers are `0x4089b0` and `0x408a90`.
- The `0xda` handler requires an input-length field of `0x0c` and constructs a `0xdb` message of `0x14` bytes.
- The manager registers ID `0xdb` at `0x4bac63`. Its handler `0x4bac80` constructs an ID-`0xdc` message of `0x1c` bytes.
- The gateway's ID-`0xdc` path calls `0x4034e0`, which builds an ID-`0xdd` message of `0x18` bytes.
- The IPA's ID-`0xda` callback also builds an ID-`0xdd` message of `0x18` bytes. The matching IDs do not establish direction or handshake order; capture is still needed.
- The gateway registrar scan found no direct ID-`0xdd` registration among its 16 `rvNMsgDispatcher::registProcedurer` sites. This scan does not cover every client-side dispatch path.
- Workspace IPA variants fetch the server list before game TCP: one uses `http://103.232.122.74/server_apk.xml`, another uses `http://103.232.122.74:8888/server-list.xml`. The former legacy XML still advertises private `10.0.2.2`; the active VPS web response has not been checked.
- The Linux `protocol/transport.py` length-prefix reader remains a candidate. It is not verified against the IPA or the Windows gateway.

## Next trace

Recover behavior for `checkFirstPacket`, `checkPacket`, `combineLogicMessage`, and `MsgBuffer::fetch`; then verify with an IPA connection capture before wiring the Linux listener.

# Gateway transport: dependency trace

- `hp_servergateway.exe` (`c833a300...`) imports its TCP send/connect methods from `hp_common.dll`.
- `n3_netio.dll` (`2efa8f57...`) exports `NetTCP::checkFirstPacket`, `rvNMsgDispatcher::checkPacket`, `NetTCP::combineLogicMessage`, `MsgBuffer::fetch`, and the TCP listen/send/receive methods.
- These names show the legacy wire path depends on N3 framing and packet validation. They do not establish the byte format or encryption behavior.
- The Linux `protocol/transport.py` length-prefix reader remains a candidate. It is not verified against the IPA or the Windows gateway.

## Next trace

Recover behavior for `checkFirstPacket`, `checkPacket`, `combineLogicMessage`, and `MsgBuffer::fetch`; then verify with an IPA connection capture before wiring the Linux listener.

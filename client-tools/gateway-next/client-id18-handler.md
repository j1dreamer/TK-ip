# Android client-side handling of ID 0x12

> Android-only mapping. Do not apply this ID/class association to IPA v14:
> the iOS executable maps server ID `0x04` to `GMM2C_PLAYER_LOGIN` and ID
> `0x12` to `GMM2C_PLAYER_PVEDATA`. See
> [ios-v14-protocol-map.md](ios-v14-protocol-map.md).

Static analysis only; no client was run and no server response was captured.

## Artifact and handler path

- Vietnamese Android library: `client-tools/vietnam-libhpclient.so`, SHA-256 `e62b86711d5f7a30d8aa417b2942438c9548e0f0554f1c6c6628da3270cf4b92`.
- Original Android library: `ios-port/android-libs/libhpclient.so`, SHA-256 `22bd281adb52f6ada15453fe3cfc891c6e2efed2e0a04fb668106fb6ad5550f6`.
- The VN `GMM2C_PLAYER_LOGIN::process` symbol is at `0x214394`, size 144 bytes. It calls `hpNMsgProcedurer::isValid` at `0x212b30`, then on success calls `CGame::OnSmLoginSuccess` at `0x85cb0` (`_ZN5CGame16OnSmLoginSuccessEPN5new3d5netio7NetInfoEPKhi`, size 6096 bytes).
- The wrapper passes the same packet pointer and message-head length to `OnSmLoginSuccess`. This matches the manager's observed ID-18 wire length of 2580 (`0xA14`) bytes, including its 4-byte header and 2576-byte body. This alignment is strong static evidence, not a runtime capture.

## Packet reads in `OnSmLoginSuccess`

At entry, the routine saves its packet argument (`r2`) in `r5`. Before it reuses `r5`, the observed reads are:

| Packet offset | Width | Evidence |
|---:|---:|---|
| `0x04` | 4 bytes | `ldr sb, [r5,#4]` at `0x85d78` |
| `0x08` | 4 bytes | `ldr r7, [r5,#8]` at `0x85d7c` |
| `0x112` | 2 bytes | `ldrh sl, [r5,r2]` at `0x85d90`, with `r2=0x112` |
| `0x114` | 4 bytes | `ldr r1, [r5,#0x114]` at `0x85d14` |
| `0x118` | 4 bytes | `ldr r8, [r5,#0x118]` at `0x85d94` |
| `0x11c` | 4 bytes | `ldr r3,[r5,#0x11c]` at `0x85dd4`; also read at `0x85e70` on a separate branch |
| `0x120` | 4 bytes | `ldr r3,[r5,#0x120]` at `0x8662c` on a separate branch |
| `0x128` | 4 bytes | `ldr r2,[r5,#0x128]` at `0x85d10` |
| `0x12c` | 4 bytes | `ldr r1,[r5,#0x12c]` at `0x85d20` |
| `0x130` | 4 bytes | `ldr r2,[r5,#0x130]` at `0x85d24` |
| `0x134` | pointer argument | `add r1,r5,#0x134` at `0x85d34` |
| `0x1b4` | 1 byte | `ldrb ip,[r5,#0x1b4]` at `0x85d50` |

If the packet pointer includes the 4-byte ID/header, subtract four to get the corresponding body-relative offsets. That pointer convention is consistent with the constructor's `ID + 2 unknown bytes + 2576-byte body`, but still needs confirmation from a controlled packet capture.

The manager-side constructor copies 2576 bytes into the ID-18 buffer at offset `+4`; the client reads only selected fields directly in this initial path and delegates more work to helpers. We have not mapped their semantic names or all data consumers. Therefore these observations are insufficient to build a valid 2576-byte response. Do not fill the remaining bytes with zeroes based only on this table.

## Validation limits

`hpNMsgProcedurer::isValid` reads the message-procedure object's configured length/flags and checks the incoming `MsgHead` length accordingly. The current evidence has not recovered the ID-18 object's initialized length/flags, so this does not establish that 2580 is the exact client-accepted length. The server's observed 2580-byte send size and client handler path are consistent.

## Reproduction

From `D:\Dev\TK` (Python with `analysis-deps` on `PYTHONPATH`):

```cmd
set PYTHONPATH=D:\Dev\TK\analysis-deps
python client-tools\disassemble_elf.py client-tools\vietnam-libhpclient.so GMM2C_PLAYER_LOGIN
```

The `OnSmLoginSuccess` address and packet-base reads above were derived from the same library with Capstone ARM disassembly. This report intentionally records raw offsets and evidence rather than inferring field names.

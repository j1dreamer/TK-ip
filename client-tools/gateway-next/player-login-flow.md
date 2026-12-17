# Player login data flow: new static correlation

## Artifact and reproduction

This trace uses `TTYXServer/Server/bin/hp_servermanager.exe`, PE32 x86,
SHA-256 `4a067fe3ce2bd005e180167a29ea6aeccbca5b337f8d3c290bc69072532c0b5f`.
It is static analysis; no live game server or client traffic was captured.

Run the focused reproduction from the workspace root with Capstone installed
under `analysis-deps`:

```powershell
py -3 github-server-work/client-tools/gateway-next/trace-player-login-flow.py
py -3 github-server-work/client-tools/gateway-next/trace-player-row-layout.py
py -3 github-server-work/client-tools/gateway-next/trace-ios-login-success.py LOLTruyenKy_iOS_v14_FullScreen.ipa
```

## Findings

- In manager callback `0x4a58c0`, the successful player-record path copies
  `0x284` dwords (2,576 bytes) from the callback record at `+0x1aec` into the
  selected player object at `+0x11c` (`0x4a5aaa`–`0x4a5abe`). The callback
  then runs player setup through `0x46d500` and `0x443290`.
- In manager routine `0x443670`, a later message-construction block writes
  message ID `0x12`, copies `0x284` dwords from the selected player object at
  `+0x11c` to message offset `+4`, and submits `0xa14` bytes through the
  manager send path (`0x443b22`–`0x443b8c`). The two middle bytes at message
  offsets 2–3 are not initialized in this block and remain unexplained.
- A database routine at `0x4a4880` queries the seven `t_player_pve` columns
  and binds them into a load record at offsets `+0x1aec`, `+0x1b8c`,
  `+0x1e04`, `+0x247c`, `+0x24bc`, `+0x24fc`, and `+0x2780`. The player-load
  callback at `0x4a58c0` copies the matching core span `+0x1aec` to player
  `+0x11c` (`0xa10` bytes), weekly state `+0x24fc` to player `+0x3bc4`, and
  market state `+0x2780` to player `+0x3e48` (`0x284` bytes each). These
  offsets match the ID-`0x12` payload source. The callback scheduling and
  runtime arrival at the send path remain unverified.
- The Android client registration maps ID `0x12` to
  `GMM2C_PLAYER_LOGIN` (see `registration-mapping.md`). This manager-side
  constructor independently supports the same ID and payload span. It
  provides a real copied payload boundary. PvE database blobs are mapped
  below; other bytes, field meanings, and required initialization rules remain
  unknown.
- The `0x443670` routine has direct callers at `0x44458e` and `0x4a8762`.
  The post-load callback `0x4a58c0` does not directly call it in the examined
  path. Therefore this trace does **not** prove that the ID-`0x12` message is
  emitted as the immediate response to the database player-load callback.
- In `0x4a4240`, the manager clears a `0x11c`-byte row buffer and calls
  `0x4a3ca0` to bind the SQL result. The binding function calls `0x402fb0` 47
  times in result-column order. In `0x4a58c0`, that exact `0x11c`-byte row is
  copied from callback offset `+0xc0` to player-object offset `+0` (`0x4a59c8`
  to `0x4a59d9`). The separate 2,576-byte payload block is copied from
  callback offset `+0x1aec` to player-object offset `+0x11c`. Thus the
  `t_player` row fields populate the first `0x11c` bytes of the player object;
  they are **not** the contents copied into the ID-`0x12` message body.
- The VPS-confirmed `P_GET_PLAYER_DATA` selects 47 named columns from
  `t_player`, in this order: `PLAYER_ID`, `PLAYER_NAME`, `LV`,
  `EXP`, `GOLD`, `FOOD`, `FRIENDPOINT`, `MALLPOINT`, `CLIENT_BUILD`,
  `GUILD_POSITION_ID`, `STR`, `AGI`, `INT`, `ADD_POINT`, `STREX`, `AGIEX`,
  `INTEX`, `STA`, `PVPSCORE`, `PVPRANK`, `PVPBONUSRANK`, `SKILLPOINT`,
  `DAILY_RESET_TIME`, `ACCOUNT`, `INVITER_ID`, `SWITCH`, `TITLE_SWITCH`,
  `FRAME_SWITCH`, `CAPSKILL_SLOT`, `ICON`, `FRIEND_SLOT`, `LAST_LOGOUT`,
  `BATTLE_ASSIST_GAIN`, `RECV_LIKE`, `PLAYER_TAG`, `INVITEE0`, `INVITEE1`,
  `INVITEE2`, `INVITEE3`, `VIP`, `LOCK_TIME`, `NO_SPEAKING_TIME`,
  `PEAKPVPSCORE`, `PEAKPVPRANK`, `PEAKPVPBONUSRANK`,
  `PEAKPVPBONUSBALANCE`, and `PEAKPVPBONUSTIME`. The exact field-to-row-buffer
  offset, type code, and bind width are emitted by
  `trace-player-row-layout.py`. The field order was independently confirmed
  against `SHOW CREATE PROCEDURE` on the isolated VPS restore. The SQL result
  includes `ACCOUNT`, but this call path passes a null output pointer and zero
  width for that one column, so it is not copied into the row buffer.
- The separate routines `0x452280` and `0x4527c0` emit ID `0x7b` with a
  `0x738`-byte length. That is a different message construction from the
  ID-`0x12` login payload; do not substitute one for the other.

## ID-`0x04` login-success packet

The manager's `0x443670` startup routine writes ID `0x04` at packet offset
`+0`, copies two dwords dereferenced from session offset `+0x3ab0` to packet
`+4..+0xb`, then copies `0x11c` bytes from the player object at session offset
`+0` to packet `+0x0c..+0x127`. It sends a total of `0x1e4` bytes through the
manager send path. The iOS IPA registers `GMM2C_PLAYER_LOGIN` as ID `0x04` at
`0x100047bf0` and dispatches to `CGame::OnSmLoginSuccess` at `0x1000624f0`.

The callback's direct packet reads include offsets `+0x04`, `+0x12a`,
`+0x12c`, `+0x130`, `+0x134`, `+0x138`, `+0x140`, `+0x144`, `+0x148`,
`+0x1cc`, and `+0x1e0`. The manager writes several of these from session or
global/helper values after the player-row copy. For example, `+0x134` comes
from session `+0x3ab8`, and `+0x138` from session `+0x4e0c`. The remaining
session values, helper outputs, string region, and padding are not fully
decoded. The direct-read tracer does not follow helper calls made by the
callback, so its offset list is not a complete field schema.

This establishes a partial wire-layout match between the manager builder and
the exact iOS receiver. It is not enough to construct a safe login-success
packet from database columns alone; the other session-derived fields and live
acceptance remain unresolved. Reproduce both sides with the scripts above.

## What this advances, and what remains

The first `0x11c` bytes of the manager player object are mapped from the 47
SQL result columns, and that row is now connected to the ID-`0x04` packet.
PvE state has a static data-layout path from the database query through the
player object to the ID-`0x12` send source. This does not prove the runtime
callback sequence, recover network
encryption/session setup, explain the opaque field meanings, or identify the
full client-facing success flow.
The new Linux encoder only places database-loaded PvE fields at observed
offsets; it is not wired into a live server.

## VPS routine confirmation

On 2026-12-14, the operator ran `SHOW CREATE PROCEDURE` against the isolated
`tk-mysql55-case-check` restore. Both procedure definitions match the recovered
candidate text and return the same 47-column `t_player` select list above.
`P_GET_PLAYER_DATA` also creates a starter row through `P_CREATE_PLAYER` when
the account has no player, using a generated name derived from the account and
current Unix time. `P_GET_PLAYER_DATA_BY_ID` only selects by `PLAYER_ID`. This
confirms the recovered routine behavior in the restored database. Static
manager bindings additionally map its `t_player` result to the `0x11c`-byte
row buffer. It does not justify calling the account-based procedure from a
public login request. Its player-ID allocation and multi-table initialization
remain concurrency-sensitive.

Next static work is to trace how the manager record at `+0x1aec` is built from
the stored-procedure result and to connect the `0x4a8762` caller to its inbound
message registration. Runtime validation will still require a client pointed
at an isolated test gateway and synthetic account.

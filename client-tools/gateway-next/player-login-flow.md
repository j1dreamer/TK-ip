# Player login data flow: new static correlation

## Artifact and reproduction

This trace uses `TTYXServer/Server/bin/hp_servermanager.exe`, PE32 x86,
SHA-256 `4a067fe3ce2bd005e180167a29ea6aeccbca5b337f8d3c290bc69072532c0b5f`.
It is static analysis; no live game server or client traffic was captured.

Run the focused reproduction from the workspace root with Capstone installed
under `analysis-deps`:

```powershell
py -3 github-server-work/client-tools/gateway-next/trace-player-login-flow.py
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
- The Android client registration maps ID `0x12` to
  `GMM2C_PLAYER_LOGIN` (see `registration-mapping.md`). This manager-side
  constructor independently supports the same ID and payload span. It
  provides a real copied payload boundary, but the 2,576-byte record is still
  opaque: its field layout, required values, and initialization rules are not
  recovered.
- The `0x443670` routine has direct callers at `0x44458e` and `0x4a8762`.
  The post-load callback `0x4a58c0` does not directly call it in the examined
  path. Therefore this trace does **not** prove that the ID-`0x12` message is
  emitted as the immediate response to the database player-load callback.
- The recovered procedure candidate `P_GET_PLAYER_DATA` selects 47 named
  columns from `t_player`, in this order: `PLAYER_ID`, `PLAYER_NAME`, `LV`,
  `EXP`, `GOLD`, `FOOD`, `FRIENDPOINT`, `MALLPOINT`, `CLIENT_BUILD`,
  `GUILD_POSITION_ID`, `STR`, `AGI`, `INT`, `ADD_POINT`, `STREX`, `AGIEX`,
  `INTEX`, `STA`, `PVPSCORE`, `PVPRANK`, `PVPBONUSRANK`, `SKILLPOINT`,
  `DAILY_RESET_TIME`, `ACCOUNT`, `INVITER_ID`, `SWITCH`, `TITLE_SWITCH`,
  `FRAME_SWITCH`, `CAPSKILL_SLOT`, `ICON`, `FRIEND_SLOT`, `LAST_LOGOUT`,
  `BATTLE_ASSIST_GAIN`, `RECV_LIKE`, `PLAYER_TAG`, `INVITEE0`, `INVITEE1`,
  `INVITEE2`, `INVITEE3`, `VIP`, `LOCK_TIME`, `NO_SPEAKING_TIME`,
  `PEAKPVPSCORE`, `PEAKPVPRANK`, `PEAKPVPBONUSRANK`,
  `PEAKPVPBONUSBALANCE`, and `PEAKPVPBONUSTIME`. This order comes from the
  partial signature scan in `client-tools/mysql-procedures-candidates.json`,
  not a fresh `SHOW CREATE PROCEDURE` from the restored instance. It identifies
  database fields to correlate, but does not map them to offsets in the 2,576-
  byte manager record.
- The separate routines `0x452280` and `0x4527c0` emit ID `0x7b` with a
  `0x738`-byte length. That is a different message construction from the
  ID-`0x12` login payload; do not substitute one for the other.

## What this advances, and what remains

The database-loaded manager record and the ID-`0x12` payload source now have
an exact 2,576-byte copy correlation. This narrows where a compatible Linux
gateway would obtain the opaque login payload. It does not provide a safe
payload encoder, establish the two-byte header gap, recover network
encryption/session setup, or identify the full client-facing success sequence.
The current Linux code must not fabricate this packet from zero-filled bytes.

Next static work is to trace how the manager record at `+0x1aec` is built from
the stored-procedure result and to connect the `0x4a8762` caller to its inbound
message registration. Runtime validation will still require a client pointed
at an isolated test gateway and synthetic account.

# PvE save path: static trace

## Evidence

Target: `TTYXServer/Server/bin/hp_servermanager.exe`, SHA-256
`4a067fe3ce2bd005e180167a29ea6aeccbca5b337f8d3c290bc69072532c0b5f`.
The trace uses the supplied manager binary and Capstone; it is static analysis,
not a live server or client capture.

Reproduce the mapped flag writes, queue records, SQL strings, and callback
bindings from the workspace root with Python and `analysis-deps` installed:

```powershell
py client-tools/gateway-next/trace-pve-persistence.py
```

The ID-`0x3b` result builder at `0x44b9e0` sets session dirty flags `+0x4569`
and `+0x456b` on its observed branches. In the independent batch
saver at `0x452c40`, those flags select different jobs:

| Session flag | Job callback | Queue record | SQL statement in callback | State |
|---|---:|---:|---|---|
| `+0x4569` | `0x4a0f80` | `0xf38` bytes | `P_UPDATE_PLAYER_PVE2(%d,?,?,?,?,?,?,?)` | PvE |
| `+0x456b` | `0x4a1330` | `0xf98` bytes | `P_UPDATE_PLAYER_ACTIVITY2(%d,?,?,?,?,?)` | Activity |

For the PvE job, `0x452c40` writes callback address `0x4a0f80` into the queued
record, copies the opaque snapshot from session `+0x11c`, `+0x3e48`, and
`+0x3bc4`, then passes the record to queue `0x568f18` through `0x42b3c0`.
Callback `0x4a0f80` formats the SQL call using player ID at record `+0x18`,
binds seven binary values, and passes the statement to DB helper `0x402dc0`.
The callback's visible parameter offsets and lengths are:

| Procedure parameter after player ID | Record offset | Length |
|---|---:|---:|
| `pLevelScore` | `+0x1c` | `0xa0` |
| `pStat` | `+0xbc` | `0x278` |
| `pStatDaily` | `+0x334` | `0x278` |
| `pToken` | `+0x9ac` | `0x40` |
| `pComboSk` | `+0x9ec` | `0x40` |
| `pStatWeekly` | `+0xa2c` | `0x284` |
| `pStatMarket` | `+0xcb0` | `0x284` |

## PvE load query candidate

A separate routine at `0x4a4880` formats
`select LEVEL_SCORE,STAT_ONCE,STAT_DAILY,TOKEN,COMBOSK,STAT_WEEKLY,STAT_MARKET from t_player_pve where PLAYER_ID=%d;`.
It uses the player ID at argument `+0x0c` and binds the seven result columns
into the destination structure at argument `+0x10`:

| Column | Destination offset | Bind length |
|---|---:|---:|
| `LEVEL_SCORE` | `+0x1aec` | `0xa0` |
| `STAT_ONCE` | `+0x1b8c` | `0x278` |
| `STAT_DAILY` | `+0x1e04` | `0x278` |
| `TOKEN` | `+0x247c` | `0x40` |
| `COMBOSK` | `+0x24bc` | `0x40` |
| `STAT_WEEKLY` | `+0x24fc` | `0x284` |
| `STAT_MARKET` | `+0x2780` | `0x284` |

This identifies a database load implementation in the manager binary. Its
caller and connection to the IPA bootstrap/player response have not yet been
traced, so it is not evidence that a logged-in client receives the saved
state.

The queue handoff is statically connected to its worker. The
`DatabaseThread` entry at `0x42a5d0` uses queue object `0x568f18`. In its
selector-zero branch, it reads from the same `+0x0c` queue member written by
`0x42b3c0`, checks the first record word, then calls that word as a function
pointer with the queued buffer, byte count, and database connection. Thread
setup sets the queue selector to zero at `0x42af66` before starting workers at
`0x42afbf`, selecting this queue path. The target callback `0x4a0f80` has the
corresponding three-argument SQL task shape.

These parameter names and the body that updates `t_player_pve` match the
recovered procedure candidate `P_UPDATE_PLAYER_PVE2` in
`client-tools/mysql-procedures-candidates.json`. On 2026-12-15, a synthetic
account and player were created in the isolated VPS database. A direct call
to `P_UPDATE_PLAYER_PVE2` with seven payloads of the lengths above succeeded;
two later MySQL client connections read back the expected lengths and first
byte signatures. The test cleaned up the synthetic rows. The SQL definition
itself was not included in the pasted output.

The operator also supplied `SHOW CREATE TABLE hp_game_head.t_player_pve` from
the isolated restore. It confirms `LEVEL_SCORE`, `TOKEN`, and `COMBOSK` are
`TINYBLOB`, while `STAT_ONCE`, `STAT_DAILY`, `STAT_WEEKLY`, and `STAT_MARKET`
are `BLOB`. These types match the recovered widths: 160/64/64 bytes for the
tiny blobs and 632/632/644/644 bytes for the blobs. This confirms the schema
can hold the mapped values; it does not prove the live server's save or load
path is connected.

## Limits

This corrects the earlier flag attribution: `+0x456b` is the activity update;
the PvE update is `+0x4569`. Static code connects the PvE dirty flag to the
queue record, database worker callback, and `P_UPDATE_PLAYER_PVE2` call. The
isolated DB probe verifies a direct procedure write/readback, but not that the
legacy worker succeeds in a live server, the result path reaches the saver in
a real session, or PvE progress reloads through player bootstrap. It also
does not establish the outcome/reward rules. No PvE values should be
synthesized from these opaque blobs.

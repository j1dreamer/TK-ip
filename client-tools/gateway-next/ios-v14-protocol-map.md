# IPA v14 protocol map (iOS executable)

Static analysis only. The executable was extracted from the supplied iOS v14
IPA; it was not run and no client/server traffic was captured.

## Artifact identity

- iOS executable SHA-256:
  `10af693413aac7792e6498ad2673a742bfd0c77135ba8887dce6ef1685638550`
- Architecture: arm64 Mach-O.
- Legacy manager SHA-256:
  `4a067fe3ce2bd005e180167a29ea6aeccbca5b337f8d3c290bc69072532c0b5f`
- Legacy battle service SHA-256:
  `6231ec2b60d4da450839204c675976b70548849e00457d5999702bc2d40baf6f`

The Android maps in `client-login-response-handlers.md`, `client-id18-handler.md`,
and `manager-id18.md` describe other client builds. In particular, Android's
`0x12 = GMM2C_PLAYER_LOGIN` mapping must not be applied to this IPA.

## Client receive registrations in IPA v14

The constructor registrations bind the following server-to-client IDs to
procedurers and callbacks:

| ID | iOS class / callback | Evidence address | Meaning supported by current evidence |
|---:|---|---:|---|
| `0x04` | `GMM2C_PLAYER_LOGIN` → `CGame::OnSmLoginSuccess` | registration `0x100047bf8`; process `0x10003f5c8`; callback `0x1000624f0` | Login success / initial player state |
| `0x10` | `GMM2C_ITEM_LIST` → `CGame::OnSmDataItem` | process `0x10003f898`; callback `0x100063228` | Item state; copies `0x600` bytes from packet `+2` |
| `0x11` | `GMM2C_QUEST_DATA` → `CGame::OnSmQuestData` | callback `0x10006328c` | Quest state |
| `0x12` | `GMM2C_PLAYER_PVEDATA` → `CGame::OnSmDataPVE` | process `0x10003fa08`; callback `0x10006325c` | PvE state; copies `0xa10` bytes from packet `+4` |
| `0x14` | `GMM2C_TEAM_LIST` | process `0x10003fe58` | Team state |
| `0x18` | `GMM2C_PLAYER_DATAOK` | constructor registration | Data-ready marker; callback/layout still needs tracing |
| `0x26` | registered guard-response procedure | constructor call `0x100048af4`; callback `0x100038aa8` | Callback reads dwords at `+8` and `+0x10`; response schema/meaning remains unknown |
| `0x33` | `GMM2C_PLAYER_BATTLE` → `CBattle::OnSmBattle` | process `0x100040dd8`; callback `0x1000d2d88` | Battle presentation/state |
| `0x3b` | `GMM2C_PLAYER_BATTLE_RESULT` → `CBattle::OnSmBattleResult` | process `0x1000410b8`; callback `0x1000d365c` | Battle outcome and result UI/state |

The legacy manager's startup serializer at `0x443670` sends `0x04` (length
`0x1e4`), `0x14` (`0x112`), `0x10` (`0x602`), `0x11` (`0x7c`), then `0x12`
(`0xa14`). These IDs and lengths align with the iOS login, team, item, quest,
and PvE receiver registrations above. This is strong static cross-correlation;
it does not prove the app's startup callback ordering or live acceptance.

No `0x112` registration was found in the scanned iOS initialization
registrations. That bounded search does not rule out registration elsewhere.
The conditional manager `0x112` send is not yet explained.

## Client requests and battle flow

| Direction | ID | Observed size / handler | Evidence |
|---|---:|---|---|
| Client → server | `0x26` | Guard-password buffer declares 20 bytes | `PlayerFullData::sendGuardPwd` at `0x1000da034` |
| Client → server | `0x32` | PvE battle-start packet is `0x1c` bytes | `DlgLevel::tryBattle` at `0x1000c0e40`; `DlgEmbattle::sendBattle` at `0x100073010`; `_Z10sendBattlejjjj` at `0x1000d2b34` |
| Server → client | `0x33` | Battle payload consumed by `CBattle::OnSmBattle` | receiver/callback above |
| Client → server | `0x3a` | Variable-size battle-end report | `CBattle::sendBattleResult` at `0x1000d3e24` |
| Server → client | `0x3b` | Battle-result payload | receiver/callback above |
| Client → server | `0x14b` | Two-byte packet emitted from a separate state branch | `CBattle::sendBattleResult` at `0x1000d3e24`; exact control meaning unknown |

The client `0x3a` serializer writes a 20-byte fixed prefix, a six-byte-stride
event list and a variable event tail. The legacy manager registers ID `0x3a`
and its handler at `0x437bd0` validates the same total-length equation:
`0x14 + packet[4] + 6 * packet[3]`. It copies the tail and proceeds into
result/reward state transitions. This proves the client/server request shape
correlates, but not that a rewritten server can safely accept arbitrary
client-reported results.

Legacy manager ID `0x32` is registered at constructor call `0x4370b8`; its
handler is `0x4370d0`. The handler validates the message and routes to
`0x43e5c0`, then to manager battle/session logic at `0x446860`. The latter
checks player/session state, battle resources and other server state. Its
observed branches differ: one calls the `0x33` battle builder at `0x446b17`,
while another calls the `0x3b` result builder at `0x44699a`.

The IPA `DlgLevel::tryBattle` request at `0x1000c0e40` emits a 28-byte ID-`0x32`
message and writes `0x0101` at offsets `+0x18..+0x19`. The manager adapter at
`0x43e5c0` passes bytes `+0x17`, `+0x18`, and `+0x19` as distinct arguments to
`0x446860`; these are the unchanged raw packet bytes. For the IPA's `1/1`
values, the handler takes the special result path to `0x44b9e0`/ID `0x3b` when
earlier state/resource checks pass. It does not send ID `0x33` first. The
branch with raw byte `+0x18 == 0` instead initializes battle state and calls
the ID-`0x33` builder. Do not assume every IPA battle request expects `0x33`.
`DlgEmbattle::sendBattle` and the other `_Z10sendBattlejjjj` sender remain
separate callers whose flags and control paths must be compared.

The manager-side builder for server-to-client ID `0x33` was found at `0x444790`
in `hp_servermanager.exe` (SHA-256
`4a067fe3ce2bd005e180167a29ea6aeccbca5b337f8d3c290bc69072532c0b5f`). Its
observed layout is:

| Packet offset | Width | Builder source / behavior | Meaning |
|---:|---:|---|---|
| `+0x00` | 2 | literal `0x33` | Battle response ID |
| `+0x04` | 4 | battle object `+0x4e0c` | Unknown scalar |
| `+0x08` | 4 | battle object `+0x84` | Unknown scalar |
| `+0x16` | 2 | battle object `+0x4e70` | Unknown scalar |
| `+0x18` | 1 | local primary count; max five | Number of primary records |
| `+0x19` | 1 | battle object `+0x5010` | Unknown scalar |
| `+0x1a` | 1 | local auxiliary count, written at `0x4449ac..0x4449b2` | Number of auxiliary records |
| `+0x1c` | variable | primary records, each 24 bytes | 20-byte copied payload + tag byte + index byte |
| after primary records | variable | auxiliary records, each 12 bytes | two byte fields + dword |

The builder's record helper at `0x448370` populates primary records. It can
append auxiliary records collected from up to 20-by-4 slots. Total allocation
and send length follows `0x1c + primary_count * 0x18 + auxiliary_count * 0x0c`
at `0x444879..0x444889`. These are source-level structures only; field meanings
and client gameplay semantics remain unknown.

This now matches the IPA receiver's observed header reads and 24-byte primary
record loop in `CBattle::OnSmBattle` at `0x1000d2d88`; that receiver also reads
an auxiliary count at `+0x1a` and consumes the 12-byte auxiliary entries after
the primary records. The structural response layout is therefore supported
by both the original builder and the IPA consumer. The field meanings and the
logic that populates the battle object are still unresolved.

The original `hp_serverbattle.exe` separately registers internal IDs `0x0000`,
`0x0147`, `0x0148` and `0x014a`. Its observed server-to-server sends are IDs
`0x0151` and `0x0154`. The server-battle executable does not expose this
client-facing `0x33` builder in the scanned code; the identified builder is in
the manager. The route from incoming `0x32` through manager/battle state into
that builder remains under investigation.

The manager also has a result builder at `0x44b9e0`, ending at `0x44e89b`,
which writes server-to-client ID `0x3b`. It sends through
`CPlayer::sendCommonData2Gateway` wrapper `0x442730`. The observed total length
equation at `0x44e7e4..0x44e80e` is
`0x78 + 4 * packet[0x21] + 4 * packet[0x22] + 8 * packet[0x23]`; the fixed
prefix is therefore at least `0x78` bytes. The IPA callback
`CBattle::OnSmBattleResult` at `0x1000d365c` reads fields from this message,
including offsets `+0x02`, `+0x0c`, `+0x14`, `+0x18`, `+0x1c`, `+0x20`, and
`+0x28`, and consumes an additional region beginning at `+0x39` on one branch.
The first 4-byte tail list begins at `+0x78`. Field meanings and the exact
three dynamic-tail layouts remain unresolved; the length formula alone is not
enough to construct a valid result or establish that this request awards a
successful PvE completion.

## Guard mismatch

The iOS request builder writes `0x26` into its 20-byte local message. The
legacy manager registers `GMC2M_CHECK_GUARD_PWD` at ID `0x27` (constructor
`0x4bb1b0`, handler `0x4bb200`). Gateway and manager common-envelope code
preserve the nested ID, and the dispatcher performs exact ID lookup. The
legacy manager's `0x27` handler therefore cannot be reached by this IPA's
`0x26` request through the observed path.

The iOS builder also leaves bytes `+6..+7` unwritten in the visible code and
writes the four selected challenge bytes at `+2..+5`, zero at `+8..+11`, the
argument at `+12..+15`, and a state dword at `+16..+19`. The legacy validator
reads request/session fields at offsets that have not yet been reconciled with
the client's declared-length and framing conventions. Do not change the
request ID or accept a fabricated guard response until those offsets and the
server's challenge generation are mapped. A Linux implementation must handle
the actual IPA ID `0x26` and reproduce the intended validation after this
layout is resolved.

More client-side evidence is now available. The ID-`0x26` registration object
has an unconfigured expected length/mask in its constructor, and its receive
callback at `0x100038aa8` reads response dwords at `+8..+0xb` and `+0x10..+0x13`
before updating client state. This is a minimum observed read set, not a proven
accepted packet length or a response schema. The send wrapper at
`0x10033cb6c` reads the ID and forwards the same 20-byte buffer/length pointer
to a virtual transport method; no message rewrite is visible at this layer,
while lower framing remains unresolved.

The manager-side helper at `0x4a8620` obtains the current session using values
from `NetInfo+0x10040` and `+0x10044`, checks a session state byte at `+0x37`,
then validates four selected challenge indices. For each index it checks a
server-side challenge array at player/session-object `+0x3bb1..+0x3bb4` against
the range `0..47`, and compares the corresponding server byte from
`+0x3b80[index]` with a supplied byte read from its packet pointer at
`+0x14..+0x17`. On success it transitions state via `0x459560(..., 3)` and
calls the startup serializer `0x443670` with a dword read at packet `+0x18`;
failure follows the error path through `0x45a850`. The exact pointer base for
those helper offsets has not been proven to be the 20-byte client message
start, so the apparent offset mismatch is still open. The exact ID mismatch
(`0x26` from IPA versus `0x27` manager registration) independently prevents
this observed handler from receiving the IPA command through the exact-ID
dispatcher path.

## Implementation status implied by this map

- Known: iOS-specific login/bootstrap IDs, their legacy packet sizes, the
  structural `0x33` battle response layout, the `0x3b` response length formula,
  PvE request/response IDs, and the legacy manager's battle-end length check.
- Not implemented: a Linux game listener/session router, an ID-`0x26` guard
  handler and verified reply schema, the battle object/data-source logic, a semantic
  `0x3b` result encoder, and battle-state/result persistence matching the
  client flow.
- Not verified: end-to-end login, lobby entry, a completed PvE match, or
  installation/signing of the retargeted IPA.

All findings above are from static code inspection. Run-time client acceptance
still requires the actual iPhone test after the Linux services are implemented.

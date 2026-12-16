# IPA v14 protocol map (iOS executable)

The executable analysis below is static. The IPA was not run by this analysis
pass. A user-run VPS capture is summarized separately under transport; raw
traffic was not retained in the repository.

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

## iOS v14 transport wrapper

The client send wrapper at `0x1000aadcc` checks a per-connection transform
flag. When enabled, it adds a 4-byte control/sequence header, copies the
application message, transforms the first `message_length + 2` bytes, and sends
the resulting frame with the N3 length prefix. The last two bytes remain clear.
The two words at the start of the captured frame are ciphertext; they are not
the plaintext control or sequence.

The byte transform uses tables at `0x100486fd9` (256-byte substitution) and
`0x1004871d9` (1024-byte XOR stream). For plaintext control `c`, state words
`s0` and `s1`, and byte index `i`, the client applies:

```text
k1 = (3 * (s0 + c) + s1) mod 256
k2 = (s1 + 4 * s0 + 3 * c) mod 1024
cipher[i] = (S[plain[i]] - k1) XOR X[(k2 + i) mod 1024]
```

The inverse and table bytes are in
`linux-server/protocol/ipa_v14_transport.py` and
`linux-server/protocol/ipa_v14_transport_tables.py`. The first zero-state
decode did not match. The bounded decoder now searches effective transform
offsets and requires the observed ID-1 length and four C-string terminators.
Decrypted fields remain in memory and are not printed or saved. A VPS capture
now yields one match: message ID `0x0001`, length `196`, control `0x524a`, and
sequence `1`. This confirms the first client packet's transform and shape, not
server acceptance or a successful login.

The user-run listener captured 204 TCP bytes: a 4-byte N3 length of 200 and
200 transport bytes, matching a 196-byte `OnNetEventConnect` message plus its
4-byte transport header. Earlier captures showed ciphertext words
`0x4a20`/`51619` and `0x9f96`/`0x7bcf`; the successful capture showed
`0x2cbd`/`0xcc8f`. Payload bytes were not logged or saved. The capture listener
closes the socket, so no server response or login has yet been accepted.

## Client receive registrations in IPA v14

The constructor registrations bind the following server-to-client IDs to
procedurers and callbacks:

| ID | iOS class / callback | Evidence address | Meaning supported by current evidence |
|---:|---|---:|---|
| `0x01` | `GMC2GW_PLAYER_LOGIN::process` → `COtherServer::onClPlayerLogin` | registration `0x10013252c`; process `0x10012a620`; callback `0x1001333a8` | Login event; callback prepares client state and sends guard request `0x26` |
| `0x04` | `GMM2C_PLAYER_LOGIN` → `CGame::OnSmLoginSuccess` | registration `0x100047bf8`; process `0x10003f5c8`; callback `0x1000624f0` | Login success / initial player state |
| `0x10` | `GMM2C_ITEM_LIST` → `CGame::OnSmDataItem` | process `0x10003f898`; callback `0x100063228` | Item state; copies `0x600` bytes from packet `+2` |
| `0x11` | `GMM2C_QUEST_DATA` → `CGame::OnSmQuestData` | callback `0x10006328c` | Quest state |
| `0x12` | `GMM2C_PLAYER_PVEDATA` → `CGame::OnSmDataPVE` | process `0x10003fa08`; callback `0x10006325c` | PvE state; copies `0xa10` bytes from packet `+4` |
| `0x14` | `GMM2C_TEAM_LIST` | process `0x10003fe58` | Team state |
| `0x18` | `GMM2C_PLAYER_DATAOK` | constructor registration | Data-ready marker; callback/layout still needs tracing |
| `0x26` | `GMM2C_PLAYER_LOGIN_GUARD_PWD::process` | constructor `0x100048af4`; process `0x1000476ac`; callback `0x100038aa8` | Guard reply path; callback reads dwords at `+8` and `+0x10`; field meanings remain unknown |
| `0x29` | `GMM2C_GUARD_PWD_WRONG::process` | constructor `0x100048b20`; process `0x100047828`; callback `0x100038b00` | Wrong-guard response; sets client guard flag and clears loading |
| `0x33` | `GMM2C_PLAYER_BATTLE` → `CBattle::OnSmBattle` | process `0x100040dd8`; callback `0x1000d2d88` | Battle presentation/state |
| `0x3b` | `GMM2C_PLAYER_BATTLE_RESULT` → `CBattle::OnSmBattleResult` | process `0x1000410b8`; callback `0x1000d365c` | Battle outcome and result UI/state |

The legacy manager's startup serializer at `0x443670` sends `0x04` (length
`0x1e4`), `0x14` (`0x112`), `0x10` (`0x602`), `0x11` (`0x7c`), then `0x12`
(`0xa14`). These IDs and lengths align with the iOS login, team, item, quest,
and PvE receiver registrations above. This is strong static cross-correlation;
it does not prove the app's startup callback ordering or live acceptance.

### DATAOK callback

The IPA's `GMM2C_PLAYER_DATAOK::process` is at `0x10003ffb8` and calls
`CGame::OnSmDataOk` at `0x10006337c` on its accepted path. The initializer
sequence at `0x100047cec` stores this class's vtable at static object
`0x10066f630`, clears the four-byte configuration at object offset `+8`, and
registers it under ID `0x18` at `0x100047d04..0x100047d10`. The generic
procedural wrapper skips its per-class length and message-type-mask checks
when those configuration values are zero. The callback does not dereference
the incoming payload pointer; it updates game state and runs UI/setup helpers.
This supports an ID-only `0x18 00` candidate, but does not prove runtime
acceptance or that it alone completes bootstrap. The static disassembly can be
reproduced with:

```powershell
py -3 client-tools/gateway-next/trace-ios-dataok.py --scan-registration ..\LOLTruyenKy_iOS_v14_FullScreen.ipa
```

This narrows the callback semantics but does not establish that `0x18` alone
completes bootstrap or makes the live client enter the lobby.

No `0x112` registration was found in the scanned iOS initialization
registrations. That bounded search does not rule out registration elsewhere.
The conditional manager `0x112` send is not yet explained.

## Client requests and battle flow

| Direction | ID | Observed size / handler | Evidence |
|---|---:|---|---|
| Client → server | `0x26` | Guard-password buffer declares 20 bytes | `PlayerFullData::sendGuardPwd` at `0x1000da034` |
| Server → client | `0xda` | Connect event; callback reads a dword at `+8` | registration `0x1001324fc`; callback `0x100133460` |
| Client → server | `0xdd` | 24-byte connect acknowledgement | `COtherServer::onClPlayerConnect`; sent via `PlayerFullData::send` at `0x1000d8b54` |
| Client → server | `0x32` | PvE request is `0x1c` bytes; there are distinct `tryBattle` and embattle constructors | `DlgLevel::tryBattle` at `0x1000c0e40`; `DlgEmbattle::sendBattle` at `0x100073010`; `_Z10sendBattlejjjj` at `0x1000d2b34` |
| Server → client | `0x33` | Battle payload consumed by `CBattle::OnSmBattle` | receiver/callback above |
| Client → server | `0x3a` | Variable-size battle-end report | `CBattle::sendBattleResult` at `0x1000d3e24` |
| Server → client | `0x3b` | Battle-result payload | receiver/callback above |
| Client → server | `0x14b` | Two-byte packet emitted from a separate state branch | `CBattle::sendBattleResult` at `0x1000d3e24`; exact control meaning unknown |

### Connect event and acknowledgement

The IPA registers incoming `GMC2GW_PLAYER_CONNECT` as ID `0xda` at
`0x1001324fc`; its registration configuration is zero. The callback
`COtherServer::onClPlayerConnect` at `0x100133460` reads one dword from packet
offset `+8`, builds ID `0xdd` with total length `0x18`, and sends it through
`PlayerFullData::send`. The client writes a generated dword at `+4`, copies
the server event's `+8` dword into acknowledgement `+8`, and zeroes bytes
`+0x0c..+0x17`. The `+4` value's time/global inputs are not decoded. The
callback stores that generated value into its `NetInfo` object after sending.

This gives a static minimum for the server event's directly read span: 12
bytes. `linux-server/protocol/ios_v14.py` exposes a 12-byte server-event
candidate and a 24-byte acknowledgement decoder. Neither has been accepted by
a live IPA connection. The available legacy gateway registration inventory
does not show a direct ID-`0xdd` handler, so the corresponding server-side
route remains unidentified. Reproduce the IPA trace with:

```powershell
py -3 client-tools/gateway-next/trace-ios-connect-event.py ..\LOLTruyenKy_iOS_v14_FullScreen.ipa
```

The exact legacy manager has 130 calls through its imported
`registProcedurer`; the bounded scan finds no immediate `0xdd` in the preceding
16 instructions at those sites. The same scan detects the known `0x27` guard
registration. This leaves the old manager's `0xdd` route unsupported by the
current evidence; an indirect/computed registration is still possible. See
`trace-manager-registrations.py` for the reproducible scan.

After the connect phase, the IPA's ID-`0x01` login-event callback reads through
offset `+0xc1`, so the event must be at least `0xc2` bytes. It copies eight
bytes from `+0x4c` into its local login state; the low dword is then copied
into the outgoing guard request at `+0x0c`. Other direct reads occur at
`+0x5c`, `+0x6c`, `+0x7c`, `+0x8b`, `+0x8f`, `+0x9f`, and `+0xaf`. Their
meanings remain opaque. The static path does not show the saved `0xdd +4`
client value being checked by this callback.

The client `0x3a` serializer writes a 20-byte fixed prefix, a six-byte-stride
event list and a variable event tail. The legacy manager registers ID `0x3a`
and its handler at `0x437bd0` validates the same total-length equation:
`0x14 + packet[4] + 6 * packet[3]`. Its parser at `0x43e8f0` reaches the
accepted-result path `0x44ea00`; that path calls the `0x3b` result builder only
when session field `+0x4e0c` is nonzero. The builder mutates in-memory game,
session and player state, and marks dirty session bytes `+0x4569` and
`+0x456b` on observed branches. It builds the result, then calls `0x444040`.
That callee clears transient battle-context fields (`+0x4e0c`, `+0x4e70`,
`+0x4e10`, `+0x500c`, `+0x5014`, `+0x5048`, `+0x4e14..+0x4e1c`, and
`+0x4e20..+0x4e60`); it is not a database flush.

The independent batch saver at `0x452c40` treats these bytes separately. PvE
flag `session+0x4569` queues callback `0x4a0f80` with a `0xf38`-byte snapshot.
That callback builds `P_UPDATE_PLAYER_PVE2(%d,?,?,?,?,?,?,?)`, binds seven
opaque state values, and passes the query to DB helper `0x402dc0`. Activity
flag `session+0x456b` instead queues callback `0x4a1330` with a `0xf98`-byte
snapshot for `P_UPDATE_PLAYER_ACTIVITY2`. The PvE procedure candidate updates
`t_player_pve`. On 2026-12-15, a direct synthetic call in the isolated VPS
database accepted all seven blob parameters and persisted their expected
lengths/signatures across new MySQL client connections. See
[`pve-persistence-next.md`](pve-persistence-next.md) for offsets and details.

Static code connects the producer, `DatabaseThread` queue consumer, callback,
and procedure call. The isolated DB probe confirms a direct procedure write
and readback, not that the legacy worker succeeds in a live game session, the
real `0x3b` path reaches the saver, or player bootstrap reloads the saved PvE
state. A routine at `0x4a4880` issues a seven-column PvE SELECT and binds the
blobs into a destination structure; its caller and link to bootstrap remain
untraced. Outcome/reward rules also remain unresolved. Do not synthesize the
opaque PvE state values.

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
`DlgEmbattle::sendBattle` is a separate path into `_Z10sendBattlejjjj`. Its
mode-1 case emits ID `0x32`; the selected-level record contributes a word from
`+0x0a` to packet `+0x10..+0x11`, a dword from `+0x0c` to packet
`+0x12..+0x15`, and a byte from `+0x10` to packet `+0x16`. A caller argument is
written at `+0x17`, and packet byte `+0x18` is explicitly zeroed. Therefore
mode 1 selects the manager branch that initializes battle state and sends
`0x33`; the record field at `+0x0a` is not the branch selector. The remaining
mode-1 packet bytes should be rechecked against the current disassembly notes
before an encoder is implemented.
`DlgEmbattle::setBattle` stores the mode, level and payload arguments at
`0x10007451c`. Two UI callsites explicitly set mode 1 (`0x1000b7928` and
`0x1000b8d34`). `DlgEmbattle::ProcessMsg` calls the sender when the dialog is
not in mode `0x10` and at least one team slot other than slot zero is populated.
This confirms a real interactive UI route to the manager's `0x33` branch. In
`0x446860`, that branch first rejects a session whose active-battle field
`+0x4e0c` is nonzero; otherwise it initializes the battle context, sets mode
`+0x4e0a=1`,
increments a global counter into `+0x4e0c`, and sends `0x33`. The later `0x3a`
result path sees this active-battle flag and can call the `0x3b` builder.

After battle simulation, `CBattle` checks the result at `0x10008f600` through
`checkStageResult` (`0x10008f228`) for battle type `[this+0x65c] == 3`. Its
return value selects continuation, a virtual callback with argument 5, or
`setBattleResult`. In phase 1, `setBattleResult` maps `[this+0x460] <= 2` to
status `3 - value`, and larger values to 0; these statuses feed the `0x3a`
report. The semantics of `[this+0x460]`, the status values and the virtual
callback are not yet established, so none is labeled a win here.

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
`CPlayer::sendCommonData2Gateway` wrapper `0x442730`. Its fixed header is
`0x78` bytes; the table distinguishes observed packet values from their
unknown game meanings.

| Packet offset | Width | Builder observation |
|---:|---:|---|
| `+0x00` | 2 | ID `0x3b` |
| `+0x02` | 1 | Builder argument; `1` in IPA `1/1` route |
| `+0x03` | 1 | Starts at 0; later mode/status counter |
| `+0x04` | 4 | Starts at 0; populated from session counter/timestamp in selected paths |
| `+0x08` | 4 | Selected level (`this+0x4e70`) |
| `+0x0c` | 4 | 0 in IPA route; assigned from `this+0x5014` only in a gated mode-2 path |
| `+0x10` | 4 | Value read through `this+0x500c`; 0 on IPA route |
| `+0x14`, `+0x18`, `+0x1c` | 4 each | Zero in IPA route; populated by other modes |
| `+0x20` | 1 | Builder argument; fixed value `3` in IPA `1/1` route |
| `+0x21..+0x23` | 1 each | Counts for the three lists below |
| `+0x24` | 4 | Aggregate/reward-derived value; exact meaning unknown |
| `+0x28` | 1 | Mode from `this+0x4e0a`; value `1` in IPA route |
| `+0x29`, `+0x2a`, `+0x2c` | 1, 2, 4 | Copies from session offsets `+0xbb1`, `+0xb0`, `+0xe18` |
| `+0x30`, `+0x34` | 4 each | PvE stat and daily-stat lookups |
| `+0x38`, `+0x3c` | 4 each | Optional second stat pair; zero when no second key exists |
| `+0x40` | 4 | Mode-specific state/counter |
| `+0x44..+0x6b` | 0x28 | Explicitly zero-filled |
| `+0x6c`, `+0x70` | 4 each | Values from data object offsets `+0xe4`, `+0xe8` |
| `+0x74` | 1 | Derived mode byte |

The total length at `0x44e7e4..0x44e80e` is
`0x78 + 4 * packet[0x21] + 4 * packet[0x22] + 8 * packet[0x23]`. The three
sequential lists after the fixed prefix are: list 1 at `+0x78`, 4-byte records,
maximum 20; list 2 after list 1, 4-byte records over at most two source
entries; list 3 after both, 8-byte vector/mode-generated records. Their exact
game meanings are unknown. The IPA callback `CBattle::OnSmBattleResult` at
`0x1000d365c` consumes a conditional area beginning at `+0x39` on one branch.

For the IPA's `1/1` request, the manager calls the result builder with fixed
arguments that populate result packet fields `+0x02 = 1`, `+0x0c = 0`,
`+0x20 = 3`, and `+0x28 = 1`; the client callback takes its `+0x0c == 0`
branch, reads signed outcome byte `+0x20`, and does not copy the conditional
region at `+0x39` because `+0x18 == 0`. The builder updates PvE stats and marks
state dirty, but the inspected code does not prove a database write or that
outcome value `3` means a win/completed stage. It exposes no battle simulation
or win predicate before sending the result. Before building the response,
the manager checks resource/config limits, and on the `1/1` path debits
`this+0x90` by the global amount at `0x54992c` through `0x449870`. That helper
marks resource state dirty and emits a resource-change notification; it does
not issue SQL in the inspected path. A separate flush routine `0x452c40`
serializes dirty PvE/resource state and submits queue records through
`0x42b3c0`, but the eventual DB commit and stage-completion persistence remain
unverified. Do not equate receiving this response with a successful,
persistent PvE completion.

### Conditional guard request

The IPA does not always send guard ID `0x26` after receiving the ID-`0x01`
login event. `PlayerFullData::sendGuardPwd` first checks a byte at object
offset `+0x33f8`; if it is zero, it returns false without creating the guard
packet. `setOnlineClient` then takes a separate state/update path. If the byte
is nonzero, the client builds four selected indices and sends ID `0x26`.
The inspected `onClPlayerLogin` callback does not set this flag directly, and
its source remains unresolved. Therefore the one-shot probe's expectation of
an ID-`0x26` follow-up is conditional and cannot be treated as the next packet
for every account/session.

The all-zero ID-`0x01` reply used by the probe is still an unverified server
message. `CLIENT_CLOSED_CONNECTION` only establishes that the IPA closed after
that synthetic reply; it does not identify whether the transport transform,
sequence, or event contents caused the close. A real backend response is
needed to distinguish those cases.

## Guard mismatch

The iOS request builder writes `0x26` into its 20-byte local message. The
legacy manager registers `GMC2M_CHECK_GUARD_PWD` at ID `0x27` (constructor
`0x4bb1b0`, handler `0x4bb200`). Gateway and manager common-envelope code
preserve the nested ID, and the dispatcher performs exact ID lookup. The
legacy manager's `0x27` handler therefore cannot be reached by this IPA's
`0x26` request through the observed path. An exact-build registrar inventory
found the single `0x27` constructor and no direct `0x26` registration in the
manager; bounded scans of the available gateway, battle, log and mail services
also found no direct `0x26` registration. No distinct alternate server build
is present in the workspace to pair with this IPA.

The iOS builder also leaves bytes `+6..+7` unwritten in the visible code and
writes the four selected challenge bytes at `+2..+5`, zero at `+8..+11`, the
argument at `+12..+15`, and a state dword at `+16..+19`. The manager's `0x27`
procedure object sets expected length to zero, mode to zero and type mask to
bit 2. Its common validator checks that flag bit and skips length comparisons
when expected length is zero, so it imposes no fixed/minimum packet length.

The focused IPA trace is reproducible with
`py -3 client-tools/gateway-next/trace-guard-flow.py ..\LOLTruyenKy_iOS_v14_FullScreen.ipa`
from the repository root. The IPA registers incoming ID `0x01` to
`GMC2GW_PLAYER_LOGIN::process` at `0x10012a620`; its valid path calls
`COtherServer::onClPlayerLogin` at `0x1001333a8`. The callback reads through
packet offset `+0xc1`, with no visible local length check. It copies eight bytes
from login message `+0x4c` into temporary `LoginClientInfo+0x6c`, then calls
`PlayerFullData::setOnlineClient` at `0x100133430`. That method loads the dword
at structure offset `+0x6c` and passes it to `sendGuardPwd` at `0x1000da350`.
Thus guard request `+0x0c..+0x0f` comes from the low dword of the original
login message at `+0x4c`. The request is ID `0x26`, exactly 20 bytes: four
selected indices in `0..47` at `+2..+5`, bytes `+6..+7` not written by this
builder, zero at `+8..+0xb`, the dword from login `+0x4c` at `+0xc..+0xf`,
and client state at `+0x10..+0x13`. The client stores the packed random
selection at `+0x3429`; index meanings and the other two values remain unknown.

The client also registers incoming ID `0x26` at constructor call
`0x100048af4`. Its vtable points to
`GMM2C_PLAYER_LOGIN_GUARD_PWD::process` at `0x1000476ac`, which dispatches to
`CLogin::OnL2CLoginGuardPwd` at `0x100038aa8`. The registration sets no fixed
expected size. The callback unconditionally reads dwords at `+8` and `+0x10`,
so a reply must contain at least 20 bytes for those reads to stay within the
message. This is a memory-safe lower bound, not proof of the accepted minimum
or of a successful reply schema. Reproduce these addresses with the trace
script above; its artifact hash is checked against the supplied IPA.

A separate incoming ID `0x29` is registered to
`GMM2C_GUARD_PWD_WRONG::process` at `0x100047828`, which calls
`CLogin::OnL2CWrongGuardPwd` at `0x100038b00`. That callback sets the client
guard flag and clears loading without reading response fields. The IPA thus has
distinct guard-success (`0x26`) and wrong-guard (`0x29`) receive paths. This
identifies the response command IDs, but not the values required in a `0x26`
reply or whether that reply alone starts the bootstrap.

Receive callback `0x100038aa8` does not branch on response values. It copies
the response dword at `+0x10` into a global field `+0x805c`, duplicates the
dword at `+8` into client state `+0x10064`, calls a `login.loading` cleanup
helper and clears client halfword `+0xf4`. This identifies state updates but
does not establish success semantics or field meanings. A bounded scan found
no direct reads of the two target state fields and no direct call from this
callback to the bootstrap receiver; this does not rule out indirect use. The
callback itself is not shown to gate login. Separately, the legacy manager's
successful ID-`0x27` guard path changes session state and calls startup
serializer `0x443670`, so that manager path gates bootstrap on guard success.

The manager-side helper at `0x4a8620` obtains the current session using values
from `NetInfo+0x10040` and `+0x10044`, checks a session state byte at `+0x37`,
then validates four selected challenge indices. For each index it checks a
server-side challenge array at player/session-object `+0x3bb1..+0x3bb4` against
the range `0..47`, and compares the corresponding server byte from
`+0x3b80[index]` with a supplied byte read from its request pointer at
`+0x14..+0x17`. On success it transitions state via `0x459560(..., 3)` and
calls startup serializer `0x443670` with a dword read at request `+0x18`;
failure follows the error path through `0x45a850`.
That legacy failure helper initializes response ID `0x03` and submits a
`0x18`-byte packet through manager send helper `0x4a5ff0`. This differs from the
IPA's registered wrong-guard response ID `0x29`; no mapping between those
responses is present in the examined code.

The pointer base is now reconciled: manager dispatcher `0x100151e0` loads the
ID from the inner payload and passes that same pointer to the registered
procedure; gateway code strips only the 12-byte outer envelope and copies the
declared inner body unchanged. Thus helper offsets are relative to the start of
the IPA message. The IPA declares 20 bytes, ending at `+0x13`, while the old
manager reads challenge bytes at `+0x14..+0x17` and a dword at `+0x18..+0x1b`.
These are out-of-bounds for the declared request, in addition to the exact ID
mismatch. No frame adjustment or simple ID alias reconciles this build pair.
The Linux server must implement the IPA's actual 20-byte `0x26` flow from its
client-side semantics; it must not call the old helper against this payload.
The client's `arg`/state meanings and required `0x26` reply-field values remain
unknown. Static code identifies `0x26` as the client's successful guard-reply
path and `0x29` as its wrong-guard path, but does not establish whether a
20-byte zero-filled `0x26` reply is accepted or whether it alone starts the
bootstrap. The old manager's failure response is ID `0x03`, so its success and
failure packet sequence cannot be copied as-is for this IPA.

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

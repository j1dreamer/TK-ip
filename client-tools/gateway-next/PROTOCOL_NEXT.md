# Gateway common packet: static findings

Scope: local static analysis only. No VPS/network activity and no runtime packet capture.

## Artifact identity

| Artifact | SHA-256 |
|---|---|
| `TTYXServer/Server/bin/hp_servergateway.exe` | `c833a300598f648b798a26fe9a838ac0797f77957521564d965fb2c1584334f3` |
| `TTYXServer/Server/bin/hp_servermanager.exe` | `4a067fe3ce2bd005e180167a29ea6aeccbca5b337f8d3c290bc69072532c0b5f` |
| `TTYXServer/Server/bin/n3_netio.dll` | `2efa8f57098496a3fadf0145df7d7bc678d4f5fbd746e4e4d2fca80175586da8` |
| Vietnamese `libhpclient.so` | `e62b86711d5f7a30d8aa417b2942438c9548e0f0554f1c6c6628da3270cf4b92` |
| Original `libhpclient.so` | `22bd281adb52f6ada15453fe3cfc891c6e2efed2e0a04fb668106fb6ad5550f6` |

## Direct observations

- Gateway `0x4031b0` validates `input[4] + 8 == supplied_length` (`0x40327d..0x403289`). Thus its `GMC2M_COMMON` envelope has an 8-byte prefix followed by exactly the declared inner body.
- It sets `inner = input + 8`, reads a 16-bit inner message ID at `inner[0..1]` (`0x403299..0x40329f`), and compares that unchanged value to `0x80`, `0x84`, and `0xea` for a statistics bypass (`0x4032a2..0x4032c2`). No `+1` or `0x26 -> 0x27` rewrite occurs in this visible code.
- The gateway obtains an object via the indirect call through `0x40c178` and calls its vtable slot `+0x44` (`0x4032da..0x4032f0`), passing a length derived from the envelope length plus `0x0c` and an output pointer. The callee is indirect and unresolved here.
- If that call yields an output pointer, gateway writes outer ID `0x00e1` at output offset 0, copies two 32-bit fields from the selected route/session object to offsets 4 and 8, then calls `0x409884` with destination `output+0x0c`, source set to the inner pointer, and length equal to the declared inner-body length (`0x4032f4..0x403323`). It then invokes another indirect vtable slot `+0x48` (`0x403326..0x40333e`).
- `0x409884` itself is a PE import thunk (`jmp dword ptr [0x40c0b0]`), not an implementation. PE imports resolve `0x40c0b0` to `MSVCR100.dll!memcpy`; adjacent relevant imports are `0x40c0b8` = operator new, `0x40c0fc` = `_CxxThrowException`, and `0x40c08c` = `std::exception` copy constructor.
- Existing gateway registration evidence identifies `GMC2M_COMMON` as ID `0xe1`, handled by `0x409510`, which calls `0x4031b0`. That is the outer gateway envelope. The `0xe1` written at `0x403300` confirms the same outer ID on the response path.
- Manager evidence identifies `GMC2M_CHECK_GUARD_PWD` as ID `0x27`, with registration/constructor at `0x4bb1b0`, vtable pointer at `0x529840`, and first method `0x4bb200`. Client evidence identifies `PlayerFullData::sendGuardPwd` writing message ID `0x26` and declared length `0x14` (20) into its local message buffer before using the generic send path.

## Manager dispatch path added

- Manager constructor `0x436020` sets vtable `0x4e52c0` and registers this procedural handler for ID `0xe1` by calling the imported singleton getter at `0x4dc65c`, then imported `registProcedurer` at `0x4dc660`. This confirms the manager itself has an outer `GMC2M_COMMON` registration at `0xe1`.
- Its handler `0x436070` validates the common message via `0x436180`, then calls `0x43da60` (`0x4360f6..0x436113`) when the relevant shared flag is enabled; otherwise it also reaches `0x43da60` (`0x436148..0x43615e`). `0x43da60` computes `payload_size = supplied_size - 0x0c`, builds a local header from that size, and passes `input + 0x0c` as the payload buffer to `rvNMsgDispatcher::process`.
- Manager IAT parsing on the exact hashed executable resolved `0x4dc65c` to `n3_netio.dll!?getInstance@rvNMsgDispatcher...`, `0x4dc660` to `...registProcedurer...`, and `0x4dc654` to `...process@rvNMsgDispatcher...(NetInfo*, PBE, MsgHead const&, unsigned)`. The exact matching `n3_netio.dll` is present and hashes to `2efa8f57098496a3fadf0145df7d7bc678d4f5fbd746e4e4d2fca80175586da8`.
- In that DLL, exported `rvNMsgDispatcher::process` is at `0x100151e0`. It reads the 16-bit ID directly from the first two payload bytes (`movzx edi, word ptr [ebx]` at `0x10015203`), compares that value to dispatcher capacity (`[esi+0x0c]`), then calls the lookup with that exact `edi` index (`0x10015206..0x10015219`). For a populated entry it dispatches the procedure found at the same exact index (`0x1001521e..0x10015230`). There is no increment/decrement or `0x26 -> 0x27` remapping in this routine. If the ID is out of range or the slot is empty, it follows the fallback path at `0x10015239..0x10015258` (or logs/returns false when no fallback exists).
- The manager's `GMC2M_CHECK_GUARD_PWD` constructor at `0x4bb1b0` passes literal `0x27` to `rvNMsgDispatcher::registProcedurer`; the client's `sendGuardPwd` writes literal `0x26`. Since the common handler forwards the original payload and `process` indexes directly from its first 16 bits, `0x26` selects a different slot from `0x27` and cannot reach this guard handler through this path.
- The exact `0x27` handler registration sets expected length to zero, mode zero and message-type mask bit 2. The common validator checks the mask but skips exact/minimum length checks when expected length is zero.
- With dispatcher and envelope bases reconciled, the old handler's helper reads from the unchanged inner-payload base: challenge bytes at `+0x14..+0x17` and a dword at `+0x18..+0x1b`. The IPA declares a 20-byte payload ending at `+0x13`; its request is therefore structurally incompatible with that helper, independently of the ID mismatch.
- A bounded registrar census of the exact server build found no direct `0x26` registration in the manager, gateway, battle, log or mail service. No distinct alternate server build was found in the workspace. This is a static inventory of available builds, not a claim about external versions.
- Gateway IAT parsing resolves `0x40c0b0` exactly to `MSVCR100.dll!memcpy`. At `0x40331e`, the call arguments make the copy destination `output + 0x0c`, source the nested-body pointer, and count the declared inner length. Thus this copy is byte-preserving, with confidence high.

## Conclusion and confidence

The client message is nested inside an outer `0xe1` common envelope, and both gateway and manager have explicit `0xe1` generic-common handlers. Gateway `memcpy` and manager's extraction preserve the nested payload. The exact manager dispatcher performs an exact ID lookup, and its handler helper reads beyond the IPA's declared 20-byte request. The available client/server pair therefore has both a command-ID mismatch and an incompatible guard payload; there is no evidence that a frame offset or default alias fixes either mismatch. Runtime capture is still needed to verify delivery from the installed IPA.

Evidence strength: high for the exact gateway instructions, the 8-byte gateway envelope and 12-byte manager envelope arithmetic, byte-preserving copy, outer `0xe1` registrations, manager guard registration and validator settings, helper payload offsets, client-local `0x26`/20-byte construction, exact imported function identities, and exact-index dispatcher semantics. Runtime delivery remains unobserved.

## Concrete remaining gap

The static path resolves to a functional blocker: the client emits a 20-byte `0x26` request, while the available manager registers `0x27` and its helper expects fields beyond that payload. Do not fix this by changing only the opcode or calling the legacy helper with an unchecked pointer. Remaining work is to trace the IPA callsite argument/state fields and response callback to establish the intended 20-byte `0x26` semantics, then implement that command safely in the Linux server. Runtime capture at `rvNMsgDispatcher::process` will still be needed to confirm installed-client delivery.

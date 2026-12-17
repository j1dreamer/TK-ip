# Manager post-load trace: follow-up targets

## Scope

Static Capstone disassembly of `TTYXServer/Server/bin/hp_servermanager.exe`, PE32 image base `0x400000`, SHA-256 `4a067fe3ce2bd005e180167a29ea6aeccbca5b337f8d3c290bc69072532c0b5f`. Analysis is limited to targets `0x402dc0`, `0x4527c0`, and `0x452280`, plus their immediate message-send wrapper. No runtime traffic was examined.

## Findings

### `0x402dc0`

This is a member function with one stack argument and `ret 4`. It consumes an input pointer, uses the object at `this+0x14` in a call through the import slot at `0x4dc42c`, records a 16-bit result, and updates a boolean at `this+0x1a`. It also checks a byte-count/time-like value against global `0x559734`, with diagnostic branches through import slot `0x4dc440`. The disassembly is consistent with a transport receive/read helper and error/timeout handling. It does not construct a message ID or provide evidence of a post-load client response.

### `0x452280`

This function obtains a record using `0x464d90`, initializes a local message object at `[ebp-0x750]`, and writes the 16-bit value `0x7b` at its start. It fills message data through several helpers, then passes length `0x738` and the message-object address to `0x442730`.

### `0x4527c0`

This function also initializes a local message object, this time at `[ebp-0x7a4]`, and writes `0x7b` at its start. Its later call to `0x442730` likewise passes length `0x738` and that object address. The two routines therefore construct same-ID, same-sized messages, with distinct source data/control flow.

### Direct callers and `0x4a2d00` context

A direct-call scan of the manager `.text` section found these call sites:

| Target | Direct call sites |
|---|---|
| `0x452280` | `0x449d35`, `0x4a2ed7`, `0x4a6807` |
| `0x4527c0` | `0x449daa`, `0x4a2e6b`, `0x4a6898` |

The pair at `0x4a2ed7` / `0x4a2e6b` is inside task `0x4a2d00`, queued by `0x4a2a90`. That task walks 64-byte records, resolves a session for each record, and chooses one of the two `0x7b` builders based on a record flag. Records that do not take either builder path are passed to task `0x4a2fc0`, which formats a diagnostic string and submits it to `0x402dc0`.

The other four callers are in two separate routines. `0x449b50` dispatches on the first byte of an input record and calls `0x452280` in one case. Routine `0x4a6680` branches on a byte at input offset `+0x14`; its `0x2d` and `0x33` cases call `0x452280` and `0x4527c0` after parsing the input. The meanings of those command cases are not recovered. These call sites place the `0x7b` builders in record and gameplay-input processing; they do not identify the receiver or any login-success response.

### Send wrapper `0x442730`

`0x442730` forwards its two arguments and fixed transport parameters to `0x4a5ff0` through an object rooted at `0x3f82d98`. This supports that the buffers are handed to a network-send path. The destination semantics and protocol layer are not resolved by this wrapper alone.

### Session routing in `0x4a5ff0`

`0x4a5ff0` resolves a session using argument `+0x10` and drops the send when no session is found or its state byte at `+0x37` is zero. With argument `+0x14 == 0`, it sends the supplied buffer and length through the session connection's vtable slot `+0x34`. With a nonzero `+0x14`, it builds a route envelope and calls the manager's network dispatch slot at `0x4dc2e8`.

The manager wrapper `0x442730` supplies session fields at `+0x3ac0` and `+0x3ac8`, flag `1`, and envelope ID `0xdf`; its input buffer remains the inner message. The gateway registration inventory maps ID `0xdf`/223 to `GMS2C_COMMON`. This establishes the manager-to-gateway common-envelope route used by the `0x7b` builders. The downstream socket framing and client transport encryption are separate layers and are not decoded by this trace.

## Protocol conclusion

The evidence supports an outbound message buffer whose first 16-bit word is `0x007b` and whose passed length is `0x738` bytes (1848 decimal), from each of `0x452280` and `0x4527c0`. The inspected call sites use these builders in record or gameplay-input processing, not in the ID-`0x04` login-success constructor. This is insufficient to identify them as a client-facing login-success response: the exact message class, destination, total-vs-payload length convention, and field layout are not established here. The large body is populated through additional routines and remains unmapped. Neither constructor establishes the registered gateway message ID 391 (`GM2S_SELECT_PLAYER`).

Accordingly, the next client response after player-data load remains unidentified. Do not add a protocol encoder based on ID `0x7b` alone. Continue by identifying the destination and protocol layer behind `0x4a5ff0`, then trace how the manager's `0x04` login-success packet and bootstrap packets reach the IPA session.

## Reproduction notes

The disassembly used the bundled `analysis-deps/capstone` Python package and the PE section-table VA-to-file-offset mapping shown in `manager-success.md`. The key instructions were:

```text
0x452280: mov word ptr [ebp - 0x750], 0x7b
0x452280: push 0x738; push &([ebp - 0x750]); call 0x442730
0x4527c0: mov word ptr [ebp - 0x7a4], 0x7b
0x4527c0: push 0x738; push &([ebp - 0x7a4]); call 0x442730
0x442730: call 0x4a5ff0
```

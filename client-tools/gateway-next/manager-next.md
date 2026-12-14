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

### Send wrapper `0x442730`

`0x442730` forwards its two arguments and fixed transport parameters to `0x4a5ff0` through an object rooted at `0x3f82d98`. This supports that the buffers are handed to a network-send path. The destination semantics and protocol layer are not resolved by this wrapper alone.

## Protocol conclusion

The evidence supports an outbound message buffer whose first 16-bit word is `0x007b` and whose passed length is `0x738` bytes (1848 decimal), from each of `0x452280` and `0x4527c0`. This is **not** enough to call it a client-facing login-success response: the exact message class, destination, total-vs-payload length convention, and field layout are not established here. The large body is populated through additional routines and remains unmapped. No evidence in these target bodies links either routine to the post-player-load task `0x4a2a90`/`0x4a2d00`, and neither establishes the registered gateway message ID 391 (`GM2S_SELECT_PLAYER`).

Accordingly, the next client response after player-data load remains unidentified. Do not add a protocol encoder based on ID `0x7b` alone. Continue by resolving callers of `0x452280`/`0x4527c0`, identifying the singleton/transport behind `0x4a5ff0`, and tracing `0x4a2d00` into those callers or a separate response constructor.

## Reproduction notes

The disassembly used the bundled `analysis-deps/capstone` Python package and the PE section-table VA-to-file-offset mapping shown in `manager-success.md`. The key instructions were:

```text
0x452280: mov word ptr [ebp - 0x750], 0x7b
0x452280: push 0x738; push &([ebp - 0x750]); call 0x442730
0x4527c0: mov word ptr [ebp - 0x7a4], 0x7b
0x4527c0: push 0x738; push &([ebp - 0x7a4]); call 0x442730
0x442730: call 0x4a5ff0
```

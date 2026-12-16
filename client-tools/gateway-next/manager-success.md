# Manager login: evidence after player-data load

## Scope and artifact

This is a static trace of `TTYXServer/Server/bin/hp_servermanager.exe` (PE32, image base `0x400000`; SHA-256 `4a067fe3ce2bd005e180167a29ea6aeccbca5b337f8d3c290bc69072532c0b5f`). It does not establish runtime behavior or a complete successful login. Disassembly below was produced locally with the bundled Capstone Python package at `analysis-deps/capstone`; no network request or credential was used.

## Reproducible disassembly

The following maps VAs using the PE section table and disassembles the functions relevant to the post-authentication path:

```powershell
@'
import sys, struct
sys.path.insert(0, 'analysis-deps')
from capstone import Cs, CS_ARCH_X86, CS_MODE_32

path = 'TTYXServer/Server/bin/hp_servermanager.exe'
data = open(path, 'rb').read()
pe = struct.unpack_from('<I', data, 0x3c)[0]
image_base = struct.unpack_from('<I', data, pe + 24 + 28)[0]
section_count = struct.unpack_from('<H', data, pe + 6)[0]
optional_size = struct.unpack_from('<H', data, pe + 20)[0]
section_table = pe + 24 + optional_size
sections = []
for i in range(section_count):
    p = section_table + 40 * i
    name = data[p:p+8].split(b'\0')[0].decode('ascii', 'replace')
    virtual_size, rva, raw_size, raw = struct.unpack_from('<IIII', data, p + 8)
    sections.append((rva, max(virtual_size, raw_size), raw, name))

def file_offset(va):
    rva = va - image_base
    for start, size, raw, _ in sections:
        if start <= rva < start + size:
            return raw + rva - start
    raise ValueError(hex(va))

md = Cs(CS_ARCH_X86, CS_MODE_32)
for start, size in [(0x49f9d0, 0x130), (0x4a5760, 0x170),
                    (0x4a58c0, 0x3e0), (0x4a2a90, 0x100),
                    (0x4a2d00, 0x2c0), (0x4a2fc0, 0xd0)]:
    print(f'\\n--- {start:#x} ---')
    off = file_offset(start)
    for ins in md.disasm(data[off:off+size], start):
        print(f'{ins.address:08x}: {ins.mnemonic:8} {ins.op_str}')
'@ | py -3 -
```

## Observed control flow

1. In manager task `0x49f9d0`, result status at object offset `0xbc` selects the error branch when nonzero. That branch calls `0x45a850` with that same status, then cleans up the session. On status zero, the task continues through player selection and calls `0x49f930` to enqueue task `0x4a5760`.
2. `0x4a5760` calls `0x4a4240`. The latter formats one of two SQL templates at `0x51c084` / `0x51c0a8` (the strings are `P_GET_PLAYER_DATA_BY_ID` / `P_GET_PLAYER_DATA`) according to its input, then reads the returned database state. A nonzero return stops the subsequent success path. On zero, it runs `0x4a4350` and continues into callback `0x4a58c0`.
3. In `0x4a58c0`, status at offset `0xbc` of the result is again checked. When zero, the callback resolves/creates a player object, copies player-data regions into that object, invokes `0x46d500` and `0x443290`, and calls `0x491ff0` to update the manager's session/player association. If the callback's setup path was taken, it also calls `0x490840` for cleanup.
4. After queueing callback `0x4a58c0`, `0x4a5760` calls `0x4a2a90` when its local result remains zero. This is a separate scheduled path; it does not wait for callback `0x4a58c0` to return. `0x4a2a90` queues task `0x4a2d00`. That task iterates records, invokes `0x4527c0` or `0x452280` for records with an associated session object, and queues `0x4a2fc0` for each record. `0x4a2fc0` formats a string from record fields using template `0x518d00` and passes it to `0x402dc0`.

These instructions show player-data processing and follow-on task scheduling. They do **not** by themselves identify the queued string/helper as a client response. The exact semantics of `0x402dc0`, the record being iterated, and the later client-facing exchange are not established by this trace.

## Message evidence and limits

- The concrete manager-to-gateway response already identified in the surrounding login trace is ID `3`, RTTI class `GMM2GW_PLAYER_LOGIN`, emitted by `0x45a850` with a 24-byte buffer. The fields observed are two 8-byte values at offsets 4 and 12 and a 16-bit status at offset 20; retain the remaining/padding bytes as unknown. Gateway registration for ID 3 is at `0x40b190`, and its handler is `0x406250`.
- In `0x49f9d0`, the visible call to `0x45a850` is on the **nonzero-status error branch**. It is not evidence that an ID-3 success response is sent after player loading. The gateway's `0x406250` handler updates session state from ID 3 and, when its status word is nonzero, calls `0x4060b0`; this is consistent with the observed error/status path and does not establish the post-load success response.
- The gateway registration inventory contains ID `391`, RTTI `GM2S_SELECT_PLAYER` (`client-tools/gateway-registrations.json`). Its presence alone does not prove that manager function `0x4a2a90` or callback `0x4a2d00` emits it, nor does it provide an ID-391 payload layout. No ID/length/header construction for ID 391 was found in the bounded disassembly above.
- A later trace found a separate manager constructor at `0x443670` that sends ID `0x12` with `0xa10` opaque bytes from player-object offset `+0x11c`. Client registration confirms ID `0x12` is `GMM2C_PLAYER_LOGIN`; the ID `0x7b` messages from `0x452280`/`0x4527c0` are `GMM2C_MALL_ITEMS`. The `0x443670` routine is not called directly from the post-load callback examined here, so its presence still does not prove the post-load success sequence. Details: [player-login-flow.md](player-login-flow.md).
- Therefore the **next outbound success response after player-data load remains unidentified**: no response ID, payload length, or client-facing protocol class can be claimed from this path yet. Do not treat ID 3/status zero, ID 391's registered class name, or the string formatted at `0x4a2fc0` as proof of such a response.

## Next static targets

The call sites for `0x452280` and `0x4527c0` are now mapped to record and gameplay-input processing; see [manager-next.md](manager-next.md). The next static step is to identify the destination/protocol layer behind `0x4a5ff0` and trace how the `0x04` login-success and bootstrap messages are routed to the IPA session. Runtime or capture evidence is still needed to call the resulting exchange a successful client login.

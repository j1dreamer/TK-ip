# Login-success callback payload accesses

## Scope and evidence

Static ARM disassembly using Capstone and pyelftools from `analysis-deps`. The VN ELF is `client-tools/vietnam-libhpclient.so` (SHA-256 `e62b86711d5f7a30d8aa417b2942438c9548e0f0554f1c6c6628da3270cf4b92`). Its `CGame::OnSmLoginSuccess(NetInfo*, const char*, int)` is at VA `0x85cb0`, size 6096 bytes. Under the ARM calling convention, the callback copies `r2` to `r5` at entry; all body-relative observations below are instructions using that pointer before it is repurposed at `0x85e70`.

## Direct body-relative observations

| Offset | Access / use in callback | What the binary establishes |
|---:|---|---|
| `+0x04` | 32-bit load at `0x85d78`; copied into a game object | A 4-byte value is consumed. Meaning unknown. |
| `+0x08` | 32-bit load at `0x85d7c`; copied into a game object | A 4-byte value is consumed. Meaning unknown. |
| `+0x112` | 16-bit load at `0x85d90` (`r2=0x112`); copied as halfword | A 2-byte value is consumed. Meaning unknown. |
| `+0x114` | 32-bit load at `0x85d14`; passed to helper `0xf86e4` together with `+0x128` | Pair of values supplied to an unresolved helper; neither is proven to be a length. |
| `+0x118` | 32-bit load at `0x85d94`; copied into a game object | A 4-byte value is consumed. Meaning unknown. |
| `+0x11c` | 32-bit load at `0x85dd4` in a comparison against a value derived from a `NetInfo` object; also loaded at `0x85e70` and copied to game state | A 4-byte value is used as a comparison/control value and later stored. No length semantics proven. |
| `+0x120` | 32-bit load at `0x8662c`; tested for zero and its truth value stored as a byte | A flag-like condition is derived from this value on one branch. Exact meaning unknown. |
| `+0x128` | 32-bit load at `0x85cdc` (conditional path) and at `0x85d10`; paired with `+0x114` in helper `0xf86e4` | 4-byte value passed to helper; not enough evidence to call it a length or pointer. |
| `+0x12c` | 32-bit load at `0x85d20`; value stored through a global pointer | A 4-byte value is consumed and copied to global state. |
| `+0x130` | 32-bit load at `0x85d24`; value stored through a global pointer | A 4-byte value is consumed and copied to global state. |
| `+0x134` | Address `body+0x134` passed to helper `0x10c178` | The callback passes a region beginning here to an unresolved helper; no element count/stride established. |
| `+0x1b4` | 8-bit load at `0x85d50`; widened and copied to global state | A byte is consumed. Meaning unknown. |

The callback also passes `body+0x10` with constant `0xf8` to helper `0x721d0` at `0x85d54–0x85d68`. This establishes that a 248-byte region beginning at `+0x10` is supplied to that helper, not that the callback has decoded 248 bytes of independent scalar fields. The helper's behavior is unresolved.

## Corrected length and ID cross-check

The Android registration trace now confirms ID `0x12` is
`GMM2C_PLAYER_LOGIN`; ID `0x7b` is `GMM2C_MALL_ITEMS` (see
`registration-mapping.md`). The manager routines `0x452280` and `0x4527c0`
write ID `0x7b` and pass length `0x738`, so those messages are not the login
success message.

Separately, manager routine `0x443670` constructs ID `0x12`, copies `0xa10`
bytes from player-object offset `+0x11c` to message offset `+4`, and passes
`0xa14` bytes to its send path. Bytes 2–3 are unexplained. This is the manager
constructor that matches the client login receiver by numeric ID, but no
runtime capture confirms the exact buffer-to-callback body offset or proves
that this send occurs directly after the database callback. The copied payload
fields and initialization rules remain unknown (see
`player-login-flow.md`).

## Conclusion

This analysis narrows the callback's directly observed body accesses to the offsets and widths above. It does not recover field names, array/string lengths, or a complete schema. Several complex operations are delegated to helpers, including the region at `+0x10` and the region at `+0x134`. Keep the payload parser and encoder unspecified until those helpers and the relationship between manager send and client callback are resolved.

## Reproduction

From the repository root, disassemble the callback with:

```powershell
py -3 -c "import sys,runpy; sys.path.insert(0, r'D:\Dev\TK\analysis-deps'); sys.argv=['client-tools/disassemble_elf.py','client-tools/vietnam-libhpclient.so','OnSmLoginSuccess']; runpy.run_path(sys.argv[0],run_name='__main__')"
```

Inspect only memory operations based on the incoming `r2`/saved `r5` before `r5` changes to a stack-local address at `0x85e70`; later `[r5,...]` operands refer to local parsing state, not the network body.

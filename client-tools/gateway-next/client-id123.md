# Client ELF trace for manager ID 0x7b

## Artifacts

Two ARM ELF `libhpclient.so` files were examined with Capstone 5 and pyelftools 0.33 from `analysis-deps`:

- VN: `client-tools/vietnam-libhpclient.so`, SHA-256 `e62b86711d5f7a30d8aa417b2942438c9548e0f0554f1c6c6628da3270cf4b92`.
- Original: `ios-port/android-libs/libhpclient.so`, SHA-256 `22bd281adb52f6ada15453fe3cfc891c6e2efed2e0a04fb668106fb6ad5550f6`.

Both export named `rvNMsgProcedurer_*` receiver wrappers. The VN build has:

| Procedure wrapper | VA | Callback |
|---|---:|---|
| `rvNMsgProcedurer_GMM2C_PLAYER_LOGIN::process` | `0x214394` | `CGame::OnSmLoginSuccess` at `0x85cb0` |
| `rvNMsgProcedurer_GMM2C_PLAYERDATA::process` | `0x213f2c` | `CGame::onSmPlayerCreate` at `0x85a74` |
| `rvNMsgProcedurer_GMM2C_PLAYER_DATAOK::process` | `0x213fbc` | `CGame::OnSmDataOk` at `0x83204` |

The original build has the same three wrappers at `0x23dc20`, `0x23d7b8`, and `0x23d848`, respectively. This establishes that the class names and callback routing exist in both builds. In each wrapper, the common message gate runs first; then the wrapper logs, validates the body against the supplied length, and dispatches to the callback with the network info, body pointer, and length. For example, `GMM2C_PLAYER_LOGIN::process` invokes the common gate at `0x212b30`, validates with helper `0x74198`, then calls `CGame::OnSmLoginSuccess`.

## ID mapping and payload limits

The inspected wrappers do not contain message-ID constants: the ID-to-procedurer binding is performed through `rvNMsgDispatcher::registProcedurer(uint16_t, rvNMsgProcedurer*)`, which is an undefined import from the client library's `libn3_netio` dependency. The available static symbols identify wrapper classes and callbacks, but the current trace has not recovered the registration call/data that binds numeric ID `0x007b` to one of them. Therefore `GMM2C_PLAYER_LOGIN` is a plausible semantic candidate for a large post-authentication message, but it is **not yet proven to be ID 123**.

No payload field offsets have been established. The manager trace establishes an outbound 16-bit ID `0x007b` and send length `0x738` from functions `0x452280` and `0x4527c0`; it does not establish how that length is counted or provide the body schema. Do not encode/decode ID 123 as `GMM2C_PLAYER_LOGIN` until the registration binding and callback field reads are correlated with the manager buffer construction.

## Reproduction notes

Run Python with `sys.path.insert(0, r'D:\Dev\TK\analysis-deps')`, then load `ELFFile` and disassemble the ARM functions at the addresses above with Capstone `CS_ARCH_ARM` / `CS_MODE_ARM`. Exported names and `st_size` values are available in `.dynsym` in both artifacts. The callback targets are direct `bl` instructions in the receiver wrappers.

## Registration check (2026-12-14)

`trace-client-registration.py` reproduces both exported process addresses/sizes, resolves the two dispatcher registration imports from `.rel.plt`, and disassembles the wrappers. It confirms the named wrapper has `st_size=144` in both ELFs. That is the machine-code function size; it is **not** a network payload length.

The VN wrapper passes `r5` (the received length) and `*[r4]` (a length/limit value from the message object) to import `0x74198`; only if that helper returns zero does it dispatch to `CGame::OnSmLoginSuccess` at `0x85cb0`. The original build has the corresponding sequence at `0x23dc74`, then calls `0x8c420`. This establishes a validation gate but not a numeric minimum/maximum payload size; the helper's behavior and message object initialization still need tracing.

The `.rel.plt` entries resolve `registProcedurer(uint16_t, rvNMsgProcedurer*)` at VN PLT `0x741c8` and original PLT `0x77ffc`; `registDefaultProcedurer(rvNMsgProcedurer*)` is at `0x741bc` and `0x77ff0`. A bounded scan of init-array routines shows calls to the default registrar (VN constructor `0x214604`, original `0x23df20`) but does not establish the ID assigned to this specific process object. It also does not find a direct call to `registProcedurer` in those scanned windows. Consequently, the ID-123 binding and accepted body length remain unproven. Keep ID `0x7b` semantically unidentified until a registration record/call is tied to this object's vtable or `_procedurer` object and the validation helper is resolved.

Reproduce with `py client-tools/gateway-next/trace-client-registration.py` from the repository root. The script prints hashes, symbol values/sizes, imported registrar PLT addresses, wrapper call sites, and the bounded init-array scan. Its verdict intentionally remains inconclusive rather than treating function size or semantic naming as protocol evidence.

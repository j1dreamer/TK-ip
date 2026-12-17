# GMM2C_PLAYER_LOGIN: manager/client correlation

## Scope and artifact

Static analysis of `TTYXServer/Server/bin/hp_servermanager.exe` and the Vietnamese Android `client-tools/vietnam-libhpclient.so`, using the existing Capstone 5 package under `analysis-deps`. The manager SHA-256 is `4a067fe3ce2bd005e180167a29ea6aeccbca5b337f8d3c290bc69072532c0b5f`; the client SHA-256 is `e62b86711d5f7a30d8aa417b2942438c9548e0f0554f1c6c6628da3270cf4b92`. This is static evidence, not a runtime/capture trace.

## Correlation findings

- Manager routines `0x452280` and `0x4527c0` each place the 16-bit value `0x007b` at the start of a local message buffer and pass that buffer with length `0x738` (1848) to `0x442730`. The prior focused disassembly and caveats are recorded in [manager-next.md](manager-next.md).
- The client exports `rvNMsgProcedurer_GMM2C_PLAYER_LOGIN::process` at `0x214394`; it dispatches to `CGame::OnSmLoginSuccess` at `0x85cb0`. Equivalent wrappers exist in the original client build, as documented in [client-id123.md](client-id123.md).
- Disassembly of `OnSmLoginSuccess` (ARM, 6096 bytes) shows it receives the message body pointer in `r5` and reads a range of offsets, including `+0x04`, `+0x08`, `+0x114`, `+0x118`, `+0x11c`, `+0x120`, `+0x128`, `+0x12c`, `+0x130`, `+0x134`, and `+0x1b4`. It then performs substantial parsing/processing through helper calls. These are observed body-relative accesses, but they do not establish a complete field schema: many reads are indirect through helpers, and several offsets may represent container/control data rather than standalone fields.
- The `GMM2C_PLAYER_LOGIN::process` wrapper itself has no numeric message constant. Registration is delegated to an undefined `rvNMsgDispatcher::registProcedurer(uint16_t, rvNMsgProcedurer*)` import in `libn3_netio`; the available client artifact does not show the binding of `0x7b` to this class.
- No static evidence located so far connects manager constructors `0x452280`/`0x4527c0` to a specific client receiver registration, nor ties these constructors to the post-load callback path. The shared ID and large length make the login class a plausible match, not proof.

## Conclusion

The manager-side observation is an outbound ID word `0x007b` and a send length of `0x738`; the client-side observation is a named login-success receiver and its callback. The numeric ID-to-class binding remains unproven, the meaning of the manager's length convention is unknown, and the callback's complete body layout has not been recovered. Therefore this trace does **not** establish that ID 123 is `GMM2C_PLAYER_LOGIN`, nor provide a justified parser/encoder schema. No parser or encoder was added.

## Reproduction

The existing wrapper inventory and the callback can be reproduced with the bundled tools:

```powershell
py -3 -c "import sys,runpy; sys.path.insert(0, r'D:\Dev\TK\analysis-deps'); sys.argv=['client-tools/disassemble_elf.py','client-tools/vietnam-libhpclient.so','OnSmLoginSuccess']; runpy.run_path(sys.argv[0],run_name='__main__')"
```

The script prints the entire callback, so inspect accesses relative to the incoming body pointer (`r5`) separately from stack and object-relative accesses. `client-id123.md` records wrapper addresses and the unresolved registration limitation; `manager-next.md` records the manager buffer ID, size, and send path limitation.

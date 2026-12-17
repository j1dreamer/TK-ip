# Android client procedure registration mapping

Analysis date: 2026-12-14. No network traffic was sent.

## Finding

In both inspected ARM Android client ELFs, numeric message ID `0x007b` (123) registers to `rvNMsgProcedurer_GMM2C_MALL_ITEMS`. The `GMM2C_PLAYER_LOGIN` procedure registers to ID `0x0012` (18), not 123.

| Build | ID 123 registration | ID 123 procedure object | ID 123 vtable | Login registration | Login object / vtable |
|---|---:|---:|---:|---:|---|
| VN | `bl 0x741c8` at `0x215324`, `r1=0x7b` | `0x2b0f2c`, `_ZN33rvNMsgProcedurer_GMM2C_MALL_ITEMS11_procedurerE` | `0x271748`, `_ZTV33rvNMsgProcedurer_GMM2C_MALL_ITEMS` | `bl 0x741c8` at `0x2147f0`, `r1=0x12` | `0x2b10e4` / `0x2713d8`, `...GMM2C_PLAYER_LOGIN...` |
| Original | `bl 0x77ffc` at `0x23edc0`, `r1=0x7b` | `0x2da288`, `_ZN33rvNMsgProcedurer_GMM2C_MALL_ITEMS11_procedurerE` | `0x2935c8`, `_ZTV33rvNMsgProcedurer_GMM2C_MALL_ITEMS` | `bl 0x77ffc` at `0x23e110`, `r1=0x12` | `0x2da478` / `0x2931e8`, `...GMM2C_PLAYER_LOGIN...` |

The second and fifth columns list object addresses passed in `r2` at the registrar call. The complete mangled login symbols are `_ZN35rvNMsgProcedurer_GMM2C_PLAYER_LOGIN11_procedurerE` and `_ZTV35rvNMsgProcedurer_GMM2C_PLAYER_LOGIN` in both builds.

## Evidence chain

The relevant constructors are present in `.init_array`: VN `0x214604`, original `0x23df20`. The previous trace scanned only the first 256 bytes per constructor, ending before the `registProcedurer` calls. Disassembling further exposes a repeated registration sequence. The constructor loads a vtable and static `_procedurer` address through GOT-relative slots, stores `vtable + 8` at the object address, initializes object fields, calls an object initializer, then passes the numeric ID in `r1` and object pointer in `r2` to the registrar PLT.

For ID 123, the object setup starts at VN `0x2152f4` and original `0x23ed90`. In the original ELF, constructor `r4` is `0x295364`; the PC-relative literal at `0x23f15c` yields GOT index `0xfffffe48`, selecting slot `0x2951ac`, whose relocated word is `0x2935c8`. The next literal at `0x23f160` yields index `0xfffffe4c`, selecting slot `0x2951b0`, with relocated word `0x2da288`. `.dynsym` identifies those addresses as the `GMM2C_MALL_ITEMS` vtable and `_procedurer` object. At `0x23edb8` the constructor loads `r1=0x7b`; at `0x23edbc` it moves the object pointer into `r2`; `0x23edc0` calls the `registProcedurer` PLT (`0x77ffc`).

In VN, the corresponding two GOT slots are `0x2731e8` and `0x2731ec`, resolving to vtable `0x271748` and object `0x2b0f2c`; at `0x21531c` it loads `r1=0x7b`, then calls the registrar at `0x215324` (PLT `0x741c8`). The named symbols in `.dynsym` are `_ZTV33rvNMsgProcedurer_GMM2C_MALL_ITEMS` and `_ZN33rvNMsgProcedurer_GMM2C_MALL_ITEMS11_procedurerE`.

The same sequence ties the login object independently: constructor setup at VN `0x2147c0` loads vtable `0x2713d8` and object `0x2b10e4`, then call `0x2147f0` registers it with `r1=0x12`. Original setup at `0x23e0e0` loads vtable `0x2931e8` and object `0x2da478`, then call `0x23e110` registers it with `r1=0x12`. These values map through `.dynsym` to `GMM2C_PLAYER_LOGIN` symbols.

## Scope and limits

This proves the numeric registration mapping for these two client builds and disproves the earlier semantic guess that ID 123 was login. It does not establish the payload schema or the meaning/counting of the manager-side send length `0x738`. The receiver wrapper's validation helper still needs analysis before stating accepted body limits. The named process function's `st_size=144` is machine-code size, not a packet length.

Artifacts and hashes are recorded in [client-id123.md](client-id123.md). The initial reproduction script is [trace-client-registration.py](trace-client-registration.py); its 256-byte constructor scan was insufficient for finding these later registrar calls, so the addresses and GOT calculations above come from the extended manual Capstone/pyelftools trace.

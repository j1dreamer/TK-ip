# Android-correlated manager packet ID 18 constructor evidence

> This class association relies on Android client registrations. For IPA v14,
> the manager's ID `0x12`/`0xa14` buffer matches PvE state, not player-login
> success. See [ios-v14-protocol-map.md](ios-v14-protocol-map.md).

## Artifact and method

Static Capstone disassembly of `TTYXServer/Server/bin/hp_servermanager.exe`, PE32, image base `0x400000`, SHA-256 `4a067fe3ce2bd005e180167a29ea6aeccbca5b337f8d3c290bc69072532c0b5f`. The ID-to-class binding comes from the client registration trace: ID `0x12` registers `GMM2C_PLAYER_LOGIN` in both Android builds ([registration-mapping.md](registration-mapping.md)). This manager-side trace independently finds an ID-`0x12` message construction.

## Constructor and copied region

At manager VA `0x443b22`, the function writes `0x12` as a 16-bit word at `[ebp-0x12b8]`. It then copies exactly `0x284` dwords (`0xa10`, 2576 bytes) from `[object+0x11c]` to `[ebp-0x12b4]`, immediately after that word:

```text
0x443b22  mov eax, 0x12
0x443b27  mov word ptr [ebp-0x12b8], ax
0x443b2e  mov esi, [ebp-0x2478]
0x443b34  add esi, 0x11c
0x443b3a  mov ecx, 0x284
0x443b3f  lea edi, [ebp-0x12b4]
0x443b45  rep movsd
```

This establishes a local layout with the ID word at offset 0, two intervening bytes at offsets 2-3 that this sequence does not write, then `0xa10` opaque bytes copied from the object's `+0x11c` region at offset 4. It does not identify subfields inside that copied region. The intervening bytes may be initialized elsewhere in the function or remain unknown; this local slice alone does not settle that.

The code next pushes `0xa14` and the buffer address before calling helper `0x45be20`, preparing a small two-word structure, and dispatches through function pointer `0x4dc2e8` after obtaining an object from `0x417d20`. The passed size is `0xa14` (2580 bytes), exactly the local span from offset 0 through offset `0xa13`: 2-byte ID, two intervening bytes, and 2576 copied bytes. Whether the intervening bytes are part of a header or are otherwise initialized is unresolved.

## Conclusion and limits

There is strong static evidence that this manager routine constructs an ID-`0x12` packet containing a 2576-byte raw copy from object offset `+0x11c` at local-buffer offset 4, and passes `0xa14` to the subsequent send path. The known client registration makes the message class `GMM2C_PLAYER_LOGIN`. The two bytes between ID and copied data remain unresolved, and the copied region is opaque here; there is no justified scalar-field parser/encoder from this constructor alone. This is static evidence; no runtime capture was used.

## Reproduction

From the repository root, run `py client-tools/gateway-next/trace-manager-id18.py`. The script reports the artifact hash and disassembles the constructor sequence plus helper `0x45be20` using bundled Capstone.

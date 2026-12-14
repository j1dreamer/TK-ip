# IPA proxy response parser: next evidence

## Observed static call path

Target: `client-tools/output/client-103.232.122.74-unsigned.ipa`, packaged executable `Payload/LOLTruyenKy.app/LOLTruyenKy`.

- IPA SHA-256: `476166d490af2c62e20acb81e10a4750ba7cf0f9afe22857798521c668d53900`.
- Executable SHA-256: `23ab985ac3a703050aa06e6dc00b5f2d3f00bc539eba1bd4e907981fa3e450fa`.
- The account-auth URL is constructed by `submit_auth_request` at `0x1000c58ac`, using format literal `%@?action=%@&user=%@&pass=%@` at `0x100538b20`. Its completion block is installed at `0x1000c596c` and points to callback `0x1000c5e2c`.
- In that callback, the Objective-C selector stub at `0x100403aa8` resolves to `JSONObjectWithData:options:error:`. The callback then uses the `objectForKeyedSubscript:` stub at `0x1004045c8` with CFString key `status` (`0x100538ba0`), and converts the returned object through `integerValue` at stub `0x100404388`.
- The integer zero branch continues and writes the captured submitted username/password to `tt_username` / `tt_password`. The nonzero branch accesses key `msg` (`0x100538bc0`) for the displayed error. Thus the response contract directly evidenced in this parser is a JSON object with a `status` value usable by `integerValue`; `msg` is consumed on the nonzero branch.
- The later callback at `0x1000c6144` forms a map with `userId` and `sid` from those captured username/password values. This is a distinct game-login handoff, not parsing of the old `login_query.php` semicolon body.

## What the binary does not establish

- It does not establish a literal successful response body, whether `status` is encoded as a JSON number or numeric string, any nonzero status meanings, or whether fields beyond `status` and failure-branch `msg` are required.
- Static code evidence does not show a server exchange or runtime response. No request was sent to any server for this investigation.
- No parser for `error=0;...` was found/established. This cannot be bridged to the archived legacy handler response merely because both paths are called login proxy.

## Evidence sources and reproduction boundary

These addresses, selector names, and branch behavior are recorded in `client-tools/GIAO_THUC_KHAO_SAT.md` (IPA v14 static analysis) and summarized in `client-tools/identity/PROXY_RESPONSE_EVIDENCE.md`. They are virtual addresses in the arm64 Mach-O. The IPA was independently identified by REA inventory as the same SHA-256 and the executable entry as the same SHA-256 above. This note adds an explicit call/selector-to-field mapping; it does not claim a fresh runtime trace. The local Windows environment had no available Python runtime or native Mach-O disassembler during this pass, so no new Capstone instruction listing is represented here.

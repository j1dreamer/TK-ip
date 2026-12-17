# Legacy loginproxy response parser in current IPA executable

## Target and method

- Executable: `client-tools/vietnam-ios-executable`
- SHA-256: `10af693413aac7792e6498ad2673a742bfd0c77135ba8887dce6ef1685638550`
- Architecture: arm64 Mach-O, image base `0x100000000`
- Disassembly: Python 3.15.2 with bundled Capstone 5.0.7 from `analysis-deps`

The executable hash differs from the `23ab985a...` hash covered by the older
proxy note. Conclusions below come from the current executable's instructions.

## Two response paths

The username/password auth endpoint and the game login handoff are distinct.

The auth callback at `0x1000c5e2c` calls the selector at `0x100403aa8`, whose
selector reference resolves to `JSONObjectWithData:options:error:`. It gets
`status` (`0x100538ba0`) with `objectForKeyedSubscript:` (`0x1004045c8`), calls
`integerValue` (`0x100404388`), and takes its success branch only when the
result is zero (`0x1000c5ff8`). If status is absent, it sets `-1` at
`0x1000c5f84`; on an error branch it reads `msg` (`0x100538bc0`). The success
branch passes the captured username/password onward as `userId` and `sid` from
callback `0x1000c6144`. This is a JSON response contract for `auth.php`.

Separately, handler `0x1001297b8` reads `userId`, `sessionId`, and `sid` from an
input map. The selector strings are at `0x100410c79`, `0x10041555b`, and
`0x100410c80`. It stores those inputs in its context at offsets `+0x28`,
`+0x40`, and `+0x58` (`0x1001297e8`–`0x1001298b4`). It then scans the `sid`
value for `error=`. The marker is assembled in instructions at
`0x100129918`–`0x100129924` and searched at `0x100129928`–`0x100129960`; this
is why a direct byte-string search for `error=0` misses the parser.

## Plain-text body shape

For the `sid` value, the code locates the semicolon following the status at
`0x100129988`–`0x1001299a4`, checks that the first status byte is ASCII `0`
(`0x100129a14`–`0x100129a1c`), then splits the body on `;` at
`0x100129a20`–`0x100129a48`. It requires at least four fields before entering
the success path (`0x100129ab0`–`0x100129ac0`). It copies split elements 1 and
2 into a two-string vector (`0x100129a6c`–`0x100129a88`) and puts that vector
into the callback context (`0x100129a8c`–`0x100129aa0`). Elements from index 3
onward are processed as extra information: nonempty entries are parsed into
key/value strings by `0x1000d0a58` and retained in a map
(`0x100129b48`–`0x100129bd0`). The log format at `0x100415565` calls these
`extra_info` key/value entries.

The archived PHP handler emits `error=0;<account>;<generated password>;<ex_info>`
after a successful provider validation and local password update; see
`PROXY_RESPONSE_EVIDENCE.md`. That source evidence identifies split fields 1
and 2 as account and generated password. The binary independently proves those
two fields are copied into the gateway callback context and extra fields are
split into a map. This establishes a parser consumer for the legacy text
response, distinct from the auth callback's JSON parser.

## Implementation boundary

`linux-server/identity/legacy_proxy_response.py` is a syntax-only decoder for
this legacy body. It neither validates provider sessions nor changes account
passwords or grants login. It uses exact status `0` and rejects malformed
success bodies; no server success path was connected to it. No traffic was
sent and no runtime response was captured. The static binary checks only the
first status byte for `0`; the Python helper is deliberately stricter and
requires the literal status field to equal `0`.

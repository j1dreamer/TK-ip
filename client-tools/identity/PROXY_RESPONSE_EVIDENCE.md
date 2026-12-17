# IPA login and legacy login proxy response evidence

> **Scope correction:** This note's negative conclusion was based on executable
> SHA-256 `23ab985ac3a703050aa06e6dc00b5f2d3f00bc539eba1bd4e907981fa3e450fa`.
> It does not apply to `client-tools/vietnam-ios-executable` (SHA-256
> `10af693413aac7792e6498ad2673a742bfd0c77135ba8887dce6ef1685638550`). Fresh
> Capstone analysis of that executable found a legacy `error=...;...` parser in
> the game-login callback. See
> [`PROXY_PARSER_CURRENT_IPA.md`](PROXY_PARSER_CURRENT_IPA.md) for addresses and
> the precise parser boundary. The JSON `auth.php` callback remains a separate
> path.

## Finding

The IPA v14 binary's recovered account-auth callback parses a JSON response
with `JSONObjectWithData:options:error:`, reads `status`, converts it with
`integerValue`, and reads `msg` on the nonzero-status branch. A zero status
continues and stores the submitted username/password for the later game-login
request. This is evidence for the IPA's `/loginproxy/auth.php` response shape,
not for the separate legacy `login_query.php` handler.

No parser for the legacy text response `error=0;...` is established in the IPA.
The exact string `error=0` is absent from the packaged executable's bytes. Its
`error=` matches occur inside diagnostic format strings such as
`[CHTTPDownloadFile::Receive]recv error=%d` and audio/file error messages; they
do not establish parsing of the proxy response. The binary contains request
construction evidence for `ucloginproxy`, `sid`, `userId`, `centerType`, and
`version`, but that alone does not establish how a server-side consumer parses
the legacy script's response.

## Legacy PHP contract (separate evidence)

The archived `recovery-test/wwwroot/loginproxy/login_query.php` logs the GET
parameters, includes a provider-specific handler selected from `centerType`,
and defines `update_password_to_db`. That helper lowercases the account,
generates a random password, writes its MD5 to `t_mall_account`, and on a
successful write emits the plain-text form
`error=0;<account>;<generated password>;<ex_info>`. Provider-specific handlers
validate `sid`/`userId` first and emit `error=2;` on validation failure;
missing arguments and database errors use other plain-text error responses.
For example, archived `login_query_a4399.php` performs a signed external
provider request before calling the helper with `<userId>@@4399`.

This PHP behavior does not imply that the IPA auth callback accepts that text
format. The two paths are distinct: IPA auth uses JSON `status`/`msg`, while
the legacy provider proxy returns a semicolon-delimited text body for a later
login handoff. The shipped binary evidence reviewed here does not identify a
consumer that parses the latter body or prove that a `LegacyMySQLLoginStore`
can substitute for provider validation and account-password mutation.

## Static-analysis boundary

- Target: `client-tools/output/client-103.232.122.74-unsigned.ipa`
- Packaged executable: `Payload/LOLTruyenKy.app/LOLTruyenKy`
- Hashes originally recorded in this report: IPA `476166d490af2c62e20acb81e10a4750ba7cf0f9afe22857798521c668d53900`, executable `23ab985ac3a703050aa06e6dc00b5f2d3f00bc539eba1bd4e907981fa3e450fa`. These **do not match** the current files; the prior hash provenance needs investigation.
- Current `LOLTruyenKy_iOS_v14_FullScreen.ipa` SHA-256: `507fc1c5ee75259d97b105daaafa7d4b4247397a924a39bb35bc7310885910074`. The executable extracted directly from that IPA and `client-tools/vietnam-ios-executable` both hash to `10af693413aac7792e6498ad2673a742bfd0c77135ba8887dce6ef1685638550`. Static findings below must be revalidated against this exact executable before relying on them.
- The executable's existing static-analysis notes in
  `client-tools/GIAO_THUC_KHAO_SAT.md` identify the auth callback around
  `0x1000c5e2c` and the JSON selectors. These are static observations; no
  runtime traffic or response parsing was captured.
- A direct byte search of the packaged executable found no `error=0` byte
  sequence. The `error=` occurrences found were diagnostic `%d` format
  strings. A missing literal is bounded evidence only and cannot rule out
  dynamic string construction or parsing in another component.

## Implementation consequence

Do not wire `LegacyMySQLLoginStore` into a success path for
`login_query.php`: its current `verify` operation checks a local password
hypothesis, while the archived provider handlers validate an external session
and then create/update a local game-account password. The store's `register`
operation is unavailable. No authenticated experimental proxy was added
because these contracts do not match.

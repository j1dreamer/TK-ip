# Identity recovery evidence

## Decision

Do not enable Linux iOS authentication or registration yet. The available
artifacts establish part of the request and database lookup, but do not
establish the password transformation, complete account-creation behavior,
or the status codes the IPA expects. Returning success on those assumptions
could accept the wrong credential or create accounts that cannot log in.

No request was sent to the original or any other external server, and no
credentials were used.

## Evidence collected

- `ios-port/ios-client/Support/GameLoginClient.swift` implements the separate
  game-account bootstrap request (`sid`, `userId`, `centerType`). It does not
  implement the IPA's username/password identity endpoint.
- `client-tools/GIAO_THUC_KHAO_SAT.md` records static IPA findings: the
  `submit_auth_request` URL and query shape are
  `auth.php?action=...&user=...&pass=...`; callback code reads JSON keys
  `status` and `msg`, and treats status 0 as the success branch. It also
  records that the callback retains the submitted username/password as
  `userId`/`sid`. This is static analysis, not a captured runtime exchange.
- `linux-server/ios_auth_request.py` parses the observed three fields and
  accepts `login` and `register`; that only validates syntax. It does not
  authenticate or create an account.
- `client-tools/login-procedures-evidence.json` records candidate procedure
  bodies extracted from `recovery-test/mysql/data/mysql/proc.MYD`. The
  evidence itself warns that it is signature-based and needs validation using
  `SHOW CREATE PROCEDURE`.
- Candidate `P_LOGINSERVER_CHECKACCOUNT2` selects from `T_ACCOUNT` by exact
  account and password value, and uses the device identifier in its lock-time
  calculation. `linux-server/ios_auth_lookup.py` currently hashes the raw
  request password as UTF-8 MD5 and passes a NULL device ID. That MD5 rule is
  explicitly a hypothesis, not an observed IPA behavior. With NULL device ID,
  the extracted procedure body falls back to the account lock time, so it does
  not establish device-lock enforcement for this request.
- Candidate `P_CREATE_ACCOUNT` in
  `client-tools/mysql-procedures-candidates.json` inserts into
  `t_mall_account` only if no account exists. It substitutes a fixed default
  hash when the password argument is NULL or empty and does not report whether
  an account was created. Its extracted body alone does not establish that the
  IPA registration action invokes it, that its password argument is the same
  MD5 value used by login, or the original handler's duplicate-name and error
  semantics.
- `linux-server/ios_auth_response.py` can encode the observed JSON shape, but
  it deliberately does not decide authentication status. There is no
  `auth.php` implementation in the Linux server tree.

## What is missing to implement safely

1. Inspect/validate the relevant routine definitions against `SHOW CREATE
   PROCEDURE` on the isolated recovered database, including the account
   creation routine, argument types, and all side effects. Existing candidate
   extraction is not a substitute for that validation.
2. Recover the IPA's password handling (whether it sends plaintext, a digest,
   or transforms it server-side) and prove the stored-password format using
   source or a controlled local fixture. The legacy login procedure compares
   a supplied value; it does not hash the password itself.
3. Recover registration semantics: account constraints, duplicate behavior,
   required initialization, and whether successful registration logs in or
   returns another result. The candidate `P_CREATE_ACCOUNT` has a dangerous
   default-password branch and cannot safely be called with missing/empty
   password data.
4. Establish the complete IPA response contract, including success/failure
   status values and fields, from a controlled local test or code analysis.
5. Test registration and login end-to-end against a disposable, isolated copy
   of the database with synthetic credentials. Ensure neither request URLs nor
   application, proxy, or database logs capture passwords or password hashes.

Until these gates are satisfied, keep the current modules as parsing,
lookup, and response-shape helpers only; do not wire them into a success path.

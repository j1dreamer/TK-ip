# Web GM

This is a small, private GM console served at `https://loltk.teck.io.vn/gm`.
It is separate from the archived PHP GM pages, which use obsolete PHP APIs and
unsafe SQL construction.

## Features

- Sign in with the GM login created by the installer.
- Browse every registered account from `hp_account_head.t_mall_account` with
  pagination, including accounts that do not have a character yet.
- Search by player ID, account, or character name.
- View the selected profile and update level, experience, gold, food, friend
  points, shop points, VIP, stamina, lock time, and chat restriction time.
- Write an audit record for each successful update to the systemd journal.
- Create limited-use codes with optional expiry and either a custom code or a
  generated code. The code is stored as a SHA-256 digest and the full code is
  shown once.
- Search the translated item catalog by Vietnamese name or item ID and add up
  to 12 item, diamond, player-experience, or skill-point rewards to one code.
- Edit the three configured Nashi Baron daily schedules in Vietnam time and
  update the existing rank and kill reward rows with catalog-verified items.
  Saving creates a timestamped backup; applying the edit restarts the Wine game
  core and disconnects players currently online.
- Browse the three chest categories (friendship, gold, and diamond) and the
  configured lucky-wheel categories through visible pool cards. Edit item IDs,
  quantities, rates, and wheel display icons/descriptions. Saves preserve each
  pool's total rate and create timestamped backups.
- New gift bundles send VIP diamonds as mail attachment type 51 and regular
  diamonds as type 4. Existing diamond bundles retain their old behavior.

The web app binds only to `127.0.0.1:8091`; Caddy serves it over HTTPS under
`/gm`. It has no public MySQL port. The app uses a dedicated database account
with limited column and table grants. Passwords are
stored as PBKDF2-SHA256 hashes, sessions use HttpOnly/Secure/SameSite cookies,
and writes require a CSRF token plus the configured same-origin header.

## Install on the VPS

Download and extract the current repo branch on the VPS, then run the installer
as root. This command uses a fresh temporary directory so it does not mix with
an older checkout:

```sh
set -e
WORK="$(mktemp -d /root/tk-gm-deploy.XXXXXX)"
curl -fL "https://github.com/j1dreamer/TK-ip/archive/refs/heads/linux-client-work-20261214.tar.gz" \
  -o "$WORK/repo.tar.gz"
tar -xzf "$WORK/repo.tar.gz" --strip-components=1 -C "$WORK"
bash "$WORK/linux-server/deploy/install-gm-web.sh"
```

The installer checks the live MySQL socket and player schema, asks for a new
GM username and password without echoing the password, creates a restricted
database user, installs the systemd service, inserts a Caddy route, validates
the Caddy configuration, and checks the HTTPS path.

After it prints `GM_WEB_DEPLOYED`, open `https://loltk.teck.io.vn/gm` and sign
in with the credentials entered during installation. Service and audit logs:

```sh
journalctl -u tk-gm-web.service -f -o cat
```

Player edits update the listed scalar fields directly in the game database.
Try changes on an offline test character first; a running game process may
hold player state in memory. Item rewards are attached to in-game mail through
`P_CREATE_MAIL_WEB2`; diamonds increment `MALLPOINT`, player experience
increments `EXP`, and skill points increment `SKILLPOINT` up to its verified
`SMALLINT` maximum of 32,767. Each successful code redemption creates one
receipt mail, including for stat-only codes, so the client can direct players to
their mailbox. Item rewards are attached; diamonds, EXP, and skill points are
credited directly and the mail body describes the actual rewards with a
numeric receipt reference. It never includes the redeemable code, and neither
the code nor player ID is written to the redemption access log. The claim stores the verified `MailID`;
the app checks recipient, sender, title, and all 12 attachment pairs in both
`hp_game_head.T_MAIL_WEB` and `hp_game_head.T_MAIL` before marking a new claim
delivered. A persisted mail ID prevents resending even if the player has since
claimed or removed the message. If an older delivered claim has no mail ID, the
app checks both views for an older marker or a unique exact receipt. If it
cannot verify the old mail, it fails closed instead of risking a duplicate;
review it manually and issue a new code if needed. If multiple recent candidate
mails match, redemption also fails closed. Stat reward totals are capped at
their database limits.
Claim rows prevent ordinary replay and store `mail_id` and a `stats_applied`
marker (`0` pending, `2` applying, `1` applied). The claim ledger is InnoDB;
game mail and `t_player` are MyISAM. A retry stops if a claim remains at `2`;
an operator must compare the player's current stat with the intended reward
before resolving it. This avoids an automatic duplicate, but a process stop
during the MyISAM update still requires manual reconciliation because these
tables cannot commit atomically together.

The player profile also lists all 61 playable hero IDs from the client catalog.
“Gửi tướng còn thiếu” compares those IDs with `t_player_pet.SLOT` and sends only
the missing heroes through the existing game mail procedure, in groups of at
most 12. A GM-owned InnoDB ledger records each pending mail so retries do not
send duplicates. The player claims each mail in game; claimed heroes then show
as owned in the GM roster. New heroes absent from the client catalog are not
created by this control.
Hero evolution edits are blocked unless the player is confirmed offline. The
change is written to `t_player_pet`; it is visible when the game next reads that
row. To make every connected player pick up fresh game state immediately, a GM
can select **Khởi động lại game core sau khi nâng để nạp ngay** before upgrading.
That option asks the installed root-owned helper to restart the game core, so it
disconnects every player. It is off by default, requires a second browser
confirmation, and is limited to one request per GM every five minutes. A failed
restart does not roll back the database update; the page reports that separately.

### Deploy the GM hero refresh update

Run this on the VPS as root after the `update-webgm-hero-refresh-20261222`
branch is available. It backs up the current GM app, refreshes the readable
`mob.xml` snapshot, restarts only `tk-gm-web.service`, and checks the local web
assets. It does not restart the game core.

```sh
set -e
WORK="$(mktemp -d /root/tk-gm-refresh.XXXXXX)"
curl -fL "https://github.com/j1dreamer/TK-ip/archive/refs/heads/update-webgm-hero-refresh-20261222.tar.gz" \
  -o "$WORK/repo.tar.gz"
tar -xzf "$WORK/repo.tar.gz" --strip-components=1 -C "$WORK"
sudo bash "$WORK/linux-server/deploy/update-gm-hero-refresh.sh"
```

The redemption endpoint is
`/loginproxy/gift.php?user=<PLAYER_ID>&code=<CODE>`. The supplied game resources
include gift-code success/error strings and this endpoint preserves the legacy
`error=0` success response; verify with the installed IPA that the request reaches
the service and displays its result.

A `gift_redeem outcome=success` log means the endpoint created and verified the
mail record (or direct stat update) in the database. The client does not receive
a live push from this endpoint, so its mailbox can remain stale until the game's
mail refresh or a new login. Refresh the mailbox or re-enter the game; do not
redeem a code again after a success log, since the claim ledger prevents duplicate
claims.

### Gift reward schema migration

`deploy/update-gm-web.sh` creates the gift tables if needed, checks their
columns, and adds the reward bundle, retry marker, and nullable `mail_id` only
when missing. It also grants the GM account read access to the mail ID,
recipient, sender, time/title/content, and attachment fields on both uppercase
mail views. The separate `migrations/001_reward_bundles.sql` and
`migrations/002_mail_id.sql` are for manual installs only; do not run them after
the updater has completed. The regular GM service account already has
table-level access to the gift-code tables; no extra MySQL grant is needed.

Claiming the type 51 attachment was observed to increase VIP on the target
server. Type 4 is present in the legacy recharge refund procedure, but should
be tested on the target server. Both require the recipient to claim the mail.

### Baron schedules and rewards

The gift-code form can look up each hero's equipment by promotion stage from
an installer-provided read-only snapshot of `servermanager/config/mob.xml`. Run
the GM updater after changing that game file to refresh the snapshot. It adds a selected stage's complete
items to the gift bundle, subject to the existing 12-item limit. It does not
inspect the player's equipped items or automatically promote a hero. Confirm
high item IDs in game before distributing them widely.

The `Sự kiện` tab edits the existing Baron IDs 1–3 and stone boss ID 6
schedules; reward editing is limited to Baron templates 0–1 in
`/opt/loltk/Server/servermanager/config/worldboss.xml`. It also displays stone
boss templates 6–7 as read-only. All three Baron difficulties share templates
0–1: template 0 is used while Baron is alive, and template 1 is used after
Baron is defeated. Stone boss uses templates 6–7 for the same alive/dead
branches. Each
configured Baron rank band receives its displayed gold and primary item, plus
the preserved bonus rewards (wheel turns and, on the kill template, Baron
chests). The UI shows these bonus rewards but only edits gold and the primary
item ID/quantity. Stone rows show all configured gold, items and wheel turns as
read-only. Schedule inputs are Vietnam local time (UTC+7); the helper
converts them to the XML's UTC `hHH;nMM` daily format, independent of the VPS
timezone. The converted UTC window must stay within one UTC day; its
Vietnam-time display may cross midnight (for example, 16:00–00:00 is
09:00–17:00 UTC). Gold and item ID/quantity are the only reward attributes
changed; other XML attributes and comments are retained. Item IDs must exist in
the Vietnamese client catalog. Each save creates a `worldboss.xml.bak-gm-*`
copy and preserves the original file owner and mode. The editor writes the
schedule and reward templates only. It does not close a live boss at the end of
the configured window. If the boss stays open after closing time when no player
entered, fixing that runtime behavior requires the game-core event module; this
repo does not contain that module.

The helper accepts only JSON over standard input, hard-codes the event, chest,
and wheel config files, the item and hero catalogs, allowed IDs, and systemd
unit, and has no path or shell command input. A root-owned systemd socket
accepts requests only from `www-data`; the helper service keeps system
protections enabled and can write only the servermanager config directory. The
GM web service keeps
`NoNewPrivileges` enabled. Checking “restart after saving” or
pressing “apply (restart)” runs `systemctl restart ttyx-wine-core.service`; this
disconnects online clients. If you save without restart, the new values are
stored but the current game core continues using its in-memory settings until
restarted. The updater checks the HTTPS domain and HTTP IP `/gm` routes after
installation; the GM app itself remains bound to localhost and Caddy is the
only public web entry point.

### Chest and lucky-wheel rewards

The `Rương & vòng quay` tab reads the chest draw groups 10–32 from
`servermanager/config/drop.xml` and follows the configured `dg`, `dg1`–`dg4`,
and `dgjp1`–`dgjp4` references in `turntable.xml` into `turntableitem.xml`. It
also includes nested wheel reward groups reachable from those pools. The page
shows the three chest categories and configured wheel types as visible filters,
then lists each pool with its row count and rate total. For each reward row, it
can change the configured value and quantity or hero level; item and hero IDs
must exist in the installed catalogs. Pool row counts and total rates stay
fixed, and reward types cannot be changed. Wheel display groups allow editing
the icon and label shown to players. The wheel panel separates ticket x1/x10
from diamond x1/x10, shows the ticket pool (`dg1`), paid-draw pools (`dg2`–`dg4`)
and their configured draw-count thresholds, and lists jackpot pools when jackpot
is enabled. Ticket draws use one ticket per pull; diamond x10 is ten times the
configured per-pull cost. The event-wheel start/end schedule updates both `time`
and `showtime`, so an expired event wheel can be opened from the GM page.

Each opening uses the one drop group selected by its configured draw mode and
condition, such as a normal draw or a first-draw/ten-draw guarantee. Groups are
separate pools: their rates are local to each group, and the game does not merge
or roll all groups together for one opening.

Every save creates a timestamped backup beside the edited XML and preserves its
owner and mode. The game core reads these settings at startup; choose the restart
option to apply immediately, which disconnects online players, or save and use
the separate apply button later.

## Gameplay currency drops

`linux-server/deploy/update-gameplay-currency-drops.py` sets gameplay gold to
2.5x and diamonds to 250x their original quantities in the active `drop.xml`,
`turntableitem.xml`, and `worldboss.xml` reward tables. For example, a 6,000
gold drop becomes 15,000, and Ice King hard expedition chests drop 250/500/750
diamonds. It leaves existing drop rates unchanged. The three Ice King
expedition chest groups (`1000`–`1002`) keep a total rate of 10,000 and hero
summon rates unchanged. The script first prints a dry-run summary; pass
`--apply` to save the three files with timestamped backups. Restart
`ttyx-wine-core.service` after applying the changes so the game core reloads
the reward tables.

## Update an installed portal

After extracting the current archive on the VPS, run:

```sh
cd /root/tk-work-latest/linux-server
sh deploy/update-gm-web.sh
```

This updates the app, creates the code tables and grants, and adds the game
redemption routes without changing the GM login.


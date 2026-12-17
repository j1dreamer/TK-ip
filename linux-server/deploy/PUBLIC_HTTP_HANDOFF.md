# Public HTTP handoff for the current IPA

Use this for the operator-requested temporary setup. Static IPA analysis
indicates that the handoff downloader accepts `http://` but not `https://`.
The IPA derives `/loginproxy/auth.php` from the selected server's `ucloginproxy`
URL, so when that URL uses the public IP, both account auth and game handoff
must route to the same IdentityService and live game database. Their query
parameters may contain the password, so public HTTP can expose credentials on
the network. The isolated `tk-mysql55-case-check` clone is only for checks.

This setup routes the public IP's handoff requests to IdentityService on
`127.0.0.1:8444` for both `/loginproxy/auth.php` and the handoff, and serves an
updated single-server XML. The helper
`switch-identity-handoff-to-game-db.sh` configures registration and handoff to
use the host MariaDB read by the Wine game manager. This does **not** add a game
gateway; port `8902` still needs a compatible server.

## Update source on the VPS

```sh
install -d -m 700 /root/tk-work-public-http-20261215
curl -fL https://github.com/j1dreamer/TK-ip/archive/refs/heads/linux-client-work-20261214.tar.gz -o /root/tk-work-public-http.tar.gz
tar -xzf /root/tk-work-public-http.tar.gz --strip-components=1 -C /root/tk-work-public-http-20261215
cp -a /root/tk-work-public-http-20261215/linux-server/. /opt/loltk/linux-server/
install -d -m 755 /opt/loltk/public
```

## Generate and serve the server list

```sh
cd /opt/loltk/linux-server
output="/root/server_apk-public-http-$(date +%Y%m%d%H%M%S).xml"
python3 generate_server_list.py \
  --host 103.232.122.74 \
  --web-origin http://103.232.122.74:8089 \
  --gateway-port 8902 \
  --patch-url http://103.232.122.74:8089/patch/patch.xml \
  --handoff-url http://103.232.122.74/loginproxy/login_query.php \
  --allow-public-http-handoff \
  --name demecia --area Vietnam \
  --output "$output"
install -m 644 "$output" /opt/loltk/public/server_apk.xml
sh deploy/enable-public-http-handoff-caddy.sh
```

The helper backs up `/etc/caddy/loltk.caddy`, adds the static server-list route
and HTTP handoff proxy, validates Caddy, then reloads it. The route does not log
query strings. `enable-identity-handoff-caddy.sh` routes the HTTPS auth phase
to the same IdentityService.

After a native gateway is listening on `8902`, the IPA can be retested. Until
then, handoff may succeed but the game connection will still fail.

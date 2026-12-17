# Private handoff tunnel for IPA

The IPA handoff parser accepts `http://`, while its account screen already uses
HTTPS. The handoff query may contain the account password in `sid`; do not put
this URL on public HTTP. This split-tunnel WireGuard setup gives the IPA a
private `10.77.0.1` endpoint without routing other phone traffic through the
VPS.

## VPS setup

Run as root on Ubuntu. The commands stop rather than overwrite an existing `wg0.conf`.
It creates a server key and an iPhone peer config under root-only permissions;
it does not print private keys.

```sh
set -eu
apt-get update
apt-get install -y wireguard-tools qrencode
umask 077
install -d -m 700 /etc/wireguard /root/tk-wireguard
test ! -e /etc/wireguard/wg0.conf
test ! -e /root/tk-wireguard/iphone.conf
wg genkey > /etc/wireguard/wg0.key
wg pubkey < /etc/wireguard/wg0.key > /etc/wireguard/wg0.pub
wg genkey > /root/tk-wireguard/iphone.key
wg pubkey < /root/tk-wireguard/iphone.key > /root/tk-wireguard/iphone.pub
SERVER_KEY=$(cat /etc/wireguard/wg0.key)
SERVER_PUB=$(cat /etc/wireguard/wg0.pub)
PHONE_KEY=$(cat /root/tk-wireguard/iphone.key)
PHONE_PUB=$(cat /root/tk-wireguard/iphone.pub)
cat > /etc/wireguard/wg0.conf <<EOF
[Interface]
Address = 10.77.0.1/24
ListenPort = 51820
PrivateKey = $SERVER_KEY

[Peer]
PublicKey = $PHONE_PUB
AllowedIPs = 10.77.0.2/32
EOF
cat > /root/tk-wireguard/iphone.conf <<EOF
[Interface]
PrivateKey = $PHONE_KEY
Address = 10.77.0.2/32

[Peer]
PublicKey = $SERVER_PUB
Endpoint = 103.232.122.74:51820
AllowedIPs = 10.77.0.1/32
PersistentKeepalive = 25
EOF
chmod 600 /etc/wireguard/wg0.conf /etc/wireguard/wg0.key /root/tk-wireguard/*
unset SERVER_KEY SERVER_PUB PHONE_KEY PHONE_PUB
systemctl enable --now wg-quick@wg0
wg show wg0
qrencode -t ansiutf8 < /root/tk-wireguard/iphone.conf
```

Allow **UDP 51820** in the VPS provider's network firewall if it has one. Do not
open TCP 8080 publicly. The Caddy listener below binds only to `10.77.0.1`.

Install the WireGuard app on iPhone and scan the QR shown in the VPS terminal.
The QR contains the peer private key, so scan it directly and do not paste or
photograph it into chat. Confirm `wg show wg0` reports a recent handshake when
the iPhone tunnel is active.

## Private HTTP route

After `wg0` is up, generate the XML below, then run
`sh deploy/enable-wireguard-handoff-caddy.sh`. The helper backs up and updates
`/etc/caddy/loltk.caddy`, serves the generated XML at public `/server_apk.xml`,
and adds a handoff listener bound only to `10.77.0.1:8080`. It proxies the IPA
auth/handoff paths to IdentityService at `127.0.0.1:8444` without logging query
strings. It refuses to run unless the tunnel address and XML file are present.

Generate a server list with both the game endpoint and handoff on the private
WireGuard IP. Patch files remain on the public patch service:

```sh
install -d -m 755 /opt/loltk/public
cd /opt/loltk/linux-server
python3 generate_server_list.py \
  --host 10.77.0.1 \
  --web-origin http://103.232.122.74:8089 \
  --gateway-port 8902 \
  --patch-url http://103.232.122.74:8089/patch/patch.xml \
  --handoff-url http://10.77.0.1:8080/loginproxy/login_query.php \
  --name demecia --area Vietnam \
  --output /opt/loltk/public/server_apk.xml
```

The phone must have WireGuard enabled before opening the game. The XML now
points both handoff and game TCP at the private WireGuard IP; the public VPS IP
serves only the server list and patch files. This fixes the transport route,
but a native Linux game gateway is still required on port 8902.

# Retarget the current Vietnamese APK on the VPS

The current workspace APK (`lol truyền kỳ update_btd.apk`, SHA-256
`FEE1A45BE4EE44A855F160371919258BA2AB7FADE269E4DEB5B9ABBE52D6B6A1`) uses
`assets/thinclient.xml` to fetch its game server list. The retarget tool changes
that URL to `http://103.232.122.74/game_api/server_list`; it does not change
other bundled SDK endpoints.

## Copy the APK to the VPS

From Windows PowerShell:

```powershell
scp "D:\Dev\TK\lol truyền kỳ update_btd.apk" root@103.232.122.74:/root/tk-apk-source.apk
```

On the VPS, download the current branch archive and run the builder:

```bash
set -e
WORK="$(mktemp -d /root/tk-client-build.XXXXXX)"
curl -fL "https://github.com/j1dreamer/TK-ip/archive/refs/heads/linux-client-work-20261214.tar.gz" \
  -o "$WORK/repo.tar.gz"
tar -xzf "$WORK/repo.tar.gz" --strip-components=1 -C "$WORK"
bash "$WORK/client-tools/build-apk-for-vps.sh" /root/tk-apk-source.apk
```

The script checks the server-list response, retargets the APK, aligns it, creates
a private signing key once, signs the output, verifies the signature, and prints
the final SHA-256. The keystore and password stay under `/root/.tk-apk-signing`
for later builds. Back them up privately; a future signed update needs the same
key. Since this is a new signing key, Android may require uninstalling a copy
signed by the original vendor before installing the result.

This only verifies package retargeting and APK signature. A live game login
still depends on the server-list/login-proxy and game gateway accepting this
Android build's protocol.

The source APK advertises build `2.2.0`, while the current iOS/server resources
are at `2.4.52` (with the hero-name resource patch at `2.4.63`). Retargeting
changes the server-list address; it does not upgrade the Android engine or its
game resources. Treat the APK as a connection candidate until it is opened on
Android and its gateway/login flow is confirmed.

The signed output is `/root/tk-apk-retarget/tk-vps-signed.apk`. Copy it back to
Windows with:

```powershell
scp root@103.232.122.74:/root/tk-apk-retarget/tk-vps-signed.apk "D:\Dev\TK\tk-vps-signed.apk"
```

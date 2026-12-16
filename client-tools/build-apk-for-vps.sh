#!/usr/bin/env bash
set -euo pipefail
umask 077

if [[ "$(id -u)" -ne 0 ]]; then
  echo 'Run this build on the VPS as root.' >&2
  exit 1
fi
if [[ $# -lt 1 || $# -gt 2 ]]; then
  echo "Usage: $0 /root/tk-apk-source.apk [output-directory]" >&2
  exit 2
fi

SOURCE=$(realpath "$1")
OUT_DIR=$(realpath -m "${2:-/root/tk-apk-retarget}")
EXPECTED_SHA256=FEE1A45BE4EE44A855F160371919258BA2AB7FADE269E4DEB5B9ABBE52D6B6A1
SERVER_LIST_URL=http://103.232.122.74/server_apk.xml
SIGN_DIR=/root/.tk-apk-signing
KEYSTORE="$SIGN_DIR/tk-client-upload.jks"
PASSWORD_FILE="$SIGN_DIR/keystore.pass"
ALIAS=tk-private-client
UNSIGNED="$OUT_DIR/tk-vps-unsigned.apk"
ALIGNED="$OUT_DIR/tk-vps-aligned.apk"
SIGNED="$OUT_DIR/tk-vps-signed.apk"

[[ -f "$SOURCE" ]] || { echo "APK not found: $SOURCE" >&2; exit 1; }
[[ "$SOURCE" != "$UNSIGNED" && "$SOURCE" != "$ALIGNED" && "$SOURCE" != "$SIGNED" ]] || {
  echo 'Source APK must be separate from generated outputs.' >&2
  exit 1
}
printf '%s  %s\n' "$EXPECTED_SHA256" "$SOURCE" | sha256sum -c -

if ! command -v python3 >/dev/null 2>&1 || ! command -v apksigner >/dev/null 2>&1 || \
   ! command -v zipalign >/dev/null 2>&1 || ! command -v keytool >/dev/null 2>&1 || \
   ! command -v curl >/dev/null 2>&1 || ! command -v unzip >/dev/null 2>&1 || \
   ! command -v openssl >/dev/null 2>&1; then
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install -y \
    python3 android-sdk-build-tools default-jdk-headless curl unzip openssl
fi

SERVER_XML=$(mktemp)
trap 'rm -f "$SERVER_XML"' EXIT
curl -fsS --max-time 10 -H 'Host: 103.232.122.74' \
  http://127.0.0.1/server_apk.xml -o "$SERVER_XML"
grep -Fq '103.232.122.74' "$SERVER_XML" || {
  echo 'Local game server-list endpoint does not advertise this VPS IP.' >&2
  exit 1
}
grep -Fq 'port="8902"' "$SERVER_XML" || {
  echo 'Local game server-list endpoint does not advertise gateway port 8902.' >&2
  exit 1
}
grep -Fq 'name="demecia"' "$SERVER_XML" || {
  echo 'Local server list does not advertise the expected demecia server.' >&2
  exit 1
}

REPO_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
RETARGET_TOOL="$REPO_ROOT/client-tools/retarget.py"
[[ -f "$RETARGET_TOOL" ]] || { echo "Retarget tool missing: $RETARGET_TOOL" >&2; exit 1; }
install -d -m 0700 "$OUT_DIR" "$SIGN_DIR"
rm -f "$UNSIGNED" "$ALIGNED" "$SIGNED"
python3 "$RETARGET_TOOL" "$SOURCE" "$UNSIGNED" "$SERVER_LIST_URL"

unzip -p "$UNSIGNED" assets/thinclient.xml | \
  grep -Fq "game_server_list=$SERVER_LIST_URL" || {
    echo 'Retargeted thinclient.xml does not contain the expected server-list URL.' >&2
    exit 1
  }

if [[ ! -f "$KEYSTORE" ]]; then
  key_password=$(openssl rand -hex 32)
  printf '%s\n' "$key_password" > "$PASSWORD_FILE"
  chmod 0600 "$PASSWORD_FILE"
  keytool -genkeypair -noprompt -keystore "$KEYSTORE" -storetype PKCS12 \
    -storepass "$key_password" -keypass "$key_password" \
    -alias "$ALIAS" -keyalg RSA -keysize 2048 -validity 10000 \
    -dname 'CN=TK Private Client, OU=Game Server, O=Private, L=VN, ST=VN, C=VN'
  unset key_password
  chmod 0600 "$KEYSTORE"
fi
[[ -f "$PASSWORD_FILE" ]] || {
  echo "Signing key exists without its password file: $PASSWORD_FILE" >&2
  exit 1
}

zipalign -f -p 4 "$UNSIGNED" "$ALIGNED"
apksigner sign --ks "$KEYSTORE" --ks-key-alias "$ALIAS" \
  --ks-pass "file:$PASSWORD_FILE" --key-pass "file:$PASSWORD_FILE" \
  --out "$SIGNED" "$ALIGNED"
apksigner verify --verbose --print-certs "$SIGNED"
unzip -p "$SIGNED" assets/thinclient.xml | \
  grep -Fq "game_server_list=$SERVER_LIST_URL" || {
    echo 'Signed APK validation failed.' >&2
    exit 1
  }

sha256sum "$SIGNED"
echo "APK_BUILD_OK=$SIGNED"
echo "SIGNING_KEY=$KEYSTORE"
echo 'This APK uses the private signing key stored on this VPS.'
echo 'Installing it over a copy signed with a different key will require uninstalling that copy first.'

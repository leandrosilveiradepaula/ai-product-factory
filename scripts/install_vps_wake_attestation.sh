#!/usr/bin/env bash
# Run as root on the existing Factory VPS only, after human merge.
set -euo pipefail
umask 077
if [ "$(id -u)" -ne 0 ] || [ "$#" -ne 2 ]; then
    echo "Usage: bash scripts/install_vps_wake_attestation.sh <existing-worker-repository> <exact-reviewed-main-sha>" >&2
    exit 2
fi
repo="$1"
sha="$2"
[[ "$sha" =~ ^[0-9a-f]{40}$ ]]
test "$repo" = /opt/ai-product-factory/worker
git -C "$repo" cat-file -e "$sha^{commit}"
test "$(git -C "$repo" rev-parse refs/remotes/origin/main)" = "$sha"
test "$(systemctl show ai-product-factory-vps-wake.timer -p UnitFileState --value)" = enabled
test "$(systemctl show ai-product-factory-vps-wake.service -p User --value)" = factory-wake
test "$(systemctl show ai-product-factory-vps-wake.service -p WorkingDirectory --value)" = /opt/ai-product-factory
test -d /etc/ai-product-factory
key=/etc/ai-product-factory/vps-wake-attestation.pem
target=/opt/ai-product-factory/scripts/dispatch_factory_vps_wake.py
dropin=/etc/systemd/system/ai-product-factory-vps-wake.service.d/20-attestation.conf
test ! -L "$key" && test ! -L "$target" && test ! -L "$dropin"
if [ ! -e "$key" ]; then
    tmp="$(mktemp /etc/ai-product-factory/.vps-attest.XXXXXX)"
    trap 'rm -f "$tmp"' EXIT
    openssl genpkey -algorithm ED25519 -out "$tmp"
    chmod 0600 "$tmp"
    chown root:root "$tmp"
    # Atomic no-clobber creation; never rotate an already enrolled key.
    ln "$tmp" "$key"
    rm -f "$tmp"
    trap - EXIT
fi
test "$(stat -c '%U:%G:%a' "$key")" = root:root:600
# Check the reviewed launcher before installing; do not pull or modify the
# existing dispatch token, checkout, timer, worker or other services.
tmp="$(mktemp /opt/ai-product-factory/scripts/.vps-wake.XXXXXX)"
trap 'rm -f "$tmp"' EXIT
git -C "$repo" show "$sha:scripts/dispatch_factory_vps_wake.py" > "$tmp"
python3 -c 'import ast,sys;ast.parse(open(sys.argv[1]).read())' "$tmp"
chown root:root "$tmp"
chmod 0644 "$tmp"
mv -T "$tmp" "$target"
trap - EXIT
install -d -o root -g root -m 0755 "$(dirname "$dropin")"
tmp="$(mktemp "$(dirname "$dropin")/.attestation.XXXXXX")"
trap 'rm -f "$tmp"' EXIT
cat > "$tmp" <<'EOF'
[Service]
LoadCredential=vps-wake-attestation.pem:/etc/ai-product-factory/vps-wake-attestation.pem
StateDirectory=ai-product-factory-vps-wake
StateDirectoryMode=0700
TimeoutStartSec=75
EOF
chmod 0644 "$tmp"
chown root:root "$tmp"
mv -T "$tmp" "$dropin"
trap - EXIT
systemctl daemon-reload
systemd-analyze verify ai-product-factory-vps-wake.service ai-product-factory-vps-wake.timer
systemctl show ai-product-factory-vps-wake.timer -p ActiveState -p NextElapseUSecRealtime
printf 'FACTORY_VPS_WAKE_ATTESTATION_PUBLIC_KEY='
openssl pkey -in "$key" -pubout -outform DER | base64 -w0
printf '\n'

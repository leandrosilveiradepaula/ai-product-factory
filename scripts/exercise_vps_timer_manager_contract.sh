#!/usr/bin/env bash
# Actual timer activations in an ephemeral GitHub-hosted VM only.
set -euo pipefail
test "${GITHUB_ACTIONS:-}" = true
test "${RUNNER_ENVIRONMENT:-}" = github-hosted
[[ "${GITHUB_RUN_ID:-}" =~ ^[0-9]{1,20}$ ]]
[[ "${GITHUB_RUN_ATTEMPT:-}" =~ ^[0-9]{1,5}$ ]]
test "$(cat /proc/1/comm)" = systemd
test "$(id -u)" -ne 0
unit="factory-vps-manager-contract-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
root="/run/$unit"
timer="$unit.timer"
service="$unit.service"
user="$(id -un)"
group="$(id -gn)"
[[ "$user" =~ ^[a-zA-Z0-9_-]+$ && "$group" =~ ^[a-zA-Z0-9_-]+$ ]]
test ! -e "$root"
test ! -e "/run/systemd/system/$timer"
test ! -e "/run/systemd/system/$service"
stage="$(mktemp -d)"
cleanup() {
    sudo -n systemctl stop "$timer" "$service" >/dev/null 2>&1 || true
    sudo -n rm -f -- "/run/systemd/system/$timer" "/run/systemd/system/$service"
    sudo -n systemctl daemon-reload >/dev/null
    sudo -n rm -rf -- "$root"
    rm -rf -- "$stage"
}
trap cleanup EXIT
sudo -n install -d -o root -g root -m 0755 "$root"
sudo -n install -d -o "$user" -g "$group" -m 0700 "$root/out"
sudo -n install -o root -g root -m 0644 scripts/dispatch_factory_vps_wake.py "$root/launcher.py"
sudo -n install -o root -g root -m 0644 scripts/probe_vps_timer_manager_contract.py "$root/probe.py"
cat > "$stage/$timer" <<EOF
[Timer]
OnActiveSec=2s
AccuracySec=1us
Persistent=false
Unit=$service
EOF
cat > "$stage/$service" <<EOF
[Service]
Type=oneshot
User=$user
Group=$group
ExecStart=/usr/bin/python3 $root/probe.py $timer $service
Environment=PYTHONDONTWRITEBYTECODE=1
TimeoutStartSec=30
NoNewPrivileges=yes
PrivateTmp=yes
ProtectHome=true
ProtectSystem=strict
ReadWritePaths=$root/out
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
UMask=0077
EOF
sudo -n install -o root -g root -m 0644 "$stage/$timer" "/run/systemd/system/$timer"
sudo -n install -o root -g root -m 0644 "$stage/$service" "/run/systemd/system/$service"
sudo -n systemctl daemon-reload
sudo -n systemd-analyze verify "$timer" "$service"
read_receipt() {
    for i in $(seq 1 100); do
        if [ -s "$root/out/receipt.json" ] &&
           [ "$(systemctl show "$service" -p ActiveState --value)" = inactive ]; then
            cat "$root/out/receipt.json"
            return 0
        fi
        sleep 0.2
    done
    systemctl show "$timer" "$service" -p ActiveState -p SubState -p Result >&2
    return 1
}
for tick in 1 2; do
    rm -f "$root/out/receipt.json"
    sudo -n systemctl start "$timer"
    read_receipt > "$stage/auto-$tick.json"
    sudo -n systemctl stop "$timer"
done
rm -f "$root/out/receipt.json"
sudo -n systemctl start "$service"
read_receipt > "$stage/manual.json"
python3 - "$stage" "$timer" <<'PY'
import json,sys
from pathlib import Path
root=Path(sys.argv[1]);timer=sys.argv[2]
a,b,m=[json.loads((root/n).read_text()) for n in ("auto-1.json","auto-2.json","manual.json")]
for row in (a,b):
    assert row["accepted"] is True,row
    assert row["actual_trigger_unit"]==timer,row
    assert row["clock_source"]=="systemd_manager",row
    assert row["trigger_usec"]>0 and row["trigger_monotonic_usec"]>0,row
assert a["invocation_id"]!=b["invocation_id"],(a,b)
assert a["trigger_usec"]<b["trigger_usec"] and a["trigger_monotonic_usec"]<b["trigger_monotonic_usec"],(a,b)
assert m["accepted"] is False and m["reason"]=="timer_manager_not_running",m
for row in (a,b,m):
    assert row["paid_calls"]==row["writes"]==0 and row["production_certificate"] is False
print(json.dumps({"status":"pass","actual_automatic_activations":2,"manual_activation_rejected":True,
    "stale_environment_ignored":True,"production_certificate":False,"writes":0,"paid_calls":0}))
PY

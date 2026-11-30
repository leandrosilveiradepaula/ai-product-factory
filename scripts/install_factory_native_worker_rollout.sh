#!/usr/bin/env bash
# One explicit administrator enrollment AFTER human merge and successful CI.
# The existing root service independently checks owner merge, CI, ancestry,
# worker idle state, exact pin and rollback before advancing the worker.
set -euo pipefail
umask 077
test "$(id -u)" = 0
test "$#" = 2
repo="$1"
sha="$2"
test "$repo" = /opt/ai-product-factory/worker
[[ "$sha" =~ ^[0-9a-f]{40}$ ]]
test "$(git -C "$repo" rev-parse refs/remotes/origin/main)" = "$sha"
controller=/usr/local/libexec/ai-product-factory-worker-rollout.py
receipt=/etc/ai-product-factory/worker-rollout-applied-migrations.json
state=/var/lib/ai-product-factory-rollout
timer=ai-product-factory-worker-rollout.timer
service=ai-product-factory-worker-rollout.service
test ! -L "$controller"
test "$(stat -c '%U:%G:%a' "$controller")" = root:root:700
test "$(stat -c '%U:%G:%a' "$state")" = root:root:700
test "$(stat -c '%U:%G:%a' /etc/ai-product-factory)" = root:root:700
test ! -e "$state/pending.json"
test "$(systemctl show "$timer" -p UnitFileState --value)" = enabled
test "$(systemctl show "$timer" -p ActiveState --value)" = active
stage="$(mktemp -d "$state/.enroll.XXXXXX")"
trap 'rm -rf -- "$stage"' EXIT
git -C "$repo" show "$sha:scripts/factory_native_worker_rollout.py" > "$stage/controller.py"
git -C "$repo" show "$sha:docs/worker-rollout-applied-migrations-20261130.json" > "$stage/receipt.json"
python3 - "$repo" "$sha" "$stage" <<'PY'
import ast, hashlib, json, pathlib, subprocess, sys
repo,sha,stage=sys.argv[1:]
root=pathlib.Path(stage)
ast.parse((root/"controller.py").read_bytes())
doc=json.loads((root/"receipt.json").read_bytes())
assert set(doc)=={"version","repository","project_ref","applied"}
assert doc["version"]==1
assert doc["repository"]=="leandrosilveiradepaula/ai-product-factory"
assert doc["project_ref"]=="fjplmxfcshhbmzgvyqlm"
assert len(doc["applied"])==3
for row in doc["applied"]:
    assert set(row)=={"path","applied_version","git_blob","source_sha256"}
    path=row["path"]
    assert path.startswith("supabase/migrations/") and path.endswith(".sql") and ".." not in path
    raw=subprocess.check_output(["git","-C",repo,"show",sha+":"+path])
    assert hashlib.sha256(raw).hexdigest()==row["source_sha256"]
    assert hashlib.sha1(("blob "+str(len(raw))+"\0").encode()+raw,usedforsecurity=False).hexdigest()==row["git_blob"]
PY
# Existing enrollment is never silently replaced.
if [ -e "$receipt" ] || [ -L "$receipt" ]; then
  test ! -L "$receipt"
  test "$(stat -c '%U:%G:%a' "$receipt")" = root:root:600
  cmp -s "$receipt" "$stage/receipt.json"
fi
# Quiesce only the rollout timer; never stop a running product/direct service.
systemctl stop "$timer"
trap 'systemctl start "$timer" >/dev/null 2>&1 || true; rm -rf -- "$stage"' EXIT
for i in $(seq 1 60); do
  current="$(systemctl show "$service" -p ActiveState --value)"
  case "$current" in inactive|failed) break;; esac
  sleep 2
done
case "$(systemctl show "$service" -p ActiveState --value)" in inactive|failed) ;; *) echo "rollout service busy; no enrollment" >&2; exit 2;; esac
test ! -e "$state/pending.json"
backup="$(mktemp "$state/controller-before-enrollment.XXXXXX")"
install -o root -g root -m 0700 "$controller" "$backup"
if [ ! -e "$receipt" ]; then
  tmp="$(mktemp /etc/ai-product-factory/.rollout-receipt.XXXXXX)"
  install -o root -g root -m 0600 "$stage/receipt.json" "$tmp"
  mv -T "$tmp" "$receipt"
fi
tmp="$(mktemp /usr/local/libexec/.factory-rollout.XXXXXX)"
install -o root -g root -m 0700 "$stage/controller.py" "$tmp"
mv -T "$tmp" "$controller"
systemctl start "$timer"
trap 'rm -rf -- "$stage"' EXIT
systemctl start --no-block "$service"
echo "WORKER_ROLLOUT_ENROLLED=1"
echo "CONTROLLER_BACKUP=$backup"
systemctl show "$timer" -p ActiveState -p UnitFileState

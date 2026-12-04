#!/usr/bin/env python3
"""Owner-run installation of a private visual QA authority on an existing VPS.

No worker checkout change, production DB, external credential, proxy change,
paid API call, or request policy creation. Never run through a restricted
connector to evade its filesystem policy. Start only the two new QA units.
"""
from __future__ import annotations

import argparse
import fcntl
import io
import json
import os
from pathlib import Path
import pwd
import re
import secrets
import shutil
import socket
import sqlite3
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from uuid import UUID

ROOT = Path("/opt/ai-product-factory/visual-qa")
CONF = Path("/etc/factory-visual-qa")
STATE = Path("/var/lib/factory-visual-qa")
UNITS = Path("/etc/systemd/system")
USER = "factory-visual-qa"
SERVICE = USER + ".service"
RECOVERY = USER + "-recovery.service"
TIMER = USER + "-recovery.timer"
REPOSITORY = "https://github.com/leandrosilveiradepaula/ai-product-factory.git"
PORT = 8788
# Exact service implementation independently validated by all 12 PR workflows.
# Update only with a new reviewed deployment source, never to an arbitrary ref.
SERVICE_REVISION = "d9ff333e34650a421a4b9dcd241158e301ab79cc"
SERVICE_BLOB = "9b1381bb986267f2372533142176c3357d5acfa2"


class Blocked(RuntimeError):
    pass


def deployment_config(project_id, backend_id, issuer_origin, prefix, suffix):
    try:
        if str(UUID(project_id)) != project_id:
            raise ValueError()
    except (ValueError, TypeError, AttributeError):
        raise Blocked("invalid_project_id") from None
    if (not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,119}", backend_id)
            or not re.fullmatch(r"https://[a-z0-9][a-z0-9.-]{2,251}[a-z0-9]", issuer_origin)
            or issuer_origin.endswith(".vercel.app")
            or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,80}", prefix)
            or not re.fullmatch(r"-[a-z0-9][a-z0-9-]{0,80}\.vercel\.app", suffix)):
        raise Blocked("invalid_deployment_scope")
    return {"version": 1, "project_id": project_id, "qa_backend_id": backend_id,
            "issuer_origin": issuer_origin, "preview_host_prefix": prefix,
            "preview_host_suffix": suffix, "fixture_data_only": True}


def units(release):
    common = f"""User={USER}
Group={USER}
WorkingDirectory={release}
Environment=PYTHONPATH={release}/src
Environment=PYTHONDONTWRITEBYTECODE=1
Environment=PYTHONNOUSERSITE=1
UMask=0077
NoNewPrivileges=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectSystem=strict
ProtectHome=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
CapabilityBoundingSet=
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
IPAddressDeny=any
IPAddressAllow=localhost
ReadOnlyPaths={CONF}
ReadWritePaths={STATE}
InaccessiblePaths=-/opt/ai-product-factory/worker -/etc/ai-product-factory -/docker -/var/lib/docker -/etc/crm-infodive-ops
MemoryMax=192M
TasksMax=32
"""
    command = f"/usr/bin/python3 -m ai_product_factory.visual_fixture_service --config-dir {CONF} --state-dir {STATE}"
    return {
        SERVICE: f"""[Unit]
Description=Factory isolated visual QA authority (loopback, synthetic only)
After=network.target
[Service]
Type=simple
{common}ExecStartPre={command} check
ExecStart={command} --port {PORT} serve
Restart=on-failure
RestartSec=5s
TimeoutStopSec=15s
[Install]
WantedBy=multi-user.target
""",
        RECOVERY: f"""[Unit]
Description=Factory isolated visual QA expired lease recovery
[Service]
Type=oneshot
{common}ExecStart={command} recover
TimeoutStartSec=40s
""",
        TIMER: f"""[Unit]
Description=Factory isolated visual QA bounded lease recovery
[Timer]
OnBootSec=2min
OnUnitActiveSec=2min
AccuracySec=15s
Unit={RECOVERY}
[Install]
WantedBy=timers.target
""",
    }


def command(argv):
    proc = subprocess.run(argv, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, timeout=120, check=False)
    if proc.returncode != 0:
        # Never print child output that could contain credentials.
        raise Blocked("command_failed:" + Path(argv[0]).name + ":" + str(proc.returncode))
    return proc.stdout.strip()


def private_file(path, contents, mode, uid=0, gid=0):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
    with os.fdopen(fd, "w") as stream:
        os.fchown(stream.fileno(), uid, gid)
        os.fchmod(stream.fileno(), mode)
        stream.write(contents)
        stream.flush()
        os.fsync(stream.fileno())


def trusted_parent(path):
    # Refuse parent symlinks or non-root-writable directories; never follow
    # a pre-existing service path belonging to another application.
    for p in (path, *path.parents):
        info = p.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != 0
                or stat.S_IMODE(info.st_mode) & 0o022):
            raise Blocked("untrusted_parent_directory")


def archive_members(tf):
    members = tf.getmembers()
    if not members or any(
        not (m.isfile() or m.isdir()) or
        not (m.name == "src" or m.name.startswith("src/")) or
        ".." in Path(m.name).parts
        for m in members
    ):
        raise Blocked("unexpected_source_archive_member")
    return members


def verify_local_denials(opener, *, clock=time.monotonic, sleep=time.sleep):
    deadline = clock() + 20
    for route in ("/v1/fixture-lease/issue", "/v1/fixture-lease/revoke",
                  "/v1/fixture-session/resolve"):
        req = urllib.request.Request(f"http://127.0.0.1:{PORT}" + route,
                                     data=b"{}", method="POST",
                                     headers={"Content-Type": "application/json"})
        while True:
            try:
                with opener.open(req, timeout=5):
                    raise Blocked("unexpected_unauthenticated_acceptance")
            except urllib.error.HTTPError as exc:
                if exc.code != 403:
                    raise Blocked("unexpected_unauthenticated_status") from None
                break
            except (urllib.error.URLError, TimeoutError):
                if clock() >= deadline:
                    raise Blocked("authority_listener_not_ready") from None
                sleep(0.5)


def inspect_install(config):
    paths = [ROOT, CONF, STATE, *(UNITS / name for name in units(ROOT / SERVICE_REVISION))]
    present = [os.path.lexists(path) for path in paths]
    if not all(present):
        raise Blocked("partial_or_missing_installation")
    u = pwd.getpwnam(USER)
    for p in (CONF, STATE):
        info = p.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != u.pw_uid
                or stat.S_IMODE(info.st_mode) != 0o700):
            raise Blocked("private_directory_mismatch")
    p = CONF / "service.json"
    info = p.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != u.pw_uid
            or stat.S_IMODE(info.st_mode) != 0o600):
        raise Blocked("private_config_mismatch")
    actual = json.loads(p.read_text())
    credential = actual.pop("resolver_credential", None)
    if actual != config or not isinstance(credential, str) or len(credential) < 32:
        raise Blocked("existing_config_scope_mismatch")
    if (ROOT / "revision").read_text().strip() != SERVICE_REVISION:
        raise Blocked("existing_revision_mismatch")
    for name, expected in units(ROOT / SERVICE_REVISION).items():
        path = UNITS / name
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
                or stat.S_IMODE(info.st_mode) != 0o644 or path.read_text() != expected):
            raise Blocked("existing_unit_mismatch")
    if command(["/usr/bin/systemctl", "is-active", SERVICE]) != "active":
        raise Blocked("authority_not_active")
    if command(["/usr/bin/systemctl", "is-active", TIMER]) != "active":
        raise Blocked("recovery_timer_not_active")
    # No credential, no authorized job: all three routes must deny.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    verify_local_denials(opener)
    counts = {}
    for name, table in (("sessions.sqlite", "qa_sessions"), ("leases.sqlite", "qa_leases")):
        dbpath = STATE / name
        info = dbpath.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != u.pw_uid
                or stat.S_IMODE(info.st_mode) & 0o077):
            raise Blocked("private_database_mismatch")
        with sqlite3.connect(f"file:{dbpath}?mode=ro", uri=True) as db:
            counts[table] = db.execute("select count(*) from " + table).fetchone()[0]
    return {"installed_sha": SERVICE_REVISION, "service": "active",
            "recovery_timer": "active", "unauthenticated_denials": 3,
            "loopback_port": PORT, "request_policies": len(list(CONF.glob("*.*.json"))),
            **counts, "public_route_configured_by_installer": False,
            "egress_enabled_by_installer": False}


def install(config):
    paths = [ROOT, CONF, STATE, *(UNITS / name for name in units(ROOT / SERVICE_REVISION))]
    if any(os.path.lexists(p) for p in paths):
        # Idempotent only for an intact, matching installation. Never overwrite
        # a credential, change scope, erase evidence, or blindly repair partial state.
        return inspect_install(config)
    try:
        pwd.getpwnam(USER)
    except KeyError:
        pass
    else:
        raise Blocked("existing_unowned_service_account")
    for parent in (ROOT.parent, CONF.parent, STATE.parent, UNITS):
        trusted_parent(parent)
        if not os.access(parent, os.W_OK):
            raise Blocked("administrator_write_access_required")
    for binary in ("/usr/bin/git", "/usr/bin/python3", "/usr/sbin/useradd",
                   "/usr/bin/systemctl", "/usr/bin/systemd-analyze"):
        if not os.access(binary, os.X_OK):
            raise Blocked("required_executable_unavailable")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", PORT))
    # Download immutable approved Git objects into an independent checkout.
    with tempfile.TemporaryDirectory(prefix="factory-visual-qa-") as td:
        repo = Path(td) / "repo"
        command(["/usr/bin/git", "init", "--quiet", str(repo)])
        command(["/usr/bin/git", "-C", str(repo), "fetch", "--quiet", "--depth=1",
                 REPOSITORY, SERVICE_REVISION])
        if command(["/usr/bin/git", "-C", str(repo), "rev-parse", "FETCH_HEAD"]) != SERVICE_REVISION:
            raise Blocked("source_revision_mismatch")
        if command(["/usr/bin/git", "-C", str(repo), "rev-parse",
                    SERVICE_REVISION + ":src/ai_product_factory/visual_fixture_service.py"]) != SERVICE_BLOB:
            raise Blocked("source_blob_mismatch")
        # Verify systemd units before enabling them, using exact installed paths
        # after source extraction. No git metadata or hooks are installed.
        data = subprocess.check_output(["/usr/bin/git", "-C", str(repo), "archive",
                                        SERVICE_REVISION, "src"], timeout=60)
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tf:
            members = archive_members(tf)
            ROOT.mkdir(mode=0o755)
            release = ROOT / SERVICE_REVISION
            release.mkdir(mode=0o755)
            tf.extractall(release, members=members, filter="data")
        for p in release.rglob("*"):
            p.chmod(0o755 if p.is_dir() else 0o644)
    command(["/usr/sbin/useradd", "--system", "--user-group", "--no-create-home",
             "--home-dir", str(STATE), "--shell", "/usr/sbin/nologin", USER])
    u = pwd.getpwnam(USER)
    for p in (CONF, STATE):
        p.mkdir(mode=0o700)
        os.chown(p, u.pw_uid, u.pw_gid)
    private_file(CONF / "service.json", json.dumps(
        {**config, "resolver_credential": secrets.token_urlsafe(48)},
        separators=(",", ":")) + "\n", 0o600, u.pw_uid, u.pw_gid)
    private_file(ROOT / "revision", SERVICE_REVISION + "\n", 0o644)
    for name, content in units(release).items():
        private_file(UNITS / name, content, 0o644)
    command(["/usr/bin/systemd-analyze", "verify", *(str(UNITS / n) for n in units(release))])
    command(["/usr/bin/systemctl", "daemon-reload"])
    command(["/usr/bin/systemctl", "enable", "--now", SERVICE, TIMER])
    # Start only the new bounded recovery unit; zero jobs is expected.
    command(["/usr/bin/systemctl", "start", RECOVERY])
    return inspect_install(config)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("install", "status"))
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--backend-id", required=True)
    parser.add_argument("--issuer-origin", required=True)
    parser.add_argument("--preview-prefix", required=True)
    parser.add_argument("--preview-suffix", required=True)
    args = parser.parse_args()
    try:
        if os.geteuid() != 0:
            raise Blocked("owner_root_required")
        os.umask(0o022)
        config = deployment_config(args.project_id, args.backend_id, args.issuer_origin,
                                   args.preview_prefix, args.preview_suffix)
        if args.operation == "status":
            result = inspect_install(config)
        else:
            fd = os.open("/run/lock/factory-visual-qa-install.lock",
                         os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                result = install(config)
            finally:
                os.close(fd)
        print(json.dumps(result, sort_keys=True))
        return 0
    except Blocked as exc:
        print(json.dumps({"status": "blocked", "reason": str(exc)}), file=sys.stderr)
    except Exception as exc:
        # Report only exception class. Partial installation is retained for
        # explicit inspection, not destructive rollback or secret regeneration.
        print(json.dumps({"status": "blocked", "reason": type(exc).__name__}), file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

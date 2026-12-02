#!/usr/bin/env python3
"""Owner-run, fail-closed Dark Studio bootstrap. No remote admin service.
Usage: python3 install.py candidate.json [--check-only|--activate]
Default: install candidate, isolated Node, OS user, official CA and inert units.
--activate additionally asks for the independently attested dedicated free
provider and database administrator password, all entered locally (not logged).
Never copies credentials from other products, merges, deploys or calls a model.
"""
import argparse
import base64
import getpass
import hashlib
import hmac
import ipaddress
import json
import os
from pathlib import Path
import pwd
import grp
import re
import secrets
import shutil
import socket
import ssl
import stat
import struct
import subprocess
import urllib.parse
import urllib.request

SHA = "96605ab94363d6946566015057431a06226952fa"
BLOBS = {
    "app/private-generation-worker.js": "001c3d890c2218ffa673fbe54ae44d42d863a42f",
    "app/private-generation-queue.js": "2a1798ce981e332323288ee19c216d61f9e21dda",
    "app/editorial.js": "89d7b3356fa593817d5f362764277400abeaf2b0",
    "app/server.js": "d76a798fb4bac24db162aa09a9460aaa7280f12d",
    "src/integrations/providers/studio-generation.js": "3a66ff458c62beea9c48fb9429311f0747d6eb54",
    "ops/systemd/dark-channel-studio-worker.service": "dc6497a6408ddf70b24c17539048ed73b293a6c9",
    "ops/systemd/dark-channel-studio-worker.timer": "31a4846ec84acd0258dca626b8ba9145d7315b4f",
}
NODE_SRC = Path("/opt/crm-infodive-ops/node/bin/node")
NODE_SHA = "2f822d544601dfff107f57d945b649d15c5bf6302595735a6bd9cdc7ee9669bd"
ROOT = Path("/opt/dark-channel-studio-worker")
ETC = Path("/etc/dark-channel-studio-worker")
STATE = Path("/var/lib/dark-channel-studio-worker")
UNITS = Path("/etc/systemd/system")
NAME = "dark-channel-studio-worker"
OS_USER = "dark-studio-worker"
DB_USER = "dark_studio_worker"
DB_HOST = "db.nsmnmcjzprovxfxkhwxt.supabase.co"
CA_URL = "https://supabase-downloads.s3-ap-southeast-1.amazonaws.com/prod/ssl/prod-ca-2021.crt"
CA_SHA = "807025ad50d4ed219d2c9c7d299c004f824eb00cf7f65afef607d07b72e6cafa"
NODE = ROOT / "bin/node"
RELEASE = ROOT / "releases" / SHA
DROP = UNITS / (NAME + ".service.d")
ENV = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": "/nonexistent"}

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def sha256(data):
    return hashlib.sha256(data).hexdigest()

def gitblob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

def validate_bundle(path):
    bundle = json.loads(Path(path).read_text(encoding="utf-8"))
    require(bundle["source_repository"] == "leandrosilveiradepaula/dark-channel-studio" and bundle["source_sha"] == SHA, "wrong source")
    files = bundle["files"]
    require(set(files) == set(BLOBS), "wrong file inventory")
    for name, value in files.items():
        require(gitblob(value.encode("utf-8")) == BLOBS[name], "blob mismatch: " + name)
    return files

def run(args, **kw):
    return subprocess.run([str(x) for x in args], check=True, **kw)

def output(args, **kw):
    return subprocess.check_output([str(x) for x in args], text=True, **kw).strip()

def secure_dir(path, mode, uid=0, gid=0):
    path = Path(path)
    for ancestor in (path, *path.parents):
        require(not ancestor.is_symlink(), "symlink directory: " + str(ancestor))
    path.mkdir(parents=True, exist_ok=True)
    require(path.is_dir() and not path.is_symlink(), "invalid directory")
    os.chown(path, uid, gid)
    path.chmod(mode)

def write_once(path, content, mode, uid=0, gid=0):
    path = Path(path)
    require(not path.is_symlink(), "symlink file: " + str(path))
    if path.exists():
        require(path.is_file() and path.read_bytes() == content, "existing file differs: " + str(path))
    else:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
        with os.fdopen(fd, "wb") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
    os.chown(path, uid, gid)
    path.chmod(mode)

def state(unit, prop):
    return output(["/usr/bin/systemctl", "show", unit, "-p", prop, "--value"])

def ca_and_address():
    # Download only from the official verified HTTPS origin, pin DER fingerprint.
    with urllib.request.urlopen(CA_URL, timeout=15, context=ssl.create_default_context()) as response:
        require(response.status == 200 and response.geturl() == CA_URL, "CA origin mismatch")
        pem = response.read(32768)
    require(pem.count(b"-----BEGIN CERTIFICATE-----") == 1, "unexpected CA bundle")
    require(sha256(ssl.PEM_cert_to_DER_cert(pem.decode("ascii"))) == CA_SHA, "CA fingerprint mismatch")
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_verify_locations(cadata=pem.decode("ascii"))
    for family, _, _, _, addr in socket.getaddrinfo(DB_HOST, 5432, 0, socket.SOCK_STREAM):
        try:
            with socket.socket(family, socket.SOCK_STREAM) as raw:
                raw.settimeout(8)
                raw.connect(addr)
                raw.sendall(struct.pack("!II", 8, 80877103))
                require(raw.recv(1) == b"S", "Postgres TLS unavailable")
                with ctx.wrap_socket(raw, server_hostname=DB_HOST) as tls:
                    require(tls.version() in ("TLSv1.2", "TLSv1.3"), "insecure TLS")
                    return pem, str(ipaddress.ip_address(addr[0]))
        except OSError:
            continue
    raise RuntimeError("no verified direct database address")

def prepare(files):
    require(os.geteuid() == 0, "run from the real root VPS terminal")
    for p in ("/etc", "/opt", "/var/lib", "/run"):
        require(not (os.statvfs(p).f_flag & os.ST_RDONLY), "read-only host mount: " + p)
    for unit in (NAME + ".service", NAME + ".timer"):
        require(state(unit, "ActiveState") == "inactive", "worker already active; refuse replacement")
    require(NODE_SRC.is_file() and not NODE_SRC.is_symlink(), "known Node binary absent")
    s = NODE_SRC.stat()
    require(s.st_uid == 0 and not s.st_mode & 0o022 and sha256(NODE_SRC.read_bytes()) == NODE_SHA, "Node provenance mismatch")
    require(output([NODE_SRC, "--version"], env=ENV) == "v22.23.5", "Node version mismatch")
    require(Path("/usr/bin/psql").exists() and Path("/usr/bin/flock").exists(), "required executable absent")
    pem, addr = ca_and_address()
    try:
        u = pwd.getpwnam(OS_USER)
    except KeyError:
        run(["/usr/sbin/useradd", "--system", "--user-group", "--no-create-home", "--home-dir", "/nonexistent", "--shell", "/usr/sbin/nologin", OS_USER])
        u = pwd.getpwnam(OS_USER)
    g = grp.getgrnam(OS_USER)
    require(u.pw_uid != 0 and u.pw_gid == g.gr_gid and u.pw_shell == "/usr/sbin/nologin", "unexpected OS identity")
    for directory in (ROOT, ROOT / "bin", ROOT / "releases", RELEASE):
        secure_dir(directory, 0o755)
    write_once(NODE, NODE_SRC.read_bytes(), 0o755)
    for name, value in files.items():
        p = RELEASE / name
        secure_dir(p.parent, 0o755)
        write_once(p, value.encode("utf-8"), 0o644)
    current = ROOT / "current"
    if current.is_symlink():
        require(current.resolve() == RELEASE, "existing release differs")
    else:
        require(not current.exists(), "current is not a symlink")
        current.symlink_to(RELEASE)
    secure_dir(ETC, 0o750, 0, g.gr_gid)
    secure_dir(STATE, 0o700, u.pw_uid, g.gr_gid)
    write_once(ETC / "supabase-ca.crt", pem, 0o644)
    service = ("[dark-studio-worker]\n"
               + "host=" + DB_HOST + "\nhostaddr=" + addr
               + "\nport=5432\ndbname=postgres\nuser=" + DB_USER
               + "\nsslmode=verify-full\nsslrootcert=" + str(ETC / "supabase-ca.crt")
               + "\nconnect_timeout=10\n")
    write_once(ETC / "pg_service.conf", service.encode(), 0o640, 0, g.gr_gid)
    for name in (NAME + ".service", NAME + ".timer"):
        write_once(UNITS / name, (RELEASE / "ops/systemd" / name).read_bytes(), 0o644)
    secure_dir(DROP, 0o755)
    runtime = ("[Service]\nExecStart=\nExecStart=/usr/bin/flock --nonblock "
               + str(STATE / "worker.lock") + " " + str(NODE)
               + " " + str(RELEASE / "app/private-generation-worker.js") + " --queue-once\n")
    write_once(DROP / "10-runtime.conf", runtime.encode(), 0o644)
    net = "[Service]\nIPAddressAllow=" + str(ipaddress.ip_network(addr)) + "\n"
    write_once(DROP / "20-database.conf", net.encode(), 0o644)
    run(["/usr/bin/systemctl", "daemon-reload"])
    for name in BLOBS:
        if name.endswith(".js"):
            run(["/usr/sbin/runuser", "-u", OS_USER, "--", NODE, "--check", RELEASE / name], env=ENV)
    run(["/usr/sbin/runuser", "-u", OS_USER, "--", NODE, "-e", "require(process.argv[1]); console.log('WORKER_MODULE_LOAD=PASS')", RELEASE / "app/private-generation-worker.js"], env=ENV)
    for name in (NAME + ".service", NAME + ".timer"):
        require(state(name, "LoadState") == "loaded" and state(name, "ActiveState") == "inactive", "unit state mismatch")
    print("STUDIO_PREPARED=PASS")
    print("CANDIDATE_SHA=" + SHA)
    print("NODE=v22.23.5; TLS=verified; OS_USER=dedicated; SERVICE=inactive; TIMER=inactive")
    return u, g, addr

def db_sql(address, sql, admin_password=None, worker=False):
    if worker:
        env = {**ENV, "PGSERVICEFILE": str(ETC / "pg_service.conf"),
               "PGPASSFILE": str(ETC / "pgpass"), "PGAPPNAME": NAME}
        args = ["/usr/sbin/runuser", "-u", OS_USER, "--", "/usr/bin/psql",
                "-X", "-w", "-q", "-t", "-A", "-v", "ON_ERROR_STOP=1",
                "-d", "service=dark-studio-worker"]
    else:
        env = {**ENV, "PGPASSWORD": admin_password, "PGAPPNAME": NAME + "-owner-bootstrap"}
        connection = ("host=" + DB_HOST + " hostaddr=" + address
                      + " port=5432 dbname=postgres user=postgres sslmode=verify-full sslrootcert="
                      + str(ETC / "supabase-ca.crt") + " connect_timeout=10")
        args = ["/usr/bin/psql", "-X", "-w", "-q", "-t", "-A", "-v", "ON_ERROR_STOP=1", "-d", connection]
    result = subprocess.run(args, input="SET statement_timeout='20s';\n" + sql, env=env,
                            text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=35)
    require(result.returncode == 0, "database command failed (details suppressed to protect credentials)")
    return result.stdout.strip()

def scram(password):
    salt = secrets.token_bytes(16)
    salted = hashlib.pbkdf2_hmac("sha256", password.encode("ascii"), salt, 4096)
    client = hmac.digest(salted, b"Client Key", "sha256")
    stored = hashlib.sha256(client).digest()
    server = hmac.digest(salted, b"Server Key", "sha256")
    b64 = lambda x: base64.b64encode(x).decode("ascii")
    return "SCRAM-SHA-256$4096:" + b64(salt) + "$" + b64(stored) + ":" + b64(server)

def configure_provider():
    print("Activation requires an independently approved, free, dedicated private provider.")
    endpoint = input("Exact attested provider URL (blank to remain safely prepared): ").strip()
    if not endpoint:
        return None
    p = urllib.parse.urlsplit(endpoint)
    require(p.scheme in ("http", "https") and p.path == "/api/chat/completions"
            and not p.query and not p.fragment and not p.username and not p.password, "invalid private endpoint")
    ip = ipaddress.IPv4Address(p.hostname)
    ranges = [ipaddress.IPv4Network(x) for x in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
    require(any(ip in block for block in ranges), "provider must be RFC1918")
    port = p.port or (443 if p.scheme == "https" else 80)
    model = input("Dedicated provider model: ").strip()
    host = input("Approved HTTP Host override (blank if none): ").strip()
    require(model and len(model) <= 200 and all(32 <= ord(c) < 127 for c in model), "invalid model")
    require(not host or (p.scheme == "http" and re.fullmatch(r"[A-Za-z0-9]+(?:[.-][A-Za-z0-9]+)*", host) and ".." not in host), "invalid HTTP Host")
    require(input("Type ATTESTED only if endpoint, route, ownership, free cost and dedicated credential were independently verified: ").strip() == "ATTESTED", "provider not attested")
    key = getpass.getpass("Dedicated provider API key (hidden): ")
    require(bool(key) and all(33 <= ord(c) < 127 for c in key), "invalid provider credential")
    with socket.create_connection((str(ip), port), timeout=10) as raw:
        if p.scheme == "https":
            with ssl.create_default_context().wrap_socket(raw, server_hostname=str(ip)):
                pass
    env = {"STUDIO_PRIVATE_QUEUE_ENABLED": "true"}
    for name, value in {
        "ENABLED": "true", "FREE": "true", "PAID_EXECUTION": "false",
        "PRIVATE_ROUTE_ATTESTED": "true", "SERVER_OWNED": "true", "ENDPOINT_VERIFIED": "true",
        "ENDPOINT": endpoint, "VERIFIED_ENDPOINT": endpoint, "MODEL": model, "API_KEY": key,
        "TIMEOUT_MS": "180000", "MAX_TOKENS": "4096", "ALLOW_PRIVATE_HTTP": str(p.scheme == "http").lower(),
        "HTTP_HOST": host
    }.items():
        env["STUDIO_PRIVATE_GENERATION_" + name] = value
    return ip, env

def activate(u, g, address):
    provider = configure_provider()
    if provider is None:
        print("STUDIO_ACTIVATION=BLOCKED_PROVIDER_NOT_PROVISIONED")
        return
    ip, provider_env = provider
    admin_password = getpass.getpass("Supabase Studio postgres password (hidden; never saved): ")
    require(bool(admin_password), "database administrator password missing")
    # Only the dedicated DB and existing preapproved role/binding are touched.
    guard = """DO $g$ BEGIN
      IF (SELECT count(*) FROM studio_private_generation.worker_bindings
          WHERE login_role='dark_studio_worker' AND NOT enabled) <> 1
         OR EXISTS(SELECT 1 FROM studio_private_generation.jobs)
         OR NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='dark_studio_worker'
              AND NOT rolsuper AND NOT rolbypassrls AND NOT rolcreaterole
              AND NOT rolcreatedb AND NOT rolreplication AND rolconnlimit=1)
         OR NOT pg_has_role('dark_studio_worker','studio_generation_worker_capability','USAGE')
      THEN RAISE EXCEPTION 'activation_guard_failed'; END IF;
      END $g$;
    """
    db_sql(address, guard, admin_password)
    passfile = ETC / "pgpass"
    prefix = DB_HOST + ":5432:postgres:" + DB_USER + ":"
    if passfile.exists():
        require(not passfile.is_symlink() and passfile.stat().st_uid == u.pw_uid and stat.S_IMODE(passfile.stat().st_mode) == 0o600, "unexpected passfile permissions")
        value = passfile.read_text().strip()
        require(value.startswith(prefix), "unexpected passfile identity")
        password = value[len(prefix):]
        require(re.fullmatch(r"[A-Za-z0-9_-]{64}", password), "unexpected password format")
    else:
        password = secrets.token_urlsafe(48)
        write_once(passfile, (prefix + password + "\n").encode(), 0o600, u.pw_uid, g.gr_gid)
    verifier = scram(password)
    # No plaintext worker password in SQL, command line, shell history or output.
    db_sql(address, "BEGIN;\n" + guard
           + "ALTER ROLE dark_studio_worker LOGIN PASSWORD '" + verifier + "';\nCOMMIT;", admin_password)
    result = db_sql(address, "SELECT session_user || ':' || current_user;", worker=True)
    require(result == DB_USER + ":" + DB_USER, "dedicated DB login not verified")
    env_file = "".join(k + "=" + json.dumps(v, ensure_ascii=True) + "\n" for k, v in provider_env.items())
    write_once(ETC / "provider.env", env_file.encode(), 0o600)
    write_once(DROP / "30-provider.conf", ("[Service]\nIPAddressAllow=" + str(ip) + "/32\n").encode(), 0o644)
    run(["/usr/bin/systemctl", "daemon-reload"])
    # No jobs are admitted until the dedicated configuration and exact binding are ready.
    db_sql(address, "BEGIN;\n" + guard
           + "UPDATE studio_private_generation.worker_bindings SET enabled=true WHERE login_role='dark_studio_worker' AND NOT enabled;\nCOMMIT;", admin_password)
    try:
        run(["/usr/bin/systemctl", "start", NAME + ".service"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=45)
        require(state(NAME + ".service", "Result") == "success" and state(NAME + ".service", "ExecMainStatus") == "0", "idle worker failed")
        run(["/usr/bin/systemctl", "start", NAME + ".timer"], timeout=15)
        require(state(NAME + ".timer", "ActiveState") == "active", "timer not active")
    except Exception:
        subprocess.run(["/usr/bin/systemctl", "stop", NAME + ".timer"], check=False)
        db_sql(address, "UPDATE studio_private_generation.worker_bindings SET enabled=false WHERE login_role='dark_studio_worker'; ALTER ROLE dark_studio_worker NOLOGIN;", admin_password)
        raise RuntimeError("activation failed; binding and login disabled")
    print("STUDIO_DB_LOGIN=PASS")
    print("STUDIO_WORKER_IDLE=PASS; TIMER=active")
    print("STUDIO_ACTIVATION=PASS_NO_GENERATION_OR_RELEASE")
    print("Timer explicitly started; no boot enablement or production deployment.")

def main():
    p = argparse.ArgumentParser()
    p.add_argument("bundle")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--check-only", action="store_true")
    group.add_argument("--activate", action="store_true")
    args = p.parse_args()
    files = validate_bundle(args.bundle)
    print("STUDIO_BUNDLE=PASS; blobs=7")
    if args.check_only:
        return
    u, g, address = prepare(files)
    if args.activate:
        activate(u, g, address)
    else:
        print("STUDIO_ACTIVATION=NOT_REQUESTED; no database login or provider credential changed")

if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Do not dump command arguments, SQL, process environments or traceback.
        print("STUDIO_BOOTSTRAP=BLOCKED; " + (str(error) if isinstance(error, RuntimeError) else type(error).__name__))
        raise SystemExit(1)

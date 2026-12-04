#!/usr/bin/env python3
"""Owner-run TLS edge for the existing isolated QA authority.

No host port, production DB, request policy, model credential or changes to
the shared Traefik configuration. Use its existing Docker discovery and ACME.
Never run through a restricted connector to evade its filesystem policy.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.request

HOST = "qa-visual.srv1319424.hstgr.cloud"
ORIGIN = "https://" + HOST
PROJECT = "19f0f200-3777-46c6-969a-acf0d3426ff1"
IMAGE = "nginxinc/nginx-unprivileged@sha256:e2a8fca8aa356d66159aaf8a877a9c126773635adf210503eefaaeaffeed6ad7"
TRAEFIK = "n8n-traefik-1"
NETWORK = "factory-visual-qa-edge"
CONTAINER = NETWORK
LABEL = "com.infodive.factory.visual-qa-edge"
REVISION = "d9ff333e34650a421a4b9dcd241158e301ab79cc"
BASE = Path("/etc/factory-visual-qa-edge")
UNITS = Path("/etc/systemd/system")
SOCKET = NETWORK + ".socket"
PROXY = NETWORK + ".service"
RUNTIME = Path("/run/factory-visual-qa-edge")
ROUTES = ("/v1/fixture-lease/issue", "/v1/fixture-lease/revoke",
          "/v1/fixture-session/resolve")


class Blocked(RuntimeError):
    pass


def run(*args, timeout=60):
    proc = subprocess.run(args, text=True, capture_output=True,
                          timeout=timeout, check=False)
    if proc.returncode:
        raise Blocked("command_failed:" + Path(args[0]).name + ":" + str(proc.returncode))
    return proc.stdout.strip()


def docker(*args, **kwargs):
    return run("/usr/bin/docker", *args, **kwargs)


def systemctl(*args):
    return run("/usr/bin/systemctl", *args)


def ensure_local_scope():
    if (Path("/opt/ai-product-factory/visual-qa/revision").read_text().strip() != REVISION
            or systemctl("is-active", "factory-visual-qa.service") != "active"
            or systemctl("is-active", "factory-visual-qa-recovery.timer") != "active"):
        raise Blocked("approved_local_authority_not_ready")
    user = pwd.getpwnam("factory-visual-qa")
    config = Path("/etc/factory-visual-qa/service.json")
    info = config.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != user.pw_uid
            or stat.S_IMODE(info.st_mode) != 0o600):
        raise Blocked("authority_configuration_not_private")
    obj = json.loads(config.read_text())
    if (obj.get("project_id") != PROJECT
            or obj.get("issuer_origin") != ORIGIN
            or obj.get("qa_backend_id") != "dark-channel-studio-visual-qa-vps"
            or obj.get("fixture_data_only") is not True):
        raise Blocked("authority_scope_mismatch")
    if not isinstance(obj.get("resolver_credential"), str) or len(obj["resolver_credential"]) < 32:
        raise Blocked("authority_credential_missing")
    return user.pw_gid


def proxy_units():
    return {
        SOCKET: """[Unit]
Description=Factory visual QA private Unix socket
Requires=factory-visual-qa.service
After=factory-visual-qa.service
[Socket]
ListenStream=/run/factory-visual-qa-edge/authority.sock
SocketUser=root
SocketGroup=factory-visual-qa
SocketMode=0660
DirectoryMode=0755
RemoveOnStop=yes
[Install]
WantedBy=sockets.target
""",
        PROXY: """[Unit]
Description=Factory visual QA Unix to loopback transport
Requires=factory-visual-qa.service
After=factory-visual-qa.service
[Service]
ExecStart=/usr/lib/systemd/systemd-socket-proxyd --connections-max=32 --exit-idle-time=60s 127.0.0.1:8788
DynamicUser=yes
NoNewPrivileges=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectSystem=strict
ProtectHome=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
CapabilityBoundingSet=
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
IPAddressDeny=any
IPAddressAllow=localhost
MemoryMax=48M
TasksMax=16
""",
    }


def nginx_config():
    locations = "\n".join("    location = " + path + " { include /etc/nginx/qa-proxy.inc; }"
                          for path in ROUTES)
    return """worker_processes 1;
pid /tmp/nginx.pid;
error_log /dev/null crit;
events { worker_connections 128; }
http {
  access_log off;
  server_tokens off;
  client_body_temp_path /tmp/client_body;
  proxy_temp_path /tmp/proxy;
  fastcgi_temp_path /tmp/fastcgi;
  uwsgi_temp_path /tmp/uwsgi;
  scgi_temp_path /tmp/scgi;
  client_max_body_size 96000;
  client_header_timeout 10s;
  client_body_timeout 10s;
  send_timeout 15s;
  keepalive_timeout 5s;
  limit_req_zone $server_name zone=qa_rate:1m rate=10r/s;
  limit_conn_zone $server_name zone=qa_conn:1m;
  upstream authority { server unix:/qa-socket/authority.sock; }
  server {
    listen 8080 default_server;
    server_name """ + HOST + """;
    limit_req zone=qa_rate burst=20 nodelay;
    limit_conn qa_conn 16;
    if ($host != """ + HOST + """) { return 403; }
""" + locations + """
    location / { return 404; }
  }
}
"""


def nginx_proxy():
    return """if ($request_method != POST) { return 405; }
if ($args != "") { return 403; }
if ($http_transfer_encoding != "") { return 400; }
proxy_http_version 1.1;
proxy_pass_request_headers off;
proxy_set_header Authorization $http_authorization;
proxy_set_header Content-Type $http_content_type;
proxy_set_header Host localhost;
proxy_set_header Connection close;
proxy_request_buffering on;
proxy_buffering off;
proxy_connect_timeout 5s;
proxy_send_timeout 15s;
proxy_read_timeout 20s;
proxy_pass http://authority;
"""


def labels():
    router = "traefik.http.routers." + CONTAINER + "."
    service = "traefik.http.services." + CONTAINER + "."
    paths = " || ".join("Path(\x60" + path + "\x60)" for path in ROUTES)
    return {
        LABEL: "v1",
        "traefik.enable": "true",
        "traefik.docker.network": NETWORK,
        router + "rule": "Host(\x60" + HOST + "\x60) && Method(\x60POST\x60) && (" + paths + ")",
        router + "entrypoints": "websecure",
        router + "tls": "true",
        router + "tls.certresolver": "mytlschallenge",
        router + "service": CONTAINER,
        service + "loadbalancer.server.port": "8080",
    }


def container_args(gid, network=NETWORK):
    return [
        "--network", network, "--user", "101:" + str(gid),
        "--read-only", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges:true", "--pids-limit", "32",
        "--memory", "64m", "--cpus", "0.5",
        "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=16777216,mode=1777",
        "--log-driver", "none",
        "--mount", "type=bind,src=" + str(BASE / "nginx.conf") + ",dst=/etc/nginx/nginx.conf,readonly",
        "--mount", "type=bind,src=" + str(BASE / "qa-proxy.inc") + ",dst=/etc/nginx/qa-proxy.inc,readonly",
        "--mount", "type=bind,src=" + str(RUNTIME) + ",dst=/qa-socket,readonly",
        "--entrypoint", "/usr/sbin/nginx",
    ]


def inspect_container(name):
    rows = json.loads(docker("inspect", name))
    if not isinstance(rows, list) or len(rows) != 1:
        raise Blocked("container_inspection_invalid")
    return rows[0]


def verify_traefik():
    obj = inspect_container(TRAEFIK)
    args = set(obj["Args"])
    required = {"--providers.docker=true", "--providers.docker.exposedbydefault=false",
                "--entrypoints.websecure.address=:443",
                "--certificatesresolvers.mytlschallenge.acme.tlschallenge=true"}
    if (not obj["State"]["Running"] or not required.issubset(args)
            or "n8n_default" not in obj["NetworkSettings"]["Networks"]):
        raise Blocked("existing_traefik_contract_changed")
    return obj


def verify_network():
    rows = json.loads(docker("network", "inspect", NETWORK))
    net = rows[0]
    if (net["Driver"] != "bridge" or net["Internal"] is not True
            or net["Labels"].get(LABEL) != "v1"):
        raise Blocked("dedicated_network_mismatch")
    names = {row["Name"] for row in (net.get("Containers") or {}).values()}
    if names - {TRAEFIK, CONTAINER}:
        raise Blocked("unexpected_dedicated_network_peer")
    return names


def verify_relay(gid):
    obj = inspect_container(CONTAINER)
    cfg, hc = obj["Config"], obj["HostConfig"]
    if (not obj["State"]["Running"] or cfg["Image"] != IMAGE
            or cfg["User"] != "101:" + str(gid)
            or any(cfg["Labels"].get(k) != v for k, v in labels().items())
            or set(obj["NetworkSettings"]["Networks"]) != {NETWORK}
            or hc.get("PortBindings") or hc.get("Privileged")
            or hc.get("ReadonlyRootfs") is not True
            or "ALL" not in (hc.get("CapDrop") or [])
            or not any(str(v).startswith("no-new-privileges") for v in hc.get("SecurityOpt") or [])
            or any(m["RW"] for m in obj["Mounts"] if m["Type"] == "bind")
            or {m["Destination"] for m in obj["Mounts"] if m["Type"] == "bind"}
                 != {"/etc/nginx/nginx.conf", "/etc/nginx/qa-proxy.inc", "/qa-socket"}):
        raise Blocked("relay_runtime_contract_mismatch")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise Blocked("unexpected_redirect")


def http(origin, path, method="POST"):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    req = urllib.request.Request(origin + path,
                                 data=b"{}" if method == "POST" else None,
                                 method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with opener.open(req, timeout=5) as response:
            return response.status, response.read(4097)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(4097)


def require_denial(origin):
    for path in ROUTES:
        status, body = http(origin, path)
        if status != 403 or len(body) > 4096:
            raise Blocked("unauthenticated_route_not_denied")
        data = json.loads(body)
        if data not in ({"error": "qa_service_denied"}, {"error": "qa_lease_not_authorized"},
                        {"error": "qa_fixture_not_authorized"}):
            raise Blocked("denial_did_not_reach_authority")


def check_shared_proxy():
    if http("https://n8n.srv1319424.hstgr.cloud", "/healthz", "GET")[0] != 200:
        raise Blocked("shared_proxy_health_not_ok")


def check_files():
    for path, expected in {
        BASE / "nginx.conf": nginx_config(), BASE / "qa-proxy.inc": nginx_proxy(),
        **{UNITS / name: text for name, text in proxy_units().items()},
    }.items():
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
                or stat.S_IMODE(info.st_mode) != 0o644 or path.read_text() != expected):
            raise Blocked("existing_edge_file_mismatch")


def write_new(path, value):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o644)
    with os.fdopen(fd, "w") as stream:
        os.fchmod(stream.fileno(), 0o644)
        stream.write(value)


def check_tls(wait):
    # A certificate may need time to become valid. Never disable verification,
    # restart Traefik, recreate a router, or retry ACME enrollment here.
    deadline = time.monotonic() + (90 if wait else 0)
    while True:
        try:
            require_denial(ORIGIN)
            break
        except (urllib.error.URLError, TimeoutError):
            if time.monotonic() >= deadline:
                raise Blocked("tls_not_ready_check_existing_edge") from None
            time.sleep(3)
        except Blocked as exc:
            if str(exc) != "unauthenticated_route_not_denied" or time.monotonic() >= deadline:
                raise
            time.sleep(3)
    if http(ORIGIN, "/")[0] != 404 or http(ORIGIN, ROUTES[0], "GET")[0] not in (404, 405):
        raise Blocked("unexpected_public_route")


def verify(gid, *, wait=False):
    check_files()
    verify_traefik()
    if verify_network() != {TRAEFIK, CONTAINER}:
        raise Blocked("dedicated_network_attachment_missing")
    verify_relay(gid)
    if systemctl("is-active", SOCKET) != "active":
        raise Blocked("private_socket_not_active")
    require_denial("http://127.0.0.1:8788")
    check_tls(wait)
    check_shared_proxy()
    return {"tls": "verified", "origin": ORIGIN, "unauthenticated_denials": 3,
            "other_routes_denied": True, "shared_proxy_health": "ok",
            "direct_host_ports": 0, "authority": "loopback_only",
            "relay_network": NETWORK, "request_policies_created": 0,
            "egress_enabled_by_installer": False}


def install(gid):
    check_shared_proxy()
    require_denial("http://127.0.0.1:8788")
    verify_traefik()
    names = set(docker("ps", "-a", "--format", "{{.Names}}").splitlines())
    networks = set(docker("network", "ls", "--format", "{{.Name}}").splitlines())
    paths = [BASE, *(UNITS / name for name in proxy_units())]
    existing = [os.path.lexists(path) for path in paths] + [CONTAINER in names, NETWORK in networks]
    if any(existing):
        if all(existing):
            return verify(gid, wait=True)
        raise Blocked("partial_edge_installation_inspect_without_overwrite")
    for parent in (BASE.parent, UNITS):
        st = parent.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != 0 or stat.S_IMODE(st.st_mode) & 0o022:
            raise Blocked("untrusted_edge_parent")
        if not os.access(parent, os.W_OK):
            raise Blocked("administrator_write_access_required")
    docker("pull", "--platform", "linux/amd64", IMAGE, timeout=180)
    BASE.mkdir(mode=0o755)
    write_new(BASE / "nginx.conf", nginx_config())
    write_new(BASE / "qa-proxy.inc", nginx_proxy())
    for name, content in proxy_units().items():
        write_new(UNITS / name, content)
    run("/usr/bin/systemd-analyze", "verify", *(str(UNITS / n) for n in proxy_units()))
    systemctl("daemon-reload")
    systemctl("enable", "--now", SOCKET)
    docker("run", "--rm", *container_args(gid, "none"), IMAGE, "-t")
    docker("network", "create", "--internal", "--label", LABEL + "=v1", NETWORK)
    # A new internal bridge; do not restart Traefik or touch n8n_default.
    docker("network", "connect", NETWORK, TRAEFIK)
    args = ["run", "-d", "--name", CONTAINER, "--restart", "unless-stopped",
            *container_args(gid)]
    for key, value in labels().items():
        args.extend(["--label", key + "=" + value])
    docker(*args, IMAGE, "-g", "daemon off;")
    return verify(gid, wait=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("install", "status", "reconcile-network"))
    args = parser.parse_args()
    try:
        if os.geteuid() != 0:
            raise Blocked("owner_root_required")
        os.umask(0o022)
        gid = ensure_local_scope()
        fd = os.open("/run/lock/factory-visual-qa-edge.lock",
                     os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if args.operation == "install":
                result = install(gid)
            else:
                if args.operation == "reconcile-network":
                    # Restore only a missing attachment after the known shared
                    # proxy is recreated; never replace or restart containers.
                    check_files()
                    verify_traefik()
                    verify_relay(gid)
                    peers = verify_network()
                    if peers == {CONTAINER}:
                        docker("network", "connect", NETWORK, TRAEFIK)
                    elif peers != {TRAEFIK, CONTAINER}:
                        raise Blocked("unexpected_network_attachment")
                result = verify(gid, wait=args.operation == "reconcile-network")
        finally:
            os.close(fd)
        print(json.dumps(result, sort_keys=True))
        return 0
    except Blocked as exc:
        print(json.dumps({"status": "blocked", "reason": str(exc)}), file=sys.stderr)
    except Exception as exc:
        print(json.dumps({"status": "blocked", "reason": type(exc).__name__}), file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

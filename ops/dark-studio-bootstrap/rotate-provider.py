#!/usr/bin/env python3
"""Rotate only the already-authorized Studio provider key. No inference."""
import getpass
import http.client
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile

CONFIG = Path("/etc/dark-channel-studio-worker/provider.env")
TIMER = "dark-channel-studio-worker.timer"
SERVICE = "dark-channel-studio-worker.service"
PREFIX = "STUDIO_PRIVATE_GENERATION_"

def require(ok, message):
    if not ok:
        raise RuntimeError(message)

def state(unit, prop="ActiveState"):
    return subprocess.check_output(
        ["/usr/bin/systemctl", "show", unit, "-p", prop, "--value"],
        text=True).strip()

def verify_model(key, expected):
    conn = http.client.HTTPConnection("10.66.66.1", 80, timeout=12)
    try:
        conn.request("GET", "/api/models", headers={
            "Host": "chat.internal", "Authorization": "Bearer " + key,
            "Accept": "application/json", "Connection": "close"})
        reply = conn.getresponse()
        print("STUDIO_PROVIDER_MODELS_HTTP=" + str(reply.status))
        require(reply.status == 200, "provider authentication or model-list permission rejected; no key changed")
        payload = reply.read(524289)
        require(len(payload) <= 524288, "model metadata exceeds limit")
        data = json.loads(payload)
        require(isinstance(data, dict) and isinstance(data.get("data"), list),
                "unexpected model-list contract")
        ids = [x.get("id") for x in data["data"] if isinstance(x, dict)]
        if expected not in ids:
            print("Available model IDs:", [x for x in ids if isinstance(x, str)
                and re.fullmatch(r"[A-Za-z0-9._:/ -]{1,120}", x)][:30])
            raise RuntimeError("configured model not available; no key changed")
        print("STUDIO_PROVIDER_MODEL=PASS")
    finally:
        conn.close()

def main():
    require(os.geteuid() == 0, "use the real VPS root terminal")
    info = CONFIG.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0
            and stat.S_IMODE(info.st_mode) == 0o600, "unsafe Studio provider config")
    original = CONFIG.read_text(encoding="utf-8")
    cfg = {}
    for row in original.splitlines():
        k, sep, v = row.partition("=")
        require(sep and k not in cfg, "unexpected provider config")
        cfg[k] = json.loads(v)
    require(cfg.get(PREFIX + "ENDPOINT") == "http://10.66.66.1/api/chat/completions"
            and cfg.get(PREFIX + "VERIFIED_ENDPOINT") == cfg[PREFIX + "ENDPOINT"]
            and cfg.get(PREFIX + "HTTP_HOST") == "chat.internal"
            and cfg.get(PREFIX + "MODEL") == "SQL-InfoDive"
            and cfg.get(PREFIX + "FREE") == "true"
            and cfg.get(PREFIX + "PAID_EXECUTION") == "false",
            "unexpected provider identity; refuse rotation")
    key = getpass.getpass("New dedicated Studio API key (hidden): ")
    require(bool(key) and len(key) <= 4096 and all(33 <= ord(c) < 127 for c in key),
            "invalid key format")
    verify_model(key, cfg[PREFIX + "MODEL"])
    require(state(TIMER) == "active", "timer not active; investigate before rotation")
    stopped = False
    try:
        subprocess.run(["/usr/bin/systemctl", "stop", TIMER], check=True)
        stopped = True
        require(state(SERVICE) in ("inactive", "failed"),
                "worker busy; retry after current job completes")
        require(CONFIG.read_text(encoding="utf-8") == original, "provider configuration changed")
        cfg[PREFIX + "API_KEY"] = key
        rendered = "".join(k + "=" + json.dumps(v, ensure_ascii=True) + "\n"
                           for k, v in cfg.items())
        fd, tmp = tempfile.mkstemp(prefix=".provider-", dir=CONFIG.parent)
        try:
            os.fchmod(fd, 0o600)
            os.fchown(fd, 0, info.st_gid)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(rendered)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, CONFIG)
            dfd = os.open(CONFIG.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        print("STUDIO_PROVIDER_KEY_ROTATED=PASS")
    finally:
        if stopped:
            subprocess.run(["/usr/bin/systemctl", "start", TIMER], check=True)
            require(state(TIMER) == "active", "timer not restored")
    print("STUDIO_TIMER=ACTIVE; NO_INFERENCE_EXECUTED")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("STUDIO_ROTATION=BLOCKED;" +
              (str(e) if type(e) is RuntimeError else type(e).__name__))
        raise SystemExit(1)

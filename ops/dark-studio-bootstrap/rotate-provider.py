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

def request(method, path, key=None, body=None):
    conn = http.client.HTTPConnection("10.66.66.1", 80, timeout=12)
    try:
        headers = {"Host": "chat.internal", "Accept": "application/json",
                   "Connection": "close", "Content-Type": "application/json"}
        if key is not None:
            headers["Authorization"] = "Bearer " + key
        conn.request(method, path, body=body, headers=headers)
        reply = conn.getresponse()
        payload = reply.read(524289)
        require(len(payload) <= 524288, "provider response exceeds limit")
        try:
            data = json.loads(payload)
        except ValueError:
            data = None
        return reply.status, data
    finally:
        conn.close()

def verify_model(key, expected):
    # Open WebUI 0.11.4 declares form_data: dict and Depends(get_verified_user).
    # JSON string cannot satisfy that schema; no model ID or messages are sent.
    version, info = request("GET", "/api/version")
    require(version == 200 and isinstance(info, dict) and info.get("version") == "0.11.4",
            "server version differs from reviewed contract; no key changed")
    invalid = '"studio-auth-check-not-a-model-request"'
    baseline, _ = request("POST", "/api/chat/completions", body=invalid)
    print("STUDIO_CHAT_UNAUTHENTICATED_HTTP=" + str(baseline))
    require(baseline in (401, 403), "authentication baseline differs; no key changed")
    status, data = request("POST", "/api/chat/completions", key, invalid)
    print("STUDIO_CHAT_AUTHENTICATED_HTTP=" + str(status))
    errors = data.get("detail") if isinstance(data, dict) else None
    require(status == 422 and isinstance(errors, list) and any(
        isinstance(e, dict) and isinstance(e.get("loc"), list)
        and e["loc"] and e["loc"][0] == "body"
        and e.get("type") in ("dict_type", "type_error.dict", "model_attributes_type")
        for e in errors), "chat authorization not verified; no key changed")
    print("STUDIO_CHAT_AUTHORIZATION=PASS; invalid body rejected before inference")
    # Model metadata is a separate authorization. Try the two documented aliases
    # without treating their denial as proof the chat credential is invalid.
    visible = False
    listed = False
    for path in ("/api/models", "/api/v1/models"):
        status, data = request("GET", path, key)
        print("STUDIO_MODEL_LIST " + path + " HTTP=" + str(status))
        if status == 200:
            require(isinstance(data, dict) and isinstance(data.get("data"), list),
                    "unexpected model metadata")
            listed = True
            ids = [x.get("id") for x in data["data"] if isinstance(x, dict)]
            visible = visible or expected in ids
            if visible:
                break
        else:
            require(status in (401, 403, 404, 405), "model metadata unavailable; no key changed")
    require(not listed or visible, "configured model absent from available list; no key changed")
    print("STUDIO_PROVIDER_MODEL=" + ("PASS" if visible else "NOT_LISTABLE_CHAT_AUTH_VERIFIED"))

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
    require(key.startswith("sk-") and 3 < len(key) <= 4096 and all(33 <= ord(c) < 127 for c in key),
            "invalid key format")
    print("STUDIO_KEY_FORMAT=sk-prefix; length=" + str(len(key)))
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

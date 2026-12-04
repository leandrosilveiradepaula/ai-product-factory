"""Runnable, project-isolated QA fixture authority. Never production Auth.

A trusted host owns the private config and SQLite stores. The worker can only
issue/revoke request-scoped leases. A separate server-side application
credential can only resolve an existing synthetic session, never mint one.
The HTTP listener is loopback-only; an approved TLS proxy is required.
"""
from __future__ import annotations

import argparse
import hmac
import json
from pathlib import Path
import re
import sqlite3
import sys
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

from .experience_visual_review import ROUTE, ReviewBlocked
from .visual_fixture_authority import (
    SyntheticSessionBackend, VisualFixtureAuthority, fixture_wsgi,
)
from .visual_fixture_issuer import _https_origin, _text, _uuid
from .visual_review_runtime import _read_json


def _reply(start_response, code, payload):
    body = json.dumps(payload, separators=(",", ":")).encode()
    start_response(code, [
        ("Content-Type", "application/json"),
        ("Cache-Control", "no-store"),
        ("X-Content-Type-Options", "nosniff"),
        ("Content-Length", str(len(body))),
    ])
    return [body]


class FixtureService:
    """One approved project/backend per instance; no caller-selected backend."""

    def __init__(self, config_dir: Path, state_dir: Path, *, clock=None):
        if (not config_dir.is_absolute() or not state_dir.is_absolute()
                or config_dir.resolve() == state_dir.resolve()
                or config_dir.resolve() in state_dir.resolve().parents
                or state_dir.resolve() in config_dir.resolve().parents):
            raise ReviewBlocked("qa_service_private_directories_invalid")
        raw = _read_json(config_dir, "service.json", 16_000)
        keys = {"version", "project_id", "qa_backend_id", "issuer_origin",
                "preview_host_prefix", "preview_host_suffix",
                "resolver_credential", "fixture_data_only"}
        if (not isinstance(raw, dict) or set(raw) != keys
                or type(raw["version"]) is not int or raw["version"] != 1
                or not _uuid(raw["project_id"])
                or not _text(raw["qa_backend_id"], 120)
                or raw["fixture_data_only"] is not True
                or not _text(raw["resolver_credential"], 512)
                or len(raw["resolver_credential"]) < 32
                or not isinstance(raw["preview_host_prefix"], str)
                or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,80}", raw["preview_host_prefix"])
                or not isinstance(raw["preview_host_suffix"], str)
                or not re.fullmatch(r"-[a-z0-9][a-z0-9-]{0,80}\.vercel\.app", raw["preview_host_suffix"])):
            raise ReviewBlocked("qa_service_config_invalid")
        issuer = _https_origin(raw["issuer_origin"])
        if (issuer.hostname.endswith(".vercel.app")
                or raw["issuer_origin"] != "https://" + issuer.hostname):
            raise ReviewBlocked("qa_service_origin_invalid")
        self.config = raw
        self.config_dir = config_dir
        self.host_pattern = re.compile(
            re.escape(raw["preview_host_prefix"]) + r"-[a-z0-9]{8,32}"
            + re.escape(raw["preview_host_suffix"]))
        kwargs = {} if clock is None else {"clock": clock}
        self.backend = SyntheticSessionBackend(
            state_dir / "sessions.sqlite", raw["qa_backend_id"], **kwargs)
        self.authority = VisualFixtureAuthority(
            state_dir / "leases.sqlite", load_policy=self._load_policy,
            backends={raw["qa_backend_id"]: self.backend}, **kwargs)
        self.lease_app = fixture_wsgi(self.authority)

    def _load_policy(self, project, request):
        if project != self.config["project_id"] or not _uuid(request):
            return None
        try:
            raw = _read_json(self.config_dir, project + "." + request + ".json")
            if not isinstance(raw, dict):
                return None
            for key in ("project_id", "qa_backend_id", "issuer_origin",
                        "preview_host_prefix", "preview_host_suffix", "fixture_data_only"):
                if raw.get(key) != self.config[key]:
                    return None
            credential = raw.get("issuer_credential")
            if (not isinstance(credential, str)
                    or hmac.compare_digest(credential.encode(), self.config["resolver_credential"].encode())):
                return None
            return raw
        except (ReviewBlocked, OSError, ValueError, TypeError):
            return None

    def _resolve(self, environ):
        auth = environ.get("HTTP_AUTHORIZATION", "")
        expected = "Bearer " + self.config["resolver_credential"]
        if (not isinstance(auth, str) or len(auth) > 519
                or not hmac.compare_digest(auth.encode(), expected.encode())):
            return None
        length = int(environ.get("CONTENT_LENGTH") or "0")
        if not 1 <= length <= 4096:
            return None
        raw = environ["wsgi.input"].read(length)
        if len(raw) != length:
            return None
        data = json.loads(raw)
        if (not isinstance(data, dict) or set(data) != {"token", "host", "route"}
                or not isinstance(data["host"], str)
                or not self.host_pattern.fullmatch(data["host"])
                or not isinstance(data["route"], str) or len(data["route"]) > 160
                or not ROUTE.fullmatch(data["route"])
                or any(p in (".", "..") for p in data["route"].split("/"))):
            return None
        result = self.backend.resolve(data["token"], host=data["host"], route=data["route"])
        if not result:
            return None
        # An issued backend session cannot be used while its authority record
        # is allocating, uncertain, revoked, absent or expired.
        with sqlite3.connect(self.authority.path, timeout=5) as db:
            row = db.execute(
                "select 1 from qa_leases where lease_id=? and backend_id=? "
                "and status='active' and expires_at>?",
                (result["lease_id"], self.config["qa_backend_id"], int(self.authority.clock())),
            ).fetchone()
        if row is None:
            return None
        return {key: result[key] for key in (
            "fixture_data_only", "qa_backend_id", "surface_key", "state", "expires_at")}

    def __call__(self, environ, start_response):
        try:
            if (environ.get("REQUEST_METHOD") != "POST"
                    or environ.get("QUERY_STRING", "")
                    or environ.get("CONTENT_TYPE", "").split(";", 1)[0].strip().lower() != "application/json"):
                return _reply(start_response, "403 Forbidden", {"error": "qa_service_denied"})
            path = environ.get("PATH_INFO")
            if path in ("/v1/fixture-lease/issue", "/v1/fixture-lease/revoke"):
                return self.lease_app(environ, start_response)
            if path == "/v1/fixture-session/resolve":
                result = self._resolve(environ)
                if result is not None:
                    return _reply(start_response, "200 OK", result)
            return _reply(start_response, "403 Forbidden", {"error": "qa_service_denied"})
        except (ValueError, TypeError, KeyError, UnicodeError):
            return _reply(start_response, "403 Forbidden", {"error": "qa_service_denied"})
        except Exception:
            return _reply(start_response, "503 Service Unavailable", {"error": "qa_service_unavailable"})


class _LoopbackServer(WSGIServer):
    def get_request(self):
        conn, address = super().get_request()
        conn.settimeout(10)
        return conn, address


class _QuietHandler(WSGIRequestHandler):
    def log_message(self, *args):
        # Never log request paths, Authorization, session tokens or bodies.
        pass


def main(argv=None):
    parser = argparse.ArgumentParser(description="Isolated QA fixture authority")
    parser.add_argument("--config-dir", required=True, type=Path)
    parser.add_argument("--state-dir", required=True, type=Path)
    parser.add_argument("operation", choices=("check", "serve", "recover"))
    parser.add_argument("--port", type=int, default=8788)
    args = parser.parse_args(argv)
    try:
        if not 1024 <= args.port <= 65535:
            raise ReviewBlocked("qa_service_port_invalid")
        service = FixtureService(args.config_dir, args.state_dir)
        if args.operation == "check":
            print("isolated QA fixture configuration and stores: ready")
            return 0
        if args.operation == "recover":
            result = service.authority.recover_expired()
            print(json.dumps(result, separators=(",", ":")))
            return int(result["uncertain"] != 0)
        with make_server("127.0.0.1", args.port, service,
                         server_class=_LoopbackServer, handler_class=_QuietHandler) as server:
            server.serve_forever()
        return 0
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError, TypeError, sqlite3.Error):
        print("isolated QA fixture service blocked", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

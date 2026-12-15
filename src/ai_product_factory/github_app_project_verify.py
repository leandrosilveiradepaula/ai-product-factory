"""Verify one project's GitHub App access and record it in the Control Plane.

Python equivalent of the Console's ``verifyProjectGitHubApp``: it asks GitHub
which App installation covers the exact project repository, mints a one-hour,
repository-scoped installation token in memory, runs read-only capability
probes, infers write capabilities from the permissions GitHub granted to that
token, and records the result through the service_role-only
``factory_record_project_github_access`` RPC. Nothing is written to GitHub.

It runs where the privileged Supabase Secret Key already exists (the VPS
worker), never in GitHub Actions. The App private key is read from the existing
credential RPC into memory only; neither it nor the token is printed or stored.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Callable
from urllib import parse

from .vps_github_app import VpsGitHubAppUnavailable, _sign_app_jwt, _transport

_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_KEY = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_APP_PERMISSIONS = {"actions": "read", "checks": "read", "contents": "write",
                    "issues": "write", "pull_requests": "write", "statuses": "read"}
_REQUIRED = {
    "metadata_read": True, "contents_read": True, "issues_read": True,
    "pull_requests_read": True, "actions_read": True, "commit_statuses_read": True,
    "ci_evidence_read": True, "checks_read": False, "contents_write": True,
    "issues_write": True, "pull_requests_write": True,
}


def verify_project(project_key: str, *, env: dict | None = None,
                   transport: Callable = _transport,
                   signer: Callable = _sign_app_jwt) -> dict:
    env = dict(os.environ if env is None else env)
    if not _KEY.fullmatch(project_key):
        raise VpsGitHubAppUnavailable("invalid project key")
    if env.get("GITHUB_ACTIONS", "").strip().lower() == "true":
        raise VpsGitHubAppUnavailable("must not run in GitHub Actions")
    url = str(env.get("SUPABASE_URL") or "").rstrip("/")
    parsed = parse.urlsplit(url)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username
            or parsed.password or parsed.query or parsed.fragment or parsed.path
            or parsed.port not in (None, 443)):
        raise VpsGitHubAppUnavailable("control plane origin invalid")
    secret = env.get("SUPABASE_SECRET_KEY") or ""
    if not secret.startswith("sb_secret_"):
        raise VpsGitHubAppUnavailable("privileged key unavailable")
    headers = {"apikey": secret, "Accept": "application/json"}

    def control(path: str, body: bytes | None = None):
        h = dict(headers)
        if body is not None:
            h["Content-Type"] = "application/json"
        status, value = transport("POST" if body is not None else "GET",
                                  url + "/rest/v1/" + path, h, body)
        if status not in (200, 201):
            raise VpsGitHubAppUnavailable("control plane refused")
        return value

    rows = control("factory_projects?select=id,project_key,repository"
                   "&project_key=eq." + parse.quote(project_key, safe="")
                   + "&is_active=eq.true&limit=1")
    if not isinstance(rows, list) or len(rows) != 1:
        raise VpsGitHubAppUnavailable("project unavailable")
    project_id, repository = rows[0].get("id"), str(rows[0].get("repository") or "")
    if (not isinstance(project_id, str) or not re.fullmatch(r"[0-9a-f-]{36}", project_id)
            or not _REPO.fullmatch(repository)):
        raise VpsGitHubAppUnavailable("project binding invalid")
    name = repository.split("/")[1]

    credential = control("rpc/factory_get_github_app_credentials", b"{}")
    if not isinstance(credential, dict):
        raise VpsGitHubAppUnavailable("GitHub App credential unavailable")
    app_id, pem = credential.get("app_id"), credential.get("private_key")
    if not str(app_id).isdigit() or int(app_id) <= 0 or not isinstance(pem, str):
        raise VpsGitHubAppUnavailable("GitHub App credential invalid")
    try:
        app_jwt = signer(int(app_id), pem)
    except Exception:
        raise VpsGitHubAppUnavailable("GitHub App signing failed") from None
    del pem, credential

    def github(method: str, path: str, token: str, body: bytes | None = None):
        h = {"Accept": "application/vnd.github+json", "Authorization": "Bearer " + token,
             "X-GitHub-Api-Version": "2022-11-28"}
        if body is not None:
            h["Content-Type"] = "application/json"
        return transport(method, "https://api.github.com" + path, h, body)

    def probe(path: str, token: str):
        try:
            status, body = github("GET", path, token)
        except VpsGitHubAppUnavailable:
            return "missing", None
        return ("verified" if status == 200 else "missing"), body

    status, installation = github("GET", f"/repos/{repository}/installation", app_jwt)
    installation_id = (installation or {}).get("id") if status == 200 else None
    if type(installation_id) is not int or installation_id <= 0:
        raise VpsGitHubAppUnavailable("GitHub App is not installed for this repository")
    status, issued = github(
        "POST", f"/app/installations/{installation_id}/access_tokens", app_jwt,
        json.dumps({"repositories": [name], "permissions": _APP_PERMISSIONS},
                   separators=(",", ":")).encode())
    token = (issued or {}).get("token") if status == 201 else None
    if not isinstance(token, str) or not 24 <= len(token) <= 8192:
        raise VpsGitHubAppUnavailable("installation token was not issued")
    granted = issued.get("permissions") if isinstance(issued.get("permissions"), dict) else {}

    meta_state, meta = probe(f"/repos/{repository}", token)
    meta = meta if isinstance(meta, dict) else {}
    repository_id = meta.get("id") if type(meta.get("id")) is int else None
    branch = str(meta.get("default_branch") or "main")
    contents, _ = probe(f"/repos/{repository}/contents?ref={parse.quote(branch)}&per_page=1", token)
    issues, _ = probe(f"/repos/{repository}/issues?state=open&per_page=1", token)
    pulls, _ = probe(f"/repos/{repository}/pulls?state=open&per_page=1", token)
    actions, _ = probe(f"/repos/{repository}/actions/runs?per_page=1", token)
    ref_state, ref = probe(f"/repos/{repository}/git/ref/heads/{parse.quote(branch)}", token)
    sha = str(((ref or {}).get("object") or {}).get("sha") or "") if ref_state == "verified" else ""
    statuses = checks = "missing"
    if re.fullmatch(r"[0-9a-f]{40}", sha):
        statuses, _ = probe(f"/repos/{repository}/commits/{sha}/status", token)
        checks, _ = probe(f"/repos/{repository}/commits/{sha}/check-runs?per_page=100", token)

    def writes(key: str) -> str:
        return "verified" if granted.get(key) in ("write", "admin") else "missing"

    observed = {
        "metadata_read": meta_state, "contents_read": contents, "issues_read": issues,
        "pull_requests_read": pulls, "actions_read": actions,
        "commit_statuses_read": statuses, "checks_read": checks,
        "ci_evidence_read": "verified" if checks == "verified" or (
            actions == "verified" and statuses == "verified") else "missing",
        "contents_write": writes("contents"), "issues_write": writes("issues"),
        "pull_requests_write": writes("pull_requests"),
    }
    missing = [k for k, needed in _REQUIRED.items() if needed and observed[k] != "verified"]
    result_status = "blocked" if missing or repository_id is None else "ready"
    error_text = ("Missing GitHub App capabilities: " + ", ".join(missing)) if missing else (
        None if repository_id is not None else "Repository identity unavailable")
    control("rpc/factory_record_project_github_access", json.dumps({
        "p_project_id": project_id, "p_repository": repository, "p_auth_mode": "github_app",
        "p_required_capabilities": _REQUIRED, "p_observed_capabilities": observed,
        "p_status": result_status, "p_last_error": error_text,
        "p_evidence": {"source": "github_app_installation_token",
                       "installation_token_persisted": False,
                       "installation_token_expires_at": issued.get("expires_at"),
                       "repository_selection": issued.get("repository_selection"),
                       "default_branch": branch, "verified_by": "vps_python_verifier"},
        "p_installation_id": installation_id, "p_repository_id": repository_id,
    }, separators=(",", ":")).encode())
    return {"project_key": project_key, "repository": repository, "status": result_status,
            "installation_id": installation_id, "repository_id": repository_id,
            "observed_capabilities": observed, "token_persisted": False}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project-key", required=True)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(verify_project(args.project_key), ensure_ascii=False))
    except VpsGitHubAppUnavailable as exc:
        print(json.dumps({"status": "failed", "reason": str(exc)}))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

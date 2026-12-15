"""Deterministic auto-merge for the Factory's own low-risk pull requests.

Runs from the default branch (workflow_run), reads the PR only through the REST
API and never checks out or executes candidate code. A PR is merged only when
EVERY rule below holds on the exact head SHA; any doubt means "not eligible"
and the PR stays for the owner. The rules are code, not a model decision.

Never eligible (owner authorization stays required): anything under .github/,
scripts/, supabase/, src/, deploy/ or apps/, security pins, and any file not
named by LOW_RISK below.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any, Callable
from urllib import request

API = "https://api.github.com"
REQUIRED_CHECKS = ("test", "factory-acceptance")
MAX_FILES = 20
LOW_RISK_EXACT_ADDITIVE = ("tests/test_resident_agent_planner.py",)
LOW_RISK_PREFIXES = ("docs/option-c/backlog/", "docs/option-c/envelopes/")
LOW_RISK_DOCS = re.compile(r"^docs/[A-Za-z0-9_./-]+\.md$")
NEVER_PREFIXES = (".github/", "scripts/", "supabase/", "src/", "deploy/", "apps/", ".factory/")
BRANCH_RE = re.compile(r"^claude/[A-Za-z0-9._/-]+$")


def file_problem(f: dict[str, Any]) -> str | None:
    name = f.get("filename", "")
    if f.get("previous_filename") or f.get("status") in ("removed", "renamed"):
        return f"{name}: removed_or_renamed"
    if ".." in name or name.startswith("/") or name.startswith(NEVER_PREFIXES):
        return f"{name}: protected_path"
    if name.startswith(LOW_RISK_PREFIXES) and name.endswith(".json"):
        return None
    if LOW_RISK_DOCS.match(name) and not name.startswith("docs/option-c-bootstrap/"):
        return None
    if name in LOW_RISK_EXACT_ADDITIVE:
        patch = f.get("patch")
        if patch is None:
            return f"{name}: no_patch"
        if any(ln.startswith("-") and not ln.startswith("---") for ln in patch.splitlines()):
            return f"{name}: not_additive"
        return None
    return f"{name}: not_in_low_risk_set"


def evaluate(pr: dict[str, Any], files: list[dict[str, Any]], checks: list[dict[str, Any]],
             head_sha: str) -> list[str]:
    """Return the blocking reasons; an empty list means eligible."""
    why: list[str] = []
    if pr.get("state") != "open" or pr.get("draft"):
        why.append("not_open_or_draft")
    if (pr.get("base") or {}).get("ref") != "main":
        why.append("base_not_main")
    head = pr.get("head") or {}
    if head.get("sha") != head_sha:
        why.append("head_sha_moved")
    if (head.get("repo") or {}).get("full_name") != (pr.get("base") or {}).get("repo", {}).get("full_name"):
        why.append("fork")
    if not BRANCH_RE.match(head.get("ref", "")):
        why.append("branch_not_claude")
    if not files or len(files) > MAX_FILES:
        why.append("file_count")
    why += [p for p in (file_problem(f) for f in files) if p]
    by_name = {c.get("name"): c for c in checks if c.get("head_sha", head_sha) == head_sha}
    for name in REQUIRED_CHECKS:
        if (by_name.get(name) or {}).get("conclusion") != "success":
            why.append(f"check_not_green:{name}")
    for c in checks:
        if c.get("conclusion") in ("failure", "cancelled", "timed_out", "action_required"):
            why.append(f"check_failed:{c.get('name')}")
    return why


def _gh(token: str, method: str, path: str, payload: dict | None = None) -> Any:
    req = request.Request(API + path, method=method,
                          data=None if payload is None else json.dumps(payload).encode(),
                          headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                                   "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json"})
    with request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
    return json.loads(raw) if raw else {}


def run(*, repo: str, pr_number: int, head_sha: str, token: str,
        gh: Callable[..., Any] = _gh) -> dict[str, Any]:
    pr = gh(token, "GET", f"/repos/{repo}/pulls/{pr_number}")
    files = gh(token, "GET", f"/repos/{repo}/pulls/{pr_number}/files?per_page=100")
    runs = gh(token, "GET", f"/repos/{repo}/commits/{head_sha}/check-runs?per_page=100")
    why = evaluate(pr, files, runs.get("check_runs", []), head_sha)
    if why:
        return {"status": "not_eligible", "reasons": why}
    gh(token, "PUT", f"/repos/{repo}/pulls/{pr_number}/merge",
       {"sha": head_sha, "merge_method": "squash"})
    return {"status": "merged", "pr": pr_number, "sha": head_sha}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--pr", type=int, required=True)
    ap.add_argument("--head-sha", required=True)
    a = ap.parse_args(argv)
    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        print(json.dumps({"status": "no_token"}))
        return 1
    out = run(repo=a.repo, pr_number=a.pr, head_sha=a.head_sha, token=token)
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())

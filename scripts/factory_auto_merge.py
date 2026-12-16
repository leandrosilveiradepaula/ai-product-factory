"""Autonomous merge for the Factory's own pull requests (D1 governance).

Runs from the default branch (workflow_run), reads the PR only through the REST
API and never checks out or executes candidate code. Two classes, both need the
exact head green on `test` and `factory-acceptance`:

* low_risk: only backlog/envelope data, docs and additive planner tests; decided
  by deterministic rules alone.
* reviewed: any other change, merged only with a `governance-review` success
  attestation from the independent AI reviewer (github-actions app) bound to the
  exact head SHA, the current rubric version and the recomputed diff digest, and
  with no deterministic invariant violation.

Outside any attestation (docs/option-c-bootstrap/D1-AUTONOMOUS-GOVERNANCE.md:
"Segredos, migrações e deploy continuam fora de qualquer atestado"): migrations,
deploy/, secret-like text. Owner switch: "enabled" in scripts/factory_auto_merge.json,
read from the default branch, so a PR cannot change the rules that decide its own merge.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import time
import os
import re
import sys
from typing import Any, Callable
from urllib import error, request
import sys as _sys
_sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

API = "https://api.github.com"
REQUIRED_CHECKS = ("test", "factory-acceptance")
REQUIRED_APP_ID = 15368  # the integration the repository ruleset requires for these checks (GitHub Actions)
MAX_FILES = 20
LOW_RISK_EXACT_ADDITIVE = ("tests/test_resident_agent_planner.py",)
LOW_RISK_PREFIXES = ("docs/option-c/backlog/", "docs/option-c/envelopes/")
LOW_RISK_DOCS = re.compile(r"^docs/[A-Za-z0-9_./-]+\.md$")
# Reviewed class never covers these (D1: secrets, migrations and deploy stay outside any attestation).
OUTSIDE_ATTESTATION_PREFIXES = ("supabase/migrations/", "deploy/")
# Low-risk class never covers these (they go through the reviewed class).
NEVER_PREFIXES = (".github/", "scripts/", "supabase/", "src/", "deploy/", "apps/", ".factory/")
ATTESTATION = "governance-review"
CONFIG = pathlib.Path(__file__).with_name("factory_auto_merge.json")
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


def latest_per_name(checks: list[dict[str, Any]], head_sha: str | None = None) -> list[dict[str, Any]]:
    """Only the newest run of each (check name, producing app) on the exact head counts: a run superseded by a
    newer one of the same check (concurrency cancel, re-run) must not block, and must not hide a newer failure.
    A same-named check from another app is a different key, so it can never mask a failure."""
    newest: dict[tuple[str, str], dict[str, Any]] = {}
    for c in checks:
        if head_sha is not None and c.get("head_sha", head_sha) != head_sha:
            continue
        key = (str(c.get("name")), str((c.get("app") or {}).get("id") or (c.get("app") or {}).get("slug") or ""))
        if key not in newest or int(c.get("id") or 0) >= int(newest[key].get("id") or 0):
            newest[key] = c
    return list(newest.values())


def common_problems(pr: dict[str, Any], files: list[dict[str, Any]], checks: list[dict[str, Any]],
                    head_sha: str) -> list[str]:
    why: list[str] = []
    checks = latest_per_name(checks, head_sha)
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
    by_name = {c.get("name"): c for c in checks if (c.get("app") or {}).get("id") == REQUIRED_APP_ID}
    for name in REQUIRED_CHECKS:
        if (by_name.get(name) or {}).get("conclusion") != "success":
            why.append(f"check_not_green:{name}")
    for c in checks:
        if c.get("name", "").startswith("governance-review"):
            continue  # the reviewer's own verdict is judged by attest_problems, not as CI
        if c.get("conclusion") in ("failure", "cancelled", "timed_out", "action_required"):
            why.append(f"check_failed:{c.get('name')}")
    return why


def attest_problems(files: list[dict[str, Any]], checks: list[dict[str, Any]], head_sha: str) -> list[str]:
    """Verify the AI reviewer's attestation for the reviewed class. Empty list = attested."""
    import governance_review as gr  # same directory; imported lazily to keep low-risk path independent

    why = [f"{f.get('filename')}: outside_attestation" for f in files
           if str(f.get("filename", "")).startswith(OUTSIDE_ATTESTATION_PREFIXES)]
    why += [f"invariant:{v}" for v in gr.invariant_violations(files)]
    runs = [c for c in checks if c.get("name") == ATTESTATION and c.get("head_sha", head_sha) == head_sha
            and ((c.get("app") or {}).get("slug") == "github-actions")]
    if not runs:
        return why + ["attestation_missing"]
    run_ = max(runs, key=lambda c: str(c.get("completed_at") or ""))
    if run_.get("conclusion") != "success":
        return why + ["attestation_not_approve"]
    summary = str((run_.get("output") or {}).get("summary") or "")
    try:
        body = json.loads(summary.strip().removeprefix("```json").removesuffix("```").strip())
    except ValueError:
        return why + ["attestation_unreadable"]
    if body.get("head_sha") != head_sha:
        why.append("attestation_head_mismatch")
    if body.get("diff_digest") != gr.build_digest(head_sha, files):
        why.append("attestation_digest_mismatch")
    if body.get("rubric_version") != gr.RUBRIC_VERSION:
        why.append("attestation_rubric_outdated")
    if not (body.get("would_approve") is True and body.get("verdict") == "approve" and not body.get("violations")):
        why.append("attestation_not_approve")
    return why


def evaluate(pr: dict[str, Any], files: list[dict[str, Any]], checks: list[dict[str, Any]],
             head_sha: str) -> tuple[str | None, list[str]]:
    """Return (class, blocking reasons). class is None unless the reasons are empty."""
    why = common_problems(pr, files, checks, head_sha)
    if why:
        return None, why
    if not [p for p in (file_problem(f) for f in files) if p]:
        return "low_risk", []
    problems = attest_problems(files, checks, head_sha)
    return ("reviewed", []) if not problems else (None, problems)


def enabled(config: pathlib.Path = CONFIG) -> bool:
    try:
        return json.loads(config.read_text(encoding="utf-8")).get("enabled") is True
    except (OSError, ValueError):
        return False


def _gh(token: str, method: str, path: str, payload: dict | None = None) -> Any:
    req = request.Request(API + path, method=method,
                          data=None if payload is None else json.dumps(payload).encode(),
                          headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                                   "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json"})
    with request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
    return json.loads(raw) if raw else {}


GENERATED_BACKLOG = "src/ai_product_factory/generated_backlog/agente-financeiro.json"


def wake_planner(repo: str, files: list[dict[str, Any]], token: str, gh: Callable[..., Any]) -> dict[str, Any]:
    """New Factory-generated backlog items just landed: a merge by GITHUB_TOKEN triggers no workflow, so wake the
    planner explicitly (best effort; the hourly planner run is the safety net)."""
    if not any(f.get("filename") == GENERATED_BACKLOG for f in files):
        return {}
    try:
        gh(token, "POST", f"/repos/{repo}/actions/workflows/resident-planner.yml/dispatches", {"ref": "main"})
        return {"planner_woken": True}
    except OSError:
        return {"planner_woken": False}


WAIT_ATTEMPTS = 12
WAIT_SECONDS = 20


def run(*, repo: str, pr_number: int, head_sha: str, token: str,
        gh: Callable[..., Any] = _gh, sleep: Callable[[float], None] = time.sleep,
        attempts: int = WAIT_ATTEMPTS) -> dict[str, Any]:
    """Evaluate and merge. The independent reviewer starts when CI finishes, so when the ONLY thing missing is
    its attestation, wait for it (bounded) instead of giving up and leaving the PR with no later trigger."""
    result: dict[str, Any] = {"status": "not_eligible", "reasons": ["not_evaluated"]}
    for attempt in range(max(1, attempts)):
        pr = gh(token, "GET", f"/repos/{repo}/pulls/{pr_number}")
        files = gh(token, "GET", f"/repos/{repo}/pulls/{pr_number}/files?per_page=100")
        runs = gh(token, "GET", f"/repos/{repo}/commits/{head_sha}/check-runs?per_page=100")
        klass, why = evaluate(pr, files, runs.get("check_runs", []), head_sha)
        if klass is not None:
            gh(token, "PUT", f"/repos/{repo}/pulls/{pr_number}/merge", {"sha": head_sha, "merge_method": "squash"})
            note = wake_planner(repo, files, token, gh)
            return {"status": "merged", "class": klass, "pr": pr_number, "sha": head_sha, **note}
        result = {"status": "not_eligible", "reasons": why}
        if why != ["attestation_missing"] or attempt == attempts - 1:
            return result
        sleep(WAIT_SECONDS)
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--pr", type=int, required=True)
    ap.add_argument("--head-sha", required=True)
    a = ap.parse_args(argv)
    if not enabled():
        print(json.dumps({"status": "disabled_by_owner"}))
        return 0
    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        print(json.dumps({"status": "no_token"}))
        return 1
    out = run(repo=a.repo, pr_number=a.pr, head_sha=a.head_sha, token=token)
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())

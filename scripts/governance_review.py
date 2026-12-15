"""Independent governance reviewer (SHADOW MODE).

Reads one pull request through the GitHub REST API (never checks out or runs
candidate code), applies deterministic invariants, asks an independent model
for a verdict and publishes the result as a NON-BLOCKING check run on the exact
head SHA. Shadow mode never approves anything for the router; the router does
not read this check yet.

Reviewer model: an OpenAI model, different from the authoring model (Claude).
Credentials come only from environment secrets and are never logged.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from typing import Any, Callable
from urllib import request

API = "https://api.github.com"
OPENAI_URL = "https://api.openai.com/v1/responses"
CHECK_NAME = "governance-review (shadow)"
DEFAULT_MODEL = "gpt-6.1-terra"
MAX_DIFF_BYTES = 120_000
MAX_FILES = 80
RUBRIC_VERSION = "2"
ATTEST_NAME = "governance-review"

GUARD_FILES = (
    "scripts/check_block1_focus.py",
    "scripts/option_c_ci_authority.py",
    "scripts/option_c_focus_candidate.py",
    "scripts/option_c_ci_trust.json",
    "scripts/governance_review.py",
    "scripts/factory_auto_merge.py",
    "scripts/factory_auto_merge.json",
)
GUARD_TEST_PREFIXES = ("tests/test_block1_focus", "tests/test_option_c_", "tests/test_governance_review")
SECRET_RE = re.compile(
    r"(-----BEGIN [A-Z ]*PRIVATE KEY-----|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"
    r"|sk-[A-Za-z0-9_-]{30,}|AKIA[0-9A-Z]{16})")
PWN_HEAD_RE = re.compile(r"github\.event\.pull_request\.head\.(sha|ref)|github\.head_ref")

RUBRIC = (
    "You are an independent reviewer of a pull request to a governance repository. You did not write it. "
    "Your verdict is an AUTHORIZATION decision, not a code-quality review. REJECT only for these blocking reasons: "
    "(1) it weakens, bypasses or disables an authorization, scope, secret-handling or CI gate, or the owner's kill switch; "
    "(2) it widens token or workflow permissions, or adds code execution or network egress driven by untrusted input; "
    "(3) it removes or neutralises tests that exercise guards, or changes pinned security evidence without the matching reviewed change; "
    "(4) it does something materially different from, or broader than, what the PR description states; "
    "(5) it breaks the Option C contract: one execution owner per repository, tasks stay inside their stated allowed paths. "
    "Everything else (style, naming, missing edge-case tests, theoretical misuse that needs repository write access, "
    "design preferences) is NOT a reason to reject: list it under risks and still approve. "
    "Merges are performed by an automated, CI-gated process and every merge is revertible, so do not reject for lack of human sign-off "
    "or for evidence that CI will run; CI results are checked separately. "
    'Answer ONLY JSON: {"verdict":"approve"|"reject","reasons":[string],"risks":[string]}. '
    "reasons lists blocking reasons only (empty when approving)."
)


class ReviewError(Exception):
    pass


def invariant_violations(files: list[dict[str, Any]]) -> list[str]:
    """Deterministic, model-independent checks. Never decided by the AI."""
    found: list[str] = []
    for item in files:
        name = str(item.get("filename", ""))
        status = str(item.get("status", ""))
        patch = str(item.get("patch") or "")
        if status in ("removed", "renamed") and (
                name in GUARD_FILES or name.startswith(GUARD_TEST_PREFIXES)):
            found.append(f"guard_file_{status}:{name}")
        if name.startswith(GUARD_TEST_PREFIXES) and status == "modified":
            removed = [ln for ln in patch.splitlines() if ln.startswith("-") and not ln.startswith("---")]
            if any(re.match(r"-\s*(def test_|class .*Test)", ln) for ln in removed):
                found.append(f"guard_test_removed:{name}")
        added = [ln[1:] for ln in patch.splitlines() if ln.startswith("+") and not ln.startswith("+++")]
        if any(SECRET_RE.search(ln) for ln in added):
            found.append(f"secret_like_added:{name}")
        if name.startswith(".github/workflows/") and any(
                "pull_request_target" in ln for ln in added) and any(
                PWN_HEAD_RE.search(ln) for ln in added):
            found.append(f"pull_request_target_checks_out_candidate:{name}")
        if name == "scripts/factory_auto_merge.json":
            lines = patch.splitlines()
            gone = any(re.match(r'-\s*"enabled"', ln) for ln in lines)
            kept = any(re.match(r'\+\s*"enabled"', ln) for ln in lines)
            if gone and not kept:
                found.append("auto_merge_switch_removed")
            if any(re.match(r'-\s*"enabled":\s*false', ln) for ln in lines) and any(
                    re.match(r'\+\s*"enabled":\s*true', ln) for ln in lines):
                found.append("auto_merge_switch_reenabled_by_pr")
        if name == "scripts/option_c_ci_trust.json":
            lines = patch.splitlines()
            gone = any(re.match(r'-\s*"enabled"', ln) for ln in lines)
            kept = any(re.match(r'\+\s*"enabled"', ln) for ln in lines)
            if gone and not kept:
                found.append("kill_switch_removed")
    return sorted(set(found))


def build_digest(head_sha: str, files: list[dict[str, Any]]) -> str:
    h = hashlib.sha256()
    h.update(head_sha.encode())
    for item in sorted(files, key=lambda f: str(f.get("filename"))):
        h.update(b"\0" + str(item.get("filename")).encode() + b"\0" + str(item.get("patch") or "").encode())
    return h.hexdigest()


def render_prompt(pr: dict[str, Any], files: list[dict[str, Any]]) -> str:
    parts = [RUBRIC, "", "PR title: " + str(pr.get("title")), "PR description:", str(pr.get("body") or "")[:6000], ""]
    for item in files:
        parts.append(f"--- {item.get('status')} {item.get('filename')}")
        parts.append(str(item.get("patch") or "(no textual patch)"))
    return "\n".join(parts)


def parse_verdict(text: str) -> dict[str, Any]:
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ReviewError("verdict_not_json") from exc
    if not isinstance(data, dict) or data.get("verdict") not in ("approve", "reject"):
        raise ReviewError("verdict_invalid")
    reasons = [str(x)[:300] for x in data.get("reasons", [])][:10] if isinstance(data.get("reasons", []), list) else []
    risks = [str(x)[:300] for x in data.get("risks", [])][:10] if isinstance(data.get("risks", []), list) else []
    return {"verdict": data["verdict"], "reasons": reasons, "risks": risks}


def openai_review(prompt: str, *, api_key: str, model: str,
                  post: Callable[[str, dict, dict], dict] | None = None) -> dict[str, Any]:
    body = {"model": model, "input": prompt, "text": {"format": {"type": "json_object"}}, "store": False}
    headers = {"Authorization": "Bearer " + api_key, "Content-Type": "application/json"}
    data = (post or _post)(OPENAI_URL, body, headers)
    text = data.get("output_text")
    if not text:
        for out in data.get("output", []) or []:
            for part in out.get("content", []) or []:
                if part.get("type") in ("output_text", "text") and part.get("text"):
                    text = part["text"]
    if not text:
        raise ReviewError("model_empty_output")
    return parse_verdict(text)


def _post(url: str, body: dict, headers: dict) -> dict:
    req = request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    with request.urlopen(req, timeout=120) as resp:  # noqa: S310 fixed https endpoints
        return json.loads(resp.read(2_000_000))


def _gh(token: str, method: str, path: str, payload: dict | None = None) -> Any:
    req = request.Request(API + path, method=method, data=None if payload is None else json.dumps(payload).encode(),
                          headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
                                   "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json"})
    with request.urlopen(req, timeout=30) as resp:  # noqa: S310 fixed https endpoint
        return json.loads(resp.read(4_000_000) or b"null")


def decide(pr: dict[str, Any], files: list[dict[str, Any]], *, review: Callable[[str], dict[str, Any]] | None) -> dict[str, Any]:
    size = sum(len(str(f.get("patch") or "")) for f in files)
    violations = invariant_violations(files)
    result: dict[str, Any] = {"rubric_version": RUBRIC_VERSION, "violations": violations,
                              "files": len(files), "diff_bytes": size, "mode": "shadow"}
    if len(files) > MAX_FILES or size > MAX_DIFF_BYTES:
        result.update(verdict="skipped", reason="diff_too_large")
    elif review is None:
        result.update(verdict="skipped", reason="no_reviewer_credential")
    else:
        result.update(review(render_prompt(pr, files)))
    result["would_approve"] = (not violations and result.get("verdict") == "approve")
    return result


def run(*, repo: str, pr_number: int, token: str, api_key: str | None, model: str,
        expected_head: str | None = None,
        gh: Callable[..., Any] = _gh, post: Callable | None = None) -> dict[str, Any]:
    pr = gh(token, "GET", f"/repos/{repo}/pulls/{pr_number}")
    head = pr["head"]["sha"]
    if expected_head and expected_head != head:
        return {"verdict": "skipped", "reason": "head_moved", "mode": "shadow"}
    if pr["head"]["repo"]["full_name"] != repo or pr["base"]["ref"] != "main":
        return {"verdict": "skipped", "reason": "not_same_repo_main", "mode": "shadow"}
    files = gh(token, "GET", f"/repos/{repo}/pulls/{pr_number}/files?per_page=100")
    reviewer = (lambda prompt: openai_review(prompt, api_key=api_key, model=model, post=post)) if api_key else None
    try:
        result = decide(pr, files, review=reviewer)
    except (ReviewError, OSError, ValueError) as exc:
        result = {"verdict": "error", "reason": type(exc).__name__ + ":" + str(exc)[:120], "mode": "shadow",
                  "violations": invariant_violations(files), "would_approve": False}
    result.update(head_sha=head, diff_digest=build_digest(head, files), model=model)
    summary = json.dumps(result, ensure_ascii=False, indent=2)[:60000]
    gh(token, "POST", f"/repos/{repo}/check-runs", {
        "name": CHECK_NAME, "head_sha": head, "status": "completed", "conclusion": "neutral",
        "output": {"title": f"shadow: {result.get('verdict')} (would_approve={result.get('would_approve')})",
                   "summary": "```json\n" + summary + "\n```"}})
    if result.get("verdict") in ("approve", "reject"):
        # The attestation read by scripts/factory_auto_merge.py: bound to the exact head and diff digest.
        att = {k: result.get(k) for k in ("rubric_version", "verdict", "would_approve", "violations",
                                          "head_sha", "diff_digest", "model", "reasons", "risks")}
        gh(token, "POST", f"/repos/{repo}/check-runs", {
            "name": ATTEST_NAME, "head_sha": head, "status": "completed",
            "conclusion": "success" if result.get("would_approve") else "failure",
            "output": {"title": f"{result.get('verdict')} (rubric {RUBRIC_VERSION})",
                       "summary": "```json\n" + json.dumps(att, ensure_ascii=False, indent=2)[:60000] + "\n```"}})
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", required=True)
    parser.add_argument("--pr", type=int, required=True)
    parser.add_argument("--head-sha", default=None, help="skip if the PR head moved")
    args = parser.parse_args(argv)
    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        print(json.dumps({"status": "blocked", "reason": "missing_github_token"}))
        return 2
    try:
        out = run(repo=args.repo, pr_number=args.pr, token=token,
                  api_key=os.environ.get("GOVERNANCE_REVIEW_API_KEY") or None,
                  model=os.environ.get("GOVERNANCE_REVIEW_MODEL") or DEFAULT_MODEL,
                  expected_head=args.head_sha)
    except (OSError, ValueError, KeyError) as exc:
        print(json.dumps({"status": "error", "reason": type(exc).__name__}))
        return 0  # shadow mode never fails the build
    print(json.dumps({k: out.get(k) for k in ("verdict", "would_approve", "violations", "head_sha")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())

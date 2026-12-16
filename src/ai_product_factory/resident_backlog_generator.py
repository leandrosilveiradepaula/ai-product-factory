"""The Factory writes its own next backlog items (no person chooses product tasks).

When every task of a resident agent's backlog has finished (integrated, or ended without a
candidate) the generator reads the product spec (the target repository README, the requirements
reference of the backlog), asks an independent model for a few small next tasks and validates
the answer with deterministic code. The model only proposes: title, objective, acceptance
criteria and the files the task may touch. Everything that grants authority is written by this
code, never by the model: task ids, dependency chain, priority, risk class, protected paths and
out-of-scope list. Paths must already exist in the target repository (or be new tests under
tests/) and must lie in an allowed product area; CI, scripts, migrations, workflows and
dependency manifests are never reachable. The result is a pull request that goes through the
normal independent governance review; nothing here merges anything.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any, Callable
from urllib import request

from .resident_agent_handoff import HandoffRejected, RestHandoffGitHub
from .resident_agent_planner import FAILED, _state_of, load_backlog

GENERATED_PATH = "src/ai_product_factory/generated_backlog/agente-financeiro.json"
BASE_BACKLOG = "docs/option-c/backlog/agente-financeiro.json"
OPENAI_URL = "https://api.openai.com/v1/responses"
DEFAULT_MODEL = "gpt-6.1-terra"
MAX_NEW = 3
MAX_TOTAL_GENERATED = 40
ALLOWED_PREFIXES = ("components/", "lib/", "tests/")
FORBIDDEN_FRAGMENTS = (".github", "scripts/", "migrations", "workflows", ".env", "package.json",
                       "package-lock", "node_modules", "..", "//")
PROTECTED = [".github/", "scripts/", "migrations/", "workflows/", ".env.example", "package.json",
             "package-lock.json"]
OUT_OF_SCOPE = ["Integração Watson/n8n", "Persistência no servidor", "Mudança de identidade ou tenant"]
SECRET_RE = re.compile(r"(-----BEGIN|gh[a-z]_[A-Za-z0-9]{20,}|github_pat_|sk-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{12,}"
                       r"|xox[a-z]-|eyJ[A-Za-z0-9_-]{20,}|://|www\.|[A-Za-z0-9+/_=-]{32,})", re.IGNORECASE)
# Free text from the model is plain prose only: letters (with accents), digits, spaces and basic punctuation.
_PROSE = re.compile(r"^[\w\s.,;:()/'\"%+!?&-]+$")


def _prose_ok(text: str) -> bool:
    return bool(_PROSE.match(text)) and not SECRET_RE.search(text)


_PATH = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_./-]{0,120}$")


class GenerationRejected(Exception):
    pass


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _words(text: str) -> set[str]:
    return {w for w in _norm(text).split() if len(w) > 3}


def too_similar(title: str, existing: list[str]) -> bool:
    mine = _words(title)
    for other in existing:
        theirs = _words(other)
        if _norm(title) == _norm(other) or (mine and theirs and len(mine & theirs) / len(mine | theirs) >= 0.6):
            return True
    return False


def next_ids(existing_ids: list[str], count: int) -> list[str]:
    last = max((int(i.split("-")[1]) for i in existing_ids if re.fullmatch(r"FIN-\d{3}", i)), default=0)
    return [f"FIN-{last + n + 1:03d}" for n in range(count)]


def validate_proposals(raw: Any, *, existing_items: list[dict[str, Any]], repo_files: set[str],
                       generated_so_far: int) -> list[dict[str, Any]]:
    """Return fully-formed, authority-stamped backlog items or raise GenerationRejected."""
    if generated_so_far >= MAX_TOTAL_GENERATED:
        raise GenerationRejected("generated_total_cap_reached")
    if not isinstance(raw, dict) or not isinstance(raw.get("items"), list):
        raise GenerationRejected("proposal_shape_invalid")
    proposals = raw["items"][:min(MAX_NEW, MAX_TOTAL_GENERATED - generated_so_far)]
    if not proposals:
        raise GenerationRejected("no_proposals")
    titles = [i["title"] for i in existing_items]
    ids = next_ids([i["task_id"] for i in existing_items], len(proposals))
    prev = existing_items[-1]["task_id"] if existing_items else None
    out: list[dict[str, Any]] = []
    for task_id, p in zip(ids, proposals):
        if not isinstance(p, dict) or set(p) - {"title", "objective", "acceptance_criteria", "allowed_paths"}:
            raise GenerationRejected("proposal_fields_invalid")
        title, objective = p.get("title"), p.get("objective")
        criteria, paths = p.get("acceptance_criteria"), p.get("allowed_paths")
        if (not isinstance(title, str) or not 8 <= len(title) <= 90 or not isinstance(objective, str)
                or not 20 <= len(objective) <= 400):
            raise GenerationRejected("title_or_objective_invalid")
        if (not isinstance(criteria, list) or not 2 <= len(criteria) <= 6
                or any(not isinstance(c, str) or not 5 <= len(c) <= 160 for c in criteria)):
            raise GenerationRejected("criteria_invalid")
        if not isinstance(paths, list) or not 1 <= len(paths) <= 6:
            raise GenerationRejected("paths_invalid")
        for text in [title, objective, *criteria]:
            if not isinstance(text, str) or not _prose_ok(text):
                raise GenerationRejected("text_not_plain_prose_or_secret_like")
        if any(not isinstance(x, str) or SECRET_RE.search(x.replace("/", " ").replace(".", " ")) for x in paths):
            raise GenerationRejected("secret_like_path")
        clean_paths: list[str] = []
        for path in paths:
            if (not isinstance(path, str) or not _PATH.match(path)
                    or any(f in path for f in FORBIDDEN_FRAGMENTS)
                    or not path.startswith(ALLOWED_PREFIXES)):
                raise GenerationRejected(f"path_not_allowed:{str(path)[:60]}")
            is_test_dir = path == "tests/" or (path.startswith("tests/") and path not in repo_files)
            if not (path in repo_files or is_test_dir):
                raise GenerationRejected(f"path_unknown:{path}")
            clean_paths.append(path)
        if not any(p_ in repo_files for p_ in clean_paths):
            raise GenerationRejected("no_existing_file_in_scope")
        if "tests/" not in clean_paths and not any(p_.startswith("tests/") for p_ in clean_paths):
            clean_paths.append("tests/")
        if too_similar(title, titles):
            raise GenerationRejected(f"duplicate_of_existing_task:{title[:60]}")
        titles.append(title)
        out.append({
            "task_id": task_id, "title": title.strip(), "objective": objective.strip(),
            "acceptance_criteria": [c.strip() for c in criteria],
            "priority": "p2", "risk_class": "low",
            "allowed_paths": clean_paths, "protected_paths": list(PROTECTED),
            "out_of_scope": list(OUT_OF_SCOPE), "dependencies": [prev] if prev else [],
        })
        prev = task_id
    return out


SOURCE_PREFIXES = ("components/", "lib/")
MAX_SOURCE_FILES = 24
MAX_SOURCE_CHARS = 3500


def read_sources(rest: Any, repo: str, files: list[str]) -> dict[str, str]:
    """Current text of the product's own source files, so the model can see what is already implemented."""
    import base64
    picked = sorted(f for f in files if f.startswith(SOURCE_PREFIXES) and f.endswith((".ts", ".tsx")))
    out: dict[str, str] = {}
    for path in picked[:MAX_SOURCE_FILES]:
        try:
            row = rest._call("GET", f"/repos/{repo}/contents/{path}", query={"ref": "main"})
            out[path] = base64.b64decode((row or {}).get("content") or "").decode("utf-8", "replace")[:MAX_SOURCE_CHARS]
        except (OSError, ValueError, HandoffRejected):
            continue
    return out


def build_prompt(readme: str, existing: list[dict[str, Any]], states: dict[str, str], files: list[str],
                 sources: dict[str, str] | None = None) -> str:
    done = "\n".join(f"- {i['task_id']} [{states.get(i['task_id'], '?')}] {i['title']}" for i in existing)
    tree = "\n".join(sorted(f for f in files if f.startswith(ALLOWED_PREFIXES))[:150])
    code = "\n".join(f"--- {path}\n{text}" for path, text in sorted((sources or {}).items()))
    return (
        "You plan the next small product tasks for an existing financial query web app, from its README (the product "
        "spec). Propose at most 3 NEW tasks that a coding agent can finish in one small pull request each. Rules: "
        "user-visible or developer-facing improvements only inside the app's own components and libraries; no "
        "dependency changes, no CI or scripts, no database migrations, no secrets, no integrations with external "
        "systems, no changes to authentication or tenancy. The Watson Orchestrate service no longer exists: the README "
        "still mentions it, so never propose work about Watson (its manual result mode, its embedded chat, its "
        "naming or branding); treat SQL execution as an opaque backend call. Do not repeat any task already listed. Each task must "
        "name only files from the list given (new test files under tests/ are fine). Read the current source code "
        "below first: never propose a criterion the code already satisfies, and every task must need a change to at "
        "least one source file under components/ or lib/ in addition to its test. Answer ONLY JSON: "
        '{"items":[{"title":string,"objective":string,"acceptance_criteria":[string],"allowed_paths":[string]}]}.\n\n'
        f"README (product spec):\n{readme[:12000]}\n\nTasks already created:\n{done}\n\nFiles you may name:\n{tree}\n"
        f"\nCurrent source code (what is already implemented):\n{code}\n")


def _post(url: str, body: dict, headers: dict) -> dict:
    req = request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    with request.urlopen(req, timeout=120) as resp:  # noqa: S310 fixed https endpoint
        return json.loads(resp.read(2_000_000))


def ask_model(prompt: str, *, api_key: str, model: str, post: Callable[[str, dict, dict], dict] | None = None) -> Any:
    body = {"model": model, "input": prompt, "text": {"format": {"type": "json_object"}}, "store": False}
    data = (post or _post)(OPENAI_URL, body, {"Authorization": "Bearer " + api_key, "Content-Type": "application/json"})
    text = data.get("output_text")
    if not text:
        for out in data.get("output", []) or []:
            for part in out.get("content", []) or []:
                if part.get("type") in ("output_text", "text") and part.get("text"):
                    text = part["text"]
    if not text:
        raise GenerationRejected("model_empty_output")
    try:
        return json.loads(text)
    except ValueError as exc:
        raise GenerationRejected("model_output_not_json") from exc


def all_finished(states: list[dict[str, Any]]) -> bool:
    return bool(states) and all(s["state"] == "integrated" or s["state"] in FAILED for s in states)


def run(*, backlog: dict[str, Any], generated: dict[str, Any], github: RestHandoffGitHub, rest: Any,
        api_key: str, model: str, post: Callable | None = None) -> dict[str, Any]:
    """Pure decision + proposal. Returns {status:...} and, when proposing, the new generated file content."""
    repo = backlog["repository"]
    if backlog.get("paused") is True:
        return {"status": "not_needed", "reason": "owner_pause_switch"}
    states = [_state_of(item, github) for item in backlog["items"]]
    if not all_finished(states):
        return {"status": "not_needed", "reason": "backlog_has_open_work"}
    readme_row = rest._call("GET", f"/repos/{repo}/readme")
    import base64
    readme = base64.b64decode(readme_row["content"]).decode("utf-8", "replace")
    tree = rest._call("GET", f"/repos/{repo}/git/trees/main", query={"recursive": "1"})
    files = [e["path"] for e in tree.get("tree", []) if e.get("type") == "blob"]
    sources = read_sources(rest, repo, files)
    prompt = build_prompt(readme, backlog["items"], {s["task_id"]: s["state"] for s in states}, files, sources)
    proposals = ask_model(prompt, api_key=api_key, model=model, post=post)
    items = validate_proposals(proposals, existing_items=backlog["items"], repo_files=set(files),
                               generated_so_far=len(generated["items"]))
    new_generated = {"schema": 1, "items": generated["items"] + items}
    return {"status": "proposed", "new_ids": [i["task_id"] for i in items], "generated": new_generated}


def merged_backlog(base: dict[str, Any], generated: dict[str, Any]) -> dict[str, Any]:
    """Base backlog plus generated items, as one validated backlog."""
    data = dict(base)
    data["items"] = list(base["items"]) + list(generated["items"])
    return load_backlog(data)


def load_generated(path: str) -> dict[str, Any]:
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return {"schema": 1, "items": []}
    if not isinstance(data, dict) or data.get("schema") != 1 or not isinstance(data.get("items"), list):
        raise HandoffRejected("generated_backlog_invalid")
    return data


PR_BODY = """## Backlog gerado pela Factory: {ids}

A Factory terminou todas as tarefas do backlog do Agente-Financeiro e escreveu as próximas a partir da especificação do produto (README). O modelo só propõe título, objetivo, critérios e arquivos; ids, dependências, risco, caminhos protegidos e fora de escopo são escritos por código. Caminhos limitados a `components/`, `lib/` e `tests/` e já existentes no repositório do produto.

Factory-Block: B2
Factory-Criteria: security/authn_authz, test_strategy/regression_gates
Factory-Intent: advance
Factory-Acceptance: Exact SHA CI test and factory-acceptance including the existing Supabase boundary suites must pass; the change only adds validated backlog data for the planner and no certification is asserted.
Factory-Scope: leandrosilveiradepaula/ai-product-factory
Factory-Cross-Repo: read-only
Factory-Human-Gates: human-review
"""


def _api(token: str, method: str, path: str, payload: dict | None = None) -> Any:
    req = request.Request("https://api.github.com" + path, method=method,
                          data=None if payload is None else json.dumps(payload).encode(),
                          headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
                                   "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json"})
    with request.urlopen(req, timeout=30) as resp:  # noqa: S310 fixed https endpoint
        raw = resp.read()
    return json.loads(raw) if raw else {}


def open_pr(*, token: str, repo: str, content: str, ids: list[str],
            api: Callable[..., Any] = _api, stamp: str = "") -> dict[str, Any]:
    """Branch from main, commit the generated file, open the PR. One open generation PR at a time."""
    import base64
    for page in range(1, 6):
        open_prs = api(token, "GET", f"/repos/{repo}/pulls?state=open&per_page=100&page={page}")
        if any(str((p.get("head") or {}).get("ref", "")).startswith("claude/backlog-gen-") for p in open_prs):
            return {"status": "not_needed", "reason": "generation_pr_already_open"}
        if len(open_prs) < 100:
            break
    base_sha = api(token, "GET", f"/repos/{repo}/git/ref/heads/main")["object"]["sha"]
    branch = f"claude/backlog-gen-{stamp or ids[0].lower()}"
    api(token, "POST", f"/repos/{repo}/git/refs", {"ref": f"refs/heads/{branch}", "sha": base_sha})
    current = api(token, "GET", f"/repos/{repo}/contents/{GENERATED_PATH}?ref=main")
    api(token, "PUT", f"/repos/{repo}/contents/{GENERATED_PATH}", {
        "message": f"feat(backlog): Factory gera {', '.join(ids)}", "branch": branch, "sha": current["sha"],
        "content": base64.b64encode(content.encode()).decode()})
    pr = api(token, "POST", f"/repos/{repo}/pulls", {
        "title": f"feat(backlog): Factory gera {', '.join(ids)} para o Agente-Financeiro", "head": branch,
        "base": "main", "body": PR_BODY.format(ids=", ".join(ids))})
    return {"status": "pr_opened", "pr": pr.get("number"), "branch": branch}


def wake_planner_when_merged(*, token: str, repo: str, pr_number: int, api: Callable[..., Any] = _api,
                             sleep: Callable[[float], None] | None = None, attempts: int = 36,
                             pause: float = 15.0) -> dict[str, Any]:
    """Merges done with the Actions token start no workflow, so the planner would only see the new items at its next
    hourly run. Wait (bounded) for the autonomous merge, then dispatch the planner with the same token
    (workflow_dispatch is an event the planner already accepts). Best effort: the hourly run is the safety net."""
    import time
    nap = sleep or time.sleep
    for attempt in range(attempts):
        try:
            if api(token, "GET", f"/repos/{repo}/pulls/{pr_number}").get("merged"):
                api(token, "POST", f"/repos/{repo}/actions/workflows/resident-planner.yml/dispatches", {"ref": "main"})
                return {"planner_woken": True}
            if api(token, "GET", f"/repos/{repo}/pulls/{pr_number}").get("state") == "closed":
                return {"planner_woken": False, "reason": "pr_closed_without_merge"}
        except OSError as exc:
            return {"planner_woken": False, "reason": type(exc).__name__ + ":" + str(exc)[:80]}
        if attempt < attempts - 1:
            nap(pause)
    return {"planner_woken": False, "reason": "not_merged_in_time"}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--backlog", default=BASE_BACKLOG)
    ap.add_argument("--generated", default=GENERATED_PATH)
    ap.add_argument("--out", required=True, help="write the new generated file here when proposing")
    ap.add_argument("--open-pr", action="store_true", help="open the pull request (needs FACTORY_GITHUB_TOKEN)")
    args = ap.parse_args(argv)
    api_key = os.environ.get("GOVERNANCE_REVIEW_API_KEY") or os.environ.get("OPENAI_API_KEY") or ""
    if not api_key:
        print(json.dumps({"status": "blocked", "reason": "no_model_credential"}))
        return 0
    try:
        with open(args.backlog, encoding="utf-8") as fh:
            base = load_backlog(json.load(fh))
        generated = load_generated(args.generated)
        backlog = merged_backlog(base, generated)
        github = RestHandoffGitHub(backlog["repository"])
        out = run(backlog=backlog, generated=generated, github=github, rest=github._rest, api_key=api_key,
                  model=os.environ.get("GOVERNANCE_REVIEW_MODEL") or DEFAULT_MODEL)
    except (GenerationRejected, HandoffRejected, OSError, ValueError, KeyError) as exc:
        print(json.dumps({"status": "rejected", "reason": f"{type(exc).__name__}:{str(exc)[:160]}"}))
        return 0
    if out["status"] == "proposed":
        text = json.dumps(out.pop("generated"), ensure_ascii=False, indent=2) + "\n"
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)
        if args.open_pr:
            token = os.environ.get("FACTORY_GITHUB_TOKEN", "")
            repo = os.environ.get("GITHUB_REPOSITORY", "")
            if not token or not repo:
                out = {"status": "blocked", "reason": "no_factory_token_or_repository"}
            else:
                try:
                    from datetime import datetime, timezone
                    out = {**out, **open_pr(token=token, repo=repo, content=text, ids=out["new_ids"],
                                            stamp=datetime.now(timezone.utc).strftime("%Y%m%d%H%M"))}
                    if out.get("status") == "pr_opened":
                        print(json.dumps(out, ensure_ascii=False), flush=True)
                        out = {**out, **wake_planner_when_merged(token=token, repo=repo, pr_number=int(out["pr"]))}
                except OSError as exc:
                    out = {"status": "pr_failed", "reason": type(exc).__name__ + ":" + str(exc)[:120]}
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

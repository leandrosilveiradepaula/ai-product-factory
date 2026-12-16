#!/usr/bin/env python3
"""Event-driven wake of the Factory planner when a resident agent finishes a task.

Runs on the VPS (systemd path unit watching the agent's state.json). It reads the
agent ledger, finds Factory task issues (key ``issue-<n>``) that newly reached a
terminal status (MERGED, NO_CHANGE, BLOCKED) and dispatches the Factory
``resident-planner`` workflow once. The planner decides what happens next (one task
in flight, dependencies, daily limit); this script claims no task, calls no model
and writes nothing but its own seen-file. NO_CHANGE and BLOCKED issue numbers are passed so the
planner can close those issues, which the agent itself never closes.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

REPOSITORY = "leandrosilveiradepaula/ai-product-factory"
WORKFLOW = "resident-planner.yml"
URL = f"https://api.github.com/repos/{REPOSITORY}/actions/workflows/{WORKFLOW}/dispatches"
TERMINAL = frozenset({"MERGED", "NO_CHANGE", "BLOCKED"})
_KEY = re.compile(r"^issue-\d{1,9}(?:-[0-9a-f]{4,64})?$")
DEFAULT_STATE = "/var/lib/infodive-agents/agente-financeiro/control/state.json"
DEFAULT_SEEN = "/var/lib/ai-product-factory/resident-notifier/seen.json"


def finished(state: object) -> dict[str, tuple[str, int]]:
    """Factory task issues (ledger keys ``issue-<n>[-<hash>]``) that reached a terminal status."""
    tasks = state.get("tasks") if isinstance(state, dict) else None
    if not isinstance(tasks, dict):
        return {}
    out: dict[str, tuple[str, int]] = {}
    for key, task in tasks.items():
        if not isinstance(key, str) or not _KEY.fullmatch(key) or not isinstance(task, dict):
            continue
        status, number = task.get("status"), task.get("issue")
        if status in TERMINAL and type(number) is int and 0 < number < 10**9:
            out[key] = (status, number)
    return out


def dispatch(token: str, closed_issues: list[int], opener: Callable = urllib.request.urlopen) -> str:
    if not token or "\n" in token or "\r" in token:
        return "missing_token"
    payload = {"ref": "main", "inputs": {"closed_issues": ",".join(str(n) for n in closed_issues)}}
    request = urllib.request.Request(
        URL, data=json.dumps(payload, separators=(",", ":")).encode(), method="POST",
        headers={"Accept": "application/vnd.github+json", "Authorization": "Bearer " + token.strip(),
                 "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json",
                 "User-Agent": "ai-product-factory-resident-notify/1.0"})
    try:
        with opener(request, timeout=15) as response:
            return "accepted" if response.status == 204 else "unexpected_response"
    except urllib.error.HTTPError as error:
        return "permission_denied" if error.code in (401, 403) else f"http_{error.code}"
    except (urllib.error.URLError, TimeoutError, OSError):
        return "transport_error"


def run(state_path: Path, seen_path: Path, token: str, opener: Callable = urllib.request.urlopen) -> dict:
    current = finished(json.loads(state_path.read_text(encoding="utf-8")))
    statuses = {k: v[0] for k, v in current.items()}
    if not seen_path.exists():
        _write(seen_path, statuses)  # first run: baseline history, never replay it
        return {"status": "baselined", "tasks": len(current)}
    seen = json.loads(seen_path.read_text(encoding="utf-8"))
    new = {k: v for k, v in statuses.items() if seen.get(k) != v}
    if not new:
        return {"status": "no_change"}
    closed = sorted(current[k][1] for k, v in new.items() if v in ("NO_CHANGE", "BLOCKED"))
    result = dispatch(token, closed, opener)
    if result == "accepted":
        _write(seen_path, {**seen, **new})
    return {"status": result, "new": sorted(new), "closed_issues": closed}


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def main() -> int:
    out = run(Path(os.environ.get("RESIDENT_STATE_PATH", DEFAULT_STATE)),
              Path(os.environ.get("RESIDENT_SEEN_PATH", DEFAULT_SEEN)),
              os.environ.get("FACTORY_VPS_GITHUB_TOKEN", ""))
    print(json.dumps(out))
    return 0 if out["status"] in ("baselined", "no_change", "accepted") else 1


if __name__ == "__main__":
    sys.exit(main())

"""Autonomous planner: the Factory chooses and dispatches the next product task.

Product intent lives in a Factory-owned backlog file (ordered items, each with
objective, acceptance criteria and path scope). On every run the planner reads
GitHub facts only (task issues, PRs, check runs, observed merges), keeps at
most ONE task in flight per agent, never re-dispatches a task that was closed
without merge (it is reported for attention), and opens the next ready item
through the existing handoff adapter. No person is asked per task.

Cost control stays with the agent's own budget guard; the planner adds a single
in-flight slot, a per-day dispatch limit and a stall report. Disabled unless
the handoff is enabled for the repository (FACTORY_RESIDENT_HANDOFF_*).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from .resident_agent_handoff import (
    HandoffGitHub, HandoffRejected, RestHandoffGitHub, TaskEnvelope, dispatch,
    enabled_targets, parse_issue_envelope, reconcile, task_marker,
)

IN_FLIGHT = frozenset({"queued", "validating", "repairing", "awaiting_merge", "uncertain"})
FAILED = frozenset({"candidate_closed", "closed_without_candidate"})
_TOP = {"schema", "project_key", "repository", "authorization_ref", "requirements_ref",
        "expiry_days", "stall_hours", "items"}
# max_dispatch_per_day is optional; absent means NO daily limit (owner decision 15/12).
# "paused": true is the owner's pause switch (decision 16/12): nothing new is dispatched or generated.
_OPTIONAL_TOP = {"no_change_ok", "max_dispatch_per_day", "paused"}
_ITEM = {"task_id", "title", "objective", "acceptance_criteria", "priority", "risk_class",
         "allowed_paths", "protected_paths", "out_of_scope", "dependencies"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def load_backlog(data: object) -> dict[str, Any]:
    if (not isinstance(data, dict) or not _TOP <= set(data) <= _TOP | _OPTIONAL_TOP
            or data["schema"] != 1):
        raise HandoffRejected("backlog_shape_invalid")
    for key, lo, hi in (("expiry_days", 1, 14), ("stall_hours", 1, 240)):
        if type(data[key]) is not int or not lo <= data[key] <= hi:
            raise HandoffRejected(f"backlog_{key}_invalid")
    if "max_dispatch_per_day" in data and (type(data["max_dispatch_per_day"]) is not int
                                           or not 1 <= data["max_dispatch_per_day"] <= 1000):
        raise HandoffRejected("backlog_max_dispatch_per_day_invalid")
    if "paused" in data and type(data["paused"]) is not bool:
        raise HandoffRejected("backlog_paused_invalid")
    items = data["items"]
    if not isinstance(items, list) or not 1 <= len(items) <= 50:
        raise HandoffRejected("backlog_items_invalid")
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict) or not set(item) <= _ITEM or "task_id" not in item:
            raise HandoffRejected("backlog_item_invalid")
        if item["task_id"] in seen:
            raise HandoffRejected("backlog_duplicate_task")
        seen.add(item["task_id"])
    for item in items:
        for dep in item.get("dependencies", []):
            if dep not in seen:
                raise HandoffRejected("backlog_unknown_dependency")
    no_change_ok = data.get("no_change_ok", [])
    if not isinstance(no_change_ok, list) or any(t not in seen for t in no_change_ok):
        raise HandoffRejected("backlog_no_change_ok_invalid")
    return data


def _dependency_met(task_id: str, by_id: dict[str, dict[str, Any]], backlog: dict[str, Any]) -> bool:
    """Integrated, or ended by the agent without a candidate (NO_CHANGE or BLOCKED, issue closed as not planned).

    Dependencies order the backlog; they do not carry content. A task the agent could not do must not stall the
    whole cycle, so it stays in needs_attention while its dependents proceed. A rejected candidate does not count.
    """
    return by_id[task_id]["state"] in ("integrated", "closed_without_candidate")


def close_no_change(backlog: dict[str, Any], github: RestHandoffGitHub, issue_numbers: list[int]) -> list[dict[str, Any]]:
    """Close, as not planned, Factory task issues the agent reported as NO_CHANGE.

    Only open issues carrying a valid envelope of this backlog and repository are
    closed; anything else is ignored. The agent itself never closes issues.
    """
    results: list[dict[str, Any]] = []
    known = {item["task_id"] for item in backlog["items"]}
    for number in sorted(set(issue_numbers))[:10]:
        issue = github._rest._call("GET", f"/repos/{github.repository}/issues/{number}")
        try:
            env = parse_issue_envelope((issue or {}).get("body") or "")
        except HandoffRejected:
            results.append({"issue": number, "closed": False, "reason": "no_envelope"})
            continue
        if ("pull_request" in (issue or {}) or issue.get("state") != "open"
                or env.task_id not in known or env.repository != backlog["repository"]):
            results.append({"issue": number, "closed": False, "reason": "not_eligible"})
            continue
        github._rest._call("PATCH", f"/repos/{github.repository}/issues/{number}",
                           payload={"state": "closed", "state_reason": "not_planned"})
        results.append({"issue": number, "closed": True, "task_id": env.task_id})
    return results


def _envelope(backlog: dict[str, Any], item: dict[str, Any], *, base_sha: str, now: datetime) -> TaskEnvelope:
    data = {
        "schema_version": 1, "project_key": backlog["project_key"], "repository": backlog["repository"],
        "requirements_ref": backlog["requirements_ref"], "authorization_ref": backlog["authorization_ref"],
        "target_branch": "main", "base_sha": base_sha,
        "expires_at": (now + timedelta(days=backlog["expiry_days"])).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "merge_policy": "agent_auto_merge_exact_ci",
        "priority": "p2", "risk_class": "low", "allowed_paths": [], "protected_paths": [],
        "out_of_scope": [], "dependencies": [], "acceptance_criteria": [],
    }
    data.update(item)
    return TaskEnvelope.from_dict(data)


def _state_of(item: dict[str, Any], github: HandoffGitHub) -> dict[str, Any]:
    for issue in github.issues_with_text(task_marker(item["task_id"])):
        try:
            env = parse_issue_envelope(issue.body)
        except HandoffRejected:
            continue
        if env.task_id != item["task_id"]:
            continue
        receipt = reconcile(env, github)
        return {"task_id": item["task_id"], "state": receipt.state, "issue_number": receipt.issue_number,
                "pr_number": receipt.pr_number, "expires_at": env.expires_at,
                "created_at": issue.created_at}
    return {"task_id": item["task_id"], "state": "not_dispatched"}


def _sent_at(state: dict[str, Any], window: timedelta) -> datetime:
    """Dispatch time: the issue's real creation time, else expiry minus the configured window."""
    if state.get("created_at"):
        return datetime.strptime(state["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return datetime.strptime(state["expires_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) - window


def plan(backlog: dict[str, Any], github: HandoffGitHub, *, targets: frozenset[str],
         main_sha: Callable[[], str], now: datetime | None = None) -> dict[str, Any]:
    now = now or _now()
    if backlog["repository"] not in targets:
        return {"status": "blocked", "reason": "target_not_enabled"}
    if backlog.get("paused") is True:
        return {"status": "paused", "reason": "owner_pause_switch"}
    states = [_state_of(item, github) for item in backlog["items"]]
    by_id = {s["task_id"]: s for s in states}
    attention = [s["task_id"] for s in states if s["state"] in FAILED]
    in_flight = [s for s in states if s["state"] in IN_FLIGHT]
    report = {"states": states, "needs_attention": attention}
    if in_flight:
        window = timedelta(days=backlog["expiry_days"])
        stalled = []
        for s in in_flight:
            if now - _sent_at(s, window) > timedelta(hours=backlog["stall_hours"]):
                stalled.append(s["task_id"])
        return {"status": "waiting", "reason": "task_in_flight", "stalled": stalled, **report}
    window = timedelta(days=backlog["expiry_days"])
    recent = 0
    for s in states:
        if s.get("expires_at"):
            if now - _sent_at(s, window) < timedelta(hours=24):
                recent += 1
    if "max_dispatch_per_day" in backlog and recent >= backlog["max_dispatch_per_day"]:
        return {"status": "waiting", "reason": "daily_dispatch_limit", **report}
    for item in backlog["items"]:
        if by_id[item["task_id"]]["state"] != "not_dispatched":
            continue
        if not all(_dependency_met(d, by_id, backlog) for d in item.get("dependencies", [])):
            continue
        env = _envelope(backlog, item, base_sha=main_sha(), now=now)
        result = dispatch(env, github, targets=targets, now=now)
        return {"status": "dispatched" if result.get("created") else result.get("status"),
                "dispatch": result, **report}
    return {"status": "idle", "reason": "backlog_exhausted_or_blocked", **report}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--backlog", required=True)
    parser.add_argument("--generated", default="",
                        help="optional JSON with Factory-generated items appended after the base backlog")
    parser.add_argument("--closed-issues", default="",
                        help="comma-separated issue numbers the agent ended with NO_CHANGE")
    args = parser.parse_args(argv)
    try:
        with open(args.backlog, encoding="utf-8") as fh:
            raw_backlog = json.load(fh)
        if args.generated and os.path.exists(args.generated):
            with open(args.generated, encoding="utf-8") as gh_:
                extra = json.load(gh_)
            if not isinstance(extra, dict) or extra.get("schema") != 1 or not isinstance(extra.get("items"), list):
                raise HandoffRejected("generated_backlog_invalid")
            raw_backlog = {**raw_backlog, "items": list(raw_backlog["items"]) + list(extra["items"])}
        backlog = load_backlog(raw_backlog)
        targets = enabled_targets()
        if not targets:
            print(json.dumps({"status": "blocked", "reason": "resident_handoff_disabled"}))
            return 0
        github = RestHandoffGitHub(backlog["repository"])
        rest = github._rest

        def main_sha() -> str:
            return str(rest._call("GET", f"/repos/{backlog['repository']}/commits/main")["sha"])

        closed: list[dict[str, Any]] = []
        raw = args.closed_issues.strip()
        if raw:
            if not re.fullmatch(r"\d{1,9}(,\d{1,9}){0,9}", raw):
                raise HandoffRejected("closed_issues_invalid")
            closed = close_no_change(backlog, github, [int(x) for x in raw.split(",")])
        out = plan(backlog, github, targets=targets, main_sha=main_sha)
        if closed:
            out["closed_no_change"] = closed
    except (HandoffRejected, OSError, ValueError, KeyError) as exc:
        print(json.dumps({"status": "rejected", "reason": f"{type(exc).__name__}:{str(exc)[:160]}"}))
        return 2
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

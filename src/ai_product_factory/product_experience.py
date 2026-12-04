"""Deterministic product-experience obligations; not a visual approval.

The planning model proposes work. This module compiles policy from its real
write scope and capabilities, without assigning new write authority or agents.
Only plans compiled under this contract are subject to its new runtime gate.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import re
from pathlib import PurePosixPath

VERSION = 1
KEY = "product_experience"
UI_CAPS = frozenset({"ui", "ux", "accessibility", "figma", "frontend"})
UI_ROLES = frozenset({"ui", "frontend_engineer", "ui_engineer", "product_designer"})
UI_DIRS = frozenset({"ui", "frontend", "components", "views", "pages", "templates", "styles", "screens"})
UI_SUFFIXES = frozenset({".tsx", ".jsx", ".vue", ".svelte", ".css", ".scss", ".less", ".html", ".htm"})
UI_SEMANTIC = frozenset({"interface", "frontend", "design-system", "design_system", "ux", "ui", "web-ui"})
VIEWPORTS = ((1440, 900), (390, 844))
CHECKS = (
    "main_landmark", "heading_hierarchy", "named_controls", "responsive_layout",
    "visible_interactive_targets", "keyboard_focus",
)
CRITERIA = (
    "[UX-01] Document affected user goals, screen inventory, navigation, primary actions, and end-to-end flow before styling.",
    "[UX-02] Use a coherent shared design system: typography, semantic colors, spacing, surfaces, reusable controls and state patterns. Reuse the existing system instead of creating one per screen.",
    "[UX-03] Translate actual supplied visual references into explicit layout and interaction decisions; retain their provenance. If images are absent or unreadable, state that limitation; never claim to have inspected them.",
    "[UX-04] Implement real loading, empty, error, success, and permission states where applicable. No fake metrics, dead controls, unavailable features or approvals.",
    "[UX-05] Test affected screens at desktop and mobile widths, keyboard navigation, accessible names, visible focus and text/layout overflow. Keep tables and boards scrollable inside their own containers.",
    "[UX-06] Supply independent exact-candidate browser screenshots and objective checks; CI or screenshot existence alone does not approve aesthetics or usability.",
)

DESIGN_INSTRUCTION = (
    " PRODUCT EXPERIENCE: for UI-facing work derive user jobs, navigation, "
    "screen/state inventory, design tokens, component behavior, responsive and "
    "accessibility acceptance from the approved request and real reference "
    "material. Identify each affected UI task with an existing ui/ux capability "
    "or an explicit frontend path. Include concrete UI acceptance criteria and "
    "scope the existing authorized frontend files. Do not invent reference "
    "images, routes, metrics, buttons, paid tools or new business requirements. "
    "Do not treat CI, screenshot capture, or a page-load check as design approval. "
    "Require independent visual evaluation of the real rendered screens. "
    "No new review agents or permissions are implied."
)

def _strings(value: object) -> tuple[str, ...]:
    return tuple(x for x in value if isinstance(x, str) and x.strip()) if isinstance(value, list) else ()

def is_ui_scope(path: str) -> bool:
    """Conservative path signal, not an authorization or full semantic classifier."""
    if not isinstance(path, str) or not path or "\\" in path or path.startswith("/"):
        return False
    p = PurePosixPath(path.lower())
    if ".." in p.parts or any(part in {"tests", "test", "__tests__", "fixtures", "docs", "node_modules"} for part in p.parts):
        return False
    name = p.name
    if re.search(r"(?:^|[._-])(?:test|spec|fixture|stories)(?:[._-]|$)", name):
        return False
    if path.lower() in UI_SEMANTIC:
        return True
    if p.suffix in UI_SUFFIXES:
        return True
    if any(part in UI_DIRS for part in p.parts):
        return p.suffix in {"", ".js", ".ts", ".py", ".rb", ".php", ".cs", ".json"}
    if p.parts[:2] == ("apps", "console") and "api" not in p.parts:
        return p.suffix in {"", ".js", ".ts"}
    return False

def is_ui_task(task: dict) -> bool:
    scopes = _strings(task.get("scope_keys"))
    # A documentation-only assessment is not a rendered-product change.
    if scopes and all(PurePosixPath(p.lower()).parts[:1] == ("docs",) or PurePosixPath(p.lower()).suffix == ".md" for p in scopes):
        return False
    return (
        str(task.get("preferred_agent_role") or "").lower() in UI_ROLES
        or bool(UI_CAPS.intersection(x.lower() for x in _strings(task.get("required_capabilities"))))
        or any(is_ui_scope(path) for path in _strings(task.get("scope_keys")))
    )

def _digest(value: dict) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()

def compile_experience_contract(plan: dict) -> dict:
    """Mutate only policy-owned outputs and append idempotent acceptance criteria.

    In particular, no new tasks, paths, capabilities, dependencies or access
    are introduced. Ignore model-authored policy/approval claims.
    """
    tasks = plan.get("tasks")
    rows = []
    if isinstance(tasks, list):
        for task in tasks:
            if not isinstance(task, dict) or not is_ui_task(task):
                continue
            criteria = task.get("acceptance_criteria")
            if not isinstance(criteria, list) or not all(isinstance(x, str) for x in criteria):
                raise ValueError("UI task requires explicit acceptance criteria")
            task["acceptance_criteria"] = list(dict.fromkeys([*criteria, *CRITERIA]))
            rows.append({
                "task_key": str(task.get("task_key") or ""),
                "scope_keys": list(_strings(task.get("scope_keys"))),
            })
    payload = {
        "version": VERSION,
        "required": bool(rows),
        "tasks": rows,
        "viewports": [list(v) for v in VIEWPORTS],
        "objective_checks": list(CHECKS),
        "visual_review": "independent_required_not_proven",
    }
    contract = {**payload, "digest": _digest(payload)}
    plan[KEY] = contract
    return contract

@dataclass(frozen=True)
class ExperienceApplicability:
    required: bool
    reason: str
    contract_digest: str | None = None

def experience_applicability(manifest: dict, changed_files: tuple[str, ...]) -> ExperienceApplicability:
    """Only newly compiled plans; no retroactive rewrite of historical runs.

    A newly compiled non-UI plan cannot silently introduce UI files. Existing
    server-rendered applications may be classified by the task's UI capability
    even when they render from a mixed backend file.
    """
    plan = manifest.get("engineering_plan") if isinstance(manifest, dict) else None
    if not isinstance(plan, dict) or KEY not in plan:
        return ExperienceApplicability(False, "legacy_plan_no_experience_contract")
    c = plan[KEY]
    if not isinstance(c, dict):
        raise ValueError("malformed product experience contract")
    payload = {k: v for k, v in c.items() if k != "digest"}
    if (set(payload) != {"version", "required", "tasks", "viewports", "objective_checks", "visual_review"}
            or type(c.get("version")) is not int or c["version"] != VERSION
            or type(c.get("required")) is not bool or not isinstance(c.get("tasks"), list)
            or c["required"] != bool(c["tasks"])
            or c.get("viewports") != [list(v) for v in VIEWPORTS]
            or c.get("objective_checks") != list(CHECKS)
            or c.get("visual_review") != "independent_required_not_proven"
            or c.get("digest") != _digest(payload)):
        raise ValueError("malformed product experience contract")
    # Recompile from actual stored tasks, not a self-declared policy flag.
    import copy
    expected = compile_experience_contract(copy.deepcopy(plan))
    if expected != c:
        raise ValueError("product experience contract does not match planning scope")
    if any(is_ui_scope(p) for p in changed_files) and not c["required"]:
        raise ValueError("UI change escaped product experience planning")
    return ExperienceApplicability(c["required"], "planned_ui" if c["required"] else "non_ui_plan", c["digest"])

def experience_from_team_plan(team_plan: dict, changed_files: tuple[str, ...]) -> ExperienceApplicability:
    """Read the versioned plan selected by the candidate Change Set.

    The mutable project manifest is deliberately not the authority for a
    candidate already bound to a durable execution team plan.
    """
    if not isinstance(team_plan, dict):
        raise ValueError("candidate execution team plan is invalid")
    if KEY not in team_plan:
        return ExperienceApplicability(False, "legacy_team_plan_no_experience_contract")
    assignments = team_plan.get("task_assignments")
    if not isinstance(assignments, list) or not all(isinstance(x, dict) for x in assignments):
        raise ValueError("candidate experience assignments unavailable")
    tasks = [{
        "task_key": row.get("task_key"),
        "scope_keys": row.get("scope_keys"),
        "preferred_agent_role": row.get("source_preferred_agent_role"),
        "required_capabilities": row.get("source_required_capabilities"),
        "acceptance_criteria": [],
    } for row in assignments]
    return experience_applicability({"engineering_plan": {
        "tasks": tasks, KEY: team_plan[KEY],
    }}, changed_files)


def validate_objective_browser_report(report: object) -> tuple[bool, str]:
    """Verify shape from trusted Factory browser runner, never from builder output.

    This is NOT an aesthetic score or semantic review. Hashes bind real
    captures to objective observations but do not prove their visual quality.
    """
    if not isinstance(report, dict) or set(report) != {"version", "source", "surfaces", "visual_review"}:
        return False, "experience_browser_report_missing_or_invalid"
    if (type(report["version"]) is not int or report["version"] != VERSION
            or report["source"] != "factory_trusted_chromium"
            or report["visual_review"] != "not_performed"):
        return False, "experience_browser_provenance_invalid"
    rows = report["surfaces"]
    if not isinstance(rows, list) or len(rows) != len(VIEWPORTS):
        return False, "experience_viewport_coverage_missing"
    for row, viewport in zip(rows, VIEWPORTS):
        if (not isinstance(row, dict) or set(row) != {"viewport", "screenshot_sha256", "checks"}
                or row["viewport"] != list(viewport)
                or not isinstance(row["screenshot_sha256"], str)
                or not re.fullmatch(r"[0-9a-f]{64}", row["screenshot_sha256"])):
            return False, "experience_capture_invalid"
        checks = row["checks"]
        if not isinstance(checks, dict) or set(checks) != set(CHECKS) or any(type(v) is not bool for v in checks.values()):
            return False, "experience_checks_invalid"
        if not all(checks.values()):
            return False, "experience_objective_checks_failed"
    if len({row["screenshot_sha256"] for row in rows}) != len(rows):
        return False, "experience_capture_replayed"
    return True, "objective_browser_checks_passed_visual_review_pending"

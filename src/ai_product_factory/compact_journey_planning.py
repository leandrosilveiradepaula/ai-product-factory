"""Bounded structured planning for source-bound V2 greenfield continuations.

The full authorized request, discovery/specification, human decisions and
exact-source facts remain available. Reduce historical plan narration, not
authorization or independent delivery gates.
"""
from __future__ import annotations

from .models import RiskProfile

_RISK_KEYS = tuple(RiskProfile.__dataclass_fields__)


def linked_greenfield_planning(context: dict, stage: str) -> bool:
    manifest = context.get("manifest")
    binding = context.get("journey_binding_v2")
    return (stage == "planning" and isinstance(manifest, dict)
            and manifest.get("onboarding_mode") == "greenfield"
            and isinstance(binding, dict))


def released_source_history(context: dict) -> dict | None:
    """The previous release is evidence, not an authorization to replay its plan."""
    manifest = context.get("manifest")
    binding = context.get("journey_binding_v2")
    facts = context.get("current_state_facts")
    if not all(isinstance(x, dict) for x in (manifest, binding, facts)):
        return None
    last = manifest.get("last_release")
    live = facts.get("live_candidate")
    followup = facts.get("global_product_readiness")
    old = manifest.get("engineering_plan")
    if (not all(isinstance(x, dict) for x in (last, live, followup, old))
            or not isinstance(old.get("tasks"), list)
            or not old["tasks"]
            or last.get("source") != "observed_human_merge"
            or last.get("merge_sha") != binding.get("source_commit")
            or live.get("sha") != binding.get("source_commit")
            or live.get("journey_id") != binding.get("journey_id")
            or followup.get("merge_sha") != binding.get("source_commit")
            or followup.get("release_run_id") != last.get("run_id")
            or followup.get("report_verified") is not True
            or not isinstance(live.get("source_evidence"), dict)
            or live["source_evidence"].get("assessed_commit") != binding.get("source_commit")
            or live["source_evidence"].get("status") != "bounded_source_inspected"):
        return None
    return old


class StaleReleasedPlanReplay(ValueError):
    def __init__(self):
        super().__init__("released source historical implementation plan replay")


def assert_fresh_released_plan(output: dict, context: dict) -> None:
    old = released_source_history(context)
    if old is None:
        return
    # Reusing a stable key for a changed source-backed gap is legitimate;
    # copying the exact old implementation recipe is not. Ignore ancillary
    # formatting, order, and risk labels when comparing the recipe.
    fields=("task_key","title","description","scope_keys","acceptance_criteria")
    historical=[tuple(t.get(k) for k in fields) for t in old["tasks"] if isinstance(t,dict)]
    origin=context.get("_verified_resume_origin")
    superseded_titles=(origin.get("superseded_plan_titles", [])
                       if isinstance(origin,dict) and origin.get("source_failure")=="stale_released_plan" else [])
    for task in output.get("tasks", []):
        if isinstance(task,dict) and (tuple(task.get(k) for k in fields) in historical
                or task.get("title") in superseded_titles):
            raise StaleReleasedPlanReplay()


def compact_context(context: dict) -> dict:
    """Retain all approved requirements, risks, evidence and historical context.

    Bound output by prompt/schema, not by deleting input constraints.
    """
    out = dict(context)
    manifest = out.get("manifest")
    if not isinstance(manifest, dict):
        return out
    manifest = dict(manifest)
    old = manifest.get("engineering_plan")
    released = released_source_history(context)
    if released is not None:
        # Keep historical acceptance/risk constraints, but do not place the
        # previous executable recipes (scope/description/dependencies) in the
        # prompt for a new journey from an already released source. The
        # immutable request, current specification, decisions and exact source
        # remain intact. The durable original plan is never edited.
        manifest["historical_released_plan"] = {
            **{k:v for k,v in released.items() if k not in ("tasks","_team_plan","_evidence")},
            "historical_task_constraints": [
                {k:t[k] for k in ("task_key","title","acceptance_criteria","risk") if k in t}
                for t in released["tasks"] if isinstance(t,dict)
            ],
            "source_commit": context["journey_binding_v2"]["source_commit"],
            "not_executable_backlog": True,
        }
        manifest.pop("engineering_plan", None)
    if isinstance(old, dict):
        manifest["historical_plan_context_note"] = (
            "The complete prior plan is historical context; current immutable request, "
            "approved decisions and exact source evidence govern. Do not infer completion."
        )
    out["manifest"] = manifest
    return out


def compact_objective(*, retry: bool = False) -> str:
    size = (
        "Use one to three cohesive tasks where work is needed. Target at most "
        "1600 output tokens; group related requirements, never discard them."
        if retry else
        "Use one to six cohesive tasks where work is needed. Target at most "
        "2500 output tokens; group related requirements, never discard them."
    )
    return (
        "Return explicit tasks array for implementation, or decisions_needed "
        "for a genuine unresolved material decision. LINKED GREENFIELD CONTINUATION: "
        "complete the immutable journey_request using the exact-SHA source and "
        "test evidence, approved human decisions and completed discovery/specification. "
        "Historical plans and task statuses are not proof of current functionality. "
        "Preserve stable keys where appropriate, but do not reopen completed work, "
        "repeat historical implementation or claim unseen tests or deployments. "
        "If historical_released_plan is supplied, its constraints remain historical context, "
        "not a task list. Compare the current exact-SHA source with the CURRENT request "
        "and describe the specific still-missing behavior and current supporting source path "
        "in each new task. Do not repeat an old implementation recipe. "
        "When a verified recovery lists superseded_plan_titles, do not reuse those titles: "
        "use a specific title for the newly substantiated gap, not a renamed historical recipe. "
        "An existing versioned migration inventory is read-only existence evidence, "
        "not proof of application or an invitation to rewrite it. "
        "Use concrete code changes only for source-supported gaps in the authorized "
        "scope; if an authorized source audit is requested, its versioned report is "
        "a legitimate builder deliverable. Use actual repository-relative paths, "
        "with narrow co-located test files; context_paths must be existing files "
        "supported by the supplied inventory. Read-only evidence is not write "
        "authorization. For additive database changes, existing versioned migrations "
        "and GitHub workflow files are read-only context, never writable scope. "
        "Name a new migration only for a proven schema gap; use existing isolated SQL test "
        "entrypoints without changing workflow permissions or rewriting an existing version. "
        "Do not schedule already implemented lifecycle work merely because the historical plan "
        "mentioned it. Use only active development or ui builder profiles with "
        "github_write and their registered capabilities. Tests are builder acceptance "
        "deliverables; independent security, qa and operations belong in "
        "specialist_reviews. Do not schedule analysis, specialist reviews, CI, Preview, "
        "deployment or release as builder tasks. Preserve all human release, access, "
        "cost, security and destructive-change gates. A decision is permitted only for "
        "a genuinely unresolved product requirement, scope authorization or current "
        "business priority; never ask the operator to confirm technical facts or "
        "already approved answers. Decisions use concise Brazilian Portuguese and "
        "business_priority needs two real active candidate_work_keys. If there is no "
        "executable task or genuine decision, return both arrays empty; never invent "
        "work. Every task has a stable unique key, title, short description, explicit "
        "scope_keys, registered required_capabilities, depends_on containing only "
        "other task keys, and two to four concise independently verifiable acceptance "
        "criteria. Scope keys are paths or recognized semantic identifiers, never prose. "
        "Report unknown evidence as unknown. Do not repeat specifications or source "
        "excerpts. Return only one complete JSON object matching output_schema, "
        "without Markdown, commentary, reasoning or code blocks. Architecture, "
        "workstreams, dependencies, tests, release and risks must be concise. "
        + size
    )


def _object(properties):
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


def _strings():
    return {"type": "array", "items": {"type": "string"}}


def planning_schema() -> dict:
    string = {"type": "string"}
    risk = _object({key: {"type": "boolean"} for key in _RISK_KEYS})
    task = _object({
        "task_key": string, "title": string, "description": string,
        "complexity": {"type": "string", "enum": ["low", "medium", "high", "very_high"]},
        "preferred_agent_role": {"type": "string", "enum": ["development", "ui"]},
        "required_capabilities": _strings(), "scope_keys": _strings(),
        "context_paths": _strings(), "depends_on": _strings(),
        "acceptance_criteria": _strings(), "risk": risk,
    })
    decision = _object({
        "decision_key": string,
        "decision_kind": {"type": "string", "enum": [
            "product_requirement", "scope_authorization", "business_priority"]},
        "question": string, "why_needed": string, "suggested_response": string,
        "candidate_work_keys": _strings(),
    })
    return _object({
        "architecture": string, "workstreams": _strings(),
        "tasks": {"type": "array", "items": task},
        "specialist_reviews": {"type": "array", "items": {
            "type": "string", "enum": ["security", "qa", "operations"]}},
        "dependencies": _strings(), "test_strategy": _strings(),
        "release_strategy": string, "risks": _strings(),
        "decisions_needed": {"type": "array", "items": decision},
        "experience_surfaces": {"type": "array", "items": _object({
            "key": string, "route": string, "state": string, "marker": string,
            "authenticated": {"type": "boolean"}, "task_keys": _strings(),
        })},
    })


def validate_compact_tasks(output: dict) -> None:
    """Enforce executable acceptance deliverables independently of the model.

    Do not reject complete output solely because a model includes more coherent
    tasks than requested or leaves optional narrative sections empty.
    """
    tasks = output.get("tasks")
    if not isinstance(tasks, list):
        raise ValueError("planning requires an explicit tasks array")
    for task in tasks:
        if not isinstance(task, dict):
            raise ValueError("planning tasks must be JSON objects")
        criteria = task.get("acceptance_criteria")
        if not isinstance(criteria, list) or not criteria or not all(
                isinstance(x, str) and x.strip() for x in criteria):
            raise ValueError("linked planning task requires verifiable acceptance criteria")
        for field in ("scope_keys", "required_capabilities", "depends_on"):
            value = task.get(field)
            if not isinstance(value, list) or not all(
                    isinstance(x, str) and x.strip() for x in value):
                raise ValueError("linked planning task has malformed routing fields")
        if not task["scope_keys"] or not task["required_capabilities"]:
            raise ValueError("linked planning task has empty builder scope or capabilities")
        risk = task.get("risk")
        if risk is not None and (not isinstance(risk, dict)
                or any(key not in _RISK_KEYS or type(value) is not bool
                       for key, value in risk.items())):
            raise ValueError("linked planning task has malformed risk flags")

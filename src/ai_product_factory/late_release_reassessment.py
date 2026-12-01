"""Read-only eligibility for late, exact-candidate V2 migration evidence.

This selector cannot requeue a run, write a ref, deploy, approve a migration,
or authorize release. The ordinary Preview worker rechecks live PR/CI and
existing Preview ref, repeats the browser verification and evaluates policy.
Restrict the first rollout to the observed isolated PostgreSQL CI proof
contract. Unknown/missing evidence and unsupported routes stay blocked.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import re
from urllib.parse import urlencode, quote
from uuid import UUID

from .followup_active_project_query import active_project_followup_query
from .journey_delivery_binding import JourneyBinding, JourneyBindingBlocked
from .preview_candidate_promotion import PreviewPromotionPolicy
from .github_loop import CIState

_SHA = re.compile(r"[0-9a-f]{40}\Z")
_KEYS = frozenset({"migration_validation", "rollback_analysis"})
_SOURCE = "github_actions_exact_sha_isolated_postgresql"
_MAX_PAGES = 4
_PAGE = 50


def _uuid(value):
    try:
        return isinstance(value, str) and str(UUID(value)) == value
    except (ValueError, AttributeError, TypeError):
        return False


def _time(value):
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return result if result.tzinfo is not None else None
    except (TypeError, ValueError, AttributeError):
        return None


def _one(read, table, select, **filters):
    rows = read(table + "?" + urlencode({"select": select, **filters, "limit": 2}))
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        return None
    return rows[0]


def _latest(read, table, select, **filters):
    rows = read(table + "?" + urlencode({"select": select, **filters,
                "order": "created_at.desc,id.desc", "limit": 1}))
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        return None
    return rows[0]


@dataclass(frozen=True)
class LateReleaseEvidence:
    run_id: str
    project_id: str
    journey_id: str
    candidate_commit: str
    execution_generation: int
    pr_number: int
    definition_id: str
    definition_version: int
    report_id: str
    policy_decision_id: str
    report_updated_at: str
    prior_report: dict
    prior_rollback: dict
    proof_ids: tuple[str, ...]
    preview_url: str

    def audit_payload(self):
        return {
            "candidate_commit": self.candidate_commit,
            "journey_id": self.journey_id,
            "execution_generation": self.execution_generation,
            "previous_report_id": self.report_id,
            "previous_policy_decision_id": self.policy_decision_id,
            "previous_report_updated_at": self.report_updated_at,
            "previous_report": self.prior_report,
            "previous_rollback": self.prior_rollback,
            "late_evidence_ids": list(self.proof_ids),
            "new_candidate": False,
            "new_start": False,
            "paid_calls": 0,
            "release_authorized": False,
        }


def qualify_late_release_evidence(read, run: dict) -> LateReleaseEvidence | None:
    if not isinstance(run, dict):
        raise RuntimeError("invalid blocked release row")
    rid, task_id, jid, sha = (run.get(k) for k in ("id", "task_id", "journey_id", "candidate_commit"))
    meta = run.get("metadata")
    if (run.get("status") != "release_policy_blocked"
        or not all(_uuid(x) for x in (rid, task_id, jid))
        or not isinstance(sha, str) or not _SHA.fullmatch(sha)
        or run.get("branch_name") != "factory/journey-" + jid
        or run.get("lease_owner") is not None or run.get("lease_expires_at") is not None
        or not isinstance(meta, dict) or meta.get("source") != "change-set"
        or not _uuid(meta.get("change_set_id"))
        or type(meta.get("execution_generation")) is not int or meta["execution_generation"] < 1):
        return None
    generation = meta["execution_generation"]
    report = _one(read, "factory_release_reports",
        "id,project_id,run_id,policy_decision_id,candidate_commit,status,report,rollback,updated_at",
        run_id="eq." + rid)
    if not report or report.get("run_id") != rid or report.get("status") != "blocked" or report.get("candidate_commit") != sha:
        return None
    pid = report.get("project_id")
    if not all(_uuid(x) for x in (pid, report.get("id"), report.get("policy_decision_id"))):
        return None
    old = report.get("report")
    rollback = report.get("rollback")
    stamp = _time(report.get("updated_at"))
    if (not isinstance(old, dict) or not isinstance(rollback, dict) or stamp is None
        or old.get("candidate_commit") != sha or old.get("release_state") != "blocked"
        or not isinstance(old.get("cost"), dict) or old["cost"].get("unknown_paid_cost") is not False
        or not isinstance(old.get("blockers"), list)
        or rollback.get("source_candidate") != sha or rollback.get("migration_change") is not True):
        return None
    dod = old.get("definition_of_done")
    if (not isinstance(dod, dict) or not _uuid(dod.get("definition_id"))
        or type(dod.get("version")) is not int or dod["version"] < 1
        or not isinstance(dod.get("missing"), list) or not isinstance(dod.get("satisfied"), list)):
        return None
    missing = {}
    human = 0
    for row in dod["missing"]:
        if not isinstance(row, dict):
            return None
        key = row.get("key")
        if key == "human_release" and row.get("human_only") is True:
            human += 1
            continue
        if (not isinstance(key, str) or key not in _KEYS or key in missing
            or key in dod["satisfied"] or row.get("human_only") is not False
            or row.get("evidence_type") != key):
            return None
        missing[key] = row
    if human != 1 or not missing:
        return None
    allowed = {"missing Definition of Done checks: " + ", ".join(sorted(missing)),
               "production release requires human gate"}
    if "rollback_analysis" in missing:
        allowed.add("migration change requires verified rollback or forward-recovery evidence")
    if any(not isinstance(x, str) for x in old["blockers"]) or set(old["blockers"]) != allowed:
        return None
    definition = dod["definition_id"]
    # Latest proof for EACH missing check, exact run and definition, newer
    # than the blocked report. Old/cross-SHA successes and later failures
    # cannot produce a wake. Metadata is a trusted privileged evidence row,
    # not a string supplied by an issue/comment or by generated code.
    proofs = []
    for key in sorted(missing):
        e = _latest(read, "factory_definition_of_done_evidence",
            "id,definition_id,run_id,check_key,evidence_type,status,evidence_ref,metadata,created_at",
            run_id="eq." + rid, definition_id="eq." + definition, check_key="eq." + key)
        if not e:
            return None
        em, when = e.get("metadata"), _time(e.get("created_at"))
        if (not _uuid(e.get("id")) or e.get("run_id") != rid or e.get("definition_id") != definition
            or e.get("check_key") != key or e.get("evidence_type") != key or e.get("status") != "passed"
            or when is None or when <= stamp or not isinstance(em, dict)
            or em.get("candidate_commit") != sha or em.get("source") != _SOURCE
            or em.get("production_migration_applied") is not False or em.get("release_authorized") is not False
            or type(em.get("workflow_run_id")) is not int or em["workflow_run_id"] < 1
            or type(em.get("job_id")) is not int or em["job_id"] < 1):
            return None
        proofs.append(e)
    task = _one(read, "factory_tasks", "id,project_id,journey_id,status", id="eq." + task_id)
    project = _one(read, "factory_projects", "id,repository,is_active,manifest", id="eq." + pid)
    control = _one(read, "factory_project_execution_controls", "project_id,state,generation", project_id="eq." + pid)
    journey = _one(read, "factory_journeys",
        "id,project_id,request_id,state,execution_generation,project_policy_version,policy_digest,binding,binding_version,source_commit,candidate_commit,preview_merge_sha,production_release_sha",
        id="eq." + jid)
    cs = _one(read, "factory_change_sets",
        "id,project_id,journey_id,root_task_id,release_run_id,status,candidate_commit,integration_branch,lease_owner,lease_expires_at,metadata",
        id="eq." + meta["change_set_id"])
    if not all((task, project, control, journey, cs)):
        return None
    repo = project.get("repository")
    manifest = project.get("manifest")
    if not isinstance(manifest, dict) or not isinstance(repo, str):
        return None
    preview, policy = manifest.get("preview"), manifest.get("journey_delivery_binding_v2")
    if (task.get("id") != task_id or task.get("project_id") != pid or task.get("journey_id") != jid
        or task.get("status") != "integrated" or project.get("id") != pid or project.get("is_active") is not True
        or control.get("project_id") != pid or control.get("state") != "running"
        or type(control.get("generation")) is not int or control["generation"] != generation
        or not isinstance(preview, dict) or preview.get("required") is not True
        or preview.get("provider") != "vercel" or preview.get("mode") != "github"
        or not isinstance(policy, dict) or policy.get("enabled") is not True):
        return None
    try:
        binding = JourneyBinding.parse(journey.get("binding"), project_id=pid,
            request_id=journey.get("request_id"), repository=repo)
    except JourneyBindingBlocked:
        return None
    if (journey.get("id") != jid or journey.get("project_id") != pid
        or journey.get("state") != "preview_verified" or journey.get("candidate_commit") != sha
        or journey.get("preview_merge_sha") is not None or journey.get("production_release_sha") is not None
        or journey.get("binding_version") != 2 or binding.journey_id != jid
        or journey.get("execution_generation") != generation or binding.execution_generation != generation
        or binding.integration_branch != run["branch_name"] or binding.source_commit != journey.get("source_commit")
        or binding.policy_digest != journey.get("policy_digest") or binding.policy_digest != policy.get("digest")
        or binding.policy_version != journey.get("project_policy_version") or binding.policy_version != policy.get("version")
        or binding.implementation_pr_base_ref() != "main"
        or cs.get("id") != meta["change_set_id"] or cs.get("project_id") != pid
        or cs.get("journey_id") != jid or cs.get("root_task_id") != task_id
        or cs.get("release_run_id") != rid or cs.get("status") != "ci_pending"
        or cs.get("candidate_commit") != sha or cs.get("integration_branch") != binding.integration_branch
        or cs.get("lease_owner") is not None or cs.get("lease_expires_at") is not None):
        return None
    cm = cs.get("metadata")
    request = cm.get("integration_release_request") if isinstance(cm, dict) else None
    epoch = cm.get("integration_epoch_receipt") if isinstance(cm, dict) else None
    if not isinstance(request, dict) or not isinstance(epoch, dict):
        return None
    pr = request.get("pr_number")
    if (type(pr) is not int or pr < 1 or request.get("candidate_commit") != sha
        or request.get("branch") != binding.integration_branch
        or epoch.get("project_id") != pid or epoch.get("generation") != generation
        or epoch.get("candidate_commit") != sha):
        return None
    for e in proofs:
        m = e["metadata"]
        expected_ref = f"https://github.com/{repo}/actions/runs/{m['workflow_run_id']}/job/{m['job_id']}"
        if (m.get("repository") != repo or m.get("pr_number") != pr or e.get("evidence_ref") != expected_ref):
            return None
    # Never wake an already gated or released run. The new normal worker
    # must still perform CI, quality, provider and browser checks.
    gates = read("factory_human_gates?select=id&run_id=eq." + rid + "&limit=1")
    if gates != []:
        return None
    browser = _latest(read, "factory_evaluations", "status,baseline_ref,result,created_at",
                     run_id="eq." + rid, eval_type="eq.browser_e2e")
    result = browser.get("result") if browser else None
    url = result.get("preview_url") if isinstance(result, dict) else None
    if (not browser or browser.get("status") != "success" or not isinstance(url, str)
        or not re.fullmatch(r"https://[a-z0-9][a-z0-9-]*\.vercel\.app", url)
        or browser.get("baseline_ref") != url or result.get("candidate_commit") != sha):
        return None
    deployments = read("factory_deployments?" + urlencode({
        "select": "status,environment,metadata",
        "run_id": "eq." + rid, "environment": "eq.preview", "status": "eq.success",
        "order": "created_at.desc,id.desc", "limit": 20}))
    if not isinstance(deployments, list) or not any(
        isinstance(x, dict) and x.get("status") == "success" and x.get("environment") == "preview"
        and isinstance(x.get("metadata"), dict)
        and x["metadata"].get("provider") == "vercel-github"
        and x["metadata"].get("candidate_commit") == sha and x["metadata"].get("preview_url") == url
        for x in deployments
    ):
        return None
    return LateReleaseEvidence(rid, pid, jid, sha, generation, pr, definition,
        dod["version"], report["id"], report["policy_decision_id"], report["updated_at"],
        old, rollback, tuple(e["id"] for e in proofs), url)


def find_late_release_candidate(read, *, exclude_run_ids=(), required_run_id=None):
    """Bounded read-only scan; never use a raw blocked row as a work signal."""
    if required_run_id is not None and not _uuid(required_run_id):
        raise ValueError("invalid pinned late release run")
    pages = 1 if required_run_id else _MAX_PAGES
    for page in range(pages):
        path = active_project_followup_query(status="release_policy_blocked", limit=_PAGE, offset=page * _PAGE)
        path = path.replace("execution_route,metadata,", "execution_route,metadata,status,lease_owner,lease_expires_at,")
        path += "&lease_owner=is.null&lease_expires_at=is.null"
        if required_run_id:
            path += "&id=eq." + quote(required_run_id, safe="")
        rows = read(path)
        if not isinstance(rows, list) or len(rows) > _PAGE or any(not isinstance(r, dict) for r in rows):
            raise RuntimeError("invalid bounded late release queue")
        if required_run_id and (len(rows) > 1 or any(r.get("id") != required_run_id for r in rows)):
            raise RuntimeError("pinned late release identity changed")
        for row in rows:
            if row.get("id") in exclude_run_ids:
                continue
            evidence = qualify_late_release_evidence(read, row)
            if evidence:
                return row, evidence
        if len(rows) < _PAGE:
            return None
    # Expose a bounded-inventory incident rather than pretending there is
    # no work behind an unverified/truncated queue.
    raise RuntimeError("late release queue exceeds verified scan boundary")


def require_existing_late_preview(item, github, pr):
    """Live PR and already-existing V2 Preview ref, strictly read-only."""
    evidence = item.late_reassessment
    if (evidence.run_id != item.run_id or evidence.project_id != item.project_id
        or evidence.candidate_commit != item.candidate_commit or evidence.pr_number != item.pr_number
        or evidence.execution_generation != item.execution_generation):
        raise RuntimeError("late release candidate identity changed")
    policy = PreviewPromotionPolicy.from_journey_binding(item)
    def check(pull):
        return (pull.number == item.pr_number and pull.state == "open" and pull.merged is False
                and pull.draft is False and pull.head_sha == item.candidate_commit
                and pull.head_ref == item.branch and pull.head_repository == item.repository
                and pull.base_ref == policy.base_ref == "main")
    if (not check(pr) or github.get_ci_state(item.pr_number) != CIState.SUCCESS
        or not check(github.get_pull_request(item.pr_number))
        or github.get_branch_sha(item.branch) != item.candidate_commit
        or github.get_branch_sha(policy.branch_for(item)) != item.candidate_commit):
        raise RuntimeError("late release requires unchanged open PR, native CI and existing Preview ref")

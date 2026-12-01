"""Exact-SHA Vercel Git Preview fallback, requiring two provider-owned witnesses.

Only a successful Vercel commit status for the exact GitHub commit and an
authenticated Vercel GitHub App comment on that same open PR can supply a
Preview hostname. Vercel READY is not browser evidence or product readiness.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from .journey_delivery_binding import JourneyBinding, JourneyBindingBlocked

_REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")
_SHA = re.compile(r"[a-f0-9]{40}\Z")
_JOURNEY_BRANCH = re.compile(r"factory/journey-(?P<id>[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})\Z")
_INSPECTOR = re.compile(
    r"https://vercel\.com/(?P<team>[a-z0-9-]+)/(?P<project>[a-z0-9-]+)/"
    r"(?P<deployment>[A-Za-z0-9]{20,40})\Z"
)
_PREVIEW = re.compile(r"\[Preview\]\((https://[a-z0-9][a-z0-9-]*\.vercel\.app)\)")


class VercelPreviewWitnessBlocked(ValueError):
    """Provider identity or candidate lineage cannot be verified."""


def _require(ok: object, reason: str) -> None:
    if ok is not True:
        raise VercelPreviewWitnessBlocked(reason)


def require_v2_delivery_binding(*, repository: str, candidate_sha: str, pull: dict, read, lineage=None) -> str:
    """Read only the unique active delivery, not a guessed project cursor.

    A branch name alone is not proof of a V2 journey. Require the persisted
    request binding, current epoch, integrated candidate and exact PR receipt.
    Return the explicitly configured Vercel project name for origin checking.
    """
    def one(table: str, **params) -> dict:
        rows = read(table, {**params, "limit": "2"})
        _require(isinstance(rows, list) and len(rows) == 1 and isinstance(rows[0], dict),
                 "v2_preview_lineage_not_unique")
        return rows[0]

    head = pull.get("head") or {}
    branch = head.get("ref")
    match = _JOURNEY_BRANCH.fullmatch(branch) if isinstance(branch, str) else None
    _require(match is not None, "v2_preview_branch_invalid")
    journey_id = match.group("id")
    project = one("factory_projects", select="id,repository,is_active,manifest",
                  repository="eq."+repository, is_active="eq.true")
    project_id = project.get("id")
    _require(isinstance(project_id, str) and bool(project_id)
             and project.get("repository") == repository and project.get("is_active") is True,
             "v2_preview_project_mismatch")
    manifest = project.get("manifest") or {}
    preview = manifest.get("preview") or {}
    project_name = preview.get("project_name")
    _require(preview.get("required") is True and preview.get("provider") == "vercel"
             and preview.get("mode") == "github" and isinstance(project_name, str)
             and re.fullmatch(r"[a-z0-9-]+", project_name) is not None,
             "v2_preview_policy_mismatch")
    journey = one("factory_journeys",
                  select="id,project_id,request_id,state,execution_generation,project_policy_version,policy_digest,binding,binding_version,source_commit,candidate_commit",
                  id="eq."+journey_id, project_id="eq."+project_id)
    try:
        binding = JourneyBinding.parse(journey.get("binding"), project_id=project_id,
                                       request_id=journey.get("request_id"), repository=repository)
    except JourneyBindingBlocked as exc:
        raise VercelPreviewWitnessBlocked("v2_preview_binding_invalid") from exc
    _require(journey.get("id") == journey_id and journey.get("project_id") == project_id
             and binding.journey_id == journey_id and binding.integration_branch == branch
             and journey.get("state") in ("executing", "preview_verified", "awaiting_release")
             and journey.get("candidate_commit") in (None, candidate_sha)
             and journey.get("source_commit") == binding.source_commit
             and journey.get("binding_version") == binding.binding_version
             and journey.get("project_policy_version") == binding.policy_version
             and journey.get("policy_digest") == binding.policy_digest
             and (pull.get("base") or {}).get("ref") == binding.implementation_pr_base_ref(),
             "v2_preview_journey_mismatch")
    current_policy = manifest.get("journey_delivery_binding_v2") or {}
    _require(current_policy.get("enabled") is True
             and current_policy.get("version") == binding.policy_version
             and current_policy.get("digest") == binding.policy_digest,
             "v2_preview_policy_changed")
    control = one("factory_project_execution_controls", select="project_id,state,generation",
                  project_id="eq."+project_id)
    _require(control.get("project_id") == project_id and control.get("state") == "running"
             and type(control.get("generation")) is int
             and control.get("generation") == binding.execution_generation == journey.get("execution_generation"),
             "v2_preview_epoch_changed")
    cs = one("factory_change_sets",
             select="id,project_id,journey_id,status,candidate_commit,integration_branch,release_run_id,metadata",
             project_id="eq."+project_id, journey_id="eq."+journey_id,
             status="eq.ci_pending", candidate_commit="eq."+candidate_sha)
    meta = cs.get("metadata") or {}
    receipt = meta.get("integration_release_request") or {}
    epoch = meta.get("integration_epoch_receipt") or {}
    run_id = cs.get("release_run_id")
    _require(cs.get("project_id") == project_id and cs.get("journey_id") == journey_id
             and cs.get("status") == "ci_pending" and cs.get("candidate_commit") == candidate_sha
             and cs.get("integration_branch") == branch
             and isinstance(run_id, str) and bool(run_id)
             and receipt.get("candidate_commit") == candidate_sha and receipt.get("branch") == branch
             and receipt.get("pr_number") == pull.get("number")
             and epoch.get("project_id") == project_id
             and epoch.get("generation") == binding.execution_generation
             and epoch.get("candidate_commit") == candidate_sha,
             "v2_preview_changeset_mismatch")
    run = one("factory_runs", select="id,journey_id,candidate_commit,branch_name,metadata",
              id="eq."+run_id)
    run_meta = run.get("metadata") or {}
    _require(run.get("id") == run_id and run.get("journey_id") == journey_id
             and run.get("candidate_commit") == candidate_sha and run.get("branch_name") == branch
             and run_meta.get("change_set_id") == cs.get("id")
             and run_meta.get("source") == "change-set"
             and run_meta.get("execution_generation") == binding.execution_generation,
             "v2_preview_run_mismatch")
    if lineage is not None:
        lineage.update({
            "project_id": project_id, "journey_id": journey_id,
            "request_id": binding.request_id, "change_set_id": cs.get("id"),
            "run_id": run_id, "execution_generation": binding.execution_generation,
            "policy_digest": binding.policy_digest, "policy_version": binding.policy_version,
            "branch": branch, "pr_number": pull.get("number"),
            "candidate_commit": candidate_sha, "repository": repository,
            "base_ref": binding.implementation_pr_base_ref(),
            "provider_project": project_name,
        })
    return project_name


def resolve_verified_vercel_bot_preview(*, repository: str, candidate_sha: str,
                                        pulls: object, statuses: object,
                                        comments: object, read_v2=None, verified_lineage=None) -> str | None:
    _require(isinstance(repository, str) and _REPO.fullmatch(repository) is not None
             and isinstance(candidate_sha, str) and _SHA.fullmatch(candidate_sha) is not None,
             "invalid_exact_candidate")
    _require(isinstance(pulls, list) and len(pulls) == 1
             and isinstance(pulls[0], dict),
             "candidate_pr_missing_or_ambiguous")
    pull = pulls[0]
    head = pull.get("head") or {}
    base = pull.get("base") or {}
    number = pull.get("number")
    _require(type(number) is int and number > 0 and pull.get("state") == "open"
             and pull.get("draft") is False and pull.get("merged_at") is None
             and isinstance(head, dict) and head.get("sha") == candidate_sha
             and (head.get("repo") or {}).get("full_name") == repository
             and isinstance(head.get("ref"), str)
             and (head["ref"].startswith("factory/change-set-")
                  or _JOURNEY_BRANCH.fullmatch(head["ref"]) is not None)
             and isinstance(base, dict),
             "candidate_pr_head_or_branch_changed")
    v2 = _JOURNEY_BRANCH.fullmatch(head["ref"]) is not None
    expected_project = None
    lineage = {}
    if v2:
        _require(callable(read_v2), "v2_preview_binding_required")
        expected_project = require_v2_delivery_binding(repository=repository, candidate_sha=candidate_sha,
                                                       pull=pull, read=read_v2, lineage=lineage)
    else:
        _require(base.get("ref") == "main", "candidate_pr_base_changed")
    _require(isinstance(statuses, list) and len(statuses) <= 100
             and all(isinstance(x, dict) for x in statuses)
             and isinstance(comments, list) and len(comments) <= 100
             and all(isinstance(x, dict) for x in comments),
             "provider_evidence_unbounded")
    vercel = [s for s in statuses if s.get("context") == "Vercel"]
    if not vercel:
        return None
    # GitHub's combined status API returns newest records first. An older
    # SUCCESS must not override a newer failure/pending state.
    latest = vercel[0]
    if latest.get("state") in ("error", "failure"):
        raise VercelPreviewWitnessBlocked("latest_vercel_status_failed")
    if latest.get("state") != "success":
        return None
    inspector = latest.get("target_url")
    match = _INSPECTOR.fullmatch(inspector) if isinstance(inspector, str) else None
    _require(match is not None, "provider_deployment_target_unverified")
    team, project = match.group("team"), match.group("project")
    if expected_project is not None:
        _require(project == expected_project, "v2_preview_provider_project_mismatch")
    found: set[str] = set()
    for comment in comments:
        actor = comment.get("user") or {}
        app = comment.get("performed_via_github_app") or {}
        if (not isinstance(actor, dict) or actor.get("login") != "vercel[bot]"
                or not isinstance(app, dict) or app.get("slug") != "vercel"):
            continue
        body = comment.get("body")
        _require(isinstance(body, str) and len(body) <= 10000,
                 "vercel_bot_comment_invalid")
        for line in body.splitlines():
            if "[Ready](" + inspector + ")" not in line or "![Ready](" not in line:
                continue
            urls = _PREVIEW.findall(line)
            _require(len(urls) == 1, "vercel_bot_preview_link_ambiguous")
            parsed = urlsplit(urls[0])
            host = parsed.hostname or ""
            _require(parsed.scheme == "https" and parsed.netloc == host
                     and parsed.path == "" and not parsed.query and not parsed.fragment
                     and host.startswith(project + "-")
                     and host.endswith("-" + team + ".vercel.app"),
                     "vercel_bot_preview_origin_not_project_owned")
            found.add(urls[0])
    if not found:
        # GitHub commit status may precede the bot's update of its PR comment.
        return None
    _require(len(found) == 1, "vercel_bot_preview_conflicting_witnesses")
    url = next(iter(found))
    if v2 and verified_lineage is not None:
        verified_lineage.update(lineage)
        verified_lineage.update({"preview_url": url, "provider_target_url": inspector})
    return url

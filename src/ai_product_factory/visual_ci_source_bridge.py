"""Bind a completed visual capture to the *independently verified* exact CI run.
 
The workflow event is never edited or forged: a separate verifier input is
derived from GitHub API after checking the real trigger and both completed runs.
All independent verifiers still validate the Factory runner and CI job evidence.
"""
from __future__ import annotations

import re
from typing import Callable, Mapping

REPOSITORY="leandrosilveiradepaula/ai-product-factory"
SHA=re.compile(r"[0-9a-f]{40}$")
VISUAL="Authenticated Console visual evidence"
VISUAL_PATH=".github/workflows/authenticated-visual-evidence.yml"
REFRESH="Control Plane OIDC preflight"
VPS_REFRESH="VPS timer evidence"
REFRESH_NAMES=frozenset({REFRESH,VPS_REFRESH})
REFRESH_PATH=".github/workflows/control-plane-oidc-preflight.yml"
REFRESH_WORKFLOW_ID=369288414
VALIDATION_PATH=".github/workflows/validate.yml"


def is_vps_refresh(run):
    return isinstance(run,Mapping) and (run.get("name")==VPS_REFRESH
                                        or run.get("display_title")==VPS_REFRESH)


def is_refresh_source(run):
    """GitHub run-name may replace the run API's name, not its workflow ID/path.

    The fixed alias is a trigger only. It does not prove an authentic timer,
    signed receipt, successful original jobs or a durable CP heartbeat.
    """
    if (not isinstance(run,Mapping) or run.get("name") not in REFRESH_NAMES
            or run.get("path")!=REFRESH_PATH):
        return False
    if is_vps_refresh(run):
        return (run.get("workflow_id")==REFRESH_WORKFLOW_ID
                and run.get("event")=="workflow_dispatch"
                and run.get("display_title",VPS_REFRESH)==VPS_REFRESH)
    return run.get("event") in ("schedule","workflow_dispatch")


class VisualCIBindingBlocked(RuntimeError):
    pass


def bind_exact_ci_source(*, repository: str, assessed_commit: str,
                         actual_event: Mapping[str, object],
                         validation_run_id: int,
                         github_get: Callable[[str], object]) -> dict | None:
    if (repository!=REPOSITORY or not isinstance(assessed_commit,str)
            or SHA.fullmatch(assessed_commit) is None
            or not isinstance(actual_event,Mapping)
            or type(validation_run_id) is not int or validation_run_id<=0):
        raise VisualCIBindingBlocked("ci_bridge_input_invalid")
    upstream=actual_event.get("workflow_run")
    if not isinstance(upstream,dict):
        raise VisualCIBindingBlocked("ci_bridge_event_missing")
    if upstream.get("name")=="validate":
        # The existing source verifiers consume the actual CI event and
        # independently verify it. No substitution is needed or allowed.
        return None
    refresh=upstream.get("name") in REFRESH_NAMES
    if not all((
        is_refresh_source(upstream) if refresh else
            (upstream.get("name")==VISUAL and upstream.get("path")==VISUAL_PATH
             and upstream.get("event") in ("workflow_dispatch","push")),
        upstream.get("head_sha")==assessed_commit,
        upstream.get("head_branch")=="main",
        upstream.get("run_attempt")==1,
        upstream.get("status")=="completed",
        upstream.get("conclusion")=="success",
        isinstance(upstream.get("repository"),dict),
        (upstream.get("repository") or {}).get("full_name")==repository,
        type(upstream.get("id")) is int,
        upstream.get("id",0)>0,
    )):
        raise VisualCIBindingBlocked("ci_bridge_visual_source_unverified")
    prefix="/repos/"+repository
    visual=github_get(prefix+"/actions/runs/"+str(upstream["id"]))
    if not isinstance(visual,dict) or any(
        visual.get(field)!=upstream[field] for field in (
            "id","path","event","head_sha","head_branch",
            "run_attempt","status","conclusion"
        )
    ) or (visual.get("repository") or {}).get("full_name")!=repository:
        raise VisualCIBindingBlocked("ci_bridge_visual_run_unbound")
    if refresh:
        if not is_refresh_source(visual):
            raise VisualCIBindingBlocked("ci_bridge_refresh_identity_unverified")
        if is_vps_refresh(upstream) or is_vps_refresh(visual):
            if (upstream.get("workflow_id")!=REFRESH_WORKFLOW_ID
                    or visual.get("workflow_id")!=REFRESH_WORKFLOW_ID
                    or not is_vps_refresh(visual)):
                raise VisualCIBindingBlocked("ci_bridge_vps_refresh_identity_unverified")
        elif visual.get("name")!=upstream["name"]:
            raise VisualCIBindingBlocked("ci_bridge_refresh_identity_unverified")
        source=github_get(prefix+"/actions/runs/"+str(upstream["id"])+"/jobs?per_page=100")
        jobs=source.get("jobs") if isinstance(source,dict) else None
        if (not isinstance(jobs,list) or not 1<=len(jobs)<=100
            or source.get("total_count")!=len(jobs)
            or not any(isinstance(job,dict) and job.get("name")=="preflight"
                       and job.get("run_id")==upstream["id"] and job.get("head_sha")==assessed_commit
                       and job.get("status")=="completed" and job.get("conclusion")=="success"
                       for job in jobs)):
            raise VisualCIBindingBlocked("ci_bridge_refresh_preflight_unverified")
    elif visual.get("name")!=upstream["name"]:
        raise VisualCIBindingBlocked("ci_bridge_visual_run_unbound")
    ci=github_get(prefix+"/actions/runs/"+str(validation_run_id))
    if not isinstance(ci,dict) or not all((
        ci.get("id")==validation_run_id,
        ci.get("name")=="validate",
        ci.get("path")==VALIDATION_PATH,
        ci.get("event")=="push",
        ci.get("head_sha")==assessed_commit,
        ci.get("head_branch")=="main",
        ci.get("run_attempt")==1,
        ci.get("status")=="completed",
        ci.get("conclusion")=="success",
        (ci.get("repository") or {}).get("full_name")==repository,
    )):
        raise VisualCIBindingBlocked("ci_bridge_exact_validation_unverified")
    runs=github_get(prefix+"/actions/runs/"+str(validation_run_id)+"/jobs?per_page=100")
    jobs=runs.get("jobs") if isinstance(runs,dict) else None
    if (not isinstance(jobs,list) or type(runs.get("total_count")) is not int
            or not 1<=len(jobs)<=100 or len(jobs)!=runs["total_count"]):
        raise VisualCIBindingBlocked("ci_bridge_validation_jobs_unavailable")
    valid=set()
    for job in jobs:
        if not isinstance(job,dict) or not all((
            job.get("run_id")==validation_run_id,
            job.get("head_sha")==assessed_commit,
            job.get("status")=="completed",
            job.get("conclusion")=="success",
            isinstance(job.get("name"),str)
        )):
            raise VisualCIBindingBlocked("ci_bridge_validation_jobs_unverified")
        valid.add(job["name"])
    if not {"test","factory-acceptance"}.issubset(valid):
        raise VisualCIBindingBlocked("ci_bridge_required_jobs_missing")
    head=github_get(prefix+"/git/ref/heads/main")
    if not isinstance(head,dict) or (head.get("object") or {}).get("sha")!=assessed_commit:
        raise VisualCIBindingBlocked("ci_bridge_main_moved")
    # Only the trusted independent CI-proof input is derived. No statement
    # about Auth, access, full UX or E2E is made by this bridge.
    return {"workflow_run":ci}

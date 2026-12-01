"""Read-only admission of a delayed exact-SHA certification refresh.

The existing OIDC preflight may request a refresh but never stands in for
native schedule proof. No certificate, scheduler dispatch, Start or model
call is created by this module.
"""
import os
from urllib.parse import quote
from .independent_vps_schedule_proof import select_vps_schedule_proof, PUBLIC_KEY, VpsScheduleProofBlocked
from .visual_ci_source_bridge import REFRESH_NAMES, bind_exact_ci_source
from .independent_native_schedule_proof import NativeScheduleProofBlocked, select_native_schedule_proof
from .independent_recovery_evidence import SOURCE_FILES as RECOVERY_FILES
from .independent_operations_evidence import SOURCE_FILES as OPERATIONS_FILES
from .readiness_prewrite_guard import _statuses


def refresh_decision(*, repository, assessed_commit, event, validation_run_id, github_get, control_plane_get):
    upstream=event.get("workflow_run") if isinstance(event,dict) else None
    if not isinstance(upstream,dict) or upstream.get("name") not in REFRESH_NAMES:
        raise ValueError("certification_refresh_identity_invalid")
    bound=bind_exact_ci_source(repository=repository,assessed_commit=assessed_commit,
        actual_event=event,validation_run_id=validation_run_id,github_get=github_get)
    if not bound:
        raise ValueError("certification_refresh_ci_unbound")
    rows=control_plane_get("factory_product_readiness_certifications?select=repository,assessed_commit,state,is_current,report"
        "&repository=eq."+quote(repository,safe="")+"&assessed_commit=eq."+assessed_commit+
        "&state=eq.persisted&is_current=eq.true&limit=2")
    if not isinstance(rows,list) or len(rows)>1:
        raise ValueError("certification_refresh_current_ambiguous")
    if rows:
        row=rows[0]
        if (not isinstance(row,dict) or row.get("repository")!=repository or row.get("assessed_commit")!=assessed_commit
            or row.get("state")!="persisted" or row.get("is_current") is not True):
            raise ValueError("certification_refresh_current_unbound")
        statuses=_statuses(row.get("report"))
        if all(s=="passed" for s in statuses.values()):
            return {"run":False,"reason":"already_certified","paid_calls":0,"writes":0}
    try:
        proof=select_native_schedule_proof(repository=repository,assessed_commit=assessed_commit,
            github_get=github_get,source_files=RECOVERY_FILES|OPERATIONS_FILES,
            required_jobs=frozenset({"schedule-probe","alerts"}))
    except NativeScheduleProofBlocked as exc:
        if str(exc)!="no_matching_native_schedule_proof":
            raise
        if not os.environ.get(PUBLIC_KEY):
            return {"run":False,"reason":"waiting_native_schedule","paid_calls":0,"writes":0}
        try:
            proof=select_vps_schedule_proof(repository=repository,assessed_commit=assessed_commit,
                github_get=github_get,source_files=RECOVERY_FILES|OPERATIONS_FILES,
                required_jobs=frozenset({"schedule-probe","alerts"}),control_plane_get=control_plane_get)
        except NativeScheduleProofBlocked as failure:
            if str(failure)!="no_matching_vps_schedule_proof":
                raise
            return {"run":False,"reason":"waiting_verified_scheduler","paid_calls":0,"writes":0,
                    "vps_rejections":list(failure.rejections) if isinstance(failure,VpsScheduleProofBlocked) else []}
    return {"run":True,"reason":"native_schedule_available" if proof.source_kind=="github_native" else "vps_schedule_available","source_run_id":proof.run_id,
            "source_sha":proof.source_sha,"paid_calls":0,"writes":0}

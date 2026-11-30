"""Read-only authority for one superseded V2 Preview reference.

A SHA being an ancestor is insufficient: require the exact previous promotion
and the transactional V2 recovery receipt, scoped to the same run and journey.
This module cannot write GitHub refs, release, or mutate the Control Plane.
"""
from dataclasses import dataclass
from datetime import datetime
import re
from urllib.parse import quote
from uuid import UUID

_SHA = re.compile(r"[0-9a-f]{40}\Z")


@dataclass(frozen=True)
class RecoveredPreviewRef:
    run_id: str
    project_id: str
    journey_id: str
    change_set_id: str
    pr_number: int
    branch: str
    previous_commit: str
    candidate_commit: str
    current_main_sha: str


def _uuid(value):
    try:
        return isinstance(value, str) and str(UUID(value)) == value
    except ValueError:
        return False


def _sha(value):
    return isinstance(value, str) and _SHA.fullmatch(value) is not None


def _time(value):
    if not isinstance(value, str):
        raise ValueError("missing recovery timestamp")
    out = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if out.tzinfo is None:
        raise ValueError("missing recovery timezone")
    return out


def read_recovered_preview_ref(*, read, run_id, task_id, project_id, journey_id,
                               binding, metadata, pr_number, candidate_commit):
    """Return authority only from matching server-side audit rows; absence denies drift.

    The historical promotion may have null project/task columns (existing
    recorder behavior), but its run id, actor, branch and PR must be exact.
    The transactional supersession must carry all three relational IDs.
    """
    receipt = metadata.get("journey_candidate_recovery_v2")
    if not isinstance(receipt, dict) or not isinstance(binding, dict):
        return None
    change_set_id = metadata.get("change_set_id")
    previous = receipt.get("previous_commit")
    prefix = binding.get("preview_branch_prefix")
    if (not all(_uuid(x) for x in (run_id, task_id, project_id, journey_id, change_set_id))
        or metadata.get("source") != "change-set"
        or type(pr_number) is not int or pr_number < 1
        or binding.get("journey_id") != journey_id
        or binding.get("project_id") != project_id
        or binding.get("preview_base_ref") != "main"
        or binding.get("release_base_ref") != "main"
        or prefix != "preview/journey-" + journey_id[:8]
        or receipt.get("journey_id") != journey_id
        or receipt.get("candidate_commit") != candidate_commit
        or not _sha(previous) or not _sha(candidate_commit) or previous == candidate_commit
        or receipt.get("release_authorized") is not False
        or receipt.get("new_browser_evidence_required") is not True):
        return None
    branch = prefix + "-" + change_set_id
    common = ("factory_audit_events?select=run_id,project_id,task_id,actor_type,"
              "actor_ref,event_type,payload,created_at&run_id=eq." + quote(run_id, safe=""))
    def latest(event, actor):
        rows = read(common + "&event_type=eq." + event + "&actor_ref=eq." + actor
                    + "&order=created_at.desc,id.desc&limit=1")
        return rows[0] if isinstance(rows, list) and len(rows) == 1 and isinstance(rows[0], dict) else {}
    superseded = latest("journey.preview_candidate.superseded", "blocked-candidate-reconciler")
    promotion = latest("preview.promotion_completed", "preview-followup")
    s = superseded.get("payload")
    p = promotion.get("payload")
    if not isinstance(s, dict) or not isinstance(p, dict):
        return None
    if (superseded.get("run_id") != run_id or superseded.get("project_id") != project_id
        or superseded.get("task_id") != task_id or superseded.get("actor_type") != "system"
        or superseded.get("actor_ref") != "blocked-candidate-reconciler"
        or superseded.get("event_type") != "journey.preview_candidate.superseded"
        or s.get("journey_id") != journey_id or s.get("previous_commit") != previous
        or s.get("candidate_commit") != candidate_commit or not _sha(s.get("current_main_sha"))
        or s.get("release_authorized") is not False or s.get("old_evidence_preserved") is not True
        or s.get("new_browser_evidence_required") is not True
        or promotion.get("run_id") != run_id or promotion.get("project_id") not in (None, project_id)
        or promotion.get("task_id") not in (None, task_id) or promotion.get("actor_type") != "factory"
        or promotion.get("actor_ref") != "preview-followup"
        or promotion.get("event_type") != "preview.promotion_completed"
        or p.get("branch") != branch or p.get("candidate_commit") != previous
        or type(p.get("pr_number")) is not int or p["pr_number"] != pr_number):
        return None
    try:
        if _time(superseded.get("created_at")) != _time(receipt.get("at")):
            return None
        if _time(promotion.get("created_at")) >= _time(superseded.get("created_at")):
            return None
    except (ValueError, TypeError, OverflowError):
        return None
    return RecoveredPreviewRef(run_id, project_id, journey_id, change_set_id,
                               pr_number, branch, previous, candidate_commit, s["current_main_sha"])

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from .preview_eligibility import is_delivery_preview_run, is_quota_blocked_candidate

from .supabase_server import resolve_supabase_server_config
from .followup_execution_epoch import run_followup_epoch
from .followup_active_project_query import active_project_followup_query
from .candidate_pr_receipt import validate_create_pr_candidate
from .recovered_preview_ref import RecoveredPreviewRef, read_recovered_preview_ref
from .late_release_reassessment import LateReleaseEvidence, find_late_release_candidate


@dataclass(frozen=True)
class PreviewFollowupItem:
    run_id: str
    project_id: str
    project_key: str
    repository: str
    manifest: dict
    issue_number: int
    branch: str
    pr_number: int
    candidate_commit: str
    risk: dict
    execution_generation: int | None = None
    require_execution_generation: bool = False
    change_set_id: str | None = None
    journey_binding: dict | None = None
    request_id: str | None = None
    project_name: str | None = None
    recovered_preview_ref: RecoveredPreviewRef | None = None
    late_reassessment: LateReleaseEvidence | None = None
    experience_team_plan: dict | None = None


class SupabasePreviewFollowupQueue:
    """Read-only selector for one run that has green CI + quality gate evidence."""

    def __init__(self, *, url: str | None = None, secret_key: str | None = None, service_role_key: str | None = None, include_late_reassessment: bool = False) -> None:
        if type(include_late_reassessment) is not bool:
            raise ValueError("invalid late reassessment option")
        self.include_late_reassessment = include_late_reassessment
        cfg=resolve_supabase_server_config(url=url,secret_key=secret_key,service_role_key=service_role_key)
        self.url=cfg.url
        self.headers=cfg.headers

    def _get(self, path: str) -> list[dict]:
        req=urllib.request.Request(f"{self.url}/rest/v1/{path}",headers=self.headers,method="GET")
        try:
            with urllib.request.urlopen(req,timeout=30) as response:
                raw=response.read().decode()
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"control-plane read failed: {path} ({exc.code})") from exc
        return [] if not raw else json.loads(raw)

    def next_pending(self, *, exclude_run_ids: tuple[str, ...] = (), offset: int = 0, required_run_id: str | None = None) -> PreviewFollowupItem | None:
        # A paused or quota-blocked candidate must not starve active delivery.
        if (not isinstance(exclude_run_ids, tuple) or len(exclude_run_ids)>12
            or any(not isinstance(x,str) or not x.strip() for x in exclude_run_ids)):
            raise ValueError("invalid bounded Preview exclusion set")
        if type(offset) is not int or not 0 <= offset <= 1000000 or offset % 12:
            raise ValueError("invalid bounded Preview cursor position")
        if required_run_id is not None:
            if not isinstance(required_run_id,str):
                raise ValueError("invalid pinned Preview run ID")
            try:
                canonical=str(uuid.UUID(required_run_id))
            except ValueError:
                raise ValueError("invalid pinned Preview run ID") from None
            if canonical != required_run_id or offset or exclude_run_ids:
                raise ValueError("ambiguous or invalid pinned Preview selection")
        ignored=set(exclude_run_ids)
        query=active_project_followup_query(status="preview_ready",limit=50,offset=offset)
        if required_run_id is not None:
            query+="&id=eq."+quote(required_run_id,safe="")
        runs=self._get(query)
        cutoff=(datetime.now(timezone.utc)-timedelta(hours=24)).isoformat().replace("+00:00","Z")
        run=None
        late_reassessment=None
        for row in runs:
            if not isinstance(row,dict) or not isinstance(row.get("id"),str):
                raise RuntimeError("invalid Preview candidate identity")
            if required_run_id is not None and row["id"] != required_run_id:
                raise RuntimeError("Preview selection changed after probe")
            if row["id"] in ignored or not is_delivery_preview_run(row):
                continue
            blocks=self._get(
                "factory_deployments?select=run_id,metadata"
                "&environment=eq.preview&status=eq.blocked_quota"
                f"&run_id=eq.{quote(str(row['id']))}&created_at=gte.{cutoff}"
                "&order=created_at.desc&limit=20"
            )
            if is_quota_blocked_candidate(row,blocks):
                continue
            run=row
            break
        if run is None and self.include_late_reassessment:
            late = find_late_release_candidate(self._get, exclude_run_ids=exclude_run_ids, required_run_id=required_run_id)
            if late:
                run, late_reassessment = late
        if run is None:
            return None
        execution_generation, require_execution_generation = run_followup_epoch(run)
        run_id=str(run["id"])
        task_id=str(run["task_id"])
        candidate=str(run.get("candidate_commit") or "")
        branch=str(run.get("branch_name") or "")
        issue_data=(run.get("metadata") or {}).get("github_issue") or {}
        issue_number=int(issue_data.get("number") or 0)
        if not candidate or not branch or issue_number < 1:
            raise RuntimeError("preview_ready run is missing candidate, branch, or GitHub issue binding")

        tasks=self._get(f"factory_tasks?select=project_id,risk&id=eq.{quote(task_id)}&limit=1")
        if not tasks:
            raise RuntimeError("preview_ready run task was not found")
        project_id=str(tasks[0]["project_id"])
        projects=self._get(f"factory_projects?select=project_key,name,repository,manifest&id=eq.{quote(project_id)}&limit=1")
        if not projects or not projects[0].get("repository"):
            raise RuntimeError("preview_ready run project repository is not configured")

        usage=self._get(f"factory_tool_usage?select=metadata&run_id=eq.{quote(run_id)}&operation=eq.create_pr&order=created_at.desc&limit=1")
        if not usage:
            raise RuntimeError("preview_ready run has no durable PR evidence")
        pr_meta=usage[0].get("metadata") or {}
        pr_number=int(pr_meta.get("pr") or 0)
        head_sha=str(pr_meta.get("head_sha") or "")
        validate_create_pr_candidate(
            read=self._get,run_id=run_id,pr_number=pr_number,
            original_head=head_sha,candidate_commit=candidate,
            run_metadata=run.get("metadata") or {},
        )

        gate=self._get(f"factory_evaluations?select=status,baseline_ref,result&run_id=eq.{quote(run_id)}&eval_type=eq.quality_gate&status=eq.success&order=created_at.desc&limit=1")
        if not gate:
            raise RuntimeError("preview_ready run has no successful quality gate evidence")
        gate_row=gate[0]
        if str(gate_row.get("baseline_ref") or "") != candidate or (gate_row.get("result") or {}).get("passed") is not True:
            raise RuntimeError("quality gate evidence does not match preview candidate")

        project=projects[0]
        journey_binding=None; request_id=None; recovered_preview_ref=None
        journey_id=(run.get("journey_id") or (run.get("metadata") or {}).get("journey_id"))
        if journey_id is not None:
            journeys=self._get("factory_journeys?select=id,project_id,request_id,binding,execution_generation,state"
                "&id=eq."+quote(str(journey_id),safe="")+"&limit=1")
            if len(journeys)!=1 or journeys[0].get("project_id")!=project_id:
                raise RuntimeError("Preview journey identity is cross-project or unavailable")
            journey=journeys[0]
            if journey.get("execution_generation")!=execution_generation or journey.get("state") not in ("executing","preview_verified","awaiting_release"):
                raise RuntimeError("Preview journey epoch or state is invalid")
            journey_binding=journey.get("binding"); request_id=journey.get("request_id")
            if not isinstance(journey_binding,dict) or not isinstance(request_id,str):
                raise RuntimeError("Preview journey binding unavailable")
            # Only an executing, transactionally recovered V2 journey may
            # advance a formerly verified Preview ref. Read-only; no requeue.
            if journey.get("state") == "executing":
                recovered_preview_ref=read_recovered_preview_ref(
                    read=self._get,run_id=run_id,task_id=task_id,project_id=project_id,
                    journey_id=str(journey_id),binding=journey_binding,
                    metadata=run.get("metadata") or {},pr_number=pr_number,
                    candidate_commit=candidate)
        # New experience contracts are read from the actual bound Change Set,
        # never from a project-global planning snapshot.
        change_set_id=str((run.get("metadata") or {}).get("change_set_id") or "") or None
        experience_team_plan=None
        if change_set_id:
            sets=self._get("factory_change_sets?select=id,project_id,team_plan_id,release_run_id,candidate_commit"
                "&id=eq."+quote(change_set_id,safe="")+"&limit=1")
            if (len(sets)!=1 or sets[0].get("project_id")!=project_id
                or sets[0].get("release_run_id")!=run_id
                or sets[0].get("candidate_commit")!=candidate
                or not sets[0].get("team_plan_id")):
                raise RuntimeError("Preview candidate Change Set plan binding unavailable")
            plans=self._get("factory_execution_team_plans?select=id,project_id,plan"
                "&id=eq."+quote(str(sets[0]["team_plan_id"]),safe="")+"&limit=1")
            if len(plans)!=1 or plans[0].get("project_id")!=project_id or not isinstance(plans[0].get("plan"),dict):
                raise RuntimeError("Preview candidate execution team plan unavailable")
            experience_team_plan=plans[0]["plan"]
        return PreviewFollowupItem(
            run_id=run_id,project_id=project_id,project_key=str(project["project_key"]),repository=str(project["repository"]),
            manifest=project.get("manifest") or {},issue_number=issue_number,branch=branch,pr_number=pr_number,candidate_commit=candidate,
            project_name=project.get("name"),
            risk=tasks[0].get("risk") or {},
            execution_generation=execution_generation,
            require_execution_generation=require_execution_generation,
            change_set_id=change_set_id,
            experience_team_plan=experience_team_plan,
            journey_binding=journey_binding,request_id=request_id,
            recovered_preview_ref=recovered_preview_ref,
            late_reassessment=late_reassessment,
        )

    def require_current_late_reassessment(self, item: PreviewFollowupItem) -> None:
        if item.late_reassessment is None:
            raise ValueError("late reassessment proof missing")
        selected = find_late_release_candidate(self._get, required_run_id=item.run_id)
        if selected is None or selected[1] != item.late_reassessment:
            raise RuntimeError("late release evidence or report changed during verification")

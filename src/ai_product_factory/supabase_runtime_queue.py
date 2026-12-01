from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from urllib.parse import quote

from .reviewed_greenfield_plan import admit_reviewed_plan, verify_reviewed_plan_source
from .runtime_worker import RuntimeQueue, StageEvidence, WorkItem
from .agent_scheduler import AgentProfile
from .project_brain import build_project_brain_graph
from .traceability import build_requirement_trace
from .definition_of_done import compile_definition_of_done
from .execution_team_planner import build_execution_team_plan
from .supabase_server import resolve_supabase_server_config
from .github_rest import GitHubRestAdapter
from .pinned_nonproduction_target import PinnedNonproductionTarget
from .source_scope_admission import SourceScopeBlocked
from .planning_replay_guard import PlanningReplayBlocked, find_same_source_empty_planning
from .candidate_source_evidence import (
    collect_candidate_source_evidence,
    latest_authorization_excerpt,
    source_issue_scope_alignment,
)
from .product_stage_output_contract import (
    assert_executed_product_stage_output, NON_ACTIONABLE_PLANNING_EVIDENCE,
)
from .journey_delivery_binding import JourneyBinding, JourneyBindingBlocked


_EMPTY_PLAN_ERROR = "planning has no actionable tasks or decisions"
_BUDGET_PLAN_ERROR = "reserved provider cost exceeds remaining budget"


def _verified_platform_empty_plan_checkpoint(source_metadata: object, proof: object) -> bool:
    """Fail-closed typed receipt; independent live source verification follows the claim."""
    if not isinstance(source_metadata, dict) or not isinstance(proof, dict):
        return False
    stages = source_metadata.get("stage_evidence")
    if not isinstance(stages, dict):
        return False
    planning = stages.get("planning")
    if not isinstance(planning, dict) or planning.get("status") != "failed":
        return False
    receipt = planning.get("output")
    source_sha = proof.get("source_commit")
    return (
        source_metadata.get("error") == _EMPTY_PLAN_ERROR
        and source_metadata.get("source") == "factory-console"
        and proof.get("source_failure") == "planning_non_actionable"
        and isinstance(source_sha, str)
        and re.fullmatch(r"[0-9a-f]{40}", source_sha) is not None
        and isinstance(receipt, dict)
        and receipt.get("assessed_commit") == source_sha
        and receipt.get("reason_code") == "planning_non_actionable"
        and receipt.get("observed_model_response") is True
        and type(receipt.get("tasks_count")) is int and receipt["tasks_count"] == 0
        and type(receipt.get("decisions_count")) is int and receipt["decisions_count"] == 0
        and receipt.get("implementation_completed") is False
        and receipt.get("requires_scope_reconciliation") is True
        and all(
            isinstance(stages.get(stage), dict)
            and stages[stage].get("status") == "completed"
            for stage in ("reconciliation", "gap_analysis")
        )
    )


def _assert_changed_platform_source_for_empty_plan(context: dict) -> None:
    """Never pay again on the original SHA or an uninspected, unbound issue."""
    origin = context.get("_verified_resume_origin")
    if not isinstance(origin, dict) or origin.get("source_failure") != "planning_non_actionable":
        return
    facts = context.get("current_state_facts")
    candidate = facts.get("live_candidate") if isinstance(facts, dict) else None
    if not isinstance(candidate, dict):
        raise PermissionError("planning resume exact-source context missing")
    source = candidate.get("source_evidence")
    admission = candidate.get("source_admission")
    sha = candidate.get("sha")
    if (
        not isinstance(sha, str)
        or re.fullmatch(r"[0-9a-f]{40}", sha) is None
        or sha == origin.get("source_commit")
        or candidate.get("main_sha") != sha
        or not isinstance(source, dict)
        or source.get("assessed_commit") != sha
        or source.get("status") != "bounded_source_inspected"
        or type(source.get("issue_reference")) is not int
        or source["issue_reference"] < 1
        or not isinstance(admission, dict)
        or admission.get("assessed_commit") != sha
        or admission.get("code_inspected") is not True
    ):
        raise PermissionError("planning resume requires changed issue-scoped inspected source")



class SupabaseRuntimeQueue(RuntimeQueue):
    """Server-side REST/RPC adapter for the durable runtime queue."""
    def __init__(self, *, url: str | None = None, service_role_key: str | None = None) -> None:
        cfg=resolve_supabase_server_config(url=url,service_role_key=service_role_key)
        self.url=cfg.url
        self.key=cfg.key
        self.headers=cfg.headers

    def _get(self, path: str):
        req=urllib.request.Request(f"{self.url}/rest/v1/{path}",method="GET",headers=self.headers)
        try:
            with urllib.request.urlopen(req,timeout=30) as response:
                raw=response.read().decode()
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"control-plane read failed: {path} ({exc.code})") from exc
        return [] if not raw else json.loads(raw)

    def _rpc(self, name: str, payload: dict):
        req=urllib.request.Request(f"{self.url}/rest/v1/rpc/{name}",data=json.dumps(payload).encode(),method="POST",headers={**self.headers,"Content-Type":"application/json"})
        try:
            with urllib.request.urlopen(req,timeout=30) as response:
                raw=response.read().decode()
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"control-plane RPC failed: {name} ({exc.code})") from exc
        return None if not raw else json.loads(raw)


    def rebuild_team_plan(self,source_run_id:str,profiles:tuple[AgentProfile,...])->dict:
        if not source_run_id.strip():
            raise ValueError("source run id is required")
        runs=self._get(
            "factory_runs?select=id,task_id&id=eq."+source_run_id+"&limit=1"
        )
        if len(runs)!=1:
            raise ValueError("source run not found")
        tasks=self._get(
            "factory_tasks?select=id,project_id&id=eq."+str(runs[0]["task_id"])+"&limit=1"
        )
        if len(tasks)!=1:
            raise ValueError("source task not found")
        projects=self._get(
            "factory_projects?select=id,manifest&id=eq."+str(tasks[0]["project_id"])+"&limit=1"
        )
        if len(projects)!=1:
            raise ValueError("source project not found")
        manifest=projects[0].get("manifest")
        engineering_plan=manifest.get("engineering_plan") if isinstance(manifest,dict) else None
        if not isinstance(engineering_plan,dict) or not isinstance(engineering_plan.get("tasks"),list):
            raise ValueError("persisted engineering plan is unavailable")
        plan=build_execution_team_plan(engineering_plan,profiles)
        recorded=self._rpc("factory_record_execution_team_plan",{"p_run_id":source_run_id,"p_plan":plan}) or {}
        out={"status":recorded.get("status") or plan.get("status"),"team_plan_id":recorded.get("id"),"plan":plan}
        if recorded.get("id") and recorded.get("status")=="ready":
            materialized=self._rpc("factory_materialize_change_set",{"p_team_plan_id":recorded["id"]}) or {}
            out["change_set"]=materialized
        return out

    def retry_failed_run(self,source_run_id:str,reason:str)->dict:
        source_run_id=source_run_id.strip()
        reason=reason.strip()
        if not source_run_id:
            raise ValueError("source run id is required")
        if not reason:
            raise ValueError("retry reason is required")
        data=self._rpc("factory_retry_failed_run",{"p_source_run_id":source_run_id,"p_reason":reason})
        if not isinstance(data,dict):
            raise RuntimeError("retry RPC returned an invalid response")
        return data

    def resume_failed_journey_v2(self, journey_id: str) -> dict:
        """Queue the one native, fenced recovery allowed for a V2 journey.

        This is deliberately separate from the legacy retry RPC: a V2 run
        carries an immutable request and delivery capability which the legacy
        retry predates and therefore cannot safely reconstruct.
        """
        from uuid import UUID
        try:
            journey_id = str(UUID(journey_id))
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValueError("journey id is invalid") from exc
        result = self._rpc("factory_resume_failed_journey_v2", {"p_journey_id": journey_id})
        if not isinstance(result, dict) or result.get("journey_id") != journey_id:
            raise RuntimeError("journey recovery receipt is invalid")
        return result

    def recover_failed_journeys_v2(self, limit: int = 4) -> dict:
        """Bounded recovery of unique, currently eligible V2 journeys only.

        Old failed runs remain immutable evidence. A superseded or
        preview-verified journey must never be replayed because of its history.
        The SQL RPC still owns the authoritative transactional eligibility fence.
        """
        if type(limit) is not int or not 1 <= limit <= 8:
            raise ValueError("journey recovery limit is invalid")
        # Overfetch to avoid duplicate historical runs consuming the entire
        # bounded candidate window; no unbounded pagination or paid calls.
        rows = self._get("factory_runs?select=journey_id&status=eq.failed&journey_id=not.is.null"
                         "&metadata->>error=eq.planning%20has%20no%20actionable%20tasks%20or%20decisions"
                         "&order=created_at.asc&limit=" + str(limit * 8))
        if not isinstance(rows, list):
            raise RuntimeError("journey recovery failed-run lookup is invalid")
        from uuid import UUID
        ids = []
        for row in rows:
            ident = row.get("journey_id") if isinstance(row, dict) else None
            if not isinstance(ident, str):
                continue
            try:
                # IDs enter a PostgREST filter; canonical UUID validation
                # prevents malformed historical metadata from changing it.
                canonical = str(UUID(ident))
            except (ValueError, AttributeError):
                continue
            if canonical == ident and canonical not in ids:
                ids.append(canonical)
        if not ids:
            return {"attempted": 0, "queued": 0, "outcomes": [], "ineligible_skipped": 0}
        # The explicit state filter prevents the repeated 409s observed on
        # superseded and preview_verified journeys. RPC still validates epoch,
        # policy, provenance, active work and state under its own locks.
        eligible_rows = self._get(
            "factory_journeys?select=id,state&id=in.(" + ",".join(ids) + ")"
            + "&state=in.(source_bound,executing)"
        )
        if not isinstance(eligible_rows, list):
            raise RuntimeError("journey recovery eligibility lookup is invalid")
        eligible = {
            row.get("id") for row in eligible_rows
            if isinstance(row, dict)
            and row.get("state") in {"source_bound", "executing"}
            and row.get("id") in ids
        }
        outcomes = []
        skipped = 0
        for journey_id in ids:
            if journey_id not in eligible:
                skipped += 1
                continue
            if len(outcomes) >= limit:
                break
            try:
                receipt = self.resume_failed_journey_v2(journey_id)
                outcomes.append({"journey_id": journey_id,
                                 "status": "queued" if receipt.get("created") else "already_queued",
                                 "run_id": receipt.get("run_id")})
            except RuntimeError as exc:
                outcomes.append({"journey_id": journey_id, "status": "not_eligible",
                                 "reason": str(exc)[:96]})
        return {"attempted": len(outcomes),
                "queued": sum(x["status"] == "queued" for x in outcomes),
                "outcomes": outcomes, "ineligible_skipped": skipped}

    def bind_journey_source_v2(self, *, project_key: str, request_id: str,
                               expected_generation: int, expected_policy_version: int,
                               binding: dict) -> dict:
        """Commit an already GitHub-verified V2 binding; never creates it from text."""
        from uuid import UUID
        if not isinstance(project_key, str) or not project_key.strip():
            raise ValueError("project key is required")
        try:
            UUID(request_id)
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValueError("request id is invalid") from exc
        if type(expected_generation) is not int or expected_generation < 1 or type(expected_policy_version) is not int or expected_policy_version < 1:
            raise ValueError("journey binding epoch is invalid")
        if not isinstance(binding, dict):
            raise ValueError("journey binding is required")
        result = self._rpc("factory_bind_journey_source_v2", {
            "p_project_key": project_key, "p_request_id": request_id,
            "p_expected_generation": expected_generation,
            "p_expected_policy_version": expected_policy_version, "p_binding": binding,
        })
        if not isinstance(result, dict) or result.get("state") != "source_bound":
            raise RuntimeError("journey source binding receipt is invalid")
        return result

    def record_journey_source_evidence_v2(self, *, journey_id: str, binding: dict) -> dict:
        result = self._rpc("factory_record_journey_source_evidence_v2", {
            "p_journey_id": journey_id, "p_repository": binding["repository"],
            "p_source_ref": binding["source_ref"], "p_source_commit": binding["source_commit"],
            "p_policy_digest": binding["policy_digest"], "p_proof_digest": binding["source_proof_digest"],
            "p_generation": binding["execution_generation"],
        })
        if not isinstance(result, dict) or result.get("journey_id") != journey_id:
            raise RuntimeError("journey source evidence receipt is invalid")
        return result

    def pending_journeys_v2(self, limit: int = 4) -> list[dict]:
        if type(limit) is not int or not 1 <= limit <= 8:
            raise ValueError("journey resolver limit is invalid")
        rows = self._get("factory_journeys?select=id,project_id,request_id,state,request_source,issue_repository,issue_number"
                         "&state=in.(intake_accepted,awaiting_source)&order=created_at.asc&limit=" + str(limit))
        return rows if isinstance(rows, list) else []

    def resolve_pending_journeys_v2(self, *, github_factory, limit: int = 4) -> dict:
        """Existing runner lane: bind vetted source, then leave wake recovery durable."""
        from .journey_delivery_binding import resolve_pending_main_snapshot, JourneyBindingBlocked
        outcomes=[]
        for journey in self.pending_journeys_v2(limit):
            project_id=journey.get("project_id")
            if not isinstance(project_id,str):
                continue
            projects=self._get("factory_projects?select=id,project_key,repository,manifest,is_active&id=eq."+quote(project_id,safe="")+"&limit=1")
            controls=self._get("factory_project_execution_controls?select=project_id,state,generation,version&project_id=eq."+quote(project_id,safe="")+"&limit=1")
            if len(projects)!=1 or len(controls)!=1:
                outcomes.append({"journey_id":journey.get("id"),"status":"awaiting_source","reason":"control_plane_identity_unavailable"});continue
            project,control=projects[0],controls[0]
            try:
                github=github_factory(project["repository"])
                try:
                    binding=resolve_pending_main_snapshot(journey=journey,project=project,control=control,github=github)
                except JourneyBindingBlocked as exc:
                    if str(exc)!="journey_source_preview_pin_mismatch":
                        raise
                    from .terminal_journey_refresh import refresh_terminal_source
                    rotation=refresh_terminal_source(queue=self,github=github,project=project,
                        control=control,journey=journey)
                    projects=self._get("factory_projects?select=id,project_key,repository,manifest,is_active&id=eq."+quote(project_id,safe="")+"&limit=1")
                    controls=self._get("factory_project_execution_controls?select=project_id,state,generation,version&project_id=eq."+quote(project_id,safe="")+"&limit=1")
                    if len(projects)!=1 or len(controls)!=1:
                        raise JourneyBindingBlocked("journey_terminal_refresh_control_unavailable")
                    project,control=projects[0],controls[0]
                    policy=project.get("manifest",{}).get("journey_delivery_binding_v2",{})
                    if (control.get("generation")!=rotation["generation"]
                        or control.get("version")!=rotation["version"]
                        or policy.get("digest")!=rotation["policy_digest"]):
                        raise JourneyBindingBlocked("journey_terminal_refresh_control_changed")
                    binding=resolve_pending_main_snapshot(journey=journey,project=project,control=control,github=github)
                self.record_journey_source_evidence_v2(journey_id=journey["id"], binding=binding)
                receipt=self.bind_journey_source_v2(project_key=project["project_key"],request_id=journey["request_id"],
                    expected_generation=control["generation"],expected_policy_version=binding["policy_version"],binding=binding)
                outcomes.append({"journey_id":journey["id"],"status":"source_bound","run_id":receipt.get("run_id")})
            except (JourneyBindingBlocked, PermissionError, RuntimeError) as exc:
                # A resolver failure is recoverable and retains the same journey/request.
                outcomes.append({"journey_id":journey.get("id"),"status":"awaiting_source","reason":str(exc)[:120]})
        return {"resolved":sum(x["status"]=="source_bound" for x in outcomes),"outcomes":outcomes}

    def settle_terminal_security_repairs(self, *, apply: bool = False, limit: int = 8) -> dict:
        if type(apply) is not bool or type(limit) is not int or not 1 <= limit <= 20:
            raise ValueError("invalid terminal repair settlement request")
        receipt=self._rpc("factory_settle_terminal_security_repairs_v1",{"p_limit":limit,"p_apply":apply})
        if (not isinstance(receipt,dict) or receipt.get("status")!="ok"
            or receipt.get("applied") is not apply or type(receipt.get("settled")) is not int
            or type(receipt.get("eligible")) is not int or not isinstance(receipt.get("receipts"),list)):
            raise RuntimeError("terminal security settlement receipt invalid")
        return receipt

    def recover_expired(self,max_attempts:int=3)->dict:
        data=self._rpc("factory_recover_expired_runs",{"p_max_attempts":max_attempts})
        return data or {"requeued":0,"failed":0}

    def resume_resolved_decisions(self)->dict:
        data=self._rpc("factory_resume_resolved_decisions",{})
        if not isinstance(data,dict):
            raise RuntimeError("decision resume RPC returned an invalid response")
        return data

    def reconcile_terminal_descendants(self)->dict:
        data=self._rpc("factory_reconcile_terminal_task_descendants",{})
        if not isinstance(data,dict):
            raise RuntimeError("terminal descendant reconciliation returned an invalid response")
        return data

    def assert_execution_epoch(self, item: WorkItem) -> None:
        if type(item.execution_generation) is not int or item.execution_generation < 1:
            raise RuntimeError("missing project execution generation; refusing side effects")
        if not item.worker_id:
            raise RuntimeError("missing claimed worker identity")
        self._rpc("factory_assert_claimed_run_epoch",{
            "p_project_id":item.project_id,
            "p_generation":item.execution_generation,
            "p_run_id":item.run_id,
            "p_worker_id":item.worker_id,
        })

    def _reconciliation_context(self, project_id: str, original: dict) -> dict:
        """Resolve an existing project's *durable* snapshot after a claimed run.

        This is strictly scoped to the claimed project. Historical verification
        events (e.g. browser-only observations) are not a full project baseline.
        Database-read failure or absent evidence must NOT fabricate a snapshot:
        the ProductStageExecutor will reject before making a model call.
        """
        context = dict(original)
        project_ref = quote(project_id, safe="")
        if not isinstance(context.get("state_snapshot"), dict):
            try:
                rows = self._get(
                    "factory_project_state_snapshots?"
                    "select=id,observed_stage,summary,evidence,gaps,constraints,source_status,created_at"
                    "&project_id=eq." + project_ref
                    + "&observed_stage=neq.verification&order=created_at.desc&limit=6"
                )
            except (RuntimeError, ValueError, TypeError):
                rows = []
            if isinstance(rows, list):
                for row in rows[:6]:
                    if not isinstance(row, dict):
                        continue
                    # Recheck the returned stage, even when SQL was filtered:
                    # a mocked/corrupted response must not promote a browser-only
                    # verification record into a durable project baseline.
                    if row.get("observed_stage") == "verification":
                        continue
                    summary = row.get("summary")
                    evidence = row.get("evidence")
                    source_status = row.get("source_status")
                    if not isinstance(summary, str) or not summary.strip():
                        continue
                    if not (
                        (isinstance(evidence, (dict, list)) and bool(evidence))
                        or (isinstance(source_status, dict) and bool(source_status))
                    ):
                        continue
                    snapshot = {
                        "snapshot_id": row.get("id"),
                        "observed_stage": row.get("observed_stage"),
                        "recorded_at": row.get("created_at"),
                        "summary": summary,
                        "evidence": evidence if isinstance(evidence, (dict, list)) else [],
                        "gaps": row.get("gaps") if isinstance(row.get("gaps"), (dict, list)) else [],
                        "constraints": row.get("constraints") if isinstance(row.get("constraints"), (dict, list)) else [],
                        "source_status": source_status if isinstance(source_status, dict) else {},
                        "provenance": "historical_control_plane_snapshot_not_live_github",
                    }
                    # A single product prompt must not absorb an unbounded audit payload.
                    if len(json.dumps(snapshot, ensure_ascii=False).encode("utf-8")) <= 32768:
                        context["state_snapshot"] = snapshot
                        break

        # Current Control Plane task statuses take precedence over historical
        # 'known_pending' guesses. App capabilities retain their verification
        # timestamp and are *not* proof of the present GitHub PR head.
        facts = {"source": "durable_control_plane_not_live_github"}
        try:
            tasks = self._get(
                "factory_tasks?select=external_key,title,status,updated_at"
                "&project_id=eq." + project_ref
                + "&order=created_at.desc&limit=24"
            )
        except (RuntimeError, ValueError, TypeError):
            tasks = None
        if isinstance(tasks, list):
            facts["recent_tasks"] = [
                {
                    "external_key": row.get("external_key"),
                    "title": row.get("title"),
                    "status": row.get("status"),
                    "updated_at": row.get("updated_at"),
                }
                for row in tasks[:24]
                if isinstance(row, dict) and isinstance(row.get("status"), str)
            ]
        try:
            access = self._get(
                "factory_project_github_access?"
                "select=status,repository,observed_capabilities,last_verified_at"
                "&project_id=eq." + project_ref + "&limit=1"
            )
        except (RuntimeError, ValueError, TypeError):
            access = None
        if isinstance(access, list) and len(access) == 1 and isinstance(access[0], dict):
            row = access[0]
            facts["github_access"] = {
                "status": row.get("status"),
                "repository": row.get("repository"),
                "observed_capabilities": row.get("observed_capabilities")
                    if isinstance(row.get("observed_capabilities"), dict) else {},
                "last_verified_at": row.get("last_verified_at"),
                "live_github_head_verified": False,
            }
        # Preserve the exact release's global-readiness obligations when
        # preparing a later, independently authorized continuation. This is
        # passive evidence, never a worker claim or paid-model authorization.
        from .post_release_readiness import observe_manifest_release
        manifest = context.get("manifest")
        followup = observe_manifest_release(
            get=self._get, project_id=project_id, manifest=manifest
        )
        if followup is not None:
            facts["global_product_readiness"] = followup
        context["current_state_facts"] = facts
        return context

    @staticmethod
    def _github_for_project(project: dict) -> GitHubRestAdapter:
        """Use one ephemeral, repository-scoped GitHub App token on native VPS.

        The token lives only in memory, never argv/env/files, logs or prompts.
        GitHub Actions keeps the original OIDC installation-token path.
        """
        repository = project.get("repository")
        if not isinstance(repository, str) or "/" not in repository:
            raise PermissionError("project repository identity unavailable")
        if (os.environ.get("GITHUB_ACTIONS", "").lower() == "true"
                or os.environ.get("FACTORY_PRIMARY_MODEL_PROVIDER") != "infodive_ibm_cloud"
                or os.environ.get("FACTORY_INFODIVE_VPS_WORKER_ENABLED") != "true"):
            return GitHubRestAdapter(repository=repository)
        project_key = project.get("project_key")
        if (not isinstance(project_key, str) or not project_key.strip()
                or not isinstance(project.get("id"), str)):
            raise PermissionError("native Product Stage project identity missing")
        from .vps_github_app import VpsGitHubAppUnavailable, mint_vps_github_app_token
        try:
            temporary_token = mint_vps_github_app_token(repository, project_key)
        except VpsGitHubAppUnavailable:
            raise PermissionError("native Product Stage GitHub App unavailable") from None
        return GitHubRestAdapter(repository=repository, token=temporary_token)

    def _live_claimed_candidate_context(self, project_id: str, context: dict, *, run_id: str) -> dict:
        """Keep OWNER source precedence; verify a claimed operator recovery independently."""
        try:
            return self._live_candidate_context(project_id, context)
        except SourceScopeBlocked as exc:
            if exc.code != "greenfield_owner_continuation_required":
                raise
            manifest = context.get("manifest") if isinstance(context, dict) else None
            if (not isinstance(manifest, dict)
                    or manifest.get("source") != "factory-console"
                    or manifest.get("onboarding_mode") != "greenfield"
                    or not isinstance(manifest.get("bootstrap_request_id"), str)):
                raise
            rows = self._get(
                "factory_projects?select=id,project_key,repository,project_kind,manifest"
                "&id=eq." + quote(project_id, safe="") + "&limit=2"
            )
            if (not isinstance(rows, list) or len(rows) != 1
                    or not isinstance(rows[0], dict)
                    or rows[0].get("id") != project_id):
                raise SourceScopeBlocked("operator_recovery_lineage_unverified")
            from .operator_blocked_recovery_source import inspect_operator_sql_recovery
            repo = rows[0].get("repository")
            if not isinstance(repo, str) or not repo.strip():
                raise SourceScopeBlocked("operator_recovery_lineage_unverified")
            github = self._github_for_project(rows[0])
            return inspect_operator_sql_recovery(
                project=rows[0], context=context, run_id=run_id,
                get=self._get, github=github,
            )

    def _live_candidate_context(self, project_id: str, context: dict) -> dict:
        """Read live candidate evidence before paid reconciliation; no GitHub writes."""
        rows = self._get(
            "factory_projects?select=id,project_key,repository,project_kind,manifest"
            "&id=eq." + quote(project_id, safe="") + "&limit=1"
        )
        if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
            raise PermissionError("reconciliation requires exact durable project identity")
        project = rows[0]
        repo = project.get("repository")
        manifest = project.get("manifest")
        if project.get("project_kind") == "platform":
            # Platform products (including the Factory itself) use an exact
            # GitHub main snapshot. The CRM-only open Preview PR target must
            # never be invented or imposed on these projects.
            from .platform_source_context import live_platform_source_context
            if not isinstance(repo, str) or "/" not in repo:
                raise PermissionError("platform reconciliation has no repository identity")
            github = self._github_for_project(project)
            return live_platform_source_context(project=project, context=context, github=github)
        if project.get("project_kind") == "greenfield":
            from .greenfield_source_context import live_greenfield_source_context
            if not isinstance(repo, str) or "/" not in repo:
                raise PermissionError("greenfield reconciliation has no repository identity")
            if (not isinstance(manifest, dict)
                or manifest.get("source") != "factory-console"
                or manifest.get("onboarding_mode") != "greenfield"
                or not isinstance(manifest.get("continuation_request"), dict)
                or manifest["continuation_request"].get("source") != "github-owner"):
                raise SourceScopeBlocked("greenfield_owner_continuation_required")
            github = self._github_for_project(project)
            return live_greenfield_source_context(
                project=project, context=context, github=github,
            )
        if project.get("project_kind") != "existing":
            raise PermissionError("live candidate reconciliation requires an existing or platform project")
        target = PinnedNonproductionTarget.parse(
            manifest.get("delivery_target") if isinstance(manifest, dict) else None,
            repository=repo,
        )
        github = self._github_for_project(project)
        target.verify(github)
        main_sha = github.get_branch_sha("main")
        governance = {}
        for path in ("AGENTS.md", "docs/codex/CURRENT_TASK.md"):
            text = github.get_file_text(path, ref=target.sha)
            if not text.strip() or len(text.encode("utf-8")) > 65536:
                raise PermissionError("repository governance missing or oversized")
            governance[path] = text
        request = (
            manifest.get("continuation_request", {}).get("summary")
            if isinstance(manifest.get("continuation_request"), dict)
            else None
        )
        alignment = source_issue_scope_alignment(
            governance["docs/codex/CURRENT_TASK.md"], request, repository=repo,
        )
        if alignment["status"] == "conflict":
            # An OWNER Start does not override a different repository write
            # authorization. This preflight happens before any paid stage.
            raise SourceScopeBlocked("source_authorization_issue_mismatch")
        active_task = latest_authorization_excerpt(governance["docs/codex/CURRENT_TASK.md"])
        if active_task is not None and len(active_task.encode("utf-8")) > 16000:
            raise SourceScopeBlocked("source_active_scope_oversized")
        # Full CURRENT_TASK was fetched at the exact SHA. Historical tasks
        # should not become new model priorities or increase paid prompt cost.
        model_governance = {
            **governance,
            "docs/codex/CURRENT_TASK.md": (
                "# Latest authorized task only; older sections are historical.\n"
                + (active_task or "No recognized authorization: do not infer write scope.")
            ),
        }
        source_evidence = collect_candidate_source_evidence(
            governance["docs/codex/CURRENT_TASK.md"], github, sha=target.sha,
            continuation_request=request,
        )
        candidate = {
            "repository": repo,
            "pr_number": target.candidate_pr_number,
            "branch": target.branch,
            "sha": target.sha,
            "main_sha": main_sha,
            "observed_from": "live_github_app_exact_candidate",
            "verified_open_pr": {
                "state": "open", "base_ref": "main", "head_ref": target.branch,
                "head_sha": target.sha, "verified": True,
            },
            "governance": model_governance,
            "governance_selection": "exact_sha_latest_authorized_section_only",
            "source_evidence": source_evidence,
        }
        enriched = dict(context)
        facts = dict(enriched.get("current_state_facts") or {})
        access = facts.get("github_access")
        if isinstance(access, dict):
            facts["github_access"] = {
                **access, "live_github_head_verified": True,
                "verified_candidate_sha": target.sha,
            }
        facts["live_candidate"] = candidate
        enriched["current_state_facts"] = facts
        return enriched


    def _planning_resume_context(
        self, run_id: str, task_id: str, project_id: str,
        epoch: int, original: dict,
    ) -> dict:
        """Hydrate verified same-run paid stages without calling the provider.

        A durable retry receipt by itself is insufficient: compare the immutable
        source and snapshot with live project state on the claimed epoch.
        """
        import uuid
        def valid_uuid(value):
            if not isinstance(value, str):
                return False
            try:
                return str(uuid.UUID(value)) == value
            except ValueError:
                return False

        claimed = self._get(
            "factory_runs?select=id,task_id,journey_id,status,metadata"
            "&id=eq." + quote(run_id,safe="") + "&limit=2"
        )
        if (not isinstance(claimed,list) or len(claimed)!=1
                or claimed[0].get("id")!=run_id
                or claimed[0].get("task_id")!=task_id
                or claimed[0].get("status")!="running"):
            raise PermissionError("planning resume claim cannot be verified")
        md=claimed[0].get("metadata")
        if not isinstance(md,dict):
            raise PermissionError("planning resume metadata invalid")
        proof=md.get("resume_checkpoint")
        if proof is None:
            return original  # Ordinary planning-only runs are unchanged.
        if isinstance(proof,dict) and proof.get("schema") == "journey_v2_stale_released_plan_recovery_v1":
            from .stale_released_plan_recovery import verify_checkpoint
            return verify_checkpoint(get=self._get, run_id=run_id, task_id=task_id,
                project_id=project_id, epoch=epoch, original=original, claimed=claimed[0],
                metadata=md, proof=proof)
        if isinstance(proof, dict) and proof.get("schema") == "journey_v2_planning_recovery_v1":
            return self._v2_planning_resume_context(
                run_id, task_id, project_id, epoch, original, claimed[0], md, proof,
            )
        source_id=proof.get("source_run_id") if isinstance(proof,dict) else None
        snapshot_id=proof.get("snapshot_id") if isinstance(proof,dict) else None
        if (not isinstance(proof,dict)
                or proof.get("schema")!="checkpointed_product_planning_v1"
                or not valid_uuid(source_id) or not valid_uuid(snapshot_id)
                or proof.get("project_id")!=project_id
                or type(proof.get("source_generation")) is not int
                or proof["source_generation"]!=epoch
                or md.get("execution_generation")!=epoch
                or md.get("stages")!=["planning"]
                or not isinstance(proof.get("request_id"),str)
                or md.get("continuation_request_id")!=proof["request_id"]
                or not isinstance(proof.get("reconciliation"),dict)
                or not isinstance(proof.get("gap_analysis"),dict)):
            raise PermissionError("planning resume checkpoint identity invalid")
        source = self._get(
            "factory_runs?select=id,task_id,status,execution_route,metadata"
            "&id=eq." + quote(source_id,safe="") + "&limit=2"
        )
        if (not isinstance(source,list) or len(source)!=1
                or source[0].get("id")!=source_id
                or source[0].get("task_id")!=task_id
                or source[0].get("status")!="failed"
                or source[0].get("execution_route")!="direct"):
            raise PermissionError("planning resume source identity invalid")
        source_md=source[0].get("metadata")
        empty_recovery = _verified_platform_empty_plan_checkpoint(source_md,proof)
        budget_recovery = (
            isinstance(source_md,dict)
            and source_md.get("error") == _BUDGET_PLAN_ERROR
            and proof.get("source_failure") in (None, "budget_reservation")
        )
        if (not isinstance(source_md,dict)
                or not (empty_recovery or budget_recovery)
                or source_md.get("stages")!=["reconciliation","gap_analysis","planning"]
                or str(source_md.get("execution_generation"))!=str(epoch)
                or source_md.get("continuation_request_id")!=proof["request_id"]):
            raise PermissionError("planning resume source stages invalid")
        snaps=self._get(
            "factory_project_state_snapshots?select="
            "id,run_id,project_id,observed_stage,summary,evidence,gaps,"
            "constraints,source_status"
            "&id=eq." + quote(snapshot_id,safe="")
            + "&project_id=eq." + quote(project_id,safe="")
            + "&run_id=eq." + quote(source_id,safe="")
            + "&limit=2"
        )
        if (not isinstance(snaps,list) or len(snaps)!=1
                or snaps[0].get("id")!=snapshot_id
                or snaps[0].get("run_id")!=source_id
                or snaps[0].get("project_id")!=project_id
                or snaps[0].get("observed_stage")=="verification"):
            raise PermissionError("planning resume snapshot identity invalid")
        snap=snaps[0]
        expected={key:snap.get(key) for key in (
            "summary","observed_stage","evidence","gaps","constraints","source_status"
        )}
        if (expected!=proof["reconciliation"]
                or not isinstance(expected["summary"],str)
                or not expected["summary"].strip()
                or not (
                    isinstance(expected["evidence"],(dict,list)) and bool(expected["evidence"])
                    or isinstance(expected["source_status"],dict) and bool(expected["source_status"])
                )):
            raise PermissionError("planning resume reconciliation checkpoint drift")
        project=self._get(
            "factory_projects?select=id,project_kind,manifest"
            "&id=eq." + quote(project_id,safe="") + "&limit=2"
        )
        if (not isinstance(project,list) or len(project)!=1
                or project[0].get("id")!=project_id
                or not isinstance(project[0].get("manifest"),dict)):
            raise PermissionError("planning resume project identity invalid")
        manifest=project[0]["manifest"]
        if empty_recovery and (
            project[0].get("project_kind") != "platform"
            or not isinstance(manifest.get("continuation_request"),dict)
            or manifest["continuation_request"].get("source") != "factory-console"
        ):
            raise PermissionError("non-actionable resume requires exact platform Console request")
        if (manifest.get("gap_analysis")!=proof["gap_analysis"]
                or original.get("manifest")!=manifest
                or not isinstance(manifest.get("continuation_request"),dict)
                or manifest["continuation_request"].get("id")!=proof["request_id"]
                or manifest["continuation_request"].get("source") not in (
                    "factory-console","github-owner"
                )
                or len(str(proof["gap_analysis"]))>262144
                or not isinstance(proof["gap_analysis"].get("recommended_next_work"),list)
                or len(proof["gap_analysis"]["recommended_next_work"])<1):
            raise PermissionError("planning resume gap analysis changed or missing")
        context=dict(original)
        context["_verified_resume_prior_stages"]={
            "reconciliation":proof["reconciliation"],
            "gap_analysis":proof["gap_analysis"],
        }
        context["_verified_resume_origin"]={
            "source_run_id":source_id,"snapshot_id":snapshot_id,
            "request_id":proof["request_id"],"generation":epoch,
            "source_failure":"planning_non_actionable" if empty_recovery else "budget_reservation",
            "source_commit":proof.get("source_commit") if empty_recovery else None,
        }
        return context

    def _v2_planning_resume_context(self, run_id, task_id, project_id, epoch, original, claimed, md, proof):
        """Rehydrate only same-journey V2 evidence after an empty-plan failure."""
        source_id = proof.get("source_run_id") if isinstance(proof, dict) else None
        binding = original.get("journey_binding_v2")
        greenfield = proof.get("prior_kind") == "greenfield" if isinstance(proof, dict) else False
        prior_names = ("discovery", "specification") if greenfield else ("reconciliation", "gap_analysis")
        if (not isinstance(source_id, str) or claimed.get("journey_id") != proof.get("journey_id")
                or md.get("stages") != ["planning"] or md.get("execution_generation") != epoch
                or proof.get("project_id") != project_id or proof.get("generation") != epoch
                or not isinstance(binding, dict) or binding.get("journey_id") != proof.get("journey_id")
                or binding.get("source_commit") != proof.get("source_commit")
                or any(not isinstance(proof.get(name), dict) for name in prior_names)):
            raise PermissionError("journey V2 recovery checkpoint identity invalid")
        source = self._get("factory_runs?select=id,task_id,journey_id,status,execution_route,source_commit,metadata"
                           "&id=eq." + quote(source_id, safe="") + "&limit=2")
        if (not isinstance(source, list) or len(source) != 1 or source[0].get("id") != source_id
                or source[0].get("task_id") != task_id or source[0].get("journey_id") != proof["journey_id"]
                or source[0].get("status") != "failed" or source[0].get("execution_route") != "direct"
                or source[0].get("source_commit") != proof["source_commit"]):
            raise PermissionError("journey V2 recovery source identity invalid")
        source_md = source[0].get("metadata")
        stages = source_md.get("stage_evidence") if isinstance(source_md, dict) else None
        if (not isinstance(source_md, dict) or source_md.get("error") != "planning has no actionable tasks or decisions"
                or source_md.get("stages") != [*prior_names, "planning"]
                or source_md.get("execution_generation") != epoch or not isinstance(stages, dict)
                or any(not isinstance(stages.get(name), dict) or stages[name].get("output") != proof[name]
                       for name in prior_names)):
            raise PermissionError("journey V2 recovery source evidence invalid")
        context = dict(original)
        if greenfield:
            snapshot = original.get("journey_request")
            planning = stages.get("planning")
            if (not isinstance(snapshot, dict) or source_md.get("journey_request") != snapshot
                    or not isinstance(source_md.get("journey_binding_v2"), dict)
                    or any(source_md["journey_binding_v2"].get(key) != value for key, value in binding.items())
                    or any(stages[name].get("status") != "completed" for name in prior_names)
                    or not isinstance(planning, dict) or planning.get("status") != "failed"
                    or not isinstance(planning.get("output"), dict)
                    or any(planning["output"].get(key) != value
                           for key, value in NON_ACTIONABLE_PLANNING_EVIDENCE.items())
                    or any(not isinstance(proof[name].get("_evidence"), dict)
                           or not proof[name]["_evidence"].get("provider_ref") for name in prior_names)):
                raise PermissionError("journey V2 greenfield recovery evidence invalid")
        context["_verified_resume_prior_stages"] = {name: proof[name] for name in prior_names}
        context["_verified_resume_origin"] = {
            "source_run_id": source_id, "snapshot_id": proof["source_commit"],
            "request_id": binding["request_id"], "generation": epoch,
            **({"prior_kind": "greenfield"} if greenfield else {}),
        }
        return admit_reviewed_plan(run_id, task_id, project_id, epoch, context, md)

    def _reject_repeat_empty_planning(self, *, run_id: str, task_id: str, context: dict) -> None:
        """Read-only proof of an identical prior failed paid plan, before model."""
        origin=context.get("_verified_resume_origin")
        if not isinstance(origin,dict):
            return
        facts=context.get("current_state_facts")
        live=facts.get("live_candidate") if isinstance(facts,dict) else None
        sha=live.get("sha") if isinstance(live,dict) else None
        manifest=context.get("manifest")
        current=manifest.get("continuation_request") if isinstance(manifest,dict) else None
        if not isinstance(sha,str) or not re.fullmatch(r"[0-9a-f]{40}",sha):
            return  # Original source admission owns source SHA, no guess.
        if not isinstance(current,dict):
            return
        if not isinstance(task_id,str) or not re.fullmatch(r"[0-9a-f-]{36}",task_id):
            raise PermissionError("planning replay task identity invalid")
        rows=self._get(
            "factory_runs?select=id,task_id,status,metadata"
            "&task_id=eq."+quote(task_id,safe="")
            +"&status=eq.failed&order=created_at.desc&limit=40"
        )
        if find_same_source_empty_planning(
            rows,current_run_id=run_id,task_id=task_id,
            origin=origin,current_commit=sha,current_request=current,
        ):
            raise PlanningReplayBlocked()

    def _v2_journey_context(self, *, run_id: str, project_id: str, context: dict) -> tuple[str | None, dict]:
        """Load the immutable binding for a claimed V2 run before any stage.

        The claim RPC is intentionally generic for legacy compatibility. This
        second server-side read makes a missing/cross-project V2 binding fail
        before reconciliation or a model invocation, never by consulting the
        mutable project manifest.
        """
        # A project without a V2 policy is genuinely legacy. For a project
        # that has ever enabled V2, query the immutable run marker before
        # consulting the current enabled bit: disabling admission must not
        # downgrade already-persisted V2 runs.
        manifest = context.get("manifest")
        if not (isinstance(manifest, dict) and isinstance(manifest.get("journey_delivery_binding_v2"), dict)):
            return None, context
        # Disabling V2 rejects *new* intake only; it cannot downgrade a V2
        # run into the mutable V1 delivery-target lane.
        runs = self._get("factory_runs?select=journey_id&id=eq." + quote(run_id, safe="") + "&limit=1")
        if not isinstance(runs, list) or len(runs) != 1:
            raise JourneyBindingBlocked("journey_claim_unverifiable")
        journey_id = runs[0].get("journey_id")
        if journey_id is None:
            return None, context
        if not isinstance(journey_id, str):
            raise JourneyBindingBlocked("journey_claim_identity_invalid")
        projects = self._get("factory_projects?select=repository&id=eq." + quote(project_id, safe="") + "&limit=1")
        if not isinstance(projects, list) or len(projects) != 1 or not isinstance(projects[0], dict):
            raise JourneyBindingBlocked("journey_project_unverifiable")
        repository = projects[0].get("repository")
        rows = self._get(
            "factory_journeys?select=id,project_id,request_id,request_digest,state,binding,request_snapshot,execution_generation"
            "&id=eq." + quote(journey_id, safe="") + "&limit=1"
        )
        if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
            raise JourneyBindingBlocked("journey_claim_unverifiable")
        row = rows[0]
        if row.get("id") != journey_id or row.get("project_id") != project_id:
            raise JourneyBindingBlocked("journey_binding_cross_project")
        if row.get("state") not in ("source_bound", "executing"):
            raise JourneyBindingBlocked("journey_not_executable")
        binding = JourneyBinding.parse(row.get("binding"), project_id=project_id,
                                       request_id=str(row.get("request_id") or ""),
                                       repository=str(repository or ""))
        if row.get("execution_generation") != binding.execution_generation:
            raise JourneyBindingBlocked("journey_binding_generation_invalid")
        request_snapshot = row.get("request_snapshot")
        if (not isinstance(request_snapshot, dict) or request_snapshot.get("digest") != row.get("request_digest")
                or not isinstance(request_snapshot.get("text"), str) or not request_snapshot["text"].strip()):
            # Digest is checked against the durable request row by the bind
            # RPC; the context needs only a nonempty immutable snapshot.
            raise JourneyBindingBlocked("journey_request_snapshot_invalid")
        return journey_id, {**context, "journey_binding_v2": binding.as_context(),
                            "journey_request": request_snapshot,
                            "task": request_snapshot["text"]}

    def _live_journey_context(self, context: dict) -> dict:
        """V2 source preflight: immutable binding only, never delivery_target."""
        raw = context.get("journey_binding_v2")
        if not isinstance(raw, dict):
            raise JourneyBindingBlocked("journey_binding_missing")
        binding = JourneyBinding.parse(raw, project_id=str(raw.get("project_id") or ""),
            request_id=str(raw.get("request_id") or ""), repository=str(raw.get("repository") or ""))
        # Native Product Stage must mint a repository-scoped token just as
        # the existing-project path does. Actions uses the broker's existing
        # repository binding; neither path may fall back to another repo token.
        native_vps = (
            os.environ.get("GITHUB_ACTIONS", "").lower() != "true"
            and os.environ.get("FACTORY_PRIMARY_MODEL_PROVIDER") == "infodive_ibm_cloud"
            and os.environ.get("FACTORY_INFODIVE_VPS_WORKER_ENABLED") == "true"
        )
        if native_vps:
            projects = self._get(
                "factory_projects?select=id,project_key,repository"
                "&id=eq." + quote(binding.project_id, safe="") + "&limit=2"
            )
            if (not isinstance(projects, list) or len(projects) != 1
                    or not isinstance(projects[0], dict)
                    or projects[0].get("id") != binding.project_id
                    or projects[0].get("repository") != binding.repository):
                raise JourneyBindingBlocked("journey_source_project_unverified")
            github = self._github_for_project(projects[0])
        else:
            github = GitHubRestAdapter(repository=binding.repository)
        # The bound object may be a merge commit (normal main history).
        # Do not call the single-parent integration-write recovery verifier.
        try:
            github.assert_source_commit(binding.source_commit)
        except Exception as exc:
            raise JourneyBindingBlocked("journey_source_commit_unavailable") from exc
        # Journey V2 does not use the mutable V1 delivery_target. Inspect
        # only immutable-request paths at the verified source commit, before
        # any paid reconciliation/planning call. Read evidence is not write
        # authorization and cannot be imported from another journey.
        from .journey_source_inspection import inspect_journey_source
        snapshot = context.get("journey_request")
        if not isinstance(snapshot, dict) or not isinstance(snapshot.get("text"), str):
            raise JourneyBindingBlocked("journey_request_snapshot_invalid")
        # Resolve the single same-repository issue before reading source:
        # issue text is only a bounded discovery hint, never write authority.
        from .issue_source_applicability import (
            check_reported_existing_code, unique_issue, IssueSourceMismatch,
        )
        issue_number = unique_issue(snapshot["text"], binding.repository)
        issue = None
        if issue_number is not None:
            issue = github.get_issue(issue_number)
            if issue.number != issue_number:
                raise PermissionError("journey issue identity mismatch")
        manifest = context.get("manifest")
        greenfield = (isinstance(manifest, dict) and manifest.get("source") == "factory-console"
                      and manifest.get("onboarding_mode") == "greenfield"
                      and binding.source_mode == "main_snapshot")
        source_evidence = inspect_journey_source(
            github, sha=binding.source_commit, request=snapshot["text"],
            issue_body=issue.body if issue is not None else None,
            **({"allow_inventory_fallback": True} if greenfield else {}),
        )
        # Before any paid reconciliation/planning, verify that an issue's
        # explicit description of *existing code* is actually present at the
        # bound SHA. A mismatch is not evidence of a completed feature.
        applicability = None
        if issue is not None:
            try:
                applicability = check_reported_existing_code(
                    request=snapshot["text"], repository=binding.repository,
                    source_sha=binding.source_commit, issue_number=issue_number,
                    issue_body=issue.body, source_evidence=source_evidence,
                )
            except IssueSourceMismatch as exc:
                # Only an explicit, exact-SHA code mismatch can trigger a
                # bounded discovery. Discovery never changes run provenance,
                # policy, task or source binding, and never declares success.
                if str(exc)=="journey_reported_existing_code_not_at_source":
                    from .existing_delivery_observation import inspect_prior_merged_delivery
                    candidate=inspect_prior_merged_delivery(
                        github,issue_number=issue_number,
                        source_sha=binding.source_commit,
                        source_evidence=source_evidence,
                    )
                    if candidate is not None:
                        from .existing_delivery_triage import classify_existing_delivery
                        # The Control Plane project manifest is the only native
                        # workflow identity authority. Missing policy is not a
                        # reason to claim CI success or select another branch.
                        projects=self._get(
                            "factory_projects?select=id,manifest"
                            "&id=eq."+quote(binding.project_id,safe="")+"&limit=1"
                        )
                        policy=None
                        if (isinstance(projects,list) and len(projects)==1
                            and isinstance(projects[0],dict)
                            and projects[0].get("id")==binding.project_id):
                            manifest=projects[0].get("manifest")
                            target=(manifest.get("delivery_target")
                                if isinstance(manifest,dict) else None)
                            repin=(target.get("repin_policy")
                                if isinstance(target,dict) else None)
                            policy=(repin.get("native_ci")
                                if isinstance(repin,dict) else None)
                        exc.delivery_candidate=classify_existing_delivery(
                            github,witness=candidate,ci_policy=policy,
                        )
                raise
        facts = dict(context.get("current_state_facts") or {})
        if applicability is not None:
            facts["source_issue_applicability"] = applicability
        facts["live_candidate"] = {
            "repository": binding.repository, "sha": binding.source_commit,
            "branch": binding.source_ref, "observed_from": "journey_delivery_binding_v2",
            "journey_id": binding.journey_id, "integration_branch": binding.integration_branch,
            "source_evidence": source_evidence,
        }
        return verify_reviewed_plan_source({**context, "current_state_facts": facts}, github)

    def _approved_greenfield_planning_context(
        self, project_id: str, context: dict,
    ) -> dict:
        """Hydrate the genuine registration brief before a *new* paid plan.

        The claim RPC deliberately returns only task + project manifest.
        On greenfield planning after a resolved human decision, that excludes
        the initial, human-submitted product intake in factory_product_specs.
        The 13 Nov Dark Channel Studio worker therefore interpreted a fresh
        README-only app as unspecified scope and returned zero tasks.

        Use exact project identity, the original version-one draft, and
        approved human decisions. This is GET-only source enrichment: it
        never invents repository inspection, authorizes spend, or retries
        a failed run.
        """
        manifest = context.get("manifest")
        if not (isinstance(manifest, dict)
                and manifest.get("source") == "factory-console"
                and manifest.get("onboarding_mode") == "greenfield"):
            return context
        decisions = manifest.get("human_decisions")
        if not isinstance(decisions, list) or not decisions:
            return context
        from uuid import UUID
        try:
            UUID(project_id)
        except (ValueError, TypeError, AttributeError) as exc:
            raise PermissionError("approved greenfield project identity invalid") from exc
        for decision in decisions:
            if (not isinstance(decision, dict)
                    or not isinstance(decision.get("gate_id"), str)
                    or not isinstance(decision.get("response"), str)
                    or not decision["response"].strip()):
                raise PermissionError("approved greenfield decision invalid")
            try:
                UUID(decision["gate_id"])
            except (ValueError, TypeError, AttributeError) as exc:
                raise PermissionError("approved greenfield decision identity invalid") from exc

        project_rows = self._get(
            "factory_projects?select=id,project_kind,manifest&id=eq."
            + quote(project_id, safe="") + "&limit=2"
        )
        if (not isinstance(project_rows, list) or len(project_rows) != 1
                or project_rows[0].get("id") != project_id
                or project_rows[0].get("project_kind") != "greenfield"
                or project_rows[0].get("manifest") != manifest):
            raise PermissionError("greenfield manifest provenance changed")
        specs = self._get(
            "factory_product_specs?select=project_id,version,status,spec"
            "&project_id=eq." + quote(project_id, safe="")
            + "&version=eq.1&limit=2"
        )
        if not isinstance(specs, list) or len(specs) != 1:
            raise PermissionError("approved original intake unavailable")
        spec_row = specs[0]
        original = spec_row.get("spec")
        if (spec_row.get("project_id") != project_id
                or spec_row.get("version") != 1
                or spec_row.get("status") != "draft"
                or not isinstance(original, dict)
                or any(not isinstance(original.get(key), str)
                       or not original[key].strip()
                       for key in ("summary", "users", "must_have"))
                or original.get("references") != manifest.get("references")):
            raise PermissionError("original greenfield intake provenance invalid")
        existing = context.get("intake_spec")
        if existing is not None and existing != original:
            raise PermissionError("greenfield intake context conflict")
        return {**context, "intake_spec": original}

    def claim_next(self, worker_id: str) -> WorkItem | None:
        if not isinstance(worker_id,str) or not worker_id.strip():
            raise ValueError("worker id is required")
        data=self._rpc("factory_claim_next_run",{"p_worker_id":worker_id})
        if data is None: return None
        if not isinstance(data,dict):
            raise RuntimeError("claim RPC returned an invalid response")
        stages=data.get("stages")
        if not isinstance(stages,list) or not stages or not all(isinstance(stage,str) and stage.strip() and stage==stage.strip() for stage in stages):
            raise RuntimeError("claim RPC returned invalid stages")
        if len(stages)!=len(set(stages)):
            raise RuntimeError("claim RPC returned duplicate stages")
        if not isinstance(data.get("context",{}),dict):
            raise RuntimeError("claim RPC returned invalid context")
        if not all(isinstance(data.get(key),str) and data[key].strip() for key in ("run_id","task_id","project_id","project_key")):
            raise RuntimeError("claim RPC returned invalid identifiers")
        if type(data.get("execution_generation")) is not int or data["execution_generation"] < 1:
            raise RuntimeError("claim RPC returned invalid execution generation")
        context = data.get("context", {})
        try:
            journey_id, context = self._v2_journey_context(
                run_id=data["run_id"], project_id=data["project_id"], context=context,
            )
        except JourneyBindingBlocked as exc:
            claimed=WorkItem(run_id=data["run_id"],task_id=data["task_id"],
                project_id=data["project_id"],project_key=data["project_key"],stages=tuple(stages),
                context={},execution_generation=data["execution_generation"],worker_id=worker_id)
            try:
                self.fail(claimed, "journey_" + str(exc))
            except Exception as settlement_error:
                raise RuntimeError("claimed journey binding failure was not settled") from settlement_error
            raise
        if "reconciliation" in stages or (
            journey_id and stages == ["discovery", "specification", "planning"]
        ):
            try:
                context = self._reconciliation_context(data["project_id"], context)
                context = self._live_journey_context(context) if journey_id else self._live_claimed_candidate_context(data["project_id"], context, run_id=data["run_id"])
            except Exception as exc:
                # The claim is already durable; RuntimeWorker has no WorkItem
                # if this context preparation raises. Settle it with the
                # existing epoch-fenced failure RPC before propagating.
                from .issue_source_applicability import IssueSourceMismatch
                if isinstance(exc, IssueSourceMismatch):
                    reason = str(exc)
                elif isinstance(exc, JourneyBindingBlocked):
                    # A bound journey may be retried by the resolver after a
                    # transient ref/CAS race; do not reinterpret it as V1.
                    reason = "journey_context_" + str(exc)
                elif isinstance(exc, SourceScopeBlocked):
                    # Do not persist provider responses, issue content or paths
                    # in the run error. The fixed reason code is actionable.
                    reason = "reconciliation_" + exc.code
                elif (isinstance(exc, PermissionError)
                      and str(exc) == "candidate branch moved; reconcile exact SHA before writing"):
                    reason = "reconciliation_source_candidate_sha_drift"
                else:
                    reason = "reconciliation_context_preflight_failed"
                claimed = WorkItem(
                    run_id=data["run_id"], task_id=data["task_id"],
                    project_id=data["project_id"], project_key=data["project_key"],
                    stages=tuple(stages), context={},
                    execution_generation=data["execution_generation"],
                    worker_id=worker_id,
                )
                try:
                    candidate=getattr(exc,"delivery_candidate",None)
                    if isinstance(exc,IssueSourceMismatch) and isinstance(candidate,dict):
                        # Persist a read-only witness before settling failure;
                        # never claim candidate is implemented/releasable.
                        self.assert_execution_epoch(claimed)
                        self._rpc("factory_record_runtime_stage",{
                            "p_run_id":claimed.run_id,
                            "p_stage":"existing_delivery_observation",
                            "p_status":"started",
                            "p_output":candidate,
                        })
                    self.fail(claimed, reason)
                except Exception as settlement_error:
                    raise RuntimeError(
                        "claimed reconciliation preflight failed and durable "
                        "failure settlement was not confirmed"
                    ) from settlement_error
                raise
        if stages==["planning"]:
            try:
                if not journey_id:
                    context=self._approved_greenfield_planning_context(
                        data["project_id"],context,
                    )
                context=self._planning_resume_context(
                    data["run_id"],data["task_id"],data["project_id"],
                    data["execution_generation"],context,
                )
                if "_verified_resume_prior_stages" in context:
                    # Recheck the pinned nonproduction candidate using GETs;
                    # a moved branch must not enter a new paid planning call.
                    origin=context.get("_verified_resume_origin",{})
                    if origin.get("prior_kind")=="greenfield":
                        context=self._reconciliation_context(data["project_id"],context)
                    context=self._live_journey_context(context) if journey_id else self._live_candidate_context(data["project_id"],context)
                    _assert_changed_platform_source_for_empty_plan(context)
                    self._reject_repeat_empty_planning(
                        run_id=data["run_id"],task_id=data["task_id"],context=context,
                    )
            except Exception as exc:
                claimed=WorkItem(
                    run_id=data["run_id"],task_id=data["task_id"],
                    project_id=data["project_id"],project_key=data["project_key"],
                    stages=tuple(stages),context={},
                    execution_generation=data["execution_generation"],
                    worker_id=worker_id,
                )
                # Keep machine-readable safe source failure codes. Generic
                # failures remain redacted; never persist upstream response text.
                safe_source_codes = {
                    "journey_source_commit_unavailable", "journey_source_project_unverified",
                    "journey_source_commit_invalid", "journey_request_snapshot_invalid",
                }
                reason = (
                    exc.code if isinstance(exc, PlanningReplayBlocked)
                    else "planning_resume_" + exc.code
                    if isinstance(exc, SourceScopeBlocked)
                    else "planning_resume_" + str(exc)
                    if isinstance(exc, JourneyBindingBlocked) and str(exc) in safe_source_codes
                    else "planning_resume_provenance_preflight_failed"
                )
                try:
                    self.fail(claimed,reason)
                except Exception as settlement_error:
                    raise RuntimeError(
                        "claimed planning resume preflight failed and durable "
                        "failure settlement was not confirmed"
                    ) from settlement_error
                raise PermissionError("planning resume provenance invalid") from None
        return WorkItem(run_id=data["run_id"],task_id=data["task_id"],project_id=data["project_id"],project_key=data["project_key"],stages=tuple(stages),context=context,execution_generation=data.get("execution_generation"),worker_id=worker_id,journey_id=journey_id)

    def record_stage_event(self,item:WorkItem,stage:str,status:str)->None:
        if status not in {"started","failed"}:
            raise ValueError("unsupported runtime stage event status")
        if not isinstance(stage,str) or not stage.strip():
            raise ValueError("invalid stage name")
        self.assert_execution_epoch(item)
        self._rpc("factory_record_runtime_stage",{
            "p_run_id":item.run_id,"p_stage":stage,"p_status":status,"p_output":{}
        })

    def record_non_actionable_planning(self,item:WorkItem)->None:
        """Store fixed evidence of an empty *paid* plan, not arbitrary model text."""
        if "planning" not in item.stages:
            raise ValueError("only a claimed planning stage may record this diagnostic")
        self.assert_execution_epoch(item)
        output=dict(NON_ACTIONABLE_PLANNING_EVIDENCE)
        facts=item.context.get("current_state_facts")
        live=facts.get("live_candidate") if isinstance(facts,dict) else None
        sha=live.get("sha") if isinstance(live,dict) else None
        if isinstance(sha,str) and re.fullmatch(r"[0-9a-f]{40}",sha):
            output["assessed_commit"]=sha
        self._rpc("factory_record_runtime_stage",{
            "p_run_id":item.run_id,
            "p_stage":"planning",
            "p_status":"failed",
            "p_output":output,
        })

    def record_stage(self,item:WorkItem,evidence:StageEvidence)->None:
        if evidence.status != "completed":
            raise ValueError("only completed stage evidence may be persisted")
        if not isinstance(evidence.stage,str) or not evidence.stage.strip():
            raise ValueError("invalid stage name")
        if not isinstance(evidence.output,dict):
            raise ValueError("stage output must be a mapping")
        # Keep the durable adapter fail-closed even if a caller bypasses
        # RuntimeWorker and constructs StageEvidence directly.
        assert_executed_product_stage_output(evidence.output)
        self.assert_execution_epoch(item)
        self._rpc("factory_record_runtime_stage",{"p_run_id":item.run_id,"p_stage":evidence.stage,"p_status":evidence.status,"p_output":evidence.output})
        persisted=self._rpc("factory_persist_product_stage",{"p_run_id":item.run_id,"p_stage":evidence.stage,"p_output":evidence.output}) or {}
        if evidence.stage=="planning":
            trace=build_requirement_trace(evidence.output)
            self._rpc("factory_record_requirement_trace",{
                "p_project_id":item.project_id,
                "p_source_run_id":item.run_id,
                "p_source_ref":f"run:{item.run_id}:planning",
                "p_requirements":list(trace.requirements),
            })

            brain=build_project_brain_graph(project_key=item.project_key,engineering_plan=evidence.output,context=item.context)
            self._rpc("factory_record_project_brain_snapshot",{
                "p_project_id":item.project_id,
                "p_source_ref":f"run:{item.run_id}:planning",
                "p_summary":brain.summary,
                "p_nodes":list(brain.nodes),
                "p_edges":list(brain.edges),
            })

            change_set_id=None
            decision_gate_pending=bool(persisted.get("human_gate_id"))
            team_plan=evidence.output.get("_team_plan")
            if isinstance(team_plan,dict) and not decision_gate_pending:
                recorded=self._rpc("factory_record_execution_team_plan",{"p_run_id":item.run_id,"p_plan":team_plan}) or {}
                team_plan_id=recorded.get("id")
                if team_plan_id and recorded.get("status")=="ready":
                    materialized=self._rpc("factory_materialize_change_set",{"p_team_plan_id":team_plan_id}) or {}
                    change_set_id=materialized.get("change_set_id")

            dod=compile_definition_of_done(
                engineering_plan=evidence.output,
                manifest=item.context.get("manifest") if isinstance(item.context.get("manifest"),dict) else {},
                requirement_count=trace.count,
            )
            self._rpc("factory_record_definition_of_done",{
                "p_project_id":item.project_id,
                "p_source_run_id":item.run_id,
                "p_change_set_id":change_set_id,
                "p_checks":dod.as_records(),
            })

    def complete(self,item:WorkItem)->None:
        self.assert_execution_epoch(item)
        self._rpc("factory_finish_run",{"p_run_id":item.run_id,"p_status":"completed","p_error":None})

    def fail(self,item:WorkItem,error:str)->None:
        self.assert_execution_epoch(item)
        self._rpc("factory_finish_run",{"p_run_id":item.run_id,"p_status":"failed","p_error":error[:2000]})

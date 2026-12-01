"""Read-only admission for an operator-reconciled, superseded V2 plan.

A completed Product Stage is historical evidence, never a license to reopen
its descendants. A fresh planning-only run may reuse the exact completed
Discovery/Specification only after the prior unused Change Set and team plan
have been explicitly superseded by the bounded administrative transaction.
"""
from __future__ import annotations

import re
import uuid
from urllib.parse import quote

SCHEMA = "journey_v2_stale_released_plan_recovery_v1"
EVENT = "journey.planning.stale_released_plan_requeued"
_FIELDS = ("task_key","title","description","scope_keys","acceptance_criteria")
_SHA = re.compile(r"[0-9a-f]{40}\Z")


def _require(condition):
    if not condition:
        raise PermissionError("stale released plan checkpoint provenance invalid")


def _uuid(value):
    try:
        return isinstance(value,str) and str(uuid.UUID(value))==value
    except ValueError:
        return False


def _one(get,table,fields,identity):
    _require(_uuid(identity))
    rows=get(table+"?select="+fields+"&id=eq."+quote(identity,safe="")+"&limit=2")
    _require(isinstance(rows,list) and len(rows)==1 and isinstance(rows[0],dict)
             and rows[0].get("id")==identity)
    return rows[0]


def recipes(plan):
    tasks=plan.get("tasks") if isinstance(plan,dict) else None
    _require(isinstance(tasks,list) and 1<=len(tasks)<=12)
    result={}
    for task in tasks:
        _require(isinstance(task,dict)
                 and all(isinstance(task.get(k),str) and task[k].strip()
                         for k in _FIELDS[:3])
                 and all(isinstance(task.get(k),list) and task[k]
                         and all(isinstance(v,str) and v.strip() for v in task[k])
                         for k in _FIELDS[3:])
                 and task["task_key"] not in result)
        result[task["task_key"]]={k:task[k] for k in _FIELDS}
    return result


def _stage(metadata,name):
    evidence=metadata.get("stage_evidence") if isinstance(metadata,dict) else None
    stage=evidence.get(name) if isinstance(evidence,dict) else None
    _require(isinstance(stage,dict) and stage.get("status")=="completed"
             and isinstance(stage.get("output"),dict))
    return stage["output"]


def verify_checkpoint(*,get,run_id,task_id,project_id,epoch,original,claimed,metadata,proof):
    ids=("journey_id","project_id","request_id","source_run_id","stale_change_set_id",
         "stale_team_plan_id","stale_work_run_id","released_journey_id","released_plan_run_id")
    _require(isinstance(proof,dict) and proof.get("schema")==SCHEMA
             and proof.get("prior_kind")=="greenfield"
             and all(_uuid(proof.get(k)) for k in ids)
             and all(_uuid(v) for v in (run_id,task_id,project_id))
             and type(epoch) is int and epoch>0
             and proof.get("project_id")==project_id and proof.get("generation")==epoch
             and isinstance(proof.get("source_commit"),str)
             and _SHA.fullmatch(proof["source_commit"]) is not None)
    sha=proof["source_commit"]; journey=proof["journey_id"]
    binding=original.get("journey_binding_v2"); snapshot=original.get("journey_request")
    _require(isinstance(binding,dict) and isinstance(snapshot,dict)
             and binding.get("journey_id")==journey and binding.get("project_id")==project_id
             and binding.get("request_id")==proof["request_id"] and binding.get("source_commit")==sha
             and claimed.get("id")==run_id and claimed.get("task_id")==task_id
             and claimed.get("journey_id")==journey and claimed.get("status")=="running"
             and metadata.get("stages")==["planning"] and metadata.get("execution_generation")==epoch
             and metadata.get("journey_request")==snapshot
             and proof["source_run_id"]!=run_id and proof["released_journey_id"]!=journey)
    source=_one(get,"factory_runs","id,task_id,journey_id,status,execution_route,source_commit,metadata",
                proof["source_run_id"])
    sm=source.get("metadata")
    _require(source.get("task_id")==task_id and source.get("journey_id")==journey
             and source.get("status")=="completed" and source.get("execution_route")=="direct"
             and source.get("source_commit")==sha and isinstance(sm,dict)
             and sm.get("stages")==["discovery","specification","planning"]
             and sm.get("execution_generation")==epoch and sm.get("journey_request")==snapshot
             and isinstance(sm.get("journey_binding_v2"),dict)
             and all(sm["journey_binding_v2"].get(k)==v for k,v in binding.items()))
    for name in ("discovery","specification"):
        stage=_stage(sm,name)
        _require(stage==proof.get(name) and isinstance(stage.get("_evidence"),dict)
                 and bool(stage["_evidence"].get("provider_ref")))
    _require(bool(proof["discovery"].get("problem")) and bool(proof["specification"].get("scope")))
    current_plan=_stage(sm,"planning")
    historical=_one(get,"factory_journeys","id,project_id,state,source_commit,production_release_sha",
                    proof["released_journey_id"])
    _require(historical.get("project_id")==project_id and historical.get("state")=="released_observed"
             and historical.get("production_release_sha")==sha
             and historical.get("source_commit")!=sha)
    prior=_one(get,"factory_runs","id,journey_id,status,source_commit,metadata",
               proof["released_plan_run_id"])
    _require(prior.get("journey_id")==historical["id"] and prior.get("status")=="completed"
             and prior.get("source_commit")==historical.get("source_commit"))
    old=recipes(_stage(prior.get("metadata"),"planning"))
    new=recipes(current_plan)
    _require(old==new)
    cs=_one(get,"factory_change_sets",
            "id,project_id,journey_id,root_task_id,team_plan_id,status,source_commit,candidate_commit,release_run_id,lease_owner,lease_expires_at",
            proof["stale_change_set_id"])
    _require(cs.get("project_id")==project_id and cs.get("journey_id")==journey
             and cs.get("root_task_id")==task_id and cs.get("team_plan_id")==proof["stale_team_plan_id"]
             and cs.get("status")=="superseded" and cs.get("source_commit")==sha
             and cs.get("candidate_commit")==sha
             and all(cs.get(k) is None for k in ("release_run_id","lease_owner","lease_expires_at")))
    team=_one(get,"factory_execution_team_plans","id,project_id,source_run_id,status",
              proof["stale_team_plan_id"])
    _require(team.get("project_id")==project_id and team.get("source_run_id")==source["id"]
             and team.get("status")=="superseded")
    failed=_one(get,"factory_runs","id,journey_id,status,source_commit,candidate_commit,lease_owner,lease_expires_at,metadata",
                proof["stale_work_run_id"])
    fm=failed.get("metadata")
    _require(failed.get("journey_id")==journey and failed.get("status")=="superseded"
             and failed.get("source_commit")==sha and isinstance(fm,dict)
             and fm.get("change_set_id")==cs["id"]
             and all(failed.get(k) is None for k in ("candidate_commit","lease_owner","lease_expires_at")))
    events=get("factory_audit_events?select=project_id,task_id,run_id,event_type,payload"
               "&project_id=eq."+quote(project_id,safe="")+"&run_id=eq."+quote(run_id,safe="")
               +"&event_type=eq."+EVENT+"&limit=2")
    _require(isinstance(events,list) and len(events)==1 and isinstance(events[0],dict))
    event=events[0]; payload=event.get("payload")
    _require(event.get("project_id")==project_id and event.get("task_id")==task_id
             and event.get("run_id")==run_id and event.get("event_type")==EVENT
             and isinstance(payload,dict) and all(payload.get(k)==proof[k] for k in ids)
             and payload.get("generation")==epoch and payload.get("source_commit")==sha
             and payload.get("discovery_replayed") is False
             and payload.get("specification_replayed") is False
             and payload.get("release_authorized") is False
             and payload.get("model_calls_in_recovery")==0
             and payload.get("authorization_channel")=="owner_chat"
             and bool(payload.get("authorization_at")))
    manifest=original.get("manifest")
    _require(isinstance(manifest,dict) and recipes(manifest.get("engineering_plan"))==new)
    return {**original,
            "_verified_resume_prior_stages":{k:proof[k] for k in ("discovery","specification")},
            "_verified_resume_origin":{
                "source_run_id":source["id"],"snapshot_id":sha,"request_id":proof["request_id"],
                "generation":epoch,"prior_kind":"greenfield","source_failure":"stale_released_plan",
                "superseded_plan_titles":[t["title"] for t in new.values()]}}

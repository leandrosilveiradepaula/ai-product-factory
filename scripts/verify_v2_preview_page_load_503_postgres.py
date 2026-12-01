#!/usr/bin/env python3
"""Run the actual operator transaction on disposable PostgreSQL 16 only."""
import copy
import json
import os
from pathlib import Path
from datetime import datetime, timedelta, timezone
from uuid import uuid4
import psycopg
from psycopg.conninfo import conninfo_to_dict

DSN=os.environ.get("FACTORY_PREVIEW_ROOT503_TEST_DSN","")
info=conninfo_to_dict(DSN)
if (os.environ.get("FACTORY_PREVIEW_ROOT503_TEST_ISOLATED")!="true"
    or info.get("host") not in ("localhost","127.0.0.1")
    or info.get("dbname")!="factory_preview_root503_test" or info.get("user")!="factory_ci"):
    raise SystemExit("refusing non-isolated database")

operation=(Path(__file__).resolve().parent/"recover_v2_preview_page_load_503.sql").read_text()
ids={k:str(uuid4()) for k in ("project_id","journey_id","request_id","change_set_id","run_id","task_id","snapshot_id")}
sha="a"*40
factory_sha="b"*40
digest="c"*64
repo="owner/studio"
branch="factory/journey-"+ids["journey_id"]
url="https://studio-git-feature-example-team.vercel.app"
target="https://vercel.com/example-team/studio/1234567890abcdefghijklmnop"
binding={"journey_id":ids["journey_id"],"project_id":ids["project_id"],"request_id":ids["request_id"],
         "repository":repo,"source_commit":"d"*40,"binding_version":2,"execution_generation":1,
         "policy_digest":digest,"policy_version":1,"integration_branch":branch,"preview_base_ref":"main",
         "release_base_ref":"main"}
manifest={"preview":{"required":True,"provider":"vercel","mode":"github","project_name":"studio"},
          "journey_delivery_binding_v2":{"enabled":True,"version":1,"digest":digest}}
meta={"integration_release_request":{"branch":branch,"candidate_commit":sha,"pr_number":11},
      "integration_epoch_receipt":{"generation":1,"candidate_commit":sha,"project_id":ids["project_id"]}}
lineage={**{k:ids[k] for k in ("project_id","journey_id","request_id","change_set_id","run_id")},
         "execution_generation":1,"policy_digest":digest,"policy_version":1,"branch":branch,
         "pr_number":11,"candidate_commit":sha,"repository":repo,"base_ref":"main","provider_project":"studio",
         "preview_url":url,"provider_target_url":target}
proof={"candidate_commit":sha,"target_repository":repo,"preview":{
       "provider":"vercel","status":"browser_verified","url":url,"expected_title":"Studio",
       "expected_text":"Studio","verifier_factory_commit":factory_sha,
       "browser_verifier_run_id":123,"browser_request_id":str(uuid4()),"v2_lineage":lineage}}
constraints={"product_ready_inferred":False,"release_candidate_ready_inferred":False,"production_merge_authorized":False}
sources={"github_target":"verified","vercel_preview":"resolved","browser_visual_validation":"success"}
q={**ids,"mode":"execute","candidate_commit":sha,"preview_url":url,"pr_number":11,"execution_generation":1,
   "verifier_factory_commit":factory_sha,"approval_ref":"https://github.com/leandrosilveiradepaula/ai-product-factory/issues/1161#issuecomment-123",
   "verified_github":{"repository":repo,"head_sha":sha,"pr_number":11,"pr_state":"open","draft":False,
                      "merged":False,"vercel_state":"success","head_ref":branch,"base_ref":"main",
                      "provider_target_url":target,"checked_at":datetime.now(timezone.utc).isoformat()}}
def J(value): return json.dumps(value)

schema="""
create role service_role nologin;
create table public.factory_projects(id uuid primary key, is_active boolean, repository text, name text, manifest jsonb);
create table public.factory_project_execution_controls(project_id uuid primary key,state text,generation bigint);
create table public.factory_journeys(id uuid primary key,project_id uuid,request_id uuid,state text,binding_version int,
 execution_generation bigint,project_policy_version int,policy_digest text,binding jsonb,source_commit text,
 candidate_commit text,preview_merge_sha text,production_release_sha text);
create table public.factory_change_sets(id uuid primary key,project_id uuid,journey_id uuid,root_task_id uuid,
 status text,candidate_commit text,integration_branch text,release_run_id uuid,lease_owner text,lease_expires_at timestamptz,metadata jsonb);
create table public.factory_runs(id uuid primary key,task_id uuid,journey_id uuid,status text,candidate_commit text,branch_name text,
 lease_owner text,lease_expires_at timestamptz,metadata jsonb,finished_at timestamptz,last_error text);
create table public.factory_tasks(id uuid primary key,project_id uuid,journey_id uuid,status text,updated_at timestamptz);
create table public.factory_specialist_lane_jobs(run_id uuid,project_id uuid,role text,required boolean,status text,candidate_commit text,
 lease_owner text,lease_expires_at timestamptz,completed_at timestamptz);
create table public.factory_evaluations(id uuid primary key default gen_random_uuid(),run_id uuid,eval_type text,status text,
 baseline_ref text,result jsonb,created_at timestamptz default now());
create table public.factory_deployments(run_id uuid,environment text,status text,metadata jsonb);
create table public.factory_project_state_snapshots(id uuid primary key,project_id uuid,run_id uuid,observed_stage text,
 evidence jsonb,constraints jsonb,source_status jsonb,created_at timestamptz default now());
create table public.factory_human_gates(run_id uuid,status text);
create table public.factory_release_reports(run_id uuid,status text);
create table public.factory_audit_events(project_id uuid,task_id uuid,run_id uuid,actor_type text,actor_ref text,event_type text,payload jsonb);
grant usage on schema public to service_role;
grant select,insert,update on all tables in schema public to service_role;
"""
def state(db):
    return db.execute("select (select status from public.factory_runs),(select status from public.factory_tasks),"
                      "(select count(*) from public.factory_audit_events),"
                      "(select status from public.factory_change_sets),"
                      "(select status from public.factory_evaluations where eval_type='browser_e2e')").fetchone()
def invoke(db, request, role=True):
    with db.transaction():
        if role: db.execute("set local role service_role")
        db.execute("select set_config('factory.preview_503.request',%s,true)",(J(request),))
        db.execute(operation)
        return db.execute("select current_setting('factory.preview_503.receipt')::jsonb").fetchone()[0]
def refuse(db, request=None, role=True):
    before=state(db)
    try: invoke(db,q if request is None else request,role=role)
    except psycopg.Error: pass
    else: raise AssertionError("unsafe recovery accepted")
    assert state(db)==before

with psycopg.connect(DSN,autocommit=True) as db:
    db.execute(schema)
    db.execute("insert into public.factory_projects values(%s,true,%s,'Studio',%s::jsonb)",(ids["project_id"],repo,J(manifest)))
    db.execute("insert into public.factory_project_execution_controls values(%s,'running',1)",(ids["project_id"],))
    db.execute("insert into public.factory_journeys(id,project_id,request_id,state,binding_version,execution_generation,project_policy_version,policy_digest,binding,source_commit) values(%s,%s,%s,'executing',2,1,1,%s,%s::jsonb,%s)",
               (ids["journey_id"],ids["project_id"],ids["request_id"],digest,J(binding),"d"*40))
    db.execute("insert into public.factory_change_sets(id,project_id,journey_id,root_task_id,status,candidate_commit,integration_branch,release_run_id,metadata) values(%s,%s,%s,%s,'ci_pending',%s,%s,%s,%s::jsonb)",
               (ids["change_set_id"],ids["project_id"],ids["journey_id"],ids["task_id"],sha,branch,ids["run_id"],J(meta)))
    db.execute("insert into public.factory_runs(id,task_id,journey_id,status,candidate_commit,branch_name,metadata) values(%s,%s,%s,'failed',%s,%s,%s::jsonb)",
               (ids["run_id"],ids["task_id"],ids["journey_id"],sha,branch,J({"source":"change-set","change_set_id":ids["change_set_id"],"execution_generation":1})))
    db.execute("insert into public.factory_tasks(id,project_id,journey_id,status) values(%s,%s,%s,'failed')",
               (ids["task_id"],ids["project_id"],ids["journey_id"]))
    for role in ("security","qa","operations"):
        db.execute("insert into public.factory_specialist_lane_jobs(run_id,project_id,role,required,status,candidate_commit,lease_owner,completed_at) values(%s,%s,%s,true,'passed',%s,%s,now()-interval '3 minutes')",(ids["run_id"],ids["project_id"],role,sha,role+"-historical-worker"))
    for kind,status,ref,result in [
       ("github_ci","success",sha,{"head_sha":sha,"ci_state":"success","pr":11}),
       ("quality_gate","success",sha,{"passed":True}),
       ("browser_e2e","failure",url,{"candidate_commit":sha,"preview_url":url,"detail":"preview returned HTTP 503","checks":["page_load"]})]:
        db.execute("insert into public.factory_evaluations(run_id,eval_type,status,baseline_ref,result,created_at) values(%s,%s,%s,%s,%s::jsonb,now()-interval '2 minutes')",
                   (ids["run_id"],kind,status,ref,J(result)))
    db.execute("insert into public.factory_deployments values(%s,'preview','success',%s::jsonb)",(ids["run_id"],J({"provider":"vercel-github","candidate_commit":sha,"preview_url":url})))
    db.execute("insert into public.factory_project_state_snapshots(id,project_id,observed_stage,evidence,constraints,source_status) values(%s,%s,'verification',%s::jsonb,%s::jsonb,%s::jsonb)",(ids["snapshot_id"],ids["project_id"],J(proof),J(constraints),J(sources)))
    initial=("failed","failed",0,"ci_pending","failure")
    assert state(db)==initial
    assert invoke(db,{**q,"mode":"preflight","approval_ref":None})["writes"]==0
    assert state(db)==initial
    refuse(db,role=False)
    for bad in ({"approval_ref":None},{"snapshot_id":str(uuid4())},{"candidate_commit":"f"*40},
                {"execution_generation":2},{"pr_number":12},{"preview_url":"https://evil.vercel.app"}):
        refuse(db,{**q,**bad})
    for key,val in (("merged",True),("draft",True),("head_sha","f"*40),
                    ("checked_at",(datetime.now(timezone.utc)-timedelta(hours=1)).isoformat()),
                    ("provider_target_url","https://vercel.com/example-team/other/1234567890abcdefghijklmnop")):
        refuse(db,{**q,"verified_github":{**q["verified_github"],key:val}})
    def changed(stmt,undo):
        db.execute(stmt); refuse(db); db.execute(undo)
    changed("update public.factory_project_execution_controls set state='paused'","update public.factory_project_execution_controls set state='running'")
    changed("update public.factory_runs set lease_owner='busy'","update public.factory_runs set lease_owner=null")
    changed("update public.factory_specialist_lane_jobs set status='pending' where role='security'","update public.factory_specialist_lane_jobs set status='passed'")
    changed("update public.factory_specialist_lane_jobs set lease_expires_at=now()+interval '5 minutes' where role='security'","update public.factory_specialist_lane_jobs set lease_expires_at=null")
    changed("update public.factory_specialist_lane_jobs set completed_at=null where role='security'","update public.factory_specialist_lane_jobs set completed_at=now()-interval '3 minutes'")
    changed("update public.factory_evaluations set status='failure' where eval_type='github_ci'","update public.factory_evaluations set status='success' where eval_type='github_ci'")
    changed("update public.factory_project_state_snapshots set created_at=now()-interval '1 hour'","update public.factory_project_state_snapshots set created_at=now()")
    badproof=copy.deepcopy(proof);badproof["preview"]["v2_lineage"]["run_id"]=str(uuid4())
    db.execute("update public.factory_project_state_snapshots set evidence=%s::jsonb",(J(badproof),));refuse(db)
    db.execute("update public.factory_project_state_snapshots set evidence=%s::jsonb",(J(proof),))
    receipt=invoke(db,q)
    assert receipt["status"]=="preview_ready" and receipt["release_authorized"] is False and receipt["writes"]==3
    assert state(db)==("preview_ready","integrated",1,"ci_pending","failure")
    refuse(db)
    db.execute("update public.factory_runs set status='failed'")
    db.execute("update public.factory_tasks set status='failed'")
    refuse(db) # audit receipt prevents replay even if status returns to failed
print("PREVIEW_ROOT503_OPERATOR_RECOVERY_PG16_PASS=1")

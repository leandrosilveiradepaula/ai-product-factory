"""Disposable PostgreSQL proof for the real operator restart RPC, no models or deployment."""
from pathlib import Path
import hashlib
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
import psycopg
from psycopg.types.json import Jsonb
from psycopg.conninfo import conninfo_to_dict

ROOT=Path(__file__).resolve().parents[1]
DSN=os.environ["FACTORY_JOURNEY_RECOVERY_TEST_DSN"]
conf=conninfo_to_dict(DSN)
assert conf["host"]=="localhost" and conf["port"]=="5432" and conf["dbname"]=="journey_binding_test", "non-isolated database"
os.environ.setdefault("FACTORY_JOURNEY_BINDING_TEST_DSN",DSN)
ns={"__file__":str(ROOT/"scripts/verify_journey_delivery_binding_postgres.py")}
exec((ROOT/"scripts/verify_journey_delivery_binding_postgres.py").read_text().split("with psycopg.connect",1)[0],ns)
base=ns["BASE"].replace("create schema extensions; create extension pgcrypto with schema extensions;","").replace("create role service_role; create role authenticated; create role anon;","")
def migration(name):return (ROOT/"supabase/migrations"/name).read_text()
def call(cur,name,*args):
    cur.execute("select public."+name+"("+",".join(["%s"]*len(args))+")",args)
    return cur.fetchone()[0]
def deny(cur,name,*args,code="PT409"):
    try: call(cur,name,*args)
    except psycopg.Error as e:
        assert e.sqlstate==code,(e.sqlstate,str(e))
    else: raise AssertionError("unexpected recovery admission")
def u():return str(uuid.uuid4())
actor,other,pid,request=u(),u(),u(),u()
sha,policy,proof="a"*40,"b"*64,"c"*64
repo="owner/product";key="real-fixture-product"
with psycopg.connect(DSN,autocommit=True) as db:
 with db.cursor() as cur:
    cur.execute("drop schema public cascade;create schema public")
    cur.execute(base)
    cur.execute("""alter table factory_tasks add column updated_at timestamptz default now();
       alter table factory_runs add column lease_owner text,add column lease_expires_at timestamptz;
       alter table factory_change_sets add column lease_owner text,add column lease_expires_at timestamptz;
       create table factory_console_operators(user_id uuid primary key,is_active boolean,role text);
       create table factory_human_gates(run_id uuid,status text);
       create table factory_repair_jobs(id uuid primary key,project_id uuid,change_set_id uuid,source_run_id uuid,
           task_id uuid,status text,cycle int,max_cycles int,updated_at timestamptz default now(),
           source_role text,finding jsonb,work_unit_id uuid,candidate_commit text);
       create table factory_change_set_work_units(id uuid primary key,run_id uuid,change_set_id uuid,task_id uuid,status text,output_commit text);
       create table factory_specialist_lane_jobs(id uuid primary key,project_id uuid,run_id uuid,role text,candidate_commit text,status text,evidence jsonb);
       create table factory_project_execution_commands(project_id uuid,command_id uuid,command text,expected_version bigint,
          actor_id uuid,result jsonb,created_at timestamptz default now(),primary key(project_id,command_id));
    """)
    manual=migration("20261017111500_factory_manual_project_execution_controls.sql")
    cur.execute(manual[manual.index("create function public.factory_control_quiescent"):manual.index("-- All state changes use operator-authenticated")])
    cur.execute(migration("20261019002000_project_control_wake_outbox.sql"))
    cur.execute(ns["MIGRATION"])
    cur.execute(migration("20261125132642_journey_v2_greenfield_planning_recovery.sql"))
    cur.execute(migration("20261118162404_operator_blocked_work_recovery.sql"))
    cur.execute(migration("20261118170616_blocked_recovery_trigger_function_acl.sql"))
    cur.execute(migration("20261124210000_terminal_journey_continuity.sql"))
    cur.execute(migration("20261130191500_project_interrupted_work_restart_v3.sql"))
    cur.execute("insert into factory_console_operators values(%s,true,'admin'),(%s,false,'operator')",(actor,other))
    manifest={"journey_delivery_binding_v2":{"enabled":True,"version":2,"digest":policy,"source_mode":"main_snapshot","preview_base_ref":"main","release_base_ref":"main"}}
    cur.execute("insert into factory_projects values(%s,%s,%s,%s,true,'greenfield')",(pid,key,repo,Jsonb(manifest)))
    cur.execute("insert into factory_project_execution_controls values(%s,'running',7,3)",(pid,))
    text="deliver real requested functionality"; digest=hashlib.sha256(text.encode()).hexdigest()
    j=call(cur,"factory_enqueue_journey_intake_v2",key,text,request,"github-owner","github-owner","456",digest,"leandrosilveiradepaula/ai-product-factory",1055)["journey_id"]
    call(cur,"factory_record_journey_source_evidence_v2",j,repo,"main",sha,policy,proof,7)
    binding={"journey_id":j,"project_id":pid,"request_id":request,"execution_generation":7,"policy_version":2,"policy_digest":policy,"repository":repo,"source_repository":repo,"source_commit":sha,"source_ref":"main","source_mode":"main_snapshot","integration_branch":"factory/journey-"+j,"preview_branch_prefix":"preview/journey-"+j[:8],"preview_base_ref":"main","release_base_ref":"main","binding_version":2,"source_proof_digest":proof}
    bound=call(cur,"factory_bind_journey_source_v2",key,request,7,2,Jsonb(binding));source=bound["run_id"];task=bound["task_id"]
    cur.execute("select metadata from factory_runs where id=%s",(source,));md=cur.fetchone()[0]
    disc={"problem":"verified user request","_evidence":{"provider_ref":"observed-discovery"}}
    spec={"scope":"verified delivery","_evidence":{"provider_ref":"observed-spec"}}
    empty={"reason_code":"planning_non_actionable","observed_model_response":True,"tasks_count":0,"decisions_count":0,"implementation_completed":False,"requires_scope_reconciliation":True}
    md.update(error="planning has no actionable tasks or decisions",stage_evidence={"discovery":{"status":"completed","output":disc},"specification":{"status":"completed","output":spec},"planning":{"status":"failed","output":empty}})
    cur.execute("update factory_runs set status='failed',metadata=%s where id=%s",(Jsonb(md),source))
    cur.execute("update factory_tasks set status='failed' where id=%s",(task,))
    elig="factory_project_recovery_eligibility_v3";restart="factory_restart_interrupted_work_v3";receipt="factory_project_recovery_receipt_v3"
    assert call(cur,elig,pid)["kind"]=="journey_planning_checkpoint"
    deny(cur,restart,key,u(),3,other,code="PT403")
    deny(cur,restart,key,u(),2,actor)
    cur.execute("update factory_project_execution_controls set state='paused' where project_id=%s",(pid,))
    assert call(cur,elig,pid)["reason"]=="project_not_running";deny(cur,restart,key,u(),3,actor)
    cur.execute("update factory_project_execution_controls set state='running' where project_id=%s",(pid,))
    cur.execute("insert into factory_human_gates values(%s,'pending')",(source,))
    assert call(cur,elig,pid)["reason"]=="human_gate_pending";deny(cur,restart,key,u(),3,actor)
    cur.execute("delete from factory_human_gates")
    cur.execute("update factory_runs set metadata=jsonb_set(metadata,'{stage_evidence,specification,status}',to_jsonb('started'::text)) where id=%s",(source,))
    assert call(cur,elig,pid)["reason"]=="journey_checkpoint_incomplete"
    cur.execute("update factory_runs set metadata=%s where id=%s",(Jsonb(md),source))
    for role in ("anon","authenticated"):
        cur.execute("set role "+role)
        deny(cur,restart,key,u(),3,actor,code="42501")
        deny(cur,elig,pid,code="42501")
        cur.execute("reset role")
    # Two concurrent clicks with different UUIDs cannot create two runs/wakes.
    cmd1,cmd2=u(),u()
    def submit(cmd):
        with psycopg.connect(DSN,autocommit=True) as worker:
            with worker.cursor() as c:
                try:return (cmd,call(c,restart,key,cmd,3,actor))
                except psycopg.Error as e:
                    assert e.sqlstate=="PT409",str(e);return (cmd,None)
    with ThreadPoolExecutor(2) as pool:
        results=list(pool.map(submit,(cmd1,cmd2)))
    winners=[(cmd,res) for cmd,res in results if res]
    assert len(winners)==1,results
    cmd,out=winners[0];rid=out["run_id"]
    assert out["status"]=="queued" and out["task_id"]==task and out["journey_id"]==j and out["production_release_authorized"] is False
    assert call(cur,restart,key,cmd,3,actor)["idempotent"] is True
    deny(cur,restart,key,cmd,2,actor)
    cur.execute("select count(*) from factory_runs where journey_id=%s",(j,));assert cur.fetchone()[0]==2
    cur.execute("select count(*) from factory_project_control_wakes where project_id=%s",(pid,));assert cur.fetchone()[0]==1
    cur.execute("select status,metadata from factory_runs where id=%s",(source,));assert cur.fetchone()==("failed",md)
    cur.execute("select metadata from factory_runs where id=%s",(rid,));resumed=cur.fetchone()[0]
    assert resumed["stages"]==["planning"] and resumed["resume_checkpoint"]["discovery"]==disc and resumed["resume_checkpoint"]["specification"]==spec
    assert call(cur,receipt,pid,cmd)["status"]=="queued"
    cur.execute("update factory_runs set status='running' where id=%s",(rid,))
    assert call(cur,receipt,pid,cmd)["reason"]=="worker_lease_missing"
    cur.execute("update factory_runs set lease_owner='isolated-worker',lease_expires_at=now()+interval '60 seconds' where id=%s",(rid,))
    assert call(cur,receipt,pid,cmd)["status"]=="recovering"
    # Pre-provider retry is bounded by original checkpoint, no usage, and audit.
    cur.execute("update factory_runs set status='failed',lease_owner=null,lease_expires_at=null,metadata=metadata||%s where id=%s",(Jsonb({"error":"planning_resume_provenance_preflight_failed"}),rid))
    cur.execute("update factory_tasks set status='failed' where id=%s",(task,))
    cur.execute("insert into factory_tool_usage(run_id,operation,metadata) values(%s,'model_call','{}')",(rid,))
    assert call(cur,elig,pid)["reason"]=="previous_recovery_requires_new_evidence"
    cur.execute("delete from factory_tool_usage where run_id=%s",(rid,))
    assert call(cur,elig,pid)["status"]=="eligible"
    again=call(cur,restart,key,u(),3,actor);assert again["run_id"]==rid
    cur.execute("select count(*) from factory_runs where journey_id=%s",(j,));assert cur.fetchone()[0]==2
    cur.execute("update factory_runs set status='failed',metadata=metadata||%s where id=%s",(Jsonb({"error":"planning_resume_provenance_preflight_failed"}),rid))
    cur.execute("update factory_tasks set status='failed' where id=%s",(task,))
    assert call(cur,elig,pid)["reason"]=="previous_recovery_requires_new_evidence"
    deny(cur,restart,key,u(),3,actor)
    cur.execute("update factory_runs set metadata=metadata||%s where id=%s",(Jsonb({"error":"verified planning checkpoint is invalid","stage_evidence":{"planning":{"status":"failed","output":{},"recorded_at":"2026-11-30T19:00:00Z"}}}),rid))
    assert call(cur,elig,pid)["status"]=="eligible"
    assert call(cur,restart,key,u(),3,actor)["run_id"]==rid
    cur.execute("update factory_runs set status='failed',metadata=metadata||%s where id=%s",(Jsonb({"error":"verified planning checkpoint is invalid","stage_evidence":{"planning":{"status":"failed","output":{},"recorded_at":"2026-11-30T19:01:00Z"}}}),rid))
    cur.execute("update factory_tasks set status='failed' where id=%s",(task,))
    assert call(cur,elig,pid)["reason"]=="previous_recovery_requires_new_evidence"
    deny(cur,restart,key,u(),3,actor)
    cur.execute("update factory_runs set status='completed' where id=%s",(rid,))
    assert call(cur,receipt,pid,None)["status"]=="completed"
    # New command cannot reopen terminal journey or historical source.
    cur.execute("update factory_journeys set state='closed' where id=%s",(j,))
    assert call(cur,elig,pid)["reason"]=="no_resumable_repair"
    assert call(cur,receipt,pid,None)["historical"] is True
    deny(cur,restart,key,u(),3,actor)
    cur.execute("select count(*) from factory_journeys where project_id=%s",(pid,));assert cur.fetchone()[0]==1
    print("OPERATOR_JOURNEY_RESTART_POSTGRES=PASS original_checkpoint=true concurrent_clicks=1 bounded_retry=true no_new_journey=true no_paid_model=true")

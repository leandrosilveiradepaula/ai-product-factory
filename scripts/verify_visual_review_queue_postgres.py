"""Real transaction QA for the proposed visual lane, disposable PostgreSQL only."""
import ast
import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4

import psycopg

DSN="postgresql://factory_ci:factory_ci@127.0.0.1:5432/factory_visual_queue_test"
ROOT=Path(__file__).resolve().parents[1]
CONTRACT="c"*64
SPEC="d"*64
SCORES=("information_hierarchy","design_system_consistency","legibility_spacing",
        "workflow_clarity","responsive_composition","state_communication","reference_alignment")


def main():
    if os.environ.get("FACTORY_VISUAL_QUEUE_TEST_ISOLATED")!="true" or os.environ.get("FACTORY_VISUAL_QUEUE_TEST_DSN")!=DSN:
        raise SystemExit("REFUSING_NON_ISOLATED_VISUAL_QUEUE_DATABASE")
    with psycopg.connect(DSN,autocommit=True) as db:
        # Reuse the established specialist/traceability schema fixture without
        # importing its executable test entrypoint. Add the V2 identity columns.
        module=ast.parse((ROOT/"scripts/verify_specialist_epoch_postgres.py").read_text())
        schema=next(ast.literal_eval(n.value) for n in module.body if isinstance(n,ast.Assign)
                    and any(isinstance(t,ast.Name) and t.id=="schema" for t in n.targets))
        for role in ("anon","authenticated","service_role"):
            db.execute("CREATE ROLE "+role+" NOLOGIN")
        db.execute(schema)
        db.execute("""
          alter table public.factory_runs add column journey_id uuid,add column branch_name text,
            add column lease_owner text,add column lease_expires_at timestamptz;
          alter table public.factory_change_sets add column journey_id uuid,add column team_plan_id uuid,
            add column integration_branch text;
          alter table public.factory_specialist_lane_jobs add constraint factory_specialist_lane_jobs_role_check
            check(role in ('security','qa','operations'));
          alter table public.factory_repair_jobs add constraint factory_repair_jobs_source_role_check
            check(source_role in ('security','qa'));
          create table public.factory_journeys(id uuid primary key,project_id uuid,request_id uuid,
            request_snapshot jsonb,execution_generation bigint,candidate_commit text,state text,
            preview_merge_sha text,production_release_sha text,updated_at timestamptz default now(),
            request_source text,auth_actor_ref text,request_digest text);
          create table public.factory_project_attachments(id uuid primary key,project_id uuid,draft_id uuid,
            operator_user_id uuid,storage_bucket text,storage_path text,sha256 text,mime_type text,size_bytes bigint,finalized_at timestamptz);
          create table public.factory_deployments(id uuid primary key default gen_random_uuid(),
            run_id uuid,environment text,status text,deployment_ref text,metadata jsonb);
        """)
        trace=(ROOT/"supabase/migrations/20260929034912_factory_requirement_traceability.sql").read_text()
        db.execute("create or replace function public.factory_record_delivery_evidence("+
            trace.split("create or replace function public.factory_record_delivery_evidence(",1)[1].split(
            "revoke all on function public.factory_record_delivery_evidence(",1)[0])
        db.execute((ROOT/"supabase/migrations/20261203203502_experience_visual_review_queue.sql").read_text())
        def one(sql,args=()):
            return db.execute(sql,args).fetchone()[0]
        def rpc(name,*args):
            params=",".join("%s::jsonb" if isinstance(v,(dict,list)) else "%s" for v in args)
            return one("select public."+name+"("+params+")",tuple(json.dumps(v) if isinstance(v,(dict,list)) else v for v in args))
        def reject(fn):
            try:fn()
            except psycopg.Error as e:assert e.sqlstate=="PT409",(e.sqlstate,str(e))
            else:raise AssertionError("unsafe transition succeeded")
        assert db.execute("""select has_table_privilege('anon','public.factory_visual_review_jobs','select'),
            has_table_privilege('authenticated','public.factory_visual_review_jobs','select'),
            has_function_privilege('authenticated','public.factory_complete_visual_review_v1(uuid,uuid,jsonb,jsonb)','execute'),
            has_function_privilege('service_role','public.factory_complete_visual_review_v1(uuid,uuid,jsonb,jsonb)','execute')""").fetchone()==(False,False,False,True)
        assert one("select relrowsecurity from pg_class where oid='public.factory_visual_review_jobs'::regclass") is True
        assert one("select prosecdef from pg_proc where oid='public.factory_complete_visual_review_v1(uuid,uuid,jsonb,jsonb)'::regprocedure") is False

        # Real trace function is exercised in the PASS transition.
        def fixture(name,sha="a"*40,existing=None):
            if existing is None:
                pid=one("insert into public.factory_projects(project_key) values(%s) returning id",(name,))
                db.execute("insert into public.factory_project_execution_controls values(%s,'running',1)",(pid,))
                tid=one("insert into public.factory_tasks(project_id) values(%s) returning id",(pid,))
                request,jid=uuid4(),uuid4()
                surface={"key":"home","route":"/","state":"empty","marker":"Workspace","authenticated":True}
                text="Improve the approved interface"
                digest=hashlib.sha256(text.encode()).hexdigest()
                snapshot={"text":text,"digest":digest,"visual_reference_inventory_v1":{
                    "version":1,"request_id":str(request),"project_id":str(pid),"request_digest":digest,
                    "reference_count":0,"references":[]}}
                plan={"product_experience":{"required":True,"digest":CONTRACT,
                         "tasks":[{"task_key":"ui","scope_keys":["app/components"]}]},
                      "visual_review_blueprint_v1":{"status":"planned","contract_digest":CONTRACT,
                         "request_id":str(request),"request_digest":digest,"surfaces":[{**surface,"task_keys":["ui"]}]},
                      "task_assignments":[{"task_key":"ui","agent_key":"ui-builder","agent_role":"ui",
                         "execution_lane":"builder","execution_ready":True,"scope_keys":["app/components"]}]}
                planid=one("insert into public.factory_execution_team_plans(project_id,version,status,plan) values(%s,1,'ready',%s::jsonb) returning id",(pid,json.dumps(plan)))
                db.execute("insert into public.factory_journeys(id,project_id,request_id,request_snapshot,execution_generation,candidate_commit,state) values(%s,%s,%s,%s::jsonb,1,null,'executing')",
                           (jid,pid,request,json.dumps(snapshot)))
                sid=one("""insert into public.factory_change_sets(project_id,root_task_id,status,candidate_commit,
                    metadata,journey_id,team_plan_id,integration_branch)
                    values(%s,%s,'ci_pending',%s,%s::jsonb,%s,%s,'factory/journey-test') returning id""",
                    (pid,tid,sha,json.dumps({"integrated_files":["app/components/Workspace.tsx"]}),jid,planid))
                db.execute("insert into public.factory_definitions_of_done(project_id,version,checks) values(%s,1,%s::jsonb)",
                           (pid,json.dumps([{"key":"visual","evidence_type":"experience_visual"}])))
                spec={"project_id":str(pid),"request_id":str(request),"contract_digest":CONTRACT,"design_brief":text,
                      "surfaces":[surface],"references":[],"authorized_write_scopes":["app/components"],"fixture_data_only":True}
            else:
                pid,tid,request,jid,planid,sid,spec=existing
                # Simulate existing integration worker's independently tested
                # next wave settlement; do not pretend this script ran a build.
                db.execute("update public.factory_journeys set state='executing',candidate_commit=null where id=%s",(jid,))
                db.execute("update public.factory_repair_jobs set status='integrated',candidate_commit=%s where change_set_id=%s and status='queued'",(sha,sid))
                db.execute("update public.factory_change_sets set candidate_commit=%s,status='ci_pending' where id=%s",(sha,sid))
            rid=one("""insert into public.factory_runs(task_id,candidate_commit,status,metadata,journey_id,branch_name)
                 values(%s,%s,'preview_ready',%s::jsonb,%s,'factory/journey-test') returning id""",
                 (tid,sha,json.dumps({"source":"change-set","change_set_id":str(sid),"execution_generation":1}),jid))
            db.execute("update public.factory_change_sets set release_run_id=%s where id=%s",(rid,sid))
            dep="deployment-"+sha[:8]
            db.execute("insert into public.factory_deployments(run_id,environment,status,deployment_ref,metadata) values(%s,'preview','success',%s,%s::jsonb)",
                       (rid,dep,json.dumps({"candidate_commit":sha,"preview_url":"https://fixture.vercel.app"})))
            db.execute("insert into public.factory_evaluations(run_id,eval_type,status,baseline_ref,result) values(%s,'experience_browser','success',%s,%s::jsonb)",
                       (rid,sha,json.dumps({"candidate_commit":sha,"contract_digest":CONTRACT,"deployment_ref":dep,
                                          "report":{"source":"factory_trusted_chromium"}})))
            return (pid,tid,request,jid,planid,sid,spec),rid,sha,dep
        def enqueue(f):
            _,rid,sha,dep=f
            return rpc("factory_enqueue_visual_review_v1",rid,sha,CONTRACT,dep)
        def claim(j):
            return rpc("factory_claim_visual_review_v1",j["job_id"],"fixture-worker")
        def start(j,c,spec):
            return rpc("factory_start_visual_review_v1",j["job_id"],c["claim_token"],SPEC,spec)
        def result(j,passed=True):
            identity={k:v for k,v in j["identity"].items() if k not in ("team_plan_id","preview_url")}
            finding={"surface_key":"home","dimension":"workflow_clarity","severity":"major","observation":"No visible action",
                     "correction":"Show primary action","scope_paths":["app/components/Workspace.tsx"]}
            rows=[{"surface_key":"home","viewport":v,"capture_sha256":h*64,"observation":"Observed UI",
                   "scores":{k:(2 if not passed and k=="workflow_clarity" else 4) for k in SCORES}}
                   for v,h in (([1440,900],"a"),([390,844],"b"))]
            return {"identity":identity,"specification_digest":SPEC,"input_digest":"e"*64,
                    "provider_ref":"resp_fixture_visual","model":"gpt-5.6-terra","passed":passed,
                    "review":{"inspection":"complete","surfaces":rows,"reference_sha256":[],"findings":[] if passed else [finding]},
                    "source":"independent_visual_reviewer_v1","release_authorized":False}
        def proposal(j,receipt,cycle):
            i=j["identity"]
            return {"schema":"factory_visual_repair_proposal_v1","run_id":i["run_id"],"change_set_id":i["change_set_id"],
                    "candidate_commit":i["candidate_commit"],"execution_generation":i["execution_generation"],
                    "specification_digest":SPEC,"review_digest":"f"*64,"attempt":cycle,"max_attempts":3,
                    "write_scopes":["app/components/Workspace.tsx"],"findings":receipt["review"]["findings"],
                    "requires_new_candidate_and_review":True,"release_authorized":False}
        def complete(j,c,receipt,p=None):
            return rpc("factory_complete_visual_review_v1",j["job_id"],c["claim_token"],receipt,p)
        f=fixture("passing")
        reject(lambda:rpc("factory_enqueue_visual_review_v1",f[1],f[2],CONTRACT,"wrong"))
        reject(lambda:db.execute("update public.factory_runs set status='awaiting_release' where id=%s",(f[1],)))
        j=enqueue(f)
        assert enqueue(f)["job_id"]==j["job_id"]
        c=claim(j)
        assert claim(j) is None
        bad={**f[0][-1],"surfaces":[]}
        reject(lambda:start(j,c,bad))
        assert start(j,c,f[0][-1])["status"]=="evaluating"
        reject(lambda:start(j,c,f[0][-1]))
        assert claim(j) is None
        missing=result(j)
        missing["review"]["surfaces"].pop()
        reject(lambda:complete(j,c,missing))
        false_pass=result(j,False)
        false_pass["passed"]=True
        reject(lambda:complete(j,c,false_pass))
        receipt=result(j)
        assert complete(j,c,receipt)["status"]=="passed"
        assert complete(j,c,receipt)["status"]=="passed"
        assert enqueue(f)["receipt"]==receipt
        assert one("select count(*) from public.factory_definition_of_done_evidence where run_id=%s and status='passed'",(f[1],))==1
        assert one("select status from public.factory_runs where id=%s",(f[1],))=="preview_ready"
        db.execute("update public.factory_runs set status='awaiting_release' where id=%s",(f[1],))
        assert one("select status from public.factory_runs where id=%s",(f[1],))=="awaiting_release"
        reject(lambda:db.execute("update public.factory_runs set candidate_commit=%s where id=%s",("f"*40,f[1])))
        db.execute("update public.factory_runs set status='preview_ready' where id=%s",(f[1],))

        f=fixture("reference-fence")
        pid,_,request,jid,_,_,spec=f[0]
        actor,attachment=uuid4(),uuid4()
        obj=f"{actor}/continuations/{pid}/{request}/{attachment}-fixture.png"
        digest="b"*64
        row={"attachment_id":str(attachment),"sha256":digest,"media_type":"image/png","size_bytes":1024}
        request_digest=one("select request_snapshot->>'digest' from public.factory_journeys where id=%s",(jid,))
        db.execute("""update public.factory_journeys set request_source='factory-console',auth_actor_ref=%s,request_digest=%s,
            request_snapshot=jsonb_set(jsonb_set(request_snapshot,'{visual_reference_inventory_v1,references}',%s::jsonb),
            '{visual_reference_inventory_v1,reference_count}','1'::jsonb) where id=%s""",
            ("console:"+str(actor),request_digest,json.dumps([row]),jid))
        db.execute("insert into public.factory_project_attachments values(%s,%s,%s,%s,'factory-project-files',%s,%s,'image/png',1024,now())",
            (attachment,pid,request,actor,obj,digest))
        j=enqueue(f);c=claim(j)
        def read_ref(a=attachment,t=c["claim_token"]):
            return rpc("factory_authorize_visual_reference_read_v1",j["job_id"],t,a)
        receipt=read_ref()
        assert receipt["path"]==obj and receipt["sha256"]==digest
        reject(lambda:read_ref(uuid4()))
        reject(lambda:read_ref(t=uuid4()))
        db.execute("update public.factory_project_attachments set sha256=%s where id=%s",("a"*64,attachment))
        reject(read_ref)
        db.execute("update public.factory_project_attachments set sha256=%s where id=%s",(digest,attachment))
        db.execute("update public.factory_project_execution_controls set state='paused' where project_id=%s",(pid,))
        reject(read_ref)
        db.execute("update public.factory_project_execution_controls set state='running' where project_id=%s",(pid,))
        db.execute("update public.factory_visual_review_jobs set lease_expires_at=now()-interval '1 second' where id=%s",(j["job_id"],))
        reject(read_ref)
        assert db.execute("""select has_function_privilege('anon','public.factory_authorize_visual_reference_read_v1(uuid,uuid,uuid)','execute'),
            has_function_privilege('authenticated','public.factory_authorize_visual_reference_read_v1(uuid,uuid,uuid)','execute'),
            has_function_privilege('service_role','public.factory_authorize_visual_reference_read_v1(uuid,uuid,uuid)','execute')""").fetchone()==(False,False,True)

        f=fixture("pause")
        j=enqueue(f);c=claim(j)
        db.execute("update public.factory_project_execution_controls set state='paused' where project_id=%s",(f[0][0],))
        reject(lambda:start(j,c,f[0][-1]))
        db.execute("update public.factory_project_execution_controls set state='running',generation=2 where project_id=%s",(f[0][0],))
        reject(lambda:start(j,c,f[0][-1]))
        f=fixture("lost-call")
        j=enqueue(f);c=claim(j);start(j,c,f[0][-1])
        db.execute("update public.factory_visual_review_jobs set lease_expires_at=now()-interval '1 minute' where id=%s",(j["job_id"],))
        assert claim(j) is None
        assert rpc("factory_recover_visual_review_v1")==1
        assert enqueue(f)["status"]=="uncertain"
        assert claim(j) is None
        reject(lambda:complete(j,c,result(j)))
        f=fixture("retry-before-start")
        j=enqueue(f);c=claim(j)
        db.execute("update public.factory_visual_review_jobs set lease_expires_at=now()-interval '1 minute' where id=%s",(j["job_id"],))
        c2=claim(j)
        assert c2["claim_token"]!=c["claim_token"]
        reject(lambda:start(j,c,f[0][-1]))
        assert rpc("factory_block_visual_review_v1",j["job_id"],c2["claim_token"],"missing_fixture")["status"]=="blocked"

        f=fixture("repair")
        for cycle,sha in enumerate(("a"*40,"b"*40,"c"*40,"d"*40),1):
            if cycle>1:f=fixture("repair",sha,existing=f[0])
            j=enqueue(f);c=claim(j)
            assert c["repair_count"]==cycle-1
            start(j,c,f[0][-1])
            receipt=result(j,False)
            # Existing reconciler may independently record the browser-only
            # Preview while the visual worker runs. Repair must reopen V2.
            db.execute("update public.factory_journeys set state='preview_verified',candidate_commit=%s where id=%s",(sha,f[0][3]))
            if cycle<=3:
                p=proposal(j,receipt,cycle)
                out_of_scope={**p,"write_scopes":["supabase/migrations/unsafe.sql"]}
                reject(lambda:complete(j,c,receipt,out_of_scope))
                assert one("select count(*) from public.factory_repair_jobs where change_set_id=%s",(f[0][5],))==cycle-1
                done=complete(j,c,receipt,p)
                assert done["status"]=="repair_queued"
                assert complete(j,c,receipt,p)["repair_job_id"]==done["repair_job_id"]
                assert one("select owner_agent_key from public.factory_repair_jobs where id=%s",(done["repair_job_id"],))=="ui-builder"
                assert one("select status from public.factory_runs where id=%s",(f[1],))=="repair_pending"
                assert db.execute("select state,candidate_commit from public.factory_journeys where id=%s",(f[0][3],)).fetchone()==("executing",None)
            else:
                assert complete(j,c,receipt)["status"]=="exhausted"
                assert one("select status from public.factory_change_sets where id=%s",(f[0][5],))=="blocked"
        assert one("select count(*) from public.factory_repair_jobs where change_set_id=%s",(f[0][5],))==3
        assert one("select count(*) from public.factory_specialist_lane_jobs where role='visual' and required")==0
    print("VISUAL_REVIEW_QUEUE_ISOLATED_POSTGRES=PASS; exact coverage, lease, Pause, replay, repair scope, three-cycle ceiling")

if __name__=="__main__":main()

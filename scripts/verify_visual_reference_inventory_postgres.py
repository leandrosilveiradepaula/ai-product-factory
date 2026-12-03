"""Actual PostgreSQL trigger QA; only a disposable local CI database."""
import hashlib
import json
import os
from pathlib import Path
from uuid import UUID

import psycopg

DSN="postgresql://factory_ci:factory_ci@127.0.0.1:5432/factory_visual_inventory_test"

def uid(n):return str(UUID(int=n))

def main():
    if os.environ.get("FACTORY_VISUAL_INVENTORY_TEST_ISOLATED")!="true" or os.environ.get("FACTORY_VISUAL_INVENTORY_TEST_DSN")!=DSN:
        raise SystemExit("refusing non-isolated database")
    with psycopg.connect(DSN,autocommit=True) as db:
        with db.cursor() as cur:
            cur.execute("""create role anon nologin; create role authenticated nologin; create role service_role nologin;
              create table public.factory_project_attachments(
                id uuid primary key,project_id uuid,draft_id uuid,operator_user_id uuid,
                storage_bucket text,mime_type text,sha256 text,size_bytes bigint,finalized_at timestamptz);
              create table public.factory_journeys(
                id uuid primary key,project_id uuid,request_id uuid,request_source text,auth_actor_ref text,
                request_digest text,request_snapshot jsonb);
              alter table public.factory_project_attachments enable row level security;
              alter table public.factory_journeys enable row level security;
              grant usage on schema public to service_role;
              grant select on public.factory_project_attachments to service_role;
              grant select,insert,update on public.factory_journeys to service_role;
              alter role service_role bypassrls;""")
            # Exercise existing production-table field names with a local-only
            # minimal fixture, not an application of the production schema.
            project,request,operator=uid(1),uid(2),uid(3)
            def attach(n,p,q,o,mime="image/png",final=True):
                cur.execute("insert into public.factory_project_attachments values(%s,%s,%s,%s,%s,%s,%s,%s,case when %s then now() else null end)",
                            (uid(n),p,q,o,"factory-project-files",mime,"a"*64,1024,final))
            attach(10,project,request,operator)
            attach(11,project,request,operator,"text/plain")
            attach(12,uid(20),request,operator)
            attach(13,project,uid(21),operator)
            cur.execute(Path("supabase/migrations/20261203165520_experience_visual_reference_inventory.sql").read_text())
            text="Improve the project workflow"
            digest=hashlib.sha256(text.encode()).hexdigest()
            snapshot=json.dumps({"text":text,"digest":digest})
            def insert(jid,req,source="factory-console",actor="console:"+operator):
                cur.execute("insert into public.factory_journeys values(%s,%s,%s,%s,%s,%s,%s::jsonb) returning request_snapshot",
                    (jid,project,req,source,actor,digest,snapshot))
                return cur.fetchone()[0]
            cur.execute("set role service_role")
            result=insert(uid(50),request)
            inv=result["visual_reference_inventory_v1"]
            assert inv["request_id"]==request and inv["project_id"]==project
            assert inv["request_digest"]==digest and inv["reference_count"]==1
            assert inv["references"]==[{"attachment_id":uid(10),"sha256":"a"*64,"media_type":"image/png","size_bytes":1024}]
            empty=insert(uid(51),uid(30),"github-owner","github-owner")
            assert empty["visual_reference_inventory_v1"]["references"]==[]
            cur.execute("reset role")
            attach(14,project,request,operator)
            cur.execute("select request_snapshot from public.factory_journeys where id=%s",(uid(50),))
            assert cur.fetchone()[0]==result
            def rejected(sql,args=(),code="PT409"):
                try:
                    cur.execute(sql,args)
                except psycopg.Error as exc:
                    assert exc.sqlstate==code,(exc.sqlstate,code)
                else:raise AssertionError("unsafe operation accepted")
            cur.execute("set role service_role")
            rejected("update public.factory_journeys set request_snapshot=request_snapshot-'visual_reference_inventory_v1' where id=%s",(uid(50),))
            cur.execute("reset role")
            attach(15,project,uid(31),uid(99))
            cur.execute("set role service_role")
            try:insert(uid(52),uid(31))
            except psycopg.Error as exc:assert exc.sqlstate=="PT409"
            else:raise AssertionError("cross-actor attachment accepted")
            cur.execute("reset role")
            cur.execute("select has_function_privilege('anon','public.factory_freeze_visual_reference_inventory_v1()','execute'),has_function_privilege('authenticated','public.factory_freeze_visual_reference_inventory_v1()','execute'),has_function_privilege('service_role','public.factory_freeze_visual_reference_inventory_v1()','execute')")
            assert cur.fetchone()==(False,False,True)
            cur.execute("select prosecdef from pg_proc where oid='public.factory_freeze_visual_reference_inventory_v1()'::regprocedure")
            assert cur.fetchone()==(False,)
    print("VISUAL_REFERENCE_INVENTORY_ISOLATED_POSTGRES=PASS; no production writes, no model calls")

if __name__=="__main__":main()

-- CANDIDATE ONLY. Apply to isolated PostgreSQL first. No production rollout.
-- Dedicated visual queue and one atomic handoff into existing repair waves.
begin;
create table public.factory_visual_review_jobs (
 id uuid primary key default gen_random_uuid(),
 project_id uuid not null references public.factory_projects(id),
 request_id uuid not null,
 run_id uuid not null references public.factory_runs(id),
 change_set_id uuid not null references public.factory_change_sets(id),
 team_plan_id uuid not null references public.factory_execution_team_plans(id),
 candidate_commit text not null check(candidate_commit ~ '^[a-f0-9]{40}$'),
 execution_generation bigint not null check(execution_generation>0),
 contract_digest text not null check(contract_digest ~ '^[a-f0-9]{64}$'),
 deployment_ref text not null check(length(deployment_ref) between 1 and 240),
 preview_url text not null check(preview_url ~ '^https://[a-z0-9][a-z0-9-]*\.vercel\.app/?$'),
 status text not null default 'queued' check(status in ('queued','claimed','evaluating','passed','repair_queued','blocked','exhausted','uncertain')),
 claim_token uuid,
 lease_owner text,
 lease_expires_at timestamptz,
 specification_digest text,
 specification jsonb,
 receipt jsonb,
 repair_job_id uuid references public.factory_repair_jobs(id),
 reason text,
 created_at timestamptz not null default now(),
 updated_at timestamptz not null default now(),
 unique(change_set_id,candidate_commit),
 unique(run_id,candidate_commit)
);
alter table public.factory_visual_review_jobs enable row level security;
revoke all on public.factory_visual_review_jobs from public,anon,authenticated;
grant select,insert,update on public.factory_visual_review_jobs to service_role;
create index factory_visual_review_jobs_queue_idx on public.factory_visual_review_jobs(status,created_at);

-- Only completed visual failures create an OPTIONAL specialist provenance row.
-- Existing security/qa/operations claim APIs and required-role counts remain
-- unchanged. The visual lane has its own lease, verdict and release gate.
alter table public.factory_specialist_lane_jobs
 drop constraint factory_specialist_lane_jobs_role_check,
 add constraint factory_specialist_lane_jobs_role_check check(role in ('security','qa','operations','visual'));
alter table public.factory_repair_jobs
 drop constraint factory_repair_jobs_source_role_check,
 add constraint factory_repair_jobs_source_role_check check(source_role in ('security','qa','visual'));

-- Re-read the actual candidate and authoritative bound plan at every transition.
-- Run, set and project/control row locks fence Pause and concurrent integration.
create function public.factory_visual_review_fence_v1(
 p_run_id uuid,p_sha text,p_contract text,p_deployment text
) returns jsonb language plpgsql security invoker set search_path='' as $fn$
declare r public.factory_runs%rowtype; s public.factory_change_sets%rowtype;
 j public.factory_journeys%rowtype; t public.factory_tasks%rowtype;
 v_generation bigint; v_plan jsonb; v_url text; v_count integer;
begin
 select * into r from public.factory_runs where id=p_run_id for update;
 if not found or r.status is distinct from 'preview_ready'
    or r.candidate_commit is distinct from p_sha
    or r.metadata->>'source' is distinct from 'change-set'
    or r.lease_owner is not null or r.lease_expires_at is not null
 then raise exception 'visual candidate run not current' using errcode='PT409'; end if;
 select * into t from public.factory_tasks where id=r.task_id;
 select * into s from public.factory_change_sets where id=(r.metadata->>'change_set_id')::uuid for update;
 if not found or s.project_id is distinct from t.project_id or s.release_run_id is distinct from r.id
    or s.candidate_commit is distinct from p_sha or s.status is distinct from 'ci_pending'
    or s.integration_branch is distinct from r.branch_name
    or s.integration_branch in ('main','master') or s.lease_owner is not null or s.lease_expires_at is not null
 then raise exception 'visual candidate Change Set not current' using errcode='PT409'; end if;
 select c.generation into v_generation from public.factory_project_execution_controls c
 join public.factory_projects p on p.id=c.project_id
 where c.project_id=s.project_id and p.is_active and c.state='running' and c.generation>0 for share of c,p;
 if not found or r.metadata->>'execution_generation' is distinct from v_generation::text
 then raise exception 'visual candidate epoch revoked' using errcode='PT409'; end if;
 select * into j from public.factory_journeys where id=r.journey_id for share;
 if not found or j.id is distinct from s.journey_id or j.project_id is distinct from s.project_id
    or j.candidate_commit is distinct from p_sha or j.execution_generation is distinct from v_generation
    or j.state not in ('executing','preview_verified')
 then raise exception 'visual journey candidate not current' using errcode='PT409'; end if;
 select plan into v_plan from public.factory_execution_team_plans where id=s.team_plan_id and project_id=s.project_id for share;
 if not found or v_plan->'product_experience'->>'required' is distinct from 'true'
    or v_plan->'product_experience'->>'digest' is distinct from p_contract
    or p_contract !~ '^[a-f0-9]{64}$'
 then raise exception 'visual plan binding missing' using errcode='PT409'; end if;
 if not exists(select 1 from public.factory_evaluations e where e.run_id=r.id
     and e.eval_type='experience_browser' and e.status='success' and e.baseline_ref=p_sha
     and e.result->>'candidate_commit'=p_sha and e.result->>'contract_digest'=p_contract
     and e.result->>'deployment_ref'=p_deployment
     and e.result->'report'->>'source'='factory_trusted_chromium')
 then raise exception 'visual browser proof missing' using errcode='PT409'; end if;
 select count(distinct d.metadata->>'preview_url'),min(d.metadata->>'preview_url') into v_count,v_url
 from public.factory_deployments d where d.run_id=r.id and d.environment='preview' and d.status='success'
    and d.deployment_ref=p_deployment and d.metadata->>'candidate_commit'=p_sha;
 if v_count<>1 or v_url is null or v_url !~ '^https://[a-z0-9][a-z0-9-]*\.vercel\.app/?$'
 then raise exception 'exact visual deployment proof missing' using errcode='PT409'; end if;
 return jsonb_build_object('project_id',s.project_id,'request_id',j.request_id,'run_id',r.id,
    'change_set_id',s.id,'team_plan_id',s.team_plan_id,'candidate_commit',p_sha,
    'execution_generation',v_generation,'contract_digest',p_contract,'deployment_ref',p_deployment,'preview_url',v_url);
end $fn$;

create function public.factory_enqueue_visual_review_v1(p_run_id uuid,p_sha text,p_contract text,p_deployment text)
returns jsonb language plpgsql security invoker set search_path='' as $fn$
declare v jsonb; q public.factory_visual_review_jobs%rowtype;
begin
 v:=public.factory_visual_review_fence_v1(p_run_id,p_sha,p_contract,p_deployment);
 insert into public.factory_visual_review_jobs(project_id,request_id,run_id,change_set_id,team_plan_id,candidate_commit,
    execution_generation,contract_digest,deployment_ref,preview_url)
 values((v->>'project_id')::uuid,(v->>'request_id')::uuid,p_run_id,(v->>'change_set_id')::uuid,
    (v->>'team_plan_id')::uuid,p_sha,(v->>'execution_generation')::bigint,p_contract,p_deployment,v->>'preview_url')
 on conflict(change_set_id,candidate_commit) do nothing;
 select * into q from public.factory_visual_review_jobs
 where change_set_id=(v->>'change_set_id')::uuid and candidate_commit=p_sha for update;
 if q.run_id is distinct from p_run_id or q.contract_digest is distinct from p_contract
    or q.request_id is distinct from (v->>'request_id')::uuid
    or q.team_plan_id is distinct from (v->>'team_plan_id')::uuid
    or q.execution_generation is distinct from (v->>'execution_generation')::bigint
    or q.deployment_ref is distinct from p_deployment or q.preview_url is distinct from v->>'preview_url'
 then raise exception 'visual job replay changed identity' using errcode='PT409'; end if;
 return jsonb_build_object('job_id',q.id,'identity',v,'status',q.status,
    'receipt',case when q.status='passed' then q.receipt else null end,'release_authorized',false);
end $fn$;

-- Pinned claims only. Expired claims that never started can be retried;
-- evaluating jobs are NEVER reclaimable (the external call may have billed).
create function public.factory_claim_visual_review_v1(p_job_id uuid,p_worker text)
returns jsonb language plpgsql security invoker set search_path='' as $fn$
declare q public.factory_visual_review_jobs%rowtype; v jsonb; n integer;
begin
 if p_worker is null or length(p_worker) not between 1 and 120 then raise exception 'invalid visual worker' using errcode='PT400'; end if;
 select * into q from public.factory_visual_review_jobs where id=p_job_id for update;
 if not found or not (q.status='queued' or (q.status='claimed' and q.lease_expires_at<=now())) then return null; end if;
 v:=public.factory_visual_review_fence_v1(q.run_id,q.candidate_commit,q.contract_digest,q.deployment_ref);
 if v->>'execution_generation' is distinct from q.execution_generation::text
    or v->>'team_plan_id' is distinct from q.team_plan_id::text or v->>'request_id' is distinct from q.request_id::text
 then raise exception 'visual claim identity changed' using errcode='PT409'; end if;
 select count(*) into n from public.factory_repair_jobs where change_set_id=q.change_set_id and source_role='visual';
 if n>3 then raise exception 'visual repair history invalid' using errcode='PT409'; end if;
 update public.factory_visual_review_jobs set status='claimed',claim_token=gen_random_uuid(),
   lease_owner=p_worker,lease_expires_at=now()+interval '15 minutes',updated_at=now()
 where id=q.id returning * into q;
 return jsonb_build_object('job_id',q.id,'identity',v,'claim_token',q.claim_token,
   'repair_count',n,'lease_expires_at',q.lease_expires_at,'release_authorized',false);
end $fn$;

create function public.factory_start_visual_review_v1(p_job_id uuid,p_token uuid,p_spec_digest text,p_spec jsonb)
returns jsonb language plpgsql security invoker set search_path='' as $fn$
declare q public.factory_visual_review_jobs%rowtype; v jsonb; v_plan jsonb; v_snapshot jsonb; v_surfaces jsonb; v_refs jsonb; v_scopes jsonb;
begin
 select * into q from public.factory_visual_review_jobs where id=p_job_id for update;
 if not found or q.status<>'claimed' or q.claim_token is distinct from p_token or p_token is null
    or q.lease_expires_at is null or q.lease_expires_at<=now()
    or p_spec_digest is null or p_spec_digest !~ '^[a-f0-9]{64}$'
 then raise exception 'visual start lease invalid or already consumed' using errcode='PT409'; end if;
 v:=public.factory_visual_review_fence_v1(q.run_id,q.candidate_commit,q.contract_digest,q.deployment_ref);
 if v->>'execution_generation' is distinct from q.execution_generation::text
    or v->>'team_plan_id' is distinct from q.team_plan_id::text or v->>'request_id' is distinct from q.request_id::text
 then raise exception 'visual start identity changed' using errcode='PT409'; end if;
 select plan into v_plan from public.factory_execution_team_plans where id=q.team_plan_id;
 select request_snapshot into v_snapshot from public.factory_journeys where project_id=q.project_id and request_id=q.request_id;
 if v_plan->'visual_review_blueprint_v1'->>'status' is distinct from 'planned'
    or v_plan->'visual_review_blueprint_v1'->>'contract_digest' is distinct from q.contract_digest
    or v_plan->'visual_review_blueprint_v1'->>'request_id' is distinct from q.request_id::text
    or v_plan->'visual_review_blueprint_v1'->>'request_digest' is distinct from v_snapshot->>'digest'
    or v_snapshot->'visual_reference_inventory_v1'->>'request_id' is distinct from q.request_id::text
    or v_snapshot->'visual_reference_inventory_v1'->>'project_id' is distinct from q.project_id::text
    or jsonb_typeof(v_snapshot->'visual_reference_inventory_v1'->'references') is distinct from 'array'
 then raise exception 'frozen visual plan or reference inventory unavailable' using errcode='PT409'; end if;
 select coalesce(jsonb_agg(x.value-'task_keys' order by x.ord),'[]'::jsonb) into v_surfaces
 from jsonb_array_elements(v_plan->'visual_review_blueprint_v1'->'surfaces') with ordinality x(value,ord);
 v_refs:=v_snapshot->'visual_reference_inventory_v1'->'references';
 select coalesce(jsonb_agg(distinct scope order by scope),'[]'::jsonb) into v_scopes
 from jsonb_array_elements(v_plan->'product_experience'->'tasks') task,
 lateral jsonb_array_elements_text(task->'scope_keys') scope;
 if p_spec is null or jsonb_typeof(p_spec)<>'object' or octet_length(p_spec::text)>96000
    or p_spec->>'project_id' is distinct from q.project_id::text or p_spec->>'request_id' is distinct from q.request_id::text
    or p_spec->>'contract_digest' is distinct from q.contract_digest
    or p_spec->>'design_brief' is distinct from v_snapshot->>'text'
    or p_spec->'fixture_data_only' is distinct from 'true'::jsonb
    or p_spec->'surfaces' is distinct from v_surfaces or jsonb_array_length(v_surfaces) not between 1 and 12
    or p_spec->'references' is distinct from v_refs
    or p_spec->'authorized_write_scopes' is distinct from v_scopes
 then raise exception 'visual specification escaped frozen plan' using errcode='PT409'; end if;
 update public.factory_visual_review_jobs set status='evaluating',specification_digest=p_spec_digest,specification=p_spec,updated_at=now() where id=q.id;
 return jsonb_build_object('job_id',q.id,'status','evaluating','release_authorized',false);
end $fn$;

-- This checkpoint is also used after capture and immediately before/after
-- each model call. It cannot create or consume a claim.
create function public.factory_checkpoint_visual_review_v1(p_job_id uuid,p_token uuid)
returns jsonb language plpgsql security invoker set search_path='' as $fn$
declare q public.factory_visual_review_jobs%rowtype; v jsonb;
begin
 select * into q from public.factory_visual_review_jobs where id=p_job_id for update;
 if not found or q.status not in ('claimed','evaluating') or p_token is null or q.claim_token is distinct from p_token
    or q.lease_expires_at is null or q.lease_expires_at<=now()
 then raise exception 'visual checkpoint lease invalid' using errcode='PT409'; end if;
 v:=public.factory_visual_review_fence_v1(q.run_id,q.candidate_commit,q.contract_digest,q.deployment_ref);
 if v->>'execution_generation' is distinct from q.execution_generation::text
    or v->>'team_plan_id' is distinct from q.team_plan_id::text or v->>'request_id' is distinct from q.request_id::text
 then raise exception 'visual checkpoint identity changed' using errcode='PT409'; end if;
 return jsonb_build_object('job_id',q.id,'status',q.status,'release_authorized',false);
end $fn$;

-- Terminal errors never retry paid evaluation automatically. On crash
-- after start, recovery retains uncertainty instead of fabricating usage.
create function public.factory_block_visual_review_v1(p_job_id uuid,p_token uuid,p_reason text)
returns jsonb language plpgsql security invoker set search_path='' as $fn$
declare q public.factory_visual_review_jobs%rowtype; v_status text;
begin
 select * into q from public.factory_visual_review_jobs where id=p_job_id for update;
 if not found or q.status not in ('claimed','evaluating') or p_token is null or q.claim_token is distinct from p_token
    or p_reason is null or p_reason !~ '^[a-z][a-z0-9_]{0,119}$'
 then raise exception 'invalid visual block receipt' using errcode='PT409'; end if;
 v_status:=case when q.status='evaluating' then 'uncertain' else 'blocked' end;
 update public.factory_visual_review_jobs set status=v_status,reason=p_reason,claim_token=null,
    lease_owner=null,lease_expires_at=null,updated_at=now() where id=q.id;
 return jsonb_build_object('job_id',q.id,'status',v_status,'release_authorized',false);
end $fn$;

create function public.factory_recover_visual_review_v1() returns integer
language plpgsql security invoker set search_path='' as $fn$
declare n integer;
begin
 update public.factory_visual_review_jobs set status='uncertain',reason='evaluation_lease_expired',
   claim_token=null,lease_owner=null,lease_expires_at=null,updated_at=now()
 where status='evaluating' and lease_expires_at<=now();
 get diagnostics n=row_count; return n;
end $fn$;

-- The trusted Python evaluator validates all image coverage, exact model
-- receipt and rubric before settlement. SQL additionally fences identity,
-- digest, verdict and the complete set of repair paths against both the
-- frozen UI contract and the candidate's actual integrated files.
create function public.factory_complete_visual_review_v1(p_job_id uuid,p_token uuid,p_receipt jsonb,p_repair jsonb default null)
returns jsonb language plpgsql security invoker set search_path='' as $fn$
declare q public.factory_visual_review_jobs%rowtype; v jsonb; s public.factory_change_sets%rowtype;
 r public.factory_runs%rowtype; v_plan jsonb; v_paths jsonb; v_path text; v_n integer;
 v_specialist uuid; v_task uuid; v_unit uuid; v_repair uuid; v_status text; v_findings jsonb; v_agent text;
begin
 select * into q from public.factory_visual_review_jobs where id=p_job_id for update;
 if not found then raise exception 'visual job missing' using errcode='PT409'; end if;
 -- Lost completion response: same immutable receipt is idempotent. No new write.
 if q.status in ('passed','repair_queued','exhausted','blocked') and q.receipt is not null and q.receipt=p_receipt then
   return jsonb_build_object('job_id',q.id,'status',q.status,'repair_job_id',q.repair_job_id,'release_authorized',false);
 end if;
 if q.status<>'evaluating' or p_token is null or q.claim_token is distinct from p_token
    or q.lease_expires_at is null or q.lease_expires_at<=now()
 then raise exception 'visual completion lease invalid' using errcode='PT409'; end if;
 v:=public.factory_visual_review_fence_v1(q.run_id,q.candidate_commit,q.contract_digest,q.deployment_ref);
 if v->>'execution_generation' is distinct from q.execution_generation::text
    or v->>'team_plan_id' is distinct from q.team_plan_id::text or v->>'request_id' is distinct from q.request_id::text
    or p_receipt is null or jsonb_typeof(p_receipt)<>'object' or octet_length(p_receipt::text)>100000
    or p_receipt->'identity' is distinct from (v-'team_plan_id'-'preview_url')
    or p_receipt->>'specification_digest' is distinct from q.specification_digest
    or p_receipt->>'source' is distinct from 'independent_visual_reviewer_v1'
    or p_receipt->'release_authorized' is distinct from 'false'::jsonb
    or p_receipt->>'model' is distinct from 'gpt-5.6-terra'
    or coalesce(p_receipt->>'provider_ref','') !~ '^resp_[A-Za-z0-9_-]{8,160}$'
    or coalesce(p_receipt->>'input_digest','') !~ '^[a-f0-9]{64}$'
    or jsonb_typeof(p_receipt->'passed') is distinct from 'boolean'
    or p_receipt->'review'->>'inspection' is distinct from 'complete'
    or jsonb_typeof(p_receipt->'review'->'surfaces') is distinct from 'array'
    or jsonb_array_length(p_receipt->'review'->'surfaces')<2
    or jsonb_typeof(p_receipt->'review'->'findings') is distinct from 'array'
 then raise exception 'visual completion evidence invalid' using errcode='PT409'; end if;
 select * into s from public.factory_change_sets where id=q.change_set_id;
 select * into r from public.factory_runs where id=q.run_id;
 select plan into v_plan from public.factory_execution_team_plans where id=q.team_plan_id;
 v_findings:=p_receipt->'review'->'findings';
 -- Exact screen/viewport and reference coverage must survive persistence.
 if jsonb_array_length(p_receipt->'review'->'surfaces')<>2*jsonb_array_length(q.specification->'surfaces')
    or p_receipt->'review'->'reference_sha256' is distinct from
       (select coalesce(jsonb_agg(x.value->'sha256' order by x.ord),'[]'::jsonb)
        from jsonb_array_elements(q.specification->'references') with ordinality x(value,ord))
    or exists(select 1 from jsonb_array_elements(q.specification->'surfaces') spec,
        (values ('[1440,900]'::jsonb),('[390,844]'::jsonb)) as vp(viewport)
        where (select count(*) from jsonb_array_elements(p_receipt->'review'->'surfaces') obs
               where obs->>'surface_key'=spec->>'key' and obs->'viewport'=vp.viewport
                 and coalesce(obs->>'capture_sha256','') ~ '^[a-f0-9]{64}
 -- Independently reject a self-declared pass with a failing rubric or finding.
 if (p_receipt->>'passed')::boolean then
   if p_repair is not null or exists(select 1 from jsonb_array_elements(v_findings) f where f->>'severity' is distinct from 'minor')
      or exists(select 1 from jsonb_array_elements(p_receipt->'review'->'surfaces') a
        where jsonb_typeof(a->'scores') is distinct from 'object'
           or not (a->'scores' ?& array['information_hierarchy','design_system_consistency','legibility_spacing','workflow_clarity','responsive_composition','state_communication','reference_alignment'])
           or exists(select 1 from jsonb_each(a->'scores') e where jsonb_typeof(e.value)<>'number' or e.value::text not in ('4','5')))
   then raise exception 'visual pass contradicts findings or rubric' using errcode='PT409'; end if;
   v_status:='passed';
   update public.factory_repair_jobs set status='passed',candidate_commit=q.candidate_commit,updated_at=now()
   where change_set_id=q.change_set_id and project_id=q.project_id and source_role='visual' and status='integrated';
   perform public.factory_record_delivery_evidence(q.run_id,'experience_visual','passed',
     'visual-review:'||q.id::text,jsonb_build_object('candidate_commit',q.candidate_commit,
       'contract_digest',q.contract_digest,'specification_digest',q.specification_digest,'deployment_ref',q.deployment_ref,
       'visual_review_job_id',q.id,'release_authorized',false));
 else
   select count(*) into v_n from public.factory_repair_jobs where change_set_id=s.id and source_role='visual';
   if v_n>=3 then
     v_status:='exhausted';
     update public.factory_change_sets set status='blocked',
       metadata=metadata||jsonb_build_object('blocker','visual_repair_cycles_exhausted'),updated_at=now() where id=s.id;
   elsif p_repair is null then
     v_status:='blocked';
   else
     if p_repair->>'schema' is distinct from 'factory_visual_repair_proposal_v1'
        or p_repair->>'run_id' is distinct from q.run_id::text or p_repair->>'change_set_id' is distinct from q.change_set_id::text
        or p_repair->>'candidate_commit' is distinct from q.candidate_commit
        or p_repair->>'execution_generation' is distinct from q.execution_generation::text
        or p_repair->>'specification_digest' is distinct from q.specification_digest
        or p_repair->>'attempt' is distinct from (v_n+1)::text
        or p_repair->>'max_attempts' is distinct from '3'
        or p_repair->'release_authorized' is distinct from 'false'::jsonb
        or p_repair->'requires_new_candidate_and_review' is distinct from 'true'::jsonb
        or jsonb_typeof(p_repair->'write_scopes') is distinct from 'array'
        or jsonb_typeof(p_repair->'findings') is distinct from 'array'
        or not exists(select 1 from jsonb_array_elements(v_findings) f where f->>'severity' in ('major','blocking'))
        or p_repair->'findings' is distinct from (select coalesce(jsonb_agg(f.value order by f.ord),'[]'::jsonb)
           from jsonb_array_elements(v_findings) with ordinality f(value,ord) where f.value->>'severity' in ('major','blocking'))
     then raise exception 'visual repair proposal does not match failure' using errcode='PT409'; end if;
     v_paths:=p_repair->'write_scopes';
     if jsonb_array_length(v_paths) not between 1 and 64
        or jsonb_typeof(s.metadata->'integrated_files') is distinct from 'array'
     then raise exception 'visual repair scope missing' using errcode='PT409'; end if;
     for v_path in select jsonb_array_elements_text(v_paths) loop
       if v_path !~ '^[A-Za-z0-9_./@-]{1,240}$' or v_path like '/%' or v_path ~ '(^|/)\.\.?(/|$)'
          or v_path like '.github/%' or v_path like 'supabase/%'
          or not (s.metadata->'integrated_files' ? v_path)
          or not exists(select 1 from jsonb_array_elements(v_plan->'product_experience'->'tasks') task,
            lateral jsonb_array_elements_text(task->'scope_keys') scope
            where v_path=scope or starts_with(v_path,rtrim(scope,'/')||'/'))
       then raise exception 'visual repair escaped actual candidate scope' using errcode='PT409'; end if;
     end loop;
     -- Reuse one existing builder from the bound plan, not a new agent or
     -- a generic privilege grant. Every repair path must belong to that
     -- builder's original UI assignments.
     select a->>'agent_key' into v_agent
     from jsonb_array_elements(v_plan->'task_assignments') a
     where a->>'execution_lane'='builder' and a->>'execution_ready'='true'
       and a->>'agent_role' in ('development','ui')
       and length(coalesce(a->>'agent_key',''))>0
       and not exists(select 1 from jsonb_array_elements_text(v_paths) path
         where not exists(select 1 from jsonb_array_elements(v_plan->'task_assignments') own,
           lateral jsonb_array_elements_text(own->'scope_keys') scope
           where own->>'agent_key'=a->>'agent_key'
             and own->>'execution_lane'='builder' and own->>'execution_ready'='true'
             and exists(select 1 from jsonb_array_elements(v_plan->'product_experience'->'tasks') ui
                  where ui->>'task_key'=own->>'task_key')
             and (path=scope or starts_with(path,rtrim(scope,'/')||'/'))))
     order by case when a->>'agent_role'='ui' then 0 else 1 end,a->>'agent_key' limit 1;
     if v_agent is null then raise exception 'visual repair requires one authorized existing builder' using errcode='PT409'; end if;
     -- Optional terminal specialist row solely supplies existing repair FK.
     -- No QA/security PASS is asserted and no new agent permission is granted.
     insert into public.factory_specialist_lane_jobs(run_id,project_id,role,candidate_commit,status,required,findings,evidence,completed_at)
     values(q.run_id,q.project_id,'visual',q.candidate_commit,'failed',false,p_repair->'findings',
       jsonb_build_object('visual_review_job_id',q.id,'_factory_epoch',q.execution_generation,'release_authorized',false),now())
     returning id into v_specialist;
     insert into public.factory_tasks(project_id,parent_task_id,external_key,title,description,status,complexity,risk,acceptance_criteria,depends_on)
     values(q.project_id,s.root_task_id,'visual-repair-'||replace(q.id::text,'-',''),
       'Repair independently reviewed visual findings - cycle '||(v_n+1),
       'Correct the recorded UX findings inside the exact authorized files; preserve product behavior, data and security.',
       'queued','medium','{}'::jsonb,jsonb_build_array(jsonb_build_object('findings',p_repair->'findings','source_role','visual')),
       '[]'::jsonb) returning id into v_task;
     insert into public.factory_change_set_work_units(change_set_id,task_id,plan_task_key,agent_key,wave,status)
     values(s.id,v_task,'repair-visual-'||(v_n+1),v_agent,s.current_wave+1,'pending') returning id into v_unit;
     insert into public.factory_repair_jobs(project_id,change_set_id,source_run_id,specialist_job_id,source_role,cycle,max_cycles,
       owner_agent_key,candidate_commit,finding,write_scopes,status,task_id,work_unit_id)
     values(q.project_id,s.id,q.run_id,v_specialist,'visual',v_n+1,3,v_agent,q.candidate_commit,
       jsonb_build_object('findings',p_repair->'findings','visual_review_job_id',q.id),v_paths,'queued',v_task,v_unit)
     returning id into v_repair;
     update public.factory_change_sets set status='building',current_wave=s.current_wave+1,release_run_id=null,
       attempt_count=0,lease_owner=null,lease_expires_at=null,
       metadata=metadata||jsonb_build_object('repair_cycle',v_n+1,'repair_source_role','visual'),updated_at=now() where id=s.id;
     update public.factory_runs set status='repair_pending',
       metadata=metadata||jsonb_build_object('repair_job_id',v_repair,'repair_cycle',v_n+1) where id=q.run_id;
     v_status:='repair_queued';
   end if;
 end if;
 insert into public.factory_evaluations(run_id,eval_type,status,baseline_ref,result)
 values(q.run_id,'experience_visual',case when v_status='passed' then 'success' else 'failure' end,q.candidate_commit,
   jsonb_build_object('visual_review_job_id',q.id,'candidate_commit',q.candidate_commit,'status',v_status,
       'receipt',p_receipt,'repair_job_id',v_repair,'release_authorized',false));
 insert into public.factory_audit_events(project_id,task_id,run_id,actor_type,actor_ref,event_type,payload)
 values(q.project_id,r.task_id,q.run_id,'system','independent-visual-review','visual.review.completed',
   jsonb_build_object('job_id',q.id,'status',v_status,'candidate_commit',q.candidate_commit,'repair_job_id',v_repair,'release_authorized',false));
 update public.factory_visual_review_jobs set status=v_status,receipt=p_receipt,repair_job_id=v_repair,
   claim_token=null,lease_owner=null,lease_expires_at=null,updated_at=now() where id=q.id;
 return jsonb_build_object('job_id',q.id,'status',v_status,'repair_job_id',v_repair,'release_authorized',false);
end $fn$;

-- Explicit service-side RPC grants only, no definer privilege elevation.
revoke all on function public.factory_visual_review_fence_v1(uuid,text,text,text) from public,anon,authenticated;
revoke all on function public.factory_enqueue_visual_review_v1(uuid,text,text,text) from public,anon,authenticated;
revoke all on function public.factory_claim_visual_review_v1(uuid,text) from public,anon,authenticated;
revoke all on function public.factory_start_visual_review_v1(uuid,uuid,text,jsonb) from public,anon,authenticated;
revoke all on function public.factory_checkpoint_visual_review_v1(uuid,uuid) from public,anon,authenticated;
revoke all on function public.factory_block_visual_review_v1(uuid,uuid,text) from public,anon,authenticated;
revoke all on function public.factory_recover_visual_review_v1() from public,anon,authenticated;
revoke all on function public.factory_complete_visual_review_v1(uuid,uuid,jsonb,jsonb) from public,anon,authenticated;
grant execute on function public.factory_visual_review_fence_v1(uuid,text,text,text) to service_role;
grant execute on function public.factory_enqueue_visual_review_v1(uuid,text,text,text) to service_role;
grant execute on function public.factory_claim_visual_review_v1(uuid,text) to service_role;
grant execute on function public.factory_start_visual_review_v1(uuid,uuid,text,jsonb) to service_role;
grant execute on function public.factory_checkpoint_visual_review_v1(uuid,uuid) to service_role;
grant execute on function public.factory_block_visual_review_v1(uuid,uuid,text) to service_role;
grant execute on function public.factory_recover_visual_review_v1() to service_role;
grant execute on function public.factory_complete_visual_review_v1(uuid,uuid,jsonb,jsonb) to service_role;
commit;
)<>1)
    or (select count(distinct obs->>'capture_sha256') from jsonb_array_elements(p_receipt->'review'->'surfaces') obs)
       <>jsonb_array_length(p_receipt->'review'->'surfaces')
 then raise exception 'visual completion coverage differs from frozen specification' using errcode='PT409'; end if;
 -- Independently reject a self-declared pass with a failing rubric or finding.
 if (p_receipt->>'passed')::boolean then
   if p_repair is not null or exists(select 1 from jsonb_array_elements(v_findings) f where f->>'severity' is distinct from 'minor')
      or exists(select 1 from jsonb_array_elements(p_receipt->'review'->'surfaces') a
        where jsonb_typeof(a->'scores') is distinct from 'object'
           or not (a->'scores' ?& array['information_hierarchy','design_system_consistency','legibility_spacing','workflow_clarity','responsive_composition','state_communication','reference_alignment'])
           or exists(select 1 from jsonb_each(a->'scores') e where jsonb_typeof(e.value)<>'number' or e.value::text not in ('4','5')))
   then raise exception 'visual pass contradicts findings or rubric' using errcode='PT409'; end if;
   v_status:='passed';
   update public.factory_repair_jobs set status='passed',candidate_commit=q.candidate_commit,updated_at=now()
   where change_set_id=q.change_set_id and project_id=q.project_id and source_role='visual' and status='integrated';
   perform public.factory_record_delivery_evidence(q.run_id,'experience_visual','passed',
     'visual-review:'||q.id::text,jsonb_build_object('candidate_commit',q.candidate_commit,
       'contract_digest',q.contract_digest,'specification_digest',q.specification_digest,'deployment_ref',q.deployment_ref,
       'visual_review_job_id',q.id,'release_authorized',false));
 else
   select count(*) into v_n from public.factory_repair_jobs where change_set_id=s.id and source_role='visual';
   if v_n>=3 then
     v_status:='exhausted';
     update public.factory_change_sets set status='blocked',
       metadata=metadata||jsonb_build_object('blocker','visual_repair_cycles_exhausted'),updated_at=now() where id=s.id;
   elsif p_repair is null then
     v_status:='blocked';
   else
     if p_repair->>'schema' is distinct from 'factory_visual_repair_proposal_v1'
        or p_repair->>'run_id' is distinct from q.run_id::text or p_repair->>'change_set_id' is distinct from q.change_set_id::text
        or p_repair->>'candidate_commit' is distinct from q.candidate_commit
        or p_repair->>'execution_generation' is distinct from q.execution_generation::text
        or p_repair->>'specification_digest' is distinct from q.specification_digest
        or p_repair->>'attempt' is distinct from (v_n+1)::text
        or p_repair->>'max_attempts' is distinct from '3'
        or p_repair->'release_authorized' is distinct from 'false'::jsonb
        or p_repair->'requires_new_candidate_and_review' is distinct from 'true'::jsonb
        or jsonb_typeof(p_repair->'write_scopes') is distinct from 'array'
        or jsonb_typeof(p_repair->'findings') is distinct from 'array'
        or not exists(select 1 from jsonb_array_elements(v_findings) f where f->>'severity' in ('major','blocking'))
        or p_repair->'findings' is distinct from (select coalesce(jsonb_agg(f.value order by f.ord),'[]'::jsonb)
           from jsonb_array_elements(v_findings) with ordinality f(value,ord) where f.value->>'severity' in ('major','blocking'))
     then raise exception 'visual repair proposal does not match failure' using errcode='PT409'; end if;
     v_paths:=p_repair->'write_scopes';
     if jsonb_array_length(v_paths) not between 1 and 64
        or jsonb_typeof(s.metadata->'integrated_files') is distinct from 'array'
     then raise exception 'visual repair scope missing' using errcode='PT409'; end if;
     for v_path in select jsonb_array_elements_text(v_paths) loop
       if v_path !~ '^[A-Za-z0-9_./@-]{1,240}$' or v_path like '/%' or v_path ~ '(^|/)\.\.?(/|$)'
          or v_path like '.github/%' or v_path like 'supabase/%'
          or not (s.metadata->'integrated_files' ? v_path)
          or not exists(select 1 from jsonb_array_elements(v_plan->'product_experience'->'tasks') task,
            lateral jsonb_array_elements_text(task->'scope_keys') scope
            where v_path=scope or starts_with(v_path,rtrim(scope,'/')||'/'))
       then raise exception 'visual repair escaped actual candidate scope' using errcode='PT409'; end if;
     end loop;
     -- Reuse one existing builder from the bound plan, not a new agent or
     -- a generic privilege grant. Every repair path must belong to that
     -- builder's original UI assignments.
     select a->>'agent_key' into v_agent
     from jsonb_array_elements(v_plan->'task_assignments') a
     where a->>'execution_lane'='builder' and a->>'execution_ready'='true'
       and a->>'agent_role' in ('development','ui')
       and length(coalesce(a->>'agent_key',''))>0
       and not exists(select 1 from jsonb_array_elements_text(v_paths) path
         where not exists(select 1 from jsonb_array_elements(v_plan->'task_assignments') own,
           lateral jsonb_array_elements_text(own->'scope_keys') scope
           where own->>'agent_key'=a->>'agent_key'
             and own->>'execution_lane'='builder' and own->>'execution_ready'='true'
             and exists(select 1 from jsonb_array_elements(v_plan->'product_experience'->'tasks') ui
                  where ui->>'task_key'=own->>'task_key')
             and (path=scope or starts_with(path,rtrim(scope,'/')||'/'))))
     order by case when a->>'agent_role'='ui' then 0 else 1 end,a->>'agent_key' limit 1;
     if v_agent is null then raise exception 'visual repair requires one authorized existing builder' using errcode='PT409'; end if;
     -- Optional terminal specialist row solely supplies existing repair FK.
     -- No QA/security PASS is asserted and no new agent permission is granted.
     insert into public.factory_specialist_lane_jobs(run_id,project_id,role,candidate_commit,status,required,findings,evidence,completed_at)
     values(q.run_id,q.project_id,'visual',q.candidate_commit,'failed',false,p_repair->'findings',
       jsonb_build_object('visual_review_job_id',q.id,'_factory_epoch',q.execution_generation,'release_authorized',false),now())
     returning id into v_specialist;
     insert into public.factory_tasks(project_id,parent_task_id,external_key,title,description,status,complexity,risk,acceptance_criteria,depends_on)
     values(q.project_id,s.root_task_id,'visual-repair-'||replace(q.id::text,'-',''),
       'Repair independently reviewed visual findings - cycle '||(v_n+1),
       'Correct the recorded UX findings inside the exact authorized files; preserve product behavior, data and security.',
       'queued','medium','{}'::jsonb,jsonb_build_array(jsonb_build_object('findings',p_repair->'findings','source_role','visual')),
       '[]'::jsonb) returning id into v_task;
     insert into public.factory_change_set_work_units(change_set_id,task_id,plan_task_key,agent_key,wave,status)
     values(s.id,v_task,'repair-visual-'||(v_n+1),v_agent,s.current_wave+1,'pending') returning id into v_unit;
     insert into public.factory_repair_jobs(project_id,change_set_id,source_run_id,specialist_job_id,source_role,cycle,max_cycles,
       owner_agent_key,candidate_commit,finding,write_scopes,status,task_id,work_unit_id)
     values(q.project_id,s.id,q.run_id,v_specialist,'visual',v_n+1,3,v_agent,q.candidate_commit,
       jsonb_build_object('findings',p_repair->'findings','visual_review_job_id',q.id),v_paths,'queued',v_task,v_unit)
     returning id into v_repair;
     update public.factory_change_sets set status='building',current_wave=s.current_wave+1,release_run_id=null,
       attempt_count=0,lease_owner=null,lease_expires_at=null,
       metadata=metadata||jsonb_build_object('repair_cycle',v_n+1,'repair_source_role','visual'),updated_at=now() where id=s.id;
     update public.factory_runs set status='repair_pending',
       metadata=metadata||jsonb_build_object('repair_job_id',v_repair,'repair_cycle',v_n+1) where id=q.run_id;
     v_status:='repair_queued';
   end if;
 end if;
 insert into public.factory_evaluations(run_id,eval_type,status,baseline_ref,result)
 values(q.run_id,'experience_visual',case when v_status='passed' then 'success' else 'failure' end,q.candidate_commit,
   jsonb_build_object('visual_review_job_id',q.id,'candidate_commit',q.candidate_commit,'status',v_status,
       'receipt',p_receipt,'repair_job_id',v_repair,'release_authorized',false));
 insert into public.factory_audit_events(project_id,task_id,run_id,actor_type,actor_ref,event_type,payload)
 values(q.project_id,r.task_id,q.run_id,'system','independent-visual-review','visual.review.completed',
   jsonb_build_object('job_id',q.id,'status',v_status,'candidate_commit',q.candidate_commit,'repair_job_id',v_repair,'release_authorized',false));
 update public.factory_visual_review_jobs set status=v_status,receipt=p_receipt,repair_job_id=v_repair,
   claim_token=null,lease_owner=null,lease_expires_at=null,updated_at=now() where id=q.id;
 return jsonb_build_object('job_id',q.id,'status',v_status,'repair_job_id',v_repair,'release_authorized',false);
end $fn$;

-- Explicit service-side RPC grants only, no definer privilege elevation.
revoke all on function public.factory_visual_review_fence_v1(uuid,text,text,text) from public,anon,authenticated;
revoke all on function public.factory_enqueue_visual_review_v1(uuid,text,text,text) from public,anon,authenticated;
revoke all on function public.factory_claim_visual_review_v1(uuid,text) from public,anon,authenticated;
revoke all on function public.factory_start_visual_review_v1(uuid,uuid,text,jsonb) from public,anon,authenticated;
revoke all on function public.factory_checkpoint_visual_review_v1(uuid,uuid) from public,anon,authenticated;
revoke all on function public.factory_block_visual_review_v1(uuid,uuid,text) from public,anon,authenticated;
revoke all on function public.factory_recover_visual_review_v1() from public,anon,authenticated;
revoke all on function public.factory_complete_visual_review_v1(uuid,uuid,jsonb,jsonb) from public,anon,authenticated;
grant execute on function public.factory_visual_review_fence_v1(uuid,text,text,text) to service_role;
grant execute on function public.factory_enqueue_visual_review_v1(uuid,text,text,text) to service_role;
grant execute on function public.factory_claim_visual_review_v1(uuid,text) to service_role;
grant execute on function public.factory_start_visual_review_v1(uuid,uuid,text,jsonb) to service_role;
grant execute on function public.factory_checkpoint_visual_review_v1(uuid,uuid) to service_role;
grant execute on function public.factory_block_visual_review_v1(uuid,uuid,text) to service_role;
grant execute on function public.factory_recover_visual_review_v1() to service_role;
grant execute on function public.factory_complete_visual_review_v1(uuid,uuid,jsonb,jsonb) to service_role;
commit;

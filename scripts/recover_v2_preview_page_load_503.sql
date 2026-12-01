-- Operator-only, status-only recovery; NOT a migration or an RPC.
-- The caller must verify live GitHub/CI/Vercel and the independent browser
-- witness, obtain explicit human approval, and invoke this exact body in
-- one transaction under the existing service_role. Supply the JSON request
-- via transaction-local set_config('factory.preview_503.request', ..., true).
-- mode=preflight performs no durable writes; mode=execute requires approval_ref.
-- Never run from an ordinary scheduler or against a fabricated witness.
do $recover$
declare
 q jsonb := nullif(current_setting('factory.preview_503.request',true),'')::jsonb;
 p public.factory_projects%rowtype;
 j public.factory_journeys%rowtype;
 c public.factory_project_execution_controls%rowtype;
 cs public.factory_change_sets%rowtype;
 r public.factory_runs%rowtype;
 t public.factory_tasks%rowtype;
 e public.factory_evaluations%rowtype;
 s public.factory_project_state_snapshots%rowtype;
 witness jsonb;
 expected jsonb;
 receipt jsonb;
 g jsonb;
 v_sha text;
 v_url text;
 v_pr integer;
 v_generation bigint;
 v_factory_sha text;
 v_mode text;
 v_approval text;
 v_checked timestamptz;
begin
 if current_user is distinct from 'service_role' then
   raise exception 'operator recovery requires existing service_role' using errcode='42501';
 end if;
 if jsonb_typeof(q) is distinct from 'object' then raise exception 'recovery request missing'; end if;
 v_mode:=q->>'mode'; v_sha:=q->>'candidate_commit'; v_url:=q->>'preview_url';
 v_pr:=(q->>'pr_number')::integer; v_generation:=(q->>'execution_generation')::bigint;
 v_factory_sha:=q->>'verifier_factory_commit'; v_approval:=q->>'approval_ref';
 g:=q->'verified_github'; v_checked:=(g->>'checked_at')::timestamptz;
 if v_mode is null or v_mode not in ('preflight','execute')
    or v_sha is null or v_sha !~ '^[0-9a-f]{40}$'
    or v_factory_sha is null or v_factory_sha !~ '^[0-9a-f]{40}$'
    or v_pr is null or v_pr<1 or v_generation is null or v_generation<1
    or v_url is null or v_url !~ '^https://[a-z0-9][a-z0-9-]*[.]vercel[.]app$'
    or v_checked is null or v_checked<now()-interval '10 minutes' or v_checked>now()+interval '5 seconds'
    or jsonb_typeof(g) is distinct from 'object'
    or g->>'head_sha' is distinct from v_sha
    or g->>'pr_number' is distinct from v_pr::text
    or g->>'pr_state' is distinct from 'open'
    or g->>'draft' is distinct from 'false' or g->>'merged' is distinct from 'false'
    or g->>'vercel_state' is distinct from 'success'
    or coalesce(g->>'provider_target_url','') !~ '^https://vercel[.]com/[a-z0-9-]+/[a-z0-9-]+/[A-Za-z0-9]{20,40}$'
 then raise exception 'invalid or stale live provider identity'; end if;
 if v_mode='execute' and coalesce(v_approval,'') !~
    '^https://github[.]com/leandrosilveiradepaula/ai-product-factory/issues/[1-9][0-9]*#issuecomment-[1-9][0-9]*$'
 then raise exception 'durable operator approval reference required'; end if;

 -- Project lock is the execution-control serialization boundary.
 select * into p from public.factory_projects where id=(q->>'project_id')::uuid for update;
 if not found or p.is_active is distinct from true or p.repository is distinct from g->>'repository'
    or p.manifest->'preview'->>'required' is distinct from 'true'
    or p.manifest->'preview'->>'provider' is distinct from 'vercel'
    or p.manifest->'preview'->>'mode' is distinct from 'github'
    or p.manifest->'journey_delivery_binding_v2'->>'enabled' is distinct from 'true'
 then raise exception 'active V2 Preview project required'; end if;
 select * into c from public.factory_project_execution_controls where project_id=p.id for share;
 if not found or c.state is distinct from 'running' or c.generation is distinct from v_generation
 then raise exception 'execution generation changed'; end if;
 select * into j from public.factory_journeys where id=(q->>'journey_id')::uuid and project_id=p.id for update;
 if not found or j.state is distinct from 'executing' or j.binding_version is distinct from 2
    or j.execution_generation is distinct from v_generation
    or (j.candidate_commit is not null and j.candidate_commit is distinct from v_sha)
    or j.binding->>'journey_id' is distinct from j.id::text
    or j.binding->>'project_id' is distinct from p.id::text
    or j.binding->>'request_id' is distinct from j.request_id::text
    or j.binding->>'repository' is distinct from p.repository
    or j.binding->>'source_commit' is distinct from j.source_commit
    or j.binding->>'binding_version' is distinct from '2'
    or j.binding->>'execution_generation' is distinct from v_generation::text
    or j.binding->>'policy_digest' is distinct from j.policy_digest
    or j.binding->>'policy_version' is distinct from j.project_policy_version::text
    or j.policy_digest is distinct from p.manifest->'journey_delivery_binding_v2'->>'digest'
    or j.project_policy_version::text is distinct from p.manifest->'journey_delivery_binding_v2'->>'version'
    or j.binding->>'integration_branch' is distinct from 'factory/journey-'||j.id::text
    or j.binding->>'integration_branch' is distinct from g->>'head_ref'
    or j.binding->>'preview_base_ref' is distinct from g->>'base_ref'
    or j.binding->>'release_base_ref' is distinct from 'main'
    or j.preview_merge_sha is not null or j.production_release_sha is not null
 then raise exception 'immutable journey binding changed'; end if;
 select * into cs from public.factory_change_sets where id=(q->>'change_set_id')::uuid for update;
 if not found or cs.project_id is distinct from p.id or cs.journey_id is distinct from j.id
    or cs.status is distinct from 'ci_pending' or cs.candidate_commit is distinct from v_sha
    or cs.integration_branch is distinct from g->>'head_ref'
    or cs.release_run_id is distinct from (q->>'run_id')::uuid
    or cs.lease_owner is not null or cs.lease_expires_at is not null
    or cs.metadata->'integration_release_request'->>'branch' is distinct from cs.integration_branch
    or cs.metadata->'integration_release_request'->>'candidate_commit' is distinct from v_sha
    or cs.metadata->'integration_release_request'->>'pr_number' is distinct from v_pr::text
    or cs.metadata->'integration_epoch_receipt'->>'generation' is distinct from v_generation::text
    or cs.metadata->'integration_epoch_receipt'->>'candidate_commit' is distinct from v_sha
    or cs.metadata->'integration_epoch_receipt'->>'project_id' is distinct from p.id::text
    or (select count(*) from public.factory_change_sets x where x.project_id=p.id and x.journey_id=j.id and x.status='ci_pending' and x.candidate_commit=v_sha)<>1
 then raise exception 'active Change Set or receipt changed'; end if;
 select * into r from public.factory_runs where id=cs.release_run_id for update;
 if not found or r.status is distinct from 'failed' or r.journey_id is distinct from j.id
    or r.task_id is distinct from cs.root_task_id or r.branch_name is distinct from cs.integration_branch
    or r.candidate_commit is distinct from v_sha or r.lease_owner is not null or r.lease_expires_at is not null
    or r.metadata->>'source' is distinct from 'change-set'
    or r.metadata->>'change_set_id' is distinct from cs.id::text
    or r.metadata->>'execution_generation' is distinct from v_generation::text
 then raise exception 'original terminal delivery run changed'; end if;
 select * into t from public.factory_tasks where id=r.task_id for update;
 if not found or t.status is distinct from 'failed' or t.project_id is distinct from p.id
    or t.journey_id is distinct from j.id then raise exception 'original delivery task changed'; end if;
 if exists(select 1 from public.factory_human_gates where run_id=r.id and status in ('pending','approved','resolved'))
    or exists(select 1 from public.factory_release_reports where run_id=r.id and status in ('ready','released'))
    or exists(select 1 from public.factory_deployments where run_id=r.id and environment='production' and status='success')
    or exists(select 1 from public.factory_audit_events where run_id=r.id and event_type='preview.page_load_503.operator_resumed')
 then raise exception 'release state or one-shot recovery already exists'; end if;
 if (select count(distinct role) from public.factory_specialist_lane_jobs
     where run_id=r.id and project_id=p.id and required and role in ('security','qa','operations'))<>3
    or exists(select 1 from public.factory_specialist_lane_jobs where run_id=r.id and required
       and (status is distinct from 'passed' or candidate_commit is distinct from v_sha
       or project_id is distinct from p.id or completed_at is null or completed_at>now()
       or lease_expires_at is not null))
    or not exists(select 1 from public.factory_evaluations where run_id=r.id and eval_type='github_ci'
       and status='success' and baseline_ref=v_sha and result->>'head_sha'=v_sha
       and result->>'ci_state'='success' and result->>'pr'=v_pr::text)
    or not exists(select 1 from public.factory_evaluations where run_id=r.id and eval_type='quality_gate'
       and status='success' and baseline_ref=v_sha and result->>'passed'='true')
 then raise exception 'native CI, quality, or specialist evidence missing'; end if;

 select * into e from public.factory_evaluations where run_id=r.id and eval_type='browser_e2e'
   order by created_at desc,id desc limit 1 for share;
 if not found or e.status is distinct from 'failure' or e.baseline_ref is distinct from v_url
    or e.result->>'detail' is distinct from 'preview returned HTTP 503'
    or e.result->'checks' is distinct from '["page_load"]'::jsonb
    or e.result->>'preview_url' is distinct from v_url
    or e.result->>'candidate_commit' is distinct from v_sha
    or not exists(select 1 from public.factory_deployments where run_id=r.id and environment='preview'
       and status='success' and metadata->>'provider'='vercel-github'
       and metadata->>'candidate_commit'=v_sha and metadata->>'preview_url'=v_url)
 then raise exception 'exact original root-page failure or deployment missing'; end if;
 select * into s from public.factory_project_state_snapshots where id=(q->>'snapshot_id')::uuid for share;
 if not found or s.project_id is distinct from p.id or s.run_id is not null
    or s.observed_stage is distinct from 'verification' or s.created_at<=e.created_at
    or s.created_at<now()-interval '30 minutes' or s.created_at>now()+interval '5 seconds'
    or s.evidence->>'candidate_commit' is distinct from v_sha
    or s.evidence->>'target_repository' is distinct from p.repository
    or s.evidence->'preview'->>'provider' is distinct from 'vercel'
    or s.evidence->'preview'->>'status' is distinct from 'browser_verified'
    or s.evidence->'preview'->>'url' is distinct from v_url
    or s.evidence->'preview'->>'expected_title' is distinct from coalesce(p.manifest->'preview'->>'expected_title',p.name)
    or s.evidence->'preview'->>'expected_text' is distinct from coalesce(p.manifest->'preview'->>'expected_text',p.name)
    or s.evidence->'preview'->>'verifier_factory_commit' is distinct from v_factory_sha
    or coalesce(s.evidence->'preview'->>'browser_verifier_run_id','') !~ '^[1-9][0-9]{0,18}$'
    or coalesce(s.evidence->'preview'->>'browser_request_id','') !~ '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'
    or s.source_status->>'github_target' is distinct from 'verified'
    or s.source_status->>'vercel_preview' is distinct from 'resolved'
    or s.source_status->>'browser_visual_validation' is distinct from 'success'
    or s.constraints->>'product_ready_inferred' is distinct from 'false'
    or s.constraints->>'release_candidate_ready_inferred' is distinct from 'false'
    or s.constraints->>'production_merge_authorized' is distinct from 'false'
    or exists(select 1 from public.factory_project_state_snapshots newer where newer.project_id=p.id
       and newer.created_at>s.created_at and newer.evidence->>'candidate_commit'=v_sha
       and newer.observed_stage='verification' and newer.evidence->'preview'->>'url'=v_url)
 then raise exception 'fresh exact independent browser witness required'; end if;
 witness:=s.evidence->'preview'->'v2_lineage';
 expected:=jsonb_build_object('project_id',p.id,'journey_id',j.id,'request_id',j.request_id,
   'change_set_id',cs.id,'run_id',r.id,'execution_generation',v_generation,
   'policy_digest',j.policy_digest,'policy_version',j.project_policy_version,'branch',cs.integration_branch,
   'pr_number',v_pr,'candidate_commit',v_sha,'repository',p.repository,'base_ref',g->>'base_ref',
   'provider_project',p.manifest->'preview'->>'project_name','preview_url',v_url,
   'provider_target_url',g->>'provider_target_url');
 if witness is distinct from expected then raise exception 'independent witness belongs to another V2 lineage'; end if;
 receipt:=jsonb_build_object('status','eligible','mode',v_mode,'run_id',r.id,'journey_id',j.id,
   'candidate_commit',v_sha,'snapshot_id',s.id,'failed_browser_eval_id',e.id,
   'original_browser_failure_preserved',true,'release_authorized',false,'paid_calls',0,'writes',0);
 if v_mode='execute' then
   update public.factory_runs set status='preview_ready',finished_at=null,last_error=null
     where id=r.id and status='failed' and lease_owner is null and lease_expires_at is null;
   if not found then raise exception 'run CAS failed'; end if;
   update public.factory_tasks set status='integrated',updated_at=now() where id=t.id and status='failed';
   if not found then raise exception 'task CAS failed'; end if;
   insert into public.factory_audit_events(project_id,task_id,run_id,actor_type,actor_ref,event_type,payload)
     values(p.id,t.id,r.id,'system','operator-authorized-preview-page-load-503',
     'preview.page_load_503.operator_resumed',receipt||jsonb_build_object('status','preview_ready',
       'approval_ref',v_approval,'pr_number',v_pr,'browser_e2e_result_overwritten',false,'writes',3));
   receipt:=receipt||jsonb_build_object('status','preview_ready','writes',3);
 end if;
 perform set_config('factory.preview_503.receipt',receipt::text,true);
end
$recover$;

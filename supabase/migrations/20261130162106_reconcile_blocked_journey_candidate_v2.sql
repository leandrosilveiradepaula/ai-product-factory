-- Candidate migration: same-journey V2 recovery after human-released main advances.
-- VERSIONED ONLY: this function is service-role-only and has a separate human approval gate.
-- No historical ledger updates and no bypass of any release/DoD/CI/human gate.
-- This function NEVER marks a DoD check passed, deploys, merges, releases,
-- publishes a production change, or approves a paid service.
begin;
create or replace function public.factory_reconcile_policy_blocked_journey_v2(
 p_change_set_id uuid, p_run_id uuid, p_pr_number integer,
 p_previous_commit text, p_new_commit text, p_verified_evidence jsonb
) returns jsonb
language plpgsql security invoker set search_path='' as $factory$
declare
 v_set public.factory_change_sets%rowtype;
 v_run public.factory_runs%rowtype;
 v_report public.factory_release_reports%rowtype;
 v_project public.factory_projects%rowtype;
 v_journey public.factory_journeys%rowtype;
 v_control record;
 v_request jsonb;
 v_epoch jsonb;
 v_missing jsonb;
 v_files jsonb;
 v_path jsonb;
 v_nonhuman integer;
 v_original_commit text;
 v_origin_count integer;
 v_prior_receipt jsonb;
begin
 if p_change_set_id is null or p_run_id is null or p_pr_number is null
    or p_pr_number < 1
    or p_previous_commit !~ '^[0-9a-f]{40}$'
    or p_new_commit !~ '^[0-9a-f]{40}$'
    or p_new_commit=p_previous_commit
    or jsonb_typeof(p_verified_evidence) is distinct from 'object'
    or p_verified_evidence->>'old_sha' is distinct from p_previous_commit
    or p_verified_evidence->>'new_sha' is distinct from p_new_commit
    or p_verified_evidence->>'pr_number' is distinct from p_pr_number::text
    or p_verified_evidence->>'compare_status' is distinct from 'ahead'
    or p_verified_evidence->>'behind_by' is distinct from '0'
    or coalesce((p_verified_evidence->>'ahead_by') ~ '^[1-9][0-9]*$',false) is false
    or length(coalesce(p_verified_evidence->>'reason','')) > 500
    or p_verified_evidence->>'ci_state' is distinct from 'success'
 then raise exception 'invalid blocked release candidate evidence' using errcode='PT400';
 end if;
 if (p_verified_evidence->>'ahead_by')::integer > 100 then
  raise exception 'candidate history exceeds bounded recovery' using errcode='PT400';
 end if;
 v_files:=p_verified_evidence->'changed_files';
 if jsonb_typeof(v_files) is distinct from 'array'
    or jsonb_array_length(v_files) not between 1 and 300 then
  raise exception 'bounded candidate file inventory required' using errcode='PT400';
 end if;
 for v_path in select value from jsonb_array_elements(v_files) loop
  if jsonb_typeof(v_path) is distinct from 'string'
     or length(v_path#>>'{}') not between 1 and 240
     or (v_path#>>'{}') ~ '(^/|\\|//|(^|/)\.\.?(/|$))'
  then raise exception 'unsafe candidate path' using errcode='PT400'; end if;
 end loop;

 select * into v_set from public.factory_change_sets
 where id=p_change_set_id for update;
 if not found or v_set.status<>'ci_pending'
    or v_set.release_run_id is distinct from p_run_id
    or v_set.candidate_commit is distinct from p_previous_commit
    or v_set.integration_branch in ('main','master')
    or v_set.journey_id is null
    or v_set.integration_branch is distinct from 'factory/journey-'||v_set.journey_id::text
    or v_set.lease_owner is not null or v_set.lease_expires_at is not null
 then raise exception 'nonproduction change set identity revoked' using errcode='PT409'; end if;

 select * into v_project from public.factory_projects
 where id=v_set.project_id for share;
 if not found or v_project.is_active is distinct from true
    or v_project.project_kind not in ('greenfield','existing')
    or v_project.repository is distinct from p_verified_evidence->>'repository'
 then raise exception 'active project identity revoked' using errcode='PT409'; end if;
 if p_verified_evidence->>'branch' is distinct from v_set.integration_branch then
  raise exception 'nonproduction branch mismatch' using errcode='PT409'; end if;
 select state,generation,version into v_control
 from public.factory_project_execution_controls
 where project_id=v_set.project_id for share;
 if not found or v_control.state is distinct from 'running'
    or v_control.generation<=0 then
  raise exception 'project generation revoked' using errcode='PT409'; end if;

 select * into v_run from public.factory_runs where id=p_run_id for update;
 if not found or v_run.task_id is distinct from v_set.root_task_id
    or v_run.status is distinct from 'release_policy_blocked'
    or v_run.candidate_commit is distinct from p_previous_commit
    or v_run.branch_name is distinct from v_set.integration_branch
    or v_run.lease_owner is not null or v_run.lease_expires_at is not null
    or v_run.metadata->>'source' is distinct from 'change-set'
    or v_run.metadata->>'change_set_id' is distinct from p_change_set_id::text
    or v_run.metadata->>'execution_generation' is distinct from v_control.generation::text
    or v_run.journey_id is distinct from v_set.journey_id
 then raise exception 'blocked release run identity revoked' using errcode='PT409'; end if;

 -- Exact still-blocked main-target V2 journey; never revoke a human gate.
 select * into v_journey from public.factory_journeys
 where id=v_set.journey_id and project_id=v_set.project_id for update;
 if not found or v_journey.state is distinct from 'preview_verified'
    or v_journey.candidate_commit is distinct from p_previous_commit
    or v_journey.preview_merge_sha is not null or v_journey.production_release_sha is not null
    or v_journey.binding_version is distinct from 2
    or v_journey.execution_generation is distinct from v_control.generation
    or v_journey.source_commit is distinct from v_set.source_commit
    or coalesce(v_journey.source_commit,'') !~ '^[0-9a-f]{40}$'
    or v_journey.binding->>'journey_id' is distinct from v_journey.id::text
    or v_journey.binding->>'project_id' is distinct from v_set.project_id::text
    or v_journey.binding->>'request_id' is distinct from v_journey.request_id::text
    or v_journey.binding->>'repository' is distinct from v_project.repository
    or v_journey.binding->>'integration_branch' is distinct from v_set.integration_branch
    or v_journey.binding->>'source_commit' is distinct from v_set.source_commit
    or v_journey.binding->>'policy_digest' is distinct from v_journey.policy_digest
    or v_project.manifest#>>'{journey_delivery_binding_v2,digest}' is distinct from v_journey.policy_digest
    or v_journey.binding->>'execution_generation' is distinct from v_control.generation::text
    or v_journey.binding->>'preview_base_ref' is distinct from 'main'
    or v_journey.binding->>'release_base_ref' is distinct from 'main'
    or p_verified_evidence->>'journey_id' is distinct from v_journey.id::text
    or p_verified_evidence->>'source_commit' is distinct from v_journey.source_commit
    or p_verified_evidence->>'policy_digest' is distinct from v_journey.policy_digest
    or p_verified_evidence->>'binding_version' is distinct from '2'
    or p_verified_evidence->>'execution_generation' is distinct from v_control.generation::text
    or p_verified_evidence->>'control_version' is distinct from v_control.version::text
    or coalesce(p_verified_evidence->>'current_main_sha','') !~ '^[0-9a-f]{40}$'
    or p_verified_evidence->>'current_main_sha'=p_new_commit
    or p_verified_evidence->>'main_compare_status' is distinct from 'ahead'
    or p_verified_evidence->>'main_behind_by' is distinct from '0'
    or coalesce(p_verified_evidence->>'main_ahead_by','') !~ '^[1-9][0-9]{0,2}$'
    or p_verified_evidence->>'ci_source' is distinct from 'github_actions_checks'
    or coalesce(p_verified_evidence->>'native_workflows','') !~ '^[1-9][0-9]*$'
    or coalesce(p_verified_evidence->>'native_checks','') !~ '^[1-9][0-9]*$'
    or p_verified_evidence->'release_authorized' is distinct from 'false'::jsonb
    or p_verified_evidence->'new_specialist_approval_required' is distinct from 'true'::jsonb
    or p_verified_evidence->'new_browser_evidence_required' is distinct from 'true'::jsonb
    or exists(select 1 from public.factory_human_gates g where g.run_id=p_run_id)
    or exists(select 1 from public.factory_audit_events a where a.run_id=p_run_id
       and a.event_type in ('release.awaiting_human_merge','release.human_merge_observed',
         'change_set.nonproduction_merge.observed','release.preview_not_required'))
    or exists(select 1 from public.factory_tool_usage u where u.run_id=p_run_id
       and u.operation in ('verified_preview_awaiting_human_merge','preview_not_required_awaiting_human_merge'))
    or not exists(select 1 from public.factory_tasks t where t.id=v_set.root_task_id
       and t.project_id=v_set.project_id and t.journey_id=v_journey.id)
 then raise exception 'V2 blocked preview binding revoked' using errcode='PT409'; end if;
 if (p_verified_evidence->>'main_ahead_by')::integer > 100 then
   raise exception 'V2 main ancestry outside recovery bound' using errcode='PT400'; end if;
 v_request:=v_set.metadata->'integration_release_request';
 v_epoch:=v_set.metadata->'integration_epoch_receipt';
 if jsonb_typeof(v_request) is distinct from 'object'
    or jsonb_typeof(v_epoch) is distinct from 'object'
    or v_request->>'candidate_commit' is distinct from p_previous_commit
    or v_request->>'branch' is distinct from v_set.integration_branch
    or v_request->>'pr_number' is distinct from p_pr_number::text
    or v_epoch->>'candidate_commit' is distinct from p_previous_commit
    or v_epoch->>'project_id' is distinct from v_set.project_id::text
    or v_epoch->>'generation' is distinct from v_control.generation::text
 then raise exception 'immutable integration epoch mismatch' using errcode='PT409'; end if;

 select * into v_report from public.factory_release_reports
 where run_id=p_run_id for update;
 if not found or v_report.project_id is distinct from v_set.project_id
    or v_report.status is distinct from 'blocked'
    or v_report.candidate_commit is distinct from p_previous_commit
    or v_report.report->>'candidate_commit' is distinct from p_previous_commit
    or v_report.report->>'release_state' is distinct from 'blocked'
    or jsonb_typeof(v_report.report->'definition_of_done'->'missing') is distinct from 'array'
 then raise exception 'prior release policy blocker absent' using errcode='PT409'; end if;
 v_missing:=v_report.report->'definition_of_done'->'missing';
 if jsonb_array_length(v_missing) not between 1 and 25 then
  raise exception 'invalid prior release blocker inventory' using errcode='PT409'; end if;
 select count(*) into v_nonhuman
 from jsonb_array_elements(v_missing) x
 where jsonb_typeof(x)='object' and x->'human_only'='false'::jsonb;
 if v_nonhuman<1 then
  raise exception 'human-only release blocker cannot requeue CI' using errcode='PT409'; end if;
 -- Verify original PR issuance and the FULL independently audited
 -- reconciliation chain; do not conflate original SHA with latest candidate.
 select count(*),max(u.metadata->>'head_sha')
 into v_origin_count,v_original_commit
 from public.factory_tool_usage u
 where u.run_id=p_run_id and u.operation='create_pr'
   and u.metadata->>'pr'=p_pr_number::text
   and u.metadata->>'change_set_id'=p_change_set_id::text;
 if v_origin_count<>1 or v_original_commit !~ '^[0-9a-f]{40}$'
 then raise exception 'immutable original PR receipt missing or ambiguous'
      using errcode='PT409'; end if;
 if v_original_commit is distinct from p_previous_commit then
   select u.metadata into v_prior_receipt
   from public.factory_tool_usage u
   where u.run_id=p_run_id and u.operation='reconcile_pr_candidate'
   order by u.created_at desc,u.id desc limit 1;
   if v_prior_receipt is null
     or v_prior_receipt->>'change_set_id' is distinct from p_change_set_id::text
     or v_prior_receipt->>'pr_number' is distinct from p_pr_number::text
     or v_prior_receipt->>'previous_commit' is distinct from v_original_commit
     or v_prior_receipt->>'old_sha' is distinct from v_original_commit
     or v_prior_receipt->>'new_sha' is distinct from p_previous_commit
     or v_prior_receipt->>'candidate_commit' is distinct from p_previous_commit
     or v_prior_receipt->>'compare_status' is distinct from 'ahead'
     or v_prior_receipt->>'behind_by' is distinct from '0'
     -- The prior exact-SHA native issuance used ci_conclusion=success.
     -- A later guarded failed-Preview recovery records ci_state=success.
     -- Admit that alias only with all verified origin and browser receipt
     -- metadata; unsigned/fabricated intermediary candidates remain blocked.
     or (
       v_prior_receipt->>'ci_conclusion' is distinct from 'success'
       and (
         v_prior_receipt->>'ci_state' is distinct from 'success'
         or v_prior_receipt->>'source' is distinct from 'github_actions_exact_sha'
         or v_prior_receipt->>'recovery_source' is distinct from 'failed_preview'
         or v_prior_receipt->>'ci_source' is distinct from 'github_actions_checks'
         or v_prior_receipt->>'release_authorized' is distinct from 'false'
         or v_prior_receipt->>'new_specialist_approval_required' is distinct from 'true'
         or v_prior_receipt->>'recheck_dod_required' is distinct from 'true'
         or coalesce((v_prior_receipt->>'native_checks') ~ '^[1-9][0-9]*$',false) is false
         or coalesce((v_prior_receipt->>'native_workflows') ~ '^[1-9][0-9]*$',false) is false
         or coalesce((v_prior_receipt->>'browser_run_id') ~ '^[1-9][0-9]*$',false) is false
         or coalesce((v_prior_receipt->>'browser_snapshot_id') ~
           '^[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$',false) is false
         or coalesce((v_prior_receipt->>'verifier_factory_sha') ~ '^[a-f0-9]{40}$',false) is false
       )
     )
     or v_prior_receipt->>'repository' is distinct from v_project.repository
     or v_prior_receipt->>'branch' is distinct from v_set.integration_branch
   then raise exception 'previous candidate reconciliation chain invalid'
        using errcode='PT409'; end if;
 end if;

 -- Retain prior verified candidate as evidence, not as current binding.
 update public.factory_journeys set state='executing',candidate_commit=null,updated_at=now()
 where id=v_journey.id and state='preview_verified' and candidate_commit=p_previous_commit;
 if not found then raise exception 'V2 preview binding CAS lost' using errcode='PT409'; end if;
 insert into public.factory_audit_events(project_id,task_id,run_id,actor_type,actor_ref,event_type,payload)
 values(v_set.project_id,v_set.root_task_id,p_run_id,'system','blocked-candidate-reconciler',
  'journey.preview_candidate.superseded',jsonb_build_object(
    'journey_id',v_journey.id,'previous_commit',p_previous_commit,'candidate_commit',p_new_commit,
    'current_main_sha',p_verified_evidence->>'current_main_sha','old_evidence_preserved',true,
    'new_browser_evidence_required',true,'release_authorized',false));
 -- Retain the blocked release report and every original evaluation and
 -- specialist review as historical evidence. New jobs MUST use the new SHA.
 update public.factory_runs
 set status='ci_pending',candidate_commit=p_new_commit,last_error=null,
     metadata=metadata||jsonb_build_object(
       'journey_candidate_recovery_v2',jsonb_build_object(
          'journey_id',v_journey.id,'previous_commit',p_previous_commit,
          'candidate_commit',p_new_commit,'at',now(),
          'release_authorized',false,'new_browser_evidence_required',true),
       'policy_blocked_candidate_recovery',
       jsonb_build_object('previous_commit',p_previous_commit,
          'candidate_commit',p_new_commit,'previous_status','release_policy_blocked',
          'release_authorized',false,'nonhuman_dod_still_pending',true,'at',now()))
 where id=p_run_id and status='release_policy_blocked';
 if not found then raise exception 'run changed during atomic recovery' using errcode='PT409'; end if;

 update public.factory_change_sets
 set candidate_commit=p_new_commit,updated_at=now(),
 metadata=jsonb_set(
   jsonb_set(v_set.metadata,
     '{integration_release_request,candidate_commit}',to_jsonb(p_new_commit),false),
     '{integration_epoch_receipt,candidate_commit}',to_jsonb(p_new_commit),false)
    ||jsonb_build_object('last_policy_blocked_candidate_reconciliation',
       jsonb_build_object('previous_commit',p_previous_commit,
          'candidate_commit',p_new_commit,'release_authorized',false,'at',now()))
 where id=p_change_set_id and status='ci_pending';
 if not found then raise exception 'change set changed during atomic recovery' using errcode='PT409'; end if;

 insert into public.factory_tool_usage(
  run_id,tool_family,operation,usage_units,estimated_cost,metadata
 ) values(p_run_id,'github','reconcile_pr_candidate',1,0,
    p_verified_evidence||jsonb_build_object(
      'change_set_id',p_change_set_id,
      'previous_commit',v_original_commit,
      'old_sha',v_original_commit,'original_head_sha',v_original_commit,
      'prior_candidate_commit',p_previous_commit,
      'candidate_commit',p_new_commit,
      'recovery_source','blocked_release_policy','ci_conclusion','success','release_authorized',false));
 insert into public.factory_audit_events(
  project_id,task_id,run_id,actor_type,actor_ref,event_type,payload
 ) values(v_set.project_id,v_set.root_task_id,p_run_id,'system',
   'blocked-candidate-reconciler','change_set.blocked_release_candidate.reconciled',
   jsonb_build_object('change_set_id',p_change_set_id,'pr_number',p_pr_number,
      'previous_commit',p_previous_commit,'candidate_commit',p_new_commit,
      'old_evidence_preserved',true,'new_specialist_approval_required',true,
      'new_browser_evidence_required',true,'nonhuman_dod_still_pending',true,
      'automatic_merge',false,'release_authorized',false,'paid_model_calls',0));
 return jsonb_build_object('status','ci_pending','run_id',p_run_id,
    'previous_commit',p_previous_commit,'candidate_commit',p_new_commit,
    'release_authorized',false,'old_evidence_preserved',true,
    'new_specialist_approval_required',true,
    'nonhuman_dod_still_pending',true,'journey_id',v_journey.id,
    'journey_state','executing','new_browser_evidence_required',true);
end;
$factory$;
revoke all on function public.factory_reconcile_policy_blocked_journey_v2(uuid,uuid,integer,text,text,jsonb)
 from public,anon,authenticated;
grant execute on function public.factory_reconcile_policy_blocked_journey_v2(uuid,uuid,integer,text,text,jsonb)
 to service_role;

CREATE OR REPLACE FUNCTION public.factory_reconcile_journey_v2(p_run_id uuid)
 RETURNS jsonb
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare
  v_run public.factory_runs%rowtype;
  v_task public.factory_tasks%rowtype;
  j public.factory_journeys%rowtype;
  c public.factory_change_sets%rowtype;
  rr public.factory_runs%rowtype;
  v_control_state text;
  v_control_generation bigint;
  v_candidate text;
  v_pr text;
  v_preview_url text;
  v_preview_merge text;
  v_not_required boolean := false;
  v_verified boolean := false;
  v_release_ready boolean := false;
  v_merge text;
  v_release_candidate text;
  v_release_status text;
begin
  select * into v_run from public.factory_runs where id=p_run_id;
  if v_run.id is null or v_run.journey_id is null then
    return jsonb_build_object('status','legacy_not_applicable');
  end if;
  select * into j from public.factory_journeys where id=v_run.journey_id for update;
  select * into v_task from public.factory_tasks where id=v_run.task_id;
  if j.id is null or v_task.id is null or v_task.project_id is distinct from j.project_id
     or v_task.journey_id is distinct from j.id
     or v_run.metadata->>'execution_generation' is distinct from j.execution_generation::text
     or j.binding->>'journey_id' is distinct from j.id::text
     or j.binding->>'request_id' is distinct from j.request_id::text
     or j.binding->>'project_id' is distinct from j.project_id::text
     or j.binding->>'source_commit' is distinct from j.source_commit
     or j.binding->>'policy_digest' is distinct from j.policy_digest
  then raise exception 'journey reconciliation identity mismatch' using errcode='PT409'; end if;
  if j.state='closed' then
    return jsonb_build_object('journey_id',j.id,'state',j.state,
      'preview_merge_sha',j.preview_merge_sha,'production_release_sha',j.production_release_sha);
  end if;
  if j.state in ('intake_accepted','awaiting_source') then
    raise exception 'journey reconciliation state is not executable' using errcode='PT409';
  end if;
  select state,generation into v_control_state,v_control_generation
    from public.factory_project_execution_controls where project_id=j.project_id;
  -- Pause/stop/epoch rotation freezes advancement, but an independently
  -- observed human merge can still be recorded after it actually occurred.
  if v_control_state='running' and v_control_generation=j.execution_generation then
    if j.state='source_bound' and exists(
      select 1 from public.factory_runs r
      where r.journey_id=j.id
        and r.metadata->>'execution_generation'=j.execution_generation::text
        and r.status in ('running','completed','preview_ready','awaiting_release','integrated','merged')
    ) then
      update public.factory_journeys set state='executing',updated_at=now() where id=j.id;
      insert into public.factory_audit_events(project_id,run_id,actor_type,actor_ref,event_type,payload)
      values(j.project_id,p_run_id,'system','journey-v2-reconciler','journey.executing',
        jsonb_build_object('journey_id',j.id,'request_id',j.request_id,'generation',j.execution_generation));
      j.state:='executing';
    end if;

    select cs.* into c from public.factory_change_sets cs
    join public.factory_runs release_run on release_run.id=cs.release_run_id
    where cs.journey_id=j.id and cs.project_id=j.project_id
      and release_run.journey_id=j.id and release_run.task_id=cs.root_task_id
      and release_run.metadata->>'execution_generation'=j.execution_generation::text
      and cs.source_commit=j.source_commit
      and cs.integration_branch=j.binding->>'integration_branch'
      and release_run.branch_name=cs.integration_branch
      and cs.candidate_commit=release_run.candidate_commit
      and cs.candidate_commit ~ '^[0-9a-f]{40}$'
      and cs.metadata->'integration_release_request'->>'candidate_commit'=cs.candidate_commit
      and cs.metadata->'integration_release_request'->>'branch'=cs.integration_branch
    order by cs.updated_at desc,cs.id desc limit 1;
    if c.id is not null then
      select * into rr from public.factory_runs where id=c.release_run_id;
      v_candidate:=c.candidate_commit;
      v_pr:=c.metadata->'integration_release_request'->>'pr_number';
      if v_pr ~ '^[1-9][0-9]*$'
         and exists(select 1 from public.factory_evaluations e
           where e.run_id=rr.id and e.eval_type='github_ci'
             and e.status='success' and e.baseline_ref=v_candidate)
         and exists(select 1 from public.factory_evaluations e
           where e.run_id=rr.id and e.eval_type='quality_gate'
             and e.status='success' and e.baseline_ref=v_candidate
             and e.result->>'passed'='true')
      then
        -- A V2 Preview must have used the journey-specific promotion branch,
        -- plus the exact candidate deployment and browser-e2e receipts.
        select d.metadata->>'preview_url' into v_preview_url
        from public.factory_deployments d
        where d.run_id=rr.id and d.environment='preview' and d.status='success'
          and d.metadata->>'candidate_commit'=v_candidate
          and nullif(d.metadata->>'preview_url','') is not null
          and exists(select 1 from public.factory_evaluations e
            where e.run_id=rr.id and e.eval_type='browser_e2e'
              and e.status='success' and e.baseline_ref=d.metadata->>'preview_url'
              and (not (rr.metadata ? 'journey_candidate_recovery_v2') or
                (rr.metadata#>>'{journey_candidate_recovery_v2,candidate_commit}'=v_candidate
                 and e.result->>'candidate_commit'=v_candidate
                 and e.created_at>=d.created_at
                 and e.created_at>=(rr.metadata#>>'{journey_candidate_recovery_v2,at}')::timestamptz)))
          and exists(select 1 from public.factory_audit_events a
            where a.run_id=rr.id and a.event_type='preview.promotion_completed'
              and a.payload->>'candidate_commit'=v_candidate
              and a.payload->>'branch'=(j.binding->>'preview_branch_prefix'||'-'||c.id::text)
              and a.payload->>'pr_number'=v_pr)
        order by d.created_at desc limit 1;
        v_not_required:=exists(
          select 1 from public.factory_tool_usage u
          where u.run_id=rr.id and u.operation='preview_not_required_awaiting_human_merge'
            and u.metadata->>'head_sha'=v_candidate and u.metadata->>'pr'=v_pr
        ) and exists(
          select 1 from public.factory_audit_events a
          where a.run_id=rr.id and a.event_type='release.preview_not_required'
            and a.payload->>'head_sha'=v_candidate and a.payload->>'pr'=v_pr
        );
        v_verified:=v_preview_url is not null or v_not_required;
        if v_verified and j.state in ('executing','preview_verified','awaiting_release') then
          if j.candidate_commit is not null and j.candidate_commit is distinct from v_candidate then
            raise exception 'journey candidate changed after verified Preview' using errcode='PT409';
          end if;
          if j.state='executing' then
            update public.factory_journeys set state='preview_verified',
              candidate_commit=v_candidate,updated_at=now() where id=j.id;
            insert into public.factory_audit_events(project_id,run_id,actor_type,actor_ref,event_type,payload)
            values(j.project_id,rr.id,'system','journey-v2-reconciler','journey.preview_verified',
              jsonb_build_object('journey_id',j.id,'candidate_commit',v_candidate,
                'preview_disposition',case when v_not_required then 'not_applicable' else 'browser_verified' end,
                'preview_url',v_preview_url,'pr_number',v_pr::bigint));
            j.state:='preview_verified';
            j.candidate_commit:=v_candidate;
          end if;
          v_release_ready:=rr.status='awaiting_release'
            and j.binding->>'release_base_ref'='main'
            and (
              (j.binding->>'preview_base_ref'='main' and exists(
                select 1 from public.factory_release_reports report
                where report.run_id=rr.id and report.project_id=j.project_id
                  and report.status='ready_for_human_release'
                  and report.candidate_commit=v_candidate
                  and report.report->'blockers'='[]'::jsonb
              ))
              or
              -- A Preview-only candidate has a production-blocked report.
              -- This *exact* production-specific blocker permits only the
              -- human nonproduction merge gate; it never releases main.
              (j.binding->>'preview_base_ref' like 'preview/%' and exists(
                select 1 from public.factory_release_reports report
                where report.run_id=rr.id and report.project_id=j.project_id
                  and report.status='blocked'
                  and report.candidate_commit=v_candidate
                  and report.report->'blockers'=jsonb_build_array(
                    'production requires a separate verified main-target release candidate')
              ))
            )
            and (v_not_required or exists(
              select 1 from public.factory_tool_usage u
              where u.run_id=rr.id and u.operation='verified_preview_awaiting_human_merge'
                and u.metadata->>'head_sha'=v_candidate and u.metadata->>'pr'=v_pr
                and u.metadata->>'preview_url'=v_preview_url))
            and exists(select 1 from public.factory_audit_events a
              where a.run_id=rr.id and a.event_type in ('release.awaiting_human_merge','release.preview_not_required')
                and a.payload->>'head_sha'=v_candidate and a.payload->>'pr'=v_pr);
          if v_release_ready and j.state='preview_verified' then
            update public.factory_journeys set state='awaiting_release',updated_at=now() where id=j.id;
            insert into public.factory_audit_events(project_id,run_id,actor_type,actor_ref,event_type,payload)
            values(j.project_id,rr.id,'system','journey-v2-reconciler','journey.awaiting_release',
              jsonb_build_object('journey_id',j.id,'candidate_commit',v_candidate,
                'pr_number',v_pr::bigint,'automatic_merge',false,
                'gate_kind',case when j.binding->>'preview_base_ref'='main'
                  then 'production_main' else 'nonproduction_preview' end,
                'target_ref',j.binding->>'preview_base_ref',
                'production_release_eligible',(j.binding->>'preview_base_ref'='main')));
            j.state:='awaiting_release';
          end if;
        end if;
      end if;

    end if;
  end if;


  -- The separate nonproduction observer verifies a HUMAN Preview merge.
  -- This can settle while the project is paused; it never authorizes main.
  -- Recovery for an ALREADY VERIFIED human Preview merge observed after
  -- the release observer changed the run to integrated/completed. No
  -- production release, main branch write, or simulated release success.
  -- Every source below is a durable exact-identity Control Plane receipt.
  if (j.state='awaiting_release'
      or (j.state='preview_verified'
        and exists (
          select 1 from public.factory_change_sets cs
          join public.factory_runs completed_run on completed_run.id=cs.release_run_id
          join public.factory_release_reports report on report.run_id=completed_run.id
          where cs.journey_id=j.id and cs.project_id=j.project_id
            and cs.status='completed' and completed_run.status='integrated'
            and completed_run.journey_id=j.id
            and completed_run.metadata->>'execution_generation'=j.execution_generation::text
            and cs.root_task_id=completed_run.task_id
            and cs.source_commit=j.source_commit
            and cs.candidate_commit=j.candidate_commit
            and completed_run.candidate_commit=j.candidate_commit
            and cs.integration_branch=j.binding->>'integration_branch'
            and completed_run.branch_name=cs.integration_branch
            and cs.metadata->'integration_release_request'->>'candidate_commit'=j.candidate_commit
            and cs.metadata->'integration_release_request'->>'branch'=cs.integration_branch
            and report.project_id=j.project_id
            and report.status='blocked'
            and report.candidate_commit=j.candidate_commit
            and report.report->'blockers'=jsonb_build_array(
              'production requires a separate verified main-target release candidate')
            -- A stored tool receipt alone does NOT prove an authentic
            -- Preview. Require the same source-bound deployed URL, exact
            -- candidate browser evaluation and journey-scoped promotion.
            and exists (
              select 1 from public.factory_tool_usage u
              join public.factory_deployments d
                on d.run_id=completed_run.id
                and d.environment='preview' and d.status='success'
                and d.metadata->>'candidate_commit'=j.candidate_commit
                and d.metadata->>'preview_url'=u.metadata->>'preview_url'
              join public.factory_evaluations browser
                on browser.run_id=completed_run.id
                and browser.eval_type='browser_e2e'
                and browser.status='success'
                and browser.baseline_ref=d.metadata->>'preview_url'
              where u.run_id=completed_run.id
                and u.operation='verified_preview_awaiting_human_merge'
                and u.metadata->>'head_sha'=j.candidate_commit
                and u.metadata->>'pr'=cs.metadata->'integration_release_request'->>'pr_number'
                and nullif(u.metadata->>'preview_url','') is not null
                and exists (
                  select 1 from public.factory_audit_events promoted
                  where promoted.run_id=completed_run.id
                    and promoted.event_type='preview.promotion_completed'
                    and promoted.payload->>'candidate_commit'=j.candidate_commit
                    and promoted.payload->>'pr_number'=cs.metadata->'integration_release_request'->>'pr_number'
                    and promoted.payload->>'branch'=
                      (j.binding->>'preview_branch_prefix'||'-'||cs.id::text)))
            and exists (
              select 1 from public.factory_evaluations ci
              where ci.run_id=completed_run.id
                and ci.eval_type='github_ci' and ci.status='success'
                and ci.baseline_ref=j.candidate_commit)
            and exists (
              select 1 from public.factory_evaluations quality
              where quality.run_id=completed_run.id
                and quality.eval_type='quality_gate' and quality.status='success'
                and quality.baseline_ref=j.candidate_commit
                and quality.result->>'passed'='true')
            and exists (
              select 1 from public.factory_audit_events a
              where a.run_id=completed_run.id
                and a.event_type='release.awaiting_human_merge'
                and a.payload->>'head_sha'=j.candidate_commit
                and a.payload->>'pr'=cs.metadata->'integration_release_request'->>'pr_number')
        )))
     and j.binding->>'preview_base_ref' like 'preview/%' then
    select a.payload->>'merge_sha' into v_preview_merge
    from public.factory_audit_events a
    join public.factory_change_sets cs on cs.release_run_id=a.run_id
    where a.run_id is not null and cs.journey_id=j.id
      and cs.project_id=j.project_id and cs.candidate_commit=j.candidate_commit
      and cs.source_commit=j.source_commit
      and cs.integration_branch=j.binding->>'integration_branch'
      and a.event_type='change_set.nonproduction_merge.observed'
      and a.payload->>'candidate_commit'=cs.candidate_commit
      and a.payload->>'base_ref'=j.binding->>'preview_base_ref'
      and a.payload->>'head_ref'=j.binding->>'integration_branch'
      and a.payload->>'repository'=j.binding->>'repository'
      and a.payload->>'pr_number'=cs.metadata->'integration_release_request'->>'pr_number'
      and a.payload->>'merge_sha' ~ '^[0-9a-f]{40}$'
      and a.payload->>'environment'='preview'
      and a.payload->>'merged'='true'
      and a.payload->>'merge_is_ancestor'='true'
      and a.payload->>'vercel_state'='success'
      and a.payload->>'production_released'='false'
      and a.payload->>'evidence_source'='github_exact_pr_and_merge_commit_status'
      -- Tighten only the post-hoc recovered path; keep the existing
      -- awaiting_release observer contract unchanged.
      and (j.state<>'preview_verified' or exists (
        select 1 from public.factory_deployments d
        join public.factory_evaluations browser
          on browser.run_id=d.run_id and browser.eval_type='browser_e2e'
          and browser.status='success'
          and browser.baseline_ref=d.metadata->>'preview_url'
        where d.run_id=cs.release_run_id
          and d.environment='preview' and d.status='success'
          and d.metadata->>'candidate_commit'=j.candidate_commit
          and d.metadata->>'preview_url'=a.payload->>'preview_url'))
    order by a.id desc limit 1;
    if v_preview_merge is not null then
      if j.preview_merge_sha is not null and j.preview_merge_sha is distinct from v_preview_merge then
        raise exception 'journey Preview merge receipt conflict' using errcode='PT409';
      end if;
      update public.factory_journeys set state='closed',
        preview_merge_sha=v_preview_merge,updated_at=now() where id=j.id;
      insert into public.factory_audit_events(project_id,run_id,actor_type,actor_ref,event_type,payload)
      values(j.project_id,p_run_id,'system','journey-v2-reconciler','journey.closed',
        jsonb_build_object('journey_id',j.id,'candidate_commit',j.candidate_commit,
          'preview_merge_sha',v_preview_merge,'closure_reason','observed_nonproduction_merge',
          'production_released',false,'automatic_merge',false));
      j.state:='closed'; j.preview_merge_sha:=v_preview_merge;
    end if;
  end if;

  -- Production remains a distinct main-target candidate and human gate.
  -- A Preview-only candidate never becomes released_observed.
  if j.state='awaiting_release' and j.binding->>'preview_base_ref'='main' then
    select report.status,report.candidate_commit,report.report->>'merge_sha'
      into v_release_status,v_release_candidate,v_merge
    from public.factory_release_reports report
    join public.factory_runs release_run on release_run.id=report.run_id
    where release_run.journey_id=j.id and report.project_id=j.project_id
      and report.status='released' and report.candidate_commit=j.candidate_commit
      and release_run.status='merged'
      and release_run.candidate_commit=report.report->>'merge_sha'
      and release_run.metadata->>'execution_generation'=j.execution_generation::text
    order by report.updated_at desc limit 1;
    if v_release_status='released' and v_merge ~ '^[0-9a-f]{40}$'
       and exists(select 1 from public.factory_audit_events a
         join public.factory_runs release_run on release_run.id=a.run_id
         where release_run.journey_id=j.id
           and a.event_type='release.human_merge_observed'
           and a.payload->>'merge_sha'=v_merge
           and coalesce(a.payload->>'candidate_commit',a.payload->>'head_sha')
               =j.candidate_commit)
    then
      if j.production_release_sha is not null and j.production_release_sha is distinct from v_merge then
        raise exception 'journey production release receipt conflict' using errcode='PT409';
      end if;
      update public.factory_journeys set state='released_observed',
        production_release_sha=v_merge,updated_at=now() where id=j.id;
      insert into public.factory_audit_events(project_id,run_id,actor_type,actor_ref,event_type,payload)
      values(j.project_id,p_run_id,'system','journey-v2-reconciler','journey.released_observed',
        jsonb_build_object('journey_id',j.id,'candidate_commit',j.candidate_commit,
          'merge_sha',v_merge,'automatic_merge',false));
      j.state:='released_observed';
    end if;
  end if;
  return jsonb_build_object('journey_id',j.id,'state',j.state,
    'candidate_commit',j.candidate_commit,'preview_merge_sha',j.preview_merge_sha,
    'production_release_sha',case when j.state='released_observed' then v_merge else j.production_release_sha end);
end $function$;

revoke all on function public.factory_reconcile_journey_v2(uuid) from public,anon,authenticated;
grant execute on function public.factory_reconcile_journey_v2(uuid) to service_role;
commit;

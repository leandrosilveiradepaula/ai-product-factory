-- Generic operator recovery admission for the same project/journey/epoch.
-- No data mutation on installation. Production requires its separate gate.
begin;

create or replace function public.factory_project_recovery_eligibility_v3(p_project_id uuid)
returns jsonb language plpgsql security invoker set search_path='' as $fn$
declare
 p public.factory_projects%rowtype; c public.factory_project_execution_controls%rowtype;
 j public.factory_journeys%rowtype; src public.factory_runs%rowtype; prior public.factory_runs%rowtype;
 t public.factory_tasks%rowtype; policy jsonb; legacy jsonb; stages jsonb; recon jsonb; gap jsonb;
 disc jsonb; spec jsonb; n int; retry_event text;
begin
 select * into p from public.factory_projects where id=p_project_id and is_active;
 select * into c from public.factory_project_execution_controls where project_id=p_project_id;
 if p.id is null or c.state is distinct from 'running' or coalesce(c.generation,0)<1 then
  return jsonb_build_object('status','not_eligible','reason','project_not_running');
 end if;
 if not public.factory_control_quiescent(p.id) or exists(
   select 1 from public.factory_runs r join public.factory_tasks rt on rt.id=r.task_id
   where rt.project_id=p.id and r.status in ('created','queued','running','implementing','ci_pending',
    'review_ready','specialist_review_pending','preview_ready','preview_running','awaiting_release')
 ) then return jsonb_build_object('status','not_eligible','reason','work_in_progress'); end if;
 if exists(select 1 from public.factory_human_gates g join public.factory_runs r on r.id=g.run_id
   join public.factory_tasks rt on rt.id=r.task_id where rt.project_id=p.id and g.status='pending')
 then return jsonb_build_object('status','not_eligible','reason','human_gate_pending'); end if;

 select count(*) into n from public.factory_journeys where project_id=p.id
    and state not in ('closed','released_observed','superseded');
 if n>1 then return jsonb_build_object('status','not_eligible','reason','ambiguous_recovery_target'); end if;
 if n=0 then
  -- Preserve the existing verified legacy path; do not create a second
  -- continuation for a repair whose durable request already exists.
  if (select count(*) from public.factory_repair_jobs r join public.factory_tasks rt on rt.id=r.task_id
      where r.project_id=p.id and rt.project_id=p.id and rt.status='blocked'
        and r.status='blocked' and r.cycle<r.max_cycles)>1
  then return jsonb_build_object('status','not_eligible','reason','ambiguous_recovery_target'); end if;
  legacy:=public.factory_blocked_recovery_eligibility_v2(p.id);
  if legacy->>'status'='eligible' then
   if exists(select 1 from public.factory_blocked_work_recovery_requests q
      where q.project_id=p.id and q.repair_job_id::text=legacy->>'repair_id')
   then return jsonb_build_object('status','not_eligible','reason','previous_recovery_requires_new_evidence'); end if;
   return legacy||jsonb_build_object('kind','legacy_repair','target_id',legacy->>'repair_id');
  end if;
  return legacy;
 end if;
 select * into j from public.factory_journeys where project_id=p.id
    and state not in ('closed','released_observed','superseded');
 policy:=p.manifest->'journey_delivery_binding_v2';
 if j.state not in ('source_bound','executing') or j.execution_generation is distinct from c.generation
   or j.source_commit is null or j.source_commit !~ '^[0-9a-f]{40}$'
   or j.candidate_commit is not null or j.work_unit_output_commit is not null
   or j.preview_merge_sha is not null or j.production_release_sha is not null
   or policy->>'enabled' is distinct from 'true'
   or policy->>'digest' is distinct from j.policy_digest
   or policy->>'version' is distinct from j.project_policy_version::text
   or j.binding->>'journey_id' is distinct from j.id::text
   or j.binding->>'project_id' is distinct from p.id::text
   or j.binding->>'request_id' is distinct from j.request_id::text
   or j.binding->>'source_commit' is distinct from j.source_commit
   or j.binding->>'repository' is distinct from p.repository
   or j.binding->>'execution_generation' is distinct from c.generation::text
   or not exists(select 1 from public.factory_journey_source_evidence_v2 e
     where e.journey_id=j.id and e.repository=p.repository and e.source_commit=j.source_commit
       and e.policy_digest=j.policy_digest and e.observed_generation=c.generation
       and e.proof_digest=j.binding->>'source_proof_digest')
   or exists(select 1 from public.factory_change_sets cs where cs.journey_id=j.id)
 then return jsonb_build_object('status','not_eligible','reason','journey_requires_specialized_recovery'); end if;
 stages:=case when p.project_kind='greenfield' then '["discovery","specification","planning"]'::jsonb
     else '["reconciliation","gap_analysis","planning"]'::jsonb end;
 select count(*) into n from public.factory_runs r where r.journey_id=j.id and r.status='failed'
    and r.execution_route='direct' and r.source_commit=j.source_commit
    and r.metadata->>'error'='planning has no actionable tasks or decisions'
    and r.metadata->'stages'=stages and r.metadata->'journey_binding_v2'=j.binding
    and r.metadata->>'execution_generation'=c.generation::text
    and r.metadata#>>'{resume_checkpoint,schema}' is distinct from 'journey_v2_planning_recovery_v1';
 if n<>1 then return jsonb_build_object('status','not_eligible','reason','journey_checkpoint_not_unique'); end if;
 select * into src from public.factory_runs r where r.journey_id=j.id and r.status='failed'
    and r.execution_route='direct' and r.source_commit=j.source_commit
    and r.metadata->>'error'='planning has no actionable tasks or decisions'
    and r.metadata->'stages'=stages and r.metadata->'journey_binding_v2'=j.binding
    and r.metadata->>'execution_generation'=c.generation::text
    and r.metadata#>>'{resume_checkpoint,schema}' is distinct from 'journey_v2_planning_recovery_v1';
 select * into t from public.factory_tasks where id=src.task_id and project_id=p.id and journey_id=j.id;
 if t.id is null or t.status is distinct from 'failed' or src.lease_owner is not null
   or src.lease_expires_at is not null or src.candidate_commit is not null
   or exists(select 1 from public.factory_tasks child where child.parent_task_id=t.id)
 then return jsonb_build_object('status','not_eligible','reason','journey_checkpoint_lineage_invalid'); end if;
 if p.project_kind='greenfield' then
  disc:=src.metadata#>'{stage_evidence,discovery,output}';
  spec:=src.metadata#>'{stage_evidence,specification,output}';
  if src.metadata->'journey_request' is distinct from j.request_snapshot
   or src.metadata#>>'{stage_evidence,discovery,status}' is distinct from 'completed'
   or src.metadata#>>'{stage_evidence,specification,status}' is distinct from 'completed'
   or src.metadata#>>'{stage_evidence,planning,status}' is distinct from 'failed'
   or not coalesce((src.metadata#>'{stage_evidence,planning,output}') @>
       '{"reason_code":"planning_non_actionable","observed_model_response":true,"tasks_count":0,"decisions_count":0,"implementation_completed":false,"requires_scope_reconciliation":true}'::jsonb,false)
   or jsonb_typeof(disc) is distinct from 'object' or jsonb_typeof(spec) is distinct from 'object'
   or disc->'problem' is null or disc->'problem'='null'::jsonb or spec->'scope' is null or spec->'scope'='null'::jsonb
   or nullif(btrim(disc#>>'{_evidence,provider_ref}'),'') is null
   or nullif(btrim(spec#>>'{_evidence,provider_ref}'),'') is null
  then return jsonb_build_object('status','not_eligible','reason','journey_checkpoint_incomplete'); end if;
 else
  recon:=src.metadata#>'{stage_evidence,reconciliation,output}';gap:=src.metadata#>'{stage_evidence,gap_analysis,output}';
  if jsonb_typeof(recon) is distinct from 'object' or nullif(btrim(recon->>'summary'),'') is null
     or jsonb_typeof(gap) is distinct from 'object' or jsonb_typeof(gap->'recommended_next_work') is distinct from 'array'
  then return jsonb_build_object('status','not_eligible','reason','journey_checkpoint_incomplete'); end if;
  if jsonb_array_length(gap->'recommended_next_work')<1 then return jsonb_build_object('status','not_eligible','reason','journey_checkpoint_incomplete'); end if;
 end if;
 select count(*) into n from public.factory_runs r where r.journey_id=j.id and r.id<>src.id;
 if n>1 then return jsonb_build_object('status','not_eligible','reason','ambiguous_recovery_target'); end if;
 if n=1 then
  select * into prior from public.factory_runs where journey_id=j.id and id<>src.id;
  if prior.task_id is distinct from t.id or prior.status is distinct from 'failed'
     or prior.execution_route is distinct from 'direct' or prior.source_commit is distinct from j.source_commit
     or prior.candidate_commit is not null or prior.lease_owner is not null or prior.lease_expires_at is not null
     or prior.metadata->'journey_binding_v2' is distinct from j.binding
     or prior.metadata->>'execution_generation' is distinct from c.generation::text
     or prior.metadata->'stages' is distinct from '["planning"]'::jsonb
     or prior.metadata#>>'{resume_checkpoint,schema}' is distinct from 'journey_v2_planning_recovery_v1'
     or prior.metadata#>>'{resume_checkpoint,source_run_id}' is distinct from src.id::text
     or prior.metadata#>>'{resume_checkpoint,journey_id}' is distinct from j.id::text
     or prior.metadata#>>'{resume_checkpoint,project_id}' is distinct from p.id::text
     or prior.metadata#>>'{resume_checkpoint,generation}' is distinct from c.generation::text
     or prior.metadata#>>'{resume_checkpoint,source_commit}' is distinct from j.source_commit
     or exists(select 1 from public.factory_tool_usage u where u.run_id=prior.id)
     or not exists(select 1 from public.factory_audit_events e where e.run_id=prior.id
         and e.project_id=p.id and e.task_id=t.id and e.event_type='journey.planning.recovery_queued'
         and e.payload->>'journey_id'=j.id::text and e.payload->>'source_run_id'=src.id::text)
  then return jsonb_build_object('status','not_eligible','reason','previous_recovery_requires_new_evidence'); end if;
  if prior.metadata->>'error'='planning_resume_provenance_preflight_failed' and not(prior.metadata ? 'stage_evidence') then
   retry_event:='journey.planning.preflight_requeued';
  elsif prior.metadata->>'error'='verified planning checkpoint is invalid'
     and jsonb_typeof(prior.metadata->'stage_evidence')='object'
     and prior.metadata#>>'{stage_evidence,planning,status}'='failed'
     and prior.metadata#>'{stage_evidence,planning,output}'='{}'::jsonb
     and ((prior.metadata->'stage_evidence')-'planning')='{}'::jsonb then
   retry_event:='journey.planning.checkpoint_requeued';
  end if;
  if retry_event is null or exists(select 1 from public.factory_audit_events e where e.run_id=prior.id and e.event_type=retry_event)
  then return jsonb_build_object('status','not_eligible','reason','previous_recovery_requires_new_evidence'); end if;
 end if;
 return jsonb_build_object('status','eligible','kind','journey_planning_checkpoint','target_id',j.id,
    'journey_id',j.id,'source_run_id',src.id,'task_id',t.id,'retry_run_id',prior.id,
    'generation',c.generation,'version',c.version);
end $fn$;

-- The existing commands table is the immutable request receipt. The live
-- status is observed from the exact linked run, never from an accepted wake.
create or replace function public.factory_project_recovery_receipt_v3(p_project_id uuid,p_command_id uuid default null)
returns jsonb language plpgsql security invoker set search_path='' as $fn$
declare cmd public.factory_project_execution_commands%rowtype; r public.factory_runs%rowtype;
 c public.factory_project_execution_controls%rowtype; t public.factory_tasks%rowtype; q public.factory_blocked_work_recovery_requests%rowtype;
 kind text; s text; reason text; request_id text; historical boolean;
begin
 select * into cmd from public.factory_project_execution_commands k where k.project_id=p_project_id
   and (p_command_id is null or k.command_id=p_command_id) and k.command='restart'
   and (k.result->>'recovery_kind'='journey_planning_checkpoint' or k.result ? 'recovery_request_id')
   order by k.created_at desc,k.command_id desc limit 1;
 if not found then return null; end if;
 select * into r from public.factory_runs where id::text=cmd.result->>'run_id';
 select * into t from public.factory_tasks where id=r.task_id and project_id=p_project_id;
 select * into c from public.factory_project_execution_controls where project_id=p_project_id;
 if t.id is null or t.id::text is distinct from cmd.result->>'task_id' then return null; end if;
 if cmd.result->>'recovery_kind'='journey_planning_checkpoint' then
  kind:='journey_planning_checkpoint';request_id:=cmd.command_id::text;
  if r.journey_id::text is distinct from cmd.result->>'journey_id'
    or t.journey_id is distinct from r.journey_id
    or r.metadata#>>'{resume_checkpoint,source_run_id}' is distinct from cmd.result->>'source_run_id'
    or r.metadata->>'execution_generation' is distinct from cmd.result->>'generation'
  then return null;end if;
  historical:=not exists(select 1 from public.factory_journeys j where j.id=r.journey_id
    and j.project_id=p_project_id and j.state not in ('closed','released_observed','superseded'));
 else
  kind:='legacy_repair';
  select * into q from public.factory_blocked_work_recovery_requests where project_id=p_project_id
   and command_id=cmd.command_id and continuation_run_id=r.id and continuation_task_id=t.id;
  if q.id is null or q.id::text is distinct from cmd.result->>'recovery_request_id' then return null; end if;
  request_id:=q.id::text;
  historical:=not exists(select 1 from public.factory_tasks st where st.id=q.source_task_id
       and st.project_id=p_project_id and st.status='blocked');
 end if;
 historical:=historical or c.generation::text is distinct from cmd.result->>'generation';
 if r.status in ('completed','integrated','merged') then s:='completed';
 elsif historical or c.state is distinct from 'running' then s:='blocked';reason:='recovery_epoch_inactive';
 elsif r.status in ('created','queued') then s:='queued';
 elsif r.status in ('running','implementing') and r.lease_owner is not null
    and r.lease_expires_at>now() then s:='recovering';
 elsif r.status in ('running','implementing') then s:='blocked';reason:='worker_lease_missing';
 else s:='blocked';reason:='recovery_needs_diagnosis';end if;
 return jsonb_build_object('status',s,'kind',kind,'request_id',request_id,'command_id',cmd.command_id,
    'run_id',r.id,'task_id',t.id,'journey_id',r.journey_id,'reason',reason,
    'historical',historical,'production_release_authorized',false);
end $fn$;

create or replace function public.factory_restart_interrupted_work_v3(
 p_project_key text,p_command_id uuid,p_expected_version bigint,p_actor_id uuid
) returns jsonb language plpgsql security invoker set search_path='' as $fn$
declare p public.factory_projects%rowtype;c public.factory_project_execution_controls%rowtype;
 cmd public.factory_project_execution_commands%rowtype; eligibility jsonb; outcome jsonb; receipt jsonb;
 r public.factory_runs%rowtype; rid uuid; jid uuid; tid uuid;
begin
 if p_command_id is null or p_expected_version is null or p_expected_version<0 or p_actor_id is null
    or not exists(select 1 from public.factory_console_operators o where o.user_id=p_actor_id
       and o.is_active and o.role in ('admin','operator'))
 then raise exception 'unauthorized recovery actor' using errcode='PT403';end if;
 select * into p from public.factory_projects where project_key=p_project_key and is_active for update;
 if not found then raise exception 'project not found' using errcode='PT404';end if;
 select * into c from public.factory_project_execution_controls where project_id=p.id for update;
 select * into cmd from public.factory_project_execution_commands where project_id=p.id and command_id=p_command_id;
 if found then
  if cmd.command<>'restart' or cmd.actor_id is distinct from p_actor_id or cmd.expected_version is distinct from p_expected_version
  then raise exception 'recovery command identity mismatch' using errcode='PT409';end if;
  receipt:=public.factory_project_recovery_receipt_v3(p.id,p_command_id);
  if receipt is null then raise exception 'recovery receipt not verified' using errcode='PT409';end if;
  return receipt||jsonb_build_object('idempotent',true);
 end if;
 if c.state is distinct from 'running' or c.version is distinct from p_expected_version
 then raise exception 'project control changed' using errcode='PT409';end if;
 eligibility:=public.factory_project_recovery_eligibility_v3(p.id);
 if eligibility->>'status' is distinct from 'eligible'
 then raise exception 'recovery not eligible: %',eligibility->>'reason' using errcode='PT409';end if;
 if eligibility->>'kind'='legacy_repair' then
  outcome:=public.factory_restart_blocked_work_v2(p_project_key,p_command_id,p_expected_version,p_actor_id);
 elsif eligibility->>'kind'='journey_planning_checkpoint' then
  jid:=(eligibility->>'journey_id')::uuid;tid:=(eligibility->>'task_id')::uuid;
  outcome:=public.factory_resume_failed_journey_v2(jid);
  if outcome->>'created' is distinct from 'true' or outcome->>'journey_id' is distinct from jid::text
    or outcome->>'source_run_id' is distinct from eligibility->>'source_run_id'
    or outcome->>'generation' is distinct from c.generation::text
  then raise exception 'native recovery did not enqueue original journey' using errcode='PT409';end if;
  rid:=(outcome->>'run_id')::uuid;
  select * into r from public.factory_runs where id=rid and task_id=tid and journey_id=jid for update;
  if r.id is null or r.status is distinct from 'queued'
    or r.metadata#>>'{resume_checkpoint,source_run_id}' is distinct from eligibility->>'source_run_id'
    or (eligibility->>'retry_run_id' is not null and rid::text<>eligibility->>'retry_run_id')
  then raise exception 'native recovery receipt mismatch' using errcode='PT409';end if;
  insert into public.factory_project_execution_commands(project_id,command_id,command,expected_version,actor_id,result)
  values(p.id,p_command_id,'restart',p_expected_version,p_actor_id,jsonb_build_object(
     'project_id',p.id,'command','restart','state','running','version',c.version,'generation',c.generation,
     'created',true,'recovery_kind','journey_planning_checkpoint','journey_id',jid,'source_run_id',eligibility->>'source_run_id',
     'task_id',tid,'run_id',rid,'production_release_authorized',false));
  insert into public.factory_audit_events(project_id,task_id,run_id,actor_type,actor_ref,event_type,payload)
  values(p.id,tid,rid,'human',p_actor_id::text,'project.recovery.queued',jsonb_build_object(
    'command_id',p_command_id,'journey_id',jid,'source_run_id',eligibility->>'source_run_id',
    'generation',c.generation,'recovery_kind','journey_planning_checkpoint','paid_calls',0,'production_release_authorized',false));
 else raise exception 'unrecognized recovery strategy' using errcode='PT409';end if;
 receipt:=public.factory_project_recovery_receipt_v3(p.id,p_command_id);
 if receipt is null or receipt->>'status' is distinct from 'queued'
   or not exists(select 1 from public.factory_project_control_wakes w where w.project_id=p.id
      and w.command_id=p_command_id and w.generation=c.generation and w.status='pending')
 then raise exception 'recovery wake or receipt was not committed' using errcode='PT409';end if;
 return receipt||jsonb_build_object('idempotent',false);
end $fn$;

revoke all on function public.factory_project_recovery_eligibility_v3(uuid) from public,anon,authenticated;
revoke all on function public.factory_project_recovery_receipt_v3(uuid,uuid) from public,anon,authenticated;
revoke all on function public.factory_restart_interrupted_work_v3(text,uuid,bigint,uuid) from public,anon,authenticated;
grant execute on function public.factory_project_recovery_eligibility_v3(uuid) to service_role;
grant execute on function public.factory_project_recovery_receipt_v3(uuid,uuid) to service_role;
grant execute on function public.factory_restart_interrupted_work_v3(text,uuid,bigint,uuid) to service_role;
commit;

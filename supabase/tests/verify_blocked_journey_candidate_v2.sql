-- Real PostgreSQL transaction, synthetic identities only.
\set ON_ERROR_STOP on
do $acl$
begin
 if has_function_privilege('anon','public.factory_reconcile_policy_blocked_journey_v2(uuid,uuid,integer,text,text,jsonb)','EXECUTE')
 or has_function_privilege('authenticated','public.factory_reconcile_policy_blocked_journey_v2(uuid,uuid,integer,text,text,jsonb)','EXECUTE')
 or not has_function_privilege('service_role','public.factory_reconcile_policy_blocked_journey_v2(uuid,uuid,integer,text,text,jsonb)','EXECUTE')
 or (select prosecdef from pg_proc where oid='public.factory_reconcile_policy_blocked_journey_v2(uuid,uuid,integer,text,text,jsonb)'::regprocedure)
 then raise exception 'V2 recovery permissions are not fail-closed'; end if;
end $acl$;
set role service_role;
do $fixture$
declare
 p uuid:='a1111111-1111-4111-8111-111111111111';
 t uuid:='a2222222-2222-4222-8222-222222222222';
 c uuid:='a3333333-3333-4333-8333-333333333333';
 r uuid:='a4444444-4444-4444-8444-444444444444';
 j uuid:='a5555555-5555-4555-8555-555555555555';
 req uuid:='a6666666-6666-4666-8666-666666666666';
 prev text:=repeat('b',40); nxt text:=repeat('c',40); src text:=repeat('e',40);
 pol text:=repeat('f',64); br text:='factory/journey-'||j::text;
 url text:='https://studio-preview.example.test';
 bind jsonb; ev jsonb; receipt jsonb;
 old_time timestamptz:=now()-interval '1 day';
begin
 bind:=jsonb_build_object('journey_id',j,'project_id',p,'request_id',req,
  'repository','owner/studio','integration_branch',br,'source_commit',src,
  'policy_digest',pol,'execution_generation',1,'preview_base_ref','main',
  'release_base_ref','main','preview_branch_prefix','preview/journey-fixture');
 insert into public.factory_projects(id,project_kind,repository,is_active,manifest)
 values(p,'greenfield','owner/studio',true,jsonb_build_object('journey_delivery_binding_v2',jsonb_build_object('digest',pol)));
 insert into public.factory_project_execution_controls(project_id,state,generation,version) values(p,'running',1,1);
 insert into public.factory_journeys(id,project_id,request_id,state,execution_generation,binding_version,policy_digest,binding,source_commit,candidate_commit)
 values(j,p,req,'preview_verified',1,2,pol,bind,src,prev);
 insert into public.factory_tasks(id,project_id,status,journey_id) values(t,p,'integrated',j);
 insert into public.factory_change_sets(id,project_id,root_task_id,release_run_id,status,candidate_commit,integration_branch,journey_id,source_commit,metadata)
 values(c,p,t,r,'ci_pending',prev,br,j,src,jsonb_build_object(
  'integration_release_request',jsonb_build_object('candidate_commit',prev,'pr_number',42,'branch',br),
  'integration_epoch_receipt',jsonb_build_object('candidate_commit',prev,'generation',1,'project_id',p)));
 insert into public.factory_runs(id,task_id,status,candidate_commit,branch_name,metadata,journey_id)
 values(r,t,'release_policy_blocked',prev,br,jsonb_build_object('source','change-set','change_set_id',c,'execution_generation',1),j);
 insert into public.factory_release_reports(id,project_id,run_id,status,candidate_commit,report)
 values(req,p,r,'blocked',prev,jsonb_build_object('candidate_commit',prev,'release_state','blocked','definition_of_done',jsonb_build_object(
 'missing',jsonb_build_array(jsonb_build_object('key','migration_validation','human_only',false),jsonb_build_object('key','human_release','human_only',true)))));
 insert into public.factory_tool_usage(run_id,tool_family,operation,usage_units,estimated_cost,metadata) values
 (r,'github','create_pr',1,0,jsonb_build_object('pr','42','head_sha',repeat('a',40),'change_set_id',c)),
 (r,'github','reconcile_pr_candidate',1,0,jsonb_build_object('change_set_id',c,'pr_number',42,
  'previous_commit',repeat('a',40),'old_sha',repeat('a',40),'new_sha',prev,'candidate_commit',prev,
  'compare_status','ahead','behind_by','0','ci_conclusion','success','repository','owner/studio','branch',br));
 insert into public.factory_evaluations(run_id,eval_type,status,baseline_ref,result,created_at)
 values(r,'browser_e2e','success',url,jsonb_build_object('candidate_commit',prev),old_time);
 insert into public.factory_deployments(run_id,environment,status,metadata,created_at)
 values(r,'preview','success',jsonb_build_object('candidate_commit',prev,'preview_url',url),old_time);
 ev:=jsonb_build_object('old_sha',prev,'new_sha',nxt,'pr_number','42','repository','owner/studio','branch',br,
  'compare_status','ahead','behind_by','0','ahead_by','4','changed_files',jsonb_build_array('app/server.js'),
  'ci_state','success','ci_source','github_actions_checks','native_workflows',1,'native_checks',2,
  'release_authorized',false,'new_specialist_approval_required',true,'new_browser_evidence_required',true,
  'journey_id',j,'source_commit',src,'policy_digest',pol,'binding_version',2,'execution_generation',1,
  'control_version',1,'current_main_sha',repeat('d',40),'main_compare_status','ahead','main_behind_by',0,'main_ahead_by',2);
 -- Rejection is transactional, including a forged new journey binding.
 begin
  perform public.factory_reconcile_policy_blocked_journey_v2(c,r,42,prev,nxt,jsonb_set(ev,'{journey_id}',to_jsonb(p)));
  raise exception 'cross-journey was accepted';
 exception when sqlstate 'PT409' then null; end;
 begin
  update public.factory_project_execution_controls set generation=2 where project_id=p;
  perform public.factory_reconcile_policy_blocked_journey_v2(c,r,42,prev,nxt,ev);
  raise exception 'stale epoch was accepted';
 exception when sqlstate 'PT409' then null; end;
 begin
  insert into public.factory_human_gates values(r,'pending');
  perform public.factory_reconcile_policy_blocked_journey_v2(c,r,42,prev,nxt,ev);
  raise exception 'human gate was overridden';
 exception when sqlstate 'PT409' then null; end;
 begin
  update public.factory_journeys set state='awaiting_release' where id=j;
  perform public.factory_reconcile_policy_blocked_journey_v2(c,r,42,prev,nxt,ev);
  raise exception 'release-ready journey was overridden';
 exception when sqlstate 'PT409' then null; end;
 begin
  perform public.factory_reconcile_policy_blocked_journey_v2(c,r,42,prev,nxt,jsonb_set(ev,'{main_behind_by}','1'::jsonb));
  raise exception 'candidate missing current main was accepted';
 exception when sqlstate 'PT409' then null; end;
 receipt:=public.factory_reconcile_policy_blocked_journey_v2(c,r,42,prev,nxt,ev);
 if receipt->>'journey_state' is distinct from 'executing' or receipt->>'candidate_commit' is distinct from nxt
  or receipt->'release_authorized' is distinct from 'false'::jsonb then raise exception 'invalid recovery receipt'; end if;
 if not exists(select 1 from public.factory_journeys where id=j and state='executing' and candidate_commit is null and binding=bind)
  or not exists(select 1 from public.factory_runs where id=r and status='ci_pending' and candidate_commit=nxt)
  or not exists(select 1 from public.factory_change_sets where id=c and candidate_commit=nxt)
  or not exists(select 1 from public.factory_release_reports where run_id=r and status='blocked' and candidate_commit=prev)
  or not exists(select 1 from public.factory_evaluations where run_id=r and result->>'candidate_commit'=prev)
  or not exists(select 1 from public.factory_audit_events where run_id=r and event_type='journey.preview_candidate.superseded')
  then raise exception 'atomic requeue or historical evidence failed'; end if;
 begin
  perform public.factory_reconcile_policy_blocked_journey_v2(c,r,42,prev,nxt,ev);
  raise exception 'recovery replay was accepted';
 exception when sqlstate 'PT409' then null; end;
 -- The new deployment deliberately uses the exact same mutable branch URL.
 -- A fresh GitHub CI, quality, deployment and promotion alone must NOT
 -- allow old browser evidence to re-verify the journey.
 insert into public.factory_evaluations(run_id,eval_type,status,baseline_ref,result) values
 (r,'github_ci','success',nxt,'{}'),(r,'quality_gate','success',nxt,'{"passed":true}');
 insert into public.factory_deployments(run_id,environment,status,metadata)
 values(r,'preview','success',jsonb_build_object('candidate_commit',nxt,'preview_url',url));
 insert into public.factory_audit_events(project_id,task_id,run_id,actor_type,actor_ref,event_type,payload)
 values(p,t,r,'system','test','preview.promotion_completed',jsonb_build_object('candidate_commit',nxt,'branch','preview/journey-fixture-'||c::text,'pr_number',42));
 receipt:=public.factory_reconcile_journey_v2(r);
 if receipt->>'state' is distinct from 'executing' then raise exception 'old browser proof reused'; end if;
 insert into public.factory_evaluations(run_id,eval_type,status,baseline_ref,result)
 values(r,'browser_e2e','success',url,jsonb_build_object('candidate_commit',nxt));
 receipt:=public.factory_reconcile_journey_v2(r);
 if receipt->>'state' is distinct from 'preview_verified' or receipt->>'candidate_commit' is distinct from nxt
  then raise exception 'fresh exact-SHA browser proof did not advance preview'; end if;
 if receipt->>'production_release_sha' is not null then raise exception 'unexpected release'; end if;
end $fixture$;
select 'V2_BLOCKED_JOURNEY_CANDIDATE_PG17=PASS' as result;

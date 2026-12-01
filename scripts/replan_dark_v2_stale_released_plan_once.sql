-- Incident #1666: one-time, owner-approved operational data reconciliation.
-- NOT a schema migration. No deletes, no new journey, no paid execution.
-- After exact-SHA human merge/CI/worker rollout, verify Studio main and work
-- branch still equal the bound source and integration branch absent.
-- Inside this transaction supply SET LOCAL factory.recovery_authorized_at
-- and SET LOCAL factory.recovery_worker_sha from actual owner/rollout evidence.
BEGIN;
-- Required SET LOCAL parameters are supplied by the authorized operator here.
DO $recover$
DECLARE
 p public.factory_projects%ROWTYPE;
 c public.factory_project_execution_controls%ROWTYPE;
 j public.factory_journeys%ROWTYPE;
 prev public.factory_journeys%ROWTYPE;
 source public.factory_runs%ROWTYPE;
 oldplan public.factory_runs%ROWTYPE;
 failed public.factory_runs%ROWTYPE;
 root public.factory_tasks%ROWTYPE;
 s public.factory_change_sets%ROWTYPE;
 team public.factory_execution_team_plans%ROWTYPE;
 cp public.factory_work_unit_context_packets%ROWTYPE;
 proof jsonb;
 recipes jsonb;
 old_recipes jsonb;
 new_run uuid;
 auth text := current_setting('factory.recovery_authorized_at',true);
 worker_sha text := current_setting('factory.recovery_worker_sha',true);
 bound constant text := '7f028581fd4f8608a243ef779d1e4ea35e3f61ea';
 incident constant text := 'dark-v2-stale-released-plan-1666';
 old_tasks constant uuid[] := ARRAY[
   'fa3c0ef7-e38f-4bf4-8ab1-379c14e0d0cc'::uuid,
   '5e3e2ae1-928e-47a0-8e0c-268da6fd4310'::uuid,
   '5175998b-6dd5-4efd-86d5-f02ae8cfa1fb'::uuid,
   '428aee35-bd8c-4411-9597-01612724c5cc'::uuid];
BEGIN
 IF auth IS NULL OR auth !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$'
    OR worker_sha IS NULL OR worker_sha !~ '^[0-9a-f]{40}$' THEN
   RAISE EXCEPTION 'Explicit owner authorization and verified worker SHA required';
 END IF;
 SELECT * INTO STRICT p FROM public.factory_projects
   WHERE id='19f0f200-3777-46c6-969a-acf0d3426ff1'
    AND project_key='dark-channel-studio' AND repository='leandrosilveiradepaula/dark-channel-studio'
    AND project_kind='greenfield' AND is_active FOR UPDATE;
 SELECT * INTO STRICT c FROM public.factory_project_execution_controls WHERE project_id=p.id FOR SHARE;
 SELECT * INTO STRICT j FROM public.factory_journeys
   WHERE id='793436a9-a2ad-4040-b2f1-b3a89963cc9c' AND project_id=p.id FOR UPDATE;
 IF EXISTS(SELECT 1 FROM public.factory_audit_events a WHERE a.project_id=p.id
     AND a.event_type='journey.planning.stale_released_plan_requeued'
     AND a.payload->>'incident'=incident) THEN
   RAISE NOTICE 'Already reconciled; no change'; RETURN;
 END IF;
 SELECT * INTO STRICT prev FROM public.factory_journeys
   WHERE id='c43e7781-7cb9-49fd-8459-cc358880df0a' AND project_id=p.id FOR SHARE;
 SELECT * INTO STRICT s FROM public.factory_change_sets
   WHERE id='6ca74b95-72df-4f29-9334-dc7c32a4fbc8' AND project_id=p.id FOR UPDATE;
 SELECT * INTO STRICT team FROM public.factory_execution_team_plans
   WHERE id='46b9d6d8-0da9-4e4f-a96a-40c082b0f8a1' AND project_id=p.id FOR UPDATE;
 SELECT * INTO STRICT root FROM public.factory_tasks
   WHERE id='6271774f-fdee-46ff-95d4-acad014f8ff3' AND project_id=p.id FOR UPDATE;
 SELECT * INTO STRICT source FROM public.factory_runs
   WHERE id='56c04bea-2d28-4b69-8698-47874809c975' AND task_id=root.id AND journey_id=j.id FOR SHARE;
 SELECT * INTO STRICT oldplan FROM public.factory_runs
   WHERE id='13fc575b-af98-4eb3-a5b8-01dce69ec8af' AND journey_id=prev.id FOR SHARE;
 SELECT * INTO STRICT failed FROM public.factory_runs
   WHERE id='c28edfca-d55a-4e27-a3f5-711b516822c5' AND journey_id=j.id FOR UPDATE;
 SELECT * INTO STRICT cp FROM public.factory_work_unit_context_packets
   WHERE run_id=failed.id AND change_set_id=s.id AND project_id=p.id AND version=1 FOR SHARE;
 PERFORM 1 FROM public.factory_tasks WHERE id=ANY(old_tasks) FOR UPDATE;
 PERFORM 1 FROM public.factory_change_set_work_units WHERE change_set_id=s.id FOR UPDATE;
 IF c.state IS DISTINCT FROM 'running' OR c.generation IS DISTINCT FROM 1 OR c.version IS DISTINCT FROM 1
    OR j.state IS DISTINCT FROM 'executing' OR j.execution_generation IS DISTINCT FROM c.generation
    OR j.request_id IS DISTINCT FROM '450fd3a6-454b-4ad2-adba-eb461bb48451'::uuid
    OR j.request_digest IS DISTINCT FROM 'a44e51eec62b6861f6295cf96ee09b6ca9ff270cb6a82d97cd4343c209da427e'
    OR j.source_commit IS DISTINCT FROM bound
    OR j.binding->>'project_id' IS DISTINCT FROM p.id::text
    OR j.binding->>'journey_id' IS DISTINCT FROM j.id::text
    OR j.binding->>'source_commit' IS DISTINCT FROM bound
    OR j.binding->>'integration_branch' IS DISTINCT FROM 'factory/journey-793436a9-a2ad-4040-b2f1-b3a89963cc9c'
    OR j.work_unit_output_commit IS NOT NULL OR j.candidate_commit IS NOT NULL
    OR j.preview_merge_sha IS NOT NULL OR j.production_release_sha IS NOT NULL
    OR prev.state IS DISTINCT FROM 'released_observed'
    OR prev.production_release_sha IS DISTINCT FROM bound
    OR prev.source_commit IS DISTINCT FROM '55e8e8d8422ee044eb1112ab678cb0223e987742'
    OR oldplan.status IS DISTINCT FROM 'completed'
    OR oldplan.source_commit IS DISTINCT FROM prev.source_commit
    OR oldplan.metadata#>>'{stage_evidence,planning,status}' IS DISTINCT FROM 'completed'
    OR p.manifest#>>'{last_release,source}' IS DISTINCT FROM 'observed_human_merge'
    OR p.manifest#>>'{last_release,merge_sha}' IS DISTINCT FROM bound
    OR p.manifest#>>'{product_readiness_followup,report_verified}' IS DISTINCT FROM 'true'
    OR p.manifest#>>'{product_readiness_followup,merge_sha}' IS DISTINCT FROM bound
    OR source.status IS DISTINCT FROM 'completed' OR source.execution_route IS DISTINCT FROM 'direct'
    OR source.source_commit IS DISTINCT FROM bound OR source.lease_owner IS NOT NULL OR source.lease_expires_at IS NOT NULL
    OR source.metadata->'stages' IS DISTINCT FROM '["discovery","specification","planning"]'::jsonb
    OR source.metadata->'journey_binding_v2' IS DISTINCT FROM j.binding
    OR source.metadata->'journey_request' IS DISTINCT FROM j.request_snapshot
    OR source.metadata->>'execution_generation' IS DISTINCT FROM '1'
    OR source.metadata#>>'{stage_evidence,discovery,status}' IS DISTINCT FROM 'completed'
    OR source.metadata#>>'{stage_evidence,specification,status}' IS DISTINCT FROM 'completed'
    OR source.metadata#>>'{stage_evidence,planning,status}' IS DISTINCT FROM 'completed'
    OR nullif(source.metadata#>>'{stage_evidence,discovery,output,_evidence,provider_ref}','') IS NULL
    OR nullif(source.metadata#>>'{stage_evidence,specification,output,_evidence,provider_ref}','') IS NULL
    OR source.metadata#>'{stage_evidence,planning,output}' IS DISTINCT FROM p.manifest->'engineering_plan'
    OR root.journey_id IS DISTINCT FROM j.id OR root.status IS DISTINCT FROM 'completed'
    OR s.journey_id IS DISTINCT FROM j.id OR s.status IS DISTINCT FROM 'blocked'
    OR s.root_task_id IS DISTINCT FROM root.id OR s.team_plan_id IS DISTINCT FROM team.id
    OR s.source_commit IS DISTINCT FROM bound OR s.candidate_commit IS DISTINCT FROM bound
    OR s.current_wave IS DISTINCT FROM 1 OR s.release_run_id IS NOT NULL
    OR s.lease_owner IS NOT NULL OR s.lease_expires_at IS NOT NULL
    OR s.metadata#>>'{blocker,run_id}' IS DISTINCT FROM failed.id::text
    OR s.metadata#>>'{blocker,work_unit_id}' IS DISTINCT FROM '069b3347-e72d-45bb-8bf3-30689431b8cc'
    OR s.metadata#>>'{blocker,type}' IS DISTINCT FROM 'implementation_producer_error'
    OR team.status IS DISTINCT FROM 'ready' OR team.source_run_id IS DISTINCT FROM source.id
    OR failed.task_id IS DISTINCT FROM old_tasks[1]
    OR failed.status IS DISTINCT FROM 'blocked' OR failed.attempt_count IS DISTINCT FROM 2
    OR failed.source_commit IS DISTINCT FROM bound OR failed.candidate_commit IS NOT NULL
    OR failed.lease_owner IS NOT NULL OR failed.lease_expires_at IS NOT NULL OR failed.branch_name IS NOT NULL
    OR failed.last_error IS DISTINCT FROM 'PermissionError: partition response exceeds exact target contract'
    OR s.metadata#>>'{blocker,reason}' IS DISTINCT FROM failed.last_error
    OR failed.metadata->>'existing_migration_scope_recovery' IS DISTINCT FROM 'dark-v2-existing-migration-scope-1664'
    OR failed.metadata->>'execution_generation' IS DISTINCT FROM '1'
    OR cp.packet_hash IS DISTINCT FROM '74e0dc6ba4faa4e2e4ad12ce35f4205293d255d999140e0cc8d13c25e409fc14'
    OR cp.packet->>'sha256' IS DISTINCT FROM cp.packet_hash
 THEN RAISE EXCEPTION 'Exact stale-plan lineage changed'; END IF;
 -- Compare the actual prior and new plan recipes, not model-provided claims.
 SELECT jsonb_agg(jsonb_build_object('task_key',x->'task_key','title',x->'title',
   'description',x->'description','scope_keys',x->'scope_keys','acceptance_criteria',x->'acceptance_criteria')
   ORDER BY x->>'task_key') INTO recipes
 FROM jsonb_array_elements(source.metadata#>'{stage_evidence,planning,output,tasks}') x;
 SELECT jsonb_agg(jsonb_build_object('task_key',x->'task_key','title',x->'title',
   'description',x->'description','scope_keys',x->'scope_keys','acceptance_criteria',x->'acceptance_criteria')
   ORDER BY x->>'task_key') INTO old_recipes
 FROM jsonb_array_elements(oldplan.metadata#>'{stage_evidence,planning,output,tasks}') x;
 IF recipes IS NULL OR jsonb_array_length(recipes)<>4 OR recipes IS DISTINCT FROM old_recipes
 THEN RAISE EXCEPTION 'Exact historical plan replay not proved'; END IF;
 IF (SELECT count(*) FROM public.factory_runs WHERE journey_id=j.id)<>2
    OR (SELECT count(*) FROM public.factory_tasks WHERE parent_task_id=root.id)<>4
    OR (SELECT count(*) FROM public.factory_tasks WHERE id=ANY(old_tasks) AND journey_id=j.id
        AND project_id=p.id AND parent_task_id=root.id
        AND status=CASE WHEN id=old_tasks[1] THEN 'blocked' ELSE 'queued' END)<>4
    OR (SELECT count(*) FROM public.factory_change_set_work_units WHERE change_set_id=s.id)<>4
    OR (SELECT count(*) FROM public.factory_change_set_work_units
        WHERE change_set_id=s.id AND task_id=ANY(old_tasks) AND output_commit IS NULL
        AND changed_files='[]'::jsonb
        AND ((task_id=old_tasks[1] AND status='blocked' AND run_id=failed.id AND base_commit=bound
              AND branch_name='factory/cs-6ca74b95/studio-lifecycle-contract')
             OR (task_id<>old_tasks[1] AND status='pending' AND run_id IS NULL)))<>4
    OR EXISTS(SELECT 1 FROM public.factory_runs x JOIN public.factory_tasks t ON t.id=x.task_id
        WHERE t.project_id=p.id AND (x.status IN ('created','queued','running','implementing')
          OR x.lease_owner IS NOT NULL OR x.lease_expires_at IS NOT NULL))
    OR EXISTS(SELECT 1 FROM public.factory_run_agent_assignments a WHERE a.run_id=failed.id AND a.released_at IS NULL)
    OR EXISTS(SELECT 1 FROM public.factory_human_gates g WHERE g.run_id IN (source.id,failed.id))
    OR EXISTS(SELECT 1 FROM public.factory_deployments d WHERE d.run_id IN (source.id,failed.id))
    OR EXISTS(SELECT 1 FROM public.factory_release_reports rr WHERE rr.run_id IN (source.id,failed.id))
    OR (SELECT count(*) FROM public.factory_tool_usage u WHERE u.run_id IN (source.id,failed.id))<>5
    OR (SELECT count(*) FROM public.factory_tool_usage u WHERE u.run_id=failed.id AND u.id IN (424,425))<>2
    OR EXISTS(SELECT 1 FROM public.factory_tool_usage u WHERE u.run_id IN (source.id,failed.id)
         AND (u.estimated_cost IS DISTINCT FROM 0 OR u.metadata->>'provider' IS DISTINCT FROM 'infodive_ibm_cloud'))
    OR NOT EXISTS(SELECT 1 FROM public.factory_audit_events a WHERE a.run_id=failed.id
         AND a.event_type='change_set.v2_existing_migration_scope_requeued'
         AND a.payload->>'incident'='dark-v2-existing-migration-scope-1664')
    OR NOT EXISTS(SELECT 1 FROM public.factory_audit_events a WHERE a.run_id=failed.id
         AND a.event_type='change_set.work_unit.blocked' AND a.payload->>'reason'=failed.last_error)
    OR NOT EXISTS(SELECT 1 FROM public.factory_projects other JOIN public.factory_project_execution_controls oc ON oc.project_id=other.id
         WHERE other.project_key='crm-infodive' AND oc.state='paused')
 THEN RAISE EXCEPTION 'Active work, unexpected artifacts, usage or history'; END IF;
 proof:=jsonb_build_object(
   'schema','journey_v2_stale_released_plan_recovery_v1','prior_kind','greenfield',
   'project_id',p.id,'journey_id',j.id,'request_id',j.request_id,'generation',c.generation,'source_commit',bound,
   'source_run_id',source.id,'stale_change_set_id',s.id,'stale_team_plan_id',team.id,'stale_work_run_id',failed.id,
   'released_journey_id',prev.id,'released_plan_run_id',oldplan.id,
   'discovery',source.metadata#>'{stage_evidence,discovery,output}',
   'specification',source.metadata#>'{stage_evidence,specification,output}');
 -- Preserve all rows, original errors, model ledger, work units, and source artifacts.
 UPDATE public.factory_change_sets SET status='superseded',updated_at=now(),
   metadata=metadata||jsonb_build_object('superseded_reason',incident) WHERE id=s.id AND status='blocked';
 UPDATE public.factory_execution_team_plans SET status='superseded' WHERE id=team.id AND status='ready';
 UPDATE public.factory_runs SET status='superseded',
   metadata=metadata||jsonb_build_object('superseded_reason',incident) WHERE id=failed.id AND status='blocked';
 UPDATE public.factory_tasks SET status='cancelled',updated_at=now() WHERE id=ANY(old_tasks);
 UPDATE public.factory_tasks SET status='queued',updated_at=now() WHERE id=root.id AND status='completed';
 INSERT INTO public.factory_runs(task_id,journey_id,status,execution_route,source_commit,branch_name,metadata)
 VALUES(root.id,j.id,'queued','direct',bound,j.binding->>'integration_branch',
   jsonb_build_object('stages',jsonb_build_array('planning'),'execution_generation',c.generation,
    'journey_binding_v2',j.binding,'journey_request',j.request_snapshot,
    'continuation_request_id',j.request_id,'resume_checkpoint',proof)) RETURNING id INTO new_run;
 INSERT INTO public.factory_audit_events(project_id,task_id,run_id,actor_type,actor_ref,event_type,payload)
 VALUES(p.id,root.id,new_run,'system','administrative-recovery','journey.planning.stale_released_plan_requeued',
   (proof-'discovery'-'specification')||jsonb_build_object('incident',incident,'authorization_channel','owner_chat',
    'authorization_at',auth,'worker_sha',worker_sha,'superseded_task_ids',to_jsonb(old_tasks),
    'discovery_replayed',false,'specification_replayed',false,'model_calls_in_recovery',0,'release_authorized',false,
    'previous_packet_hash',cp.packet_hash,'previous_error',failed.last_error));
END;
$recover$;
COMMIT;

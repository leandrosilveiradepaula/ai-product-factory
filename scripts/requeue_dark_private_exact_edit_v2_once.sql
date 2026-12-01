-- One-time targeted recovery for the real failed compact-edit incident.
-- No schema changes. Do not run until human merge, exact main CI, verified
-- native worker rollout, explicit bounded recovery approval, Studio main and
-- unit branch still at 7f028581, integration ref absent.
BEGIN;
-- SET LOCAL factory.recovery_authorized_at and factory.recovery_worker_sha here.
DO $recover$
DECLARE
 p public.factory_projects%ROWTYPE;
 c public.factory_project_execution_controls%ROWTYPE;
 j public.factory_journeys%ROWTYPE;
 cs public.factory_change_sets%ROWTYPE;
 u public.factory_change_set_work_units%ROWTYPE;
 r public.factory_runs%ROWTYPE;
 t public.factory_tasks%ROWTYPE;
 team public.factory_execution_team_plans%ROWTYPE;
 plan public.factory_runs%ROWTYPE;
 cp public.factory_work_unit_context_packets%ROWTYPE;
 bound constant text := '7f028581fd4f8608a243ef779d1e4ea35e3f61ea';
 reason constant text := 'ValueError: invalid implementation file change';
 incident constant text := 'dark-private-exact-edit-v2-1668';
 auth text := current_setting('factory.recovery_authorized_at',true);
 worker_sha text := current_setting('factory.recovery_worker_sha',true);
BEGIN
 IF auth IS NULL OR auth !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$'
    OR worker_sha IS NULL OR worker_sha !~ '^[0-9a-f]{40}$'
    OR worker_sha='3436820644a3a4ebed2c590e5f99493fd87f06ea'
 THEN RAISE EXCEPTION 'Verified upgraded worker and owner authorization required'; END IF;
 SELECT * INTO STRICT p FROM public.factory_projects
 WHERE id='19f0f200-3777-46c6-969a-acf0d3426ff1' AND project_key='dark-channel-studio'
 AND repository='leandrosilveiradepaula/dark-channel-studio' AND project_kind='greenfield' AND is_active FOR UPDATE;
 SELECT * INTO STRICT c FROM public.factory_project_execution_controls WHERE project_id=p.id FOR SHARE;
 SELECT * INTO STRICT j FROM public.factory_journeys WHERE id='793436a9-a2ad-4040-b2f1-b3a89963cc9c' AND project_id=p.id FOR UPDATE;
 IF EXISTS(SELECT 1 FROM public.factory_audit_events WHERE run_id='b1f27812-e3e7-474d-a518-1b65de54c14a'
 AND event_type='change_set.private_exact_edit_v2_requeued' AND payload->>'incident'=incident) THEN
 RAISE NOTICE 'Already reconciled; no change'; RETURN; END IF;
 SELECT * INTO STRICT cs FROM public.factory_change_sets WHERE id='52181680-6bd7-4ab4-aae0-cea514967ab8' AND project_id=p.id AND journey_id=j.id FOR UPDATE;
 SELECT * INTO STRICT u FROM public.factory_change_set_work_units WHERE id='fbb33784-c6f7-46dc-9aa6-199b24a0e37c' AND change_set_id=cs.id FOR UPDATE;
 SELECT * INTO STRICT r FROM public.factory_runs WHERE id='b1f27812-e3e7-474d-a518-1b65de54c14a' AND task_id=u.task_id AND journey_id=j.id FOR UPDATE;
 SELECT * INTO STRICT t FROM public.factory_tasks WHERE id='138836be-a809-47e8-b66f-243334190e0d' AND id=u.task_id AND project_id=p.id AND journey_id=j.id FOR UPDATE;
 SELECT * INTO STRICT team FROM public.factory_execution_team_plans WHERE id='41b35b74-d439-4982-8c1b-fbb00044ed68' AND project_id=p.id AND source_run_id='9e861bb1-5f74-48b8-8b5d-b7e699e37e5a' FOR SHARE;
 SELECT * INTO STRICT plan FROM public.factory_runs WHERE id=team.source_run_id AND journey_id=j.id AND task_id=t.parent_task_id FOR SHARE;
 SELECT * INTO STRICT cp FROM public.factory_work_unit_context_packets WHERE id='23454e52-770c-45dc-8121-95af0771e0ad' AND run_id=r.id AND change_set_id=cs.id AND project_id=p.id AND version=1 FOR SHARE;
 IF c.state IS DISTINCT FROM 'running' OR c.generation IS DISTINCT FROM 1 OR c.version IS DISTINCT FROM 1
 OR j.state IS DISTINCT FROM 'executing' OR j.execution_generation IS DISTINCT FROM c.generation
 OR j.request_id IS DISTINCT FROM '450fd3a6-454b-4ad2-adba-eb461bb48451'::uuid
 OR j.request_digest IS DISTINCT FROM 'a44e51eec62b6861f6295cf96ee09b6ca9ff270cb6a82d97cd4343c209da427e'
 OR j.source_commit IS DISTINCT FROM bound OR j.candidate_commit IS NOT NULL OR j.work_unit_output_commit IS NOT NULL
 OR j.preview_merge_sha IS NOT NULL OR j.production_release_sha IS NOT NULL
 OR cs.status IS DISTINCT FROM 'blocked' OR cs.source_commit IS DISTINCT FROM bound
 OR cs.candidate_commit IS DISTINCT FROM bound OR cs.current_wave IS DISTINCT FROM 1 OR cs.team_plan_id IS DISTINCT FROM team.id
 OR cs.integration_branch IS DISTINCT FROM 'factory/journey-793436a9-a2ad-4040-b2f1-b3a89963cc9c'
 OR cs.release_run_id IS NOT NULL OR cs.lease_owner IS NOT NULL OR cs.lease_expires_at IS NOT NULL
 OR cs.metadata#>>'{blocker,type}' IS DISTINCT FROM 'implementation_producer_error'
 OR cs.metadata#>>'{blocker,reason}' IS DISTINCT FROM reason
 OR cs.metadata#>>'{blocker,run_id}' IS DISTINCT FROM r.id::text OR cs.metadata#>>'{blocker,work_unit_id}' IS DISTINCT FROM u.id::text
 OR u.status IS DISTINCT FROM 'blocked' OR u.wave IS DISTINCT FROM 1 OR u.plan_task_key IS DISTINCT FROM 'studio-timed-draft-actions'
 OR u.run_id IS DISTINCT FROM r.id OR u.base_commit IS DISTINCT FROM bound OR u.output_commit IS NOT NULL OR u.changed_files IS DISTINCT FROM '[]'::jsonb
 OR u.branch_name IS DISTINCT FROM 'factory/cs-52181680/studio-timed-draft-actions'
 OR r.status IS DISTINCT FROM 'blocked' OR r.execution_route IS DISTINCT FROM 'direct' OR r.attempt_count IS DISTINCT FROM 1
 OR r.source_commit IS DISTINCT FROM bound OR r.candidate_commit IS NOT NULL OR r.branch_name IS NOT NULL
 OR r.lease_owner IS NOT NULL OR r.lease_expires_at IS NOT NULL OR r.last_error IS DISTINCT FROM reason
 OR r.finished_at IS DISTINCT FROM '2026-12-01T13:44:26.040723Z'::timestamptz
 OR r.metadata->>'execution_worker_id' IS DISTINCT FROM 'factory-vps-infodive-direct'
 OR r.metadata->>'execution_generation' IS DISTINCT FROM '1' OR r.metadata->'journey_binding_v2' IS DISTINCT FROM j.binding
 OR r.metadata->>'blocker_type' IS DISTINCT FROM 'implementation_producer_error' OR r.metadata->>'blocker_reason' IS DISTINCT FROM reason
 OR t.status IS DISTINCT FROM 'blocked' OR t.agent_role IS DISTINCT FROM 'development'
 OR t.scope_keys IS DISTINCT FROM '["app/editorial.js","app/editorial.test.js"]'::jsonb
 OR team.status IS DISTINCT FROM 'ready' OR plan.status IS DISTINCT FROM 'completed'
 OR plan.metadata#>>'{stage_evidence,planning,status}' IS DISTINCT FROM 'completed'
 OR plan.metadata#>>'{stage_evidence,planning,output,_evidence,kind}' IS DISTINCT FROM 'reviewed_source_plan'
 OR plan.metadata#>>'{stage_evidence,planning,output,_evidence,model_invoked}' IS DISTINCT FROM 'false'
 OR cp.packet_hash IS DISTINCT FROM '0fb71e321342e658cf76667b500b79090546fb99b21e402132839fc03909c3e6'
 OR cp.packet->>'sha256' IS DISTINCT FROM cp.packet_hash
 THEN RAISE EXCEPTION 'Exact compact-edit incident lineage changed' USING ERRCODE='PT409'; END IF;
 IF (SELECT count(*) FROM public.factory_change_set_work_units WHERE change_set_id=cs.id)<>6
 OR EXISTS(SELECT 1 FROM public.factory_change_set_work_units x WHERE x.change_set_id=cs.id AND x.id<>u.id
 AND (x.status IS DISTINCT FROM 'pending' OR x.wave<=1 OR x.run_id IS NOT NULL OR x.base_commit IS NOT NULL OR x.output_commit IS NOT NULL))
 OR EXISTS(SELECT 1 FROM public.factory_run_agent_assignments x WHERE x.run_id=r.id AND x.released_at IS NULL)
 OR (SELECT count(*) FROM public.factory_work_unit_context_packets WHERE run_id=r.id)<>1
 OR (SELECT count(*) FROM public.factory_tool_usage WHERE run_id=r.id)<>2
 OR (SELECT count(*) FROM public.factory_tool_usage x WHERE x.run_id=r.id AND x.id IN(428,429)
 AND x.operation='private_sql_completed' AND x.estimated_cost=0 AND x.metadata->>'provider'='infodive_ibm_cloud'
 AND x.metadata->>'output_limit_reached'='false' AND x.metadata->>'output_truncated'='false'
 AND ((x.id=428 AND x.metadata->>'input_tokens'='19508' AND x.metadata->>'output_tokens'='58')
 OR (x.id=429 AND x.metadata->>'input_tokens'='17937' AND x.metadata->>'output_tokens'='47')))<>2
 OR EXISTS(SELECT 1 FROM public.factory_human_gates WHERE run_id=r.id)
 OR EXISTS(SELECT 1 FROM public.factory_deployments WHERE run_id=r.id)
 OR EXISTS(SELECT 1 FROM public.factory_runs x JOIN public.factory_tasks xt ON xt.id=x.task_id
 WHERE xt.project_id=p.id AND x.id<>r.id AND (x.status IN ('created','queued','queued_execution','running','implementing') OR x.lease_owner IS NOT NULL OR x.lease_expires_at IS NOT NULL))
 OR NOT EXISTS(SELECT 1 FROM public.factory_audit_events a WHERE a.run_id=plan.id
 AND a.event_type='journey.planning.assisted_source_review_recorded' AND a.payload->>'change_set_id'=cs.id::text AND a.payload->>'model_invoked'='false')
 OR (SELECT count(*) FROM public.factory_audit_events a WHERE a.run_id=r.id AND a.event_type='change_set.work_unit.blocked' AND a.payload->>'reason'=reason)<>1
 OR NOT EXISTS(SELECT 1 FROM public.factory_projects x JOIN public.factory_project_execution_controls y ON y.project_id=x.id WHERE x.project_key='crm-infodive' AND y.state='paused')
 THEN RAISE EXCEPTION 'Unexpected side effect, usage, or concurrent work' USING ERRCODE='PT409'; END IF;
 -- Keep task identity, existing plan, attempt count, original packet and usage.
 UPDATE public.factory_runs SET status='queued',last_error=NULL,finished_at=NULL,
 metadata=(metadata-'blocker_type'-'blocker_reason'-'implementation_blocked')||jsonb_build_object('private_exact_edit_v2_recovery',incident)
 WHERE id=r.id AND status='blocked' AND lease_owner IS NULL;
 IF NOT FOUND THEN RAISE EXCEPTION 'run CAS lost'; END IF;
 UPDATE public.factory_tasks SET status='queued_execution',updated_at=now() WHERE id=t.id AND status='blocked';
 IF NOT FOUND THEN RAISE EXCEPTION 'task CAS lost'; END IF;
 UPDATE public.factory_change_set_work_units SET status='queued',updated_at=now() WHERE id=u.id AND status='blocked' AND output_commit IS NULL;
 IF NOT FOUND THEN RAISE EXCEPTION 'work unit CAS lost'; END IF;
 UPDATE public.factory_change_sets SET status='building',updated_at=now(),
 metadata=(metadata-'blocker')||jsonb_build_object('private_exact_edit_v2_recovery',incident)
 WHERE id=cs.id AND status='blocked';
 IF NOT FOUND THEN RAISE EXCEPTION 'change set CAS lost'; END IF;
 INSERT INTO public.factory_audit_events(project_id,task_id,run_id,actor_type,actor_ref,event_type,payload)
 VALUES(p.id,t.id,r.id,'system','administrative-recovery','change_set.private_exact_edit_v2_requeued',
 jsonb_build_object('incident',incident,'journey_id',j.id,'change_set_id',cs.id,'work_unit_id',u.id,
 'source_sha',bound,'generation',c.generation,'prior_blocker',cs.metadata->'blocker',
 'prior_usage_ids',jsonb_build_array(428,429),'prior_cost_usd',0,'prior_packet_hash',cp.packet_hash,
 'authorization_at',auth,'worker_sha',worker_sha,'authorization_channel','owner_chat',
 'model_calls_in_recovery',0,'release_authorized',false,'planning_replayed',false));
END;
$recover$;
COMMIT;

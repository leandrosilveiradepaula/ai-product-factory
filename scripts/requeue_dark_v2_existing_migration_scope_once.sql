-- Incident #1664: one-time data recovery, NOT a schema migration.
-- Run only after human merge, green main CI, verified worker checkout and
-- explicit operator approval. Verify Studio main and both integration/work
-- refs (where they exist) are still the bound source and no candidate exists.
-- This does not modify scope, plan, request, epoch, usage, or prior audits.
BEGIN;
DO $recover$
DECLARE
  p public.factory_projects%ROWTYPE;
  c public.factory_project_execution_controls%ROWTYPE;
  j public.factory_journeys%ROWTYPE;
  s public.factory_change_sets%ROWTYPE;
  u public.factory_change_set_work_units%ROWTYPE;
  r public.factory_runs%ROWTYPE;
  t public.factory_tasks%ROWTYPE;
  root public.factory_tasks%ROWTYPE;
  planned public.factory_runs%ROWTYPE;
  cp public.factory_work_unit_context_packets%ROWTYPE;
  team public.factory_execution_team_plans%ROWTYPE;
  expected_sha constant text := '7f028581fd4f8608a243ef779d1e4ea35e3f61ea';
  incident constant text := 'dark-v2-existing-migration-scope-1664';
  reason constant text := 'PermissionError: partitioned V2 work requires exact file scopes; replan broad scopes';
  expected_scopes constant jsonb := '["supabase/migrations/20261126160500_studio_editorial_lifecycle.sql","supabase/tests/tenant_persistence_rls.sql",".github/workflows/validate.yml","scripts/verify_migration_forward_recovery.sh","docs/PERSISTENCE_RLS_OPERATIONS.md"]';
BEGIN
  SELECT * INTO STRICT p FROM public.factory_projects
    WHERE id='19f0f200-3777-46c6-969a-acf0d3426ff1' AND project_key='dark-channel-studio'
      AND repository='leandrosilveiradepaula/dark-channel-studio'
      AND project_kind='greenfield' AND is_active FOR UPDATE;
  SELECT * INTO STRICT c FROM public.factory_project_execution_controls WHERE project_id=p.id FOR SHARE;
  SELECT * INTO STRICT j FROM public.factory_journeys
    WHERE id='793436a9-a2ad-4040-b2f1-b3a89963cc9c' AND project_id=p.id FOR UPDATE;
  SELECT * INTO STRICT s FROM public.factory_change_sets
    WHERE id='6ca74b95-72df-4f29-9334-dc7c32a4fbc8' AND project_id=p.id FOR UPDATE;
  SELECT * INTO STRICT u FROM public.factory_change_set_work_units
    WHERE id='069b3347-e72d-45bb-8bf3-30689431b8cc' AND change_set_id=s.id FOR UPDATE;
  SELECT * INTO STRICT r FROM public.factory_runs
    WHERE id='c28edfca-d55a-4e27-a3f5-711b516822c5' AND journey_id=j.id FOR UPDATE;
  SELECT * INTO STRICT t FROM public.factory_tasks WHERE id=u.task_id AND project_id=p.id FOR UPDATE;
  SELECT * INTO STRICT root FROM public.factory_tasks WHERE id=s.root_task_id AND project_id=p.id FOR SHARE;
  SELECT * INTO STRICT planned FROM public.factory_runs
    WHERE id='56c04bea-2d28-4b69-8698-47874809c975' AND task_id=root.id AND journey_id=j.id FOR SHARE;
  SELECT * INTO STRICT team FROM public.factory_execution_team_plans
    WHERE id=s.team_plan_id AND project_id=p.id AND source_run_id=planned.id FOR SHARE;
  IF EXISTS(SELECT 1 FROM public.factory_audit_events a WHERE a.run_id=r.id
    AND a.event_type='change_set.v2_existing_migration_scope_requeued'
    AND a.payload->>'incident'=incident) THEN
    RAISE NOTICE 'Already recovered; no change'; RETURN;
  END IF;
  SELECT * INTO STRICT cp FROM public.factory_work_unit_context_packets
    WHERE run_id=r.id AND project_id=p.id AND change_set_id=s.id AND work_unit_id=u.id AND version=1 FOR SHARE;

  IF c.state IS DISTINCT FROM 'running' OR c.generation IS DISTINCT FROM 1 OR c.version IS DISTINCT FROM 1
     OR j.state IS DISTINCT FROM 'executing' OR j.execution_generation IS DISTINCT FROM c.generation
     OR j.request_id IS DISTINCT FROM '450fd3a6-454b-4ad2-adba-eb461bb48451'::uuid
     OR j.request_source IS DISTINCT FROM 'factory-console'
     OR j.request_digest IS DISTINCT FROM 'a44e51eec62b6861f6295cf96ee09b6ca9ff270cb6a82d97cd4343c209da427e'
     OR j.source_commit IS DISTINCT FROM expected_sha
     OR j.binding->>'journey_id' IS DISTINCT FROM j.id::text
     OR j.binding->>'project_id' IS DISTINCT FROM p.id::text
     OR j.binding->>'source_commit' IS DISTINCT FROM expected_sha
     OR j.work_unit_output_commit IS NOT NULL OR j.candidate_commit IS NOT NULL
     OR j.preview_merge_sha IS NOT NULL OR j.production_release_sha IS NOT NULL
     OR s.journey_id IS DISTINCT FROM j.id OR s.status IS DISTINCT FROM 'blocked'
     OR s.source_commit IS DISTINCT FROM expected_sha OR s.candidate_commit IS DISTINCT FROM expected_sha
     OR s.current_wave IS DISTINCT FROM 1 OR s.release_run_id IS NOT NULL
     OR s.integration_branch IS DISTINCT FROM 'factory/journey-793436a9-a2ad-4040-b2f1-b3a89963cc9c'
     OR s.lease_owner IS NOT NULL OR s.lease_expires_at IS NOT NULL
     OR s.metadata#>>'{blocker,type}' IS DISTINCT FROM 'implementation_producer_error'
     OR s.metadata#>>'{blocker,reason}' IS DISTINCT FROM reason
     OR s.metadata#>>'{blocker,run_id}' IS DISTINCT FROM r.id::text
     OR s.metadata#>>'{blocker,work_unit_id}' IS DISTINCT FROM u.id::text
     OR u.status IS DISTINCT FROM 'blocked' OR u.wave IS DISTINCT FROM 1
     OR u.plan_task_key IS DISTINCT FROM 'studio-lifecycle-contract'
     OR u.run_id IS DISTINCT FROM r.id OR u.base_commit IS DISTINCT FROM expected_sha
     OR u.branch_name IS NOT NULL OR u.output_commit IS NOT NULL OR u.changed_files IS DISTINCT FROM '[]'::jsonb
     OR r.task_id IS DISTINCT FROM t.id OR t.journey_id IS DISTINCT FROM j.id
     OR t.parent_task_id IS DISTINCT FROM root.id OR root.journey_id IS DISTINCT FROM j.id
     OR t.status IS DISTINCT FROM 'blocked' OR root.status IS DISTINCT FROM 'completed'
     OR t.scope_keys IS DISTINCT FROM expected_scopes
     OR r.status IS DISTINCT FROM 'blocked' OR r.execution_route IS DISTINCT FROM 'direct'
     OR r.source_commit IS DISTINCT FROM expected_sha OR r.candidate_commit IS NOT NULL
     OR r.branch_name IS DISTINCT FROM 'factory/cs-6ca74b95/studio-lifecycle-contract'
     OR r.attempt_count IS DISTINCT FROM 1 OR r.last_error IS DISTINCT FROM reason
     OR r.lease_owner IS NOT NULL OR r.lease_expires_at IS NOT NULL
     OR r.metadata->>'execution_generation' IS DISTINCT FROM '1'
     OR r.metadata->>'change_set_id' IS DISTINCT FROM s.id::text
     OR r.metadata->>'work_unit_id' IS DISTINCT FROM u.id::text
     OR planned.status IS DISTINCT FROM 'completed'
     OR planned.metadata#>>'{stage_evidence,planning,status}' IS DISTINCT FROM 'completed'
     OR team.status IS DISTINCT FROM 'ready'
     OR cp.packet_hash IS DISTINCT FROM '915f65c90ba1107c4b53a43d546bfc39a13fdb33338c4740bd31e1c39acef2'
     OR cp.packet->>'sha256' IS DISTINCT FROM cp.packet_hash
     OR cp.packet#>'{repository,write_scopes}' IS DISTINCT FROM expected_scopes
  THEN RAISE EXCEPTION 'Exact incident lineage or state changed'; END IF;

  IF (SELECT count(*) FROM public.factory_change_set_work_units x WHERE x.change_set_id=s.id)<>4
     OR (SELECT count(*) FROM public.factory_change_set_work_units x WHERE x.change_set_id=s.id
         AND x.id<>u.id AND x.status='pending' AND x.run_id IS NULL AND x.output_commit IS NULL)<>3
     OR EXISTS(SELECT 1 FROM public.factory_runs x JOIN public.factory_tasks xt ON xt.id=x.task_id
         WHERE xt.project_id=p.id AND (x.status IN ('created','queued','running') OR x.lease_owner IS NOT NULL OR x.lease_expires_at IS NOT NULL))
     OR EXISTS(SELECT 1 FROM public.factory_tool_usage x WHERE x.run_id=r.id)
     OR EXISTS(SELECT 1 FROM public.factory_human_gates x WHERE x.run_id=r.id)
     OR EXISTS(SELECT 1 FROM public.factory_deployments x WHERE x.run_id=r.id)
     OR EXISTS(SELECT 1 FROM public.factory_release_reports x WHERE x.run_id=r.id)
     OR NOT EXISTS(SELECT 1 FROM public.factory_run_agent_assignments x WHERE x.run_id=r.id
         AND x.id='32c1db3d-2c78-4c75-9993-67cc4d5f7711' AND x.status='blocked' AND x.released_at IS NOT NULL)
     OR EXISTS(SELECT 1 FROM public.factory_run_agent_assignments x WHERE x.run_id=r.id AND x.released_at IS NULL)
     OR NOT EXISTS(SELECT 1 FROM public.factory_audit_events a WHERE a.run_id=r.id
         AND a.event_type='change_set.work_unit.blocked' AND a.payload->>'reason'=reason
         AND a.payload->>'work_unit_id'=u.id::text)
     OR NOT EXISTS(SELECT 1 FROM public.factory_projects other JOIN public.factory_project_execution_controls oc ON oc.project_id=other.id
         WHERE other.project_key='crm-infodive' AND oc.state='paused')
  THEN RAISE EXCEPTION 'Conflicting active work, usage, or missing evidence'; END IF;

  UPDATE public.factory_runs SET status='queued',last_error=null,
    metadata=(metadata-'blocker_type'-'blocker_reason'-'implementation_blocked')||
      jsonb_build_object('existing_migration_scope_recovery',incident)
    WHERE id=r.id AND status='blocked';
  UPDATE public.factory_tasks SET status='queued_execution',updated_at=now() WHERE id=t.id AND status='blocked';
  UPDATE public.factory_change_set_work_units SET status='queued',updated_at=now() WHERE id=u.id AND status='blocked';
  UPDATE public.factory_change_sets SET status='building',updated_at=now(),
    metadata=(metadata-'blocker')||jsonb_build_object('existing_migration_scope_recovery',incident)
    WHERE id=s.id AND status='blocked';
  INSERT INTO public.factory_audit_events(project_id,task_id,run_id,actor_type,actor_ref,event_type,payload)
    VALUES(p.id,t.id,r.id,'system','administrative-recovery','change_set.v2_existing_migration_scope_requeued',
    jsonb_build_object('incident',incident,'journey_id',j.id,'request_id',j.request_id,'change_set_id',s.id,
      'work_unit_id',u.id,'generation',c.generation,'source_commit',expected_sha,'previous_blocker',reason,
      'previous_packet_hash',cp.packet_hash,'original_write_scopes',expected_scopes,
      'product_stage_replayed',false,'model_calls_in_recovery',0,'release_authorized',false));
END;
$recover$;
COMMIT;

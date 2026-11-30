-- Extend only the disposable legacy QA fixture. Never use on a hosted database.
\set ON_ERROR_STOP on
alter table public.factory_projects add column manifest jsonb;
alter table public.factory_project_execution_controls add column version bigint default 1;
alter table public.factory_tasks add column journey_id uuid;
alter table public.factory_runs add column journey_id uuid;
alter table public.factory_change_sets add column journey_id uuid, add column source_commit text;
alter table public.factory_release_reports add column updated_at timestamptz default now();
alter table public.factory_audit_events add column id bigserial, add column created_at timestamptz default now();
create table public.factory_journeys (
 id uuid primary key, project_id uuid, request_id uuid, state text,
 execution_generation bigint, binding_version integer, policy_digest text, binding jsonb,
 source_commit text, candidate_commit text, preview_merge_sha text, production_release_sha text,
 updated_at timestamptz default now()
);
create table public.factory_human_gates (run_id uuid, status text);
create table public.factory_evaluations (
 run_id uuid, eval_type text, status text, baseline_ref text, result jsonb,
 created_at timestamptz default now()
);
create table public.factory_deployments (
 run_id uuid, environment text, status text, metadata jsonb, created_at timestamptz default now()
);
grant select,insert,update on public.factory_journeys,public.factory_human_gates,
 public.factory_evaluations,public.factory_deployments to service_role;
grant usage,select on all sequences in schema public to service_role;

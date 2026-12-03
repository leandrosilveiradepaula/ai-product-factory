-- CANDIDATE ONLY: freeze authorized request-bound image inventory in the
-- existing V2 intake transaction. No alteration/backfill of old journeys.
-- Promote to a versioned migration only after isolated PostgreSQL QA and
-- explicit production migration approval. No public grants or new RLS policy.
BEGIN;
create or replace function public.factory_freeze_visual_reference_inventory_v1()
returns trigger
language plpgsql security invoker set search_path=''
as $fn$
declare v_actor uuid; v_refs jsonb; v_count integer;
begin
 if tg_op='UPDATE' then
   if old.request_snapshot->'visual_reference_inventory_v1'
      is distinct from new.request_snapshot->'visual_reference_inventory_v1' then
     raise exception 'immutable visual reference inventory' using errcode='PT409';
   end if;
   return new;
 end if;
 if new.request_snapshot is null or jsonb_typeof(new.request_snapshot)<>'object'
    or new.request_snapshot ? 'visual_reference_inventory_v1' then
   raise exception 'invalid intake snapshot' using errcode='PT400';
 end if;
 if new.request_source='github-owner' then
   -- This ingress accepts text only. Never import old project attachments.
   v_refs:='[]'::jsonb;
 elsif new.request_source='factory-console' then
   if new.auth_actor_ref is null or new.auth_actor_ref !~ '^console:[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$' then
     raise exception 'visual inventory requires authenticated Console actor' using errcode='PT403';
   end if;
   v_actor:=substring(new.auth_actor_ref from 9)::uuid;
   -- Uploads are finalized before the existing V2 enqueue. Bind to the exact
   -- operator, request and project, not a mutable all-project file listing.
   if exists(select 1 from public.factory_project_attachments a
     where a.draft_id=new.request_id and a.project_id=new.project_id
       and (a.operator_user_id is distinct from v_actor or a.finalized_at is null))
   then raise exception 'unbound attachment in request inventory' using errcode='PT409'; end if;
   select count(*),coalesce(jsonb_agg(jsonb_build_object(
       'attachment_id',a.id,'sha256',a.sha256,'media_type',a.mime_type,
       'size_bytes',a.size_bytes) order by a.id),'[]'::jsonb)
   into v_count,v_refs
   from public.factory_project_attachments a
   where a.project_id=new.project_id and a.draft_id=new.request_id
     and a.operator_user_id=v_actor and a.finalized_at is not null
     and a.mime_type in ('image/png','image/jpeg','image/webp');
   if v_count>10 or exists(select 1 from jsonb_array_elements(v_refs) x
       where x->>'sha256' !~ '^[a-f0-9]{64}$'
          or (x->>'size_bytes')::bigint not between 1 and 10485760)
   then raise exception 'invalid visual reference inventory' using errcode='PT400'; end if;
 else
   raise exception 'unsupported visual inventory intake source' using errcode='PT403';
 end if;
 new.request_snapshot:=new.request_snapshot||jsonb_build_object(
   'visual_reference_inventory_v1',jsonb_build_object(
     'version',1,'project_id',new.project_id,'request_id',new.request_id,
     'request_digest',new.request_digest,'reference_count',jsonb_array_length(v_refs),
     'references',v_refs));
 return new;
end $fn$;
revoke all on function public.factory_freeze_visual_reference_inventory_v1() from public,anon,authenticated;
grant execute on function public.factory_freeze_visual_reference_inventory_v1() to service_role;
drop trigger if exists factory_freeze_visual_reference_inventory_v1 on public.factory_journeys;
create trigger factory_freeze_visual_reference_inventory_v1
before insert or update of request_snapshot on public.factory_journeys
for each row execute function public.factory_freeze_visual_reference_inventory_v1();
COMMIT;

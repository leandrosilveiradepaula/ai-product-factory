from __future__ import annotations
import argparse,json,os,socket,re,uuid,time
from decimal import Decimal, InvalidOperation
from .model_executor import ModelExecutor
from .metered_provider import MeteredPrimaryProvider
from .openai_provider import OpenAIResponsesProvider
from .product_stage_executor import ProductStageExecutor
from .runtime_auth import AuthKind,RuntimeAuthResolver
from .primary_provider_selection import (
 selected_primary_provider,require_primary_provider_ready,
 require_agent_provider_policy,require_product_provider_policy,build_primary_model_executor,
)
from .runtime_worker import RuntimeWorker
from .supabase_runtime_queue import SupabaseRuntimeQueue
from .supabase_backlog_dispatch import SupabaseBacklogDispatch
from .direct_run_queue import SupabaseDirectRunQueue
from .codex_run_queue import SupabaseCodexRunQueue
from .routed_execution_epoch import assert_routed_epoch
from .codex_cli_producer import CodexCLIProducer
from .codex_usage import SupabaseCodexUsageRecorder
from .implementation_producer import ModelImplementationProducer
from .execution_worker import DirectExecutionWorker,ImplementationBlocked
from .change_set_store import SupabaseChangeSetStore
from .change_set_worker import ChangeSetBuilderWorker
from .change_set_integrator import ChangeSetIntegrator
from .github_rest import GitHubRestAdapter,GitHubRequestError
from .vps_github_app import mint_vps_github_app_token
from .autonomous_github import AutonomousGitHubLoop,GitHubWorkSession
from .issue_materializer import GitHubIssueMaterializer
from .supabase_issue_binding import SupabaseIssueBindingStore
from .supabase_delivery_store import SupabaseDeliveryStore
from .primary_cost_config import SupabasePrimaryCostPolicyReader, require_primary_cost_capacity
from .integration_readiness import github_alerts_readiness,github_vercel_preview_readiness,vercel_preview_readiness,verified_preview_readiness
from .operational_alerts import OPERATIONAL_ALERT_CODES,evaluate_operational_alerts
from .supabase_operational_health import SupabaseOperationalHealthReader
from .supabase_scheduler_liveness import SupabaseSchedulerLivenessReader,evaluate_scheduler_liveness
from .github_scheduler_health import GithubNativeScheduledRunReader,evaluate_native_scheduler_health
from .supabase_backlog_inventory import SupabaseBacklogInventoryReader
from .github_alert_adapter import GitHubIssueAlertAdapter
from .ci_followup_queue import SupabaseCIFollowupQueue
from .blocked_release_candidate import reconcile_blocked_release_candidate
from .verified_security_repair import settle_verified_security_repair
from .ci_repair_queue import DurableCIFailure,SupabaseCIRepairQueue
from .github_loop import GitHubLoopAction
from .release_followup_queue import SupabaseReleaseFollowupQueue
from .preview_followup_queue import SupabasePreviewFollowupQueue
from .late_release_reassessment import require_existing_late_preview
from .project_preview_config import resolve_project_vercel_preview_config
from .preview_policy import evaluate_preview_applicability
from .preview_base_guard import verify_preview_base_compatibility
from .nonproduction_preview_merge import verify_nonproduction_preview_merge
from .vercel_preview import VercelPreviewAdapter,VercelPreviewConfig
from .github_vercel_preview import GitHubVercelPreviewAdapter,config_from_env as github_vercel_config_from_env
from .preview_candidate_promotion import PreviewPromotionBlocked, promote_preview_candidate
from .command_browser_evidence import CommandBrowserEvidenceAdapter,CommandBrowserEvidenceConfig
from .supabase_deployment import DurablePreviewAdapter,SupabaseDeploymentEvidenceStore
from .browser_evidence_store import BrowserEvidenceRecorder
from .preview_flow import PreviewDeferred,PreviewExternalBackendUnavailable,VerifiedPreviewCoordinator
from .preview_backend_wait import SupabasePreviewBackendWaitReader
from .deployment import DeploymentRequest
from .release_policy import ReleaseEnvironment
from .agent_scheduler import SupabaseAgentScheduler
from .adaptive_agent_scheduler import SupabaseAdaptiveConcurrencyController
from .evidence import EvidenceBundle
from .review_gate import EvalResult,evaluate_quality_gate
from .specialist_lane_queue import SupabaseSpecialistLaneQueue
from .specialist_lanes import evaluate_specialist_lane
from .traceability_store import SupabaseTraceabilityStore
from .release_intelligence import build_release_assessment,load_default_release_policy
from .release_policy_store import SupabaseReleasePolicyStore
from .provenance_replay import SupabaseProvenanceStore
from .schedule_probe import SupabaseScheduleProbe
from .bounded_continuation import drain_deterministic_lane, drain_waiting_followups, drain_fair_waiting_followups
from .followup_fair_cursor import SupabaseFollowupFairCursor
from .product_worker_readiness import record_product_worker_readiness
from .delivery_metrics import SupabaseDeliveryMetricsReader
from .project_release_reconciliation import SupabaseProjectReleaseReconciler
from .admission_diagnostics import SupabaseAdmissionReader
from .project_github_access import SupabaseProjectGitHubAccessStore
from .project_followup_guard import SupabaseProjectFollowupGuard, ProjectFollowupPaused, ProjectFollowupRevoked
from .github_capability_preflight import run_project_github_preflight

def resolve_journey_sources(max_items:int=4)->dict:
 """Deterministic existing-runner lane; performs no model call or GitHub write."""
 return SupabaseRuntimeQueue().resolve_pending_journeys_v2(
  github_factory=lambda repository: GitHubRestAdapter(repository=repository),limit=min(max_items,8))

def require_primary_runtime_enabled()->None:
 if os.getenv("FACTORY_PRIMARY_MODEL_ENABLED")!="true":raise PermissionError("primary model execution is disabled")

def require_paid_runtime_budget(*, health_reader=None, policy_reader=None)->None:
 # Fail closed: never use stale GitHub workflow environment ceilings.
 require_primary_cost_capacity(policy_reader=policy_reader,health_reader=health_reader)

def require_selected_primary_capacity()->None:
 # Explicitly approved zero-price private work is not paid OpenAI work.
 if selected_primary_provider()=="infodive_ibm_cloud":
  from .private_model_metering import require_private_runtime_capacity
  require_private_runtime_capacity()
 else:
  require_paid_runtime_budget()


def require_codex_runtime_enabled()->None:
 """Validate one official Codex auth mode without performing a paid request.

 A partial WIF configuration always wins over and disables token fallback.
 """
 if os.getenv("FACTORY_CODEX_ENABLED")!="true":
  raise PermissionError("Codex execution is disabled")
 if not os.getenv("FACTORY_GITHUB_TOKEN","").strip():
  raise PermissionError("Codex runtime configuration is incomplete: FACTORY_GITHUB_TOKEN")
 wif=("OPENAI_FEDERATION_RULE_ID","OPENAI_WIF_AUDIENCE","OPENAI_IDENTITY_TOKEN_FILE")
 configured=[name for name in wif if os.getenv(name,"").strip()]
 if configured:
  missing=[name for name in wif if not os.getenv(name,"").strip()]
  if missing:
   raise PermissionError("Codex WIF configuration is incomplete: "+", ".join(missing))
  if not os.path.isfile(os.environ["OPENAI_IDENTITY_TOKEN_FILE"]):
   raise PermissionError("Codex identity token file does not exist")
 elif not os.getenv("CODEX_ACCESS_TOKEN","").strip():
  raise PermissionError("Codex runtime requires official WIF or CODEX_ACCESS_TOKEN")


def build_handler():
 require_primary_runtime_enabled()
 # Keep the original OpenAI runtime path, mocks and auth semantics unchanged.
 if selected_primary_provider()=="openai":
  auth=RuntimeAuthResolver().resolve_primary_api()
  if auth.kind in {AuthKind.OPENAI_API_KEY,AuthKind.OPENAI_API_WIF}:
   profiles=SupabaseAgentScheduler().profiles()
   require_product_provider_policy(profiles,"openai")
   return ProductStageExecutor(ModelExecutor(primary=MeteredPrimaryProvider(OpenAIResponsesProvider())),team_profiles=profiles)
  raise RuntimeError(f"No supported primary-model runtime auth is configured (resolved: {auth.kind.value})")
 # A distinct, consciously selected native VPS-only IBM model lane.
 require_primary_provider_ready()
 profiles=SupabaseAgentScheduler().profiles()
 require_product_provider_policy(profiles,"infodive_ibm_cloud")
 return ProductStageExecutor(build_primary_model_executor(),team_profiles=profiles)


def run_recovery_once(max_attempts:int=3)->dict:
 queue=SupabaseRuntimeQueue()
 runs=queue.recover_expired(max_attempts)
 journeys=queue.recover_failed_journeys_v2()
 decisions=queue.resume_resolved_decisions()
 descendants=queue.reconcile_terminal_descendants()
 terminal_repairs=(queue.settle_terminal_security_repairs(apply=True) if os.getenv("FACTORY_OPERATIONAL_SETTLEMENT_ENABLED")=="true" else {"status":"disabled","settled":0})
 scheduler=SupabaseAgentScheduler()
 agents=scheduler.recover_expired()
 # Recovery never creates new agent assignments: the legacy global RPC can
 # silently choose an unready Direct run or a Codex manual handoff. The
 # readiness-gated dispatcher schedules eligible Direct runs separately.
 agent_retry={"attempted":0,"assigned":0,"no_eligible_slot":False,
              "deferred_to_readiness_gated_dispatch":True}
 specialist_lanes=SupabaseSpecialistLaneQueue().recover_expired(max_attempts)
 change_sets=SupabaseChangeSetStore().recover_expired(max_attempts)
 result={"runs":runs,"journeys_v2":journeys,"decisions":decisions,"descendants":descendants,"terminal_security_repairs":terminal_repairs,"agents":agents,"agent_retry":agent_retry,"specialist_lanes":specialist_lanes,"change_sets":change_sets}
 if os.getenv("FACTORY_VISUAL_REVIEW_QUEUE_ENABLED")=="true":
  from .visual_review_queue import SupabaseVisualReviewQueue
  result["visual_review_expired_settled"]=SupabaseVisualReviewQueue().recover_expired()
 return result

def run_product_once(worker_id:str)->dict:
 try:
  require_primary_runtime_enabled()
  require_selected_primary_capacity()
  handler=build_handler()
 except (RuntimeError,PermissionError) as exc:return {"claimed":False,"status":"blocked","error":str(exc)}
 result=RuntimeWorker(queue=SupabaseRuntimeQueue(),handler=handler,worker_id=worker_id).run_once()
 return {"claimed":result is not None,"status":result.status.value if result else None,"error":result.error if result else None}

def _select_assigned_route_run(scheduler:SupabaseAgentScheduler,route:str,
                                agent_key:str|None=None,*,provider:str|None=None)->tuple[str,str]|None:
 # Pure read of already-assigned work; never reserve the next unscoped run.
 if route not in {"direct","codex"}:raise ValueError("invalid worker route")
 if provider is not None and route!="direct":raise ValueError("provider filter is Direct-only")
 matrix=scheduler.work_matrix(12)
 profiles={}
 items=matrix.get(route)
 if not isinstance(items,list):raise RuntimeError("invalid route work matrix")
 for row in items:
  if not isinstance(row,dict):raise RuntimeError("invalid assigned work item")
  row_run=row.get("run_id")
  row_agent=row.get("agent_key")
  if not isinstance(row_run,str) or not row_run.strip() or not isinstance(row_agent,str) or not row_agent.strip():
   raise RuntimeError("assigned work item lacks durable run and agent")
  if agent_key is not None and row_agent!=agent_key:continue
  if provider is not None:
   if row_agent not in profiles:
    profiles[row_agent]=scheduler.require_route_tools(row_agent,"direct")
   try:require_agent_provider_policy(profiles[row_agent],provider)
   except PermissionError:continue
  return row_run,row_agent
 return None

def _schedule_one_native_direct(scheduler,agent_key=None):
 """Materialize at most one existing approved Direct assignment.

 The caller has already proved native source, authentication, network and
 pricing/ledger readiness. These existing CAS operations never claim a model
 lease or dispatch Codex. A worker scoped to an agent never consumes another
 agent's assignment; a later worker can pick it up.
 """
 try:
  assignment=scheduler.schedule_eligible_direct()
  if assignment is None:
   decision=SupabaseBacklogDispatch().dispatch_next_any(allowed_routes=("direct",),codex_mode=None)
   if decision is None or decision.execution.human_gate_required:return None
   if not isinstance(decision.run_id,str) or not decision.run_id.strip() or decision.execution.route.value!="direct":
    raise RuntimeError("native dispatch lacks exact Direct run")
   assignment=scheduler.schedule_eligible_direct(run_id=decision.run_id)
 except RuntimeError as exc:
  if "no eligible agent slot" in str(exc):return None
  raise
 if assignment is None:return None
 if not assignment.run_id or not assignment.agent_key:
  raise RuntimeError("native dispatch assignment identity missing")
 if agent_key is not None and assignment.agent_key!=agent_key:return None
 try:require_agent_provider_policy(assignment,"infodive_ibm_cloud")
 except PermissionError:return None
 return assignment.run_id,assignment.agent_key


def _routed_checkpoint(item,worker_id):
 assert_routed_epoch(getattr(item,'project_id',None),getattr(item,'execution_generation',0),item.run_id,worker_id)

class _CheckpointedProducer:
 def __init__(self,producer,checkpoint):
  self._producer=producer;self._checkpoint=checkpoint
 def produce(self,item):
  self._checkpoint()
  return self._producer.produce(item)

class _CheckpointedGitHub:
 def __init__(self,adapter,checkpoint):
  self._adapter=adapter;self._checkpoint=checkpoint
 def __getattr__(self,name):
  attr=getattr(self._adapter,name)
  if not callable(attr):return attr
  if name in ('commit_files','create_issue','create_pull_request','create_branch','create_branch_at_sha','ensure_branch_at_sha','update_file','open_pull_request','dispatch_workflow','create_ref','update_ref','post_comment','create_review','close_issue'):
   def guarded(*args,**kwargs):
    self._checkpoint()
    return attr(*args,**kwargs)
   return guarded
  return attr

def _release_routed_run(scheduler,item,worker_id,status):
 # Completed runs require a still-valid capability; revoked workers must not report success.
 if status=="completed":
  _routed_checkpoint(item,worker_id)
 scheduler.release(item.run_id,status)


def _release_completed_change_set(scheduler,item,receipt):
 """Release a slot after atomic work-unit completion, without a revoked lease check.

 factory_complete_change_set_work_unit atomically changes the run from
 'implementing' to 'completed' and clears its lease. The routed epoch RPC
 necessarily returns 409 after that transition. The builder returns its
 completion receipt only after that privileged RPC succeeds. This is
 cleanup, never authorization for another write or model call.
 """
 def exact_sha(value):
  return isinstance(value,str) and re.fullmatch(r"[0-9a-f]{40}",value) is not None

 if (not getattr(item,"change_set_id",None) or not getattr(item,"work_unit_id",None)
     or getattr(receipt,"run_id",None)!=item.run_id
     or getattr(receipt,"change_set_id",None)!=item.change_set_id
     or getattr(receipt,"work_unit_id",None)!=item.work_unit_id
     or getattr(receipt,"branch",None)!=item.branch
     or not exact_sha(getattr(receipt,"output_commit",None))):
  raise PermissionError("terminal change-set receipt does not match claimed work unit")

 # The slot-release RPC accepts an already-completed run and cannot create
 # commits, change projects or resurrect work. All preceding side effects
 # stay guarded by live epoch checkpoints.
 scheduler.release(item.run_id,"completed")


def run_direct_once(worker_id:str,agent_key:str|None=None,run_id:str|None=None)->dict:
 try:
  require_primary_runtime_enabled()
  if selected_primary_provider()=="openai":
   auth=RuntimeAuthResolver().resolve_primary_api()
   if auth.kind not in {AuthKind.OPENAI_API_KEY,AuthKind.OPENAI_API_WIF}:raise RuntimeError(f"No supported primary-model runtime auth is configured (resolved: {auth.kind.value})")
  else:
   require_primary_provider_ready()
  require_selected_primary_capacity()
 except (RuntimeError,PermissionError) as exc:return {"claimed":False,"status":"blocked","error":str(exc)}
 scheduler=SupabaseAgentScheduler()
 if run_id is None:
  provider=selected_primary_provider()
  # Native workers skip assignments owned by another provider instead of
  # repeatedly selecting the first incompatible item in a mixed queue.
  selected=(_select_assigned_route_run(scheduler,"direct",agent_key,provider=provider)
            if provider=="infodive_ibm_cloud"
            else _select_assigned_route_run(scheduler,"direct",agent_key))
  if selected is None and provider=="infodive_ibm_cloud":
   # Native Direct has its own readiness and may dispatch real approved work
   # without a hosted Product/paid-budget preflight. Never schedule from an
   # explicitly targeted invocation and never bypass the existing CAS RPCs.
   if agent_key:
    try:
     require_agent_provider_policy(scheduler.require_route_tools(agent_key,"direct"),"infodive_ibm_cloud")
    except (RuntimeError,PermissionError) as exc:
     return {"claimed":False,"status":"blocked","error":str(exc)}
   selected=_schedule_one_native_direct(scheduler,agent_key)
  if selected is None:return {"claimed":False,"status":"empty"}
  run_id,agent_key=selected
 elif not agent_key:
  raise ValueError("agent_key is required when run_id is explicit")
 profile=scheduler.require_route_tools(agent_key,"direct")
 try:
  require_agent_provider_policy(profile,selected_primary_provider())
 except (RuntimeError,PermissionError) as exc:
  return {"claimed":False,"status":"blocked","error":str(exc)}
 queue=SupabaseDirectRunQueue()
 # Every Direct route resolves a durable project and authenticates GitHub
 # before any run lease or model call. Actions keeps its OIDC broker.
 # Native IBM VPS prefers an existing explicit FACTORY_GITHUB_TOKEN, or
 # exchanges privileged server-side GitHub App credentials for a narrowly
 # scoped, ephemeral installation token via an isolated OS pipe.
 preflight_github=None
 preflight_target=None
 if (os.getenv("GITHUB_ACTIONS","").strip().lower()=="true"
     or selected_primary_provider()=="infodive_ibm_cloud"):
  preflight_target=queue.preflight_target(run_id)
  if preflight_target is None:return {"claimed":False,"status":"empty"}
  target_repo,target_key=preflight_target
  if target_repo!=os.getenv("GITHUB_REPOSITORY","").strip():
   SupabaseProjectGitHubAccessStore().require_capabilities(
    target_key,("contents_write","issues_write","pull_requests_write"))
  native_ibm=(selected_primary_provider()=="infodive_ibm_cloud"
              and os.getenv("GITHUB_ACTIONS","").strip().lower()!="true")
  if native_ibm and not os.getenv("FACTORY_GITHUB_TOKEN","").strip():
   try:
    token=mint_vps_github_app_token(target_repo,target_key)
   except (RuntimeError,PermissionError,OSError):
    return {"claimed":False,"status":"blocked_github_credential",
            "reason_code":"vps_github_app_jit_unavailable"}
   # JIT issuance already verified exact repository ID, installation
   # scope, token permissions and expiry. GET /repos can report push=false
   # for a genuinely write-capable GitHub App installation token.
   # We proved write by a temporary branch create+delete; do not repeat
   # that mutation on every work claim, or rely on push to override scope.
   preflight_github=GitHubRestAdapter(repository=target_repo,token=token)
  else:
   preflight_github=GitHubRestAdapter(repository=target_repo)
   preflight_github.assert_repository_identity()
 item=queue.claim_next(worker_id,agent_key,run_id)
 if item is None:return {"claimed":False,"status":"empty"}
 # Direct lease is 15 minutes. Keep a conservative three-minute margin
 # for preflight, durable receipts and the final checked commit.
 partition_deadline=time.monotonic()+720
 try:
  _routed_checkpoint(item,worker_id)
  if preflight_target is not None and (item.repository,item.project_key)!=preflight_target:
   raise PermissionError("Direct preflight repository binding changed during claim")
  checkpoint=lambda:_routed_checkpoint(item,worker_id)
  if item.repository!=os.getenv("GITHUB_REPOSITORY","").strip():
   SupabaseProjectGitHubAccessStore().require_capabilities(item.project_key,("contents_write","issues_write","pull_requests_write"))
  executor=(ModelExecutor(primary=MeteredPrimaryProvider(OpenAIResponsesProvider()))
            if selected_primary_provider()=="openai" else build_primary_model_executor())
  producer=ModelImplementationProducer(executor)
  if selected_primary_provider()=="infodive_ibm_cloud":
   from .private_partitioned_builder import select_partitioned_private_producer
   producer=select_partitioned_private_producer(executor,producer,
      checkpoint=checkpoint,deadline=partition_deadline)
  producer=_CheckpointedProducer(producer,checkpoint)
  github=_CheckpointedGitHub(preflight_github or GitHubRestAdapter(repository=item.repository),checkpoint)
  if getattr(item,"change_set_id",None):
   try:
    result=ChangeSetBuilderWorker(github=github,store=SupabaseChangeSetStore(),producer=producer,execution_route="direct").execute(item)
   except ImplementationBlocked as exc:
    _release_routed_run(scheduler,item,worker_id,"blocked")
    return {"claimed":True,"status":"blocked","run_id":item.run_id,"error":str(exc)}
   _release_completed_change_set(scheduler,item,result)
   return {"claimed":True,"status":"work_unit_completed","run_id":item.run_id,"change_set_id":result.change_set_id,"output_commit":result.output_commit}
  loop=AutonomousGitHubLoop(github,SupabaseDeliveryStore())
  materializer=GitHubIssueMaterializer(github=github,binding=SupabaseIssueBindingStore())
  session=DirectExecutionWorker(loop=loop,producer=producer,issue_materializer=materializer).execute(item)
  if session.pull_request is None:raise RuntimeError("GitHub delivery did not open a pull request")
 except Exception:
  _release_routed_run(scheduler,item,worker_id,"blocked")
  raise
 _release_routed_run(scheduler,item,worker_id,"completed")
 return {"claimed":True,"status":"pr_open","run_id":item.run_id,"pr_number":session.pull_request.number}

def run_codex_once(worker_id:str,agent_key:str|None=None,run_id:str|None=None)->dict:
 try:
  require_codex_runtime_enabled()
 except (RuntimeError,PermissionError) as exc:return {"claimed":False,"status":"blocked","error":str(exc)}
 scheduler=SupabaseAgentScheduler()
 if run_id is None:
  selected=_select_assigned_route_run(scheduler,"codex",agent_key)
  if selected is None:return {"claimed":False,"status":"empty"}
  run_id,agent_key=selected
 elif not agent_key:
  raise ValueError("agent_key is required when run_id is explicit")
 scheduler.require_route_tools(agent_key,"codex")
 item=SupabaseCodexRunQueue().claim_next(worker_id,agent_key,run_id)
 if item is None:return {"claimed":False,"status":"empty"}
 try:
  _routed_checkpoint(item,worker_id)
  checkpoint=lambda:_routed_checkpoint(item,worker_id)
  if item.repository!=os.getenv("GITHUB_REPOSITORY","").strip():
   SupabaseProjectGitHubAccessStore().require_capabilities(item.project_key,("contents_write","issues_write","pull_requests_write"))
  usage=SupabaseCodexUsageRecorder()
  producer=CodexCLIProducer(on_invoke=lambda:usage.record_invocation(run_id=item.run_id,reported_usage={"status":"started","policy_level":item.codex_level}))
  producer=_CheckpointedProducer(producer,checkpoint)
  github=_CheckpointedGitHub(GitHubRestAdapter(repository=item.repository),checkpoint)
  if getattr(item,"change_set_id",None):
   result=ChangeSetBuilderWorker(github=github,store=SupabaseChangeSetStore(),producer=producer,execution_route="codex").execute(item)
   _release_completed_change_set(scheduler,item,result)
   return {"claimed":True,"status":"work_unit_completed","run_id":item.run_id,"change_set_id":result.change_set_id,"output_commit":result.output_commit}
  store=SupabaseDeliveryStore()
  loop=AutonomousGitHubLoop(github,store)
  materializer=GitHubIssueMaterializer(github=github,binding=SupabaseIssueBindingStore())
  session=DirectExecutionWorker(loop=loop,producer=producer,issue_materializer=materializer).execute(item)
  if session.pull_request is None:raise RuntimeError("GitHub delivery did not open a pull request")
 except Exception:
  _release_routed_run(scheduler,item,worker_id,"blocked")
  raise
 _release_routed_run(scheduler,item,worker_id,"completed")
 return {"claimed":True,"status":"pr_open","run_id":item.run_id,"pr_number":session.pull_request.number}

class _CheckpointedIntegrationStore:
 """Fence integration metadata mutations after pause/stop, not just GitHub writes."""
 _mutations=frozenset(("complete_integration","mark_repair_wave_integrated","prepare_release"))
 def __init__(self,store,checkpoint):
  self._store=store;self._checkpoint=checkpoint
 def __getattr__(self,name):
  attr=getattr(self._store,name)
  if name not in self._mutations or not callable(attr):return attr
  def guarded(*args,**kwargs):
   self._checkpoint()
   return attr(*args,**kwargs)
  return guarded

def run_change_set_integration_once(worker_id:str)->dict:
 store=SupabaseChangeSetStore()
 # Code merged before its production SQL migration must not claim a lease or
 # create GitHub commits. The DB readiness probe also rejects legacy write grants.
 store.require_epoch_mutation_ready()
 item=store.claim_integration(worker_id)
 if item is None:return {"claimed":False,"status":"empty"}
 checkpoint=lambda:store.assert_integration_epoch(item,worker_id)
 checkpoint()
 github=_CheckpointedGitHub(GitHubRestAdapter(repository=item.repository),checkpoint)
 result=ChangeSetIntegrator(github=github,store=_CheckpointedIntegrationStore(store,checkpoint)).integrate(item)
 # CI followup is the single owner of the exact-SHA workflow_dispatch.
 # GitHub-token-created PRs need it, but a second dispatch here would race
 # with the durable followup and waste runner minutes after a late job error.
 ci_dispatched=False
 return {"claimed":True,"status":result.status,"change_set_id":result.change_set_id,"wave":result.wave,"candidate_commit":result.candidate_commit,"pr_number":result.pull_request.number if result.pull_request else None,"ci_dispatched":ci_dispatched}

def run_health_once()->dict:
 auth=RuntimeAuthResolver().resolve()
 vercel=vercel_preview_readiness();github_vercel=github_vercel_preview_readiness();alerts=github_alerts_readiness()
 codex_missing=[name for name in ("OPENAI_FEDERATION_RULE_ID","OPENAI_WIF_AUDIENCE","OPENAI_IDENTITY_TOKEN_FILE","FACTORY_GITHUB_TOKEN") if not os.getenv(name,"").strip()]
 policy_ready=False
 if os.getenv("SUPABASE_URL") and (os.getenv("SUPABASE_SECRET_KEY") or os.getenv("SUPABASE_SERVICE_ROLE_KEY")):
  try:
   SupabasePrimaryCostPolicyReader().read()
   policy_ready=True
  except (RuntimeError,ValueError):
   policy_ready=False
 return {"status":"healthy","control_plane_configured":bool(os.getenv("SUPABASE_URL") and (os.getenv("SUPABASE_SECRET_KEY") or os.getenv("SUPABASE_SERVICE_ROLE_KEY"))),"primary_auth":auth.kind.value,"primary_enabled":os.getenv("FACTORY_PRIMARY_MODEL_ENABLED")=="true","budget_configured":policy_ready,"reservation_configured":policy_ready,"codex":{"enabled":os.getenv("FACTORY_CODEX_ENABLED")=="true","configured":not codex_missing,"ready":os.getenv("FACTORY_CODEX_ENABLED")=="true" and not codex_missing and os.path.isfile(os.getenv("OPENAI_IDENTITY_TOKEN_FILE","")),"missing":codex_missing},"vercel_preview_api":{"enabled":vercel.enabled,"configured":vercel.configured,"ready":vercel.ready,"missing":list(vercel.missing)},"vercel_preview_github":{"enabled":github_vercel.enabled,"configured":github_vercel.configured,"ready":github_vercel.ready,"missing":list(github_vercel.missing)},"github_alerts":{"enabled":alerts.enabled,"configured":alerts.configured,"ready":alerts.ready,"missing":list(alerts.missing)}}

def reconcile_ci_candidate_once(*,expected_run_id:str,expected_pr_number:int,allowed_paths:tuple[str,...]=(".github/workflows/crm-validation.yml",))->dict:
 """Explicit operator-invoked reconciliation; never run on a normal CI poll.

 Requires an exact run/PR, same-repository branch, clean fast-forward and an
 allowlisted change set. No release or merge action is performed.
 """
 import re
 item=SupabaseCIFollowupQueue().next_pending(allow_unreconciled_receipt=True)
 if item is None or item.run_id!=expected_run_id or item.pr_number!=expected_pr_number:
  raise RuntimeError("requested candidate is not the next durable CI item")
 if not item.change_set_id:
  raise RuntimeError("only change-set candidates support atomic reconciliation")
 github=GitHubRestAdapter(repository=item.repository)
 pr=github.get_pull_request(item.pr_number)
 if (pr.merged or pr.state!="open" or pr.head_ref!=item.branch
     or pr.head_repository!=item.repository or not pr.base_ref):
  raise RuntimeError("GitHub PR identity or open state mismatch")
 old=item.candidate_commit
 new=pr.head_sha
 if not re.fullmatch(r"[0-9a-f]{40}",old) or not re.fullmatch(r"[0-9a-f]{40}",new) or old==new:
  raise RuntimeError("candidate SHA drift is not a valid update")
 comparison=github.compare_commits(old,new)
 changed=comparison.get("files")
 if (comparison.get("status")!="ahead" or comparison.get("behind_by")!=0
     or not isinstance(comparison.get("ahead_by"),int) or comparison["ahead_by"]<1
     or not isinstance(changed,list) or not changed
     or len(changed)>300 or any(path not in allowed_paths for path in changed)):
  raise RuntimeError("GitHub candidate ancestry or changed-path policy rejected")
 if github.get_branch_sha(item.branch)!=new:
  raise RuntimeError("candidate branch moved during reconciliation")
 evidence={"old_sha":old,"new_sha":new,"pr_number":str(item.pr_number),
           "compare_status":"ahead","ahead_by":str(comparison["ahead_by"]),
           "changed_files":changed,"branch":item.branch,"repository":item.repository}
 return SupabaseDeliveryStore().reconcile_change_set_ci_candidate(
  change_set_id=item.change_set_id,run_id=item.run_id,pr_number=item.pr_number,
  previous_commit=old,new_commit=new,verified_evidence=evidence)


def _assert_project_followup(item,*,human_merge_observation:bool=False)->int:
 # A new CI/Preview/Specialist effect belongs to its original claimed
 # generation. Observation of an already human-merged PR is distinct:
 # it must not replay or claim work, and only needs current authorization.
 return SupabaseProjectFollowupGuard().assert_running(
  item.project_key,
  expected_project_id=getattr(item,"project_id",None),
  expected_generation=(None if human_merge_observation else getattr(item,"execution_generation",None)),
  require_generation=(False if human_merge_observation else getattr(item,"require_execution_generation",False)),
 )

def _project_followup_waiting(item,exc:ProjectFollowupPaused|None=None)->dict:
 code="project_execution_epoch_revoked" if isinstance(exc,ProjectFollowupRevoked) else "project_control_waiting"
 return {"claimed":True,"status":code,
         "run_id":item.run_id,"pr_number":item.pr_number}

def _next_authorized_preview(queue,*,offset:int=0):
 # A revoked first window does not exhaust every future scheduler wake.
 if type(offset) is not int or not 0<=offset<=1000000 or offset%12:
  raise ValueError("invalid bounded Preview scan window")
 deferred=[]
 first_status="project_control_waiting"
 for _ in range(12):
   kw={}
   if deferred:kw["exclude_run_ids"]=tuple(deferred)
   if offset:kw["offset"]=offset
   item=queue.next_pending(**kw)
   if item is None:
     return None,({"claimed":True,"status":first_status,
                   "run_id":deferred[0]} if deferred else None)
   try:_assert_project_followup(item)
   except ProjectFollowupPaused as exc:
     if not deferred and isinstance(exc,ProjectFollowupRevoked):
       first_status="project_execution_epoch_revoked"
     deferred.append(item.run_id)
     continue
   return item,None
 return None,{"claimed":True,"status":first_status,"run_id":deferred[0]}


def _next_authorized_preview_with_cursor(queue,cursor):
 # Reserve the next window before GitHub, Vercel or browser effects.
 # This is ordering only; the per-item transactional epoch guard remains.
 start=cursor.read_offset("preview")
 if type(start) is not int or not 0<=start<=1000000 or start%12:
  raise RuntimeError("invalid durable Preview scan cursor")
 next_offset=start+12 if start+12<=1000000 else 0
 cursor.reserve_next("preview",next_offset)
 item,waiting=_next_authorized_preview(queue,offset=start)
 if item is None and waiting is None and start:
  # The queue shrank between wakes; wrap now and recheck the first window.
  cursor.reserve_next("preview",12)
  return _next_authorized_preview(queue,offset=0)
 return item,waiting


def run_ci_once(*,exclude_run_ids:tuple[str,...]=(),offset:int=0)->dict:
 queue=SupabaseCIFollowupQueue()
 item=(queue.next_pending(exclude_run_ids=exclude_run_ids,offset=offset) if offset
       else queue.next_pending(exclude_run_ids=exclude_run_ids) if exclude_run_ids
       else queue.next_pending())
 if item is None:return {"claimed":False,"status":"empty"}
 try:_assert_project_followup(item)
 except ProjectFollowupPaused as exc:return _project_followup_waiting(item,exc)
 github=GitHubRestAdapter(repository=item.repository)
 pr=github.get_pull_request(item.pr_number)
 if pr.head_sha!=item.candidate_commit:
  # Never adopt a changed PR head implicitly: the release candidate, durable
  # create_pr receipt, and change-set metadata must be reconciled atomically.
  # Emit an actionable diagnostic without mutating any release or CI state.
  return {"claimed":True,"status":"candidate_drift_blocked",
   "run_id":item.run_id,"pr_number":item.pr_number,
   "change_set_id":getattr(item,"change_set_id",None),
   "recorded_candidate_commit":item.candidate_commit,
   "observed_pr_head":pr.head_sha,
   "requires":"atomic_candidate_reconciliation"}
 store=SupabaseDeliveryStore()
 # A human may merge an exact PR before CI/Preview/quality gates pass. This
 # must never be interpreted as successful CI or a production release.
 if getattr(pr,"merged",False):
  try:_assert_project_followup(item)
  except ProjectFollowupPaused as exc:return _project_followup_waiting(item,exc)
  merge_sha=str(getattr(pr,"merge_commit_sha",None) or "")
  if not merge_sha:raise RuntimeError("merged PR has no verifiable merge SHA")
  result=store.block_early_merged_ci_candidate(
   run_id=item.run_id,repository=item.repository,pr_number=item.pr_number,
   candidate_commit=item.candidate_commit,merge_sha=merge_sha,
  )
  return {"claimed":True,"status":"merged_before_readiness_blocked",
   "run_id":item.run_id,"pr_number":item.pr_number,"merge_sha":merge_sha,
   "change_set_id":result.get("change_set_id"),"idempotent":bool(result.get("idempotent"))}
 issue=github.get_issue(item.issue_number)
 loop=AutonomousGitHubLoop(github,store)
 session=GitHubWorkSession(issue,item.branch,item.run_id,"","",pr)
 try:_assert_project_followup(item)
 except ProjectFollowupPaused as exc:return _project_followup_waiting(item,exc)
 # A CI failure is special: status mutation and repair-work materialization
 # must share one Control Plane transaction.  Do not let the generic loop
 # write needs_correction before exact-SHA evidence has been accepted.
 decision=loop.evaluate(session,human_gate_required=item.human_gate_required,persist=False)
 status=decision.action.value
 if decision.action.value==GitHubLoopAction.RETURN_TO_IMPLEMENTATION.value:
  try:
   failures=github.get_failed_checks(item.pr_number,expected_head_sha=item.candidate_commit)
  except (RuntimeError,ValueError) as exc:
   store.update_run_status(item.run_id,"failed_gate")
   store.record_audit_event(
    run_id=item.run_id,event_type="ci.repair_evidence_rejected",
    payload={"candidate_commit":item.candidate_commit,"reason":str(exc)[:500]},actor_ref="ci-repair",
   )
   return {"claimed":True,"status":"ci_repair_evidence_rejected","run_id":item.run_id,
    "pr_number":item.pr_number,"candidate_commit":item.candidate_commit}
  if not failures:
   store.update_run_status(item.run_id,"failed_gate")
   store.record_audit_event(
    run_id=item.run_id,event_type="ci.repair_evidence_missing",
    payload={"candidate_commit":item.candidate_commit,"pr_number":item.pr_number},actor_ref="ci-repair",
   )
   return {"claimed":True,"status":"ci_repair_evidence_missing","run_id":item.run_id,
    "pr_number":item.pr_number,"candidate_commit":item.candidate_commit}
  try:_assert_project_followup(item)
  except ProjectFollowupPaused as exc:return _project_followup_waiting(item,exc)
  try:
   repair=SupabaseCIRepairQueue().enqueue_failure(
    item=item,failures=tuple(DurableCIFailure.from_github(failure) for failure in failures),max_attempts=3,
   )
  except PermissionError:
   # Missing or ambiguous native test evidence must never crash the entire
   # CI lane, consume a model attempt, or revoke the pending candidate.
   # A later verified GitHub witness may still authorize the exact repair.
   store.record_audit_event(
    run_id=item.run_id,event_type="ci.repair_attestation_blocked",
    payload={"candidate_commit":item.candidate_commit,"pr_number":item.pr_number,
             "reason_code":"native_test_scope_not_verified"},actor_ref="ci-repair",
   )
   return {"claimed":True,"status":"ci_repair_attestation_blocked","run_id":item.run_id,
    "pr_number":item.pr_number,"candidate_commit":item.candidate_commit}
  except ValueError as exc:
   store.update_run_status(item.run_id,"failed_gate")
   store.record_audit_event(
    run_id=item.run_id,event_type="ci.repair_request_rejected",
    payload={"candidate_commit":item.candidate_commit,"reason":str(exc)[:500]},actor_ref="ci-repair",
   )
   return {"claimed":True,"status":"ci_repair_request_rejected","run_id":item.run_id,
    "pr_number":item.pr_number,"candidate_commit":item.candidate_commit}
  return {"claimed":True,"status":str(repair.get("status") or "ci_repair_requested"),
   "run_id":item.run_id,"pr_number":item.pr_number,"candidate_commit":item.candidate_commit,
   "repair":repair,"failure_classes":sorted({failure.failure_class for failure in failures})}
 ci_repair_result=None
 if (decision.action.value==GitHubLoopAction.PREVIEW_READY.value
     and getattr(item,"change_set_id",None)):
  # Persist the green result for a repaired candidate before allowing
  # specialist or Preview follow-up.  The RPC is a safe no-op for ordinary
  # candidates; an unavailable or malformed receipt blocks advancement.
  try:
   ci_repair_result=SupabaseCIRepairQueue().record_ci_result(
    run_id=item.run_id,candidate_commit=item.candidate_commit,status="passed",
   )
  except (RuntimeError,ValueError):
   return {"claimed":True,"status":"ci_repair_result_persistence_blocked",
    "run_id":item.run_id,"pr_number":item.pr_number,
    "candidate_commit":item.candidate_commit}
 if decision.action.value==GitHubLoopAction.WAIT_CI.value:
  store.update_run_status(item.run_id,"ci_pending")
 elif decision.action.value==GitHubLoopAction.WAIT_HUMAN.value:
  store.update_run_status(item.run_id,"awaiting_human")
 elif decision.action.value==GitHubLoopAction.PREVIEW_READY.value:
  store.update_run_status(item.run_id,"preview_ready")
 if (
  decision.action.value=="wait_ci"
  and item.repository==os.getenv("GITHUB_REPOSITORY","").strip()
  and getattr(github,"last_ci_evidence_present",None) is False
 ):
  if queue.has_ci_dispatch_receipt(
   run_id=item.run_id,pr_number=item.pr_number,
   candidate_commit=item.candidate_commit,branch=item.branch,
   workflow="validate.yml",
  ):
   return {"claimed":True,"status":"wait_dispatched_ci",
    "run_id":item.run_id,"pr_number":item.pr_number,
    "candidate_commit":item.candidate_commit}
  try:_assert_project_followup(item)
  except ProjectFollowupPaused as exc:return _project_followup_waiting(item,exc)
  # Actions:write is deliberately limited to ci-followup. Re-read both the
  # immutable candidate PR identity and live ref immediately before dispatch.
  # Never dispatch a moved branch or record a false exact-SHA receipt.
  live_pr=github.get_pull_request(item.pr_number)
  if (live_pr.head_sha!=item.candidate_commit
      or getattr(live_pr,"head_ref",None)!=item.branch
      or getattr(live_pr,"head_repository",None)!=item.repository
      or getattr(live_pr,"base_ref",None)!="main"
      or getattr(live_pr,"state",None)!="open"
      or getattr(live_pr,"merged",False)
      or getattr(live_pr,"draft",None) is not False):
   return {"claimed":True,"status":"ci_dispatch_identity_blocked",
    "run_id":item.run_id,"pr_number":item.pr_number,
    "candidate_commit":item.candidate_commit}
  if github.get_branch_sha(item.branch)!=item.candidate_commit:
   return {"claimed":True,"status":"ci_dispatch_branch_drift_blocked",
    "run_id":item.run_id,"pr_number":item.pr_number,
    "candidate_commit":item.candidate_commit}
  try:
   github.dispatch_workflow("validate.yml",ref=item.branch)
  except GitHubRequestError as exc:
   if exc.status not in (401,403):
    raise
   # Never call a denied dispatch "triggered" or invent its usage receipt.
   store.record_audit_event(
    run_id=item.run_id,event_type="ci.same_repo_dispatch_permission_denied",
    payload={"candidate_commit":item.candidate_commit,"pr_number":item.pr_number,
             "required_permission":"actions:write","http_status":exc.status},
    actor_ref="ci-followup",
   )
   return {"claimed":True,"status":"ci_dispatch_permission_blocked",
    "run_id":item.run_id,"pr_number":item.pr_number,
    "candidate_commit":item.candidate_commit}
  store.record_tool_usage(
   run_id=item.run_id,tool_family="github",operation="dispatch_ci",
   metadata={"pr":item.pr_number,"head_sha":item.candidate_commit,"workflow":"validate.yml","ref":item.branch},
  )
  store.record_audit_event(
   run_id=item.run_id,event_type="ci.same_repo_dispatched",
   payload={"pr":item.pr_number,"candidate_commit":item.candidate_commit,"workflow":"validate.yml","ref":item.branch},
   actor_ref="ci-followup",
  )
  return {"claimed":True,"status":"ci_triggered","run_id":item.run_id,"pr_number":item.pr_number,"ci_state":decision.ci_state.value}
 if decision.action.value=="preview_ready":
  try:_assert_project_followup(item)
  except ProjectFollowupPaused as exc:return _project_followup_waiting(item,exc)
  quality=evaluate_quality_gate(evals=(EvalResult("github_ci",True,required=True),))
  if not quality.passed:raise RuntimeError("quality gate did not pass after successful CI")
  store.record_evaluation(run_id=item.run_id,eval_type="quality_gate",status="success",baseline_ref=item.candidate_commit,result={"passed":True,"reasons":list(quality.reasons),"source":"github_ci"})
  store.record_audit_event(run_id=item.run_id,event_type="quality_gate.passed",payload={"candidate_commit":item.candidate_commit,"reasons":list(quality.reasons)},actor_ref="ci-followup")
  ci_evidence_source=getattr(github,"last_ci_evidence_source",None)
  if ci_evidence_source not in {"github_checks","github_actions_statuses"}:
   ci_evidence_source="github_checks"
  SupabaseTraceabilityStore().record_delivery_evidence(
   run_id=item.run_id,evidence_type="github_ci",status="passed",evidence_ref=item.candidate_commit,
   metadata={"source":ci_evidence_source,"pr_number":item.pr_number}
  )
  routed=SupabaseSpecialistLaneQueue().enqueue(item.run_id)
  status=str(routed.get("status") or "specialist_review_pending")
 return {"claimed":True,"status":status,"run_id":item.run_id,"pr_number":item.pr_number,"ci_state":decision.ci_state.value,
  "ci_repair_result":ci_repair_result}

def run_specialist_once(role:str,worker_id:str)->dict:
 queue=SupabaseSpecialistLaneQueue()
 item=queue.claim(role,worker_id)
 if item is None:return {"claimed":False,"status":"empty","role":role}
 try:_assert_project_followup(item)
 except ProjectFollowupPaused as exc:return {"claimed":True,"status":("project_execution_epoch_revoked" if isinstance(exc,ProjectFollowupRevoked) else "project_control_waiting"),
                                     "run_id":item.run_id,"job_id":item.job_id}
 github=GitHubRestAdapter(repository=item.repository)
 result=evaluate_specialist_lane(item,github)
 try:_assert_project_followup(item)
 except ProjectFollowupPaused as exc:return {"claimed":True,"status":("project_execution_epoch_revoked" if isinstance(exc,ProjectFollowupRevoked) else "project_control_waiting"),
                                     "run_id":item.run_id,"job_id":item.job_id}
 completed=queue.complete(item,status=result.status,findings=list(result.findings),evidence=result.evidence)
 # Traceability, DoD, review, repair, status and audit share one SQL commit:
 # no second write can be lost after Pause or an HTTP timeout.
 return {"claimed":True,"role":role,"job_id":item.job_id,"run_id":item.run_id,"status":result.status,
  "run_status":completed.get("run_status"),"findings":list(result.findings),
  "repair":completed.get("repair"),"repair_recheck":completed.get("repair_recheck"),
  "traceability":completed.get("traceability")}

def _assess_release_policy(*,run_id:str,candidate_commit:str,changed_files:tuple[str,...],risk:dict,late_reassessment=None)->tuple[object,dict]:
 policy_store=SupabaseReleasePolicyStore()
 facts=policy_store.facts(run_id)
 if late_reassessment is not None:
  dod=facts.get("definition_of_done")
  if (not isinstance(dod,dict) or dod.get("definition_id")!=late_reassessment.definition_id
      or dod.get("version")!=late_reassessment.definition_version):
   raise RuntimeError("Definition of Done changed during late release reassessment")
 health=SupabaseOperationalHealthReader().read()
 assessment=build_release_assessment(
  policy=load_default_release_policy(),
  candidate_commit=candidate_commit,
  changed_files=changed_files,
  risk=risk,
  facts=facts,
  unknown_paid_cost=health.unknown_cost_events>0,
  known_cost=health.known_cost,
 )
 recorded=policy_store.record(run_id=run_id,assessment=assessment)
 return assessment,recorded

def _require_current_preview_base(github:GitHubRestAdapter,pr)->dict:
 # A moved preview base is rejected unless every new byte has already been
 # present and tested at the exact candidate HEAD, with bounded Git evidence.
 return verify_preview_base_compatibility(github,pr)

def _external_backend_preview_wait(item)->dict|None:
 # The next scheduled window checks a prior exact-SHA HTTP 503 with a cheap,
 # unauthenticated GET, not with a fresh deployment or a paid model.
 # A successful probe is only permission to RE-RUN browser E2E, never release.
 state=SupabasePreviewBackendWaitReader().check(
  run_id=item.run_id,candidate_commit=item.candidate_commit)
 if state is None or not state.waiting:
  return None
 return {"claimed":False,"status":"waiting_external_backend",
  "run_id":item.run_id,"candidate_commit":item.candidate_commit,
  "pr_number":item.pr_number,"preview_required":True,
  "browser_verified":False,"release_authorized":False,
  "reason":state.reason}


def run_preview_probe_once()->dict:
 # Prepare browser dependencies for this EXACT run+SHA, not just any Preview.
 # The advisory cursor advances here only, never twice within the workflow.
 item,waiting=_next_authorized_preview_with_cursor(
  SupabasePreviewFollowupQueue(include_late_reassessment=True),SupabaseFollowupFairCursor())
 if waiting:return {**waiting,"claimed":False,"preview_required":False}
 if item is None:return {"claimed":False,"status":"empty","preview_required":False}
 receipt={"run_id":item.run_id,"candidate_commit":item.candidate_commit}
 late=getattr(item,"late_reassessment",None)
 github=GitHubRestAdapter(repository=item.repository)
 pr=github.get_pull_request(item.pr_number)
 if getattr(pr,"state","open")!="open" or getattr(pr,"merged",False):
  if getattr(pr,"merged",False):
   return {"claimed":False,"status":"merged_pr_requires_release_observation",
    "pr_number":item.pr_number,"preview_required":False,**receipt}
  if pr.head_sha!=item.candidate_commit:
   raise RuntimeError("closed PR head does not match durable candidate")
  return {"claimed":True,"status":"reconcile_closed_pr",
   "pr_number":item.pr_number,"preview_required":False,**receipt}
 if pr.head_sha!=item.candidate_commit:raise RuntimeError("GitHub PR head no longer matches preview candidate")
 _require_current_preview_base(github,pr)
 changed_files=github.get_pull_request_files(item.pr_number)
 applicability=evaluate_preview_applicability(manifest=item.manifest,changed_files=changed_files)
 if late is not None:
  if not applicability.required:raise RuntimeError("late release requires original Preview policy")
  require_existing_late_preview(item,github,pr)
 if not applicability.required:
  return {"claimed":True,"status":"ready","preview_required":False,
   "reason":applicability.reason,**receipt}
 try:
  project_cfg=resolve_project_vercel_preview_config(repository=item.repository,manifest=item.manifest)
 except ValueError as exc:
  return {"claimed":True,"status":"blocked","preview_required":True,
   "error":str(exc),**receipt}
 wait=_external_backend_preview_wait(item)
 if wait:return wait
 return {"claimed":True,"status":"ready","preview_required":True,
  "preview_mode":project_cfg.mode,**receipt}


def run_preview_once(*,expected_run_id:str|None=None,expected_candidate_sha:str|None=None)->dict:
 # CI/Preview handoff: bind execution to the run and candidate observed by
 # the earlier browser-readiness probe. A changed queue can never deploy
 # a different PR with the prepared browser environment.
 pinned=(expected_run_id is not None or expected_candidate_sha is not None)
 if pinned:
  if (not isinstance(expected_run_id,str) or
      not isinstance(expected_candidate_sha,str) or
      not re.fullmatch(r"[0-9a-f]{40}",expected_candidate_sha)):
   raise ValueError("invalid pinned Preview handoff")
  try:canonical=str(uuid.UUID(expected_run_id))
  except ValueError:raise ValueError("invalid pinned Preview run ID") from None
  if canonical!=expected_run_id:raise ValueError("noncanonical pinned Preview run ID")
  item=SupabasePreviewFollowupQueue(include_late_reassessment=True).next_pending(required_run_id=expected_run_id)
  if item is None:
   return {"claimed":False,"status":"preview_candidate_unavailable",
    "run_id":expected_run_id}
  if item.run_id!=expected_run_id or item.candidate_commit!=expected_candidate_sha:
   raise RuntimeError("Preview probe candidate changed before execution")
  try:_assert_project_followup(item)
  except ProjectFollowupPaused as exc:return _project_followup_waiting(item,exc)
 else:
  item,waiting=_next_authorized_preview_with_cursor(
   SupabasePreviewFollowupQueue(include_late_reassessment=True),SupabaseFollowupFairCursor())
  if waiting:return waiting
  if item is None:return {"claimed":False,"status":"empty"}
 late=getattr(item,"late_reassessment",None)
 github=GitHubRestAdapter(repository=item.repository)
 pr=github.get_pull_request(item.pr_number)
 if late is not None and (getattr(pr,"state","open")!="open" or getattr(pr,"merged",False)):
  raise RuntimeError("late release PR no longer open")
 if getattr(pr,"state","open")!="open" or getattr(pr,"merged",False):
  if getattr(pr,"merged",False):
   return {"claimed":False,"status":"merged_pr_requires_release_observation",
    "run_id":item.run_id,"pr_number":item.pr_number}
  if pr.head_sha!=item.candidate_commit:
   raise RuntimeError("closed PR head does not match durable candidate")
  result=SupabaseDeliveryStore().reconcile_closed_preview_candidate(
   item.run_id,candidate_commit=item.candidate_commit,
   pr_number=item.pr_number,github_state="closed",github_merged=False)
  return {"claimed":True,"status":"superseded","run_id":item.run_id,
   "pr_number":item.pr_number,"change_set_status":result["change_set_status"],
   "idempotent":result.get("idempotent",False)}
 issue=github.get_issue(item.issue_number)
 if pr.head_sha!=item.candidate_commit:raise RuntimeError("GitHub PR head no longer matches preview candidate")
 base_evidence=_require_current_preview_base(github,pr)
 changed_files=github.get_pull_request_files(item.pr_number)
 applicability=evaluate_preview_applicability(manifest=item.manifest,changed_files=changed_files)
 from .product_experience import experience_applicability, experience_from_team_plan, validate_objective_browser_report
 try:
  team_plan=getattr(item,"experience_team_plan",None)
  experience=(experience_from_team_plan(team_plan,changed_files) if team_plan is not None
   else experience_applicability(item.manifest,changed_files))
 except ValueError as exc:
  return {"claimed":True,"status":"experience_contract_blocked","run_id":item.run_id,"pr_number":item.pr_number,"reason":str(exc)}
 if experience.required and not applicability.required:
  return {"claimed":True,"status":"experience_preview_required","run_id":item.run_id,"pr_number":item.pr_number,"reason":"UI work requires a real Preview; non-UI Preview exception cannot waive visual QA"}

 try:_assert_project_followup(item)
 except ProjectFollowupPaused as exc:return _project_followup_waiting(item,exc)
 store=SupabaseDeliveryStore()
 if base_evidence:
  store.record_audit_event(
   run_id=item.run_id,event_type="preview.compatible_base_advance",
   payload=base_evidence,actor_ref="preview-followup",
  )
 loop=AutonomousGitHubLoop(github,store)
 session=GitHubWorkSession(issue,item.branch,item.run_id,"","",pr)
 if late is not None:
  if not applicability.required:raise RuntimeError("late release requires original Preview policy")
  require_existing_late_preview(item,github,pr)
 if not applicability.required:
  assessment,recorded=_assess_release_policy(
   run_id=item.run_id,candidate_commit=item.candidate_commit,changed_files=changed_files,
   risk=getattr(item,"risk",{}) or {},
  )
  if assessment.decision.blocked:
   return {"claimed":True,"status":"release_policy_blocked","run_id":item.run_id,"pr_number":item.pr_number,
    "preview_required":False,"reason":applicability.reason,"policy_reasons":list(assessment.decision.reasons)}
  refreshed_pr=github.get_pull_request(item.pr_number)
  if (getattr(refreshed_pr,"merged",False)
      or getattr(refreshed_pr,"state","open")!="open"
      or refreshed_pr.head_sha!=item.candidate_commit):
   raise RuntimeError("GitHub PR identity changed before non-Preview release readiness")
  _require_current_preview_base(github,refreshed_pr)
  try:_assert_project_followup(item)
  except ProjectFollowupPaused as exc:return _project_followup_waiting(item,exc)
  status=loop.finalize_preview_not_required(session,reason=applicability.reason,changed_files=changed_files)
  return {"claimed":True,"status":status,"run_id":item.run_id,"pr_number":item.pr_number,
   "preview_required":False,"reason":applicability.reason,"release_report_id":recorded.get("report_id")}
 try:
  project_cfg=resolve_project_vercel_preview_config(repository=item.repository,manifest=item.manifest)
 except ValueError as exc:
  return {"claimed":False,"status":"blocked","run_id":item.run_id,"error":str(exc)}
 if experience.required and os.getenv("FACTORY_VISUAL_REVIEW_QUEUE_ENABLED")=="true" and project_cfg.mode!="github":
  return {"claimed":True,"status":"experience_visual_preview_reuse_required","run_id":item.run_id,
   "candidate_commit":item.candidate_commit,"release_authorized":False}
 readiness=verified_preview_readiness(project_cfg.mode)
 if not readiness.ready:return {"claimed":False,"status":"blocked","run_id":item.run_id,"missing":list(readiness.missing),"preview_mode":project_cfg.mode}
 wait=_external_backend_preview_wait(item)
 if wait:return wait
 if late is not None and project_cfg.mode!="github":
  raise RuntimeError("late release cannot create a deployment")
 if project_cfg.mode=="github":
  # Opt-in, server-side promotion only. A missing policy retains the existing
  # read-only discovery path, never implicitly authorizing a Git ref write.
  try:
   if late is not None:
    # Do not create or advance any ref during a same-SHA reassessment.
    require_existing_late_preview(item,github,pr)
   else:
    promotion=promote_preview_candidate(
     item=item,github=github,
     check_epoch=lambda: _assert_project_followup(item),
     audit=lambda event,payload: store.record_audit_event(
      run_id=item.run_id,event_type=event,payload=payload,actor_ref="preview-followup",
     ),
    )
  except ProjectFollowupPaused as exc:
   return _project_followup_waiting(item,exc)
  except PreviewPromotionBlocked as exc:
   store.record_audit_event(
    run_id=item.run_id,event_type="preview.promotion_blocked",
    payload={"candidate_commit":item.candidate_commit,"reason":exc.reason,
             "pr_number":item.pr_number},actor_ref="preview-followup",
   )
   return {"claimed":True,"status":"preview_promotion_blocked",
    "run_id":item.run_id,"pr_number":item.pr_number,"preview_required":True,
    "reason":exc.reason}
  provider=GitHubVercelPreviewAdapter(github_vercel_config_from_env(item.repository,pull_request_number=item.pr_number))
 else:
  vercel_cfg=VercelPreviewConfig(token=os.environ["VERCEL_TOKEN"],team_id=project_cfg.team_id or "",project_name=project_cfg.project_name or "",github_org=project_cfg.github_org,github_repo=project_cfg.github_repo)
  provider=VercelPreviewAdapter(vercel_cfg)
 deployment=DurablePreviewAdapter(provider,SupabaseDeploymentEvidenceStore(),run_id=item.run_id)
 preview_policy=item.manifest.get("preview") if isinstance(item.manifest,dict) else None
 preview_policy=preview_policy if isinstance(preview_policy,dict) else {}
 expected_text=preview_policy.get("expected_text")
 if expected_text is None:
  expected_text=getattr(item,"project_name",None) or str(item.project_key).replace("-"," ").title()
 # A Vercel SSO page is not the app: require its actual project-owned marker.
 if (type(expected_text) is not str or not 1<=len(expected_text.strip())<=120
     or "\n" in expected_text or "\r" in expected_text):
  raise RuntimeError("preview requires a bounded first-party application marker")
 browser=CommandBrowserEvidenceAdapter(CommandBrowserEvidenceConfig.from_env(),
  expected_text=expected_text.strip(),**({"experience_required":True} if experience.required else {}))
 request=DeploymentRequest(item.project_key,ReleaseEnvironment.PREVIEW,item.candidate_commit,EvidenceBundle(item.candidate_commit,item.candidate_commit,"success",metadata={"quality_gate_passed":True,"source":"durable_quality_gate"}))
 try:
  try:_assert_project_followup(item)
  except ProjectFollowupPaused as exc:return _project_followup_waiting(item,exc)
  verified=VerifiedPreviewCoordinator().execute(run_id=item.run_id,request=request,deployment_adapter=deployment,browser_adapter=browser,evidence_recorder=BrowserEvidenceRecorder(store,candidate_commit=item.candidate_commit))
 except TimeoutError as exc:
  if project_cfg.mode!="github" or "not discoverable for the candidate commit" not in str(exc):
   raise
  # A Vercel Git integration can take longer than one bounded polling window.
  # Keep preview_ready, record the exact SHA, and avoid an unverified release.
  store.record_audit_event(
   run_id=item.run_id,event_type="preview.deployment_pending",
   payload={"candidate_commit":item.candidate_commit,"pr_number":item.pr_number,
            "preview_required":True},
   actor_ref="preview-followup",
  )
  return {"claimed":True,"status":"preview_deployment_pending","run_id":item.run_id,
   "pr_number":item.pr_number,"preview_required":True}
 except PreviewDeferred as exc:
  store.record_resource_limit_signal(
   provider="vercel",resource_key="team",metric_key="deployments_daily",
   quality="provider_blocked",source="preview-runtime-signal",unit="deployments",window_key="rolling_24h",
   metadata={"repository":item.repository,"candidate_commit":item.candidate_commit,"deployment_ref":exc.deployment.deployment_ref},
  )
  store.record_audit_event(
   run_id=item.run_id,event_type="preview.deferred",
   payload={"candidate_commit":item.candidate_commit,"status":exc.deployment.status,"deployment_ref":exc.deployment.deployment_ref,"retry_after_hours":24},
   actor_ref="preview-followup",
  )
  return {"claimed":True,"status":exc.deployment.status,"run_id":item.run_id,"pr_number":item.pr_number,
   "preview_required":True,"deployment_ref":exc.deployment.deployment_ref,"retry_after_hours":24}
 except PreviewExternalBackendUnavailable as exc:
  # Browser failure and exact URL are already durably recorded. The run
  # remains preview_ready for an environment-only retry; code and CI are not
  # repeated, no human release is granted and no Product Stage is replayed.
  store.record_audit_event(
   run_id=item.run_id,event_type="preview.backend_unavailable.waiting_configuration",
   payload={"candidate_commit":item.candidate_commit,"pr_number":item.pr_number,
            "preview_url":exc.preview_url,"browser_verified":False,
            "release_authorized":False},
   actor_ref="preview-followup",
  )
  return {"claimed":True,"status":"waiting_external_backend",
   "run_id":item.run_id,"pr_number":item.pr_number,
   "candidate_commit":item.candidate_commit,"preview_required":True,
   "browser_verified":False,"release_authorized":False,
   "reason":"http_503_session_backend"}
 except ValueError as exc:
  if str(exc)=="preview requires successful browser/e2e evidence" and late is None:
   store.fail_preview(item.run_id,candidate_commit=item.candidate_commit,reason=str(exc))
  raise
 # A successful browser check does not authorize release if the PR or
 # its base moved while the deployment was being verified.
 refreshed_pr=github.get_pull_request(item.pr_number)
 if (getattr(refreshed_pr,"merged",False)
     or getattr(refreshed_pr,"state","open")!="open"
     or refreshed_pr.head_sha!=item.candidate_commit):
  raise RuntimeError("GitHub PR identity changed during verified Preview")
 _require_current_preview_base(github,refreshed_pr)
 if late is not None:
  if verified.deployment.preview_url!=late.preview_url:
   raise RuntimeError("late release Preview origin changed")
  require_existing_late_preview(item,github,refreshed_pr)
  SupabasePreviewFollowupQueue(include_late_reassessment=True).require_current_late_reassessment(item)
 store.record_resource_limit_signal(
  provider="vercel",resource_key="team",metric_key="deployments_daily",
  quality="unknown",source="preview-runtime-recovered",unit="deployments",window_key="rolling_24h",
  metadata={"repository":item.repository,"candidate_commit":item.candidate_commit,"deployment_ref":verified.deployment.deployment_ref},
 )
 try:_assert_project_followup(item)
 except ProjectFollowupPaused as exc:return _project_followup_waiting(item,exc)
 trace=SupabaseTraceabilityStore()
 trace.record_delivery_evidence(
  run_id=item.run_id,evidence_type="preview",status="passed",evidence_ref=verified.deployment.deployment_ref,
  metadata={"candidate_commit":item.candidate_commit}
 )
 trace.record_delivery_evidence(
  run_id=item.run_id,evidence_type="browser_evidence",status="passed",evidence_ref=verified.deployment.deployment_ref,
  metadata={"candidate_commit":item.candidate_commit}
 )
 if experience.required:
  report=verified.browser_evidence.experience_report
  ok,reason=validate_objective_browser_report(report)
  if not ok:
   store.record_audit_event(run_id=item.run_id,event_type="preview.experience_blocked",actor_ref="preview-followup",
    payload={"candidate_commit":item.candidate_commit,"contract_digest":experience.contract_digest,"reason":reason})
   return {"claimed":True,"status":"experience_browser_blocked","run_id":item.run_id,"pr_number":item.pr_number,"reason":reason}
  payload={"candidate_commit":item.candidate_commit,"contract_digest":experience.contract_digest,
   "deployment_ref":verified.deployment.deployment_ref,"report":report}
  store.record_evaluation(run_id=item.run_id,eval_type="experience_browser",status="success",
   baseline_ref=item.candidate_commit,result=payload)
  trace.record_delivery_evidence(run_id=item.run_id,evidence_type="experience_browser",status="passed",
   evidence_ref=verified.deployment.deployment_ref,metadata=payload)
  # The new lane is deliberately inert until its SQL, trusted fixture
  # authorization and runtime activation are reviewed. Existing UI gates
  # remain fail-closed even if the optional runtime is not configured.
  if os.getenv("FACTORY_VISUAL_REVIEW_QUEUE_ENABLED")!="true":
   return {"claimed":True,"status":"experience_visual_review_pending","run_id":item.run_id,
    "pr_number":item.pr_number,"candidate_commit":item.candidate_commit,
    "reason":"objective_browser_checks_passed_visual_review_pending"}
  from .experience_visual_review import ReviewIdentity, ReviewBlocked
  from .visual_review_queue import SupabaseVisualReviewQueue,VisualJob
  from .visual_review_runtime import run_configured_visual_review
  try:
   identity=ReviewIdentity(item.project_id,item.request_id,item.run_id,item.change_set_id,
    item.candidate_commit,experience.contract_digest,verified.deployment.deployment_ref,item.execution_generation)
   visual_queue=SupabaseVisualReviewQueue()
   admission=visual_queue.enqueue(identity,verified.deployment.preview_url)
   if admission["status"]=="queued" or admission["status"]=="claimed":
    # Exact deployment, durable attempt and separate fixture permission are
    # mandatory. No configured fixture means no credential read/model call.
    def verify_visual_candidate():
     current=github.get_pull_request(item.pr_number)
     if (getattr(current,"merged",False) or getattr(current,"state","open")!="open"
         or current.head_sha!=item.candidate_commit or current.head_ref!=item.branch):
      raise ReviewBlocked("visual_review_candidate_changed")
     _assert_project_followup(item)
    visual_result=run_configured_visual_review(VisualJob.from_response(admission),visual_queue,
      verify_candidate=verify_visual_candidate)
    if visual_result.get("status")=="passed":
     admission=visual_queue.enqueue(identity,verified.deployment.preview_url)
    else:
     return {"claimed":True,"status":"experience_"+str(visual_result.get("status") or "visual_review_pending"),
      "run_id":item.run_id,"candidate_commit":item.candidate_commit,"pr_number":item.pr_number,
      "visual_review_job_id":admission["job_id"],"release_authorized":False}
   if admission["status"]!="passed":
    return {"claimed":True,"status":"experience_visual_"+admission["status"],"run_id":item.run_id,
     "candidate_commit":item.candidate_commit,"pr_number":item.pr_number,"visual_review_job_id":admission["job_id"],
     "release_authorized":False}
   # Release remains a separate policy decision and human merge. Recheck
   # live PR identity after potentially lengthy visual review.
   refreshed_pr=github.get_pull_request(item.pr_number)
   if (getattr(refreshed_pr,"merged",False) or getattr(refreshed_pr,"state","open")!="open"
       or refreshed_pr.head_sha!=item.candidate_commit):
    raise ReviewBlocked("visual_review_candidate_changed")
   _require_current_preview_base(github,refreshed_pr)
   _assert_project_followup(item)
  except ProjectFollowupPaused as exc:return _project_followup_waiting(item,exc)
  except (ReviewBlocked,RuntimeError,ValueError,PermissionError):
   return {"claimed":True,"status":"experience_visual_gate_blocked","run_id":item.run_id,
    "candidate_commit":item.candidate_commit,"pr_number":item.pr_number,"release_authorized":False}
 if late is not None:
  store.record_audit_event(run_id=item.run_id,event_type="release.policy.late_evidence_reassessment",
   payload=late.audit_payload(),actor_ref="preview-followup")
 assessment,recorded=_assess_release_policy(
  run_id=item.run_id,candidate_commit=item.candidate_commit,changed_files=changed_files,
  risk=getattr(item,"risk",{}) or {},
  **({"late_reassessment":late} if late is not None else {}),
 )
 if assessment.decision.blocked:
  return {"claimed":True,"status":"release_policy_blocked","run_id":item.run_id,"pr_number":item.pr_number,
   "preview_required":True,"preview_url":verified.deployment.preview_url,"deployment_ref":verified.deployment.deployment_ref,
   "policy_reasons":list(assessment.decision.reasons)}
 try:_assert_project_followup(item)
 except ProjectFollowupPaused as exc:return _project_followup_waiting(item,exc)
 if late is not None:require_existing_late_preview(item,github,github.get_pull_request(item.pr_number))
 status=loop.finalize_verified_preview(session,verified)
 return {"claimed":True,"status":status,"run_id":item.run_id,"pr_number":item.pr_number,
  "preview_required":True,"preview_url":verified.deployment.preview_url,"deployment_ref":verified.deployment.deployment_ref,
  "release_report_id":recorded.get("report_id")}

def run_release_once(*,exclude_run_ids:tuple[str,...]=(),offset:int=0)->dict:
 queue=SupabaseReleaseFollowupQueue()
 item=(queue.next_pending(exclude_run_ids=exclude_run_ids,offset=offset) if offset
       else queue.next_pending(exclude_run_ids=exclude_run_ids) if exclude_run_ids
       else queue.next_pending())
 if item is None:return {"claimed":False,"status":"empty"}
 try:_assert_project_followup(item,human_merge_observation=True)
 except ProjectFollowupPaused as exc:return _project_followup_waiting(item,exc)
 github=GitHubRestAdapter(repository=item.repository)
 pr=github.get_pull_request(item.pr_number)
 if pr.head_sha!=item.candidate_commit:
  return {"claimed":True,"status":"candidate_drift_blocked",
   "run_id":item.run_id,"pr_number":item.pr_number,
   "recorded_candidate_commit":item.candidate_commit,
   "observed_pr_head":pr.head_sha,"requires":"atomic_candidate_reconciliation"}
 if str(getattr(pr,"base_ref",None) or "").startswith("preview/"):
  if item.merge_sha or item.release_source!="delivery":
   raise RuntimeError("nonproduction merge cannot use a production Console release receipt")
  # The runtime may OBSERVE a nonproduction merge performed elsewhere.
  # It must never merge, mark human_release, or promote production.
  if not getattr(pr,"merged",False):
   return {"claimed":True,"status":"awaiting_nonproduction_merge",
    "run_id":item.run_id,"pr_number":item.pr_number}
  receipt=verify_nonproduction_preview_merge(github,item,pr)
  if receipt is None:
   return {"claimed":True,"status":"wait_preview_merge_deployment",
    "run_id":item.run_id,"pr_number":item.pr_number}
  # Prevent TOCTOU: re-read the same PR identity after external status reads.
  checked=github.get_pull_request(item.pr_number)
  if (not checked.merged or checked.head_sha!=item.candidate_commit
      or checked.merge_commit_sha!=receipt["merge_sha"]
      or checked.base_ref!=receipt["base_ref"]
      or checked.head_ref!=item.branch
      or checked.head_repository!=item.repository):
   raise RuntimeError("nonproduction PR identity changed during observation")
  store=SupabaseDeliveryStore()
  postmerge=store.find_verified_nonproduction_browser_snapshot(
   project_id=item.project_id,repository=item.repository,merge_sha=receipt["merge_sha"])
  if postmerge is None:
   return {"claimed":True,"status":"wait_postmerge_browser_evidence",
    "run_id":item.run_id,"pr_number":item.pr_number}
  receipt={**receipt,
   "postmerge_browser_snapshot_id":postmerge["snapshot_id"],
   "postmerge_preview_url":postmerge["preview_url"],
   "verifier_run_id":str(postmerge["verifier_run_id"])}
  final_pr=github.get_pull_request(item.pr_number)
  if (not final_pr.merged or final_pr.merge_commit_sha!=receipt["merge_sha"]
      or final_pr.head_sha!=item.candidate_commit
      or final_pr.base_ref!=receipt["base_ref"]):
   raise RuntimeError("nonproduction PR identity changed after browser receipt")
  try:_assert_project_followup(item,human_merge_observation=True)
  except ProjectFollowupPaused as exc:return _project_followup_waiting(item,exc)
  result=store.observe_nonproduction_preview_merge(
   run_id=item.run_id,pr_number=item.pr_number,candidate_commit=item.candidate_commit,
   merge_sha=receipt["merge_sha"],base_ref=receipt["base_ref"],
   verified_evidence=receipt)
  return {"claimed":True,"status":"integrated_nonproduction",
   "run_id":item.run_id,"pr_number":item.pr_number,
   "merge_sha":receipt["merge_sha"],
   "release_completed":False,"integration":result}
 if getattr(pr,"base_ref",None) not in (None,"main"):
  return {"claimed":True,"status":"nonproduction_candidate_not_released","run_id":item.run_id,"pr_number":item.pr_number}
 # Reject a contradictory Console receipt before even probing the Control Plane.
 # Neither a migration nor a database credential can legitimize a wrong merge SHA.
 if item.merge_sha:
  if not pr.merged or not pr.merge_commit_sha:
   raise RuntimeError("released Console report points to a pull request that is not merged")
  if pr.merge_commit_sha!=item.merge_sha:
   raise RuntimeError("GitHub merge SHA does not match durable Console release report")
 # The versioned RPC is a read-only compatibility fence. Until its SQL
 # migration is applied, no human-release observation is allowed to mutate
 # a run/report without an outbox for repair after an interrupted handoff.
 SupabaseProjectReleaseReconciler().require_atomic_capability()
 try:_assert_project_followup(item,human_merge_observation=True)
 except ProjectFollowupPaused as exc:return _project_followup_waiting(item,exc)
 store=SupabaseDeliveryStore()
 if item.merge_sha:
  if not pr.merged or not pr.merge_commit_sha:
   raise RuntimeError("released Console report points to a pull request that is not merged")
  if pr.merge_commit_sha!=item.merge_sha:
   raise RuntimeError("GitHub merge SHA does not match durable Console release report")
  merged=store.finalize_console_human_release(
   item.run_id,candidate_commit=item.candidate_commit,merge_sha=item.merge_sha,
  )
  if item.issue_number is not None:
   github.close_issue(item.issue_number)
  merge_sha=item.merge_sha
 else:
  if item.issue_number is None:
   raise RuntimeError("legacy release followup requires GitHub issue binding")
  issue=github.get_issue(item.issue_number)
  loop=AutonomousGitHubLoop(github,store)
  session=GitHubWorkSession(issue,item.branch,item.run_id,"","",pr)
  merge_sha=loop.observe_manual_merge(session)
  if merge_sha is None:return {"claimed":True,"status":"awaiting_release","run_id":item.run_id,"pr_number":item.pr_number}
  merged={"status":"merged","idempotent":False}
 try:_assert_project_followup(item,human_merge_observation=True)
 except ProjectFollowupPaused as exc:return _project_followup_waiting(item,exc)
 SupabaseTraceabilityStore().record_delivery_evidence(
  run_id=item.run_id,evidence_type="human_release",status="passed",evidence_ref=merge_sha,
  metadata={"source":"observed_manual_merge","pr_number":item.pr_number}
 )
 SupabaseReleasePolicyStore().mark_released(item.run_id,merge_sha)
 project_state=SupabaseProjectReleaseReconciler().reconcile(
  project_id=item.project_id,run_id=item.run_id,merge_sha=merge_sha
 )
 change_set=SupabaseChangeSetStore().finalize_released_run(item.run_id,merge_sha)
 SupabaseAgentScheduler().release_scopes(item.run_id)
 return {"claimed":True,"status":"merged","run_id":item.run_id,"pr_number":item.pr_number,"merge_sha":merge_sha,"change_set":change_set,"project_state":project_state,"run":merged}

def run_bounded_deterministic_lane(mode:str,worker_id:str,max_items:int,role:str|None=None)->dict:
 # No new reservations or paid model calls: delegates to existing guarded workers.
 if mode in {"ci","release"}:
  cursor=SupabaseFollowupFairCursor()
  worker=run_ci_once if mode=="ci" else run_release_once
  return drain_fair_waiting_followups(
   lambda ignored,offset:worker(exclude_run_ids=ignored,offset=offset),
   lane=mode,cursor=cursor,max_items=max_items,
  )
 if mode=="change-set-integration":
  callback=lambda:run_change_set_integration_once(worker_id);key="change_set_id"
 elif mode=="specialist":
  if role not in {"security","qa","operations"}:raise ValueError("valid specialist role required")
  callback=lambda:run_specialist_once(role,worker_id);key="job_id"
 else:raise ValueError("batch not permitted for this lane")
 return drain_deterministic_lane(callback,max_items=max_items,identity=key)

def run_retry_once(source_run_id:str,reason:str)->dict:
 if not source_run_id.strip():raise ValueError("source run id is required")
 if not reason.strip():raise ValueError("retry reason is required")
 return SupabaseRuntimeQueue().retry_failed_run(source_run_id,reason)

def run_replan_once(source_run_id:str)->dict:
 if not source_run_id.strip():raise ValueError("source run id is required")
 profiles=SupabaseAgentScheduler().profiles()
 return SupabaseRuntimeQueue().rebuild_team_plan(source_run_id,profiles)

def run_replay_once(source_run_id:str,mode:str="offline")->dict:
 if not source_run_id.strip():raise ValueError("source run id is required")
 replay=SupabaseProvenanceStore().create_replay(source_run_id,mode)
 return {
  "status":replay.status,"replay_id":replay.replay_id,"source_run_id":replay.source_run_id,
  "mode":replay.mode,"effect":replay.effect,"model_calls_allowed":replay.model_calls_allowed,
  "snapshot_hash":replay.snapshot_hash,
 }

def run_alerts_once()->dict:
 readiness=github_alerts_readiness()
 if not readiness.ready:return {"status":"blocked","published":0,"updated":0,"resolved":0,"missing":list(readiness.missing)}
 policy=SupabasePrimaryCostPolicyReader().read()
 health=SupabaseOperationalHealthReader().read(budget=policy.budget_usd)
 liveness=SupabaseSchedulerLivenessReader().read()
 repository=os.environ["FACTORY_ALERTS_GITHUB_REPOSITORY"]
 github=GitHubRestAdapter(repository=repository)
 # Native heartbeat telemetry proves delivery, not successful workflow completion.
 # A read-only GitHub API failure is itself a warning; never silently resolve
 # the pipeline issue or prevent other alerts from being reconciled.
 try:
  native=GithubNativeScheduledRunReader(github).read()
  pipeline_alerts=evaluate_native_scheduler_health(native)
 except (RuntimeError, ValueError, OSError):
  from .operational_alerts import OperationalAlert
  pipeline_alerts=(OperationalAlert(
   "scheduler_pipeline","warning",
   "Native GitHub Actions workflow results could not be verified"
  ),)
 alerts=(*evaluate_operational_alerts(health),*evaluate_scheduler_liveness(liveness),*pipeline_alerts)
 adapter=GitHubIssueAlertAdapter(github)
 results=adapter.publish_many(alerts)
 resolved=adapter.resolve_inactive(active_codes={alert.code for alert in alerts},known_codes=OPERATIONAL_ALERT_CODES)
 return {
  "status":"ok",
  "published":sum(1 for result in results if result.created),
  "updated":sum(1 for result in results if result.updated),
  "resolved":len(resolved),
  "alerts":[{"code":result.code,"created":result.created,"updated":result.updated,"issue_number":result.issue_number} for result in results],
  "resolutions":[{"code":result.code,"issue_number":result.issue_number} for result in resolved],
 }

def require_dispatch_claim_readiness()->None:
 # The protected product-stage job authenticated Primary and exposes only a
 # bounded readiness signal, not API secrets, to the dispatcher.
 require_primary_runtime_enabled()
 if os.getenv("FACTORY_DISPATCH_PRIMARY_READY")!="true":
  raise PermissionError("dispatcher has no verified primary-auth readiness")
 # Ledger is checked before claiming; the Direct worker repeats its own check.
 require_paid_runtime_budget()

def allowed_dispatch_routes()->tuple[str,...]:
 # The Direct route may claim ONLY when authenticated in the protected job
 # and the real paid ledger permits it. Never pass model keys to dispatcher.
 enabled=[]
 try:
  require_dispatch_claim_readiness()
 except (RuntimeError,PermissionError,ValueError,InvalidOperation):
  pass
 else:
  enabled.append("direct")
 # Automatic Codex is intentionally ineligible without a separate WIF/token
 # preflight. Only the existing no-model manual handoff can be selected.
 # Until automatic/manual Codex claims are isolated in the Control Plane,
 # a protected auth-ready boolean alone is NOT sufficient to claim work.
 if (os.getenv("FACTORY_CODEX_ENABLED")=="true"
     and os.getenv("FACTORY_DISPATCH_CODEX_READY")=="true"
     and os.getenv("FACTORY_CODEX_COST_APPROVED")=="true"):
  enabled.append("codex")
 elif (os.getenv("FACTORY_CODEX_ENABLED")!="true"
       and os.getenv("FACTORY_CODEX_MANUAL_FALLBACK_ENABLED")=="true"
       and os.getenv("FACTORY_DISPATCH_MANUAL_CODEX_READY")=="true"):
  enabled.append("codex")
 return tuple(enabled)

def _matrix_assignment(assignment,*,run_id:str)->dict:
 """Convert only an exact atomic scheduling receipt into a workflow input."""
 if getattr(assignment,"run_id",None)!=run_id:
  raise RuntimeError("scheduler assignment changed the routed run")
 agent_key=getattr(assignment,"agent_key",None);role=getattr(assignment,"role",None)
 if any(not isinstance(value,str) or not value.strip() for value in (agent_key,role)):
  raise RuntimeError("scheduler assignment lacks worker identity")
 return {"run_id":run_id,"agent_key":agent_key,"role":role}

def run_dispatch_once(project_key:str|None=None,max_items:int=6)->dict:
 allowed_routes=allowed_dispatch_routes()
 if not allowed_routes:
  return {"claimed":False,"status":"blocked_executor_readiness",
   "routed":[],"scheduling":{"attempted":0,"assigned":0,"no_eligible_slot":False},
   "matrix":{"direct":[],"codex":[]}}
 dispatch=SupabaseBacklogDispatch();scheduler=SupabaseAgentScheduler();routed=[]
 matrix_required={"direct":[],"codex":[]}
 codex_mode="automatic" if os.getenv("FACTORY_CODEX_ENABLED")=="true" else ("manual" if "codex" in allowed_routes else None)
 scheduling={"attempted":0,"assigned":0,"no_eligible_slot":False}
 for _ in range(max(1,min(max_items,32))):
  decision=(dispatch.dispatch_next(project_key,allowed_routes=allowed_routes,codex_mode=codex_mode)
    if project_key else dispatch.dispatch_next_any(allowed_routes=allowed_routes,codex_mode=codex_mode))
  if decision is None:break
  if not isinstance(decision.run_id,str) or not decision.run_id.strip():
   raise RuntimeError("atomic dispatcher did not return a durable run ID")
  routed.append({"route":decision.execution.route.value,"run_id":decision.run_id,
   "human_gate_required":decision.execution.human_gate_required,
   "codex_level":decision.execution.codex.level})
  if decision.execution.route.value=="codex":
   if codex_mode=="manual":continue
   if codex_mode!="automatic":raise RuntimeError("Codex route requires explicit mode")
   if decision.execution.human_gate_required:continue
   scheduling["attempted"]+=1
   assignment=scheduler.schedule_eligible_codex(run_id=decision.run_id,project_key=project_key)
   if assignment is None:
    scheduling["no_eligible_slot"]=True
    break
   scheduling["assigned"]+=1
   matrix_required["codex"].append(_matrix_assignment(
    assignment,run_id=decision.run_id))
   continue
  if decision.execution.route.value!="direct":
   raise RuntimeError("unsupported dispatch execution route")
  if decision.execution.human_gate_required:
   # Atomic claim is awaiting_human: no agent reservation before approval.
   continue
  scheduling["attempted"]+=1
  try:
   assignment=scheduler.schedule_eligible_direct(
     run_id=decision.run_id,project_key=project_key)
  except RuntimeError as exc:
   if "no eligible agent slot" not in str(exc):raise
   scheduling["no_eligible_slot"]=True
   break
  if assignment is None:
   scheduling["no_eligible_slot"]=True
   break
  scheduling["assigned"]+=1
  matrix_required["direct"].append(_matrix_assignment(
   assignment,run_id=decision.run_id))
 if codex_mode=="automatic" and "codex" in allowed_routes and not scheduling["no_eligible_slot"]:
  for _ in range(max(1,min(max_items,32))):
   if sum(len(rows) for rows in matrix_required.values())>=max_items:break
   assignment=scheduler.schedule_eligible_codex(project_key=project_key)
   if assignment is None:break
   scheduling["attempted"]+=1
   scheduling["assigned"]+=1
   matrix_required["codex"].append(_matrix_assignment(
    assignment,run_id=assignment.run_id))
 # Resume Direct runs that became eligible after human approval or freed slots.
 # Never do this for Codex or without approved Primary/real budget readiness.
 resumed_direct=0
 if "direct" in allowed_routes and not scheduling["no_eligible_slot"]:
  for _ in range(max(1,min(max_items,32))):
   if sum(len(rows) for rows in matrix_required.values())>=max_items:break
   try:
    assignment=scheduler.schedule_eligible_direct(project_key=project_key)
   except RuntimeError as exc:
    if "no eligible agent slot" not in str(exc):raise
    scheduling["no_eligible_slot"]=True
    break
   if assignment is None:break
   scheduling["attempted"]+=1
   scheduling["assigned"]+=1
   resumed_direct+=1
   matrix_required["direct"].append(_matrix_assignment(
    assignment,run_id=assignment.run_id))
 controller=SupabaseAdaptiveConcurrencyController()
 matrix=(controller.work_matrix(max_items,required=matrix_required)
         if any(matrix_required.values()) else controller.work_matrix(max_items))
 out={"claimed":bool(routed),"status":"routed" if routed else ("scheduled_existing" if resumed_direct else "empty"),"routed":routed,"scheduling":scheduling,"resumed_direct":resumed_direct,"matrix":matrix}
 if routed:
  out.update(routed[0])
 return out


def run_release_state_settlement(max_items:int=4)->dict:
 # Repair ONLY already-human-merged, outbox-backed observations. This cannot
 # merge, dispatch CI, spend model budget or unpause any project.
 return SupabaseProjectReleaseReconciler().settle_pending(max_items=max_items)


def run_legacy_release_readiness_repair(max_items:int=4)->dict:
 # Historical human releases only; current SHA + report + audit verified by
 # a service-role-only selector; no new release, model or product-ready flag.
 return SupabaseProjectReleaseReconciler().repair_legacy_readiness(max_items=max_items)


def run_project_control_settlement()->dict:
    """Settle only already-quiescent projects; never change a running project."""
    from .project_control_settlement import SupabaseProjectControlSettlement
    return SupabaseProjectControlSettlement().settle_pending()

from .project_control_wake_outbox import ControlWakeOutbox
from .nonproduction_candidate_repin import repin_existing_projects,repin_one

def main()->int:
 p=argparse.ArgumentParser(prog="factory-runtime");p.add_argument("--worker-id",default=f"worker-{socket.gethostname()}");p.add_argument("--agent-key");p.add_argument("--run-id");p.add_argument("--mode",choices=("product","product-readiness-evidence","dispatch","agent-matrix","direct","codex","change-set-integration","recovery","project-control-settle","release-state-settle","legacy-release-readiness-repair","project-control-wake","journey-source-resolve","health","alerts","ci","specialist","release","preview","preview-probe","schedule-probe","backlog-audit","github-preflight","delivery-metrics","replay","replan","retry","reconcile-ci-candidate","reconcile-blocked-release-candidate","settle-security-repair","candidate-repin","admission-diagnose"),default="product");p.add_argument("--project-key");p.add_argument("--source-run-id");p.add_argument("--pr-number",type=int);p.add_argument("--expected-preview-sha");p.add_argument("--retry-reason");p.add_argument("--replay-mode",choices=("offline","shadow"),default="offline");p.add_argument("--specialist-role",choices=("security","qa","operations"));p.add_argument("--max-items",type=int,default=6);p.add_argument("--batch-items",type=int,default=1);p.add_argument("--max-attempts",type=int,default=3)
 args=p.parse_args()
 if args.mode=="journey-source-resolve":out=resolve_journey_sources(args.max_items)
 elif args.mode=="reconcile-ci-candidate":
  if not args.source_run_id or not args.pr_number:raise ValueError("--source-run-id and --pr-number required")
  out=reconcile_ci_candidate_once(expected_run_id=args.source_run_id,expected_pr_number=args.pr_number)
 elif args.mode=="reconcile-blocked-release-candidate":
  if not args.source_run_id or not args.pr_number:
   raise ValueError("--source-run-id and --pr-number required for blocked release reconciliation")
  out=reconcile_blocked_release_candidate(run_id=args.source_run_id,pr_number=args.pr_number)
 elif args.mode=="settle-security-repair":
  if not args.source_run_id or not args.pr_number:
   raise ValueError("--source-run-id and --pr-number required for verified security repair")
  out=settle_verified_security_repair(run_id=args.source_run_id,pr_number=args.pr_number)
 elif args.mode=="candidate-repin":out=(repin_one(args.project_key) if args.project_key else repin_existing_projects(max_projects=min(args.max_items,5)))
 elif args.mode=="health":out=run_health_once()
 elif args.mode=="admission-diagnose":
  if not args.project_key:raise ValueError("--project-key is required")
  out=SupabaseAdmissionReader().read(project_key=args.project_key,run_id=args.run_id)
 elif args.mode=="product-readiness-evidence":out=record_product_worker_readiness()
 elif args.mode=="github-preflight":out=run_project_github_preflight(args.project_key)
 elif args.mode=="schedule-probe":out=SupabaseScheduleProbe().probe()
 elif args.mode=="backlog-audit":out=SupabaseBacklogInventoryReader().read()
 elif args.mode=="delivery-metrics":
  if not args.source_run_id:raise ValueError("--source-run-id is required for delivery-metrics mode")
  out=SupabaseDeliveryMetricsReader().read(args.source_run_id).as_json()
 elif args.mode=="replay":
  if not args.source_run_id:raise ValueError("--source-run-id is required for replay mode")
  out=run_replay_once(args.source_run_id,args.replay_mode)
 elif args.mode=="replan":
  if not args.source_run_id:raise ValueError("--source-run-id is required for replan mode")
  out=run_replan_once(args.source_run_id)
 elif args.mode=="retry":
  if not args.source_run_id:raise ValueError("--source-run-id is required for retry mode")
  if not args.retry_reason:raise ValueError("--retry-reason is required for retry mode")
  out=run_retry_once(args.source_run_id,args.retry_reason)
 elif args.mode=="agent-matrix":out=SupabaseAgentScheduler().work_matrix(args.max_items)
 elif args.mode=="preview-probe":out=run_preview_probe_once()
 elif args.mode=="preview":out=run_preview_once(expected_run_id=args.run_id,expected_candidate_sha=args.expected_preview_sha)
 elif args.mode=="release":out=run_bounded_deterministic_lane("release",args.worker_id,args.batch_items)
 elif args.mode=="ci":out=run_bounded_deterministic_lane("ci",args.worker_id,args.batch_items)
 elif args.mode=="specialist":
  if not args.specialist_role:raise ValueError("--specialist-role is required for specialist mode")
  out=run_bounded_deterministic_lane("specialist",args.worker_id,args.batch_items,args.specialist_role)
 elif args.mode=="alerts":out=run_alerts_once()
 elif args.mode=="recovery":out=run_recovery_once(args.max_attempts)
 elif args.mode=="project-control-settle":out=run_project_control_settlement()
 elif args.mode=="release-state-settle":out=run_release_state_settlement(max_items=args.batch_items)
 elif args.mode=="legacy-release-readiness-repair":out=run_legacy_release_readiness_repair(max_items=args.batch_items)
 elif args.mode=="project-control-wake":out=ControlWakeOutbox().observe_one(owner=args.worker_id)
 elif args.mode=="direct":out=run_direct_once(args.worker_id,args.agent_key,args.run_id)
 elif args.mode=="codex":out=run_codex_once(args.worker_id,args.agent_key,args.run_id)
 elif args.mode=="change-set-integration":out=run_bounded_deterministic_lane("change-set-integration",args.worker_id,args.batch_items)
 elif args.mode=="dispatch":out=run_dispatch_once(args.project_key,args.max_items)
 else:out=run_product_once(args.worker_id)
 print(json.dumps(out))
 # Finish the bounded batch before surfacing failure; one blocked project
 # must never hide the next, but failed eligibility cannot silently green CI.
 if args.mode=="candidate-repin" and out.get("status")=="partial_failure":return 2
 return 0 if not out.get("error") else 2
if __name__=="__main__":raise SystemExit(main())

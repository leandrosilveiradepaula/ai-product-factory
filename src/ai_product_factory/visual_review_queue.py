"""Fenced visual queue adapter and one bounded, independent execution.

Only trusted Factory code can call this lane. No candidate-supplied credentials,
specification authority, model endpoint, image URL, or automatic merge.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
import json
import re
from typing import Callable, Protocol
from uuid import UUID

from .experience_visual_review import (
    ReviewBlocked, ReviewIdentity, ReviewSpecification, VisualReviewReceipt,
    evaluate_complete_visual_review, build_visual_repair_proposal, MAX_REVIEW_BATCHES,
)
from .supabase_delivery_store import SupabaseDeliveryStore


def _uuid(value):
    try:
        if isinstance(value,str) and str(UUID(value))==value:
            return value
    except ValueError:
        pass
    raise ReviewBlocked("visual_queue_identity_invalid")


@dataclass(frozen=True)
class VisualJob:
    job_id: str
    identity: ReviewIdentity
    team_plan_id: str
    preview_url: str

    @classmethod
    def from_response(cls, raw):
        if not isinstance(raw,dict) or raw.get("release_authorized") is not False:
            raise ReviewBlocked("visual_queue_receipt_invalid")
        v=raw.get("identity")
        if not isinstance(v,dict):
            raise ReviewBlocked("visual_queue_identity_missing")
        url=v.get("preview_url")
        if not isinstance(url,str) or not re.fullmatch(r"https://[a-z0-9][a-z0-9-]*\.vercel\.app/?",url):
            raise ReviewBlocked("visual_queue_preview_origin_invalid")
        identity=ReviewIdentity(**{k:val for k,val in v.items() if k not in ("team_plan_id","preview_url")})
        return cls(_uuid(raw.get("job_id")),identity,_uuid(v.get("team_plan_id")),url)


@dataclass(frozen=True)
class VisualClaim:
    job: VisualJob
    token: str
    repair_count: int

    @classmethod
    def from_response(cls,raw):
        n=raw.get("repair_count")
        if type(n) is not int or not 0<=n<=3:
            raise ReviewBlocked("visual_queue_repair_count_invalid")
        return cls(VisualJob.from_response(raw),_uuid(raw.get("claim_token")),n)


class SupabaseVisualReviewQueue:
    """Narrow server-side RPCs. Reuse the existing error-sanitized transport."""
    def __init__(self, *, rpc=None):
        self.rpc=rpc or SupabaseDeliveryStore()._rpc

    def recover_expired(self)->int:
        result=self.rpc("factory_recover_visual_review_v1",{})
        if type(result) is not int or result<0:
            raise ReviewBlocked("visual_recovery_receipt_invalid")
        return result

    def enqueue(self,identity:ReviewIdentity,preview_url:str)->dict:
        raw=self.rpc("factory_enqueue_visual_review_v1",{
            "p_run_id":identity.run_id,"p_sha":identity.candidate_commit,
            "p_contract":identity.contract_digest,"p_deployment":identity.deployment_ref})
        job=VisualJob.from_response(raw)
        if job.identity!=identity or job.preview_url.rstrip("/")!=preview_url.rstrip("/"):
            raise ReviewBlocked("visual_queue_admission_binding_mismatch")
        if raw.get("status") not in ("queued","claimed","evaluating","passed","repair_queued","blocked","exhausted","uncertain"):
            raise ReviewBlocked("visual_queue_status_invalid")
        if raw["status"]=="passed":
            receipt=raw.get("receipt")
            from dataclasses import asdict
            if (not isinstance(receipt,dict) or receipt.get("passed") is not True
                    or receipt.get("identity")!=asdict(identity)
                    or receipt.get("source")!="independent_visual_reviewer_v1"
                    or receipt.get("release_authorized") is not False
                    or not re.fullmatch(r"[a-f0-9]{64}",str(receipt.get("specification_digest") or ""))
                    or not re.fullmatch(r"resp_[A-Za-z0-9_-]{8,160}",str(receipt.get("provider_ref") or ""))):
                raise ReviewBlocked("visual_queue_pass_receipt_invalid")
        return raw

    def claim(self,job:VisualJob,worker_id:str)->VisualClaim|None:
        raw=self.rpc("factory_claim_visual_review_v1",{"p_job_id":job.job_id,"p_worker":worker_id})
        if raw is None:return None
        claim=VisualClaim.from_response(raw)
        if claim.job!=job:
            raise ReviewBlocked("visual_queue_claim_binding_mismatch")
        return claim

    def _transition(self,name,claim,extra,allowed):
        raw=self.rpc(name,{"p_job_id":claim.job.job_id,"p_token":claim.token,**extra})
        if (not isinstance(raw,dict) or raw.get("job_id")!=claim.job.job_id
                or raw.get("status") not in allowed or raw.get("release_authorized") is not False):
            raise ReviewBlocked("visual_queue_transition_receipt_invalid")
        return raw

    def start(self,claim,spec):
        return self._transition("factory_start_visual_review_v1",claim,{"p_spec_digest":spec.digest,"p_spec":asdict(spec)},("evaluating",))

    def checkpoint(self,claim):
        return self._transition("factory_checkpoint_visual_review_v1",claim,{},("claimed","evaluating"))

    def block(self,claim,reason):
        return self._transition("factory_block_visual_review_v1",claim,{"p_reason":reason},("blocked","uncertain"))

    def complete(self,claim,receipt,repair):
        return self._transition("factory_complete_visual_review_v1",claim,
            {"p_receipt":receipt.as_record(),"p_repair":repair},("passed","repair_queued","blocked","exhausted"))


class VisualFixture(Protocol):
    """Server-owned adapter with verified, non-sensitive fixture provenance.

    No implementation is inferred from a repository manifest or builder output.
    Provisioning and authorization are explicit preconditions, not passed by a
    model. capture() must use the exact deployment URL and trusted runner.
    """
    def specification(self,job:VisualJob)->ReviewSpecification: ...
    def authorize(self,identity:ReviewIdentity,spec_digest:str)->None: ...
    def capture(self,job:VisualJob,spec:ReviewSpecification,checkpoint:Callable)->tuple: ...
    def references(self,job:VisualJob,spec:ReviewSpecification,checkpoint:Callable,*,claim:VisualClaim)->tuple: ...


def execute_visual_job(*,job:VisualJob,worker_id:str,queue:SupabaseVisualReviewQueue,
                       fixture:VisualFixture,execute:Callable,admit_batches:Callable)->dict:
    """Single claim; a paid/ambiguous attempt is never automatically replayed.

    Validate the real fixture and all bytes before consuming the call token.
    The provider injected by the server must use the existing paid ledger.
    Lost completion responses are reconciled by reading the durable queue, not
    by re-executing the model. Do not log provider exceptions or image bytes.
    """
    spec=fixture.specification(job)
    if not isinstance(spec,ReviewSpecification):
        raise ReviewBlocked("visual_fixture_specification_unavailable")
    identity=job.identity
    if (identity.project_id,identity.request_id,identity.contract_digest)!=(spec.project_id,spec.request_id,spec.contract_digest):
        raise ReviewBlocked("visual_fixture_specification_binding_mismatch")
    fixture.authorize(identity,spec.digest)
    claim=queue.claim(job,worker_id)
    if claim is None:
        return {"claimed":False,"status":"visual_job_unavailable","release_authorized":False}
    def checkpoint():
        queue.checkpoint(claim)
        fixture.authorize(identity,spec.digest)
    started=False
    calls=0
    admitted=0
    try:
        checkpoint()
        captures=fixture.capture(job,spec,checkpoint)
        checkpoint()
        references=fixture.references(job,spec,checkpoint,claim=claim)
        checkpoint()
        def admit(count):
            nonlocal admitted
            if admitted or type(count) is not int or not 1<=count<=MAX_REVIEW_BATCHES:
                raise ReviewBlocked("visual_batch_admission_invalid")
            admit_batches(count)
            admitted=count
        def invoke(request):
            nonlocal started,calls
            if calls>=admitted:
                raise ReviewBlocked("visual_provider_invocation_ceiling")
            checkpoint()
            if not started:
                # This transaction precedes the first provider reservation.
                queue.start(claim,spec)
                started=True
            calls+=1
            return execute(request)
        receipt=evaluate_complete_visual_review(identity=identity,spec=spec,captures=captures,references=references,
            execute=invoke,authorize=fixture.authorize,checkpoint=checkpoint,admit_batches=admit)
        if calls!=admitted:
            raise ReviewBlocked("visual_batch_coverage_incomplete")
        repair=None
        if not receipt.passed and claim.repair_count<3:
            try:
                repair=build_visual_repair_proposal(receipt,spec,current_identity=identity,attempt=claim.repair_count)
            except ReviewBlocked:
                # Valid failure without a safe repair scope is terminal-blocked.
                repair=None
    except Exception as exc:
        # If a call began, the SQL store records uncertain even when the
        # provider reports a rejection. Never infer that no usage occurred.
        reason=("visual_evaluation_failed" if started else "visual_fixture_or_input_blocked")
        return {"claimed":True,**queue.block(claim,reason)}
    # Do not block/overwrite a possibly committed success if the response is
    # lost. The SQL receipt is immutable and complete() is idempotent.
    result=queue.complete(claim,receipt,repair)
    return {"claimed":True,**result}

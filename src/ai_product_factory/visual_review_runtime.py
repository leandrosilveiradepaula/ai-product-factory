"""Trusted, opt-in runtime for exact Preview visual jobs.

Fixture grants are server-owned, not files from the candidate. They attest an
isolated synthetic-data environment and explicit egress authorization; the
Factory never impersonates a production operator or provisions access itself.
"""
from __future__ import annotations

from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import time
from urllib.parse import quote

from .experience_visual_review import Capture, ReviewBlocked
from .visual_image_input import VisualImageInput, MAX_IMAGE_BYTES
from .visual_reference_store import SupabaseVisualReferenceStore, current_journey_candidate
from .visual_review_blueprint import build_review_specification
from .visual_review_queue import VisualJob, execute_visual_job
from .primary_cost_config import require_primary_cost_capacity
from .supabase_operational_health import SupabaseOperationalHealthReader
from .cost_policy import require_cost_ceiling
from .primary_provider_selection import selected_primary_provider
from .metered_provider import MeteredPrimaryProvider
from .openai_provider import OpenAIResponsesProvider
from .runtime_auth import RuntimeAuthResolver, AuthKind


def _read_private(directory:Path,name:str,limit:int)->bytes:
    """No symlink, broad permissions, candidate path, FIFO or unbounded read."""
    if not directory.is_absolute() or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,180}",name):
        raise ReviewBlocked("visual_fixture_private_path_invalid")
    allowed={0,os.geteuid()}
    try:
        dfd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            info=os.fstat(dfd)
            if info.st_uid not in allowed or stat.S_IMODE(info.st_mode)&0o077:
                raise ReviewBlocked("visual_fixture_directory_not_private")
            fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=dfd)
            try:
                info=os.fstat(fd)
                if (not stat.S_ISREG(info.st_mode) or info.st_uid not in allowed
                        or stat.S_IMODE(info.st_mode)&0o077 or not 0<info.st_size<=limit):
                    raise ReviewBlocked("visual_fixture_file_not_private")
                with os.fdopen(fd,"rb",closefd=False) as stream:
                    data=stream.read(limit+1)
                if len(data)!=info.st_size or len(data)>limit:
                    raise ReviewBlocked("visual_fixture_file_size_changed")
                return data
            finally:os.close(fd)
        finally:os.close(dfd)
    except FileNotFoundError as exc:
        raise ReviewBlocked("visual_fixture_grant_unavailable") from exc
    except OSError as exc:
        raise ReviewBlocked("visual_fixture_private_read_failed") from exc


def _read_json(directory,name,limit=96_000):
    try:return json.loads(_read_private(directory,name,limit))
    except (ValueError,UnicodeError) as exc:
        if isinstance(exc,ReviewBlocked):raise
        raise ReviewBlocked("visual_fixture_json_invalid") from exc


class TrustedPreviewVisualFixture:
    def __init__(self, *, directory:Path, job:VisualJob, verify_candidate, source=None, runner=None):
        self.directory=directory
        self.job=job
        self.verify_candidate=verify_candidate
        self.source=source or SupabaseVisualReferenceStore()
        self.runner=runner or subprocess.run
        self._spec=None

    def specification(self,job):
        if job!=self.job:
            raise ReviewBlocked("visual_fixture_job_mismatch")
        i=job.identity
        plan=self.source._json("/rest/v1/factory_execution_team_plans?select=id,project_id,plan"
            +"&id=eq."+quote(job.team_plan_id,safe="")+"&project_id=eq."+quote(i.project_id,safe="")+"&limit=2")
        journey=self.source._json("/rest/v1/factory_journeys?select=project_id,request_id,request_source,request_digest,request_snapshot,execution_generation,candidate_commit,state,preview_merge_sha,production_release_sha"
            +"&project_id=eq."+quote(i.project_id,safe="")+"&request_id=eq."+quote(i.request_id,safe="")+"&limit=2")
        if (not isinstance(plan,list) or len(plan)!=1 or not isinstance(plan[0],dict)
                or plan[0].get("id")!=job.team_plan_id or plan[0].get("project_id")!=i.project_id
                or not isinstance(journey,list) or len(journey)!=1 or not isinstance(journey[0],dict)
                or not current_journey_candidate(journey[0],i)):
            raise ReviewBlocked("visual_fixture_bound_plan_unavailable")
        self._spec=build_review_specification(identity=i,team_plan=plan[0]["plan"],journey=journey[0])
        return self._spec

    def _grant(self,identity,spec_digest):
        g=_read_json(self.directory,self.job.job_id+".json")
        if (not isinstance(g,dict) or set(g)!={"version","job_id","identity","specification_digest","preview_url",
                 "expires_at","fixture_data_only","provider_egress","fixture_marker","surfaces"}
                or type(g["version"]) is not int or g["version"]!=1 or g["job_id"]!=self.job.job_id
                or g["identity"]!=asdict(identity) or identity!=self.job.identity
                or g["specification_digest"]!=spec_digest or g["preview_url"]!=self.job.preview_url
                or type(g["expires_at"]) is not int or not time.time()<g["expires_at"]<=time.time()+7200
                or g["fixture_data_only"] is not True or g["provider_egress"]!="openai_responses"
                or not isinstance(g["fixture_marker"],str) or not 1<=len(g["fixture_marker"])<=160
                or not isinstance(g["surfaces"],list)):
            raise ReviewBlocked("visual_fixture_grant_unverified")
        if self._spec is None or self._spec.digest!=spec_digest:
            raise ReviewBlocked("visual_fixture_specification_changed")
        if len(g["surfaces"])!=len(self._spec.surfaces):
            raise ReviewBlocked("visual_fixture_grant_coverage_missing")
        for row,surface in zip(g["surfaces"],self._spec.surfaces):
            if (not isinstance(row,dict) or set(row)!={"key","state_marker","auth_marker","session_sha256"}
                    or row["key"]!=surface.key or not isinstance(row["state_marker"],str)
                    or not 1<=len(row["state_marker"])<=160):
                raise ReviewBlocked("visual_fixture_surface_grant_invalid")
            if surface.authenticated:
                if (not isinstance(row["auth_marker"],str) or not 1<=len(row["auth_marker"])<=160
                        or not isinstance(row["session_sha256"],str) or not re.fullmatch(r"[a-f0-9]{64}",row["session_sha256"])):
                    raise ReviewBlocked("visual_fixture_session_grant_invalid")
            elif row["auth_marker"] is not None or row["session_sha256"] is not None:
                raise ReviewBlocked("visual_fixture_public_state_has_session")
        return g

    def authorize(self,identity,spec_digest):
        self._grant(identity,spec_digest)
        self.verify_candidate()

    def capture(self,job,spec,checkpoint):
        g=self._grant(job.identity,spec.digest)
        checkpoint()
        entries=[]
        for row,surface in zip(g["surfaces"],spec.surfaces):
            session=None
            if surface.authenticated:
                # Dedicated isolated QA state, supplied only by the grant
                # issuer. Never read an operator's real session or cookies.
                data=_read_private(self.directory,job.job_id+"."+surface.key+".state.json",512_000)
                if hashlib.sha256(data).hexdigest()!=row["session_sha256"]:
                    raise ReviewBlocked("visual_fixture_session_digest_mismatch")
                try:session=json.loads(data)
                except (ValueError,UnicodeError) as exc:raise ReviewBlocked("visual_fixture_session_invalid") from exc
            entries.append({"surface":asdict(surface),"session":session,"state_marker":row["state_marker"],"auth_marker":row["auth_marker"]})
        script=Path(__file__).resolve().parents[2]/"scripts"/"capture_visual_review.mjs"
        if not script.is_file():
            raise ReviewBlocked("trusted_visual_capture_runner_unavailable")
        env={key:os.environ[key] for key in ("PATH","HOME","TMPDIR","LANG","LC_ALL","TZ",
              "PLAYWRIGHT_BROWSERS_PATH","FACTORY_BROWSER_EXECUTABLE_PATH","FACTORY_VERCEL_TRUSTED_OIDC_TOKEN")
             if key in os.environ}
        with tempfile.TemporaryDirectory(prefix="factory-visual-private-") as folder:
            root=Path(folder)
            payload=json.dumps({"preview_url":job.preview_url,"fixture_marker":g["fixture_marker"],
                                "surfaces":entries,"output_dir":folder}).encode()
            if len(payload)>2*1024*1024:
                raise ReviewBlocked("visual_fixture_input_too_large")
            try:
                result=self.runner(("node",str(script)),input=payload,env=env,stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE,timeout=360,check=False)
            except (OSError,subprocess.TimeoutExpired) as exc:
                raise ReviewBlocked("trusted_visual_capture_runner_failed") from exc
            if result.returncode!=0 or len(result.stdout)>96_000:
                raise ReviewBlocked("trusted_visual_capture_blocked")
            try: report=json.loads(result.stdout)
            except (ValueError,UnicodeError) as exc:raise ReviewBlocked("trusted_visual_capture_receipt_invalid") from exc
            rows=report.get("captures") if isinstance(report,dict) and report.get("status")=="success" else None
            if not isinstance(rows,list) or len(rows)!=2*len(spec.surfaces):
                raise ReviewBlocked("trusted_visual_capture_coverage_incomplete")
            from .product_experience import CHECKS
            captures=[]
            for n,row in enumerate(rows):
                if (not isinstance(row,dict) or row.get("filename")!="capture-"+str(n).zfill(3)+".png"
                        or not isinstance(row.get("checks"),dict) or set(row["checks"])!=set(CHECKS)
                        or not all(v is True for v in row["checks"].values())):
                    raise ReviewBlocked("trusted_visual_capture_receipt_invalid")
                png=_read_private(root,row["filename"],MAX_IMAGE_BYTES)
                image=VisualImageInput("image/png",row.get("screenshot_sha256"),png)
                captures.append(Capture(job.identity,spec.digest,row.get("surface_key"),tuple(row.get("viewport") or ()),
                    row.get("observed_route"),row.get("observed_state"),row.get("authenticated_fixture"),image))
            checkpoint()
            return tuple(captures)

    def references(self,job,spec,checkpoint,*,claim=None):
        return self.source.read(job.identity,spec,authorize=self.authorize,checkpoint=checkpoint,claim=claim)


def run_configured_visual_review(job:VisualJob,queue,*,verify_candidate=None)->dict:
    # No fixture, no claim, no model probe, no automatic access expansion.
    directory=os.getenv("FACTORY_VISUAL_FIXTURE_DIR","").strip()
    policy_directory=os.getenv("FACTORY_VISUAL_FIXTURE_POLICY_DIR","").strip()
    if ((not directory and not policy_directory) or (directory and policy_directory) or verify_candidate is None
            or os.getenv("FACTORY_VISUAL_FIXTURE_EGRESS_ENABLED")!="true"):
        return {"claimed":False,"status":"visual_fixture_waiting_configuration","release_authorized":False}
    if (os.getenv("FACTORY_PRIMARY_MODEL_ENABLED")!="true" or selected_primary_provider()!="openai"):
        return {"claimed":False,"status":"visual_model_waiting_configuration","release_authorized":False}
    try:
        if RuntimeAuthResolver().resolve_primary_api().kind not in (AuthKind.OPENAI_API_KEY,AuthKind.OPENAI_API_WIF):
            raise PermissionError("visual primary authentication unavailable")
        require_primary_cost_capacity()
        fixture=TrustedPreviewVisualFixture(directory=Path(directory or policy_directory),job=job,verify_candidate=verify_candidate)
        if policy_directory:
            from .visual_fixture_issuer import BrokeredPreviewVisualFixture
            fixture=BrokeredPreviewVisualFixture(directory=Path(policy_directory),job=job,
                verify_candidate=verify_candidate,delegate=fixture,read_policy=_read_json)
        provider=MeteredPrimaryProvider(OpenAIResponsesProvider(visual_review_enabled=True))
        def admit_batches(count):
            policy=require_primary_cost_capacity()
            ledger=SupabaseOperationalHealthReader().read_cost_ledger()
            if ledger.unknown_cost_events:
                raise PermissionError("unknown paid cost prevents visual review")
            # Conservative admission for every planned batch; the existing
            # metered provider checks and records each actual reservation.
            require_cost_ceiling(budget=policy.budget_usd,known_spend=ledger.known_cost,
                reserved_cost=policy.reserve_usd*count,strict=True)
        return execute_visual_job(job=job,worker_id="factory-preview-visual",queue=queue,fixture=fixture,
                                  execute=provider.execute,admit_batches=admit_batches)
    except (ReviewBlocked,PermissionError,RuntimeError,ValueError):
        return {"claimed":False,"status":"visual_review_admission_blocked","release_authorized":False}

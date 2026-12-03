"""Request-bound, private visual reference source; no writes or public links."""
from __future__ import annotations

import hashlib
import json
import re
import urllib.error
import urllib.request
from urllib.parse import quote, urlsplit

from .experience_visual_review import (
    ReviewBlocked, ReviewIdentity, ReviewSpecification, ReferenceReceipt, read_reference_images,
)
from .supabase_server import resolve_supabase_server_config
from .visual_image_input import MAX_IMAGE_BYTES


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ReviewBlocked("visual_reference_redirect_forbidden")


def parse_reference_inventory(journey: dict, identity: ReviewIdentity) -> tuple[ReferenceReceipt, ...]:
    if (not isinstance(journey,dict) or journey.get("project_id")!=identity.project_id
            or journey.get("request_id")!=identity.request_id):
        raise ReviewBlocked("visual_reference_journey_mismatch")
    snapshot=journey.get("request_snapshot")
    if not isinstance(snapshot,dict):
        raise ReviewBlocked("visual_reference_snapshot_missing")
    text=snapshot.get("text")
    digest=journey.get("request_digest")
    if not isinstance(text,str) or hashlib.sha256(text.encode()).hexdigest()!=digest or snapshot.get("digest")!=digest:
        raise ReviewBlocked("visual_reference_request_digest_mismatch")
    inv=snapshot.get("visual_reference_inventory_v1")
    if (not isinstance(inv,dict) or set(inv)!={"version","project_id","request_id","request_digest","reference_count","references"}
            or type(inv["version"]) is not int or inv["version"]!=1
            or inv["project_id"]!=identity.project_id or inv["request_id"]!=identity.request_id
            or inv["request_digest"]!=digest or type(inv["reference_count"]) is not int
            or not isinstance(inv["references"],list) or len(inv["references"])!=inv["reference_count"]
            or len(inv["references"])>10):
        raise ReviewBlocked("visual_reference_inventory_not_frozen")
    if journey.get("request_source")=="github-owner":
        if inv["references"]:
            raise ReviewBlocked("text_only_owner_request_has_images")
    elif journey.get("request_source")!="factory-console":
        raise ReviewBlocked("visual_reference_ingress_unverified")
    refs=[]
    for row in inv["references"]:
        if not isinstance(row,dict) or set(row)!={"attachment_id","sha256","media_type","size_bytes"}:
            raise ReviewBlocked("visual_reference_inventory_row_invalid")
        refs.append(ReferenceReceipt(**row))
    if len({r.attachment_id for r in refs})!=len(refs):
        raise ReviewBlocked("visual_reference_inventory_duplicate")
    return tuple(refs)


def current_journey_candidate(journey:dict,identity:ReviewIdentity)->bool:
    # V2 stores candidate_commit on the journey only after browser Preview
    # reconciliation. Before that, the exact run/Change Set SQL fence is the
    # authority. Never accept a conflicting or already released candidate.
    state=journey.get("state")
    candidate=journey.get("candidate_commit")
    return (journey.get("execution_generation")==identity.execution_generation
            and state in ("executing","preview_verified")
            and (candidate==identity.candidate_commit or (state=="executing" and candidate is None))
            and journey.get("preview_merge_sha") is None and journey.get("production_release_sha") is None)


class SupabaseVisualReferenceStore:
    """Only trusted Factory worker config may instantiate this adapter.

    Exact request/actor inventory, private bucket, bounded binary reads,
    no redirects. Image egress authorization must precede object reads.
    """
    def __init__(self, *, config=None, opener=None):
        cfg=config or resolve_supabase_server_config()
        url=urlsplit(cfg.url)
        if (url.scheme!="https" or not url.hostname or not re.fullmatch(r"[a-z0-9]+\.supabase\.co",url.hostname)
                or url.netloc!=url.hostname or url.path not in ('','/functions/v1/factory-runtime-control-plane') or url.query or url.fragment):
            raise ReviewBlocked("visual_reference_control_plane_origin_invalid")
        self.origin=cfg.url
        self.broker=url.path=='/functions/v1/factory-runtime-control-plane'
        self.headers=dict(cfg.headers)
        self.opener=opener or urllib.request.build_opener(_NoRedirect())

    def _get(self,path:str,limit:int,*,body=None)->bytes:
        headers={**self.headers,"Cache-Control":"no-store"}
        data=None
        if body is not None:
            headers["Content-Type"]="application/json"
            data=json.dumps(body,separators=(",",":")).encode()
        req=urllib.request.Request(self.origin+path,headers=headers,data=data,method="POST" if data is not None else "GET")
        try:
            with self.opener.open(req,timeout=25) as response:
                if response.geturl()!=req.full_url:
                    raise ReviewBlocked("visual_reference_redirect_forbidden")
                result=response.read(limit+1)
        except (urllib.error.HTTPError,urllib.error.URLError,TimeoutError) as exc:
            raise ReviewBlocked("visual_reference_private_read_failed") from exc
        if not isinstance(result,bytes) or len(result)>limit:
            raise ReviewBlocked("visual_reference_response_too_large")
        return result

    def _json(self,path:str):
        try:return json.loads(self._get(path,96_000))
        except (UnicodeError,ValueError) as exc:
            raise ReviewBlocked("visual_reference_metadata_invalid") from exc

    def read(self, identity:ReviewIdentity, spec:ReviewSpecification, *, authorize, checkpoint, claim=None):
        # The explicit policy check must happen before any private bytes are read.
        authorize(identity,spec.digest)
        checkpoint()
        project=quote(identity.project_id,safe="")
        request=quote(identity.request_id,safe="")
        rows=self._json("/rest/v1/factory_journeys?select=project_id,request_id,request_source,auth_actor_ref,request_digest,request_snapshot,execution_generation,candidate_commit,state,preview_merge_sha,production_release_sha"
                        +"&project_id=eq."+project+"&request_id=eq."+request+"&limit=2")
        if not isinstance(rows,list) or len(rows)!=1 or not isinstance(rows[0],dict):
            raise ReviewBlocked("visual_reference_journey_unavailable")
        journey=rows[0]
        if (not current_journey_candidate(journey,identity)
                or parse_reference_inventory(journey,identity)!=spec.references):
            raise ReviewBlocked("visual_reference_current_inventory_mismatch")
        if not spec.references:
            return ()
        actor=journey.get("auth_actor_ref")
        if not isinstance(actor,str) or not re.fullmatch(r"console:[a-f0-9-]{36}",actor):
            raise ReviewBlocked("visual_reference_operator_unverified")
        operator=actor[8:]
        ids=",".join(quote(r.attachment_id,safe="") for r in spec.references)
        metadata=self._json("/rest/v1/factory_project_attachments?select=id,project_id,draft_id,operator_user_id,storage_bucket,storage_path,sha256,mime_type,size_bytes,finalized_at"
            +"&project_id=eq."+project+"&draft_id=eq."+request+"&operator_user_id=eq."+quote(operator,safe="")
            +"&id=in.("+ids+")&limit=11")
        if not isinstance(metadata,list):
            raise ReviewBlocked("visual_reference_metadata_invalid")
        for row in metadata:
            if not isinstance(row,dict) or row.get("operator_user_id")!=operator:
                raise ReviewBlocked("visual_reference_operator_mismatch")
            # Continuation uploads are written under this precise Console prefix.
            prefix=operator+"/continuations/"+identity.project_id+"/"+identity.request_id+"/"+str(row.get("id"))+"-"
            if not isinstance(row.get("storage_path"),str) or not row["storage_path"].startswith(prefix):
                raise ReviewBlocked("visual_reference_storage_scope_mismatch")
        by_path={row["storage_path"]:row["id"] for row in metadata}
        def read_object(bucket,path):
            checkpoint()
            if self.broker:
                from .visual_review_queue import VisualClaim
                if not isinstance(claim,VisualClaim) or claim.job.identity!=identity:
                    raise ReviewBlocked("visual_reference_broker_claim_required")
                return self._get("/visual-reference/read",MAX_IMAGE_BYTES,body={
                    "job_id":claim.job.job_id,"claim_token":claim.token,"attachment_id":by_path[path]})
            return self._get("/storage/v1/object/"+quote(bucket,safe="")+"/"+"/".join(quote(p,safe="") for p in path.split("/")),MAX_IMAGE_BYTES)
        result=read_reference_images(spec,rows=metadata,read_object=read_object)
        checkpoint()
        return result

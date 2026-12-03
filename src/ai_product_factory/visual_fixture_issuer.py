"""Automated, request-scoped QA fixture lease lifecycle.

The issuer is an independently administered QA authority, never the candidate
application. The Factory does not allocate users in a production backend or
send its Control Plane credentials to the issuer. Operator-approved private
configuration supplies the isolated QA backend, allowed route/state inventory,
request-bound egress approval and dedicated lease-only credential. No secrets
or session state are recorded in durable evidence.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import re
import secrets
import tempfile
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit
from uuid import UUID

from .experience_visual_review import ReviewBlocked, ReviewSpecification
from .visual_review_queue import VisualJob

MAX_RESPONSE=2*1024*1024


def _digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()


def _uuid(value):
    try:return isinstance(value,str) and str(UUID(value))==value
    except (ValueError,TypeError):return False


def _text(value,limit=160):
    return isinstance(value,str) and 0<len(value)<=limit and value==value.strip() and not any(ord(c)<32 or ord(c)==127 for c in value)


def _https_origin(value):
    if not isinstance(value,str):raise ReviewBlocked("qa_issuer_origin_invalid")
    u=urlsplit(value)
    if (u.scheme!="https" or not u.hostname or u.netloc!=u.hostname or u.path not in ("","/")
            or u.query or u.fragment or not re.fullmatch(r"[a-z0-9][a-z0-9.-]{2,251}[a-z0-9]",u.hostname)):
        raise ReviewBlocked("qa_issuer_origin_invalid")
    return u


@dataclass(frozen=True)
class ApprovedFixturePolicy:
    public: dict
    credential: str

    @classmethod
    def parse(cls,raw,job:VisualJob,spec:ReviewSpecification,*,now=None):
        now=int(time.time()) if now is None else now
        keys={"version","project_id","request_id","approval_id","expires_at","issuer_origin",
              "issuer_credential","qa_backend_id","preview_host_prefix","preview_host_suffix",
              "fixture_marker","fixture_data_only","provider_egress","reference_sha256","surfaces"}
        if (not isinstance(raw,dict) or set(raw)!=keys or type(raw["version"]) is not int or raw["version"]!=1
                or raw["project_id"]!=job.identity.project_id or raw["request_id"]!=job.identity.request_id
                or not _uuid(raw["approval_id"]) or type(raw["expires_at"]) is not int
                or not now<raw["expires_at"]<=now+31*86400
                or not _text(raw["qa_backend_id"],120)
                or not _text(raw["issuer_credential"],512) or len(raw["issuer_credential"])<32
                or raw["fixture_data_only"] is not True or raw["provider_egress"]!="openai_responses"
                or raw["reference_sha256"]!=[x.sha256 for x in spec.references]
                or not _text(raw["fixture_marker"])
                or not isinstance(raw["surfaces"],list)):
            raise ReviewBlocked("qa_fixture_policy_not_approved")
        issuer=_https_origin(raw["issuer_origin"])
        preview=_https_origin(job.preview_url)
        prefix,suffix=raw["preview_host_prefix"],raw["preview_host_suffix"]
        if (not isinstance(prefix,str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,80}",prefix)
                or not isinstance(suffix,str) or not re.fullmatch(r"-[a-z0-9][a-z0-9-]{0,80}\.vercel\.app",suffix)
                or not re.fullmatch(re.escape(prefix)+r"-[a-z0-9]{8,32}"+re.escape(suffix),preview.hostname)
                or issuer.hostname==preview.hostname or issuer.hostname.endswith(".vercel.app")
                or raw["issuer_origin"]!="https://"+issuer.hostname):
            raise ReviewBlocked("qa_fixture_preview_or_issuer_scope_invalid")
        entries=raw["surfaces"]
        if not 1<=len(entries)<=64:raise ReviewBlocked("qa_fixture_surface_policy_invalid")
        by_route={}
        for row in entries:
            if (not isinstance(row,dict) or set(row)!={"route","state","authenticated","state_marker","auth_marker"}
                    or not _text(row["route"]) or not _text(row["state"])
                    or type(row["authenticated"]) is not bool or not _text(row["state_marker"])
                    or (row["authenticated"] and not _text(row["auth_marker"]))
                    or (not row["authenticated"] and row["auth_marker"] is not None)):
                raise ReviewBlocked("qa_fixture_surface_policy_invalid")
            key=(row["route"],row["state"],row["authenticated"])
            if key in by_route:raise ReviewBlocked("qa_fixture_surface_policy_duplicate")
            by_route[key]=row
        if any((s.route,s.state,s.authenticated) not in by_route for s in spec.surfaces):
            raise ReviewBlocked("qa_fixture_unapproved_surface")
        public={k:v for k,v in raw.items() if k!="issuer_credential"}
        return cls(public,raw["issuer_credential"])

    @property
    def digest(self):
        return _digest(self.public)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ReviewBlocked("qa_fixture_issuer_redirect_forbidden")


class FixtureLeaseClient:
    """Only two exact POST operations, no proxy, redirect or arbitrary path."""

    def __init__(self,policy:ApprovedFixturePolicy,*,opener=None):
        self.policy=policy
        self.opener=opener or urllib.request.build_opener(urllib.request.ProxyHandler({}),_NoRedirect())

    def call(self,operation,request):
        if operation not in ("issue","revoke"):
            raise ReviewBlocked("qa_fixture_issuer_operation_invalid")
        url=self.policy.public["issuer_origin"]+"/v1/fixture-lease/"+operation
        payload=json.dumps(request,separators=(",",":")).encode()
        if len(payload)>96000:raise ReviewBlocked("qa_fixture_issuer_request_too_large")
        req=urllib.request.Request(url,data=payload,method="POST",headers={
            "Authorization":"Bearer "+self.policy.credential,
            "Content-Type":"application/json","Accept":"application/json","Cache-Control":"no-store"})
        try:
            with self.opener.open(req,timeout=30) as response:
                if response.geturl()!=url:raise ReviewBlocked("qa_fixture_issuer_redirect_forbidden")
                body=response.read(MAX_RESPONSE+1)
            if len(body)>MAX_RESPONSE:raise ReviewBlocked("qa_fixture_issuer_response_too_large")
            obj=json.loads(body)
        except (urllib.error.HTTPError,urllib.error.URLError,TimeoutError,OSError,ValueError):
            raise ReviewBlocked("qa_fixture_issuer_unavailable") from None
        if not isinstance(obj,dict):raise ReviewBlocked("qa_fixture_issuer_response_invalid")
        return obj


def lease_request(policy,job,spec,nonce):
    # No prompt, private reference bytes, customer content or provider key.
    return {"version":1,"job_id":job.job_id,"identity":asdict(job.identity),
            "specification_digest":spec.digest,"preview_url":job.preview_url,
            "approval_id":policy.public["approval_id"],"policy_digest":policy.digest,
            "qa_backend_id":policy.public["qa_backend_id"],"nonce":nonce,
            "surfaces":[{"key":s.key,"route":s.route,"state":s.state,"authenticated":s.authenticated}
                        for s in spec.surfaces]}


def validate_issued_lease(response,request,policy,spec,*,now=None):
    now=int(time.time()) if now is None else now
    if (not isinstance(response,dict) or set(response)!={"request","lease_id","expires_at","environment","fixture_data_only","surfaces"}
            or response["request"]!=request or not _uuid(response["lease_id"])
            or type(response["expires_at"]) is not int or not now+30<response["expires_at"]<=min(now+900,policy.public["expires_at"])
            or response["environment"]!="isolated_qa" or response["fixture_data_only"] is not True
            or not isinstance(response["surfaces"],list) or len(response["surfaces"])!=len(spec.surfaces)):
        raise ReviewBlocked("qa_fixture_lease_binding_invalid")
    rows={(r["route"],r["state"],r["authenticated"]):r for r in policy.public["surfaces"]}
    grants=[];sessions={}
    origin=_https_origin(request["preview_url"])
    for surface,entry in zip(spec.surfaces,response["surfaces"]):
        expected=rows[(surface.route,surface.state,surface.authenticated)]
        if (not isinstance(entry,dict) or set(entry)!={"key","state_marker","auth_marker","storage_state"}
                or entry["key"]!=surface.key or entry["state_marker"]!=expected["state_marker"]
                or entry["auth_marker"]!=expected["auth_marker"]):
            raise ReviewBlocked("qa_fixture_lease_surface_mismatch")
        state=entry["storage_state"];sha=None
        if surface.authenticated:
            if (not isinstance(state,dict) or set(state)!={"cookies","origins"} or not isinstance(state["cookies"],list)
                    or not isinstance(state["origins"],list) or len(state["cookies"])>24 or len(state["origins"])>1):
                raise ReviewBlocked("qa_fixture_session_invalid")
            if not state["cookies"] and not state["origins"]:
                raise ReviewBlocked("qa_fixture_session_empty")
            for c in state["cookies"]:
                if (not isinstance(c,dict) or c.get("domain")!=origin.hostname or c.get("secure") is not True
                        or c.get("httpOnly") is not True or c.get("path")!="/"
                        or type(c.get("expires")) not in (int,float)
                        or not now<c["expires"]<=response["expires_at"]
                        or not _text(c.get("name"),160) or not _text(c.get("value"),32768)
                        or c.get("sameSite") not in ("Lax","Strict")):
                    raise ReviewBlocked("qa_fixture_cookie_scope_or_expiry_invalid")
            # The first supported mode is server-side, short-lived HttpOnly
            # session cookies. Do not expose refresh tokens through localStorage.
            if state["origins"] or not state["cookies"]:
                raise ReviewBlocked("qa_fixture_browser_token_storage_unsupported")
            data=json.dumps(state,separators=(",",":")).encode()
            if len(data)>512000:raise ReviewBlocked("qa_fixture_session_too_large")
            sha=hashlib.sha256(data).hexdigest();sessions[surface.key]=data
        elif state is not None:raise ReviewBlocked("qa_fixture_public_state_has_session")
        grants.append({"key":surface.key,"state_marker":expected["state_marker"],
                       "auth_marker":expected["auth_marker"],"session_sha256":sha})
    grant={"version":1,"job_id":request["job_id"],"identity":request["identity"],
           "specification_digest":spec.digest,"preview_url":request["preview_url"],
           "expires_at":response["expires_at"],"fixture_data_only":True,
           "provider_egress":"openai_responses","fixture_marker":policy.public["fixture_marker"],"surfaces":grants}
    return grant,sessions


class BrokeredPreviewVisualFixture:
    """Issue only after queue claim; revoke before returning screenshot bytes.

    The independently approved request-level policy remains the authorization
    for egress after the QA session has been revoked. The issuer itself cannot
    expand routes, reference inventory or model permissions.
    """

    def __init__(self,*,directory:Path,job,verify_candidate,delegate,read_policy,client_factory=FixtureLeaseClient):
        self.directory=directory;self.job=job;self.verify_candidate=verify_candidate
        self.delegate=delegate;self.read_policy=read_policy;self.client_factory=client_factory
        self.spec=None;self.policy=None;self.capture_closed=False

    def specification(self,job):
        if job!=self.job:raise ReviewBlocked("qa_fixture_job_mismatch")
        self.spec=self.delegate.specification(job)
        self.policy=self._current_policy()
        return self.spec

    def _current_policy(self):
        raw=self.read_policy(self.directory,self.job.identity.project_id+"."+self.job.identity.request_id+".json")
        return ApprovedFixturePolicy.parse(raw,self.job,self.spec)

    def authorize(self,identity,spec_digest):
        if (self.spec is None or self.policy is None or identity!=self.job.identity
                or self.spec.digest!=spec_digest or self._current_policy()!=self.policy):
            raise ReviewBlocked("qa_fixture_policy_revoked_or_changed")
        self.verify_candidate()

    def capture(self,job,spec,checkpoint):
        self.authorize(job.identity,spec.digest)
        checkpoint()
        if self.capture_closed:raise ReviewBlocked("qa_fixture_capture_already_closed")
        client=self.client_factory(self.policy)
        request=lease_request(self.policy,job,spec,secrets.token_hex(24))
        result=None
        # Revoke even after an ambiguous issue response. The approved issuer
        # contract makes revoke-by-request nonce idempotent, including no lease.
        try:
            issued=client.call("issue",request)
            grant,sessions=validate_issued_lease(issued,request,self.policy,spec)
            checkpoint()
            with tempfile.TemporaryDirectory(prefix="factory-qa-lease-") as path:
                folder=Path(path)
                def private_write(name,data):
                    import os
                    fd=os.open(folder/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
                    with os.fdopen(fd,"wb") as f:f.write(data)
                for key,data in sessions.items():private_write(job.job_id+"."+key+".state.json",data)
                private_write(job.job_id+".json",json.dumps(grant,separators=(",",":")).encode())
                # Existing trusted capture implementation, confined to this
                # invocation's ephemeral directory. Never save a job credential.
                old=self.delegate.directory
                self.delegate.directory=folder
                try:result=self.delegate.capture(job,spec,checkpoint)
                finally:self.delegate.directory=old
        finally:
            revoked=client.call("revoke",request)
            if revoked!={"request":request,"status":"revoked","active_sessions":0}:
                raise ReviewBlocked("qa_fixture_session_revocation_unverified")
            self.capture_closed=True
        checkpoint()
        if result is None:raise ReviewBlocked("qa_fixture_capture_unavailable")
        return result

    def references(self,job,spec,checkpoint,*,claim=None):
        if not self.capture_closed:raise ReviewBlocked("qa_fixture_session_not_revoked")
        return self.delegate.source.read(job.identity,spec,authorize=self.authorize,checkpoint=checkpoint,claim=claim)

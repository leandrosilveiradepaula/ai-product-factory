"""Reusable trusted QA lease authority, not a production Auth provider.

Run only on an independently approved QA backend. The worker's lease-only
credential and the authority's own request policy authorize the exchange.
The application sees only a synthetic, expiring session scoped to its exact
Preview host and state. No Control Plane, real user, model or GitHub credential
is required here. Deployment and backend integration are separate approvals.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import stat
import time
from types import SimpleNamespace
from uuid import uuid4

from .experience_visual_review import ReviewBlocked, ReviewIdentity, SurfaceSpec
from .visual_fixture_issuer import ApprovedFixturePolicy, validate_issued_lease, _uuid, _digest
from .visual_review_queue import VisualJob


class LeaseDenied(ReviewBlocked):
    pass


class LeaseConflict(ReviewBlocked):
    pass


def _private_db(path:Path):
    if not path.is_absolute():
        raise ValueError("QA database path must be absolute")
    info=path.parent.stat(follow_symlinks=False)
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.geteuid()
            or stat.S_IMODE(info.st_mode)&0o077):
        raise PermissionError("QA database directory must be private and owned")
    fd=os.open(path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    try:
        info=os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)&0o077:
            raise PermissionError("QA database must be a private regular file")
    finally:os.close(fd)
    return path


@contextmanager
def _transaction(path):
    db=sqlite3.connect(path,timeout=20,isolation_level=None)
    db.row_factory=sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        yield db
        db.execute("COMMIT")
    except BaseException:
        if db.in_transaction:db.execute("ROLLBACK")
        raise
    finally:db.close()


class SyntheticSessionBackend:
    """Concrete QA-only session adapter.

    This store contains only random token hashes and approved synthetic
    route/state labels. An application can use resolve() exclusively in an
    isolated QA data plane. It never authenticates a real user or grants
    access to an existing production tenant.
    """
    def __init__(self,path:Path,backend_id:str,*,clock=time.time):
        self.path=_private_db(path);self.backend_id=backend_id;self.clock=clock
        with _transaction(self.path) as db:
            db.execute("""create table if not exists qa_sessions(
                token_digest text primary key,lease_id text not null,surface_key text not null,
                host text not null,route text not null,state text not null,expires_at integer not null,
                unique(lease_id,surface_key))""")
            db.execute("create index if not exists qa_sessions_lease on qa_sessions(lease_id)")

    def issue(self,lease_id,request,expires_at,policy):
        from urllib.parse import urlsplit
        if request["qa_backend_id"]!=self.backend_id or not _uuid(lease_id):
            raise LeaseDenied("qa_backend_identity_mismatch")
        host=urlsplit(request["preview_url"]).hostname
        markers={(x["route"],x["state"],x["authenticated"]):x for x in policy.public["surfaces"]}
        output=[]
        with _transaction(self.path) as db:
            if db.execute("select 1 from qa_sessions where lease_id=? limit 1",(lease_id,)).fetchone():
                raise LeaseConflict("qa_backend_lease_exists")
            for s in request["surfaces"]:
                expected=markers[(s["route"],s["state"],s["authenticated"])]
                storage=None
                if s["authenticated"]:
                    token=secrets.token_urlsafe(32)
                    digest=hashlib.sha256(token.encode()).hexdigest()
                    db.execute("insert into qa_sessions values(?,?,?,?,?,?,?)",
                        (digest,lease_id,s["key"],host,s["route"],s["state"],expires_at))
                    storage={"cookies":[{"name":"__Host-factory-qa","value":token,"domain":host,
                        "path":"/","expires":expires_at,"httpOnly":True,"secure":True,"sameSite":"Strict"}],
                        "origins":[]}
                output.append({"key":s["key"],"state_marker":expected["state_marker"],
                    "auth_marker":expected["auth_marker"],"storage_state":storage})
        return output

    def revoke(self,lease_id):
        with _transaction(self.path) as db:
            db.execute("delete from qa_sessions where lease_id=?",(lease_id,))
            return db.execute("select count(*) from qa_sessions where lease_id=?",(lease_id,)).fetchone()[0]

    def resolve(self,token,*,host,route):
        """Server-side QA-only lookup. No user identity or admin role."""
        if not isinstance(token,str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}",token):
            return None
        digest=hashlib.sha256(token.encode()).hexdigest()
        with _transaction(self.path) as db:
            row=db.execute("""select lease_id,surface_key,state,expires_at from qa_sessions
                 where token_digest=? and host=? and route=? and expires_at>?""",
                (digest,host,route,int(self.clock()))).fetchone()
        return {"fixture_data_only":True,"qa_backend_id":self.backend_id,**dict(row)} if row else None


class VisualFixtureAuthority:
    """Persistent one-use allocation with revoke-by-nonce and crash recovery.

    load_policy is an independent trusted server registry, never candidate
    configuration. backends are pre-provisioned QA-only adapters by ID.
    SQLite serializes mint/revoke, and commits an allocation record before
    calling the backend. An ambiguous allocation is never replayed.
    """
    def __init__(self,path:Path,*,load_policy,backends,clock=time.time):
        self.path=_private_db(path);self.load_policy=load_policy
        self.backends=dict(backends);self.clock=clock
        with _transaction(self.path) as db:
            db.execute("""create table if not exists qa_leases(
                job_id text not null,nonce text not null,lease_id text not null unique,
                request_digest text not null,backend_id text not null,
                expires_at integer not null,status text not null
                  check(status in ('allocating','active','uncertain','revoked')),
                primary key(job_id,nonce))""")
            db.execute("""create unique index if not exists qa_one_open_lease
                on qa_leases(job_id) where status in ('allocating','active','uncertain')""")

    def _authorize(self,request,credential,*,cleanup=False):
        keys={"version","job_id","identity","specification_digest","preview_url","approval_id",
              "policy_digest","qa_backend_id","nonce","surfaces"}
        try:
            if (not isinstance(request,dict) or set(request)!=keys or type(request["version"]) is not int
                    or request["version"]!=1 or not _uuid(request["job_id"])
                    or not _uuid(request["approval_id"]) or not isinstance(request["nonce"],str)
                    or not re.fullmatch(r"[a-f0-9]{48}",request["nonce"])
                    or not isinstance(request["specification_digest"],str)
                    or not re.fullmatch(r"[a-f0-9]{64}",request["specification_digest"])
                    or not isinstance(request["surfaces"],list) or not 1<=len(request["surfaces"])<=12):
                raise LeaseDenied("qa_lease_request_invalid")
            identity=ReviewIdentity(**request["identity"])
            raw=self.load_policy(identity.project_id,identity.request_id)
            if not isinstance(raw,dict) or not isinstance(credential,str) or len(credential)>512:
                raise LeaseDenied("qa_lease_approval_unavailable")
            expected=raw.get("issuer_credential")
            if not isinstance(expected,str) or not hmac.compare_digest(expected.encode(),credential.encode()):
                raise LeaseDenied("qa_lease_credential_invalid")
            surfaces=[]
            for row in request["surfaces"]:
                if not isinstance(row,dict) or set(row)!={"key","route","state","authenticated"}:
                    raise LeaseDenied("qa_lease_surface_invalid")
                surfaces.append(SurfaceSpec(**row,marker="Independent QA"))
            if len({s.key for s in surfaces})!=len(surfaces) or len({(s.route,s.state) for s in surfaces})!=len(surfaces):
                raise LeaseDenied("qa_lease_surface_duplicate")
            # The authority does not need the user's brief or private reference
            # bytes. It independently matches the approved policy digest;
            # the trusted worker has already bound the full specification.
            spec=SimpleNamespace(surfaces=tuple(surfaces),digest=request["specification_digest"],
                references=tuple(SimpleNamespace(sha256=h) for h in raw.get("reference_sha256",())))
            job=VisualJob(request["job_id"],identity,identity.change_set_id,request["preview_url"])
            now=int(self.clock())
            if cleanup and type(raw.get("expires_at")) is int and raw["expires_at"]<=now:
                now=raw["expires_at"]-1
            policy=ApprovedFixturePolicy.parse(raw,job,spec,now=now)
            if (request["policy_digest"]!=policy.digest or request["approval_id"]!=policy.public["approval_id"]
                    or request["qa_backend_id"]!=policy.public["qa_backend_id"]
                    or request["qa_backend_id"] not in self.backends):
                raise LeaseDenied("qa_lease_policy_mismatch")
            return policy,spec
        except (KeyError,TypeError,ValueError,AttributeError) as exc:
            if isinstance(exc,LeaseDenied):raise
            raise LeaseDenied("qa_lease_request_not_authorized") from None

    def issue(self,request,credential):
        policy,spec=self._authorize(request,credential)
        now=int(self.clock())
        expiry=min(now+600,policy.public["expires_at"])
        if expiry<=now+30:raise LeaseDenied("qa_lease_approval_expiring")
        job,nonce=request["job_id"],request["nonce"]
        digest=_digest(request);lease=str(uuid4())
        # Persist allocation before any external side effect. A lost response
        # can only be recovered by revoke, never by a second mint.
        try:
            with _transaction(self.path) as db:
                n=db.execute("select count(*) from qa_leases where job_id=?",(job,)).fetchone()[0]
                if n>=3:raise LeaseConflict("qa_lease_attempt_ceiling")
                db.execute("insert into qa_leases values(?,?,?,?,?,?,?)",
                    (job,nonce,lease,digest,request["qa_backend_id"],expiry,"allocating"))
        except sqlite3.IntegrityError:
            raise LeaseConflict("qa_lease_duplicate_or_open") from None
        failure=None;response=None
        with _transaction(self.path) as db:
            row=db.execute("select status from qa_leases where job_id=? and nonce=?",(job,nonce)).fetchone()
            if row is None or row["status"]!="allocating":
                raise LeaseConflict("qa_lease_revoked_before_allocation")
            try:
                # Recheck revocable policy after locking the allocation.
                policy,spec=self._authorize(request,credential)
                sessions=self.backends[request["qa_backend_id"]].issue(lease,request,expiry,policy)
                response={"request":request,"lease_id":lease,"expires_at":expiry,
                    "environment":"isolated_qa","fixture_data_only":True,"surfaces":sessions}
                validate_issued_lease(response,request,policy,spec,now=int(self.clock()))
                db.execute("update qa_leases set status='active' where lease_id=?",(lease,))
            except Exception:
                db.execute("update qa_leases set status='uncertain' where lease_id=?",(lease,))
                failure=ReviewBlocked("qa_lease_allocation_uncertain")
        if failure:raise failure
        return response

    def _revoke_row(self,db,row):
        if row["status"]=="revoked":return
        try:
            count=self.backends[row["backend_id"]].revoke(row["lease_id"])
            if type(count) is not int or count!=0:raise RuntimeError("not revoked")
        except Exception:
            db.execute("update qa_leases set status='uncertain' where lease_id=?",(row["lease_id"],))
            return False
        db.execute("update qa_leases set status='revoked' where lease_id=?",(row["lease_id"],))
        return True

    def revoke(self,request,credential):
        self._authorize(request,credential,cleanup=True)
        job,nonce=request["job_id"],request["nonce"];digest=_digest(request)
        ok=True
        with _transaction(self.path) as db:
            row=db.execute("select * from qa_leases where job_id=? and nonce=?",(job,nonce)).fetchone()
            if row is None:
                # A revoke arriving before the issue is a tombstone, not an
                # invitation to allocate after the worker has stopped.
                db.execute("insert into qa_leases values(?,?,?,?,?,?,?)",
                    (job,nonce,str(uuid4()),digest,request["qa_backend_id"],int(self.clock()),"revoked"))
            elif row["request_digest"]!=digest:
                raise LeaseDenied("qa_lease_revocation_identity_mismatch")
            else:
                ok=self._revoke_row(db,row) is not False
        if not ok:raise ReviewBlocked("qa_lease_revocation_uncertain")
        return {"request":request,"status":"revoked","active_sessions":0}

    def recover_expired(self,limit=20):
        """Bounded trusted recovery, even after owner policy was revoked."""
        if type(limit) is not int or not 1<=limit<=20:raise ValueError("invalid recovery limit")
        recovered=0;uncertain=0
        with _transaction(self.path) as db:
            rows=db.execute("""select * from qa_leases where status<>'revoked' and expires_at<=?
                order by expires_at limit ?""",(int(self.clock()),limit)).fetchall()
            for row in rows:
                if self._revoke_row(db,row) is False:uncertain+=1
                else:recovered+=1
        return {"revoked":recovered,"uncertain":uncertain}


def fixture_wsgi(authority):
    """Optional tiny transport behind an approved TLS terminator. No deployment."""
    def app(environ,start_response):
        code="200 OK"
        try:
            if environ.get("REQUEST_METHOD")!="POST" or environ.get("PATH_INFO") not in (
                    "/v1/fixture-lease/issue","/v1/fixture-lease/revoke"):
                raise LeaseDenied("qa_lease_route_denied")
            length=int(environ.get("CONTENT_LENGTH") or "0")
            auth=environ.get("HTTP_AUTHORIZATION","")
            if not 1<=length<=96000 or not auth.startswith("Bearer "):
                raise LeaseDenied("qa_lease_transport_denied")
            body=environ["wsgi.input"].read(length)
            if len(body)!=length:raise LeaseDenied("qa_lease_body_incomplete")
            request=json.loads(body)
            operation=environ["PATH_INFO"].rsplit("/",1)[1]
            result=(authority.issue if operation=="issue" else authority.revoke)(request,auth[7:])
        except LeaseConflict:
            code="409 Conflict";result={"error":"qa_lease_conflict"}
        except (LeaseDenied,ValueError,TypeError):
            code="403 Forbidden";result={"error":"qa_lease_not_authorized"}
        except Exception:
            code="503 Service Unavailable";result={"error":"qa_lease_unavailable"}
        body=json.dumps(result,separators=(",",":")).encode()
        start_response(code,[("Content-Type","application/json"),("Cache-Control","no-store"),
            ("Content-Length",str(len(body)))])
        return [body]
    return app

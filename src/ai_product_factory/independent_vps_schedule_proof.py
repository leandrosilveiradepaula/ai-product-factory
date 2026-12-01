"""Source-bound proof of a genuine systemd timer dispatch.

The private Ed25519 key stays on the dedicated VPS service. A workflow input,
owner identity, arbitrary dispatch or green CI alone is never scheduler proof.
No Control Plane writes, model calls, scheduler dispatch or release authority.
"""
from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

from .independent_native_schedule_proof import (
    NativeScheduleProof, NativeScheduleProofBlocked, _blobs,
)
from .visual_ci_source_bridge import REFRESH_WORKFLOW_ID, VPS_REFRESH, is_refresh_source

REPOSITORY = "leandrosilveiradepaula/ai-product-factory"
WORKFLOW = ".github/workflows/autonomous-runner.yml"
PREFLIGHT = ".github/workflows/control-plane-oidc-preflight.yml"
TIMER = "ai-product-factory-vps-wake.timer"
SIGNER = "scripts/dispatch_factory_vps_wake.py"
PUBLIC_KEY = "FACTORY_VPS_WAKE_ATTESTATION_PUBLIC_KEY"
ARTIFACT = "factory-vps-wake-proof.json"
SHA = re.compile(r"[0-9a-f]{40}\Z")
INVOCATION = re.compile(r"[0-9a-f]{32}\Z")
ED25519_SPKI_PREFIX = bytes.fromhex("302a300506032b6570032100")
BOUND_FILES = frozenset({
    SIGNER, "deploy/systemd/ai-product-factory-vps-wake.timer",
    "deploy/systemd/ai-product-factory-vps-wake.service", "docs/VPS_SCHEDULER.md",
    PREFLIGHT, "scripts/verify_vps_wake_receipt.py",
    "src/ai_product_factory/independent_vps_schedule_proof.py",
    "scripts/install_vps_wake_attestation.sh",
})
FIELDS = frozenset({"version","repository","workflow","timer","invocation_id",
                    "trigger_usec","issued_at","run_id","source_sha","signer_blob"})
REQUIRED_STEPS = {
    "schedule-probe": {"Recover expired leases in the shared scheduler runner",
                       "Probe durable work queues without side effects"},
    "alerts": {"Evaluate and publish operational alerts"},
    "preflight": {"Verify fail-closed Control Plane read", "Verify signed exact VPS timer receipt",
                  "Preserve signed VPS scheduler proof"},
}


class VpsScheduleProofBlocked(NativeScheduleProofBlocked):
    def __init__(self, code, *, rejections=()):
        super().__init__(code)
        # Only bounded, internal reason codes. Never print raw provider
        # response, exception body, signed payload, URL or credential.
        self.rejections=tuple(sorted(set(rejections)))[:32]


def require(condition, code):
    if not condition:
        raise VpsScheduleProofBlocked(code)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def timestamp(value):
    try:
        dt = datetime.fromisoformat(value.replace("Z","+00:00"))
        if dt.tzinfo is None:
            raise ValueError()
        return int(dt.timestamp())
    except (AttributeError, TypeError, ValueError, OverflowError):
        raise VpsScheduleProofBlocked("vps_timestamp_invalid") from None


def decode_b64(value, length):
    try:
        require(isinstance(value,str) and len(value)<=256, "vps_encoding_invalid")
        data=base64.b64decode(value, validate=True)
        require(len(data)==length and base64.b64encode(data).decode("ascii")==value,
                "vps_encoding_invalid")
        return data
    except (TypeError, ValueError):
        raise VpsScheduleProofBlocked("vps_encoding_invalid") from None


def verify_signature(envelope, public_key):
    require(isinstance(envelope,dict) and set(envelope)=={"payload","signature"},
            "vps_envelope_invalid")
    p=envelope["payload"]
    require(isinstance(p,dict) and set(p)==FIELDS and type(p.get("version")) is int
            and p["version"]==1 and p["repository"]==REPOSITORY and p["workflow"]==WORKFLOW
            and p["timer"]==TIMER and isinstance(p["invocation_id"],str)
            and INVOCATION.fullmatch(p["invocation_id"]) is not None
            and isinstance(p["source_sha"],str) and SHA.fullmatch(p["source_sha"]) is not None
            and isinstance(p["signer_blob"],str) and SHA.fullmatch(p["signer_blob"]) is not None
            and type(p["run_id"]) is int and 0<p["run_id"]<2**63
            and type(p["issued_at"]) is int and 0<p["issued_at"]<2**40
            and type(p["trigger_usec"]) is int
            and 0<=p["issued_at"]-p["trigger_usec"]//1_000_000<=120,
            "vps_payload_invalid")
    key=decode_b64(public_key,44)
    require(key.startswith(ED25519_SPKI_PREFIX),"vps_public_key_invalid")
    sig=decode_b64(envelope["signature"],64)
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        (root/"key.der").write_bytes(key)
        (root/"message").write_bytes(canonical(p))
        (root/"signature").write_bytes(sig)
        try:
            result=subprocess.run(["/usr/bin/openssl","pkeyutl","-verify","-pubin",
                "-keyform","DER","-inkey",str(root/"key.der"),"-rawin",
                "-in",str(root/"message"),"-sigfile",str(root/"signature")],
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5,check=False)
        except (OSError,subprocess.TimeoutExpired):
            raise VpsScheduleProofBlocked("vps_signature_verifier_unavailable") from None
    require(result.returncode==0,"vps_signature_invalid")
    return p


def source_run(p, assessed_commit, github_get, *, completed=True):
    require(p["source_sha"]==assessed_commit,"vps_source_sha_mismatch")
    prefix="/repos/"+REPOSITORY
    run=github_get(prefix+"/actions/runs/"+str(p["run_id"]))
    require(isinstance(run,dict) and run.get("id")==p["run_id"]
            and run.get("name")=="Factory autonomous runner" and run.get("path")==WORKFLOW
            and run.get("event")=="workflow_dispatch" and run.get("head_sha")==assessed_commit
            and run.get("head_branch")=="main" and run.get("run_attempt")==1
            and (run.get("repository") or {}).get("full_name")==REPOSITORY
            and abs(timestamp(run.get("created_at"))-p["issued_at"])<=90
            and timestamp(run["created_at"])>=p["trigger_usec"]//1_000_000-5,
            "vps_source_run_unbound")
    if not completed:
        return run
    require(run.get("status")=="completed" and run.get("conclusion")=="success",
            "vps_source_not_successful")
    return run


def verify_jobs(run, github_get, required_jobs):
    prefix="/repos/"+REPOSITORY
    data=github_get(prefix+"/actions/runs/"+str(run["id"])+"/jobs?per_page=100")
    jobs=data.get("jobs") if isinstance(data,dict) else None
    require(isinstance(jobs,list) and isinstance(data,dict) and type(data.get("total_count")) is int
            and 0<len(jobs)==data["total_count"]<=100,"vps_source_jobs_invalid")
    for name in required_jobs:
        rows=[j for j in jobs if isinstance(j,dict) and j.get("name")==name]
        require(len(rows)==1,"vps_required_job_missing")
        j=rows[0]
        require(j.get("run_id")==run["id"] and j.get("head_sha")==run["head_sha"]
                and j.get("status")=="completed" and j.get("conclusion")=="success",
                "vps_required_job_failed")
        needed=REQUIRED_STEPS.get(name,set())
        steps=j.get("steps")
        require(isinstance(steps,list) and needed.issubset({
            s.get("name") for s in steps if isinstance(s,dict) and s.get("conclusion")=="success"
        }),"vps_required_step_failed")


def verify_control_plane(p, run, control_plane_get):
    require(callable(control_plane_get),"vps_control_plane_reader_unavailable")
    query=urlencode({"select":"id,actor_type,actor_ref,event_type,payload,created_at",
        "event_type":"eq.schedule_probe.observed","payload->>github_run_id":"eq."+str(p["run_id"]),
        "limit":"2"})
    rows=control_plane_get("factory_audit_events?"+query)
    require(isinstance(rows,list) and len(rows)==1 and isinstance(rows[0],dict),
            "vps_control_plane_receipt_missing")
    row=rows[0]
    payload=row.get("payload")
    # factory_audit_events.id is PostgreSQL bigint (PostgREST JSON number),
    # NOT a UUID. Preserve the exact durable ID; reject bool/string/float,
    # zero, negative values and integers outside the signed bigint range.
    audit_id=row.get("id")
    require(type(audit_id) is int and 0<audit_id<2**63,"vps_control_plane_audit_id_invalid")
    require(row.get("actor_type")=="system"
            and row.get("actor_ref")=="schedule-probe"
            and row.get("event_type")=="schedule_probe.observed"
            and isinstance(payload,dict)
            and type(payload.get("github_run_id")) is int and payload["github_run_id"]==p["run_id"]
            and payload.get("github_sha")==p["source_sha"]
            and type(payload.get("github_run_attempt")) is int and payload["github_run_attempt"]==1
            and payload.get("github_event_name")=="workflow_dispatch"
            and type(payload.get("work_detected")) is bool
            and timestamp(run.get("created_at"))<=timestamp(row.get("created_at"))
            <=timestamp(run.get("updated_at"))+30,"vps_control_plane_receipt_unbound")
    return audit_id


def select_vps_schedule_proof(*, repository, assessed_commit, github_get,
                              source_files, required_jobs, control_plane_get,
                              environment=None, artifact_reader=None):
    env=os.environ if environment is None else environment
    require(repository==REPOSITORY and isinstance(assessed_commit,str)
            and SHA.fullmatch(assessed_commit) is not None,"vps_assessment_invalid")
    public_key=env.get(PUBLIC_KEY,"")
    require(bool(public_key),"vps_public_key_not_configured")
    if artifact_reader is None:
        from .independent_complete_console_evidence import read_verified_artifact_json
        artifact_reader=lambda aid:read_verified_artifact_json(repository=repository,
            artifact_id=aid,token=env.get("GITHUB_TOKEN",""),artifact_file=ARTIFACT)
    prefix="/repos/"+repository
    main=github_get(prefix+"/git/ref/heads/main")
    require((main.get("object") or {}).get("sha")==assessed_commit,"vps_main_drift")
    blobs=_blobs(github_get(prefix+"/git/trees/"+assessed_commit+"?recursive=1"),
                 source_files|BOUND_FILES)
    listing=github_get(prefix+"/actions/workflows/control-plane-oidc-preflight.yml/runs"
        "?event=workflow_dispatch&status=success&branch=main&head_sha="+assessed_commit+"&per_page=30")
    rows=listing.get("workflow_runs") if isinstance(listing,dict) else None
    require(isinstance(rows,list) and len(rows)<=30,"vps_attestation_inventory_invalid")
    rejected=set()
    for row in rows:
        if not isinstance(row,dict) or row.get("display_title")!=VPS_REFRESH:
            continue
        rid=row.get("id")
        if not is_refresh_source(row) or type(rid) is not int or rid<=0:
            rejected.add("vps_attestation_identity_invalid")
            continue
        try:
            exact=github_get(prefix+"/actions/runs/"+str(rid))
            require(isinstance(exact,dict) and exact.get("id")==rid
                    and is_refresh_source(exact) and exact.get("workflow_id")==REFRESH_WORKFLOW_ID
                    and exact.get("path")==PREFLIGHT and exact.get("display_title")==VPS_REFRESH
                    and exact.get("event")=="workflow_dispatch" and exact.get("head_branch")=="main"
                    and exact.get("head_sha")==assessed_commit and exact.get("run_attempt")==1
                    and exact.get("status")=="completed" and exact.get("conclusion")=="success"
                    and (exact.get("repository") or {}).get("full_name")==repository,
                    "vps_attestation_run_unbound")
            verify_jobs(exact,github_get,{"preflight"})
            data=github_get(prefix+"/actions/runs/"+str(rid)+"/artifacts?per_page=100")
            arts=data.get("artifacts") if isinstance(data,dict) else None
            require(isinstance(arts,list) and len(arts)<=100,"vps_artifact_inventory_invalid")
            matching=[a for a in arts if isinstance(a,dict) and
                a.get("name")=="factory-vps-wake-proof-"+str(rid) and a.get("expired") is False]
            require(len(matching)==1 and type(matching[0].get("id")) is int
                    and 0<matching[0]["id"] and type(matching[0].get("size_in_bytes")) is int
                    and 100<=matching[0]["size_in_bytes"]<=65536,"vps_artifact_missing")
            require(isinstance(data,dict) and data.get("total_count")==len(arts),
                    "vps_artifact_inventory_incomplete")
            envelope=artifact_reader(matching[0]["id"])
            p=verify_signature(envelope,public_key)
            require(p["signer_blob"]==blobs[SIGNER][0]
                    and p["issued_at"]-5<=timestamp(exact.get("created_at"))<=p["issued_at"]+120,
                    "vps_attestation_source_mismatch")
            run=source_run(p,assessed_commit,github_get)
            verify_jobs(run,github_get,required_jobs)
            receipt_id=verify_control_plane(p,run,control_plane_get)
            require((github_get(prefix+"/git/ref/heads/main").get("object") or {}).get("sha")
                    ==assessed_commit,"vps_main_drift")
            return NativeScheduleProof(p["run_id"],assessed_commit,blobs,
                source_kind="vps_systemd",attestation={"attestation_run_id":rid,
                "artifact_id":matching[0]["id"],"audit_event_id":receipt_id,
                "signed_envelope":envelope})
        except VpsScheduleProofBlocked as exc:
            code=str(exc)
            rejected.add(code if re.fullmatch(r"vps_[a-z_]{1,80}",code)
                         else "vps_candidate_rejected")
        except (ValueError,RuntimeError,OSError,KeyError,TypeError):
            rejected.add("vps_candidate_read_unavailable")
    if not rejected:
        rejected.add("vps_attestation_inventory_empty")
    raise VpsScheduleProofBlocked("no_matching_vps_schedule_proof",rejections=rejected)

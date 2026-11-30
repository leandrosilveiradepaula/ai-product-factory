#!/usr/bin/env python3
"""Schedule-only GitHub Actions wake from a Linux VPS.

This process does not claim tasks, access Supabase, start a product, or call
a model. It dispatches the already defined workflow on the protected main
branch; all job admission remains inside GitHub Actions and the Control Plane.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from typing import Callable

REPOSITORY = "leandrosilveiradepaula/ai-product-factory"
WORKFLOW = "autonomous-runner.yml"
URL = f"https://api.github.com/repos/{REPOSITORY}/actions/workflows/{WORKFLOW}/dispatches"
PAYLOAD = {"ref": "main", "inputs": {"vps_wake": "true"}}


def dispatch(*, token: str, opener: Callable = urllib.request.urlopen) -> str:
    if not isinstance(token, str) or not token.strip() or "\n" in token or "\r" in token:
        return "missing_token"
    request = urllib.request.Request(
        URL,
        data=json.dumps(PAYLOAD, separators=(",", ":")).encode("utf-8"),
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": "Bearer " + token.strip(),
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "ai-product-factory-vps-wake/1.0",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with opener(request, timeout=12) as response:
            if response.status == 204:
                return "accepted"
            return "unexpected_response"
    except urllib.error.HTTPError as error:
        # Never log headers, response bodies, or secrets.
        if error.code in (401, 403):
            return "permission_denied"
        if error.code == 404:
            return "workflow_not_found"
        if error.code == 422:
            return "workflow_input_rejected"
        if error.code == 429 or 500 <= error.code <= 599:
            return "transient_error"
        return "request_rejected"
    except (urllib.error.URLError, TimeoutError, OSError):
        return "transport_error"


# Attestation is optional until the administrator installs the dedicated
# credential. The old timer remains available, but legacy dispatches NEVER
# count as attested scheduler evidence.
import base64
import hashlib
import re
import subprocess
import tempfile
import time
from pathlib import Path

TIMER="ai-product-factory-vps-wake.timer"
CREDENTIAL="vps-wake-attestation.pem"
RECEIPT_WORKFLOW="control-plane-oidc-preflight.yml"
RECEIPT_STATE="attestation-state.json"
API="https://api.github.com/repos/"+REPOSITORY


def _api(token, path, payload=None, *, opener=urllib.request.urlopen):
    if not token or "\r" in token or "\n" in token:
        raise ValueError("missing_token")
    req=urllib.request.Request(API+path,
        data=None if payload is None else json.dumps(payload,separators=(",",":")).encode(),
        headers={"Accept":"application/vnd.github+json","Authorization":"Bearer "+token.strip(),
                 "X-GitHub-Api-Version":"2026-03-10","Content-Type":"application/json",
                 "User-Agent":"ai-product-factory-vps-wake/2.0"},
        method="GET" if payload is None else "POST")
    with opener(req,timeout=12) as response:
        raw=response.read(65537)
        if response.status!=200 or len(raw)>65536:
            raise ValueError("run_details_unavailable")
        value=json.loads(raw)
        if not isinstance(value,dict):
            raise ValueError("invalid_api_response")
        return value


def _dispatch_id(token, workflow, inputs, *, opener):
    value=_api(token,"/actions/workflows/"+workflow+"/dispatches",
        {"ref":"main","inputs":inputs,"return_run_details":True},opener=opener)
    rid=value.get("workflow_run_id")
    if type(rid) is not int or not 0<rid<2**63:
        raise ValueError("run_id_missing")
    # Bind the returned ID to the fixed repository, never follow returned URLs.
    if value.get("run_url")!=API+"/actions/runs/"+str(rid):
        raise ValueError("run_url_mismatch")
    return rid


def _sign(payload, credential):
    raw=json.dumps(payload,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("ascii")
    with tempfile.TemporaryDirectory() as d:
        message=Path(d)/"message"
        message.write_bytes(raw)
        result=subprocess.run(["/usr/bin/openssl","pkeyutl","-sign","-rawin",
            "-inkey",str(credential),"-in",str(message)],stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,timeout=5,check=True)
    if len(result.stdout)!=64:
        raise ValueError("signature_invalid")
    return {"payload":payload,"signature":base64.b64encode(result.stdout).decode("ascii")}


def _recent_receipt(state, sha, token, *, opener):
    # One active/successful attestation per commit per hour; subsequent timer
    # ticks still wake existing queues, but avoid extra CI runs.
    try:
        if state.stat().st_size>4096:
            return False
        data=json.loads(state.read_text())
        rid=data["receipt_run_id"]
        if data["sha"]!=sha or type(rid) is not int or rid<=0:
            return False
        if not 0<=int(time.time())-data["issued_at"]<3600:
            return False
        run=_api(token,"/actions/runs/"+str(rid),opener=opener)
        return (run.get("head_sha")==sha and run.get("id")==rid and
                run.get("path")==".github/workflows/"+RECEIPT_WORKFLOW and
                run.get("display_title")=="VPS timer evidence" and
                (run.get("status") in {"queued","in_progress","waiting","requested","pending"}
                 or run.get("conclusion")=="success"))
    except (OSError,ValueError,KeyError,TypeError,urllib.error.URLError):
        return False


def attested_dispatch(token, *, env=None, opener=urllib.request.urlopen):
    env=os.environ if env is None else env
    now=int(time.time())
    if env.get("TRIGGER_UNIT")!=TIMER:
        return {"result":dispatch(token=token,opener=opener),"attested":False,
                "reason":"manual_or_unidentified_trigger"}
    trigger=env.get("TRIGGER_TIMER_REALTIME_USEC","")
    invocation=env.get("INVOCATION_ID","")
    if not trigger.isdecimal() or not re.fullmatch(r"[0-9a-f]{32}",invocation):
        return {"result":dispatch(token=token,opener=opener),"attested":False,
                "reason":"timer_identity_unavailable"}
    trigger_usec=int(trigger)
    if not 0<=now-trigger_usec//1_000_000<=120:
        return {"result":dispatch(token=token,opener=opener),"attested":False,
                "reason":"timer_identity_stale"}
    credential=Path(env["CREDENTIALS_DIRECTORY"])/CREDENTIAL
    state=Path(env["STATE_DIRECTORY"])/RECEIPT_STATE
    rid=None
    try:
        rid=_dispatch_id(token,WORKFLOW,{"vps_wake":"true"},opener=opener)
        run=_api(token,"/actions/runs/"+str(rid),opener=opener)
        sha=run.get("head_sha")
        if (run.get("id")!=rid or run.get("event")!="workflow_dispatch"
                or run.get("head_branch")!="main" or run.get("path")!=".github/workflows/"+WORKFLOW
                or not isinstance(sha,str) or not re.fullmatch(r"[0-9a-f]{40}",sha)):
            raise ValueError("source_identity_unavailable")
        if _recent_receipt(state,sha,token,opener=opener):
            return {"result":"accepted","run_id":rid,"attested":False,"receipt_recent":True}
        content=Path(__file__).read_bytes()
        blob=hashlib.sha1(("blob "+str(len(content))+"\0").encode()+content,
                          usedforsecurity=False).hexdigest()
        payload={"version":1,"repository":REPOSITORY,"workflow":".github/workflows/"+WORKFLOW,
                 "timer":TIMER,"invocation_id":invocation,"trigger_usec":trigger_usec,
                 "issued_at":int(time.time()),"run_id":rid,"source_sha":sha,"signer_blob":blob}
        envelope=_sign(payload,credential)
        receipt_id=_dispatch_id(token,RECEIPT_WORKFLOW,
            {"vps_wake_receipt":json.dumps(envelope,separators=(",",":"))},opener=opener)
        temp=state.with_suffix(".tmp")
        temp.write_text(json.dumps({"sha":sha,"receipt_run_id":receipt_id,
                                    "issued_at":payload["issued_at"]}),encoding="utf-8")
        temp.replace(state)
        return {"result":"accepted","run_id":rid,"receipt_run_id":receipt_id,"attested":True}
    except (OSError,ValueError,KeyError,TypeError,urllib.error.URLError,subprocess.SubprocessError):
        # The initial dispatch may already have been accepted. Never retry it,
        # never claim proof, and never print credential or response contents.
        return {"result":"attestation_unavailable","run_id":rid,"attested":False}


def main() -> int:
    token=os.environ.get("FACTORY_VPS_GITHUB_TOKEN","")
    if os.environ.get("CREDENTIALS_DIRECTORY") and os.environ.get("STATE_DIRECTORY"):
        receipt=attested_dispatch(token)
    else:
        receipt={"result":dispatch(token=token)}
    result=receipt["result"]
    print(json.dumps({
        **receipt,
        "component": "factory-vps-wake",
        "result": result,
        "workflow": WORKFLOW,
        "calls_to_paid_model": 0,
        "release_authorized": False,
    }, sort_keys=True))
    return 0 if result == "accepted" else 1


if __name__ == "__main__":
    sys.exit(main())

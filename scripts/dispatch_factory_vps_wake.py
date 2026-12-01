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
SERVICE="ai-product-factory-vps-wake.service"
MANAGER="org.freedesktop.systemd1"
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


class TimerIdentityUnavailable(ValueError):
    """Sanitized diagnostic; never expose bus response or environment."""


def _timer_require(condition, reason):
    if not condition:
        raise TimerIdentityUnavailable(reason)


def _manager_properties(unit, interface, properties):
    """Read fixed typed properties from PID 1 without inherited credentials."""
    _timer_require(isinstance(unit,str) and re.fullmatch(r"[a-zA-Z0-9_.-]{1,160}",unit),
                   "timer_manager_unit_invalid")
    path="/org/freedesktop/systemd1/unit/"+re.sub(
        r"[^A-Za-z0-9]",lambda m:"_%02x"%ord(m.group()),unit)
    try:
        result=subprocess.run(["/usr/bin/busctl","--system","--json=short",
            "--no-pager","--timeout=3s","get-property",MANAGER,path,
            MANAGER+"."+interface,*[name for name,_ in properties]],
            env={"PATH":"/usr/bin:/bin","LC_ALL":"C"},
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=5,check=True)
        _timer_require(0<len(result.stdout)<=8192,"timer_manager_response_invalid")
        rows=[json.loads(line) for line in result.stdout.decode("utf-8").splitlines()]
    except (OSError,UnicodeError,json.JSONDecodeError,subprocess.SubprocessError):
        raise TimerIdentityUnavailable("timer_manager_read_unavailable") from None
    _timer_require(len(rows)==len(properties),"timer_manager_response_invalid")
    values={}
    for (name,kind),row in zip(properties,rows):
        _timer_require(isinstance(row,dict) and set(row)=={"type","data"}
                       and row["type"]==kind,"timer_manager_response_invalid")
        value=row["data"]
        if kind in ("t","u"):
            valid=type(value) is int and 0<=value<(2**64 if kind=="t" else 2**32)
        elif kind=="s":
            valid=isinstance(value,str) and len(value)<=512
        elif kind=="ay":
            valid=(isinstance(value,list) and len(value)==16
                   and all(type(v) is int and 0<=v<=255 for v in value))
        elif kind=="as":
            valid=(isinstance(value,list) and len(value)<=32
                   and all(isinstance(v,str) and len(v)<=160 for v in value))
        else:
            valid=False
        _timer_require(valid,"timer_manager_response_invalid")
        values[name]=value
    return values


def manager_timer_activation(env, *, timer=TIMER, service=SERVICE,
                             read=None, process_id=None, clocks=None):
    """Bind live oneshot to timer transition, not best-effort trigger clocks.

    Reject manual start after a tick (waiting/elapsed), a timer fired while
    a manual process was already running (process predates trigger), stale
    manager state and wrong PID/invocation. Preserve original 120s window.
    """
    invocation=env.get("INVOCATION_ID","")
    _timer_require(env.get("TRIGGER_UNIT")==timer,"manual_or_unidentified_trigger")
    _timer_require(isinstance(invocation,str) and re.fullmatch(r"[0-9a-f]{32}",invocation)
                   and invocation!="0"*32,"timer_invocation_invalid")
    read=_manager_properties if read is None else read
    process_id=os.getpid() if process_id is None else process_id
    clocks=(lambda:(time.time_ns()//1000,time.monotonic_ns()//1000)) if clocks is None else clocks
    timer_fields=(("Id","s"),("ActiveState","s"),("SubState","s"),("Triggers","as"))
    time_fields=(("LastTriggerUSec","t"),("LastTriggerUSecMonotonic","t"),("Unit","s"))
    first=read(timer,"Unit",timer_fields)
    _timer_require(first=={"Id":timer,"ActiveState":"active","SubState":"running",
                            "Triggers":[service]},"timer_manager_not_running")
    trigger=read(timer,"Timer",time_fields)
    unit=read(service,"Unit",(("Id","s"),("ActiveState","s"),("SubState","s"),
                              ("InvocationID","ay"),("TriggeredBy","as")))
    proc=read(service,"Service",(("Type","s"),("MainPID","u"),("ExecMainPID","u"),
                   ("ExecMainStartTimestamp","t"),("ExecMainStartTimestampMonotonic","t")))
    _timer_require(unit=={"Id":service,"ActiveState":"activating","SubState":"start",
                         "InvocationID":list(bytes.fromhex(invocation)),
                         "TriggeredBy":[timer]} and proc["Type"]=="oneshot"
                   and type(process_id) is int and process_id>0
                   and proc["MainPID"]==proc["ExecMainPID"]==process_id
                   and trigger["Unit"]==service,"timer_manager_invocation_unbound")
    _timer_require(read(timer,"Unit",timer_fields)==first
                   and read(timer,"Timer",time_fields)==trigger,
                   "timer_manager_snapshot_changed")
    real,mono=clocks()
    t_real=trigger["LastTriggerUSec"]
    t_mono=trigger["LastTriggerUSecMonotonic"]
    p_real=proc["ExecMainStartTimestamp"]
    p_mono=proc["ExecMainStartTimestampMonotonic"]
    _timer_require(all(type(v) is int and v>0 for v in
                       (real,mono,t_real,t_mono,p_real,p_mono)),
                   "timer_manager_clock_invalid")
    limit=120_000_000
    _timer_require(0<=p_mono-t_mono<=limit and 0<=mono-p_mono<=limit
                   and 0<=mono-t_mono<=limit
                   and 0<=p_real-t_real<=limit and 0<=real-p_real<=limit
                   and 0<=real-t_real<=limit
                   and abs((real-t_real)-(mono-t_mono))<=2_000_000
                   and abs((p_real-t_real)-(p_mono-t_mono))<=2_000_000,
                   "timer_manager_clock_unbound")
    return {"invocation_id":invocation,"trigger_usec":t_real,
            "trigger_monotonic_usec":t_mono,"clock_source":"systemd_manager"}


def attested_dispatch(token, *, env=None, opener=urllib.request.urlopen):
    env=os.environ if env is None else env
    try:
        identity=manager_timer_activation(env)
    except TimerIdentityUnavailable as exc:
        # Unavailable/untrusted proof permits only the ordinary wake.
        return {"result":dispatch(token=token,opener=opener),"attested":False,
                "reason":str(exc)}
    trigger_usec=identity["trigger_usec"]
    invocation=identity["invocation_id"]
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
        issued_at=int(time.time())
        if not 0<=issued_at-trigger_usec//1_000_000<=120:
            return {"result":"accepted","run_id":rid,"attested":False,
                    "reason":"attestation_window_elapsed"}
        content=Path(__file__).read_bytes()
        blob=hashlib.sha1(("blob "+str(len(content))+"\0").encode()+content,
                          usedforsecurity=False).hexdigest()
        payload={"version":1,"repository":REPOSITORY,"workflow":".github/workflows/"+WORKFLOW,
                 "timer":TIMER,"invocation_id":invocation,"trigger_usec":trigger_usec,
                 "issued_at":issued_at,"run_id":rid,"source_sha":sha,"signer_blob":blob}
        envelope=_sign(payload,credential)
        receipt_id=_dispatch_id(token,RECEIPT_WORKFLOW,
            {"vps_wake_receipt":json.dumps(envelope,separators=(",",":"))},opener=opener)
        temp=state.with_suffix(".tmp")
        temp.write_text(json.dumps({"sha":sha,"receipt_run_id":receipt_id,
                                    "issued_at":payload["issued_at"]}),encoding="utf-8")
        temp.replace(state)
        return {"result":"accepted","run_id":rid,"receipt_run_id":receipt_id,"attested":True,
                "clock_source":identity["clock_source"],"trigger_usec":trigger_usec,
                "invocation_id":invocation}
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

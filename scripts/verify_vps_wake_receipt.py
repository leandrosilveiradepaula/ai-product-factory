#!/usr/bin/env python3
"""Validate a timer-signed exact run receipt before retaining it as an artifact."""
import json
import os
import time
from pathlib import Path
from ai_product_factory.existing_project_github_inventory import _get
from ai_product_factory.independent_vps_schedule_proof import (
    PUBLIC_KEY,REPOSITORY,source_run,verify_signature,verify_jobs,
    VpsScheduleProofBlocked,
)

def main():
    if (os.environ.get("GITHUB_REPOSITORY")!=REPOSITORY or
            os.environ.get("GITHUB_EVENT_NAME")!="workflow_dispatch" or
            os.environ.get("GITHUB_REF")!="refs/heads/main" or
            os.environ.get("GITHUB_RUN_ATTEMPT")!="1"):
        raise SystemExit("vps_observer_identity_invalid")
    event=Path(os.environ["GITHUB_EVENT_PATH"])
    if not 0<event.stat().st_size<=262144:
        raise SystemExit("vps_observer_event_invalid")
    raw=json.loads(event.read_text()).get("inputs",{}).get("vps_wake_receipt")
    if not isinstance(raw,str) or not 0<len(raw)<=4096:
        raise SystemExit("vps_observer_input_invalid")
    envelope=json.loads(raw)
    p=verify_signature(envelope,os.environ.get(PUBLIC_KEY,""))
    sha=os.environ["GITHUB_SHA"]
    token=os.environ["GITHUB_TOKEN"]
    get=lambda path:_get(token,path)
    # Wait only for the real source run; do not dispatch, rerun, or claim work.
    deadline=time.monotonic()+420
    while True:
        run=source_run(p,sha,get,completed=False)
        if run.get("status")=="completed":
            break
        if time.monotonic()>=deadline:
            raise SystemExit("vps_source_completion_timeout")
        time.sleep(10)
    source_run(p,sha,get)
    verify_jobs(run,get,{"schedule-probe","alerts"})
    output=Path(os.environ["RUNNER_TEMP"])/"factory-vps-wake-proof.json"
    output.write_text(json.dumps(envelope,sort_keys=True)+"\n",encoding="utf-8")
    print(json.dumps({"status":"signed_source_observed","source_run_id":p["run_id"],
                      "certification_granted":False,"paid_calls":0,"writes":0}))
    return 0

if __name__=="__main__":
    raise SystemExit(main())

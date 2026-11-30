#!/usr/bin/env python3
"""Decide whether the existing trusted OIDC preflight should refresh certification."""
import json
import os
from pathlib import Path
from ai_product_factory.admission_diagnostics import SupabaseAdmissionReader
from ai_product_factory.existing_project_github_inventory import _get as github_read
from ai_product_factory.github_auth import resolve_github_token
from ai_product_factory.product_readiness_certification import _source_snapshot
from ai_product_factory.readiness_refresh_admission import refresh_decision
from audit_global_readiness import resolve_observer_event, MAX_EVENT_BYTES

def main():
    repository=os.environ["GITHUB_REPOSITORY"]
    path=Path(os.environ["GITHUB_EVENT_PATH"])
    if not path.is_file() or not 0<path.stat().st_size<=MAX_EVENT_BYTES:
        raise ValueError("certification_refresh_event_invalid")
    event=json.loads(path.read_text(encoding="utf-8"))
    sha,_,kind=resolve_observer_event(event,repository)
    if kind!="certification_refresh":
        raise ValueError("certification_refresh_event_invalid")
    token=resolve_github_token(repository)
    get=lambda url:github_read(token,url)
    validation=_source_snapshot(repository=repository,assessed_commit=sha,github_get=get)["validation_run_id"]
    decision=refresh_decision(repository=repository,assessed_commit=sha,event=event,
        validation_run_id=validation,github_get=get,control_plane_get=SupabaseAdmissionReader()._get)
    print(json.dumps(decision,sort_keys=True))
    with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf-8") as output:
        output.write("run="+("true" if decision["run"] else "false")+"\n")
    return 0

if __name__=="__main__":
    raise SystemExit(main())

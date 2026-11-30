#!/usr/bin/env python3
"""Defer post-CI certification while the exact authenticated capture runs."""
import json
import os
from pathlib import Path
from ai_product_factory.existing_project_github_inventory import _get as github_read
from ai_product_factory.github_auth import resolve_github_token
from ai_product_factory.readiness_console_admission import console_capture_decision

def main():
    repository = os.environ["GITHUB_REPOSITORY"]
    event_path = Path(os.environ["GITHUB_EVENT_PATH"])
    if not event_path.is_file() or not 0 < event_path.stat().st_size <= 256*1024:
        raise ValueError("console_admission_event_invalid")
    event = json.loads(event_path.read_text(encoding="utf-8"))
    upstream = event.get("workflow_run") if isinstance(event, dict) else None
    sha = upstream.get("head_sha") if isinstance(upstream, dict) else None
    token = resolve_github_token(repository)
    decision = console_capture_decision(repository=repository, assessed_commit=sha,
        event=event, github_get=lambda path: github_read(token, path))
    content = json.dumps(decision, sort_keys=True)
    print(content)
    (Path(os.environ["RUNNER_TEMP"])/"factory-readiness-console-admission.json").write_text(content+"\\n", encoding="utf-8")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write("run="+("true" if decision["run"] else "false")+"\\n")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())

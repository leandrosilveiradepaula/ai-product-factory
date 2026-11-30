"""Read-only admission: do not race an exact official Console capture.

A deferral is NOT a certification, a PASS, a scheduler wake or a request to
provision another operator. The existing successful visual workflow_run is
the next trusted certification trigger. All proof checks remain unchanged.
"""
from __future__ import annotations
import re
from .visual_ci_source_bridge import REPOSITORY, REFRESH, REFRESH_PATH, VISUAL, VISUAL_PATH

SHA = re.compile(r"[0-9a-f]{40}\Z")
VALIDATE_PATH = ".github/workflows/validate.yml"
ACTIVE = frozenset({"queued", "in_progress", "waiting", "requested", "pending"})


def console_capture_decision(*, repository, assessed_commit, event, github_get):
    upstream = event.get("workflow_run") if isinstance(event, dict) else None
    if (repository != REPOSITORY or not isinstance(assessed_commit, str)
            or SHA.fullmatch(assessed_commit) is None or not isinstance(upstream, dict)
            or upstream.get("name") not in ("validate", REFRESH)
            or upstream.get("head_sha") != assessed_commit
            or upstream.get("head_branch") != "main"
            or upstream.get("status") != "completed" or upstream.get("conclusion") != "success"
            or not isinstance(upstream.get("repository"), dict)
            or upstream["repository"].get("full_name") != repository):
        raise ValueError("console_admission_event_invalid")
    expected = REFRESH_PATH if upstream["name"] == REFRESH else VALIDATE_PATH
    allowed = ("schedule", "workflow_dispatch") if upstream["name"] == REFRESH else ("push", "workflow_dispatch")
    if (upstream.get("path") != expected or upstream.get("event") not in allowed
            or type(upstream.get("id")) is not int or upstream["id"] <= 0):
        raise ValueError("console_admission_event_unbound")
    prefix = "/repos/" + repository
    main = github_get(prefix + "/git/ref/heads/main")
    if not isinstance(main, dict) or (main.get("object") or {}).get("sha") != assessed_commit:
        raise ValueError("console_admission_main_moved")
    query = (prefix + "/actions/workflows/authenticated-visual-evidence.yml/runs"
             "?branch=main&event=push&head_sha=" + assessed_commit + "&per_page=20")
    response = github_get(query)
    rows = response.get("workflow_runs") if isinstance(response, dict) else None
    count = response.get("total_count") if isinstance(response, dict) else None
    if not isinstance(rows, list) or type(count) is not int or not 0 <= count == len(rows) <= 20:
        raise ValueError("console_admission_inventory_unavailable")
    active = []
    seen = set()
    successful = False
    for row in rows:
        if (not isinstance(row, dict) or row.get("name") != VISUAL or row.get("path") != VISUAL_PATH
                or row.get("head_sha") != assessed_commit or row.get("head_branch") != "main"
                or row.get("event") != "push"
                or not isinstance(row.get("repository"), dict)
                or row["repository"].get("full_name") != repository
                or type(row.get("id")) is not int or row["id"] <= 0):
            raise ValueError("console_admission_capture_unbound")
        if row["id"] in seen:
            raise ValueError("console_admission_capture_duplicate")
        seen.add(row["id"])
        # Ignore reruns: their run ID is prohibited by the visual broker.
        if row.get("run_attempt") != 1:
            continue
        status = row.get("status")
        if status in ACTIVE:
            if row.get("conclusion") is not None:
                raise ValueError("console_admission_capture_state_invalid")
            active.append(row["id"])
        elif status == "completed":
            successful |= row.get("conclusion") == "success"
        else:
            raise ValueError("console_admission_capture_state_invalid")
    receipt = {"assessed_commit": assessed_commit, "paid_calls": 0, "writes": 0,
               "certification_granted": False}
    if active and not successful:
        return {**receipt, "run": False, "reason": "waiting_exact_console_capture",
                "capture_run_ids": sorted(active)}
    # Existing certifier must still verify every source, including historical
    # reuse, completed capture failure, absent registry, and current main.
    return {**receipt, "run": True, "reason": "independent_proof_verification_required"}

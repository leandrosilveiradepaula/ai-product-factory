"""Source-bound evidence that the current operational runbooks match a real run.

This verifies a bounded documentation criterion only. It does not claim a
production recovery, a release, or any other readiness domain.

Executable operational runbooks and commands are protected by exact Git blobs;
the product-finalization GOVERNANCE contract is separately mapped by the 19-item
requirements inventory. Adding a planning preface to that contract cannot
invalidate a previously executed schedule-probe and alert proof.
"""
from __future__ import annotations

import os
import re
from collections.abc import Callable, Mapping

from .product_readiness_certification import VerifiedCriterionEvidence
from .independent_native_schedule_proof import (
    NativeScheduleProofBlocked, select_native_schedule_proof,
)
from .independent_vps_schedule_proof import select_vps_schedule_proof, PUBLIC_KEY

REPOSITORY = "leandrosilveiradepaula/ai-product-factory"
OWNER_WORKFLOW = ".github/workflows/autonomous-runner.yml"
REQUIRED_JOBS = frozenset({"schedule-probe", "alerts"})
SOURCE_FILES = frozenset({
    ".github/workflows/autonomous-runner.yml",
    "src/ai_product_factory/schedule_probe.py",
    "docs/OPERATIONS.md", "docs/RELEASE_AUTONOMY.md",
    "src/ai_product_factory/runtime_cli.py",
    "src/ai_product_factory/operational_alerts.py",
    "src/ai_product_factory/external_webhook_recovery.py",
    "src/ai_product_factory/supabase_scheduler_liveness.py",
})
SHA = re.compile(r"[0-9a-f]{40}\Z")


class OperationsEvidenceBlocked(RuntimeError):
    pass


def _require(value: bool, code: str) -> None:
    if not value:
        raise OperationsEvidenceBlocked(code)


def _blobs(tree: object) -> dict[str, tuple[str, str]]:
    _require(isinstance(tree, dict) and tree.get("truncated") is False,
             "operations_tree_unavailable")
    rows = tree.get("tree")
    _require(isinstance(rows, list) and 0 < len(rows) <= 20_000,
             "operations_tree_invalid")
    found: dict[str, tuple[str, str]] = {}
    for row in rows:
        _require(isinstance(row, dict), "operations_tree_entry_invalid")
        path = row.get("path")
        if path not in SOURCE_FILES:
            continue
        blob, mode = row.get("sha"), row.get("mode")
        _require(row.get("type") == "blob" and isinstance(blob, str)
                 and SHA.fullmatch(blob) is not None and isinstance(mode, str)
                 and path not in found, "operations_source_blob_invalid")
        found[path] = (blob, mode)
    _require(set(found) == SOURCE_FILES, "operations_source_blob_missing")
    return found


def _upstream(event: Mapping[str, object], assessed_commit: str) -> int:
    run = event.get("workflow_run")
    _require(isinstance(run, dict) and run.get("name") == "validate"
             and run.get("path") == ".github/workflows/validate.yml"
             and run.get("event") == "push" and run.get("status") == "completed"
             and run.get("conclusion") == "success"
             and run.get("head_sha") == assessed_commit
             and run.get("head_branch") == "main" and run.get("run_attempt") == 1
             and isinstance(run.get("repository"), dict)
             and run["repository"].get("full_name") == REPOSITORY,
             "operations_upstream_validate_invalid")
    run_id = run.get("id")
    _require(type(run_id) is int and run_id > 0, "operations_upstream_run_invalid")
    return run_id


def verify_operations_runbook(*, repository: str, assessed_commit: str,
                              github_get: Callable[[str], object],
                              environment: Mapping[str, str] | None = None,
                              event_payload: Mapping[str, object] | None = None,
                             control_plane_get=None) -> VerifiedCriterionEvidence:
    env = os.environ if environment is None else environment
    _require(repository == REPOSITORY and isinstance(assessed_commit, str)
             and SHA.fullmatch(assessed_commit) is not None,
             "operations_repository_or_sha_invalid")
    _require(env.get("GITHUB_ACTIONS") == "true"
             and env.get("GITHUB_REPOSITORY") == REPOSITORY
             and env.get("GITHUB_EVENT_NAME") == "workflow_run"
             and env.get("GITHUB_REF") == "refs/heads/main"
             and env.get("GITHUB_WORKFLOW_REF") == REPOSITORY + "/" + OWNER_WORKFLOW + "@refs/heads/main"
             and str(env.get("GITHUB_RUN_ID", "")).isdecimal(),
             "operations_certifier_identity_invalid")
    if event_payload is None:
        import json
        from pathlib import Path
        event_path = env.get("GITHUB_EVENT_PATH", "")
        _require(bool(event_path), "operations_event_path_missing")
        event_payload = json.loads(Path(event_path).read_text(encoding="utf-8"))
    _require(isinstance(event_payload, Mapping), "operations_event_payload_invalid")
    upstream_id = _upstream(event_payload, assessed_commit)
    prefix = "/repos/" + REPOSITORY
    current_id = int(env["GITHUB_RUN_ID"])
    current = github_get(prefix + "/actions/runs/" + str(current_id))
    _require(isinstance(current, dict) and current.get("id") == current_id
             and current.get("name") == "Factory autonomous runner"
             and current.get("path") == OWNER_WORKFLOW and current.get("event") == "workflow_run"
             and current.get("head_sha") == assessed_commit and current.get("head_branch") == "main"
             and current.get("run_attempt") == 1 and current.get("status") in {"queued", "in_progress", "completed"}
             and (current.get("status") != "completed" or current.get("conclusion") == "success"),
             "operations_certifier_run_unbound")
    try:
        source_proof = select_native_schedule_proof(
            repository=repository,
            assessed_commit=assessed_commit,
            github_get=github_get,
            source_files=SOURCE_FILES,
            required_jobs=REQUIRED_JOBS,
        )
    except NativeScheduleProofBlocked as exc:
        if str(exc)!="no_matching_native_schedule_proof" or not env.get(PUBLIC_KEY):
            raise OperationsEvidenceBlocked(str(exc)) from exc
        try:
            source_proof=select_vps_schedule_proof(repository=repository,assessed_commit=assessed_commit,
                github_get=github_get,source_files=SOURCE_FILES,required_jobs=REQUIRED_JOBS,
                control_plane_get=control_plane_get,environment=env)
        except NativeScheduleProofBlocked as failure:
            raise OperationsEvidenceBlocked(str(failure)) from failure
    source_run_id = source_proof.run_id
    source_sha = source_proof.source_sha
    source_blobs = source_proof.source_blobs
    latest = github_get(prefix + "/git/ref/heads/main")
    _require(isinstance(latest, dict) and isinstance(latest.get("object"), dict)
             and latest["object"].get("sha") == assessed_commit, "operations_main_drift")
    return VerifiedCriterionEvidence(
        domain="documentation", criterion="operations", repository=repository,
        assessed_commit=assessed_commit, verification_state="reviewed",
        source=("github-native-scheduled-operations-runbook:" if source_proof.source_kind=="github_native"
                else "vps-systemd-attested-ops:") + str(source_run_id),
        evidence=("https://github.com/" + repository + "/actions/runs/" + str(current_id) + "#sha=" + assessed_commit,),
        retained_receipt={**({"source_kind":source_proof.source_kind,"attestation":source_proof.attestation}
                              if source_proof.attestation is not None else {}),"scope": "exact_operational_runbooks_and_executable_commands_only",
                          "governance_contract_proved_by_this_criterion": False,
                          "source_run_id": source_run_id, "source_sha": source_sha,
                          "source_jobs": sorted(REQUIRED_JOBS), "upstream_validate_run_id": upstream_id,
                          "source_blobs": {k: list(v) for k, v in sorted(source_blobs.items())},
                          "assessed_commit": assessed_commit},
    )

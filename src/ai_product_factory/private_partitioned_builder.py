"""Bounded, atomic file-by-file implementation for the verified zero-price lane.

Paid and legacy execution retain their existing contract. Every subrequest is
metered through the same provider, with a live lease checkpoint and finite
call/time budget. No partial output, commit, or release is accepted.
"""
from __future__ import annotations

from copy import deepcopy
from decimal import Decimal
import json
import re
import time

from .execution_worker import ImplementationArtifact
from .model_executor import ModelRequest, ModelRole
from .models import ExecutionRoute
from .private_chat_provider import SqlInfodiveProvider
from .private_model_metering import MeteredPrivateProvider
from .work_unit_context import enforce_write_scopes, redact_repository_text


def _safe_literal(path: str) -> bool:
    return (isinstance(path, str) and bool(re.fullmatch(r"[A-Za-z0-9_./()\-]+", path))
            and not any(part in ("", ".", "..") or part.startswith(".")
                        for part in path.split("/"))
            and "." in path.rsplit("/", 1)[-1])


class IncompletePartitionJSON(ValueError):
    """Malformed syntax only; never treat duplicate keys or unsafe edits as repairable."""


def _decode(raw: str) -> dict:
    def unique(pairs):
        out = {}
        for k, v in pairs:
            if k in out:
                raise ValueError("duplicate key in partition output")
            out[k] = v
        return out
    def nonfinite(_):
        raise ValueError("nonfinite partition output")
    value = raw.strip()
    if value.startswith("```json\n") and value.endswith("\n```"):
        value = value[len("```json\n"):-len("\n```")]
    try:
        out = json.loads(value, object_pairs_hook=unique, parse_constant=nonfinite)
    except json.JSONDecodeError as exc:
        raise IncompletePartitionJSON("partition output is not complete JSON") from exc
    if not isinstance(out, dict):
        raise ValueError("partition output is not an object")
    return out


def _schema(path: str) -> dict:
    fields = {
        "path": {"type": "string", "enum": [path]},
        "status": {"type": "string", "enum": ["complete", "continue", "unchanged", "blocked"]},
        "content": {"type": "string"},
        "edits": {"type": "array", "items": {
            "type": "object", "properties": {
                "anchor": {"type": "string"}, "replacement": {"type": "string"}},
            "required": ["anchor", "replacement"], "additionalProperties": False}},
        "summary": {"type": "string"},
        "remaining": {"type": "string"},
        "blocked_reason": {"type": "string"},
        "decision_needed": {"type": ["object", "null"], "properties": {
            "decision_kind": {"type": "string", "enum": ["material_requirement_change"]},
            "question": {"type": "string"}, "why_needed": {"type": "string"},
            "governance_path": {"type": "string", "enum": ["AGENTS.md", "docs/codex/CURRENT_TASK.md"]},
            "governance_quote": {"type": "string"}},
            "required": ["decision_kind", "question", "why_needed", "governance_path", "governance_quote"],
            "additionalProperties": False},
    }
    return {"type": "object", "properties": fields, "required": list(fields),
            "additionalProperties": False}


def _apply(row: dict, prior: str | None) -> str:
    content, edits = row["content"], row["edits"]
    if not isinstance(content, str) or not isinstance(edits, list) or len(edits) > 64:
        raise ValueError("invalid partition edit format")
    if edits:
        if content or not isinstance(prior, str):
            raise ValueError("anchor edits require an existing complete source")
        spans = []
        for edit in edits:
            if not isinstance(edit, dict) or set(edit) != {"anchor", "replacement"}:
                raise ValueError("invalid partition anchor")
            anchor, replacement = edit["anchor"], edit["replacement"]
            if (not isinstance(anchor, str) or not anchor or not isinstance(replacement, str)
                    or anchor == replacement or prior.count(anchor) != 1):
                raise ValueError("partition anchor missing, ambiguous or unchanged")
            start = prior.index(anchor)
            spans.append((start, start + len(anchor), replacement))
        spans.sort()
        if any(a[1] > b[0] for a, b in zip(spans, spans[1:])):
            raise ValueError("partition anchors overlap")
        content = prior
        for start, end, replacement in reversed(spans):
            content = content[:start] + replacement + content[end:]
    if not content.strip() or content == prior:
        raise ValueError("partition output file is empty or unchanged")
    if len(content.encode("utf-8")) > 100_000:
        raise ValueError("partition output exceeds per-file size budget")
    if redact_repository_text(content) != content:
        raise PermissionError("partition output contains a credential-like value")
    return content


class PartitionedPrivateProducer:
    def __init__(self, executor, fallback, *, checkpoint, deadline, timeout_seconds,
                 max_tokens, clock=time.monotonic):
        self.executor = executor
        self.fallback = fallback
        self.checkpoint = checkpoint
        self.deadline = deadline
        self.timeout_seconds = timeout_seconds
        self.max_tokens = max_tokens
        self.clock = clock

    def produce(self, item):
        packet = getattr(item, "context_packet", None)
        repo = packet.get("repository") if isinstance(packet, dict) else None
        # Preserve paid, broad legacy, imported and repair contracts.
        if (not getattr(item, "change_set_id", None)
                or not isinstance(repo, dict) or repo.get("project_kind") != "greenfield"
                or not isinstance(packet.get("journey_request"), dict)
                or packet.get("repair", {}).get("repair_kind")):
            return self.fallback.produce(item)
        scopes = repo.get("write_scopes")
        if (not isinstance(scopes, list) or not scopes
                or any(not _safe_literal(p) for p in scopes)
                or len(scopes) != len(set(scopes))):
            raise PermissionError("partitioned V2 work requires exact file scopes; replan broad scopes")
        if tuple(scopes) != tuple(item.write_scopes):
            raise PermissionError("partition scope differs from frozen work unit")
        original = packet.get("repository_snapshot")
        new_paths = repo.get("verified_new_file_paths", [])
        if (not isinstance(original, dict) or not isinstance(new_paths, list)
                or any(p not in scopes or p in original for p in new_paths)
                or any(p not in original and p not in new_paths for p in scopes)):
            raise PermissionError("partition target lacks complete pinned source or new-file admission")
        if any(not isinstance(original[p], str)
               or "[CONTEXT_EXCERPT" in original[p]
               or "[REDACTED_SECRET]" in original[p]
               or "[REDACTED_SUPABASE_SECRET_PREFIX]" in original[p]
               for p in scopes if p in original):
            raise PermissionError("partition target is incomplete or redacted")
        # Keep code first, then tests, then operational documentation. Stable
        # original order within each class preserves the planning preference.
        def kind(path):
            if path.endswith(".md"):
                return 2
            if ("/tests/" in "/" + path or path.startswith(("tests/", "test/", "scripts/"))
                    or ".test." in path or ".spec." in path or "/e2e/" in path):
                return 1
            return 0
        ordered = sorted(scopes, key=kind)
        limit = self.executor.budget.max_primary_calls_per_task
        used = lambda: self.executor.calls_used(item.task_id, ModelRole.PRIMARY)
        if len(ordered) > limit - used():
            raise ValueError("partition work exceeds existing per-task call budget; split plan")
        staged = {}
        notes = []
        # At most one extra fragment retry per file after an output-cap failure.
        for i, path in enumerate(ordered):
            remaining = ""
            retried_format = False
            discarded_reason = ""
            while True:
                remaining_files = len(ordered) - i - 1
                available = limit - used()
                if available <= remaining_files:
                    raise ValueError("partition call budget cannot complete remaining work")
                may_continue = available > remaining_files + 1
                if self.clock() + self.timeout_seconds + 30 >= self.deadline:
                    raise RuntimeError("partition time budget cannot safely complete next model call")
                self.checkpoint()
                context = deepcopy(packet)
                original_hash = context.pop("sha256", None)
                context["original_context_sha256"] = original_hash
                context["repository"]["write_scopes"] = [path]
                context["repository_snapshot"] = {**original, **staged}
                context["partition"] = {
                    "target": path, "ordered_targets": ordered,
                    "completed_targets": ordered[:i],
                    "staged_files_are_uncommitted_proposals": True,
                    "prior_summaries": notes,
                    "remaining_work_in_target": remaining,
                    "continuation_available": may_continue,
                    "previous_response_discarded_reason": discarded_reason,
                }
                encoded = json.dumps(context, ensure_ascii=False)
                if len(encoded.encode("utf-8")) > 200_000:
                    raise ValueError("partition input exceeds safe context budget")
                # A compact target response, not a full work-unit response.
                target_tokens = min(2200, max(300, self.max_tokens // 2))
                if retried_format:
                    target_tokens = min(target_tokens, 1200)
                objective = (
                    "Implement ONLY the exact target file in partition.target as part of the approved work unit. "
                    "Keep all acceptance criteria, immutable journey request, repository governance, "
                    "approved human decisions and security constraints authoritative. Earlier staged files "
                    "are uncommitted proposals to coordinate interfaces, NOT evidence of tests or release. "
                    "Return exactly the requested JSON object, no prose. Keep summary short. "
                    "For existing files use unique verbatim nonoverlapping anchors and empty content; "
                    "for a new file return complete initial content. "
                    "If more code is needed and continuation_available is true, return status=continue "
                    "with a coherent staged edit and concise remaining instructions; do not emit a cut-off "
                    "JSON object. The next request sees the staged version. "
                    "Use status=complete only when the target is finished, status=unchanged only for "
                    "an existing file needing no edits, with a specific reason in summary. "
                    "For real governance blockers use status=blocked, empty content/edits, blocked_reason; "
                    "decision_needed only for an exact quoted material governance restriction. "
                    "No other file, test weakening, credentials, access expansion, remote migration, "
                    "deployment or production merge. Prefer short synthetic test tokens. "
                    "If previous_response_discarded_reason is present, do not reconstruct the rejected "
                    "response; make a smaller coherent exact-anchor edit from the pinned/staged source. "
                    "Finish the entire JSON object before the output limit. "
                    f"Target no more than {target_tokens} output tokens."
                )
                result = self.executor.execute(ExecutionRoute.DIRECT, ModelRequest(
                    task_id=item.task_id, run_id=item.run_id, objective=objective,
                    context=encoded, files=(path,), output_schema=_schema(path),
                    constraints=("Only this exact file may change.",
                                 "Do not include secrets or alter authorized security boundaries.",
                                 "Keep native tests and independent delivery gates intact.")))
                self.checkpoint()
                if result.output_limit_reached or result.output_truncated:
                    if retried_format or not may_continue:
                        raise ValueError("partition output reached provider limit; no partial artifact accepted")
                    retried_format = True
                    discarded_reason = "provider output cap"
                    # Discard the entire response, retain the last VALID staged
                    # state and remaining-work instruction, and spend at most
                    # one extra call on this target under the existing budget.
                    continue
                try:
                    row = _decode(result.output)
                except IncompletePartitionJSON:
                    # Some private backends return syntactically incomplete
                    # JSON with finish_reason=stop below the requested limit.
                    # This is an output-format failure, not permission to
                    # salvage partial content or relax semantic validation.
                    if retried_format or not may_continue:
                        raise
                    retried_format = True
                    discarded_reason = "incomplete JSON"
                    continue
                if set(row) != set(_schema(path)["required"]) or row["path"] != path:
                    raise PermissionError("partition response exceeds exact target contract")
                for key in ("status", "summary", "remaining", "blocked_reason"):
                    if not isinstance(row[key], str) or redact_repository_text(row[key]) != row[key]:
                        raise ValueError("invalid partition status or unsafe summary")
                if not row["summary"].strip() or len(row["summary"]) > 1000 or len(row["remaining"]) > 1000:
                    raise ValueError("partition summary or continuation is invalid")
                status = row["status"]
                if status == "blocked":
                    if row["content"] != "" or row["edits"] != [] or not row["blocked_reason"].strip() or row["remaining"]:
                        raise ValueError("invalid partition blocker")
                    decision = row["decision_needed"]
                    if decision is not None and (not isinstance(decision, dict)
                        or set(decision) != {"decision_kind","question","why_needed","governance_path","governance_quote"}):
                        raise ValueError("invalid partition decision")
                    # Discard every in-memory staged change.
                    return ImplementationArtifact(row["summary"], {}, "", "", "",
                                                  row["blocked_reason"], decision)
                if row["blocked_reason"] or row["decision_needed"] is not None:
                    raise ValueError("partition output mixes edits and blocker")
                if status == "unchanged":
                    if path not in original or path in staged or row["content"] != "" or row["edits"] != [] or row["remaining"]:
                        raise ValueError("unchanged is not valid for new or incomplete targets")
                    notes.append(path + ": unchanged — " + row["summary"])
                    break
                if status not in ("complete", "continue"):
                    raise ValueError("unknown partition status")
                if status == "continue":
                    if not row["remaining"].strip() or not may_continue or limit-used() <= remaining_files:
                        raise ValueError("partition continuation exceeds existing call budget")
                elif row["remaining"]:
                    raise ValueError("completed partition contains unfinished work")
                staged[path] = _apply(row, staged.get(path, original.get(path)))
                if sum(len(v.encode("utf-8")) for v in staged.values()) > 200_000:
                    raise ValueError("partition artifact exceeds total byte budget")
                if status == "continue":
                    remaining = row["remaining"]
                    continue
                notes.append(path + ": " + row["summary"])
                break
        self.checkpoint()
        if not staged:
            raise ValueError("partition work produced no implementation files")
        enforce_write_scopes(staged.keys(), scopes)
        return ImplementationArtifact("\n".join(notes), staged,
            "feat: complete authorized bounded work unit",
            item.title, "Atomic file-by-file implementation; independent validation remains required.")


def select_partitioned_private_producer(executor, fallback, *, checkpoint, deadline):
    provider = executor.primary
    if (not isinstance(provider, MeteredPrivateProvider)
            or not isinstance(provider.underlying, SqlInfodiveProvider)
            or provider.pricing.input_rate != Decimal(0)
            or provider.pricing.output_rate != Decimal(0)):
        return fallback
    return PartitionedPrivateProducer(
        executor, fallback, checkpoint=checkpoint, deadline=deadline,
        timeout_seconds=provider.underlying.config.timeout_seconds,
        max_tokens=provider.underlying.config.max_tokens)

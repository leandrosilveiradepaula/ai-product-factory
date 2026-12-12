"""Compact, exact-source edit protocol for the metered zero-price private lane.

The old nested envelope and repeated opaque boundary IDs consumed substantial
context. This model-only projection never changes the authoritative packet,
write scopes, source text, model budget or commit/review path. Numeric offsets
are translated into the existing deterministic, content-bound range validator.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json

from .pinned_line_edits import PinnedLineSource
from .work_unit_context import redact_repository_text

PROTOCOL = "private_exact_edit_v2"
_READONLY_BUDGET = 10_000
_READONLY_FILE_BUDGET = 4_000
_GOVERNANCE = {"AGENTS.md", "docs/codex/CURRENT_TASK.md"}
_STATES = ("complete", "continue", "unchanged", "blocked")


class CompactEditFormatError(ValueError):
    """Only recoverable wire-shape errors; never carries model-supplied text."""


def source_token(path, prior):
    return "new" if prior is None else PinnedLineSource(path, prior).prefix


def _clip(text, limit):
    raw = text.encode("utf-8")
    if len(raw) <= limit:
        return text, True
    half = max(0, (limit - 80) // 2)
    if half == 0:
        return "", False
    head = raw[:half].decode("utf-8", errors="ignore")
    tail = raw[-half:].decode("utf-8", errors="ignore")
    return head + "\n[READ_ONLY_EXCERPT: middle omitted]\n" + tail, False


def project_context(context, path, prior, staged_paths):
    """Full target; bounded, explicitly read-only excerpts of other files.

    Governance and every non-source field are retained verbatim. Never treat
    omitted optional source as an absence proof. Only the single frozen
    target may be written; source_token binds every edit to the current view.
    """
    out = deepcopy(context)
    snapshot = out.pop("repository_snapshot")
    out["private_partition_protocol"] = PROTOCOL
    source = None if prior is None else PinnedLineSource(path, prior)
    out["target_source"] = {
        "path": path, "base": source_token(path, prior),
        "source_sha256": None if source is None else sha256(prior.encode("utf-8")).hexdigest(),
        "rows": [] if source is None else [[i, line] for i, line in enumerate(source.lines)],
        "eof": 0 if source is None else len(source.lines),
        "new_file": source is None,
    }
    readonly = {}
    inventory = []
    remaining = _READONLY_BUDGET
    ordered = sorted((p for p in snapshot if p != path),
                     key=lambda p: (0 if p in _GOVERNANCE else
                                    1 if p in staged_paths else 2, p))
    for other in ordered:
        text = snapshot[other]
        if not isinstance(text, str):
            raise PermissionError("private edit readonly context is invalid")
        raw = text.encode("utf-8")
        if other in _GOVERNANCE:
            excerpt, full = text, True
        else:
            excerpt, full = _clip(text, min(remaining, _READONLY_FILE_BUDGET))
            remaining -= len(excerpt.encode("utf-8"))
        if excerpt:
            readonly[other] = excerpt
        inventory.append({"path": other, "sha256": sha256(raw).hexdigest(),
                          "bytes": len(raw),
                          "view": "full" if full else "excerpt" if excerpt else "omitted",
                          "staged": other in staged_paths})
    out["repository_snapshot"] = readonly
    out["readonly_inventory"] = inventory
    return out


def response_schema(path, prior, decision_schema):
    string = {"type": "string"}
    payload = "content" if prior is None else "edits"
    fields = {
        "path": {"type": "string", "enum": [path]},
        "base": {"type": "string", "enum": [source_token(path, prior)]},
        "status": {"type": "string", "enum": list(_STATES)},
        payload: string if prior is None else {
            "type": "array", "maxItems": 64,
            "items": {"type": "object", "properties": {
                "start": {"type": "integer"}, "end": {"type": "integer"},
                "replacement": string}, "required": ["start", "end", "replacement"],
                "additionalProperties": False}},
        "note": string,
        "decision_needed": decision_schema,
    }
    return {"type": "object", "properties": fields,
            "required": ["path", "base", "status", payload, "note"],
            "additionalProperties": False}


def objective(path, prior, target_tokens):
    base = source_token(path, prior)
    payload = ('"content":"complete new file text"' if prior is None else
               '"edits":[{"start":0,"end":0,"replacement":"new code with line endings"}]')
    return (
        "Implement the authorized work unit for ONE file. Read objective and acceptance criteria "
        "in context; preserve the immutable request, governance, constraints and human decisions. "
        "Other source files are read-only; inventory marks excerpts/omissions, not absence. "
        "Return a single JSON object, no prose. Example shape (replace the illustrative code): "
        '{"path":' + json.dumps(path) + ',"base":"' + base +
        '","status":"complete",' + payload + ',"note":"what changed"} . '
        + ("New file: use complete nonempty content. " if prior is None else
           "Existing file: target_source.rows contain exact zero-based line offsets. "
           "Each edit replaces [start,end); equal offsets insert before that line; eof is after "
           "the last line. Include necessary line endings. No full file content, overlap or "
           "guessing other files. All edits use the current unchanged target view. ")
        + "For further coherent fragments use status=continue and note the remaining work "
        "only if continuation_available is true. For unchanged existing file use edits=[] "
        "and a specific note. For a real blocker use status=blocked with empty edits/content "
        "and reason in note; optional decision_needed only for an exact governance restriction. "
        "No other paths, credentials, test weakening, access changes, deployment or production merge. "
        "If a previous response was discarded, construct a fresh valid response from the current "
        "view, never reconstruct rejected output. Complete the JSON before the limit. "
        f"Target at most {target_tokens} output tokens."
    )


def assert_no_secret(value):
    if isinstance(value, str):
        if redact_repository_text(value) != value:
            raise PermissionError("unsafe private edit response")
    elif isinstance(value, dict):
        for key, item in value.items():
            assert_no_secret(key)
            assert_no_secret(item)
    elif isinstance(value, list):
        for item in value:
            assert_no_secret(item)


def normalize_response(row, *, path, prior):
    """Convert an exact, simpler response to the established strict envelope.

    Wrong target/base, unknown fields, credentials, unsafe ranges and mixed
    blockers are never repaired or retried. Only missing/invalid wire types
    and empty edit payloads can request one bounded fresh answer. The existing
    range materializer still checks overlaps, unchanged output, byte limits
    and full output redaction.
    """
    assert_no_secret(row)
    base = source_token(path, prior)
    payload = "content" if prior is None else "edits"
    required = {"path", "base", "status", payload, "note"}
    if set(row) - (required | {"decision_needed"}):
        raise PermissionError("private edit response exceeds exact target contract")
    if ("path" in row and row["path"] != path) or ("base" in row and row["base"] != base):
        raise PermissionError("private edit target or base mismatch")
    if required - set(row):
        raise CompactEditFormatError("missing required compact edit fields")
    status, note, value = row["status"], row["note"], row[payload]
    decision = row.get("decision_needed")
    if (status not in _STATES or not isinstance(note, str)
            or not note.strip() or len(note) > 1000):
        raise CompactEditFormatError("invalid compact edit status or note")
    if decision is not None and status != "blocked":
        raise PermissionError("private edit mixes decision and implementation")
    if prior is None:
        if not isinstance(value, str):
            raise CompactEditFormatError("new target requires string content")
        empty = not value
        change = {"content": value}
    else:
        if not isinstance(value, list):
            raise CompactEditFormatError("existing target requires an edits array")
        if len(value) > 64:
            raise PermissionError("private edit range count exceeded")
        source = PinnedLineSource(path, prior)
        edits = []
        for edit in value:
            if not isinstance(edit, dict):
                raise CompactEditFormatError("line edit requires an object")
            keys = {"start", "end", "replacement"}
            if set(edit) - keys:
                raise PermissionError("private edit contains unknown range fields")
            if keys - set(edit):
                raise CompactEditFormatError("line edit missing required fields")
            start, end, replacement = edit["start"], edit["end"], edit["replacement"]
            if type(start) is not int or type(end) is not int or not isinstance(replacement, str):
                raise CompactEditFormatError("line edit offsets must be integers and replacement text")
            if not 0 <= start <= end <= len(source.lines):
                raise PermissionError("private edit range outside exact source")
            edits.append({"start": source.boundary(start), "end": source.boundary(end),
                          "replacement": replacement})
        empty = not edits
        change = {"edits": edits}
    if status in ("complete", "continue") and empty:
        raise CompactEditFormatError("implementation status requires a nonempty change")
    if status in ("blocked", "unchanged") and not empty:
        raise PermissionError("private edit mixes non-write status and changes")
    return {"path": path, "status": status,
            "change": None if empty else change, "summary": note,
            "remaining": note if status == "continue" else "",
            "blocked_reason": note if status == "blocked" else "",
            "decision_needed": decision}

"""Exact-path deterministic edits over the complete, pinned source.

The model selects opaque boundaries instead of copying old source into its
output. No generated anchor text is searched or silently normalized. Labels
are scoped to path and content and are regenerated after a staged continuation.
The original packet is never changed by this model-facing view.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256

from .work_unit_context import redact_repository_text

_MAX_FILE_BYTES = 100_000
_MAX_EDITS = 64
_MARKERS = ("[CONTEXT_EXCERPT", "[REDACTED_SECRET]", "[REDACTED_SUPABASE_SECRET_PREFIX]")
RANGE_INSTRUCTIONS = (
    "For any path in source_lines, its complete exact source is supplied there rather than "
    "duplicated in repository_snapshot. Other files remain context only. "
    "Use source_lines for the exact target. Each row starts with a boundary ID "
    "immediately BEFORE that source line; eof is the boundary after the last line. "
    "A range edit has start, end, replacement. Copy the exact boundary IDs, "
    "not source text or guessed line numbers. Replace the half-open range "
    "[start,end); start=end inserts at that boundary. Include all necessary "
    "line endings and indentation in replacement. Edits refer to the same "
    "unmodified numbered source for this response. Do not overlap or reuse "
    "a start boundary. No full content field for an existing file."
)


def _object(properties: dict, *, nullable: bool = False) -> dict:
    return {
        "type": ["object", "null"] if nullable else "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def change_schema(*, existing: bool) -> dict:
    """Exactly one representation for a file's proven source state."""
    if not existing:
        return _object({"content": {"type": "string"}}, nullable=True)
    return _object({"edits": {"type": "array", "items": _object({
        "start": {"type": "string"}, "end": {"type": "string"},
        "replacement": {"type": "string"},
    })}}, nullable=True)


def _validate_output(content: str, original: str | None) -> str:
    if not isinstance(content, str) or not content.strip() or content == original:
        raise ValueError("implementation file is empty or unchanged")
    if len(content.encode("utf-8")) > _MAX_FILE_BYTES:
        raise ValueError("implementation output exceeds per-file size budget")
    if redact_repository_text(content) != content or any(m in content for m in _MARKERS):
        raise PermissionError("implementation output contains a credential-like or redacted value")
    return content


@dataclass(frozen=True)
class PinnedLineSource:
    path: str
    text: str

    def __post_init__(self):
        if (not isinstance(self.text, str) or any(m in self.text for m in _MARKERS)
                or redact_repository_text(self.text) != self.text):
            raise PermissionError("line source is incomplete or redacted")
        if len(self.text.encode("utf-8")) > _MAX_FILE_BYTES:
            raise ValueError("line source exceeds per-file size budget")

    @property
    def lines(self) -> list[str]:
        # splitlines(keepends=True) preserves LF, CRLF and final unterminated
        # lines exactly; materialization joins original slices without reflow.
        return self.text.splitlines(keepends=True)

    @property
    def prefix(self) -> str:
        return sha256((self.path + "\0" + self.text).encode("utf-8")).hexdigest()[:12]

    def boundary(self, index: int) -> str:
        return f"{self.prefix}:{index}"

    def view(self) -> dict:
        lines = self.lines
        prefix = self.prefix
        return {
            "source_sha256": sha256(self.text.encode("utf-8")).hexdigest(),
            "rows": [[f"{prefix}:{index}", line] for index, line in enumerate(lines)],
            "eof": f"{prefix}:{len(lines)}",
        }

    def apply(self, edits: object) -> str:
        if not isinstance(edits, list) or not 1 <= len(edits) <= _MAX_EDITS:
            raise ValueError("invalid or empty line range edits")
        lines = self.lines
        prefix = self.prefix
        boundaries = {f"{prefix}:{index}": index for index in range(len(lines) + 1)}
        spans: list[tuple[int, int, str]] = []
        for edit in edits:
            if not isinstance(edit, dict) or set(edit) != {"start", "end", "replacement"}:
                raise ValueError("invalid line range edit")
            start, end, replacement = edit["start"], edit["end"], edit["replacement"]
            if (not isinstance(start, str) or not isinstance(end, str)
                    or start not in boundaries or end not in boundaries
                    or not isinstance(replacement, str)):
                raise ValueError("line range boundary not in the current pinned source")
            a, b = boundaries[start], boundaries[end]
            if a > b or replacement == "".join(lines[a:b]):
                raise ValueError("line range is reversed or unchanged")
            if len(replacement.encode("utf-8")) > _MAX_FILE_BYTES:
                raise ValueError("line replacement exceeds per-file size budget")
            spans.append((a, b, replacement))
        spans.sort(key=lambda span: (span[0], span[1]))
        if any(a[0] == b[0] or a[1] > b[0] for a, b in zip(spans, spans[1:])):
            raise ValueError("line range edits overlap or reuse a start boundary")
        parts: list[str] = []
        cursor = 0
        size = 0
        for a, b, replacement in spans:
            segment = "".join(lines[cursor:a]) + replacement
            size += len(segment.encode("utf-8"))
            if size > _MAX_FILE_BYTES:
                raise ValueError("implementation output exceeds per-file size budget")
            parts.append(segment)
            cursor = b
        parts.extend(lines[cursor:])
        return _validate_output("".join(parts), self.text)


def compact_line_context(context: dict, paths: tuple[str, ...]) -> dict:
    """Expose complete source exactly once in a derived model-only packet.

    Keep raw governance documents verbatim for authorization and never change
    the original packet or its durable hash. Earlier staged sources that are
    not the current target remain available to coordinate interfaces.
    """
    snapshot = context["repository_snapshot"]
    projected = dict(context)
    if "sha256" in projected:
        projected["original_context_sha256"] = projected.pop("sha256")
    views = {path: PinnedLineSource(path, snapshot[path]).view()
             for path in paths if path in snapshot}
    governance = {"AGENTS.md", "docs/codex/CURRENT_TASK.md"}
    projected["repository_snapshot"] = {
        path: text for path, text in snapshot.items()
        if path not in views or path in governance
    }
    projected["source_lines"] = views
    return projected


def materialize_change(path: str, prior: str | None, change: object) -> str:
    if not isinstance(change, dict):
        raise ValueError("invalid implementation file change")
    if prior is None:
        if set(change) != {"content"}:
            raise ValueError("new file requires only complete content")
        return _validate_output(change["content"], None)
    if set(change) != {"edits"}:
        raise ValueError("existing file requires only line range edits")
    return PinnedLineSource(path, prior).apply(change["edits"])

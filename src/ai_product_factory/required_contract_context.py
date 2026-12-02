"""Complete, pinned, read-only contract dependencies from a durable work unit.

A literal declaration is a read requirement, never a write authorization.
No URL, branch selector, arbitrary file system path, credential path or
repository discovery is accepted. Only the builder's pinned tree is used.
"""
from __future__ import annotations

import hashlib
import re

from .work_unit_context import path_is_within_scopes, redact_repository_text

_PREFIX = "Factory-Read-Only-Source:"
_PATH = re.compile(
    r"(?:app|src|docs|supabase/migrations|supabase/tests|db/migrations)/"
    r"[A-Za-z0-9_./()\-]+\.(?:sql|md|py|ts|tsx|js|cjs|mjs|json|toml)\Z"
)
_SENSITIVE = re.compile(r"(?:^|[._-])(?:secrets?|credentials?|passwords?|private[-_]?keys?|env)(?:[._-]|$)", re.I)


def require_safe_contract_path(path: str) -> None:
    if (not isinstance(path, str) or len(path) > 240
            or _PATH.fullmatch(path) is None
            or any(not part or part.startswith(".") or _SENSITIVE.search(part)
                   for part in path.split("/"))):
        raise PermissionError("invalid declared read-only contract source")


def contract_declarations(task: dict) -> tuple[str, ...]:
    """Use both persisted task text and its effective implementation objective.

    The context packet prefers implementation_description over description.
    A requirement in either must never be lost before the paid boundary.
    The same path in both fields is one requirement; a duplicate within one
    field remains an invalid declaration.
    """
    if not isinstance(task, dict):
        return ()
    result = []
    for field in ("description", "implementation_description"):
        description = task.get(field)
        if not isinstance(description, str):
            continue
        seen = set()
        for line in description.splitlines():
            if not line.strip().startswith(_PREFIX):
                continue
            path = line.strip()[len(_PREFIX):].strip()
            require_safe_contract_path(path)
            if path in seen:
                raise PermissionError("duplicate declared read-only contract source")
            seen.add(path)
            if path not in result:
                result.append(path)
            if len(result) > 4:
                raise PermissionError("too many declared read-only contract sources")
    return tuple(result)


def declared_contract_paths(source: dict, all_paths: tuple[str, ...]) -> tuple[str, ...]:
    paths = contract_declarations(source.get("task"))
    for path in paths:
        if path not in all_paths:
            raise PermissionError("required read-only contract absent from pinned tree: " + path)
    return paths


def require_disjoint_contracts(paths, write_scopes) -> None:
    for path in paths:
        require_safe_contract_path(path)
        if path_is_within_scopes(path, write_scopes):
            raise PermissionError("declared read-only contract overlaps write scope: " + path)


_INCOMPLETE = ("[CONTEXT_EXCERPT", "[REDACTED_SECRET]", "[REDACTED_SUPABASE_SECRET_PREFIX]")


def _complete_text(snapshot, path):
    content = snapshot.get(path) if isinstance(snapshot, dict) else None
    if (not isinstance(content, str) or not content.strip()
            or any(marker in content for marker in _INCOMPLETE)
            or redact_repository_text(content) != content):
        raise PermissionError("required complete pinned source unavailable: " + path)
    return content


def _witness(snapshot, path, base_commit):
    content = _complete_text(snapshot, path)
    raw = content.encode("utf-8")
    return {"path": path, "base_commit": base_commit,
            "source_sha256": hashlib.sha256(raw).hexdigest(), "byte_count": len(raw)}


def exact_shell_scopes(scopes) -> tuple[str, ...]:
    # Shell scripts are included only when explicitly named; never expand
    # discovery or wildcard authority to executable files.
    return tuple(path for path in scopes if isinstance(path, str)
                 and path.endswith(".sh") and not any(c in path for c in "*?[]"))


def require_exact_shell_sources(snapshot, scopes, verified_new_paths=()) -> None:
    for path in exact_shell_scopes(scopes):
        if path not in verified_new_paths:
            _complete_text(snapshot, path)


def build_readonly_contract_receipts(source, snapshot, scopes, base_commit):
    paths = contract_declarations(source.get("task"))
    resolved = source.get("required_contract_context_paths", [])
    if not isinstance(resolved, list) or tuple(resolved) != paths:
        raise PermissionError("required read-only contract selection missing or changed")
    require_disjoint_contracts(paths, scopes)
    return [_witness(snapshot, path, base_commit) for path in paths]


def verify_paid_context_contract(packet: dict) -> bool:
    """Independent final admission fence over the exact durable model packet.

    Do not trust a resolver's success alone. No model call if the effective
    objective declares a contract but the complete source witness is absent.
    Returns whether the packet uses the strict contract/shell lane.
    """
    objective = packet.get("objective")
    requested = contract_declarations(objective if isinstance(objective, dict) else {})
    repo = packet.get("repository")
    if not isinstance(repo, dict):
        if requested:
            raise PermissionError("required read-only contract repository missing")
        return False
    scopes = repo.get("write_scopes", [])
    snapshot = packet.get("repository_snapshot")
    receipts = repo.get("required_readonly_contracts", [])
    if not isinstance(receipts, list) or len(receipts) > 4:
        raise PermissionError("invalid required read-only contract receipt")
    if not isinstance(scopes, list):
        raise PermissionError("invalid required source write scopes")
    paths = []
    for receipt in receipts:
        if not isinstance(receipt, dict) or set(receipt) != {
            "path", "base_commit", "source_sha256", "byte_count"
        }:
            raise PermissionError("invalid required read-only contract receipt")
        path = receipt["path"]
        require_safe_contract_path(path)
        if path in paths:
            raise PermissionError("duplicate required read-only contract receipt")
        paths.append(path)
        if receipt != _witness(snapshot, path, repo.get("exact_base_commit")):
            raise PermissionError("required read-only contract receipt changed: " + path)
    if not set(requested).issubset(paths):
        raise PermissionError("required read-only contract receipt missing before provider")
    require_disjoint_contracts(paths, scopes)
    shells = exact_shell_scopes(scopes)
    if shells:
        require_exact_shell_sources(snapshot, scopes, repo.get("verified_new_file_paths", []))
    return bool(paths or shells)

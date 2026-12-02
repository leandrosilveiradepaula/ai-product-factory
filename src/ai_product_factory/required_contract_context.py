"""Complete, pinned, read-only contract dependencies from a durable work unit.

A literal declaration is a read requirement, never a write authorization.
No URL, branch selector, arbitrary file system path, credential path or
repository discovery is accepted. Only the builder's pinned tree is used.
"""
from __future__ import annotations

import re

from .work_unit_context import path_is_within_scopes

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


def declared_contract_paths(source: dict, all_paths: tuple[str, ...]) -> tuple[str, ...]:
    task = source.get("task")
    description = task.get("description") if isinstance(task, dict) else None
    if not isinstance(description, str):
        return ()
    result = []
    for line in description.splitlines():
        if not line.strip().startswith(_PREFIX):
            continue
        path = line.strip()[len(_PREFIX):].strip()
        require_safe_contract_path(path)
        if path not in all_paths:
            raise PermissionError("required read-only contract absent from pinned tree: " + path)
        if path in result:
            raise PermissionError("duplicate declared read-only contract source")
        result.append(path)
        if len(result) > 4:
            raise PermissionError("too many declared read-only contract sources")
    return tuple(result)


def require_disjoint_contracts(paths, write_scopes) -> None:
    for path in paths:
        require_safe_contract_path(path)
        if path_is_within_scopes(path, write_scopes):
            raise PermissionError("declared read-only contract overlaps write scope: " + path)

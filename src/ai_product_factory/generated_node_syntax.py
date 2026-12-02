"""Deterministic syntax-only guard for recognized Node runtime sources.

No repository package, generated script, dependency or configuration is
executed. The trusted worker's Node binary parses bytes from stdin in a
fresh empty directory with a minimal environment. Native candidate CI
remains mandatory; this is NOT a typecheck, test, or SQL validator.
"""
from __future__ import annotations

import os
from pathlib import PurePosixPath
import re
import shutil
import subprocess
import tempfile

from .work_unit_context import path_is_within_scopes

_STRICT = re.compile(r"""\A\s*(['"])use strict\1\s*;""")
_COMMONJS = re.compile(r"\brequire\s*\(|\bmodule\.exports\b|\bexports\.[A-Za-z_$]")
_LINE = re.compile(rb"\[stdin\]:(\d{1,8})\b")


def node_mode(path: str, *sources: str) -> str | None:
    suffix = PurePosixPath(path).suffix
    if suffix == ".cjs":
        return "commonjs"
    if suffix == ".mjs":
        return "module"
    # Do not send ambiguous .js / JSX / TypeScript to Node's plain JS parser.
    # Once a pinned .js file is recognized as strict CommonJS, removing the
    # marker in a replacement cannot opt it out of the check.
    if suffix == ".js" and any(
        isinstance(source, str) and _STRICT.search(source) and _COMMONJS.search(source)
        for source in sources
    ):
        return "commonjs"
    return None


def _trusted_node() -> str:
    executable = shutil.which("node")
    if not executable or not os.path.isabs(executable):
        raise RuntimeError("Node syntax verifier unavailable in trusted worker runtime")
    return executable


def require_node_for_known_targets(snapshot: dict[str, str], scopes: tuple[str, ...]) -> None:
    if any(node_mode(path, content) and path_is_within_scopes(path, scopes)
           for path, content in snapshot.items()) or any(
        node_mode(path) for path in scopes if not path.endswith("/**")
    ):
        _trusted_node()


def verify_node_syntax(files: dict[str, str], snapshot: dict[str, str]) -> None:
    selected = [(path, text, mode) for path, text in sorted(files.items())
                if (mode := node_mode(path, snapshot.get(path, ""), text)) is not None]
    if not selected:
        return
    node = _trusted_node()
    with tempfile.TemporaryDirectory(prefix="factory-syntax-") as empty:
        for path, content, mode in selected:
            if not isinstance(content, str):
                raise ValueError("Node syntax input is not text: " + path)
            try:
                result = subprocess.run(
                    [node, "--check", "--input-type=" + mode],
                    input=content.encode("utf-8"), cwd=empty,
                    env={"PATH": os.defpath, "LANG": "C", "LC_ALL": "C"},
                    stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                    timeout=8, check=False,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise RuntimeError("Node syntax verifier failed: " + path) from exc
            if result.returncode != 0:
                # Node diagnostics may contain source and credentials. Persist
                # only the path and optional parser line, never raw stderr.
                match = _LINE.search(result.stderr or b"")
                line = ":" + match.group(1).decode("ascii") if match else ""
                raise ValueError("Node syntax check failed: " + path + line)

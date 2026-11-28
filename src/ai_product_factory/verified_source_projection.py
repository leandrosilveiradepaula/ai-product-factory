"""Reviewed source projections for non-credential literals.

The normal secret detector remains unchanged. Only an independently reviewed
repository/path AND exact Git blob can admit a replacement of a documented
public wildcard or isolated HTTP test fixture. Unknown bytes fail closed.
No original fixture credential-like string is sent to a model or restored.
"""
from __future__ import annotations

import hashlib
import re

from .work_unit_context import redact_repository_text

_REPOSITORY = "leandrosilveiradepaula/dark-channel-studio"
# Source tree 55e8e8d8422ee044eb1112ab678cb0223e987742, reviewed 28 Nov.
# Values are Git blob identities and expected occurrence counts, not tokens.
_REVIEWED = {
    "docs/PERSISTENCE_RLS_OPERATIONS.md": (
        "bd9564cecf127a689399bd816b91458af464c72d", "public_wildcard", 1),
    "app/README.md": (
        "108bc77172fa071e9253fb19e071b0ae518bd7b8", "public_wildcard", 1),
    "app/server.test.js": (
        "018d5954cba3bb2a81a15d04d7ab5f7d600b22ad", "isolated_auth_fixture", 8),
    "app/editorial-server.test.js": (
        "08041e8949f0833bb136777778d19cbf5795cb33", "isolated_auth_fixture", 3),
}


def git_blob(text: str) -> str:
    raw = text.encode("utf-8")
    return hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw,
                        usedforsecurity=False).hexdigest()


def verified_editable_projection(*, repository: str, path: str,
                                 original: str) -> tuple[str, dict] | None:
    if repository != _REPOSITORY or path not in _REVIEWED:
        return None
    expected, kind, count = _REVIEWED[path]
    if git_blob(original) != expected:
        return None
    if kind == "public_wildcard":
        marker = "sb_" + "secret_*"
        if original.count(marker) != count:
            return None
        clean = original.replace(marker, "privileged Supabase secret key")
    elif kind == "isolated_auth_fixture":
        # Exact reviewed synthetic auth response and its assertions, used
        # only by an injected transport against an intentionally fake host.
        matches = re.findall(r'access_token\s*:\s*"([A-Za-z0-9._~-]{16,64})"', original)
        replacement = "studio-fixture"
        if (len(matches) != 1 or "fake.supabase.co" not in original
                or replacement in original):
            return None
        fixture = matches[0]
        if original.count(fixture) != count or original.count("Bearer " + fixture) != 2:
            return None
        clean = original.replace(fixture, replacement)
    else:
        return None
    # Never exempt any other detected value, including a real credential.
    if clean == original or redact_repository_text(clean) != clean:
        return None
    return clean, {"path": path, "source_blob": expected, "kind": kind,
                   "projected_sha256": hashlib.sha256(clean.encode()).hexdigest()}

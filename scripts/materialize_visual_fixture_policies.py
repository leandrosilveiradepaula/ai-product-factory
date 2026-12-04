"""Materialize an approved environment secret into request-private files.

Only trusted runner checkout invokes this. Never print secret contents or
write to candidate checkout. The runtime independently validates every policy.
"""
import json
import os
from pathlib import Path
import stat
from uuid import UUID


def materialize(raw: str, directory: Path) -> int:
    if not isinstance(raw, str) or not 0 < len(raw.encode()) <= 48_000:
        raise ValueError("fixture_policy_bundle_size_invalid")
    try:
        rows = json.loads(raw)
    except (ValueError, UnicodeError):
        raise ValueError("fixture_policy_bundle_invalid") from None
    if not isinstance(rows, list) or not 1 <= len(rows) <= 64:
        raise ValueError("fixture_policy_bundle_invalid")
    payloads = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("fixture_policy_entry_invalid")
        try:
            project, request = row["project_id"], row["request_id"]
            if str(UUID(project)) != project or str(UUID(request)) != request:
                raise ValueError()
        except (KeyError, TypeError, ValueError, AttributeError):
            raise ValueError("fixture_policy_identity_invalid") from None
        name = project + "." + request + ".json"
        if name in payloads:
            raise ValueError("fixture_policy_duplicate")
        payloads[name] = json.dumps(row, ensure_ascii=True, separators=(",", ":")).encode()
    if not directory.is_absolute():
        raise ValueError("fixture_policy_directory_invalid")
    dfd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(dfd)
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700 or os.listdir(dfd):
            raise ValueError("fixture_policy_directory_not_private_empty")
        for name, payload in payloads.items():
            fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=dfd)
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
    finally:
        os.close(dfd)
    return len(payloads)


if __name__ == "__main__":
    try:
        count = materialize(os.environ.pop("FACTORY_VISUAL_FIXTURE_POLICIES_JSON", ""),
                            Path(os.environ["FACTORY_VISUAL_FIXTURE_POLICY_DIR"]))
    except (ValueError, OSError, KeyError):
        raise SystemExit("visual fixture policy materialization blocked") from None
    print(f"Private visual fixture policy bundle: {count} request(s)")

import json
import tempfile
import unittest
from pathlib import Path

import importlib.util

_spec = importlib.util.spec_from_file_location(
    "notify_resident_planner", Path(__file__).resolve().parents[1] / "scripts" / "notify_resident_planner.py")
N = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(N)


class FakeResponse:
    def __init__(self, status): self.status = status
    def __enter__(self): return self
    def __exit__(self, *a): return False


class Opener:
    def __init__(self, status=204): self.status, self.sent = status, []
    def __call__(self, request, timeout=0):
        self.sent.append((request.full_url, json.loads(request.data), request.headers))
        if self.status >= 400:
            import urllib.error
            raise urllib.error.HTTPError(request.full_url, self.status, "x", {}, None)
        return FakeResponse(self.status)


def write_state(path, tasks):
    """Real ledger keys carry a hash suffix and an int ``issue`` field."""
    out = {}
    for k, v in tasks.items():
        entry = {"status": v}
        if k.startswith("issue-"):
            entry["issue"] = int(k.split("-")[1])
            k = k + "-cc7d67765ac689b1"
        out[k] = entry
    path.write_text(json.dumps({"tasks": out}))


class Notifier(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.state, self.seen = self.dir / "state.json", self.dir / "n" / "seen.json"

    def test_first_run_baselines_history_without_dispatching(self):
        write_state(self.state, {"issue-160": "MERGED", "issue-164": "NO_CHANGE"})
        op = Opener()
        self.assertEqual(N.run(self.state, self.seen, "tok", op)["status"], "baselined")
        self.assertEqual(op.sent, [])

    def test_new_terminal_task_dispatches_once_with_no_change_numbers(self):
        write_state(self.state, {"issue-160": "MERGED"})
        N.run(self.state, self.seen, "tok", Opener())
        write_state(self.state, {"issue-160": "MERGED", "issue-170": "NO_CHANGE", "issue-171": "MERGED"})
        op = Opener()
        out = N.run(self.state, self.seen, "tok", op)
        self.assertEqual(out["status"], "accepted")
        self.assertEqual(len(op.sent), 1)
        url, payload, _ = op.sent[0]
        self.assertTrue(url.endswith("/workflows/resident-planner.yml/dispatches"))
        self.assertEqual(payload, {"ref": "main", "inputs": {"closed_issues": "170"}})
        self.assertEqual(N.run(self.state, self.seen, "tok", Opener())["status"], "no_change")

    def test_blocked_task_issue_is_passed_for_closing_too(self):
        write_state(self.state, {"issue-160": "MERGED"})
        N.run(self.state, self.seen, "tok", Opener())
        write_state(self.state, {"issue-160": "MERGED", "issue-203": "BLOCKED"})
        op = Opener()
        self.assertEqual(N.run(self.state, self.seen, "tok", op)["status"], "accepted")
        self.assertEqual(op.sent[0][1], {"ref": "main", "inputs": {"closed_issues": "203"}})

    def test_failed_dispatch_is_retried_and_ignores_non_factory_keys(self):
        write_state(self.state, {"audit": "MERGED"})
        N.run(self.state, self.seen, "tok", Opener())
        write_state(self.state, {"audit": "MERGED", "issue-180": "MERGED", "other": "NO_CHANGE"})
        self.assertEqual(N.run(self.state, self.seen, "tok", Opener(500))["status"], "http_500")
        retry = N.run(self.state, self.seen, "tok", Opener(204))
        self.assertEqual(retry["status"], "accepted")
        self.assertEqual(retry["new"], ["issue-180-cc7d67765ac689b1"])

    def test_real_ledger_shape_is_recognised_and_audit_tasks_are_ignored(self):
        write_state(self.state, {"audit": "MERGED", "issue-160": "MERGED", "issue-164": "NO_CHANGE"})
        found = N.finished(json.loads(self.state.read_text()))
        self.assertEqual(sorted(v[1] for v in found.values()), [160, 164])
        self.assertEqual(N.run(self.state, self.seen, "tok", Opener())["tasks"], 2)

    def test_missing_token_never_marks_seen(self):
        write_state(self.state, {})
        N.run(self.state, self.seen, "tok", Opener())
        write_state(self.state, {"issue-190": "BLOCKED"})
        self.assertEqual(N.run(self.state, self.seen, "", Opener())["status"], "missing_token")
        self.assertNotIn("issue-190", json.loads(self.seen.read_text()))


if __name__ == "__main__":
    unittest.main()

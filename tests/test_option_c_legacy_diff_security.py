"""Exercise the real legacy scope guard on an actual Git rename.
This is a security regression, not evidence of completed certification.
"""
import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "block1_focus_guard", Path(__file__).resolve().parents[1] /
    "scripts" / "check_block1_focus.py")
GUARD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GUARD)


class ExactDiffRenameSecurity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.git("init", "-q")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "user.name", "Fixture")
        self.git("config", "diff.renames", "true")
        self.source = ".github/workflows/validate.yml"
        self.target = "scripts/legacy_validate.yml"
        p = self.root / self.source
        p.parent.mkdir(parents=True)
        p.write_text("name: fixture\non: pull_request\n")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD")
        (self.root / "scripts").mkdir()
        self.git("mv", self.source, self.target)
        self.git("commit", "-qm", "rename")
        self.head = self.git("rev-parse", "HEAD")

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-C", str(self.root), *args], text=True).strip()

    def event(self, human=False):
        body = "\n".join([
            "Factory-Block: B2",
            "Factory-Criteria: security/authn_authz",
            "Factory-Intent: advance",
            "Factory-Acceptance: Independent exact SHA and Supabase acceptance evidence required.",
            "Factory-Scope: " + GUARD.REPOSITORY,
            "Factory-Cross-Repo: read-only",
        ])
        if human:
            body += "\nFactory-Human-Gates: human-review"
        repo = {"full_name": GUARD.REPOSITORY}
        return {"action": "opened", "pull_request": {
            "number": 1, "body": body,
            "base": {"sha": self.base, "ref": "main", "repo": repo},
            "head": {"sha": self.head, "repo": repo}}}

    def test_rename_includes_protected_origin(self):
        files = GUARD.exact_diff(self.root, self.base, self.head)
        self.assertEqual(set(files), {self.source, self.target})

    def test_no_human_gate_denied_on_rename(self):
        files = GUARD.exact_diff(self.root, self.base, self.head)
        with self.assertRaisesRegex(GUARD.FocusDenied, "protected_path_without_human_gate"):
            GUARD.verify(self.event(), GUARD.REPOSITORY, self.base, self.head, files)

    def test_declared_human_gate_never_authorizes_release(self):
        receipt = GUARD.verify(self.event(True), GUARD.REPOSITORY, self.base,
                               self.head, GUARD.exact_diff(self.root, self.base, self.head))
        self.assertTrue(receipt["scope_guard_passed"])
        self.assertFalse(receipt["certification_pass_claimed"])
        self.assertFalse(receipt["production_release_authorized"])
        self.assertFalse(receipt["cross_repo_writes_authorized"])

    def test_trust_root_and_guard_require_human_gate(self):
        for path in ("scripts/check_block1_focus.py", "scripts/option_c_ci_trust.json",
                     "scripts/option_c_ci_authority.py", "scripts/option_c_focus_candidate.py"):
            with self.subTest(path=path):
                with self.assertRaisesRegex(GUARD.FocusDenied,
                                            "protected_path_without_human_gate"):
                    GUARD.verify(self.event(), GUARD.REPOSITORY, self.base, self.head,
                                 [path, "tests/test_x.py"])
                self.assertTrue(GUARD.verify(self.event(True), GUARD.REPOSITORY, self.base,
                                             self.head, [path])["scope_guard_passed"])


if __name__ == "__main__":
    unittest.main()

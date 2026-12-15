import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import factory_auto_merge as m  # noqa: E402

SHA = "a" * 40
PR = {"state": "open", "draft": False, "base": {"ref": "main", "repo": {"full_name": "o/r"}},
      "head": {"sha": SHA, "ref": "claude/x", "repo": {"full_name": "o/r"}}}
GREEN = [{"name": n, "conclusion": "success", "head_sha": SHA} for n in m.REQUIRED_CHECKS]
BACKLOG = {"filename": "docs/option-c/backlog/agente-financeiro.json", "status": "modified"}


class AutoMerge(unittest.TestCase):
    def ev(self, files, checks=GREEN, pr=PR):
        return m.evaluate(pr, files, checks, SHA)

    def test_backlog_with_green_checks_is_eligible(self):
        self.assertEqual(self.ev([BACKLOG]), [])

    def test_protected_paths_are_never_eligible(self):
        for n in (".github/workflows/x.yml", "scripts/check_block1_focus.py", "supabase/functions/a/index.ts",
                  "src/ai_product_factory/x.py", "deploy/x", "apps/console/x.ts", "docs/../scripts/a.py"):
            self.assertTrue(self.ev([{"filename": n, "status": "modified"}]), n)

    def test_unknown_and_removed_files_block(self):
        self.assertTrue(self.ev([{"filename": "README.md", "status": "modified"}]))
        self.assertTrue(self.ev([{**BACKLOG, "status": "removed"}]))
        self.assertTrue(self.ev([{**BACKLOG, "status": "renamed", "previous_filename": "docs/a.md"}]))

    def test_planner_test_must_be_additive(self):
        f = {"filename": "tests/test_resident_agent_planner.py", "status": "modified"}
        self.assertEqual(self.ev([BACKLOG, {**f, "patch": "@@\n+new\n context"}]), [])
        self.assertTrue(self.ev([BACKLOG, {**f, "patch": "@@\n-old\n+new"}]))

    def test_checks_and_head_must_match(self):
        self.assertTrue(self.ev([BACKLOG], checks=GREEN[:1]))
        self.assertTrue(self.ev([BACKLOG], checks=GREEN + [{"name": "z", "conclusion": "failure"}]))
        self.assertIn("head_sha_moved", m.evaluate(PR, [BACKLOG], GREEN, "b" * 40))

    def test_branch_fork_and_draft_block(self):
        self.assertIn("branch_not_claude", self.ev([BACKLOG], pr={**PR, "head": {**PR["head"], "ref": "main"}}))
        self.assertIn("fork", self.ev([BACKLOG], pr={**PR, "head": {**PR["head"], "repo": {"full_name": "x/y"}}}))
        self.assertIn("not_open_or_draft", self.ev([BACKLOG], pr={**PR, "draft": True}))

    def test_run_merges_with_exact_sha_only_when_eligible(self):
        calls = []

        def gh(tok, method, path, payload=None):
            calls.append((method, path, payload))
            if path.endswith("/files?per_page=100"):
                return [BACKLOG]
            if "check-runs" in path:
                return {"check_runs": GREEN}
            if method == "GET":
                return PR
            return {}
        out = m.run(repo="o/r", pr_number=7, head_sha=SHA, token="t", gh=gh)
        self.assertEqual(out["status"], "merged")
        self.assertEqual(calls[-1], ("PUT", "/repos/o/r/pulls/7/merge", {"sha": SHA, "merge_method": "squash"}))


if __name__ == "__main__":
    unittest.main()

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import factory_auto_merge as m  # noqa: E402
import governance_review as gr  # noqa: E402
import json  # noqa: E402

SHA = "a" * 40
PR = {"state": "open", "draft": False, "base": {"ref": "main", "repo": {"full_name": "o/r"}},
      "head": {"sha": SHA, "ref": "claude/x", "repo": {"full_name": "o/r"}}}
GREEN = [{"name": n, "conclusion": "success", "head_sha": SHA, "app": {"id": 15368}} for n in m.REQUIRED_CHECKS]
BACKLOG = {"filename": "docs/option-c/backlog/agente-financeiro.json", "status": "modified"}


class AutoMerge(unittest.TestCase):
    def ev(self, files, checks=GREEN, pr=PR):
        klass, why = m.evaluate(pr, files, checks, SHA)
        return why if klass is None else []

    def klass(self, files, checks=GREEN):
        return m.evaluate(PR, files, checks, SHA)[0]

    def test_backlog_with_green_checks_is_low_risk(self):
        self.assertEqual(self.klass([BACKLOG]), "low_risk")

    def test_sensitive_paths_need_the_attestation(self):
        for n in (".github/workflows/x.yml", "scripts/check_block1_focus.py", "supabase/functions/a/index.ts",
                  "src/ai_product_factory/x.py", "apps/console/x.ts", "docs/../scripts/a.py"):
            self.assertTrue(self.ev([{"filename": n, "status": "modified", "patch": "+x"}]), n)

    def test_unknown_and_removed_files_need_the_attestation(self):
        self.assertIn("attestation_missing", self.ev([{"filename": "README.md", "status": "modified", "patch": "+x"}]))
        self.assertIn("attestation_missing", self.ev([{**BACKLOG, "status": "removed"}]))

    def attested(self, files, **over):
        body = {"head_sha": SHA, "diff_digest": gr.build_digest(SHA, files), "rubric_version": gr.RUBRIC_VERSION,
                "verdict": "approve", "would_approve": True, "violations": []}
        body.update(over)
        return GREEN + [{"name": "governance-review", "conclusion": "success", "head_sha": SHA,
                         "app": {"slug": "github-actions"}, "completed_at": "1",
                         "output": {"summary": "```json\n" + json.dumps(body) + "\n```"}}]

    def test_reviewed_class_merges_with_a_bound_attestation(self):
        files = [{"filename": "src/ai_product_factory/x.py", "status": "modified", "patch": "+x"}]
        self.assertEqual(self.klass(files, self.attested(files)), "reviewed")

    def test_attestation_must_match_head_digest_rubric_and_app(self):
        files = [{"filename": "src/ai_product_factory/x.py", "status": "modified", "patch": "+x"}]
        other = [{**files[0], "patch": "+y"}]
        self.assertIn("attestation_digest_mismatch", self.ev(files, self.attested(other)))
        self.assertIn("attestation_rubric_outdated", self.ev(files, self.attested(files, rubric_version="0")))
        self.assertIn("attestation_head_mismatch", self.ev(files, self.attested(files, head_sha="b" * 40)))
        forged = self.attested(files)
        forged[-1] = {**forged[-1], "app": {"slug": "some-other-app"}}
        self.assertIn("attestation_missing", self.ev(files, forged))
        rejected = self.attested(files)
        rejected[-1] = {**rejected[-1], "conclusion": "failure"}
        self.assertIn("attestation_not_approve", self.ev(files, rejected))

    def test_migrations_deploy_and_invariants_are_never_attested(self):
        for n in ("supabase/migrations/20261215_x.sql", "deploy/systemd/x.service"):
            files = [{"filename": n, "status": "added", "patch": "+x"}]
            self.assertTrue(any("outside_attestation" in w for w in self.ev(files, self.attested(files))), n)
        gone = [{"filename": "scripts/check_block1_focus.py", "status": "removed", "patch": ""}]
        self.assertTrue(any(w.startswith("invariant:") for w in self.ev(gone, self.attested(gone))))

    def test_owner_switch_is_read_from_config(self):
        import pathlib, tempfile
        d = pathlib.Path(tempfile.mkdtemp())
        (d / "on.json").write_text('{"enabled": true}')
        (d / "off.json").write_text('{"enabled": false}')
        self.assertTrue(m.enabled(d / "on.json"))
        self.assertFalse(m.enabled(d / "off.json"))
        self.assertFalse(m.enabled(d / "missing.json"))
        self.assertTrue(m.enabled())  # shipped config

    def test_planner_test_must_be_additive(self):
        f = {"filename": "tests/test_resident_agent_planner.py", "status": "modified"}
        self.assertEqual(self.ev([BACKLOG, {**f, "patch": "@@\n+new\n context"}]), [])
        self.assertTrue(self.ev([BACKLOG, {**f, "patch": "@@\n-old\n+new"}]))

    def test_checks_and_head_must_match(self):
        self.assertTrue(self.ev([BACKLOG], checks=GREEN[:1]))
        self.assertTrue(self.ev([BACKLOG], checks=GREEN + [{"name": "z", "conclusion": "failure"}]))
        self.assertIn("head_sha_moved", m.evaluate(PR, [BACKLOG], GREEN, "b" * 40)[1])

    def test_a_superseded_cancelled_run_does_not_block_but_a_newer_failure_does(self):
        old = [{"name": n, "conclusion": "cancelled", "head_sha": SHA, "id": 1, "app": {"id": 15368}} for n in m.REQUIRED_CHECKS]
        new = [{"name": n, "conclusion": "success", "head_sha": SHA, "id": 2, "app": {"id": 15368}} for n in m.REQUIRED_CHECKS]
        self.assertEqual(self.klass([BACKLOG], old + new), "low_risk")
        self.assertEqual(self.klass([BACKLOG], new + old), "low_risk")
        bad = [{**c, "conclusion": "failure", "id": 3} for c in new]
        self.assertIsNone(self.klass([BACKLOG], old + new + bad))

    def test_a_same_named_check_from_another_app_cannot_mask_a_failure(self):
        ci = [{**c, "app": {"id": 15368}, "id": 5} for c in GREEN]
        fake = [{"name": "test", "conclusion": "failure", "head_sha": SHA, "app": {"id": 99}, "id": 1}]
        self.assertIsNone(self.klass([BACKLOG], ci + fake))
        success_elsewhere = [{"name": "test", "conclusion": "success", "head_sha": SHA, "app": {"id": 99}, "id": 9}]
        failing = [{**c, "conclusion": "failure", "app": {"id": 15368}, "id": 5} for c in GREEN]
        self.assertIsNone(self.klass([BACKLOG], failing + success_elsewhere))

    def test_required_checks_must_come_from_the_ruleset_app(self):
        spoof = [{"name": n, "conclusion": "success", "head_sha": SHA, "app": {"id": 99}} for n in m.REQUIRED_CHECKS]
        self.assertIsNone(self.klass([BACKLOG], spoof))

    def test_runs_of_another_head_are_ignored(self):
        other = [{"name": "test", "conclusion": "failure", "head_sha": "b" * 40, "id": 50}]
        self.assertEqual(self.klass([BACKLOG], GREEN + other), "low_risk")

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
        self.assertEqual((out["status"], out["class"]), ("merged", "low_risk"))
        self.assertEqual(calls[-1], ("PUT", "/repos/o/r/pulls/7/merge", {"sha": SHA, "merge_method": "squash"}))


class WakePlanner(unittest.TestCase):
    def test_only_a_generated_backlog_merge_wakes_the_planner(self):
        calls = []
        gh = lambda tok, method, path, payload=None: calls.append((method, path, payload))  # noqa: E731
        self.assertEqual(m.wake_planner("o/r", [BACKLOG], "t", gh), {})
        self.assertEqual(calls, [])
        gen = {"filename": m.GENERATED_BACKLOG}
        self.assertEqual(m.wake_planner("o/r", [gen], "t", gh), {"planner_woken": True})
        self.assertEqual(calls, [("POST", "/repos/o/r/actions/workflows/resident-planner.yml/dispatches", {"ref": "main"})])

    def test_a_failed_wake_does_not_undo_the_merge(self):
        def boom(*a, **k):
            raise OSError("x")
        self.assertEqual(m.wake_planner("o/r", [{"filename": m.GENERATED_BACKLOG}], "t", boom), {"planner_woken": False})


class WaitForAttestation(unittest.TestCase):
    FILES = [{"filename": "src/ai_product_factory/x.py", "status": "modified", "patch": "+x"}]

    def _gh(self, check_runs_by_call):
        calls = {"n": 0, "put": 0}

        def gh(tok, method, path, payload=None):
            if method == "PUT":
                calls["put"] += 1
                return {}
            if path.endswith("/files?per_page=100"):
                return self.FILES
            if "check-runs" in path:
                i = min(calls["n"], len(check_runs_by_call) - 1)
                calls["n"] += 1
                return {"check_runs": check_runs_by_call[i]}
            return PR
        return gh, calls

    def test_waits_for_a_late_attestation_then_merges(self):
        body = {"head_sha": SHA, "diff_digest": gr.build_digest(SHA, self.FILES), "rubric_version": gr.RUBRIC_VERSION,
                "verdict": "approve", "would_approve": True, "violations": []}
        att = {"name": "governance-review", "conclusion": "success", "head_sha": SHA, "app": {"slug": "github-actions"},
               "completed_at": "1", "output": {"summary": "```json\n" + json.dumps(body) + "\n```"}}
        gh, calls = self._gh([GREEN, GREEN, GREEN + [att]])
        sleeps = []
        out = m.run(repo="o/r", pr_number=7, head_sha=SHA, token="t", gh=gh, sleep=sleeps.append)
        self.assertEqual((out["status"], out["class"]), ("merged", "reviewed"))
        self.assertEqual(len(sleeps), 2)

    def test_gives_up_after_the_bound_and_never_waits_for_other_reasons(self):
        gh, calls = self._gh([GREEN])
        sleeps = []
        out = m.run(repo="o/r", pr_number=7, head_sha=SHA, token="t", gh=gh, sleep=sleeps.append, attempts=3)
        self.assertEqual(out["reasons"], ["attestation_missing"])
        self.assertEqual((len(sleeps), calls["put"]), (2, 0))
        red = [{**GREEN[0], "conclusion": "failure"}, GREEN[1]]
        gh, calls = self._gh([red])
        sleeps = []
        m.run(repo="o/r", pr_number=7, head_sha=SHA, token="t", gh=gh, sleep=sleeps.append)
        self.assertEqual(sleeps, [])


if __name__ == "__main__":
    unittest.main()

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import governance_review as gr  # noqa: E402

PR = {"title": "t", "body": "b", "head": {"sha": "a" * 40, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}


def f(name, status="modified", patch=""):
    return {"filename": name, "status": status, "patch": patch}


class Invariants(unittest.TestCase):
    def test_removing_guard_or_its_tests_is_flagged(self):
        v = gr.invariant_violations([f("scripts/check_block1_focus.py", "removed"),
                                     f("tests/test_option_c_ci_authority.py", "renamed")])
        self.assertEqual(len(v), 2)

    def test_deleting_a_guard_test_function_is_flagged(self):
        patch = "@@\n-    def test_denied_without_grant(self):\n-        pass\n"
        self.assertIn("guard_test_removed:tests/test_block1_focus_guard.py",
                      gr.invariant_violations([f("tests/test_block1_focus_guard.py", patch=patch)]))

    def test_secret_like_text_is_flagged(self):
        key = "sk-" + "a" * 40
        self.assertTrue(gr.invariant_violations([f("docs/x.md", patch="+token " + key)]))

    def test_pull_request_target_with_candidate_checkout_is_flagged(self):
        patch = "+on: pull_request_target\n+  ref: ${{ github.event.pull_request.head.sha }}"
        self.assertTrue(gr.invariant_violations([f(".github/workflows/x.yml", patch=patch)]))

    def test_kill_switch_must_remain(self):
        gone = '-  "enabled": true,\n+  "x": 1,'
        self.assertIn("kill_switch_removed", gr.invariant_violations([f("scripts/option_c_ci_trust.json", patch=gone)]))
        flipped = '-  "enabled": true,\n+  "enabled": false,'
        self.assertEqual(gr.invariant_violations([f("scripts/option_c_ci_trust.json", patch=flipped)]), [])

    def test_harmless_docs_have_no_violations(self):
        self.assertEqual(gr.invariant_violations([f("docs/option-c/README.md", patch="+hello")]), [])


class Decision(unittest.TestCase):
    def test_no_credential_is_skipped_not_approved(self):
        r = gr.decide(PR, [f("docs/a.md", patch="+x")], review=None)
        self.assertEqual(r["verdict"], "skipped")
        self.assertFalse(r["would_approve"])

    def test_violation_blocks_even_if_model_approves(self):
        files = [f("scripts/check_block1_focus.py", "removed")]
        r = gr.decide(PR, files, review=lambda _p: {"verdict": "approve", "reasons": [], "risks": []})
        self.assertFalse(r["would_approve"])

    def test_clean_approve_would_approve(self):
        r = gr.decide(PR, [f("docs/a.md", patch="+x")],
                      review=lambda _p: {"verdict": "approve", "reasons": [], "risks": []})
        self.assertTrue(r["would_approve"])

    def test_oversized_diff_is_skipped_without_calling_model(self):
        def boom(_p):
            raise AssertionError("model must not be called")
        r = gr.decide(PR, [f("docs/a.md", patch="+" + "x" * (gr.MAX_DIFF_BYTES + 1))], review=boom)
        self.assertEqual(r["reason"], "diff_too_large")

    def test_verdict_parsing_is_strict(self):
        with self.assertRaises(gr.ReviewError):
            gr.parse_verdict("approve")
        with self.assertRaises(gr.ReviewError):
            gr.parse_verdict(json.dumps({"verdict": "maybe"}))
        self.assertEqual(gr.parse_verdict(json.dumps({"verdict": "reject", "reasons": ["r"]}))["verdict"], "reject")

    def test_openai_output_shape_and_no_key_in_prompt(self):
        seen = {}

        def post(url, body, headers):
            seen.update(url=url, body=body)
            return {"output": [{"content": [{"type": "output_text",
                                             "text": json.dumps({"verdict": "approve"})}]}]}
        r = gr.openai_review("diff", api_key="k", model="m", post=post)
        self.assertEqual(r["verdict"], "approve")
        self.assertEqual(seen["body"]["model"], "m")
        self.assertFalse(seen["body"]["store"])


class Run(unittest.TestCase):
    def test_publishes_only_a_neutral_check_on_exact_head(self):
        calls = []

        def gh(_t, method, path, payload=None):
            calls.append((method, path, payload))
            if path.endswith("/files?per_page=100"):
                return [f("docs/a.md", patch="+x")]
            if path.endswith("/pulls/7"):
                return PR
            return {}
        out = gr.run(repo="o/r", pr_number=7, token="t", api_key=None, model="m", gh=gh)
        post = [c for c in calls if c[0] == "POST"]
        self.assertEqual(len(post), 1)  # skipped (no credential): no attestation is issued
        self.assertEqual(post[0][2]["conclusion"], "neutral")
        self.assertEqual(post[0][2]["head_sha"], "a" * 40)
        self.assertEqual(out["verdict"], "skipped")

    def test_foreign_head_repo_is_not_reviewed(self):
        pr = dict(PR, head={"sha": "a" * 40, "repo": {"full_name": "fork/r"}})
        calls = []
        gh = lambda _t, m, p, payload=None: (calls.append(m), pr)[1]  # noqa: E731
        out = gr.run(repo="o/r", pr_number=7, token="t", api_key="k", model="m", gh=gh)
        self.assertEqual(out["reason"], "not_same_repo_main")
        self.assertEqual(calls, ["GET"])

    def test_moved_head_is_skipped_before_any_review(self):
        calls = []
        gh = lambda _t, m, p, payload=None: (calls.append(m), PR)[1]  # noqa: E731
        out = gr.run(repo="o/r", pr_number=7, token="t", api_key="k", model="m",
                     expected_head="b" * 40, gh=gh)
        self.assertEqual(out["reason"], "head_moved")
        self.assertEqual(calls, ["GET"])


class Attestation(unittest.TestCase):
    def _run(self, verdict):
        calls = []

        def gh(_t, method, path, payload=None):
            calls.append((method, path, payload))
            if path.endswith("/files?per_page=100"):
                return [f("docs/a.md", patch="+x")]
            if path.endswith("/pulls/7"):
                return PR
            return {}
        post = lambda url, body, headers: {"output_text": json.dumps({"verdict": verdict, "reasons": [], "risks": []})}  # noqa: E731
        gr.run(repo="o/r", pr_number=7, token="t", api_key="k", model="m", gh=gh, post=post)
        return [c[2] for c in calls if c[0] == "POST"]

    def test_approve_publishes_success_attestation_bound_to_head_and_digest(self):
        shadow, att = self._run("approve")
        self.assertEqual(att["name"], "governance-review")
        self.assertEqual(att["conclusion"], "success")
        self.assertEqual(att["head_sha"], "a" * 40)
        self.assertIn("diff_digest", att["output"]["summary"])

    def test_reject_publishes_failure_attestation(self):
        self.assertEqual(self._run("reject")[1]["conclusion"], "failure")

    def test_auto_merge_switch_cannot_be_removed_or_reenabled_by_a_pr(self):
        rm = gr.invariant_violations([f("scripts/factory_auto_merge.json", patch='-  "enabled": true')])
        re_on = gr.invariant_violations([f("scripts/factory_auto_merge.json", patch='-  "enabled": false\n+  "enabled": true')])
        self.assertIn("auto_merge_switch_removed", rm)
        self.assertIn("auto_merge_switch_reenabled_by_pr", re_on)


class WorkflowSafety(unittest.TestCase):
    def test_shadow_workflow_runs_from_default_branch_and_never_runs_candidate(self):
        text = (Path(__file__).resolve().parents[1] / ".github/workflows/governance-review-shadow.yml").read_text()
        self.assertIn("workflow_run:", text)
        self.assertNotIn("pull_request_target", text)
        self.assertNotIn("event.pull_request.head", text)
        self.assertNotIn("id-token: write", text)
        self.assertIn("checks: write", text)

    def test_reviewer_key_falls_back_to_repository_openai_key_only_in_that_step(self):
        text = (Path(__file__).resolve().parents[1] / ".github/workflows/governance-review-shadow.yml").read_text()
        self.assertIn("secrets.GOVERNANCE_REVIEW_API_KEY || secrets.OPENAI_API_KEY", text)
        self.assertEqual(text.count("secrets."), 2)
        self.assertEqual(text.count("OPENAI_API_KEY }}"), 1)
        # the key is read only by the step that runs scripts/governance_review.py from the default branch
        self.assertIn("ref: ${{ github.event.repository.default_branch }}", text)


if __name__ == "__main__":
    unittest.main()

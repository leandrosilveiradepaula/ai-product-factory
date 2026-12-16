import json
import unittest
from datetime import datetime, timezone

from ai_product_factory import resident_agent_handoff as h

REPO = "leandrosilveiradepaula/Agente-Financeiro"
NOW = datetime(2026, 12, 10, 13, 0, tzinfo=timezone.utc)
SHA_A = "a" * 40
SHA_M = "b" * 40


def envelope(**over):
    data = {
        "task_id": "fin-relatorios-busca-01",
        "project_key": "agente-financeiro",
        "repository": REPO,
        "title": "Buscar relatórios salvos pelo resumo",
        "objective": "Permitir localizar relatórios salvos pelo conteúdo do resumo executivo.",
        "acceptance_criteria": ["Dado um termo do resumo, quando busco, então vejo o relatório."],
        "priority": "p1",
        "risk_class": "low",
        "requirements_ref": "factory:agente-financeiro/FR-03@v1",
        "authorization_ref": "owner:leandro/2026-12-10",
        "expires_at": "2026-12-17T00:00:00Z",
        "out_of_scope": ["migrations", "deploy"],
    }
    data.update(over)
    return h.TaskEnvelope.from_dict(data)


class FakeGitHub:
    def __init__(self, repository=REPO):
        self.repository = repository
        self.issues = []
        self.pulls = []
        self.runs = {}
        self.created = 0

    def issues_with_text(self, text):
        return [i for i in self.issues if text in i.body]

    def pulls_with_text(self, text):
        return [p for p in self.pulls if text in p.body]

    def create_issue(self, *, title, body):
        self.created += 1
        issue = h.IssueRef(100 + self.created, f"https://x/{100 + self.created}", "open", body)
        self.issues.append(issue)
        return issue

    def check_runs(self, sha):
        return self.runs.get(sha, [])


def pr(env, number=7, *, merged=False, state="open", head=SHA_A, body=None, base="main",
       repo=REPO, merge_sha=SHA_M):
    body = body if body is not None else f"Implementa.\n\n{env.marker}\n{h.digest_marker(env.idempotency_key)}\n"
    return h.PullRef(number, f"https://x/pull/{number}", "closed" if merged else state, merged, head,
                     "codex/x", base, repo, merge_sha if merged else None, body)


GREEN = [{"name": "validate", "status": "completed", "conclusion": "success", "head_sha": SHA_A}]


class EnvelopeContract(unittest.TestCase):
    def test_round_trip_and_stable_key(self):
        env = envelope()
        title, body = h.render_issue(env)
        self.assertTrue(title.startswith("[Factory] "))
        parsed = h.parse_issue_envelope(body)
        self.assertEqual(parsed, env)
        self.assertEqual(parsed.idempotency_key, envelope().idempotency_key)
        self.assertNotEqual(envelope(priority="p0").idempotency_key, env.idempotency_key)

    def test_rejections(self):
        cases = [
            dict(task_id="x"), dict(repository="no-slash"), dict(priority="urgent"),
            dict(acceptance_criteria=[]), dict(target_branch="dev"), dict(base_sha="123"),
            dict(merge_policy="human"), dict(allowed_paths=["../etc"]),
            dict(allowed_paths=["lib/a.ts"], protected_paths=["lib/a.ts"]),
            dict(objective="use token ghp_" + "A" * 30),
            dict(schema_version=2),
        ]
        for over in cases:
            with self.subTest(over=over), self.assertRaises(h.HandoffRejected):
                envelope(**over)
        with self.assertRaises(h.HandoffRejected):
            h.TaskEnvelope.from_dict({**envelope().payload(), "grant_merge": True})
        with self.assertRaises(h.HandoffRejected):
            h.TaskEnvelope.from_dict({**envelope().payload(), "idempotency_key": "0" * 64})

    def test_tampered_issue_block_rejected(self):
        env = envelope()
        _, body = h.render_issue(env)
        with self.assertRaises(h.HandoffRejected):
            h.parse_issue_envelope(body.replace('"priority": "p1"', '"priority": "p0"'))
        with self.assertRaises(h.HandoffRejected):
            h.parse_issue_envelope(body + "\n```factory-envelope\n{}\n```\n")


class Dispatch(unittest.TestCase):
    def test_disabled_by_default(self):
        self.assertEqual(h.enabled_targets({}), frozenset())
        self.assertEqual(h.enabled_targets({h.ENABLE_ENV: "true", h.TARGETS_ENV: REPO}), {REPO})
        with self.assertRaises(h.HandoffRejected):
            h.enabled_targets({h.ENABLE_ENV: "true", h.TARGETS_ENV: "bad"})
        gh = FakeGitHub()
        out = h.dispatch(envelope(), gh, targets=frozenset(), now=NOW)
        self.assertEqual(out["status"], "blocked")
        self.assertEqual(gh.created, 0)

    def test_idempotent_replay_and_conflict(self):
        gh = FakeGitHub()
        t = frozenset({REPO})
        first = h.dispatch(envelope(), gh, targets=t, now=NOW)
        again = h.dispatch(envelope(), gh, targets=t, now=NOW)
        self.assertEqual((first["status"], again["status"]), ("dispatched", "already_dispatched"))
        self.assertEqual(again["issue_number"], first["issue_number"])
        conflict = h.dispatch(envelope(priority="p0"), gh, targets=t, now=NOW)
        self.assertEqual(conflict["status"], "conflict")
        self.assertEqual(gh.created, 1)

    def test_replay_after_expiry_or_issue_closed_does_not_duplicate(self):
        gh = FakeGitHub()
        t = frozenset({REPO})
        h.dispatch(envelope(), gh, targets=t, now=NOW)
        gh.issues[0] = h.IssueRef(gh.issues[0].number, gh.issues[0].html_url, "closed", gh.issues[0].body)
        self.assertEqual(h.dispatch(envelope(), gh, targets=t, now=NOW)["status"], "already_dispatched")
        with self.assertRaises(h.HandoffRejected):
            h.dispatch(envelope(), gh, targets=t, now=datetime(2027, 1, 1, tzinfo=timezone.utc))
        self.assertEqual(gh.created, 1)

    def test_wrong_adapter_repository(self):
        with self.assertRaises(h.HandoffRejected):
            h.dispatch(envelope(), FakeGitHub("other/repo"), targets=frozenset({REPO}), now=NOW)


class Reconcile(unittest.TestCase):
    def setUp(self):
        self.env = envelope()
        self.gh = FakeGitHub()
        h.dispatch(self.env, self.gh, targets=frozenset({REPO}), now=NOW)

    def test_queued_without_candidate(self):
        r = h.reconcile(self.env, self.gh)
        self.assertEqual(r.state, "queued")
        self.assertFalse(r.to_dict()["certification_pass_claimed"])

    def test_not_dispatched(self):
        self.assertEqual(h.reconcile(self.env, FakeGitHub()).state, "not_dispatched")

    def test_ci_states_on_exact_head(self):
        self.gh.pulls = [pr(self.env)]
        self.assertEqual(h.reconcile(self.env, self.gh).state, "validating")
        self.gh.runs[SHA_A] = [{**GREEN[0], "conclusion": "failure"}]
        self.assertEqual(h.reconcile(self.env, self.gh).state, "repairing")
        self.gh.runs[SHA_A] = GREEN
        r = h.reconcile(self.env, self.gh)
        self.assertEqual((r.state, r.pr_number, r.head_sha, r.ci_state), ("awaiting_merge", 7, SHA_A, "success"))

    def test_integrated_only_with_observed_merge(self):
        self.gh.pulls = [pr(self.env, merged=True)]
        self.gh.runs[SHA_A] = GREEN
        r = h.reconcile(self.env, self.gh)
        self.assertEqual((r.state, r.merge_commit_sha), ("integrated", SHA_M))
        self.assertFalse(r.to_dict()["release_observed"])
        self.gh.pulls = [pr(self.env, merged=True, merge_sha=None)]
        self.assertEqual(h.reconcile(self.env, self.gh).state, "uncertain")

    def test_foreign_or_obsolete_pulls_ignored(self):
        old = envelope(priority="p2")
        self.gh.pulls = [
            pr(self.env, 8, body=f"{self.env.marker}\n{h.digest_marker(old.idempotency_key)}"),
            pr(self.env, 9, base="release"),
            pr(self.env, 10, repo="fork/Agente-Financeiro"),
            pr(self.env, 11, merged=True, body=f"menciona {self.env.marker} sem digest"),
        ]
        r = h.reconcile(self.env, self.gh)
        self.assertEqual(r.state, "queued")
        self.assertEqual(r.ignored_pulls, (8, 9, 10, 11))

    def test_resident_engine_issue_line_binds_to_dispatched_issue(self):
        n = self.gh.issues[0].number
        self.gh.pulls = [pr(self.env, 20, merged=True,
                            body=f"Source-only owner-authorized candidate.\r\n\r\nIssue: {n}\r\n\r\nResumo."),
                         pr(self.env, 21, merged=True, body=f"Issue: {n + 1}\n")]
        self.gh.runs[SHA_A] = GREEN
        r = h.reconcile(self.env, self.gh)
        self.assertEqual((r.state, r.pr_number), ("integrated", 20))

    def test_issue_line_without_dispatched_issue_is_not_trusted(self):
        self.gh.issues = []
        self.gh.pulls = [pr(self.env, 20, merged=True, body="Issue: 101\n")]
        self.assertEqual(h.reconcile(self.env, self.gh).state, "not_dispatched")

    def test_closed_outcomes_and_double_merge(self):
        self.gh.pulls = [pr(self.env, state="closed")]
        self.assertEqual(h.reconcile(self.env, self.gh).state, "candidate_closed")
        self.gh.pulls = []
        self.gh.issues[0] = h.IssueRef(self.gh.issues[0].number, "u", "closed", self.gh.issues[0].body)
        self.assertEqual(h.reconcile(self.env, self.gh).state, "closed_without_candidate")
        self.gh.pulls = [pr(self.env, 1, merged=True), pr(self.env, 2, merged=True)]
        self.assertEqual(h.reconcile(self.env, self.gh).state, "uncertain")

    def test_expired_envelope_still_reconciles(self):
        self.gh.pulls = [pr(self.env, merged=True)]
        self.gh.runs[SHA_A] = GREEN
        _, body = h.render_issue(self.env)
        parsed = h.parse_issue_envelope(body)
        self.assertEqual(h.reconcile(parsed, self.gh).state, "integrated")


class Cli(unittest.TestCase):
    def test_render_and_disabled_dispatch(self):
        import os
        import tempfile
        from contextlib import redirect_stdout
        from io import StringIO
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump(envelope().payload(), fh)
        try:
            for mode, code, status in (("render", 0, "rendered"), ("dispatch", 0, "blocked")):
                buf = StringIO()
                old = os.environ.pop(h.ENABLE_ENV, None)
                try:
                    with redirect_stdout(buf):
                        self.assertEqual(h.main(["--mode", mode, "--envelope", fh.name]), code)
                finally:
                    if old is not None:
                        os.environ[h.ENABLE_ENV] = old
                self.assertEqual(json.loads(buf.getvalue())["status"], status)
        finally:
            os.unlink(fh.name)


if __name__ == "__main__":
    unittest.main()


class SearchRateLimitRetry(unittest.TestCase):
    def _adapter(self, outcomes):
        import ai_product_factory.resident_agent_handoff as h
        from ai_product_factory.github_rest import GitHubRequestError

        calls = []

        class Rest:
            def _call(self, method, path, query=None):
                calls.append(path)
                out = outcomes.pop(0)
                if isinstance(out, int):
                    raise GitHubRequestError(out)
                return out

        gh = h.RestHandoffGitHub("o/r", rest=Rest())
        gh._SEARCH_PAUSE = 0
        gh._SEARCH_RETRY_WAITS = (0, 0, 0)
        return gh, calls

    def test_403_is_retried_then_succeeds(self):
        gh, calls = self._adapter([403, 429, {"items": []}])
        self.assertEqual(gh.issues_with_text("x"), [])
        self.assertEqual(len(calls), 3)

    def test_other_errors_and_exhausted_retries_still_fail(self):
        from ai_product_factory.github_rest import GitHubRequestError

        gh, _ = self._adapter([500])
        with self.assertRaises(GitHubRequestError):
            gh.issues_with_text("x")
        gh, _ = self._adapter([403, 403, 403, 403])
        with self.assertRaises(GitHubRequestError):
            gh.issues_with_text("x")

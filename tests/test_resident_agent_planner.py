import unittest
from datetime import datetime, timedelta, timezone

from ai_product_factory import resident_agent_handoff as h
from ai_product_factory import resident_agent_planner as p
from tests.test_resident_agent_handoff import FakeGitHub, REPO, SHA_A, SHA_M, GREEN, pr

NOW = datetime(2026, 12, 15, 18, 0, tzinfo=timezone.utc)
TARGETS = frozenset({REPO})


def item(task_id, deps=()):
    return {"task_id": task_id, "title": f"Tarefa {task_id}", "objective": f"Objetivo {task_id}",
            "acceptance_criteria": ["Critério verificável"], "dependencies": list(deps)}


def backlog(*items, **over):
    data = {"schema": 1, "project_key": "agente-financeiro", "repository": REPO,
            "authorization_ref": "decisão do dono 15/12/2026", "requirements_ref": "README",
            "expiry_days": 7, "max_dispatch_per_day": 2, "stall_hours": 24,
            "items": list(items) or [item("FIN-010"), item("FIN-011"), item("FIN-012")]}
    data.update(over)
    return p.load_backlog(data)


def run(bl, gh, now=NOW):
    return p.plan(bl, gh, targets=TARGETS, main_sha=lambda: SHA_A, now=now)


def env_for(bl, task_id, now=NOW):
    it = next(i for i in bl["items"] if i["task_id"] == task_id)
    return p._envelope(bl, it, base_sha=SHA_A, now=now)


class Planner(unittest.TestCase):
    def test_dispatches_first_ready_item_only(self):
        gh = FakeGitHub()
        out = run(backlog(), gh)
        self.assertEqual(out["status"], "dispatched")
        self.assertEqual(out["dispatch"]["task_id"], "FIN-010")
        self.assertEqual(gh.created, 1)

    def test_waits_while_a_task_is_in_flight(self):
        bl, gh = backlog(), FakeGitHub()
        run(bl, gh)
        again = run(bl, gh, NOW + timedelta(hours=1))
        self.assertEqual((again["status"], again["reason"]), ("waiting", "task_in_flight"))
        self.assertEqual(gh.created, 1)

    def test_reports_stalled_task_without_redispatching(self):
        bl, gh = backlog(), FakeGitHub()
        run(bl, gh)
        later = run(bl, gh, NOW + timedelta(hours=30))
        self.assertEqual(later["stalled"], ["FIN-010"])
        self.assertEqual(gh.created, 1)

    def test_next_item_after_integration(self):
        bl, gh = backlog(), FakeGitHub()
        run(bl, gh)
        env = env_for(bl, "FIN-010")
        gh.pulls.append(pr(env, 7, merged=True))
        gh.runs[SHA_A] = GREEN
        out = run(bl, gh, NOW + timedelta(hours=2))
        self.assertEqual(out["dispatch"]["task_id"], "FIN-011")

    def test_closed_without_merge_is_reported_and_never_redispatched(self):
        bl, gh = backlog(), FakeGitHub()
        run(bl, gh)
        env = env_for(bl, "FIN-010")
        gh.pulls.append(pr(env, 7, state="closed"))
        out = run(bl, gh, NOW + timedelta(hours=2))
        self.assertIn("FIN-010", out["needs_attention"])
        self.assertEqual(out["dispatch"]["task_id"], "FIN-011")
        ids = [i.body.split("\n")[0] for i in gh.issues]
        self.assertEqual(len(ids), len(set(ids)))

    def test_dependency_blocks_until_integrated(self):
        bl = backlog(item("FIN-010"), item("FIN-011", deps=["FIN-010"]))
        gh = FakeGitHub()
        run(bl, gh)
        env = env_for(bl, "FIN-010")
        gh.pulls.append(pr(env, 7, state="open"))
        out = run(bl, gh, NOW + timedelta(hours=1))
        self.assertEqual(out["reason"], "task_in_flight")

    def test_task_ended_without_candidate_never_stalls_its_dependents(self):
        bl = backlog(item("FIN-010"), item("FIN-011", deps=["FIN-010"]), no_change_ok=["FIN-010"])
        by_id = {"FIN-010": {"state": "closed_without_candidate"}}
        self.assertTrue(p._dependency_met("FIN-010", by_id, bl))
        strict = backlog(item("FIN-010"), item("FIN-011", deps=["FIN-010"]))
        self.assertTrue(p._dependency_met("FIN-010", by_id, strict))
        by_id["FIN-010"]["state"] = "candidate_closed"
        self.assertFalse(p._dependency_met("FIN-010", by_id, bl))

    def test_paused_backlog_dispatches_nothing_and_rejects_non_boolean(self):
        bl = backlog(item("FIN-010"))
        bl["paused"] = True
        out = run(bl, FakeGitHub(), NOW)
        self.assertEqual(out, {"status": "paused", "reason": "owner_pause_switch"})
        bad = backlog(item("FIN-010"))
        bad["paused"] = "yes"
        with self.assertRaises(h.HandoffRejected):
            p.load_backlog(bad)

    def test_no_change_ok_must_name_known_tasks(self):
        with self.assertRaises(h.HandoffRejected):
            backlog(item("FIN-010"), no_change_ok=["FIN-999"])

    def test_close_no_change_closes_only_eligible_factory_issues(self):
        bl, gh = backlog(), FakeGitHub()
        run(bl, gh)
        number = gh.issues[0].number
        calls = []

        class Rest:
            def _call(self, method, path, **kw):
                calls.append((method, path, kw.get("payload")))
                if method == "GET":
                    n = int(path.rsplit("/", 1)[1])
                    if n == number:
                        return {"state": "open", "body": gh.issues[0].body}
                    return {"state": "open", "body": "sem envelope"}
                return {}

        class Github:
            repository = REPO
            _rest = Rest()

        out = p.close_no_change(bl, Github(), [number, 999])
        self.assertEqual([r["closed"] for r in out], [True, False])
        patches = [c for c in calls if c[0] == "PATCH"]
        self.assertEqual(len(patches), 1)
        self.assertEqual(patches[0][2], {"state": "closed", "state_reason": "not_planned"})

    def test_daily_limit(self):
        bl, gh = backlog(max_dispatch_per_day=1), FakeGitHub()
        run(bl, gh)
        env = env_for(bl, "FIN-010")
        gh.pulls.append(pr(env, 7, merged=True))
        gh.runs[SHA_A] = GREEN
        out = run(bl, gh, NOW + timedelta(hours=2))
        self.assertEqual(out["reason"], "daily_dispatch_limit")

    def test_without_the_key_there_is_no_daily_limit(self):
        bl, gh = backlog(), FakeGitHub()
        bl.pop("max_dispatch_per_day")
        run(bl, gh)
        env = env_for(bl, "FIN-010")
        gh.pulls.append(pr(env, 7, merged=True))
        gh.runs[SHA_A] = GREEN
        out = run(bl, gh, NOW + timedelta(hours=2))
        self.assertNotEqual(out.get("reason"), "daily_dispatch_limit")
        self.assertEqual(out["status"], "dispatched")

    def test_real_issue_creation_time_wins_over_inferred_time(self):
        bl, gh = backlog(max_dispatch_per_day=1), FakeGitHub()
        run(bl, gh)
        old = gh.issues[0]
        gh.issues[0] = h.IssueRef(old.number, old.html_url, old.state, old.body, "2026-12-15T10:00:00Z")
        env = env_for(bl, "FIN-010")
        gh.pulls.append(pr(env, 7, merged=True))
        gh.runs[SHA_A] = GREEN
        # created 8h before NOW+0: still inside the 24h window even if expiry_days changes
        bl2 = backlog(max_dispatch_per_day=1, expiry_days=14)
        out = run(bl2, gh, NOW)
        self.assertEqual(out["reason"], "daily_dispatch_limit")

    def test_blocked_when_target_not_enabled(self):
        out = p.plan(backlog(), FakeGitHub(), targets=frozenset(), main_sha=lambda: SHA_A, now=NOW)
        self.assertEqual(out["reason"], "target_not_enabled")

    def test_idle_when_backlog_exhausted(self):
        bl, gh = backlog(item("FIN-010")), FakeGitHub()
        run(bl, gh)
        env = env_for(bl, "FIN-010")
        gh.pulls.append(pr(env, 7, merged=True))
        gh.runs[SHA_A] = GREEN
        self.assertEqual(run(bl, gh, NOW + timedelta(days=2))["status"], "idle")

    def test_backlog_validation(self):
        with self.assertRaises(h.HandoffRejected):
            p.load_backlog({"schema": 1})
        with self.assertRaises(h.HandoffRejected):
            backlog(item("FIN-010"), item("FIN-010"))
        with self.assertRaises(h.HandoffRejected):
            backlog(item("FIN-010", deps=["FIN-999"]))
        with self.assertRaises(h.HandoffRejected):
            backlog(expiry_days=30)


if __name__ == "__main__":
    unittest.main()


class FinanceiroBacklogFileTest(unittest.TestCase):
    def test_committed_backlog_is_valid_and_a_single_chain(self):
        import json
        from pathlib import Path

        path = Path(__file__).resolve().parents[1] / "docs/option-c/backlog/agente-financeiro.json"
        bl = p.load_backlog(json.loads(path.read_text(encoding="utf-8")))
        items = bl["items"] if isinstance(bl, dict) else bl.items
        ids = [i["task_id"] if isinstance(i, dict) else i.task_id for i in items]
        self.assertEqual(ids, [f"FIN-{n:03d}" for n in range(1, 12)])

    def test_committed_backlog_has_no_daily_limit(self):
        import json
        from pathlib import Path

        path = Path(__file__).resolve().parents[1] / "docs/option-c/backlog/agente-financeiro.json"
        self.assertNotIn("max_dispatch_per_day", json.loads(path.read_text(encoding="utf-8")))


class FinanceiroScopeRegression(unittest.TestCase):
    def test_fin_008_was_blocked_by_scope_and_is_replaced_by_fin_011_with_the_missing_file(self):
        import json
        from pathlib import Path

        path = Path(__file__).resolve().parents[1] / "docs/option-c/backlog/agente-financeiro.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        by_id = {i["task_id"]: i for i in data["items"]}
        self.assertNotIn("app/page.tsx", by_id["FIN-008"]["allowed_paths"])
        self.assertIn("app/page.tsx", by_id["FIN-011"]["allowed_paths"])
        self.assertIn("FIN-008", data["no_change_ok"])

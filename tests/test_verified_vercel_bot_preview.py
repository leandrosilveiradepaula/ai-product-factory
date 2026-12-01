"""Negative and positive source-integrity tests for the exact-SHA Vercel fallback."""
import copy
import unittest

from ai_product_factory.verified_vercel_bot_preview import (
    VercelPreviewWitnessBlocked, resolve_verified_vercel_bot_preview,
)

REPO = "example/studio"
SHA = "a" * 40
INSPECTOR = "https://vercel.com/example-team/studio/1234567890abcdefghijklmnop"
PREVIEW = "https://studio-git-feature-example-team.vercel.app"


def fixtures():
    pulls = [{
        "number": 2, "state": "open", "draft": False, "merged_at": None,
        "head": {"sha": SHA, "ref": "factory/change-set-12345678",
                 "repo": {"full_name": REPO}},
        "base": {"ref": "main"},
    }]
    statuses = [{"context": "Vercel", "state": "success", "target_url": INSPECTOR}]
    comments = [{
        "user": {"login": "vercel[bot]"},
        "performed_via_github_app": {"slug": "vercel"},
        "body": "| Project | Deployment | Actions | Updated |\n"
                "| studio | ![Ready](https://vercel.com/static/status/ready.svg) "
                "[Ready](" + INSPECTOR + ") | [Preview](" + PREVIEW + ") | Now |",
    }]
    return {"repository": REPO, "candidate_sha": SHA,
            "pulls": pulls, "statuses": statuses, "comments": comments}


def v2_fixtures():
    p = fixtures()
    journey_id = "793436a9-a2ad-4040-b2f1-b3a89963cc9c"
    branch = "factory/journey-" + journey_id
    p["pulls"][0]["head"]["ref"] = branch
    digest = "c" * 64
    project_id, request_id, cs_id, run_id = "project", "request", "change-set", "run"
    binding = {"journey_id": journey_id, "project_id": project_id, "request_id": request_id,
               "repository": REPO, "source_commit": "b"*40, "source_ref": "main",
               "source_mode": "main_snapshot", "integration_branch": branch, "preview_base_ref": "main",
               "release_base_ref": "main", "execution_generation": 1, "policy_version": 1,
               "policy_digest": digest, "binding_version": 2}
    rows = {
        "factory_projects": {"id": project_id, "repository": REPO, "is_active": True,
                             "manifest": {"preview": {"required": True, "provider": "vercel",
                                                      "mode": "github", "project_name": "studio"},
                                          "journey_delivery_binding_v2": {"enabled": True,"version": 1,"digest": digest}}},
        "factory_journeys": {"id": journey_id, "project_id": project_id, "request_id": request_id,
                             "state": "executing", "candidate_commit": None, "source_commit": "b"*40,
                             "execution_generation": 1, "project_policy_version": 1,
                             "binding_version": 2, "policy_digest": digest, "binding": binding},
        "factory_project_execution_controls": {"project_id": project_id, "state": "running", "generation": 1},
        "factory_change_sets": {"id": cs_id, "project_id": project_id, "journey_id": journey_id,
                                "status": "ci_pending", "candidate_commit": SHA, "integration_branch": branch,
                                "release_run_id": run_id,
                                "metadata": {"integration_release_request": {"pr_number": 2,"branch": branch,"candidate_commit": SHA},
                                             "integration_epoch_receipt": {"project_id": project_id,"generation": 1,"candidate_commit": SHA}}},
        "factory_runs": {"id": run_id, "journey_id": journey_id, "candidate_commit": SHA, "branch_name": branch,
                         "metadata": {"source": "change-set", "change_set_id": cs_id, "execution_generation": 1}},
    }
    p["read_v2"] = lambda table, params: [rows[table]] if table in rows else []
    return p, rows


class VerifiedVercelBotPreviewTests(unittest.TestCase):
    def test_v2_requires_real_current_delivery_binding(self):
        p, _ = v2_fixtures()
        self.assertEqual(resolve_verified_vercel_bot_preview(**p), PREVIEW)
        p.pop("read_v2")
        with self.assertRaises(VercelPreviewWitnessBlocked):
            resolve_verified_vercel_bot_preview(**p)

    def test_v2_positive_witness_carries_current_run_and_provider_identity(self):
        p, rows = v2_fixtures()
        proof = {}
        self.assertEqual(resolve_verified_vercel_bot_preview(**p,verified_lineage=proof), PREVIEW)
        self.assertEqual(proof["journey_id"],rows["factory_journeys"]["id"])
        self.assertEqual(proof["change_set_id"],rows["factory_change_sets"]["id"])
        self.assertEqual(proof["run_id"],rows["factory_runs"]["id"])
        self.assertEqual(proof["candidate_commit"],SHA)
        self.assertEqual(proof["provider_target_url"],INSPECTOR)
        self.assertEqual(proof["preview_url"],PREVIEW)
        p["comments"]=[]
        absent={}
        self.assertIsNone(resolve_verified_vercel_bot_preview(**p,verified_lineage=absent))
        self.assertEqual(absent,{})

    def test_v2_blocks_cross_journey_epoch_policy_pr_sha_and_provider_drift(self):
        cases = [
            lambda p,r: r["factory_journeys"].update(id="other"),
            lambda p,r: r["factory_journeys"].update(candidate_commit="b"*40),
            lambda p,r: r["factory_journeys"]["binding"].update(request_id="other"),
            lambda p,r: r["factory_project_execution_controls"].update(state="paused"),
            lambda p,r: r["factory_project_execution_controls"].update(generation=2),
            lambda p,r: r["factory_projects"]["manifest"]["journey_delivery_binding_v2"].update(digest="d"*64),
            lambda p,r: r["factory_projects"]["manifest"]["preview"].update(project_name="another"),
            lambda p,r: r["factory_change_sets"]["metadata"]["integration_release_request"].update(pr_number=3),
            lambda p,r: r["factory_change_sets"].update(candidate_commit="d"*40),
            lambda p,r: r["factory_change_sets"].update(status="superseded"),
            lambda p,r: r["factory_runs"].update(journey_id="other"),
            lambda p,r: p["pulls"][0]["head"].update(ref="factory/journey-793436a9"),
            lambda p,r: p["pulls"][0]["base"].update(ref="preview/other"),
            lambda p,r: r.pop("factory_runs"),
        ]
        for mutation in cases:
            with self.subTest(mutation=repr(mutation)):
                p, rows = v2_fixtures()
                mutation(p, rows)
                with self.assertRaises(VercelPreviewWitnessBlocked):
                    resolve_verified_vercel_bot_preview(**p)

    def test_legacy_does_not_need_or_consult_v2_reader(self):
        p = fixtures()
        def fail(*args):
            self.fail("legacy must not read V2 state")
        p["read_v2"] = fail
        self.assertEqual(resolve_verified_vercel_bot_preview(**p), PREVIEW)

    def test_exact_sha_status_and_authenticated_bot_same_deployment(self):
        self.assertEqual(resolve_verified_vercel_bot_preview(**fixtures()), PREVIEW)

    def test_missing_status_or_pending_bot_update_is_not_positive(self):
        p = fixtures()
        p["statuses"] = []
        self.assertIsNone(resolve_verified_vercel_bot_preview(**p))
        p = fixtures()
        p["comments"] = []
        self.assertIsNone(resolve_verified_vercel_bot_preview(**p))

    def test_rejects_drift_and_spoofing(self):
        cases = [
            lambda p: p["pulls"][0]["head"].update(sha="b" * 40),
            lambda p: p["pulls"][0]["head"].update(ref="main"),
            lambda p: p["pulls"][0]["head"]["repo"].update(full_name="evil/repo"),
            lambda p: p["pulls"][0].update(draft=True),
            lambda p: p["pulls"][0].update(merged_at="2026-11-17T00:00:00Z"),
            lambda p: p["statuses"].insert(0, {"context": "Vercel", "state": "failure"}),
            lambda p: p["statuses"][0].update(target_url="https://evil.example/deploy"),
            lambda p: p["comments"][0]["body"].replace("unused", "unused"),
        ]
        for mutation in cases[:-1]:
            with self.subTest(mutation=repr(mutation)):
                p = fixtures()
                mutation(p)
                with self.assertRaises(VercelPreviewWitnessBlocked):
                    resolve_verified_vercel_bot_preview(**p)

    def test_rejects_untrusted_bot_and_wrong_origin(self):
        for path, value in [
            (("comments", 0, "user", "login"), "vercel-helper"),
            (("comments", 0, "performed_via_github_app", "slug"), "attacker"),
        ]:
            p = fixtures()
            p["comments"][0][path[2]][path[3]] = value
            self.assertIsNone(resolve_verified_vercel_bot_preview(**p))
        p = fixtures()
        p["comments"][0]["body"] = p["comments"][0]["body"].replace(
            PREVIEW, "https://attacker-example-team.vercel.app")
        with self.assertRaises(VercelPreviewWitnessBlocked):
            resolve_verified_vercel_bot_preview(**p)

    def test_rejects_prior_sha_and_ambiguous_preview(self):
        p = fixtures()
        p["comments"][0]["body"] = p["comments"][0]["body"].replace(
            INSPECTOR, "https://vercel.com/example-team/studio/00000000000000000000")
        self.assertIsNone(resolve_verified_vercel_bot_preview(**p))
        p = fixtures()
        p["comments"][0]["body"] = p["comments"][0]["body"].replace(
            "[Preview](" + PREVIEW + ")", "[Preview](" + PREVIEW + ") "
            "[Preview](https://studio-other-example-team.vercel.app)")
        with self.assertRaises(VercelPreviewWitnessBlocked):
            resolve_verified_vercel_bot_preview(**p)

    def test_bounded_inputs_and_no_silent_downgrade(self):
        p = fixtures()
        p["pulls"] *= 2
        with self.assertRaises(VercelPreviewWitnessBlocked):
            resolve_verified_vercel_bot_preview(**p)
        p = fixtures()
        p["comments"][0]["body"] = "A" * 10001
        with self.assertRaises(VercelPreviewWitnessBlocked):
            resolve_verified_vercel_bot_preview(**p)

    def test_workflow_uses_provider_linked_fallback_without_bypassing_browser(self):
        from pathlib import Path
        text = (Path(__file__).resolve().parents[1]
                / ".github/workflows/cross-repo-preview-browser-evidence.yml").read_text()
        self.assertIn("resolve_verified_vercel_bot_preview", text)
        self.assertIn("commits/{sha}/pulls", text)
        self.assertIn("issues/{pulls[0]['number']}/comments", text)
        self.assertIn("Dispatch trusted Factory browser verifier and wait", text)
        self.assertIn("Persist cross-repo browser evidence in Control Plane", text)
        self.assertIn("Resume eligible failed Preview after real first-party browser proof", text)


if __name__ == "__main__":
    unittest.main()

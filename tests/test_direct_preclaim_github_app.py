"""Direct route must authenticate the GitHub App before burning a run attempt."""
import base64
import hashlib
import json
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from urllib.parse import urlsplit

from ai_product_factory.runtime_auth import AuthKind
from ai_product_factory.runtime_cli import run_direct_once
from ai_product_factory.direct_run_queue import SupabaseDirectRunQueue
from ai_product_factory.github_rest import GitHubRestAdapter


class Response:
    def __init__(self, data):
        self.data = data

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self):
        return json.dumps(self.data).encode()


class DirectPreclaimTests(unittest.TestCase):
    def test_control_plane_preflight_uses_exact_run_task_and_project(self):
        seen = []

        def request(req, **_):
            path = urlsplit(req.full_url).path
            seen.append(path)
            if path.endswith("/factory_runs"):
                return Response([{"id": "run", "task_id": "task", "status": "queued", "execution_route": "direct"}])
            if path.endswith("/factory_tasks"):
                return Response([{"id": "task", "project_id": "project", "status": "queued_execution"}])
            if path.endswith("/factory_projects"):
                return Response([{"id": "project", "project_key": "crm", "repository": "owner/target", "is_active": True}])
            raise AssertionError(path)

        with patch("urllib.request.urlopen", side_effect=request):
            result = SupabaseDirectRunQueue(url="https://example.supabase.co", service_role_key="secret").preflight_target("run")
        self.assertEqual(result, ("owner/target", "crm"))
        self.assertEqual(len(seen), 3)
        self.assertTrue(seen[0].endswith("/factory_runs"))
        self.assertTrue(seen[1].endswith("/factory_tasks"))
        self.assertTrue(seen[2].endswith("/factory_projects"))

    def test_denied_github_app_is_before_claim_and_no_paid_model(self):
        queue = MagicMock()
        queue.preflight_target.return_value = ("owner/target", "crm")
        scheduler = MagicMock()
        auth = MagicMock()
        auth.resolve_primary_api.return_value = SimpleNamespace(kind=AuthKind.OPENAI_API_KEY)
        with patch.dict("os.environ", {"GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": "factory/main"}, clear=False), \
             patch("ai_product_factory.runtime_cli.require_primary_runtime_enabled"), \
             patch("ai_product_factory.runtime_cli.require_paid_runtime_budget"), \
             patch("ai_product_factory.runtime_cli.RuntimeAuthResolver", return_value=auth), \
             patch("ai_product_factory.runtime_cli.SupabaseAgentScheduler", return_value=scheduler), \
             patch("ai_product_factory.runtime_cli.SupabaseDirectRunQueue", return_value=queue), \
             patch("ai_product_factory.runtime_cli.SupabaseProjectGitHubAccessStore") as access, \
             patch("ai_product_factory.runtime_cli.GitHubRestAdapter", side_effect=PermissionError("broker 403")) as github, \
             patch("ai_product_factory.runtime_cli.ModelImplementationProducer") as producer, \
             patch("ai_product_factory.runtime_cli.OpenAIResponsesProvider") as model:
            with self.assertRaisesRegex(PermissionError, "broker 403"):
                run_direct_once("w", "development", "run")
        queue.claim_next.assert_not_called()
        producer.assert_not_called()
        model.assert_not_called()
        scheduler.release.assert_not_called()
        access.return_value.require_capabilities.assert_called_once_with(
            "crm", ("contents_write", "issues_write", "pull_requests_write")
        )
        github.assert_called_once_with(repository="owner/target")

    def test_valid_ephemeral_token_is_reused_and_no_work_is_claimed_if_empty(self):
        queue = MagicMock()
        queue.preflight_target.return_value = ("owner/target", "crm")
        queue.claim_next.return_value = None
        scheduler = MagicMock()
        auth = MagicMock()
        auth.resolve_primary_api.return_value = SimpleNamespace(kind=AuthKind.OPENAI_API_KEY)
        with patch.dict("os.environ", {"GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": "factory/main"}, clear=False), \
             patch("ai_product_factory.runtime_cli.require_primary_runtime_enabled"), \
             patch("ai_product_factory.runtime_cli.require_paid_runtime_budget"), \
             patch("ai_product_factory.runtime_cli.RuntimeAuthResolver", return_value=auth), \
             patch("ai_product_factory.runtime_cli.SupabaseAgentScheduler", return_value=scheduler), \
             patch("ai_product_factory.runtime_cli.SupabaseDirectRunQueue", return_value=queue), \
             patch("ai_product_factory.runtime_cli.SupabaseProjectGitHubAccessStore"), \
             patch("ai_product_factory.runtime_cli.GitHubRestAdapter", autospec=True) as github, \
             patch("ai_product_factory.runtime_cli.OpenAIResponsesProvider") as model:
            result = run_direct_once("w", "development", "run")
        self.assertEqual(result, {"claimed": False, "status": "empty"})
        queue.claim_next.assert_called_once_with("w", "development", "run")
        model.assert_not_called()
        scheduler.release.assert_not_called()
        github.assert_called_once_with(repository="owner/target")
        github.return_value.assert_repository_identity.assert_called_once_with()

    def test_preflight_without_eligible_task_does_not_create_lease(self):
        queue = MagicMock()
        queue.preflight_target.return_value = None
        auth = MagicMock()
        auth.resolve_primary_api.return_value = SimpleNamespace(kind=AuthKind.OPENAI_API_KEY)
        with patch.dict("os.environ", {"GITHUB_ACTIONS": "true"}, clear=False), \
             patch("ai_product_factory.runtime_cli.require_primary_runtime_enabled"), \
             patch("ai_product_factory.runtime_cli.require_paid_runtime_budget"), \
             patch("ai_product_factory.runtime_cli.RuntimeAuthResolver", return_value=auth), \
             patch("ai_product_factory.runtime_cli.SupabaseAgentScheduler"), \
             patch("ai_product_factory.runtime_cli.SupabaseDirectRunQueue", return_value=queue), \
             patch("ai_product_factory.runtime_cli.GitHubRestAdapter", autospec=True) as github:
            result = run_direct_once("w", "development", "run")
        self.assertEqual(result["status"], "empty")
        queue.claim_next.assert_not_called()
        github.assert_not_called()


class ScopedInstallationWriteProofTests(unittest.TestCase):
    def check(self, *, mode="ok", current="factory/main", actions="true"):
        calls = []
        raw = b"Existing README\n"
        blob = hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()
        encoded = base64.b64encode(raw).decode("ascii")
        source = "a" * 40
        repo = "/repos/owner/target"

        def transport(method, url, headers, body):
            parsed = urlsplit(url)
            payload = json.loads(body) if body else None
            calls.append((method, parsed.path, parsed.query, payload))
            self.assertEqual(headers["Authorization"], "Bearer same-installation-credential")
            if parsed.path == repo:
                return 200, {"id": 123, "full_name": "owner/target",
                             "default_branch": "main",
                             "permissions": {"push": mode == "push_true"}}
            if parsed.path == "/installation/repositories":
                if mode == "not_installation":
                    return 403, {}
                row = {"id": 123 if mode != "wrong_id" else 999,
                       "full_name": "owner/target" if mode != "wrong_name" else "owner/other"}
                return 200, {"total_count": 2 if mode == "multiple" else 1,
                             "repositories": [row, row] if mode == "multiple" else [row]}
            if parsed.path == repo + "/git/ref/heads/main":
                return 200, {"object": {"sha": source}}
            if parsed.path == repo + "/readme":
                self.assertEqual(parsed.query, "ref=" + source)
                if mode == "missing_readme":
                    return 404, {}
                return 200, {"type": "file", "encoding": "base64", "size": len(raw),
                             "sha": blob if mode != "bad_blob" else "b" * 40,
                             "content": encoded}
            if parsed.path == repo + "/git/blobs":
                self.assertEqual(method, "POST")
                self.assertEqual(payload, {"content": encoded, "encoding": "base64"})
                if mode == "read_only":
                    return 403, {}
                return 201, {"sha": "c" * 40 if mode == "wrong_receipt" else blob}
            raise AssertionError("unexpected repository operation")

        adapter = GitHubRestAdapter(repository="owner/target", token="same-installation-credential",
                                    transport=transport)
        env = {"GITHUB_ACTIONS": actions, "GITHUB_REPOSITORY": current}
        with patch.dict("os.environ", env, clear=True):
            if mode in ("ok", "push_true") and (mode == "push_true" or
                                                  (current != "owner/target" and actions == "true")):
                self.assertEqual(adapter.assert_repository_identity(), 123)
            else:
                with self.assertRaises(PermissionError):
                    adapter.assert_repository_identity()
        return calls

    def test_app_false_push_with_exact_existing_blob_write_proof(self):
        calls = self.check()
        self.assertEqual([x[0] for x in calls], ["GET", "GET", "GET", "GET", "POST"])
        self.assertEqual(calls[-1][1], "/repos/owner/target/git/blobs")

    def test_ordinary_push_true_path_stays_read_only(self):
        self.assertEqual(len(self.check(mode="push_true")), 1)

    def test_wrong_scope_or_unverified_source_never_attempts_write(self):
        for mode in ("not_installation", "wrong_id", "wrong_name", "multiple",
                     "missing_readme", "bad_blob"):
            with self.subTest(mode=mode):
                self.assertTrue(all(x[0] == "GET" for x in self.check(mode=mode)))

    def test_actual_write_denial_and_wrong_sha_remain_blocked(self):
        for mode in ("read_only", "wrong_receipt"):
            with self.subTest(mode=mode):
                self.assertEqual(self.check(mode=mode)[-1][0], "POST")

    def test_same_repo_and_non_actions_never_use_exception(self):
        self.assertEqual(len(self.check(current="owner/target")), 1)
        self.assertEqual(len(self.check(actions="false")), 1)


if __name__ == "__main__":
    unittest.main()

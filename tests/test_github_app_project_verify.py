"""Offline tests: no network, no real key, no writes to GitHub."""
import json
import unittest

from ai_product_factory.github_app_project_verify import verify_project
from ai_product_factory.vps_github_app import VpsGitHubAppUnavailable

PID = "1f35d3d8-0e0b-4ff8-afc5-e74344276ae3"
ENV = {"SUPABASE_URL": "https://example.supabase.co", "SUPABASE_SECRET_KEY": "sb_secret_offline"}
TOKEN = "t" * 40


class Fake:
    def __init__(self, permissions=None, installed=True):
        self.calls, self.recorded = [], None
        self.permissions = permissions or {"contents": "write", "issues": "write",
                                           "pull_requests": "write", "actions": "read"}
        self.installed = installed

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url))
        if "/rest/v1/factory_projects" in url:
            return 200, [{"id": PID, "project_key": "p", "repository": "o/r"}]
        if url.endswith("factory_get_github_app_credentials"):
            return 200, {"app_id": 7, "private_key": "pem"}
        if url.endswith("factory_record_project_github_access"):
            self.recorded = json.loads(body)
            return 200, {}
        if url.endswith("/repos/o/r/installation"):
            return (200, {"id": 99}) if self.installed else (404, None)
        if url.endswith("/access_tokens"):
            return 201, {"token": TOKEN, "permissions": self.permissions, "expires_at": "x"}
        if url.endswith("/repos/o/r"):
            return 200, {"id": 5, "default_branch": "main"}
        if "/git/ref/" in url:
            return 200, {"object": {"sha": "a" * 40}}
        return 200, {}


class VerifyTest(unittest.TestCase):
    def run_verify(self, fake):
        return verify_project("p", env=ENV, transport=fake, signer=lambda a, k: "jwt")

    def test_ready_records_github_app_without_token_or_write(self):
        fake = Fake()
        out = self.run_verify(fake)
        self.assertEqual(out["status"], "ready")
        self.assertEqual(fake.recorded["p_auth_mode"], "github_app")
        self.assertEqual(fake.recorded["p_installation_id"], 99)
        self.assertNotIn(TOKEN, json.dumps(fake.recorded) + json.dumps(out))
        for method, url in fake.calls:
            if "api.github.com" in url and not url.endswith("/access_tokens"):
                self.assertEqual(method, "GET")

    def test_missing_write_permission_is_blocked(self):
        out = self.run_verify(Fake({"contents": "read", "issues": "write", "pull_requests": "write"}))
        self.assertEqual(out["status"], "blocked")

    def test_not_installed_raises_and_records_nothing(self):
        fake = Fake(installed=False)
        with self.assertRaises(VpsGitHubAppUnavailable):
            self.run_verify(fake)
        self.assertIsNone(fake.recorded)

    def test_refuses_github_actions_and_bad_key(self):
        with self.assertRaises(VpsGitHubAppUnavailable):
            verify_project("p", env={**ENV, "GITHUB_ACTIONS": "true"}, transport=Fake())
        with self.assertRaises(VpsGitHubAppUnavailable):
            verify_project("p", env={**ENV, "SUPABASE_SECRET_KEY": "x"}, transport=Fake())


if __name__ == "__main__":
    unittest.main()

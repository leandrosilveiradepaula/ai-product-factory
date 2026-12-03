import copy
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from ai_product_factory.experience_visual_review import ReviewBlocked
from ai_product_factory.visual_fixture_service import FixtureService
from tests.test_visual_fixture_issuer import FixtureLeaseTests


class FixtureServiceTests(unittest.TestCase):
    def setUp(self):
        f = FixtureLeaseTests()
        f.setUp()
        self.f = f
        self.now = f.now
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.config_dir = root / "config"
        self.state_dir = root / "state"
        self.config_dir.mkdir(mode=0o700)
        self.state_dir.mkdir(mode=0o700)
        self.resolver = "synthetic-resolver-" + "r" * 32
        self.issuer = f.raw["issuer_credential"]
        self.config = {key: f.raw[key] for key in (
            "version", "project_id", "qa_backend_id", "issuer_origin",
            "preview_host_prefix", "preview_host_suffix", "fixture_data_only")}
        self.config["resolver_credential"] = self.resolver
        self.raw = copy.deepcopy(f.raw)
        self.policy_name = self.raw["project_id"] + "." + self.raw["request_id"] + ".json"
        self.write("service.json", self.config)
        self.write(self.policy_name, self.raw)
        self.service = FixtureService(self.config_dir, self.state_dir, clock=lambda: self.now)

    def write(self, name, payload):
        path = self.config_dir / name
        path.write_text(json.dumps(payload))
        path.chmod(0o600)

    def call(self, route, credential, data, **override):
        body = json.dumps(data).encode()
        env = {"REQUEST_METHOD": "POST", "PATH_INFO": route,
               "CONTENT_TYPE": "application/json", "QUERY_STRING": "",
               "CONTENT_LENGTH": str(len(body)),
               "HTTP_AUTHORIZATION": "Bearer " + credential, "wsgi.input": io.BytesIO(body)}
        env.update(override)
        status = []
        result = self.service(env, lambda code, headers: status.append((code, dict(headers))))
        self.assertEqual(status[0][1]["Cache-Control"], "no-store")
        return status[0][0], json.loads(b"".join(result))

    def issue(self):
        status, lease = self.call("/v1/fixture-lease/issue", self.issuer, self.f.request)
        self.assertEqual(status, "200 OK")
        surface = lease["surfaces"][0]
        return {"token": surface["storage_state"]["cookies"][0]["value"],
                "host": "testapp-abcdefgh-team.vercel.app",
                "route": self.f.request["surfaces"][0]["route"]}

    def test_worker_and_application_capabilities_are_separate(self):
        self.assertEqual(self.call("/v1/fixture-lease/issue", self.resolver, self.f.request)[0],
                         "403 Forbidden")
        session = self.issue()
        status, result = self.call("/v1/fixture-session/resolve", self.resolver, session)
        self.assertEqual(status, "200 OK")
        self.assertEqual(set(result), {
            "fixture_data_only", "qa_backend_id", "surface_key", "state", "expires_at"})
        self.assertTrue(result["fixture_data_only"])
        self.assertEqual(result["state"], self.f.s.surfaces[0].state)
        for credential, payload in (
            (self.issuer, session),
            (self.resolver, {**session, "host": "other-abcdefgh-team.vercel.app"}),
            (self.resolver, {**session, "route": "/unapproved"}),
            (self.resolver, {**session, "token": "z" * 43}),
            (self.resolver, {**session, "backend": "prod"}),
        ):
            self.assertEqual(self.call("/v1/fixture-session/resolve", credential, payload),
                             ("403 Forbidden", {"error": "qa_service_denied"}))
        self.assertEqual(self.call("/v1/fixture-lease/revoke", self.resolver, self.f.request)[0],
                         "403 Forbidden")
        self.assertEqual(self.call("/v1/fixture-lease/revoke", self.issuer, self.f.request)[0],
                         "200 OK")
        self.assertEqual(self.call("/v1/fixture-session/resolve", self.resolver, session)[0],
                         "403 Forbidden")

    def test_uncertain_expired_and_wrong_transport_are_denied(self):
        session = self.issue()
        with sqlite3.connect(self.service.authority.path) as db:
            db.execute("update qa_leases set status='uncertain'")
        self.assertEqual(self.call("/v1/fixture-session/resolve", self.resolver, session)[0],
                         "403 Forbidden")
        with sqlite3.connect(self.service.authority.path) as db:
            db.execute("update qa_leases set status='active'")
        self.now += 601
        self.assertEqual(self.call("/v1/fixture-session/resolve", self.resolver, session)[0],
                         "403 Forbidden")
        self.assertEqual(self.service.authority.recover_expired(), {"revoked": 1, "uncertain": 0})
        for override in ({"REQUEST_METHOD": "GET"}, {"QUERY_STRING": "x=1"},
                         {"CONTENT_TYPE": "text/plain"}, {"CONTENT_LENGTH": "5000"}):
            self.assertEqual(self.call("/v1/fixture-session/resolve", self.resolver, session, **override)[0],
                             "403 Forbidden")

    def test_private_configuration_and_project_scope(self):
        bad = {**self.config, "fixture_data_only": False}
        self.write("service.json", bad)
        with self.assertRaises(ReviewBlocked):
            FixtureService(self.config_dir, self.state_dir)
        self.write("service.json", self.config)
        (self.config_dir / "service.json").chmod(0o644)
        with self.assertRaises(ReviewBlocked):
            FixtureService(self.config_dir, self.state_dir)
        self.write("service.json", self.config)
        self.write(self.policy_name, {**self.raw, "issuer_credential": self.resolver})
        self.assertEqual(self.call("/v1/fixture-lease/issue", self.resolver, self.f.request)[0],
                         "403 Forbidden")
        self.write(self.policy_name, {**self.raw, "qa_backend_id": "another-backend"})
        self.assertEqual(self.call("/v1/fixture-lease/issue", self.issuer, self.f.request)[0],
                         "403 Forbidden")
        with sqlite3.connect(self.service.authority.path) as db:
            self.assertEqual(db.execute("select count(*) from qa_leases").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()

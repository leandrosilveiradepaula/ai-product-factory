import importlib.util
import io
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID

script = Path(__file__).resolve().parents[1] / "scripts/install_vps_visual_qa.py"
spec = importlib.util.spec_from_file_location("install_vps_visual_qa", script)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class VisualQAInstallerTests(unittest.TestCase):
    def config(self, **kwargs):
        values = dict(project_id=str(UUID(int=1)), backend_id="isolated-qa",
                      issuer_origin="https://qa.example.com", prefix="testapp",
                      suffix="-test-team.vercel.app")
        return module.deployment_config(**{**values, **kwargs})

    def test_exact_scope_no_credential_or_egress_grant(self):
        config = self.config()
        self.assertTrue(config["fixture_data_only"])
        self.assertNotIn("resolver_credential", config)
        self.assertNotIn("provider_egress", config)
        for change in ({"project_id": "../escape"},
                       {"backend_id": "a/b"},
                       {"issuer_origin": "http://qa.example.com"},
                       {"issuer_origin": "https://prod.vercel.app"},
                       {"issuer_origin": "https://qa.example.com/path"},
                       {"prefix": "a*"}, {"suffix": ".vercel.app"}):
            with self.assertRaises(module.Blocked):
                self.config(**change)

    def test_units_limit_network_and_privileged_paths(self):
        units = module.units(module.ROOT / module.SERVICE_REVISION)
        self.assertEqual(set(units), {module.SERVICE, module.RECOVERY, module.TIMER})
        for name in (module.SERVICE, module.RECOVERY):
            unit = units[name]
            for value in ("User=factory-visual-qa", "NoNewPrivileges=yes",
                          "ProtectSystem=strict", "ProtectHome=yes",
                          "IPAddressDeny=any", "IPAddressAllow=localhost",
                          "ReadWritePaths=/var/lib/factory-visual-qa",
                          "ReadOnlyPaths=/etc/factory-visual-qa",
                          "-/opt/ai-product-factory/worker"):
                self.assertIn(value, unit)
            self.assertNotIn("OPENAI_API_KEY", unit)
            self.assertNotIn("SUPABASE_SECRET_KEY", unit)
        self.assertIn("--port 8788 serve", units[module.SERVICE])
        self.assertIn("OnUnitActiveSec=2min", units[module.TIMER])

    def test_archive_rejects_symlinks_and_unrelated_paths(self):
        for name, kind, allowed in (("src/ok.py", tarfile.REGTYPE, True),
                                    ("src/link", tarfile.SYMTYPE, False),
                                    ("src/../outside", tarfile.REGTYPE, False),
                                    ("other/file", tarfile.REGTYPE, False)):
            data = io.BytesIO()
            with tarfile.open(fileobj=data, mode="w") as tf:
                info = tarfile.TarInfo(name)
                info.type = kind
                if kind == tarfile.SYMTYPE:
                    info.linkname = "/etc/passwd"
                tf.addfile(info)
            data.seek(0)
            with tarfile.open(fileobj=data) as tf:
                if allowed:
                    self.assertEqual(len(module.archive_members(tf)), 1)
                else:
                    with self.assertRaises(module.Blocked):
                        module.archive_members(tf)

    def test_preexisting_paths_never_overwritten_or_reprovisioned(self):
        with patch.object(module.os.path, "lexists", return_value=True), \
             patch.object(module, "inspect_install", return_value={"service": "active"}) as inspect, \
             patch.object(module, "command") as command:
            self.assertEqual(module.install(self.config()), {"service": "active"})
            inspect.assert_called_once()
            command.assert_not_called()

    def test_listener_startup_race_retries_without_reprovision(self):
        from urllib.error import HTTPError, URLError
        from unittest.mock import Mock
        opener = Mock()
        denied = HTTPError("http://127.0.0.1:8788", 403, "denied", {}, None)
        opener.open.side_effect = [URLError("connection refused"), denied, denied, denied]
        pause = Mock()
        module.verify_local_denials(opener, clock=lambda: 0, sleep=pause)
        self.assertEqual(opener.open.call_count, 4)
        pause.assert_called_once_with(0.5)
        opener.open.side_effect = HTTPError("http://127.0.0.1:8788", 500, "error", {}, None)
        with self.assertRaisesRegex(module.Blocked, "unexpected_unauthenticated_status"):
            module.verify_local_denials(opener, clock=lambda: 0, sleep=pause)

    def test_partial_install_stops_instead_of_creating_credentials(self):
        with patch.object(module.os.path, "lexists", side_effect=[True, False, False, False, False, False]), \
             patch.object(module, "command") as command:
            with self.assertRaises(module.Blocked):
                module.inspect_install(self.config())
            command.assert_not_called()


if __name__ == "__main__":
    unittest.main()

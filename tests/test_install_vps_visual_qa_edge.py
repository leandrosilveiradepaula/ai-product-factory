import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

script = Path(__file__).resolve().parents[1] / "scripts/install_vps_visual_qa_edge.py"
spec = importlib.util.spec_from_file_location("install_vps_visual_qa_edge", script)
edge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(edge)


class EdgeTests(unittest.TestCase):
    def test_dedicated_exact_host_method_routes(self):
        labels = edge.labels()
        rule = labels["traefik.http.routers.factory-visual-qa-edge.rule"]
        self.assertEqual(rule.count("Path("), 3)
        self.assertIn("Host(\x60" + edge.HOST + "\x60)", rule)
        self.assertIn("Method(\x60POST\x60)", rule)
        for path in edge.ROUTES:
            self.assertIn("Path(\x60" + path + "\x60)", rule)
            self.assertIn("location = " + path, edge.nginx_config())
        self.assertNotIn("PathPrefix", rule)
        self.assertEqual(labels["traefik.docker.network"], edge.NETWORK)
        self.assertEqual(labels["traefik.http.routers.factory-visual-qa-edge.tls"], "true")
        self.assertEqual(labels["traefik.http.routers.factory-visual-qa-edge.tls.certresolver"], "mytlschallenge")
        self.assertIn("location / { return 404; }", edge.nginx_config())
        self.assertIn("access_log off;", edge.nginx_config())
        self.assertIn("client_max_body_size 96000;", edge.nginx_config())
        self.assertIn('if ($args != "")', edge.nginx_proxy())

    def test_isolated_relay_and_unix_socket(self):
        argv = edge.container_args(999)
        self.assertIn("--read-only", argv)
        self.assertIn("101:999", argv)
        self.assertIn("ALL", argv)
        self.assertIn("no-new-privileges:true", argv)
        self.assertIn("none", argv)
        self.assertNotIn("--publish", argv)
        self.assertNotIn("--privileged", argv)
        self.assertNotIn("--env", argv)
        self.assertNotIn("docker.sock", " ".join(argv))
        self.assertNotIn("/etc/factory-visual-qa/", " ".join(argv))
        self.assertRegex(edge.IMAGE, r"@sha256:[0-9a-f]{64}$")
        units = edge.proxy_units()
        self.assertIn("SocketMode=0660", units[edge.SOCKET])
        self.assertIn("IPAddressDeny=any", units[edge.PROXY])
        self.assertIn("IPAddressAllow=localhost", units[edge.PROXY])
        self.assertIn("127.0.0.1:8788", units[edge.PROXY])

    def test_http_403_must_come_from_authority(self):
        with patch.object(edge, "http", return_value=(403, b'{"error":"qa_service_denied"}')) as request:
            edge.require_denial(edge.ORIGIN)
            self.assertEqual(request.call_count, 3)
        for response in ((200, b"{}"), (403, b'{"error":"proxy"}'), (404, b"not found")):
            with patch.object(edge, "http", return_value=response), self.assertRaises(edge.Blocked):
                edge.require_denial(edge.ORIGIN)

    def test_tls_not_ready_does_not_reprovision(self):
        from urllib.error import URLError
        with patch.object(edge, "require_denial", side_effect=URLError("certificate")), \
             patch.object(edge, "docker") as docker, self.assertRaisesRegex(edge.Blocked, "tls_not_ready"):
            edge.check_tls(False)
        docker.assert_not_called()

    def test_partial_install_blocks_without_writes(self):
        with patch.object(edge, "check_shared_proxy"), patch.object(edge, "require_denial"), \
             patch.object(edge, "verify_traefik"), \
             patch.object(edge, "docker", side_effect=["", ""]), \
             patch.object(edge.os.path, "lexists", side_effect=[True, False, False]), \
             patch.object(edge, "write_new") as write, self.assertRaisesRegex(edge.Blocked, "partial_edge"):
            edge.install(999)
        write.assert_not_called()


if __name__ == "__main__":
    unittest.main()

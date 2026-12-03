import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from uuid import uuid4

script = Path(__file__).resolve().parents[1] / "scripts/materialize_visual_fixture_policies.py"
spec = importlib.util.spec_from_file_location("materialize_visual_fixture_policies", script)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class FixturePolicyMaterializationTests(unittest.TestCase):
    def test_exact_request_file_and_permissions(self):
        row = {"project_id": str(uuid4()), "request_id": str(uuid4()), "version": 1}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertEqual(module.materialize(json.dumps([row]), root), 1)
            file = root / (row["project_id"] + "." + row["request_id"] + ".json")
            self.assertEqual(file.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(file.read_text()), row)
            with self.assertRaises(ValueError):
                module.materialize(json.dumps([row]), root)

    def test_invalid_bundle_never_creates_files(self):
        row = {"project_id": str(uuid4()), "request_id": str(uuid4())}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for raw in ("{}", "not-json", json.dumps([row, row]),
                        json.dumps([{**row, "request_id": "../escape"}])):
                with self.assertRaises(ValueError):
                    module.materialize(raw, root)
                self.assertEqual(list(root.iterdir()), [])
            root.chmod(0o755)
            with self.assertRaises(ValueError):
                module.materialize(json.dumps([row]), root)

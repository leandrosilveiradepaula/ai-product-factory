import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT = (ROOT / ".github/workflows/resident-handoff.yml").read_text()


class ResidentHandoffWorkflow(unittest.TestCase):
    def test_manual_only_and_default_branch_envelope(self):
        self.assertIn("workflow_dispatch:", TEXT)
        for forbidden in ("pull_request", "push:", "schedule:", "workflow_run"):
            self.assertNotIn(forbidden, TEXT)
        self.assertIn("ref: ${{ github.event.repository.default_branch }}", TEXT)

    def test_disabled_by_default_and_no_extra_secrets_or_permissions(self):
        self.assertIn("vars.FACTORY_RESIDENT_HANDOFF_ENABLED", TEXT)
        self.assertEqual(TEXT.count("secrets."), 1)
        self.assertIn("secrets.FACTORY_GITHUB_TOKEN", TEXT)
        self.assertNotIn("id-token", TEXT)
        self.assertNotIn("write", TEXT.replace("workflow_dispatch", ""))

    def test_inputs_go_through_env_and_are_pattern_checked(self):
        self.assertNotIn("${{ inputs.", TEXT.split("run: |", 1)[1])
        self.assertIn("docs/option-c/envelopes/", TEXT)

    def test_symlink_and_path_escape_are_refused(self):
        self.assertIn('test ! -L "$ENVELOPE"', TEXT)
        self.assertIn('realpath "$ENVELOPE"', TEXT)

    def test_fin_001_envelope_is_valid_for_the_adapter(self):
        import json
        import sys
        sys.path.insert(0, str(ROOT / "src"))
        from ai_product_factory.resident_agent_handoff import TaskEnvelope
        env = TaskEnvelope.from_dict(json.loads((ROOT / "docs/option-c/envelopes/fin-001.json").read_text()))
        self.assertEqual(env.task_id, "FIN-001")


if __name__ == "__main__":
    unittest.main()

import unittest
from pathlib import Path

TEXT = (Path(__file__).resolve().parents[1] / ".github/workflows/resident-planner.yml").read_text()


class ResidentPlannerWorkflow(unittest.TestCase):
    def test_disabled_by_default_and_runs_from_default_branch(self):
        self.assertIn("vars.FACTORY_RESIDENT_PLANNER_ENABLED == 'true'", TEXT)
        self.assertIn("ref: ${{ github.event.repository.default_branch }}", TEXT)
        for forbidden in ("pull_request", "push:", "workflow_run", "id-token"):
            self.assertNotIn(forbidden, TEXT)

    def test_minimal_secret_and_permissions(self):
        self.assertEqual(TEXT.count("secrets."), 1)
        self.assertIn("secrets.FACTORY_GITHUB_TOKEN", TEXT)
        self.assertIn("permissions:\n  contents: read", TEXT)
        self.assertNotIn("write", TEXT.replace("workflow_dispatch", ""))

    def test_backlog_path_is_fixed(self):
        self.assertIn("docs/option-c/backlog/agente-financeiro.json", TEXT)
        self.assertNotIn("${{ inputs.", TEXT)


if __name__ == "__main__":
    unittest.main()

import unittest
from pathlib import Path

TEXT = (Path(__file__).resolve().parents[1] / ".github/workflows/resident-planner.yml").read_text()


class ResidentPlannerWorkflow(unittest.TestCase):
    def test_disabled_by_default_and_runs_from_default_branch(self):
        self.assertIn("vars.FACTORY_RESIDENT_PLANNER_ENABLED == 'true'", TEXT)
        self.assertIn("ref: ${{ github.event.repository.default_branch }}", TEXT)
        for forbidden in ("pull_request", "workflow_run"):
            self.assertNotIn(forbidden, TEXT)

    def test_push_trigger_is_limited_to_main_and_backlog_files(self):
        head = TEXT.split("permissions:")[0]
        self.assertEqual(head.count("push:"), 1)
        self.assertIn("branches: [main]", head)
        self.assertIn("'src/ai_product_factory/generated_backlog/**'", head)
        self.assertIn("'docs/option-c/backlog/**'", head)

    def test_minimal_secret_and_permissions(self):
        self.assertEqual(TEXT.count("secrets."), 1)
        self.assertIn("secrets.FACTORY_GITHUB_TOKEN", TEXT)
        self.assertIn("permissions:\n  contents: read", TEXT)
        body = TEXT.replace("workflow_dispatch", "")
        # The only write is the OIDC identity used to mint the repository-scoped
        # App token through the Control Plane broker (no contents/issues write).
        self.assertEqual(body.count(": write"), 1)
        self.assertIn("id-token: write", body)
        self.assertIn("./.github/actions/control-plane-oidc", body)

    def test_backlog_path_is_fixed(self):
        self.assertIn("docs/option-c/backlog/agente-financeiro.json", TEXT)
        # The only input is passed through an env var, never interpolated into the shell script.
        lines = [l.strip() for l in TEXT.splitlines() if "${{ inputs." in l]
        self.assertEqual(lines, ["PLANNER_CLOSED_ISSUES: ${{ inputs.closed_issues }}"])
        self.assertIn('--closed-issues "${PLANNER_CLOSED_ISSUES:-}"', TEXT)


if __name__ == "__main__":
    unittest.main()

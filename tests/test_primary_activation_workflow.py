"""Contract checks for opt-in paid execution in GitHub Actions.

These tests never access OpenAI, GitHub Actions, or the Control Plane.
"""
from pathlib import Path
import re
import unittest

ROOT=Path(__file__).resolve().parents[1]
WF=(ROOT/".github/workflows/autonomous-runner.yml")
RUNTIME=(ROOT/"src/ai_product_factory/runtime_cli.py")


class PrimaryActivationWorkflowTests(unittest.TestCase):
    def test_product_and_direct_are_explicit_opt_in_default_false(self):
        workflow=WF.read_text()
        opt_in="FACTORY_PRIMARY_MODEL_ENABLED: ${{ vars.FACTORY_PRIMARY_MODEL_ENABLED == 'true' && 'true' || 'false' }}"
        self.assertEqual(workflow.count(opt_in),2)  # Protected Product Stage and Direct only
        dispatch=workflow.split("\n  dispatch:\n",1)[1].split("\n  direct:\n",1)[0]
        self.assertIn("FACTORY_PRIMARY_MODEL_ENABLED: ${{ needs.product-stage.outputs.primary_ready == 'true' && 'true' || 'false' }}",dispatch)
        self.assertNotIn('FACTORY_PRIMARY_MODEL_ENABLED: "true"',workflow)
        self.assertNotIn('FACTORY_PRIMARY_MODEL_ENABLED: "false"',workflow)

    def test_visual_preview_has_a_separate_conjunctive_paid_gate(self):
        workflow = WF.read_text()
        preview = workflow.split("\n  preview:\n", 1)[1].split("\n  alerts:\n", 1)[0]
        step = preview.split("      - name: Run at most one verified Preview", 1)[1]
        gate = (
            "vars.FACTORY_VISUAL_REVIEW_QUEUE_ENABLED == 'true' && "
            "vars.FACTORY_VISUAL_FIXTURE_EGRESS_ENABLED == 'true' && "
            "vars.FACTORY_PRIMARY_MODEL_ENABLED == 'true' && "
            "(vars.FACTORY_PRIMARY_MODEL_PROVIDER == '' || vars.FACTORY_PRIMARY_MODEL_PROVIDER == 'openai')"
        )
        self.assertIn("environment: openai-api", preview)
        self.assertIn("if: ${{ steps.preview_probe.outputs.work == 'true' }}", step)
        self.assertIn("FACTORY_PRIMARY_MODEL_ENABLED: ${{ " + gate + " && 'true' || 'false' }}", step)
        for name in ("OPENAI_API_KEY", "FACTORY_VISUAL_FIXTURE_POLICIES_JSON"):
            self.assertEqual(preview.count(name + ": "), 1)
            self.assertIn(name + ": ${{ " + gate + " && secrets." + name + " || '' }}", step)
        self.assertIn("unset FACTORY_VISUAL_FIXTURE_POLICIES_JSON", step)

    def test_job_scopes_and_budget_ceiling_not_weakened(self):
        workflow=WF.read_text()
        product=workflow.split("\n  product-stage:\n",1)[1].split("\n  change-set-integration:\n",1)[0]
        direct=workflow.split("\n  direct:\n",1)[1].split("\n  codex:\n",1)[0]
        for job in (product,direct):
            self.assertIn("environment: openai-api",job)
            self.assertNotIn("FACTORY_MODEL_BUDGET_USD:",job)
            self.assertNotIn("FACTORY_MODEL_RESERVE_USD:",job)
            self.assertIn("OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}",job)
            self.assertIn("vars.FACTORY_PRIMARY_MODEL_ENABLED == 'true'",job)
        self.assertIn("steps.readiness.outputs.primary_model == 'true'",product)
        self.assertIn("env.FACTORY_PRIMARY_MODEL_ENABLED == 'true'",direct)

    def test_runtime_checks_cost_and_auth_before_any_claim(self):
        source=RUNTIME.read_text()
        for mode in ("def run_product_once(", "def run_direct_once("):
            body=source.split(mode,1)[1].split("\ndef ",1)[0]
            self.assertIn("require_primary_runtime_enabled()",body)
            self.assertIn("require_selected_primary_capacity()",body)
        capacity=source.split("def require_selected_primary_capacity()",1)[1].split("\ndef ",1)[0]
        self.assertIn('selected_primary_provider()=="infodive_ibm_cloud"',capacity)
        self.assertIn("require_private_runtime_capacity()",capacity)
        self.assertIn("else:\n  require_paid_runtime_budget()",capacity)
        policy=(ROOT/"src/ai_product_factory/primary_cost_config.py").read_text()
        self.assertIn("ledger.unknown_cost_events > 0",policy)
        self.assertIn("SupabaseOperationalHealthReader().read_cost_ledger()",policy)
        self.assertIn("require_primary_cost_capacity",source)
        self.assertIn('os.getenv("FACTORY_PRIMARY_MODEL_ENABLED")!="true"',source)

    def test_empty_manual_or_vps_wake_cannot_enter_paid_product_stage(self):
        workflow=WF.read_text()
        product=workflow.split("\n  product-stage:\n",1)[1].split("\n  change-set-integration:\n",1)[0]
        for step in ("Record run-linked Product Stage readiness without paid model calls",
                     "Process at most one product-stage run"):
            block=product.split("      - name: "+step,1)[1].split("      - name:",1)[0]
            guard=next(line for line in block.splitlines() if line.strip().startswith("if:"))
            self.assertIn("needs.schedule-probe.outputs.product_work == 'true'",guard)
            self.assertNotIn("github.event_name == 'workflow_dispatch'",guard)
        self.assertIn("steps.product_readiness_evidence.outputs.ready == 'true'",product)
        self.assertIn("steps.readiness.outputs.primary_model == 'true'",product)

    def test_never_introduce_runtime_merge_or_paid_probe(self):
        workflow=WF.read_text()
        self.assertNotIn("gh pr merge",workflow)
        self.assertNotIn("auto-merge",workflow)


if __name__=="__main__":
    unittest.main()

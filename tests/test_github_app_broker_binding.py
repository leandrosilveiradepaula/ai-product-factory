from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class GitHubAppBrokerBindingTests(unittest.TestCase):
    def test_edge_broker_revalidates_exact_repository_before_returning_token(self):
        edge = (ROOT / "supabase/functions/factory-runtime-control-plane/index.ts").read_text()
        self.assertIn('"https://api.github.com/repositories/"+repositoryId', edge)
        self.assertIn("github_app_repository_binding_mismatch", edge)
        self.assertIn("repositoryBody?.full_name", edge)
        self.assertIn('repositories:[repository.split("/")[1]]', edge)
        self.assertNotIn("repository_ids:[repositoryId]", edge)
        self.assertIn("token_persisted:false", edge)

    def test_edge_broker_normalizes_legacy_pkcs1_without_persisting_key_material(self):
        edge = (ROOT / "supabase/functions/factory-runtime-control-plane/index.ts").read_text()
        self.assertIn("normalizeRsaPrivateKeyToPkcs8", edge)
        self.assertIn("-----BEGIN RSA PRIVATE KEY-----", edge)
        self.assertIn('bytesToPem("PRIVATE KEY",pkcs8)', edge)
        self.assertIn('importPKCS8(normalizeRsaPrivateKeyToPkcs8(privateKey),"RS256")', edge)
        self.assertNotIn('console.log(privateKey', edge)
        self.assertNotIn('console.error(privateKey', edge)

    def test_python_runtime_rejects_broker_binding_or_persistence_drift(self):
        runtime = (ROOT / "src/ai_product_factory/github_app_runtime.py").read_text()
        self.assertIn("broker returned a different installation", runtime)
        self.assertIn("broker returned a different repository", runtime)
        self.assertIn("token persistence contract was not proven", runtime)

    def test_token_mint_is_restricted_to_autonomous_runner_identity(self):
        edge = (ROOT / "supabase/functions/factory-runtime-control-plane/index.ts").read_text()
        self.assertIn("github_app_token_workflow_not_allowed", edge)
        self.assertIn("github_app_token_event_not_allowed", edge)
        self.assertIn(".github/workflows/autonomous-runner.yml@refs/heads/main", edge)
        self.assertIn('["schedule","workflow_dispatch","issue_comment","push"]', edge)
        self.assertIn(".github/workflows/crm-cross-repo-preflight.yml@refs/heads/main", edge)

    def test_resident_planner_may_mint_app_token_but_not_use_generic_proxy(self):
        edge = (ROOT / "supabase/functions/factory-runtime-control-plane/index.ts").read_text()
        ref = ".github/workflows/resident-planner.yml@refs/heads/main"
        self.assertIn(ref, edge)
        generic_block = edge.split("const GENERIC_PROXY_WORKFLOW_REFS = new Set([",1)[1].split("]);",1)[0]
        self.assertNotIn(ref, generic_block)

    def test_console_wake_mints_only_for_trusted_main_runner_and_bot(self):
        edge = (ROOT / "supabase/functions/factory-runtime-control-plane/index.ts").read_text()
        self.assertIn('const trustedConsoleWake=eventName==="repository_dispatch"', edge)
        self.assertIn('&& workflowRef===TRUSTED_BACKUP_WORKFLOW_REF', edge)
        self.assertIn('&& String(identity.actor||"")==="infodive-ai-product-factory[bot]"', edge)
        self.assertIn('if(!standardTokenEvent && !trustedConsoleWake)', edge)
        self.assertIn('github_app_token_event_not_allowed', edge)
        self.assertIn('const standardTokenEvent=["schedule","workflow_dispatch","issue_comment","push"]', edge)
        self.assertNotIn('["schedule","workflow_dispatch","issue_comment","push","repository_dispatch"]', edge)
        self.assertIn('String(payload.workflow_ref??"")!==TRUSTED_BACKUP_WORKFLOW_REF ||', edge)
        self.assertIn('String(payload.actor??"")!=="infodive-ai-product-factory[bot]"', edge)
        self.assertIn('if(event==="workflow_run")', edge)

    def test_crm_workflow_is_not_authorized_for_generic_control_plane_proxy(self):
        edge = (ROOT / "supabase/functions/factory-runtime-control-plane/index.ts").read_text()
        self.assertIn("GENERIC_PROXY_WORKFLOW_REFS", edge)
        generic_block = edge.split("const GENERIC_PROXY_WORKFLOW_REFS = new Set([",1)[1].split("]);",1)[0]
        self.assertIn(".github/workflows/autonomous-runner.yml@refs/heads/main", generic_block)
        self.assertIn(".github/workflows/control-plane-oidc-preflight.yml@refs/heads/main", generic_block)
        self.assertNotIn(".github/workflows/crm-cross-repo-preflight.yml@refs/heads/main", generic_block)
        self.assertIn("github_oidc_proxy_workflow_not_allowed", edge)
        self.assertIn(".github/workflows/crm-cross-repo-preflight.yml@refs/heads/main", edge)

    def test_backup_oidc_does_not_gain_github_app_minting(self):
        edge=(ROOT/"supabase/functions/factory-runtime-control-plane/index.ts").read_text()
        self.assertIn('if(event==="workflow_run")',edge)
        self.assertIn('String(payload.workflow_ref??"")!==TRUSTED_BACKUP_WORKFLOW_REF',edge)
        self.assertIn('["schedule","workflow_dispatch","issue_comment","push"]',edge)
        self.assertNotIn('["schedule","workflow_dispatch","issue_comment","push","workflow_run"]',edge)

    def test_broker_denials_are_bounded_and_do_not_echo_raw_details(self):
        edge = (ROOT / "supabase/functions/factory-runtime-control-plane/index.ts").read_text()
        self.assertIn('error:"github_oidc_claim_mismatch"', edge)
        self.assertIn('error:"github_app_upstream_permission_denied"', edge)
        self.assertIn('return json(403,{error:"forbidden"})', edge)
        self.assertNotIn('return json(403,{error:"forbidden",detail})', edge)

    def test_crm_preflight_uses_oidc_and_ephemeral_app_token_not_pat(self):
        workflow = (ROOT / ".github/workflows/crm-cross-repo-preflight.yml").read_text()
        self.assertIn("id-token: write", workflow)
        self.assertIn("./.github/actions/control-plane-oidc", workflow)
        self.assertIn("resolve_github_token(repository)", workflow)
        self.assertIn('"auth":"github_app_ephemeral"', workflow)
        self.assertNotIn("FACTORY_GITHUB_TOKEN", workflow)


if __name__ == "__main__":
    unittest.main()

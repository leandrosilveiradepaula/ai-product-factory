import unittest
from unittest.mock import patch
from ai_product_factory.readiness_refresh_admission import refresh_decision
from ai_product_factory.independent_native_schedule_proof import NativeScheduleProof, NativeScheduleProofBlocked
from ai_product_factory.readiness_prewrite_guard import EXPECTED
from ai_product_factory.visual_ci_source_bridge import REPOSITORY

class ReadinessRefreshAdmissionTests(unittest.TestCase):
    def decision(self,rows):
        sha="a"*40
        with patch("ai_product_factory.readiness_refresh_admission.bind_exact_ci_source",return_value={"workflow_run":{"id":2}}):
            return refresh_decision(repository=REPOSITORY,assessed_commit=sha,
                event={"workflow_run":{"name":"Control Plane OIDC preflight"}},
                validation_run_id=2,github_get=lambda _:None,control_plane_get=lambda _:rows)
    def test_no_native_proof_no_certification(self):
        with patch("ai_product_factory.readiness_refresh_admission.select_native_schedule_proof",
                   side_effect=NativeScheduleProofBlocked("no_matching_native_schedule_proof")):
            self.assertEqual(self.decision([])["reason"],"waiting_native_schedule")
    def test_existing_exact_certificate_does_not_repeat(self):
        criteria={}
        for domain,key in EXPECTED: criteria.setdefault(domain,{})[key]={"status":"passed"}
        with patch("ai_product_factory.readiness_refresh_admission.select_native_schedule_proof") as source:
            out=self.decision([dict(repository=REPOSITORY,assessed_commit="a"*40,state="persisted",
                is_current=True,report={"criteria":criteria})])
        self.assertEqual(out["reason"],"already_certified")
        source.assert_not_called()
    def test_native_schedule_available_admits_reverification_not_pass(self):
        with patch("ai_product_factory.readiness_refresh_admission.select_native_schedule_proof",
                   return_value=NativeScheduleProof(12,"a"*40,{})):
            out=self.decision([])
        self.assertTrue(out["run"]);self.assertEqual(out["source_run_id"],12)
        self.assertEqual((out["paid_calls"],out["writes"]),(0,0))
    def test_wrong_identity_or_unavailable_evidence_denied(self):
        with self.assertRaises(ValueError):self.decision([{"repository":"other/repo"}])
        with patch("ai_product_factory.readiness_refresh_admission.select_native_schedule_proof",
                   side_effect=NativeScheduleProofBlocked("native_schedule_main_drift")):
            with self.assertRaises(NativeScheduleProofBlocked):self.decision([])

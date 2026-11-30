import unittest
from ai_product_factory.readiness_console_admission import console_capture_decision
from ai_product_factory.visual_ci_source_bridge import REPOSITORY, REFRESH, REFRESH_NAMES, REFRESH_PATH, VPS_REFRESH, REFRESH_WORKFLOW_ID, VISUAL, VISUAL_PATH

SHA="a"*40
def upstream(name="validate"):
    return {"workflow_run":{"name":name,"path":REFRESH_PATH if name in REFRESH_NAMES else ".github/workflows/validate.yml",
        "event":"workflow_dispatch" if name==VPS_REFRESH else ("schedule" if name==REFRESH else "push"),
        "workflow_id":REFRESH_WORKFLOW_ID if name in REFRESH_NAMES else 1,"id":12,"head_branch":"main",
        "head_sha":SHA,"status":"completed","conclusion":"success","repository":{"full_name":REPOSITORY}}}
def capture(status="in_progress", conclusion=None, **overrides):
    return {"id":13,"name":VISUAL,"path":VISUAL_PATH,"event":"push","head_branch":"main",
        "head_sha":SHA,"status":status,"conclusion":conclusion,"run_attempt":1,
        "repository":{"full_name":REPOSITORY},**overrides}

class ConsoleCaptureAdmissionTests(unittest.TestCase):
    def decision(self, rows, *, event=None, main=SHA, count=None):
        def get(path):
            if "/git/ref/heads/main" in path:
                return {"object":{"sha":main}}
            self.assertIn("head_sha="+SHA,path)
            return {"total_count":len(rows) if count is None else count,"workflow_runs":rows}
        return console_capture_decision(repository=REPOSITORY,assessed_commit=SHA,
            event=upstream() if event is None else event,github_get=get)
    def test_exact_capture_pending_defers_without_granting_certificate(self):
        for status in ("queued","in_progress","waiting","requested","pending"):
            for event in (upstream(),upstream(REFRESH),upstream(VPS_REFRESH)):
                out=self.decision([capture(status)],event=event)
                self.assertFalse(out["run"])
                self.assertEqual(out["reason"],"waiting_exact_console_capture")
                self.assertFalse(out["certification_granted"])
                self.assertEqual((out["writes"],out["paid_calls"]),(0,0))
    def test_no_capture_or_completed_capture_never_grants_pass(self):
        for rows in ([],[capture("completed","failure")],[capture("completed","success")],
                     [capture(run_attempt=2)],[capture(),capture("completed","success",id=14)]):
            out=self.decision(rows)
            self.assertTrue(out["run"])
            self.assertFalse(out["certification_granted"])
    def test_untrusted_or_ambiguous_input_fails_closed(self):
        for rows in ([capture(head_sha="b"*40)],[capture(event="pull_request")],[capture(event="workflow_dispatch")],
                     [capture(repository={"full_name":"other/repo"})],[capture(),capture()],
                     [capture("in_progress","success")]):
            with self.assertRaises(ValueError): self.decision(rows)
        with self.assertRaises(ValueError):self.decision([],main="b"*40)
        with self.assertRaises(ValueError):self.decision([],count=1)
        event=upstream();event["workflow_run"]["conclusion"]="failure"
        with self.assertRaises(ValueError):self.decision([],event=event)

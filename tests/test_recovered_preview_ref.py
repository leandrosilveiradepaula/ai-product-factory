import unittest
from unittest.mock import patch
from ai_product_factory.preview_followup_queue import SupabasePreviewFollowupQueue
from ai_product_factory.recovered_preview_ref import read_recovered_preview_ref


class RecoveredPreviewReceiptTests(unittest.TestCase):
    def fixture(self):
        run="1c3e25a6-db54-4eb2-a72c-8f2c0c6e8f78"
        project="19f0f200-3777-46c6-969a-acf0d3426ff1"
        task="e30ee0cb-0be3-4ddc-a10e-d653d25fa266"
        journey="c43e7781-7cb9-49fd-8459-cc358880df0a"
        cs="13d7646f-ba42-4318-8f3c-2d643f00887d"
        at="2026-11-30T16:31:36.727983+00:00"
        old="a"*40; new="b"*40; main="c"*40
        branch="preview/journey-"+journey[:8]+"-"+cs
        opts=dict(run_id=run,task_id=task,project_id=project,journey_id=journey,
            candidate_commit=new,pr_number=8,binding=dict(journey_id=journey,project_id=project,
              preview_branch_prefix="preview/journey-"+journey[:8],preview_base_ref="main",release_base_ref="main"),
            metadata=dict(source="change-set",change_set_id=cs,journey_candidate_recovery_v2=dict(
              journey_id=journey,previous_commit=old,candidate_commit=new,at=at,
              release_authorized=False,new_browser_evidence_required=True)))
        superseded=dict(run_id=run,project_id=project,task_id=task,actor_type="system",
            actor_ref="blocked-candidate-reconciler",event_type="journey.preview_candidate.superseded",created_at=at,
            payload=dict(journey_id=journey,previous_commit=old,candidate_commit=new,
              current_main_sha=main,release_authorized=False,old_evidence_preserved=True,new_browser_evidence_required=True))
        promotion=dict(run_id=run,project_id=None,task_id=None,actor_type="factory",
            actor_ref="preview-followup",event_type="preview.promotion_completed",created_at="2026-11-30T10:29:04+00:00",
            payload=dict(branch=branch,candidate_commit=old,pr_number=8))
        return opts,superseded,promotion

    def invoke(self,opts,superseded,promotion):
        calls=[]
        def read(path):
            calls.append(path)
            self.assertIn("run_id=eq."+opts["run_id"],path)
            self.assertIn("limit=1",path)
            return [superseded] if "journey.preview_candidate.superseded" in path else [promotion]
        return read_recovered_preview_ref(read=read,**opts),calls

    def test_real_receipt_shape_allows_exact_historical_ref(self):
        opts,s,p=self.fixture()
        result,calls=self.invoke(opts,s,p)
        self.assertIsNotNone(result)
        self.assertEqual(result.previous_commit,"a"*40)
        self.assertEqual(result.branch,p["payload"]["branch"])
        self.assertEqual(len(calls),2)

    def test_no_receipt_no_queries(self):
        opts,s,p=self.fixture()
        opts["metadata"].pop("journey_candidate_recovery_v2")
        result,calls=self.invoke(opts,s,p)
        self.assertIsNone(result);self.assertEqual(calls,[])

    def test_rejects_cross_run_stale_or_malformed_evidence(self):
        changes=[
            lambda o,s,p:s.update(run_id="other"),
            lambda o,s,p:s.update(project_id="other"),
            lambda o,s,p:s.update(task_id="other"),
            lambda o,s,p:s.update(actor_ref="other"),
            lambda o,s,p:s["payload"].update(journey_id="other"),
            lambda o,s,p:s["payload"].update(candidate_commit="d"*40),
            lambda o,s,p:s["payload"].update(release_authorized=True),
            lambda o,s,p:s["payload"].update(new_browser_evidence_required=False),
            lambda o,s,p:p.update(run_id="other"),
            lambda o,s,p:p.update(project_id="other"),
            lambda o,s,p:p.update(actor_type="user"),
            lambda o,s,p:p["payload"].update(branch="preview/other"),
            lambda o,s,p:p["payload"].update(pr_number=9),
            lambda o,s,p:p["payload"].update(candidate_commit="d"*40),
            lambda o,s,p:p.update(created_at=s["created_at"]),
            lambda o,s,p:o["metadata"]["journey_candidate_recovery_v2"].update(at="bad"),
            lambda o,s,p:o["metadata"]["journey_candidate_recovery_v2"].update(release_authorized=True),
            lambda o,s,p:o["binding"].update(preview_branch_prefix="preview/other"),
        ]
        for mutate in changes:
            with self.subTest(mutate=mutate):
                opts,s,p=self.fixture();mutate(opts,s,p)
                self.assertIsNone(self.invoke(opts,s,p)[0])

    def test_selector_carries_proof_only_for_executing_current_journey(self):
        for state, expected in (("executing", True), ("preview_verified", False),
                                ("awaiting_release", False)):
            with self.subTest(state=state):
                opts,s,p=self.fixture()
                run=opts["run_id"]; project=opts["project_id"]; task=opts["task_id"]
                journey=opts["journey_id"]; candidate=opts["candidate_commit"]
                old=opts["metadata"]["journey_candidate_recovery_v2"]["previous_commit"]
                meta={**opts["metadata"],"github_issue":{"number":7},"execution_generation":1}
                binding=opts["binding"]
                rows=[
                    [dict(id=run,task_id=task,journey_id=journey,execution_route="direct",
                          candidate_commit=candidate,branch_name="factory/journey-"+journey,metadata=meta)],
                    [], [dict(project_id=project)],
                    [dict(project_key="studio",name="Studio",repository="owner/repo",manifest={})],
                    [dict(metadata=dict(pr=8,head_sha=old))],
                    [dict(metadata=dict(previous_commit=old,old_sha=old,new_sha=candidate,
                         candidate_commit=candidate,change_set_id=meta["change_set_id"],pr_number=8,
                         compare_status="ahead"))],
                    [dict(status="success",baseline_ref=candidate,result={"passed":True})],
                    [dict(id=journey,project_id=project,request_id="request",binding=binding,
                          execution_generation=1,state=state)],
                ]
                if expected:
                    rows += [[s],[p]]
                rows += [[dict(id=meta["change_set_id"],project_id=project,team_plan_id="team-plan",release_run_id=run,candidate_commit=candidate)],
                         [dict(id="team-plan",project_id=project,plan={"task_assignments":[]})]]
                with patch.object(SupabasePreviewFollowupQueue,"_get",side_effect=rows) as read:
                    selected=SupabasePreviewFollowupQueue(url="https://x.supabase.co",secret_key="sb_secret_x").next_pending(required_run_id=run)
                self.assertEqual(selected.run_id,run)
                self.assertEqual(selected.candidate_commit,candidate)
                self.assertEqual(selected.recovered_preview_ref is not None,expected)
                self.assertEqual(read.call_count,len(rows))
                if expected:
                    self.assertEqual(selected.recovered_preview_ref.branch,p["payload"]["branch"])
                    self.assertEqual(selected.recovered_preview_ref.previous_commit,old)

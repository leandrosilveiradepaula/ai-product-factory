import copy
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs
from uuid import UUID

from ai_product_factory.late_release_reassessment import (
    find_late_release_candidate, qualify_late_release_evidence, require_existing_late_preview,
)
from ai_product_factory.preview_followup_queue import SupabasePreviewFollowupQueue
from ai_product_factory.github_loop import CIState
from ai_product_factory.preview_candidate_promotion import PreviewPromotionPolicy
from ai_product_factory.schedule_probe import SupabaseScheduleProbe

RID, PID, JID, TID, CID, REQ, DID, REPORT, DECISION, E1, E2 = (
    str(UUID(int=i)) for i in range(1,12)
)
SHA="a"*40
SOURCE="b"*40
DIGEST="c"*64
REPO="owner/studio"
BRANCH="factory/journey-"+JID
URL="https://studio-git-feature-team.vercel.app"
REF="https://github.com/owner/studio/actions/runs/101/job/202"
KEYS=("migration_validation","rollback_analysis")


def fixture():
    binding={"journey_id":JID,"project_id":PID,"request_id":REQ,
             "execution_generation":1,"policy_version":1,"policy_digest":DIGEST,
             "repository":REPO,"source_commit":SOURCE,"source_ref":"main",
             "source_mode":"main_snapshot","integration_branch":BRANCH,
             "preview_base_ref":"main","release_base_ref":"main","binding_version":2}
    manifest={"preview":{"required":True,"provider":"vercel","mode":"github","project_name":"studio"},
              "journey_delivery_binding_v2":{"enabled":True,"version":1,"digest":DIGEST}}
    run={"id":RID,"task_id":TID,"journey_id":JID,"candidate_commit":SHA,"branch_name":BRANCH,
         "status":"release_policy_blocked","lease_owner":None,"lease_expires_at":None,
         "execution_route":"direct","metadata":{"source":"change-set","change_set_id":CID,
         "execution_generation":1,"github_issue":{"number":7}}}
    report={"candidate_commit":SHA,"release_state":"blocked","cost":{"unknown_paid_cost":False},
         "blockers":["missing Definition of Done checks: migration_validation, rollback_analysis",
                     "migration change requires verified rollback or forward-recovery evidence",
                     "production release requires human gate"],
         "definition_of_done":{"definition_id":DID,"version":5,"satisfied":["github_ci"],
                 "missing":[{"key":k,"evidence_type":k,"human_only":False} for k in KEYS]+
                           [{"key":"human_release","human_only":True}]},
         "product_complete":False}
    data={
        "factory_runs":[run],
        "factory_release_reports":[{"id":REPORT,"project_id":PID,"run_id":RID,"policy_decision_id":DECISION,
            "candidate_commit":SHA,"status":"blocked","report":report,
            "rollback":{"source_candidate":SHA,"migration_change":True},"updated_at":"2026-12-01T12:00:00Z"}],
        "factory_definition_of_done_evidence":[
            {"id":eid,"definition_id":DID,"run_id":RID,"check_key":k,"evidence_type":k,
             "status":"passed","evidence_ref":REF,"created_at":"2026-12-01T12:01:00Z",
             "metadata":{"source":"github_actions_exact_sha_isolated_postgresql","candidate_commit":SHA,
                  "production_migration_applied":False,"release_authorized":False,"workflow_run_id":101,
                  "job_id":202,"repository":REPO,"pr_number":11}}
            for eid,k in zip((E1,E2),KEYS)],
        "factory_tasks":[{"id":TID,"project_id":PID,"journey_id":JID,"status":"integrated"}],
        "factory_projects":[{"id":PID,"project_key":"studio","name":"Studio","repository":REPO,
                             "is_active":True,"manifest":manifest}],
        "factory_project_execution_controls":[{"project_id":PID,"state":"running","generation":1}],
        "factory_journeys":[{"id":JID,"project_id":PID,"request_id":REQ,"state":"preview_verified",
              "execution_generation":1,"project_policy_version":1,"policy_digest":DIGEST,
              "binding":binding,"binding_version":2,"source_commit":SOURCE,"candidate_commit":SHA,
              "preview_merge_sha":None,"production_release_sha":None}],
        "factory_change_sets":[{"id":CID,"project_id":PID,"journey_id":JID,"root_task_id":TID,"release_run_id":RID,
              "status":"ci_pending","candidate_commit":SHA,"integration_branch":BRANCH,"team_plan_id":REQ,
              "lease_owner":None,"lease_expires_at":None,"metadata":{
                 "integration_release_request":{"branch":BRANCH,"candidate_commit":SHA,"pr_number":11},
                 "integration_epoch_receipt":{"project_id":PID,"generation":1,"candidate_commit":SHA}}}],
        "factory_execution_team_plans":[{"id":REQ,"project_id":PID,"plan":{"task_assignments":[]}}],
        "factory_human_gates":[],
        "factory_evaluations":[{"status":"success","baseline_ref":URL,"created_at":"2026-12-01T11:59:00Z",
             "result":{"candidate_commit":SHA,"preview_url":URL}}],
        "factory_deployments":[{"status":"success","environment":"preview",
             "metadata":{"provider":"vercel-github","candidate_commit":SHA,"preview_url":URL}}],
        "factory_tool_usage":[{"metadata":{"pr":11,"head_sha":SHA}}],
    }
    return run,data


def reader(data):
    def read(path):
        table, query=path.split("?",1)
        filters=parse_qs(query)
        if table=="factory_runs" and filters.get("status")==["eq.preview_ready"]:
            return []
        rows=copy.deepcopy(data.get(table,[]))
        if table=="factory_definition_of_done_evidence":
            key=filters["check_key"][0][3:]
            rows=[r for r in rows if r["check_key"]==key]
        if table=="factory_evaluations" and filters.get("eval_type")==["eq.quality_gate"]:
            return [{"status":"success","baseline_ref":SHA,"result":{"passed":True}}]
        return rows
    return read


class LateReleaseReassessmentTests(unittest.TestCase):
    def test_two_new_same_sha_proofs_select_original_run_without_mutation(self):
        run,data=fixture()
        before=copy.deepcopy(data)
        selected=find_late_release_candidate(reader(data))
        self.assertIsNotNone(selected)
        self.assertEqual(selected[0],run)
        proof=selected[1]
        self.assertEqual(proof.proof_ids,(E1,E2))
        self.assertEqual(proof.candidate_commit,SHA)
        self.assertFalse(proof.audit_payload()["release_authorized"])
        self.assertFalse(proof.prior_report["product_complete"])
        self.assertEqual(data,before)
        self.assertIsNone(find_late_release_candidate(reader(data),exclude_run_ids=(RID,)))

    def test_no_work_for_unchanged_blockers_and_stale_or_unrelated_proof(self):
        cases=[
            lambda d:d["factory_definition_of_done_evidence"].pop(),
            lambda d:d["factory_definition_of_done_evidence"][0].update(created_at="2026-12-01T11:00:00Z"),
            lambda d:d["factory_definition_of_done_evidence"][0].update(status="failure"),
            lambda d:d["factory_definition_of_done_evidence"][0].update(run_id=REQ),
            lambda d:d["factory_definition_of_done_evidence"][0]["metadata"].update(candidate_commit=SOURCE),
            lambda d:d["factory_definition_of_done_evidence"][0]["metadata"].update(production_migration_applied=True),
            lambda d:d["factory_definition_of_done_evidence"][0].update(evidence_ref="https://github.com/other/studio/actions/runs/101/job/202"),
            lambda d:d["factory_release_reports"][0]["report"]["cost"].update(unknown_paid_cost=True),
            lambda d:d["factory_release_reports"][0]["report"]["blockers"].append("unknown additional blocker"),
            lambda d:d["factory_release_reports"][0].update(updated_at="2026-12-01T12:02:00Z"),
            lambda d:d["factory_project_execution_controls"][0].update(state="paused"),
            lambda d:d["factory_project_execution_controls"][0].update(generation=2),
            lambda d:d["factory_journeys"][0].update(candidate_commit=SOURCE),
            lambda d:d["factory_journeys"][0].update(state="awaiting_release"),
            lambda d:d["factory_projects"][0]["manifest"]["journey_delivery_binding_v2"].update(digest="d"*64),
            lambda d:d["factory_change_sets"][0].update(lease_owner="busy"),
            lambda d:d["factory_change_sets"][0].update(release_run_id=REQ),
            lambda d:d["factory_change_sets"][0]["metadata"]["integration_release_request"].update(pr_number=12),
            lambda d:d["factory_human_gates"].append({"id":REQ}),
            lambda d:d["factory_evaluations"][0].update(status="failure"),
            lambda d:d["factory_deployments"][0]["metadata"].update(candidate_commit=SOURCE),
            lambda d:d["factory_runs"][0].update(status="awaiting_release"),
        ]
        for mutate in cases:
            with self.subTest(mutation=repr(mutate)):
                run,data=fixture();mutate(data)
                self.assertIsNone(qualify_late_release_evidence(reader(data),run))

    def test_queue_and_pinned_recheck_use_same_evidence_not_an_unconditional_retry(self):
        run,data=fixture()
        q=SupabasePreviewFollowupQueue(url="https://x.supabase.co",secret_key="sb_secret_x",include_late_reassessment=True)
        with patch.object(q,"_get",side_effect=reader(data)):
            item=q.next_pending(required_run_id=RID)
            self.assertEqual(item.candidate_commit,SHA)
            self.assertEqual(item.late_reassessment.proof_ids,(E1,E2))
            q.require_current_late_reassessment(item)
            data["factory_definition_of_done_evidence"][0]["metadata"]["candidate_commit"]=SOURCE
            with self.assertRaisesRegex(RuntimeError,"evidence or report changed"):
                q.require_current_late_reassessment(item)

    def test_existing_preview_reassessment_has_no_git_write_path(self):
        run,data=fixture()
        evidence=qualify_late_release_evidence(reader(data),run)
        item=SimpleNamespace(run_id=RID,project_id=PID,repository=REPO,request_id=REQ,
          candidate_commit=SHA,pr_number=11,branch=BRANCH,execution_generation=1,change_set_id=CID,
          journey_binding=data["factory_journeys"][0]["binding"],late_reassessment=evidence)
        pr=SimpleNamespace(number=11,state="open",merged=False,draft=False,head_sha=SHA,
                          head_ref=BRANCH,head_repository=REPO,base_ref="main")
        github=MagicMock()
        github.get_ci_state.return_value=CIState.SUCCESS
        github.get_pull_request.return_value=pr
        github.get_branch_sha.return_value=SHA
        require_existing_late_preview(item,github,pr)
        github.create_branch_at_sha.assert_not_called()
        github.fast_forward_preview_ref_cas.assert_not_called()
        github.get_branch_sha.return_value=SOURCE
        with self.assertRaisesRegex(RuntimeError,"existing Preview ref"):
            require_existing_late_preview(item,github,pr)
        github.fast_forward_preview_ref_cas.assert_not_called()

    def test_scheduler_read_only_wake_is_driven_by_exact_proof(self):
        run,data=fixture()
        class Probe(SupabaseScheduleProbe):
            def __init__(self): pass
            def _status_partitioned_rows(self,*args): return [],()
            def _execution_signals(self):
                return {key:False for key in ("product_work","routed_execution_work","codex_manual_work",
                   "integration_work","ci_work","release_work","specialist_security_work",
                   "specialist_qa_work","specialist_operations_work")}
            def _portfolio_dispatch_candidates(self): return []
            def _get(self,path): return reader(data)(path)
            def _record_telemetry(self,**kwargs): raise AssertionError("read-only probe wrote telemetry")
        out=Probe().probe(record_telemetry=False)
        self.assertTrue(out["preview_work"])
        self.assertTrue(out["queue_diagnostics"]["late_release_reassessment_work"])
        self.assertFalse(out["product_work"])
        self.assertFalse(out["release_work"])
        data["factory_definition_of_done_evidence"].pop()
        self.assertFalse(Probe().probe(record_telemetry=False)["preview_work"])


if __name__=="__main__":
    unittest.main()

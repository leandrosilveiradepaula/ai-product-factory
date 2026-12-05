"""B4 trusted source boundary tests: no Supabase/LLM/GitHub network."""
import copy
import unittest

from ai_product_factory.independent_b4_greenfield_e2e import (
    B4GreenfieldE2EBlocked, verify_b4_greenfield_e2e,
    verify_b4_critical_journeys,
)
from ai_product_factory.product_readiness_certification import VerifiedCriterionEvidence

FACTORY="leandrosilveiradepaula/ai-product-factory"
TARGET="example/product"
SHA="a"*40
BROWSER_SHA="b"*40
CANDIDATE="c"*40
PID="11111111-1111-1111-1111-111111111111"
CSID="22222222-2222-2222-2222-222222222222"
RUN="33333333-3333-3333-3333-333333333333"
TASK="44444444-4444-4444-4444-444444444444"
SNAP="55555555-5555-5555-5555-555555555555"
REQUEST="66666666-6666-6666-6666-666666666666"
URL="https://example-product-git-factory.vercel.app"

class Fixture:
    def __init__(self):
        self.tables={
            "factory_projects":[{
                "id":PID,"project_key":"generic-product","project_kind":"greenfield",
                "repository":TARGET,"is_active":True,
                "manifest":{"source":"factory-console","preview":{
                    "required":True,"provider":"vercel","mode":"github"},
                    "human_decisions":[{"gate_id":SNAP,"resolved_at":"2026-11-16T01:00:00Z",
                                        "resolved_by":"authorized-operator"}]},
            }],
            "factory_change_sets":[{
                "id":CSID,"project_id":PID,"root_task_id":TASK,
                "release_run_id":RUN,"status":"ci_pending",
                "candidate_commit":CANDIDATE,"integration_branch":"factory/change-set-22222222",
                "metadata":{"integration_release_request":{
                    "candidate_commit":CANDIDATE,"branch":"factory/change-set-22222222",
                    "pr_number":42,"issue_number":9},
                    "integration_epoch_receipt":{"candidate_commit":CANDIDATE,
                         "project_id":PID,"generation":7,"wave":3}},
            }],
            "factory_runs":[{
                "id":RUN,"task_id":TASK,"status":"release_policy_blocked",
                "branch_name":"factory/change-set-22222222","candidate_commit":CANDIDATE,
                "metadata":{"source":"change-set","change_set_id":CSID,
                            "execution_generation":7},
            }],
            "factory_evaluations":[
                {"id":str(i),"eval_type":kind,"status":status,
                 "baseline_ref":CANDIDATE,"result":body}
                for i,(kind,status,body) in enumerate([
                    ("github_ci","success",{"head_sha":CANDIDATE,"pr":42,"ci_state":"success"}),
                    ("quality_gate","success",{"passed":True}),
                    ("specialist_security","passed",{}),
                    ("specialist_qa","passed",{}),
                    ("specialist_operations","passed",{}),
                ],start=1)
            ]+[
                {"id":"failedeval","eval_type":"browser_e2e","status":"failure",
                 "baseline_ref":URL,"result":{"checks":["page_load"],
                     "detail":"preview_application_origin_mismatch","preview_url":URL}},
                {"id":"successeval","eval_type":"browser_e2e","status":"success",
                 "baseline_ref":URL,"result":{"checks":["page_load","http_status",
                     "body_visible","expected_text","console_clean"],
                     "detail":None,"preview_url":URL}},
            ],
            "factory_project_state_snapshots":[{
                "id":SNAP,"project_id":PID,"observed_stage":"verification","run_id":None,
                "evidence":{"candidate_commit":CANDIDATE,"target_repository":TARGET,
                    "preview":{"url":URL,"status":"browser_verified","provider":"vercel",
                        "verifier_factory_commit":BROWSER_SHA,
                        "browser_verifier_run_id":98765432,"browser_request_id":REQUEST}},
                "source_status":{"github_target":"verified","vercel_preview":"resolved",
                                  "browser_visual_validation":"success"},
                "constraints":{"product_ready_inferred":False,
                               "production_merge_authorized":False},
            }],
            "factory_audit_events":[
                {"id":3,"event_type":"preview.browser_evidence_recorded","payload":{
                    "status":"success","preview_url":URL}},
                {"id":2,"event_type":"preview.oidc_origin_mismatch.browser_verified_resume",
                 "payload":{"candidate_commit":CANDIDATE,"release_authorized":False,
                            "original_browser_failure_preserved":True}},
            ],
        }
        self.gh={
            "/repos/"+FACTORY+"/actions/runs/98765432":{
                "id":98765432,"name":"Console evidence "+REQUEST,
                "path":".github/workflows/console-browser-evidence.yml",
                "event":"workflow_dispatch","head_sha":BROWSER_SHA,
                "status":"completed","conclusion":"success",
                "repository":{"full_name":FACTORY},
            },
            "/repos/"+FACTORY+"/actions/runs/98765432/jobs?per_page=100":{
                "total_count":1,"jobs":[{"name":"browser-evidence",
                    "head_sha":BROWSER_SHA,"status":"completed","conclusion":"success",
                    "steps":[{"name":"Verify exact protected Preview","conclusion":"success"}]}],
            },
            "/repos/"+FACTORY+"/compare/"+BROWSER_SHA+"..."+SHA+"?per_page=1":{
                "status":"ahead","behind_by":0,"ahead_by":3,"total_commits":3,
                "base_commit":{"sha":BROWSER_SHA},"merge_base_commit":{"sha":BROWSER_SHA},
            },
        }

    def cp(self,path):
        return copy.deepcopy(self.tables[path.split("?",1)[0]])

    def github(self,path):
        return copy.deepcopy(self.gh[path])

    def verify(self):
        return verify_b4_greenfield_e2e(
            repository=FACTORY,assessed_commit=SHA,
            github_get=self.github,control_plane_get=self.cp,
            cross_repo_get=self.github,
        )


class IndependentB4E2E(unittest.TestCase):
    def test_positive_is_only_critical_e2e_never_full_journey_or_release(self):
        fixture=Fixture()
        proof=fixture.verify()
        self.assertEqual(proof.candidate_commit,CANDIDATE)
        self.assertEqual(proof.original_pr,42)
        self.assertEqual(proof.visual_witness_id,SNAP)
        criterion=proof.criterion()
        self.assertIs(type(criterion),VerifiedCriterionEvidence)
        self.assertEqual((criterion.domain,criterion.criterion),
                         ("test_strategy","critical_e2e"))
        self.assertEqual(criterion.verification_state,"executed")
        receipt=proof.receipt()
        self.assertFalse(receipt["critical_journeys_certified"])
        self.assertFalse(receipt["production_merge_observed"])
        self.assertFalse(receipt["greenfield_product_ready_inferred"])
        self.assertFalse(receipt["production_release_authorized"])
        self.assertEqual((receipt["writes"],receipt["paid_calls"]),(0,0))
        self.assertTrue(all(SHA in x for x in criterion.evidence))
        self.assertNotIn("email",str(receipt).lower())

    def test_real_ancestry_is_not_invalidated_by_commit_count(self):
        endpoint="/repos/"+FACTORY+"/compare/"+BROWSER_SHA+"..."+SHA+"?per_page=1"
        for count in (304, 10000):
            f=Fixture()
            f.gh[endpoint].update(ahead_by=count,total_commits=count)
            self.assertEqual(f.verify().source_factory_sha,BROWSER_SHA)
        # Never turn the age fix into relaxed ancestry or count validation.
        for change in (
            {"merge_base_commit":{"sha":"f"*40}},
            {"base_commit":{"sha":"f"*40}},
            {"behind_by":1},
            {"behind_by":False},
            {"status":"diverged"},
            {"ahead_by":True},
            {"total_commits":2},
            {"merge_base_commit":None},
        ):
            f=Fixture()
            f.gh[endpoint].update(**change)
            with self.subTest(change=change), self.assertRaisesRegex(
                    B4GreenfieldE2EBlocked,"b4_browser_verifier_commit_not_ancestor"):
                f.verify()

    def test_retired_early_failure_cannot_hide_browser_ancestry_diagnostic(self):
        from ai_product_factory.independent_b4_greenfield_e2e import _b4_best_reason
        self.assertEqual(_b4_best_reason([
            "b4_multiwave_release_receipt_inconsistent",
            "b4_browser_verifier_commit_not_ancestor"]),
            "b4_browser_verifier_commit_not_ancestor")

    def test_missing_and_ambiguous_greenfields_fail_closed(self):
        f=Fixture()
        f.tables["factory_projects"]=[]
        with self.assertRaises(B4GreenfieldE2EBlocked):f.verify()
        f=Fixture()
        f.tables["factory_projects"]*=2
        with self.assertRaises(B4GreenfieldE2EBlocked):f.verify()

    def test_spoofed_human_decision_and_external_demo_are_denied(self):
        for mutation in [
            lambda f:f.tables["factory_projects"][0]["manifest"].update(source="test-demo"),
            lambda f:f.tables["factory_projects"][0]["manifest"].pop("human_decisions"),
            lambda f:f.tables["factory_projects"][0]["manifest"]["preview"].update(required=False),
        ]:
            with self.subTest(mutation=mutation):
                f=Fixture();mutation(f)
                with self.assertRaises(B4GreenfieldE2EBlocked):f.verify()

    def test_stale_and_unbound_provenance_denied(self):
        for mutation in [
            lambda f:f.tables["factory_change_sets"][0].update(candidate_commit=BROWSER_SHA),
            lambda f:f.tables["factory_change_sets"][0].update(status="failed"),
            lambda f:f.tables["factory_runs"][0].update(status="failed"),
            lambda f:f.tables["factory_runs"][0].update(branch_name="other"),
            lambda f:f.tables["factory_change_sets"][0]["metadata"]["integration_epoch_receipt"].update(wave=1),
            lambda f:f.tables["factory_change_sets"][0]["metadata"]["integration_release_request"].update(pr_number=0),
            lambda f:f.tables["factory_evaluations"][0]["result"].update(head_sha=BROWSER_SHA),
            lambda f:f.tables["factory_evaluations"][1].update(status="failure"),
            lambda f:f.tables["factory_evaluations"].pop(3),
        ]:
            with self.subTest(mutation=mutation):
                f=Fixture();mutation(f)
                with self.assertRaises(B4GreenfieldE2EBlocked):f.verify()

    def test_page_only_and_fake_browser_pass_do_not_certify(self):
        for mutation in [
            lambda f:f.tables["factory_evaluations"][-1]["result"].update(checks=["page_load"]),
            lambda f:f.tables["factory_evaluations"][-1].update(status="failure"),
            lambda f:f.tables["factory_evaluations"][-1]["result"].update(
                preview_url="https://other.vercel.app"),
            lambda f:f.tables["factory_project_state_snapshots"][0]["source_status"].update(
                browser_visual_validation="failure"),
            lambda f:f.tables["factory_project_state_snapshots"][0]["constraints"].update(
                product_ready_inferred=True),
            lambda f:f.tables["factory_audit_events"][1]["payload"].update(
                release_authorized=True),
            lambda f:f.tables["factory_audit_events"].clear(),
            lambda f:f.gh["/repos/"+FACTORY+"/actions/runs/98765432"].update(
                conclusion="failure"),
            lambda f:f.gh["/repos/"+FACTORY+"/actions/runs/98765432/jobs?per_page=100"][
                "jobs"][0]["steps"][0].update(conclusion="skipped"),
            lambda f:f.gh["/repos/"+FACTORY+"/compare/"+BROWSER_SHA+"..."+SHA+"?per_page=1"].update(
                behind_by=1),
        ]:
            with self.subTest(mutation=mutation):
                f=Fixture();mutation(f)
                with self.assertRaises(B4GreenfieldE2EBlocked):f.verify()

    def test_no_backend_creation_or_paid_model_path(self):
        import inspect
        from ai_product_factory import independent_b4_greenfield_e2e as module
        src=inspect.getsource(module)
        for forbidden in (
            "apply_migration(", "create_project(", "merge_pull_request(",
            "execute_model(", "service_role_key", "FACTORY_PRIMARY_MODEL_ENABLED",
            "update public.factory_evaluations",
        ):
            self.assertNotIn(forbidden,src)
        self.assertIn("production_merge_observed",src)


MERGE="d"*40

def released_fixture():
    fixture=Fixture()
    fixture.tables["factory_runs"][0].update(status="merged",candidate_commit=MERGE)
    change_set=fixture.tables["factory_change_sets"][0]
    change_set["status"]="completed"
    change_set["metadata"]["release"]={"run_id":RUN,"merge_sha":MERGE,"observed":True}
    fixture.tables["factory_release_reports"]=[{
        "id":"77777777-7777-7777-7777-777777777777",
        "project_id":PID,"run_id":RUN,"status":"released",
        "candidate_commit":CANDIDATE,
        "report":{"merge_sha":MERGE,"released_by":"observed_manual_merge"},
    }]
    fixture.tables["factory_audit_events"].append({
        "id":4,"event_type":"release.human_merge_observed","payload":{"merge_sha":MERGE},
    })
    fixture.tables["factory_projects"][0]["manifest"].update(
        reported_stage="operations",
        last_release={"run_id":RUN,"merge_sha":MERGE,"source":"observed_human_merge"},
    )
    fixture.tables["factory_project_state_snapshots"].append({
        "id":"88888888-8888-8888-8888-888888888888",
        "project_id":PID,"run_id":RUN,"observed_stage":"operations",
        "evidence":[{"type":"human_release","merge_sha":MERGE}],
        "source_status":{"release":"merged"},
    })
    return fixture

def verified_crm():
    return VerifiedCriterionEvidence(
        domain="observability_operations",criterion="traceability",
        repository=FACTORY,assessed_commit=SHA,verification_state="observed",
        source="independent_real_crm_v2",
        evidence=("https://github.com/"+FACTORY+"/actions/runs/1#sha="+SHA,),
    )

class B4FullJourneyReleaseGate(unittest.TestCase):
    def test_released_candidate_preserves_original_e2e_and_enables_new_criterion(self):
        fixture=released_fixture()
        proof=fixture.verify()
        self.assertEqual(proof.candidate_commit,CANDIDATE)
        result=verify_b4_critical_journeys(
            e2e=proof,crm_traceability=verified_crm(),
            control_plane_get=fixture.cp,
        )
        self.assertIs(type(result),VerifiedCriterionEvidence)
        self.assertEqual((result.domain,result.criterion),
                         ("functional_completeness","critical_journeys"))
        self.assertTrue(result.retained_receipt["human_release_observed"])
        self.assertEqual(result.retained_receipt["human_merge_sha"],MERGE)
        self.assertFalse(result.retained_receipt["automatic_merge"])

    def test_pre_release_gate_stays_closed_even_after_critical_e2e_pass(self):
        fixture=Fixture()
        proof=fixture.verify()
        with self.assertRaises(B4GreenfieldE2EBlocked):
            verify_b4_critical_journeys(
                e2e=proof,crm_traceability=verified_crm(),
                control_plane_get=fixture.cp,
            )

    def test_fake_release_and_missing_ops_evidence_never_passes(self):
        mutations=[
            lambda f:f.tables["factory_release_reports"][0].update(status="ready_for_human_release"),
            lambda f:f.tables["factory_release_reports"][0]["report"].update(released_by="automatic_merge"),
            lambda f:f.tables["factory_release_reports"][0]["report"].update(merge_sha=CANDIDATE),
            lambda f:f.tables["factory_audit_events"].pop(),
            lambda f:f.tables["factory_project_state_snapshots"].pop(),
            lambda f:f.tables["factory_projects"][0]["manifest"]["last_release"].update(
                source="automated_observation"),
            lambda f:f.tables["factory_change_sets"][0]["metadata"]["release"].update(observed=False),
        ]
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                fixture=released_fixture()
                mutation(fixture)
                try:
                    proof=fixture.verify()
                except B4GreenfieldE2EBlocked:
                    continue
                with self.assertRaises(B4GreenfieldE2EBlocked):
                    verify_b4_critical_journeys(
                        e2e=proof,crm_traceability=verified_crm(),
                        control_plane_get=fixture.cp,
                    )


    def subsequent_fixture(self):
        f=released_fixture()
        next_run="99999999-9999-4999-8999-999999999999"
        next_task="88888888-8888-4888-8888-888888888889"
        next_candidate="e"*40
        next_merge="f"*40
        f.tables["factory_project_state_snapshots"][-1]["created_at"]="2026-11-17T18:08:13+00:00"
        f.tables["factory_runs"].append(dict(id=next_run,status="merged",candidate_commit=next_merge,task_id=next_task))
        f.tables["factory_change_sets"].append(dict(id="12345678-1234-4234-8234-123456789abc",
            project_id=PID,release_run_id=next_run,status="completed",root_task_id=next_task,
            candidate_commit=next_candidate,metadata={"release":{"run_id":next_run,"merge_sha":next_merge,"observed":True}}))
        f.tables["factory_release_reports"].append(dict(id="12345678-1234-4234-8234-123456789abd",
            project_id=PID,run_id=next_run,status="released",candidate_commit=next_candidate,
            report=dict(merge_sha=next_merge,released_by="observed_manual_merge")))
        for row in f.tables["factory_audit_events"]: row["run_id"]=RUN
        f.tables["factory_audit_events"].append(dict(id=6,event_type="release.human_merge_observed",
            run_id=next_run,payload={"merge_sha":next_merge}))
        f.tables["factory_project_state_snapshots"].append(dict(
            id="12345678-1234-4234-8234-123456789abe",project_id=PID,run_id=next_run,
            observed_stage="operations",evidence=[{"type":"human_release","merge_sha":next_merge}],
            source_status={"release":"merged"},created_at="2026-11-30T16:58:16+00:00"))
        f.tables["factory_projects"][0]["manifest"]["last_release"]=dict(
            run_id=next_run,merge_sha=next_merge,source="observed_human_merge")
        def scoped(path):
            table, query=path.split("?",1)
            rows=copy.deepcopy(f.tables[table])
            from urllib.parse import parse_qs
            for k, vals in parse_qs(query).items():
                if k in ("id","run_id","release_run_id","project_id","observed_stage") and vals[0].startswith("eq."):
                    rows=[row for row in rows if row.get(k)==vals[0][3:]]
            return rows
        return f,next_run,next_merge,scoped

    def test_subsequent_human_release_preserves_historical_critical_journey(self):
        proof=released_fixture().verify()
        f,rid,sha,scoped=self.subsequent_fixture()
        result=verify_b4_critical_journeys(e2e=proof,crm_traceability=verified_crm(),control_plane_get=scoped)
        self.assertEqual(result.retained_receipt["human_merge_sha"],MERGE)
        self.assertEqual(result.retained_receipt["current_release_merge_sha"],sha)
        self.assertEqual(result.retained_receipt["current_release_run_id"],rid)
        self.assertTrue(result.retained_receipt["historical_journey_preserved"])

    def test_invalid_subsequent_release_cannot_inherit_historical_pass(self):
        proof=released_fixture().verify()
        for mutate in (
            lambda f:f.tables["factory_runs"][-1].update(status="awaiting_release"),
            lambda f:f.tables["factory_change_sets"][-1].update(project_id="other"),
            lambda f:f.tables["factory_change_sets"][-1]["metadata"]["release"].update(observed=False),
            lambda f:f.tables["factory_release_reports"][-1]["report"].update(released_by="automatic_merge"),
            lambda f:f.tables["factory_audit_events"].pop(),
            lambda f:f.tables["factory_project_state_snapshots"].pop(),
            lambda f:f.tables["factory_project_state_snapshots"][-1].update(created_at="2026-11-01T00:00:00Z"),
            lambda f:f.tables["factory_project_state_snapshots"].pop(1),
            lambda f:f.tables["factory_projects"][0]["manifest"]["last_release"].update(merge_sha="0"*40),
        ):
            f,_,_,scoped=self.subsequent_fixture(); mutate(f)
            with self.subTest(mutate=mutate), self.assertRaises(B4GreenfieldE2EBlocked):
                verify_b4_critical_journeys(e2e=proof,crm_traceability=verified_crm(),control_plane_get=scoped)

    def test_crm_source_must_be_exact_trusted_criterion(self):
        fixture=released_fixture()
        proof=fixture.verify()
        for fake in (
            None,True,{"verified":True},
            VerifiedCriterionEvidence(
                domain="observability_operations",criterion="traceability",
                repository=FACTORY,assessed_commit=CANDIDATE,
                verification_state="observed",source="wrong_sha",
                evidence=("https://example.test",)
            ),
        ):
            with self.subTest(fake=fake):
                with self.assertRaises(B4GreenfieldE2EBlocked):
                    verify_b4_critical_journeys(
                        e2e=proof,crm_traceability=fake,
                        control_plane_get=fixture.cp,
                    )



def released_multiwave_fixture():
    """A real original browser witness survives ONLY offline test/doc changes."""
    fixture=released_fixture()
    previous="e"*40
    fixture.tables["factory_project_state_snapshots"][0]["evidence"]["candidate_commit"]=previous
    fixture.tables["factory_evaluations"][-1]["created_at"]="2026-11-17T16:31:01Z"
    fixture.tables["factory_evaluations"].append({
        "id":"historical-browser-pass",
        "eval_type":"browser_e2e","status":"success",
        "baseline_ref":URL,"created_at":"2026-11-17T15:52:56Z",
        "result":{"checks":["page_load","http_status","body_visible",
                            "expected_text","console_clean"],
                  "detail":None,"preview_url":URL},
    })
    fixture.tables["factory_audit_events"][0]["created_at"]="2026-11-17T16:31:02Z"
    fixture.tables["factory_audit_events"][1].update(
        event_type="preview.failed_candidate.reconciled",
        created_at="2026-11-17T15:50:00Z",
        payload={"candidate_commit":previous,"release_authorized":False,
                 "historical_failures_preserved":True,
                 "browser_snapshot_id":SNAP,"change_set_id":CSID,"pr_number":42},
    )
    fixture.tables["factory_audit_events"].append({
        "id":5,"event_type":"change_set.blocked_release_candidate.reconciled",
        "created_at":"2026-11-17T16:24:53Z",
        "payload":{"candidate_commit":CANDIDATE,"previous_commit":previous,
                   "change_set_id":CSID,"pr_number":42,
                   "release_authorized":False,"old_evidence_preserved":True,
                   "new_browser_evidence_required":True},
    })
    fixture.gh["/repos/"+TARGET+"/compare/"+previous+"..."+CANDIDATE]={
        "status":"ahead","behind_by":0,"ahead_by":2,"total_commits":2,
        "files":[{"filename":".github/workflows/validate.yml","status":"modified"},
                 {"filename":"docs/OPERATIONS.md","status":"modified"},
                 {"filename":"scripts/verify_migration_recovery.sh","status":"added"}],
    }
    return fixture


class B4StrictPostReleaseMultiwaveWitness(unittest.TestCase):
    def test_real_browser_recovery_plus_later_offline_validation_sha_is_not_fake(self):
        fixture=released_multiwave_fixture()
        proof=fixture.verify()
        self.assertEqual(proof.candidate_commit,CANDIDATE)
        self.assertEqual(proof.witness_candidate_commit,"e"*40)
        self.assertTrue(proof.non_runtime_witness_inherited)
        receipt=proof.receipt()
        self.assertFalse(receipt["exact_candidate_snapshot"])
        self.assertTrue(receipt["non_runtime_ancestry_independently_verified"])
        self.assertFalse(receipt["greenfield_product_ready_inferred"])
        result=verify_b4_critical_journeys(
            e2e=proof,crm_traceability=verified_crm(),
            control_plane_get=fixture.cp,
        )
        self.assertTrue(result.retained_receipt["human_release_observed"])
        self.assertTrue(result.retained_receipt["operations_observed"])

    def test_runtime_change_stale_browser_and_forged_receipts_fail_closed(self):
        previous="e"*40
        endpoint="/repos/"+TARGET+"/compare/"+previous+"..."+CANDIDATE
        mutations=[
          lambda f:f.gh[endpoint].update(files=[
              {"filename":"app/server.js","status":"modified"}]),
          lambda f:f.gh[endpoint].update(behind_by=1),
          lambda f:f.gh[endpoint].update(total_commits=100),
          lambda f:f.gh[endpoint].update(files=[]),
          lambda f:f.gh[endpoint].update(files=[
              {"filename":"supabase/migrations/20261117010100.sql","status":"modified"}]),
          lambda f:f.gh[endpoint].update(files=[
              {"filename":"scripts/verify_but_runtime.ts","status":"modified"}]),
          lambda f:f.tables["factory_audit_events"][1]["payload"].update(
              browser_snapshot_id="00000000-0000-0000-0000-000000000000"),
          lambda f:f.tables["factory_audit_events"][1]["payload"].update(
              historical_failures_preserved=False),
          lambda f:f.tables["factory_audit_events"][-1]["payload"].update(
              old_evidence_preserved=False),
          lambda f:f.tables["factory_audit_events"][-1]["payload"].update(
              new_browser_evidence_required=False),
          lambda f:f.tables["factory_audit_events"][-1]["payload"].update(
              previous_commit="f"*40),
          lambda f:f.tables["factory_evaluations"][-2].update(
              created_at="2026-11-17T15:50:01Z"),
          lambda f:f.tables["factory_audit_events"][0].update(
              created_at="2026-11-17T15:50:01Z"),
          lambda f:f.tables["factory_evaluations"].append({
              **f.tables["factory_evaluations"][-2],
              "id":"unauthorized-duplicate-later-success"}),
        ]
        for idx,mutate in enumerate(mutations):
            with self.subTest(case=idx):
                fixture=released_multiwave_fixture()
                mutate(fixture)
                with self.assertRaises(B4GreenfieldE2EBlocked):
                    fixture.verify()

    def test_first_candidate_does_not_inherit_without_reconcile(self):
        fixture=released_multiwave_fixture()
        fixture.tables["factory_audit_events"]=[
            a for a in fixture.tables["factory_audit_events"]
            if a.get("event_type")!="change_set.blocked_release_candidate.reconciled"]
        with self.assertRaises(B4GreenfieldE2EBlocked):
            fixture.verify()



if __name__=="__main__":
    unittest.main()

from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from ai_product_factory.experience_visual_review import (
    Capture, ReferenceImage, ReferenceReceipt, ReviewBlocked, RUBRIC,
    evaluate_complete_visual_review, plan_visual_batches,
)
from ai_product_factory.model_executor import ModelResult, ModelRole
from ai_product_factory.product_experience import compile_experience_contract
from ai_product_factory.visual_review_blueprint import compile_visual_blueprint, build_review_specification, KEY
from ai_product_factory.visual_review_queue import VisualJob, VisualClaim, SupabaseVisualReviewQueue, execute_visual_job
from ai_product_factory.visual_review_runtime import TrustedPreviewVisualFixture, run_configured_visual_review
from tests.test_experience_visual_review import fixture, image, uid


def response_for(request, number, fail=False):
    labels=json.loads(request.context)["image_order"]
    captures=[x for x in labels if x["kind"]=="capture"]
    refs=[x["sha256"] for x in labels if x["kind"]=="reference"]
    rows=[{"surface_key":x["surface"],"viewport":x["viewport"],"capture_sha256":x["sha256"],
           "observation":"Visible fixture layout","scores":{k:4 for k in RUBRIC}} for x in captures]
    findings=[]
    if fail:
        rows[0]["scores"]["workflow_clarity"]=2
        findings=[{"surface_key":rows[0]["surface_key"],"dimension":"workflow_clarity",
                   "severity":"major","observation":"Primary action hidden","correction":"Show primary action",
                   "scope_paths":["app/components/Workspace.tsx"]}]
    return ModelResult(ModelRole.PRIMARY,json.dumps({"inspection":"complete","surfaces":rows,
        "reference_sha256":refs,"findings":findings}),provider_ref="resp_fixture_"+str(number).zfill(4),
        model="gpt-5.6-terra",usage={"input_tokens":1200,"output_tokens":300})


def many_images():
    identity,spec,captures,_,_=fixture()
    refs=tuple(ReferenceImage(ReferenceReceipt(uid(20+n),im.sha256,im.media_type,len(im.data)),im)
               for n,im in enumerate(image(80,80,30+k) for k in range(10)))
    spec=replace(spec,references=tuple(r.receipt for r in refs))
    captures=tuple(replace(c,specification_digest=spec.digest) for c in captures)
    return identity,spec,captures,refs


class CompleteBatchTests(unittest.TestCase):
    def test_every_surface_sees_every_reference_and_worst_score_wins(self):
        i,s,c,r=many_images()
        batches,labels=plan_visual_batches(i,s,c,r)
        expected={(surface.key,ref.receipt.sha256) for surface in s.surfaces for ref in r}
        covered={(surface.key,ref.receipt.sha256) for sub,_,refs in batches
                 for surface in sub.surfaces for ref in refs}
        self.assertEqual(expected,covered)
        self.assertGreater(len(batches),1)
        self.assertTrue(all(len(cap)+len(refs)<=8 for _,cap,refs in batches))
        calls=[]
        def execute(req):
            calls.append(req)
            return response_for(req,len(calls),fail=len(calls)==1)
        admission=Mock()
        receipt=evaluate_complete_visual_review(identity=i,spec=s,captures=c,references=r,
            execute=execute,authorize=Mock(),checkpoint=Mock(),admit_batches=admission)
        admission.assert_called_once_with(len(batches))
        self.assertEqual(len(calls),len(batches))
        self.assertEqual(receipt.specification_digest,s.digest)
        self.assertEqual(receipt.review["reference_sha256"],[ref.receipt.sha256 for ref in r])
        self.assertEqual(len(receipt.batch_receipts),len(batches))
        self.assertFalse(receipt.passed)
        self.assertEqual(receipt.review["surfaces"][0]["scores"]["workflow_clarity"],2)
        self.assertFalse(receipt.as_record()["release_authorized"])

    def test_budget_refusal_precedes_all_model_calls(self):
        i,s,c,r=many_images()
        execute=Mock()
        with self.assertRaises(PermissionError):
            evaluate_complete_visual_review(identity=i,spec=s,captures=c,references=r,
                execute=execute,authorize=Mock(),checkpoint=Mock(),
                admit_batches=Mock(side_effect=PermissionError("insufficient budget")))
        execute.assert_not_called()


class WorkerTests(unittest.TestCase):
    def setUp(self):
        i,s,c,r,_=fixture()
        self.i,self.spec=i,s
        self.job=VisualJob(uid(40),i,uid(41),"https://fixture.vercel.app")
        self.claim=VisualClaim(self.job,uid(42),0)
        self.queue=Mock()
        self.queue.claim.return_value=self.claim
        self.queue.block.return_value={"status":"uncertain","release_authorized":False}
        self.queue.complete.return_value={"status":"passed","release_authorized":False}
        self.fixture=Mock()
        self.fixture.specification.return_value=s
        self.fixture.capture.return_value=c
        self.fixture.references.return_value=r
        self.events=[]
        self.queue.start.side_effect=lambda *args:self.events.append("start")

    def execute(self,request):
        self.events.append("model")
        return response_for(request,self.events.count("model"))

    def run_job(self,execute=None,admit_batches=None):
        return execute_visual_job(job=self.job,worker_id="fixture-worker",queue=self.queue,
            fixture=self.fixture,execute=execute or self.execute,admit_batches=admit_batches or Mock())

    def test_one_consumed_job_then_persisted_pass(self):
        result=self.run_job()
        self.assertEqual(result["status"],"passed")
        self.assertEqual(self.events,["start","model"])
        self.queue.complete.assert_called_once()
        self.assertTrue(self.queue.complete.call_args.args[1].passed)

    def test_missing_capture_never_consumes_paid_attempt(self):
        self.fixture.capture.return_value=self.fixture.capture.return_value[:-1]
        self.run_job()
        self.queue.start.assert_not_called()
        self.queue.block.assert_called_once()
        self.assertEqual(self.events,[])

    def test_permission_revoked_before_claim(self):
        self.fixture.authorize.side_effect=PermissionError("revoked")
        with self.assertRaises(PermissionError):self.run_job()
        self.queue.claim.assert_not_called()

    def test_failed_model_does_not_retry(self):
        execute=Mock(side_effect=RuntimeError("synthetic provider failure"))
        result=self.run_job(execute=execute)
        self.assertEqual(result["status"],"uncertain")
        execute.assert_called_once()
        self.queue.start.assert_called_once()
        self.queue.complete.assert_not_called()

    def test_lost_completion_response_never_reinvokes_provider_or_blocks_success(self):
        self.queue.complete.side_effect=RuntimeError("lost response")
        with self.assertRaises(RuntimeError):self.run_job()
        self.assertEqual(self.events,["start","model"])
        self.queue.block.assert_not_called()

    def test_multibatch_job_consumed_once(self):
        i,s,c,r=many_images()
        self.fixture.specification.return_value=s
        self.fixture.capture.return_value=c
        self.fixture.references.return_value=r
        admission=Mock()
        self.run_job(admit_batches=admission)
        self.queue.start.assert_called_once()
        self.assertGreater(self.events.count("model"),1)
        admission.assert_called_once_with(self.events.count("model"))


class BlueprintTests(unittest.TestCase):
    def test_blueprint_frozen_to_request_and_covers_ui_tasks(self):
        identity,spec,_,_,_=fixture()
        text="Improve the actual requested design"
        digest=hashlib.sha256(text.encode()).hexdigest()
        output={"tasks":[{"task_key":"ui","scope_keys":["app/components"],"required_capabilities":["ui"],
                           "acceptance_criteria":["Preserve behavior"]}],
                "experience_surfaces":[{**asdict(s),"task_keys":["ui"]} for s in spec.surfaces]}
        contract=compile_experience_contract(output)
        identity=replace(identity,contract_digest=contract["digest"])
        snapshot={"text":text,"digest":digest,"visual_reference_inventory_v1":{
            "version":1,"project_id":identity.project_id,"request_id":identity.request_id,
            "request_digest":digest,"reference_count":0,"references":[]}}
        context={"journey_binding_v2":{"request_id":identity.request_id},"journey_request":snapshot}
        blueprint=compile_visual_blueprint(output,context,contract)
        self.assertEqual(blueprint["status"],"planned")
        team={"product_experience":contract,KEY:blueprint,"task_assignments":[
            {"task_key":"ui","scope_keys":["app/components"],"source_required_capabilities":["ui"]}]}
        journey={"project_id":identity.project_id,"request_id":identity.request_id,
            "request_source":"factory-console","request_digest":digest,"request_snapshot":snapshot}
        built=build_review_specification(identity=identity,team_plan=team,journey=journey)
        self.assertEqual(built.surfaces,spec.surfaces)
        self.assertEqual(built.design_brief,text)
        self.assertEqual(built.authorized_write_scopes,("app/components",))
        output["experience_surfaces"][0]["task_keys"]=["unbound"]
        self.assertEqual(compile_visual_blueprint(output,context,contract)["status"],"coverage_missing")
        team[KEY]["surfaces"][0]["route"]="/changed"
        with self.assertRaises(ReviewBlocked):
            build_review_specification(identity=identity,team_plan=team,journey=journey)


class RuntimeAdmissionTests(unittest.TestCase):
    def test_no_fixture_config_no_provider_or_claim(self):
        identity,_,_,_,_=fixture()
        job=VisualJob(uid(40),identity,uid(41),"https://fixture.vercel.app")
        with patch.dict("os.environ",{},clear=True):
            queue=Mock()
            out=run_configured_visual_review(job,queue,verify_candidate=Mock())
            self.assertEqual(out["status"],"visual_fixture_waiting_configuration")
            queue.claim.assert_not_called()

    def test_private_grant_permissions_and_digest_required(self):
        i,s,_,_,_=fixture()
        job=VisualJob(uid(40),i,uid(41),"https://fixture.vercel.app")
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)
            fx=TrustedPreviewVisualFixture(directory=path,job=job,verify_candidate=Mock(),source=Mock())
            fx._spec=s
            with self.assertRaises(ReviewBlocked):fx.authorize(i,s.digest)
            grant={"version":1,"job_id":job.job_id,"identity":asdict(i),"specification_digest":s.digest,
                   "preview_url":job.preview_url,"expires_at":int(time.time())+600,"fixture_data_only":True,
                   "provider_egress":"openai_responses","fixture_marker":"QA fixture",
                   "surfaces":[{"key":surface.key,"state_marker":"Fixture state","auth_marker":"Fixture operator",
                     "session_sha256":"a"*64} for surface in s.surfaces]}
            file=path/(job.job_id+".json")
            file.write_text(json.dumps(grant))
            file.chmod(0o644)
            with self.assertRaises(ReviewBlocked):fx.authorize(i,s.digest)
            file.chmod(0o600)
            fx.authorize(i,s.digest)
            fx.verify_candidate.assert_called_once()
            with self.assertRaises(ReviewBlocked):fx.authorize(i,"f"*64)


if __name__=="__main__":unittest.main()

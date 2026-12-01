"""Cryptographic, source, GitHub and Control Plane negative boundaries."""
from __future__ import annotations

import base64
import copy
import importlib.util
import json
import os
import subprocess
import tempfile
import time
import unittest
from urllib.parse import parse_qs
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from ai_product_factory.independent_vps_schedule_proof import (
    REPOSITORY, WORKFLOW, PREFLIGHT, PUBLIC_KEY, TIMER, SIGNER,
    BOUND_FILES, REQUIRED_STEPS, VpsScheduleProofBlocked,
    verify_signature, select_vps_schedule_proof,
)
from ai_product_factory.visual_ci_source_bridge import REFRESH, VPS_REFRESH, REFRESH_WORKFLOW_ID
from ai_product_factory.schedule_probe import SupabaseScheduleProbe
from ai_product_factory.independent_recovery_evidence import verify_recovery_alerting, SOURCE_FILES as RECOVERY_FILES
from ai_product_factory.independent_operations_evidence import verify_operations_runbook, SOURCE_FILES as OPERATIONS_FILES
from ai_product_factory.readiness_refresh_admission import refresh_decision
from ai_product_factory.visual_ci_source_bridge import bind_exact_ci_source
from ai_product_factory.product_readiness_certification import _externally_verified_claim

ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("vps_signed_launcher",ROOT/"scripts/dispatch_factory_vps_wake.py")
launcher=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(launcher)
SHA="a"*40
BLOB="b"*40
REPO="/repos/"+REPOSITORY
SOURCE=100
ATTESTATION=101
NOW=1796076000
SOURCE_FILES=frozenset({"src/runner.py"})
JOBS=frozenset({"schedule-probe","alerts"})


def iso(seconds):
    return datetime.fromtimestamp(seconds,timezone.utc).isoformat()


def run(rid,path,name,title,created):
    return {"id":rid,"path":path,"name":name,"display_title":title,
            "event":"workflow_dispatch","head_branch":"main","head_sha":SHA,
            "run_attempt":1,"status":"completed","conclusion":"success",
            "repository":{"full_name":REPOSITORY},"created_at":iso(created),
            "updated_at":iso(created+60)}


def jobs(rid,names):
    rows=[{"name":name,"run_id":rid,"head_sha":SHA,"status":"completed",
           "conclusion":"success","steps":[{"name":step,"conclusion":"success"}
                      for step in REQUIRED_STEPS[name]]} for name in sorted(names)]
    return {"total_count":len(rows),"jobs":rows}


class VpsProofTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.key=Path(cls.tmp.name)/"key.pem"
        subprocess.run(["/usr/bin/openssl","genpkey","-algorithm","ED25519",
                        "-out",str(cls.key)],check=True,capture_output=True)
        pub=subprocess.check_output(["/usr/bin/openssl","pkey","-in",str(cls.key),
                                     "-pubout","-outform","DER"])
        cls.public=base64.b64encode(pub).decode("ascii")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def envelope(self,**updates):
        return launcher._sign({"version":1,"repository":REPOSITORY,"workflow":WORKFLOW,
            "timer":TIMER,"invocation_id":"c"*32,"trigger_usec":NOW*1000000,
            "issued_at":NOW+2,"run_id":SOURCE,"source_sha":SHA,"signer_blob":BLOB,
            **updates},self.key)

    def fixture(self):
        source=run(SOURCE,WORKFLOW,"Factory autonomous runner","Factory autonomous runner",NOW+1)
        attestation=run(ATTESTATION,PREFLIGHT,VPS_REFRESH,VPS_REFRESH,NOW+3)
        attestation["workflow_id"]=REFRESH_WORKFLOW_ID
        data={
            REPO+"/git/ref/heads/main":{"object":{"sha":SHA}},
            REPO+"/git/trees/"+SHA+"?recursive=1":{"truncated":False,"tree":[
                {"path":f,"type":"blob","mode":"100644","sha":BLOB}
                for f in sorted(SOURCE_FILES|BOUND_FILES|RECOVERY_FILES|OPERATIONS_FILES)]},
            REPO+"/actions/workflows/control-plane-oidc-preflight.yml/runs?event=workflow_dispatch&status=success&branch=main&head_sha="+SHA+"&per_page=30":{
                "workflow_runs":[attestation]},
            REPO+"/actions/runs/"+str(SOURCE):source,
            REPO+"/actions/runs/"+str(ATTESTATION):attestation,
            REPO+"/actions/runs/"+str(SOURCE)+"/jobs?per_page=100":jobs(SOURCE,JOBS),
            REPO+"/actions/runs/"+str(ATTESTATION)+"/jobs?per_page=100":jobs(ATTESTATION,{"preflight"}),
            REPO+"/actions/runs/"+str(ATTESTATION)+"/artifacts?per_page=100":{
                "total_count":1,"artifacts":[{"name":"factory-vps-wake-proof-"+str(ATTESTATION),
                     "id":1001,"expired":False,"size_in_bytes":500}]},
        }
        # Production wire shape observed on 30 Nov: a positive JSON integer
        # for factory_audit_events.id, not a UUID. This is a synthetic test
        # row and ephemeral signing key, never a production certificate.
        cp=[{"id":21420,"actor_type":"system",
             "actor_ref":"schedule-probe","event_type":"schedule_probe.observed",
             "created_at":iso(NOW+10),"payload":{"github_run_id":SOURCE,"github_sha":SHA,
                  "github_run_attempt":1,"github_event_name":"workflow_dispatch","work_detected":False}}]
        return data,cp,self.envelope()

    def prove(self,data,cp,envelope,public=None):
        return select_vps_schedule_proof(repository=REPOSITORY,assessed_commit=SHA,
            github_get=lambda path:data[path],source_files=SOURCE_FILES,required_jobs=JOBS,
            control_plane_get=lambda path:cp,environment={PUBLIC_KEY:self.public if public is None else public},
            artifact_reader=lambda aid:envelope)

    def test_real_ed25519_signature_and_three_source_correlation(self):
        data,cp,envelope=self.fixture()
        result=self.prove(data,cp,envelope)
        self.assertEqual(result.source_kind,"vps_systemd")
        self.assertEqual(result.run_id,SOURCE)
        self.assertEqual(result.attestation["audit_event_id"],cp[0]["id"])
        self.assertEqual(result.attestation["signed_envelope"],envelope)

    def test_bigint_wire_contract_and_fail_closed_rejection_details(self):
        for bad_id in (None,"21420","00000000-0000-4000-8000-000000000001",True,False,
                       21420.0,0,-1,2**63,[],{}):
            data,cp,envelope=self.fixture()
            cp[0]["id"]=bad_id
            with self.subTest(bad_id=bad_id), self.assertRaises(VpsScheduleProofBlocked) as failure:
                self.prove(data,cp,envelope)
            self.assertEqual(failure.exception.rejections,("vps_control_plane_audit_id_invalid",))
        for valid_id in (1,21420,2**63-1):
            data,cp,envelope=self.fixture()
            cp[0]["id"]=valid_id
            self.assertEqual(self.prove(data,cp,envelope).attestation["audit_event_id"],valid_id)
        data,cp,envelope=self.fixture()
        cp[0]["payload"]["github_run_attempt"]=True
        with self.assertRaises(VpsScheduleProofBlocked) as failure:
            self.prove(data,cp,envelope)
        self.assertEqual(failure.exception.rejections,("vps_control_plane_receipt_unbound",))

    def test_integrated_refresh_collection_and_persistence_reverification(self):
        # Exercise actual bridge, admission and both independent verifiers.
        # Only transport is stubbed; the ephemeral signature is real Ed25519.
        data,cp,envelope=self.fixture()
        validation=102
        observer=103
        validate={"id":validation,"name":"validate","path":".github/workflows/validate.yml",
            "event":"push","head_sha":SHA,"head_branch":"main","run_attempt":1,
            "status":"completed","conclusion":"success","repository":{"full_name":REPOSITORY}}
        current=run(observer,WORKFLOW,"Factory autonomous runner","Factory autonomous runner",NOW+90)
        current.update(event="workflow_run",status="in_progress",conclusion=None)
        data.update({
            REPO+"/actions/runs/"+str(validation):validate,
            REPO+"/actions/runs/"+str(validation)+"/jobs?per_page=100":{
                "total_count":2,"jobs":[{"run_id":validation,"head_sha":SHA,
                    "name":name,"status":"completed","conclusion":"success"}
                    for name in ("test","factory-acceptance")]},
            REPO+"/actions/runs/"+str(observer):current,
            REPO+"/actions/workflows/autonomous-runner.yml/runs?event=schedule&status=success&branch=main&per_page=50":{
                "workflow_runs":[]},
        })
        actual={"workflow_run":data[REPO+"/actions/runs/"+str(ATTESTATION)]}
        def github_get(path): return data[path]
        def cp_get(path):
            resource,query=path.split("?",1)
            filters=parse_qs(query)
            if resource=="factory_product_readiness_certifications":
                self.assertEqual(filters["assessed_commit"],["eq."+SHA])
                return []
            self.assertEqual(resource,"factory_audit_events")
            self.assertEqual(filters["payload->>github_run_id"],["eq."+str(SOURCE)])
            self.assertEqual(filters["event_type"],["eq.schedule_probe.observed"])
            self.assertEqual(filters["limit"],["2"])
            # Roundtrip exact JSON wire types, including the real bigint shape.
            return json.loads(json.dumps(cp))
        env={PUBLIC_KEY:self.public,"GITHUB_TOKEN":"fixture-only","GITHUB_ACTIONS":"true",
             "GITHUB_REPOSITORY":REPOSITORY,"GITHUB_EVENT_NAME":"workflow_run",
             "GITHUB_REF":"refs/heads/main","GITHUB_WORKFLOW_REF":REPOSITORY+"/"+WORKFLOW+"@refs/heads/main",
             "GITHUB_RUN_ID":str(observer)}
        with patch.dict(os.environ,env,clear=True), patch(
                "ai_product_factory.independent_complete_console_evidence.read_verified_artifact_json",
                side_effect=lambda **kw:copy.deepcopy(envelope)) as read_artifact:
            decision=refresh_decision(repository=REPOSITORY,assessed_commit=SHA,event=actual,
                validation_run_id=validation,github_get=github_get,control_plane_get=cp_get)
            self.assertTrue(decision["run"])
            self.assertEqual(decision["reason"],"vps_schedule_available")
            self.assertEqual(decision["source_run_id"],SOURCE)
            bound=bind_exact_ci_source(repository=REPOSITORY,assessed_commit=SHA,actual_event=actual,
                validation_run_id=validation,github_get=github_get)
            for stage in ("collect","persist"):
                for domain,key,verifier,verification in (
                    ("observability_operations","recovery_alerting",verify_recovery_alerting,"executed"),
                    ("documentation","operations",verify_operations_runbook,"reviewed")):
                    with self.subTest(stage=stage,criterion=key):
                        proof=verifier(repository=REPOSITORY,assessed_commit=SHA,github_get=github_get,
                            event_payload=bound,control_plane_get=cp_get)
                        claim=_externally_verified_claim(proof=proof,domain=domain,key=key,
                            snapshot={"repository":REPOSITORY,"assessed_commit":SHA},verification=verification)
                        self.assertEqual(claim["status"],"passed")
                        self.assertEqual(claim["attestation"]["retained_receipt"]["attestation"]["audit_event_id"],21420)
            self.assertEqual(read_artifact.call_count,5)
            cp[0]["id"]="21420"
            denied=refresh_decision(repository=REPOSITORY,assessed_commit=SHA,event=actual,
                validation_run_id=validation,github_get=github_get,control_plane_get=cp_get)
            self.assertFalse(denied["run"])
            self.assertEqual(denied["vps_rejections"],["vps_control_plane_audit_id_invalid"])
            self.assertEqual((denied["writes"],denied["paid_calls"]),(0,0))

    def test_list_and_exact_run_name_aliases_do_not_change_workflow_identity(self):
        data,cp,envelope=self.fixture()
        path=REPO+"/actions/runs/"+str(ATTESTATION)
        data[path]["name"]=REFRESH
        self.assertEqual(self.prove(data,cp,envelope).run_id,SOURCE)
        data[path]["workflow_id"]=123
        with self.assertRaises(VpsScheduleProofBlocked):
            self.prove(data,cp,envelope)

    def test_no_unsigned_manual_replay_or_cross_sha_proof(self):
        for mutation in ("unsigned","forged","wrong_key","wrong_run","wrong_sha","wrong_blob",
                         "stale_trigger","wrong_timer","manual_title","rerun","failed_alerts",
                         "skipped_recovery","no_cp","duplicate_cp","wrong_cp_sha",
                         "wrong_cp_run","wrong_cp_attempt","wrong_cp_time","missing_artifact"):
            data,cp,envelope=self.fixture()
            public=self.public
            if mutation=="unsigned":envelope={}
            if mutation=="forged":envelope["payload"]["run_id"]=SOURCE+5
            if mutation=="wrong_key":public=base64.b64encode(b"\x00"*44).decode()
            if mutation=="wrong_run":envelope=self.envelope(run_id=SOURCE+5)
            if mutation=="wrong_sha":envelope=self.envelope(source_sha="d"*40)
            if mutation=="wrong_blob":envelope=self.envelope(signer_blob="d"*40)
            if mutation=="stale_trigger":envelope=self.envelope(trigger_usec=(NOW-121)*1000000)
            if mutation=="wrong_timer":envelope=self.envelope(timer="manual.service")
            if mutation=="manual_title":data[REPO+"/actions/runs/"+str(ATTESTATION)]["display_title"]="Manual"
            if mutation=="rerun":data[REPO+"/actions/runs/"+str(SOURCE)]["run_attempt"]=2
            if mutation=="failed_alerts":
                data[REPO+"/actions/runs/"+str(SOURCE)+"/jobs?per_page=100"]["jobs"][0]["conclusion"]="failure"
            if mutation=="skipped_recovery":
                for job in data[REPO+"/actions/runs/"+str(SOURCE)+"/jobs?per_page=100"]["jobs"]:
                    if job["name"]=="schedule-probe":job["steps"][0]["conclusion"]="skipped"
            if mutation=="no_cp":cp=[]
            if mutation=="duplicate_cp":cp.append(copy.deepcopy(cp[0]))
            if mutation=="wrong_cp_sha":cp[0]["payload"]["github_sha"]="d"*40
            if mutation=="wrong_cp_run":cp[0]["payload"]["github_run_id"]=SOURCE+1
            if mutation=="wrong_cp_attempt":cp[0]["payload"]["github_run_attempt"]=2
            if mutation=="wrong_cp_time":cp[0]["created_at"]=iso(NOW-100)
            if mutation=="missing_artifact":
                data[REPO+"/actions/runs/"+str(ATTESTATION)+"/artifacts?per_page=100"]["artifacts"]=[]
            with self.subTest(mutation=mutation), self.assertRaises(VpsScheduleProofBlocked):
                self.prove(data,cp,envelope,public)

    def test_missing_key_fails_closed(self):
        data,cp,envelope=self.fixture()
        with self.assertRaisesRegex(VpsScheduleProofBlocked,"public_key_not_configured"):
            self.prove(data,cp,envelope,"")

    def test_manual_dispatch_preserves_wake_without_signature(self):
        with patch.object(launcher,"dispatch",return_value="accepted") as dispatch, \
             patch.object(launcher,"_sign") as sign:
            out=launcher.attested_dispatch("fixture",env={})
            self.assertEqual(out["result"],"accepted")
            self.assertFalse(out["attested"])
            dispatch.assert_called_once()
            sign.assert_not_called()

    def test_attested_dispatch_uses_api_returned_id_and_actual_source(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/launcher.CREDENTIAL).write_bytes(self.key.read_bytes())
            env={"TRIGGER_UNIT":TIMER,"TRIGGER_TIMER_REALTIME_USEC":str(NOW*1000000),
                 "INVOCATION_ID":"c"*32,"CREDENTIALS_DIRECTORY":d,"STATE_DIRECTORY":d}
            seen=[]
            def dispatch_id(token,workflow,inputs,*,opener):
                seen.append((workflow,inputs))
                return SOURCE if workflow==launcher.WORKFLOW else ATTESTATION
            with patch.object(launcher.time,"time",return_value=NOW+2), \
                 patch.object(launcher,"manager_timer_activation",return_value={
                     "trigger_usec":NOW*1000000,"invocation_id":"c"*32,
                     "clock_source":"systemd_manager"}), \
                 patch.object(launcher,"_dispatch_id",side_effect=dispatch_id), \
                 patch.object(launcher,"_api",return_value=run(SOURCE,WORKFLOW,"Factory autonomous runner","Factory autonomous runner",NOW+1)):
                out=launcher.attested_dispatch("fixture",env=env)
            self.assertTrue(out["attested"])
            self.assertEqual(out["run_id"],SOURCE)
            self.assertEqual(out["receipt_run_id"],ATTESTATION)
            self.assertEqual(seen[0],(launcher.WORKFLOW,{"vps_wake":"true"}))
            p=verify_signature(json.loads(seen[1][1]["vps_wake_receipt"]),self.public)
            self.assertEqual((p["run_id"],p["source_sha"]),(SOURCE,SHA))
            self.assertEqual(json.loads((root/launcher.RECEIPT_STATE).read_text())["receipt_run_id"],ATTESTATION)

    def test_vps_telemetry_is_distinct_and_bound(self):
        with patch.dict(os.environ,{"FACTORY_VPS_WAKE":"true","GITHUB_EVENT_NAME":"workflow_dispatch",
                "GITHUB_RUN_ID":str(SOURCE),"GITHUB_SHA":SHA,"GITHUB_RUN_ATTEMPT":"1"},clear=True):
            self.assertEqual(SupabaseScheduleProbe._vps_telemetry_identity(),{
                "github_run_id":SOURCE,"github_sha":SHA,"github_run_attempt":1,
                "github_event_name":"workflow_dispatch"})
        with patch.dict(os.environ,{"FACTORY_VPS_WAKE":"true","GITHUB_EVENT_NAME":"schedule"},clear=True):
            with self.assertRaises(ValueError):
                SupabaseScheduleProbe._vps_telemetry_identity()

if __name__=="__main__":
    unittest.main()

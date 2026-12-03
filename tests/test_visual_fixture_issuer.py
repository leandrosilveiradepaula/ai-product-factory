from dataclasses import asdict, replace
import copy
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock

from ai_product_factory.experience_visual_review import ReviewBlocked
from ai_product_factory.visual_fixture_issuer import (
    ApprovedFixturePolicy, BrokeredPreviewVisualFixture, FixtureLeaseClient,
    lease_request, validate_issued_lease,
)
from ai_product_factory.visual_review_queue import VisualJob
from tests.test_experience_visual_review import fixture,uid


class FixtureLeaseTests(unittest.TestCase):
    def setUp(self):
        self.i,self.s,self.c,self.r,_=fixture()
        self.job=VisualJob(uid(40),self.i,uid(41),"https://testapp-abcdefgh-team.vercel.app")
        self.now=int(time.time())
        self.raw={"version":1,"project_id":self.i.project_id,"request_id":self.i.request_id,
            "approval_id":uid(42),"expires_at":self.now+3600,
            "issuer_origin":"https://qa-broker.example.com","issuer_credential":"synthetic-fixture-credential-not-real",
            "qa_backend_id":"isolated-fixture-db","preview_host_prefix":"testapp",
            "preview_host_suffix":"-team.vercel.app","fixture_marker":"Synthetic QA",
            "fixture_data_only":True,"provider_egress":"openai_responses",
            "reference_sha256":[x.sha256 for x in self.s.references],
            "surfaces":[{"route":x.route,"state":x.state,"authenticated":x.authenticated,
                         "state_marker":"Approved synthetic state",
                         "auth_marker":"QA operator" if x.authenticated else None} for x in self.s.surfaces]}
        self.policy=ApprovedFixturePolicy.parse(self.raw,self.job,self.s)
        self.request=lease_request(self.policy,self.job,self.s,"a"*48)

    def issued(self,request):
        return {"request":request,"lease_id":uid(43),"expires_at":self.now+600,
                "environment":"isolated_qa","fixture_data_only":True,"surfaces":[
            {"key":surface.key,"state_marker":"Approved synthetic state",
             "auth_marker":"QA operator" if surface.authenticated else None,
             "storage_state":{"cookies":[{"name":"qa-session","value":"synthetic-short-lived-session",
                  "domain":"testapp-abcdefgh-team.vercel.app","path":"/","secure":True,
                  "httpOnly":True,"sameSite":"Strict","expires":self.now+500}],"origins":[]}
                 if surface.authenticated else None} for surface in self.s.surfaces]}

    def test_scope_and_reference_approval(self):
        for key,value in (("project_id",uid(99)),("request_id",uid(99)),("reference_sha256",[]),
                          ("preview_host_suffix","-other.vercel.app"),("surfaces",[]),
                          ("fixture_data_only",False),("issuer_origin",self.job.preview_url)):
            with self.subTest(key=key),self.assertRaises(ReviewBlocked):
                ApprovedFixturePolicy.parse({**self.raw,key:value},self.job,self.s)

    def test_exact_binding_and_short_lived_cookie(self):
        response=self.issued(self.request)
        grant,sessions=validate_issued_lease(response,self.request,self.policy,self.s)
        self.assertEqual(grant["specification_digest"],self.s.digest)
        self.assertNotIn("issuer_credential",grant)
        self.assertEqual(set(sessions),{x.key for x in self.s.surfaces if x.authenticated})
        for key,value in (("environment","production"),("expires_at",self.now+5000),("request",{})):
            with self.subTest(key=key),self.assertRaises(ReviewBlocked):
                validate_issued_lease({**response,key:value},self.request,self.policy,self.s)
        bad=copy.deepcopy(response)
        row=next(x for x in bad["surfaces"] if x["storage_state"])
        row["storage_state"]["cookies"][0]["domain"]=".vercel.app"
        with self.assertRaises(ReviewBlocked):validate_issued_lease(bad,self.request,self.policy,self.s)

    def wrapper(self,client,delegate=None):
        self.delegate=delegate or Mock()
        self.delegate.specification.return_value=self.s
        self.delegate.directory=Path("/unused")
        return BrokeredPreviewVisualFixture(directory=Path("/unused"),job=self.job,verify_candidate=Mock(),
            delegate=self.delegate,read_policy=lambda *_:copy.deepcopy(self.raw),client_factory=lambda _:client)

    def test_automatic_lease_capture_cleanup_before_reference_access(self):
        client=Mock()
        events=[]
        def call(action,request):
            events.append(action)
            return self.issued(request) if action=="issue" else {"request":request,"status":"revoked","active_sessions":0}
        client.call.side_effect=call
        wrapper=self.wrapper(client)
        wrapper.specification(self.job)
        client.call.assert_not_called()
        captured_dir=[]
        def capture(*args):
            events.append("capture")
            captured_dir.append(self.delegate.directory)
            self.assertTrue((self.delegate.directory/(self.job.job_id+".json")).is_file())
            self.assertEqual((self.delegate.directory/(self.job.job_id+".json")).stat().st_mode & 0o777,0o600)
            return self.c
        self.delegate.capture.side_effect=capture
        self.delegate.source.read.side_effect=lambda *a,**k:events.append("references") or self.r
        with self.assertRaises(ReviewBlocked):wrapper.references(self.job,self.s,Mock())
        self.assertEqual(wrapper.capture(self.job,self.s,Mock()),self.c)
        self.assertFalse(captured_dir[0].exists())
        self.assertEqual(wrapper.references(self.job,self.s,Mock()),self.r)
        self.assertEqual(events,["issue","capture","revoke","references"])
        self.raw["expires_at"]=self.now-1
        with self.assertRaises(ReviewBlocked):wrapper.authorize(self.i,self.s.digest)

    def test_revoke_on_uncertain_issue_and_capture_failure(self):
        for failure in ("issue","capture","revoke"):
            client=Mock()
            calls=[]
            def call(action,request):
                calls.append(action)
                if failure==action:raise ReviewBlocked("synthetic failure")
                return self.issued(request) if action=="issue" else {"request":request,"status":"revoked","active_sessions":0}
            client.call.side_effect=call
            wrapper=self.wrapper(client);wrapper.specification(self.job)
            self.delegate.capture.side_effect=ReviewBlocked("capture failed") if failure=="capture" else None
            self.delegate.capture.return_value=self.c
            with self.assertRaises(ReviewBlocked):wrapper.capture(self.job,self.s,Mock())
            self.assertEqual(calls,["issue","revoke"])
            if failure=="revoke":
                with self.assertRaises(ReviewBlocked):wrapper.references(self.job,self.s,Mock())

    def test_issuer_does_not_receive_private_content(self):
        self.assertNotIn("design_brief",self.request)
        self.assertNotIn("references",self.request)
        self.assertNotIn("issuer_credential",self.request)
        self.assertEqual(self.request["qa_backend_id"],"isolated-fixture-db")


if __name__=="__main__":unittest.main()

from copy import deepcopy
import hashlib
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from tests.test_experience_visual_review import fixture, uid
from ai_product_factory.experience_visual_review import ReviewBlocked
from ai_product_factory.visual_reference_store import SupabaseVisualReferenceStore, parse_reference_inventory


class Response:
    def __init__(self, url, data):
        self.url = url
        self.data = data

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def geturl(self):
        return self.url

    def read(self, limit):
        return self.data[:limit]


class PrivateReferenceTests(unittest.TestCase):
    def setUp(self):
        self.i, self.spec, _, self.refs, _ = fixture()
        self.r = self.spec.references[0]
        self.actor = uid(7)
        self.digest = hashlib.sha256(b"authorized request").hexdigest()
        self.journey = dict(project_id=self.i.project_id, request_id=self.i.request_id,
            request_source="factory-console", auth_actor_ref="console:"+self.actor,
            request_digest=self.digest, execution_generation=self.i.execution_generation,
            candidate_commit=self.i.candidate_commit, state="executing", request_snapshot={
                "text":"authorized request","digest":self.digest,
                "visual_reference_inventory_v1":{
                    "version":1,"project_id":self.i.project_id,"request_id":self.i.request_id,
                    "request_digest":self.digest,"reference_count":1,"references":[{
                        "attachment_id":self.r.attachment_id,"sha256":self.r.sha256,
                        "media_type":self.r.media_type,"size_bytes":self.r.size_bytes
                    }]
                }})
        self.row = dict(id=self.r.attachment_id, project_id=self.i.project_id,
            draft_id=self.i.request_id, operator_user_id=self.actor,
            storage_bucket="factory-project-files",
            storage_path=f"{self.actor}/continuations/{self.i.project_id}/{self.i.request_id}/{self.r.attachment_id}-reference.png",
            finalized_at="2026-12-03",sha256=self.r.sha256,mime_type=self.r.media_type,
            size_bytes=self.r.size_bytes)
        self.calls = []
        self.authorize = Mock()
        self.checkpoint = Mock()
        self.opener = Mock()
        self.opener.open.side_effect = self.respond
        self.store = SupabaseVisualReferenceStore(config=SimpleNamespace(
            url="https://fixture.supabase.co",headers={"apikey":"fixture"}),opener=self.opener)

    def respond(self, request, timeout):
        url = request.full_url
        self.calls.append(url)
        if "/rest/v1/factory_journeys?" in url:
            data = json.dumps([self.journey]).encode()
        elif "/rest/v1/factory_project_attachments?" in url:
            data = json.dumps([self.row]).encode()
        elif url.endswith("/visual-reference/read"):
            assert request.method=="POST"
            assert json.loads(request.data)=={"job_id":uid(40),"claim_token":uid(42),"attachment_id":self.r.attachment_id}
            data=self.refs[0].image.data
        elif "/storage/v1/object/" in url:
            data = self.refs[0].image.data
        else:
            raise AssertionError("unexpected endpoint")
        return Response(url,data)

    def read(self):
        return self.store.read(self.i,self.spec,authorize=self.authorize,checkpoint=self.checkpoint)

    def test_frozen_request_and_private_object(self):
        out = self.read()
        self.assertEqual(out,self.refs)
        self.authorize.assert_called_once_with(self.i,self.spec.digest)
        self.assertEqual(len(self.calls),3)
        self.assertIn("draft_id=eq."+self.i.request_id,self.calls[1])
        self.assertIn("operator_user_id=eq."+self.actor,self.calls[1])
        self.assertTrue(self.calls[2].endswith("/factory-project-files/"+self.row["storage_path"]))
        self.assertNotIn("/public/",self.calls[2])

    def test_denied_policy_precedes_all_reads(self):
        self.authorize.side_effect=PermissionError("denied")
        with self.assertRaises(PermissionError):
            self.read()
        self.opener.open.assert_not_called()

    def test_missing_inventory_is_not_empty_reference_list(self):
        self.journey["request_snapshot"].pop("visual_reference_inventory_v1")
        with self.assertRaises(ReviewBlocked):
            parse_reference_inventory(self.journey,self.i)

    def test_wrong_candidate_or_actor_or_path_blocks_binary_read(self):
        journey,row=deepcopy(self.journey),deepcopy(self.row)
        for target,key,value in (
            ("journey","candidate_commit","f"*40),
            ("journey","request_id",uid(99)),
            ("row","operator_user_id",uid(99)),
            ("row","storage_path","outside/reference.png"),
            ("row","storage_bucket","wrong-bucket"),
        ):
            self.journey,self.row=deepcopy(journey),deepcopy(row)
            self.calls.clear()
            (self.journey if target=="journey" else self.row)[key]=value
            with self.subTest(key=key),self.assertRaises(ReviewBlocked):
                self.read()
            self.assertFalse(any("/storage/v1/" in url for url in self.calls))

    def test_broker_uses_claim_bound_binary_route(self):
        from ai_product_factory.visual_review_queue import VisualJob,VisualClaim
        self.store=SupabaseVisualReferenceStore(config=SimpleNamespace(
            url="https://fixture.supabase.co/functions/v1/factory-runtime-control-plane",
            headers={"Authorization":"Bearer fixture-oidc"}),opener=self.opener)
        claim=VisualClaim(VisualJob(uid(40),self.i,uid(41),"https://fixture.vercel.app"),uid(42),0)
        self.assertEqual(self.store.read(self.i,self.spec,authorize=self.authorize,checkpoint=self.checkpoint,claim=claim),self.refs)
        self.assertTrue(self.calls[-1].endswith("/visual-reference/read"))
        self.assertFalse(any("/storage/v1/" in url for url in self.calls))
        self.calls.clear()
        with self.assertRaises(ReviewBlocked):
            self.store.read(self.i,self.spec,authorize=self.authorize,checkpoint=self.checkpoint)
        self.assertFalse(any(url.endswith("/visual-reference/read") for url in self.calls))

    def test_redirect_is_rejected(self):
        self.opener.open.side_effect=lambda request,timeout:Response(
            "https://outside.invalid/",b"[]")
        with self.assertRaises(ReviewBlocked):
            self.read()
        self.assertEqual(self.opener.open.call_count,1)


if __name__=="__main__":
    unittest.main()

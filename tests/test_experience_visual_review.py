import base64
from dataclasses import replace
from decimal import Decimal
import hashlib
import json
import struct
import unittest
from unittest.mock import Mock, patch
from uuid import UUID
import zlib

from ai_product_factory.experience_visual_review import (
    Capture, ReviewBlocked, ReviewIdentity, ReviewSpecification, ReferenceReceipt,
    SurfaceSpec, RUBRIC, build_visual_repair_proposal, evaluate_visual_review, read_reference_images,
)
from ai_product_factory.metered_provider import MeteredPrimaryProvider
from ai_product_factory.model_executor import ModelRequest, ModelResult, ModelRole
from ai_product_factory.openai_provider import OpenAIResponsesProvider
from ai_product_factory.product_experience import VIEWPORTS
from ai_product_factory.visual_image_input import VisualImageInput


def uid(n): return str(UUID(int=n))


def png(w,h,color=0):
    """Real, valid PNG fixture generated offline, not evidence of a live UI."""
    def chunk(tag,data):
        return struct.pack(">I",len(data))+tag+data+struct.pack(">I",zlib.crc32(tag+data)&0xffffffff)
    return (b"\x89PNG\r\n\x1a\n"
            +chunk(b"IHDR",struct.pack(">IIBBBBB",w,h,8,0,0,0,0))
            +chunk(b"IDAT",zlib.compress((b"\x00"+bytes([color])*w)*h))
            +chunk(b"IEND",b""))


def image(w,h,color=0):
    data=png(w,h,color)
    return VisualImageInput("image/png",hashlib.sha256(data).hexdigest(),data)


def fixture():
    i=ReviewIdentity(uid(1),uid(2),uid(3),uid(4),"a"*40,"b"*64,"deployment-preview",1)
    ref=image(100,100,42)
    r=ReferenceReceipt(uid(5),ref.sha256,ref.media_type,len(ref.data))
    spec=ReviewSpecification(i.project_id,i.request_id,i.contract_digest,
        "Shared tokens, easy onboarding, primary action, empty state",
        (SurfaceSpec("home","/","empty","Workspace",True),
         SurfaceSpec("projects","/projects","populated","Projects",True)),
        (r,),("app/components",),True)
    refs=read_reference_images(spec,rows=[{
        "id":r.attachment_id,"project_id":i.project_id,"draft_id":i.request_id,
        "storage_bucket":"factory-project-files","storage_path":"fixture/reference.png",
        "finalized_at":"2026-12-03T00:00:00Z","sha256":r.sha256,
        "mime_type":r.media_type,"size_bytes":r.size_bytes,
    }],read_object=lambda b,p: ref.data)
    captures=tuple(Capture(i,spec.digest,s.key,v,s.route,s.state,True,image(*v,n+1))
                   for n,(s,v) in enumerate((s,v) for s in spec.surfaces for v in VIEWPORTS))
    response={"inspection":"complete","surfaces":[{
        "surface_key":c.surface_key,"viewport":list(c.viewport),"capture_sha256":c.image.sha256,
        "observation":"Clear action and compact navigation","scores":{k:4 for k in RUBRIC},
    } for c in captures],"reference_sha256":[ref.sha256],"findings":[]}
    return i,spec,captures,refs,response


class ReviewTests(unittest.TestCase):
    def review(self, *, mutate=lambda r:None, capture_mutation=lambda c:c, authorize=None):
        i,s,c,r,answer=fixture()
        mutate(answer)
        executor=Mock(return_value=ModelResult(ModelRole.PRIMARY,json.dumps(answer),
            provider_ref="resp_visual_fixture",model="gpt-5.6-terra",
            usage={"input_tokens":1200,"output_tokens":600}))
        guard=authorize or Mock()
        checkpoint=Mock()
        result=evaluate_visual_review(identity=i,spec=s,captures=capture_mutation(c),
            references=r,execute=executor,authorize=guard,checkpoint=checkpoint)
        return i,s,result,executor,guard,checkpoint

    def test_real_bytes_all_surfaces_and_reference_are_supplied(self):
        i,s,r,execute,guard,checkpoint=self.review()
        self.assertTrue(r.passed)
        self.assertEqual(execute.call_count,1)
        guard.assert_called_once_with(i,s.digest)
        self.assertEqual(checkpoint.call_count,2)
        req=execute.call_args.args[0]
        self.assertEqual(len(req.visual_images),5)
        self.assertNotIn("data:image",repr(req))
        self.assertNotIn("visual_images",repr(req))
        self.assertFalse(r.as_record()["release_authorized"])
        self.assertNotIn("data:image",json.dumps(r.as_record()))

    def test_rejected_design_has_bounded_repair_and_no_release(self):
        def mutate(a):
            a["surfaces"][0]["scores"]["information_hierarchy"]=2
            a["findings"]=[dict(surface_key="home",dimension="information_hierarchy",
                severity="major",observation="Primary action not visually distinct",
                correction="Move the primary action into the page header",
                scope_paths=["app/components/Workspace.tsx"])]
        i,s,r,*_=self.review(mutate=mutate)
        self.assertFalse(r.passed)
        p=build_visual_repair_proposal(r,s,current_identity=i,attempt=0)
        self.assertEqual(p["write_scopes"],["app/components/Workspace.tsx"])
        self.assertTrue(p["requires_new_candidate_and_review"])
        self.assertFalse(p["release_authorized"])
        for changed,attempt in ((replace(i,candidate_commit="c"*40),0),(i,3)):
            with self.assertRaises(ReviewBlocked):
                build_visual_repair_proposal(r,s,current_identity=changed,attempt=attempt)

    def test_no_model_call_for_missing_coverage_wrong_sha_or_revoked_access(self):
        i,s,c,r,_=fixture()
        for captures in (c[:-1],(replace(c[0],identity=replace(i,candidate_commit="c"*40)),*c[1:]),
                         (replace(c[0],authenticated_fixture=False),*c[1:]),
                         (replace(c[0],observed_state="wrong"),*c[1:])):
            execute=Mock()
            with self.assertRaises(ReviewBlocked):
                evaluate_visual_review(identity=i,spec=s,captures=captures,references=r,
                    execute=execute,authorize=Mock(),checkpoint=Mock())
            execute.assert_not_called()
        execute=Mock()
        with self.assertRaises(PermissionError):
            evaluate_visual_review(identity=i,spec=s,captures=c,references=r,
                execute=execute,authorize=Mock(side_effect=PermissionError("egress denied")),checkpoint=Mock())
        execute.assert_not_called()

    def test_missing_reference_or_cross_request_does_not_read_storage(self):
        _,s,_,_,_=fixture()
        r=s.references[0]
        row=dict(id=r.attachment_id,project_id=s.project_id,draft_id=uid(9),
                 storage_bucket="factory-project-files",storage_path="fixture/ref.png",
                 finalized_at="2026-12-03",sha256=r.sha256,mime_type=r.media_type,size_bytes=r.size_bytes)
        read=Mock()
        for rows in ([],[row]):
            with self.assertRaises(ReviewBlocked):
                read_reference_images(s,rows=rows,read_object=read)
            read.assert_not_called()

    def test_model_cannot_invent_coverage_or_expand_repair_scope(self):
        mutations=[
            lambda a:a.update(inspection="insufficient"),
            lambda a:a["reference_sha256"].clear(),
            lambda a:a["surfaces"][0].update(capture_sha256="d"*64),
            lambda a:a["surfaces"][0]["scores"].update(state_communication=True),
            lambda a:a["surfaces"][0]["scores"].update(state_communication=1),
            lambda a:a["findings"].append(dict(surface_key="home",dimension="workflow_clarity",
              severity="blocking",observation="Problem",correction="Change auth",
              scope_paths=["supabase/migrations/new.sql"])),
        ]
        for mutate in mutations:
            with self.subTest(mutate=mutate),self.assertRaises(ReviewBlocked):
                self.review(mutate=mutate)


class OpenAIVisualTransportTests(unittest.TestCase):
    def request(self):
        return ModelRequest("test-review","review","fixture",run_id=uid(1),
             visual_images=(image(100,100),),max_output_tokens=100,
             output_schema={"type":"object","properties":{},"required":[],"additionalProperties":False})

    def provider(self,transport,**kwargs):
        return OpenAIResponsesProvider(access_token_provider=lambda:"offline-fixture",transport=transport,**kwargs)

    def test_real_responses_image_shape_and_no_raw_data_in_result(self):
        def transport(method,url,headers,body):
            payload=json.loads(body)
            self.assertEqual(url,"https://api.openai.com/v1/responses")
            self.assertEqual(payload["model"],"gpt-5.6-terra")
            self.assertFalse(payload["store"])
            contents=payload["input"][0]["content"]
            self.assertEqual(contents[1]["type"],"input_image")
            self.assertEqual(contents[1]["detail"],"high")
            self.assertEqual(base64.b64decode(contents[1]["image_url"].split(",")[1]),
                self.request().visual_images[0].data)
            return 200,{"id":"resp_visual_fixture","status":"completed","output_text":"{}",
                "usage":{"input_tokens":30,"output_tokens":2,"total_tokens":32}}
        result=self.provider(transport,visual_review_enabled=True).execute(self.request())
        self.assertEqual(result.provider_ref,"resp_visual_fixture")
        self.assertEqual(result.usage["input_tokens"],30)
        self.assertNotIn("data:image",repr(result))

    def test_disabled_or_nonofficial_provider_never_sends_images(self):
        for kwargs in ({},{"visual_review_enabled":True,"api_url":"https://outside.invalid/"}):
            transport=Mock()
            with self.assertRaises(PermissionError):
                self.provider(transport,**kwargs).execute(self.request())
            transport.assert_not_called()

    def test_insufficient_persisted_reservation_blocks_before_transport(self):
        transport=Mock()
        store=Mock()
        provider=MeteredPrimaryProvider(self.provider(transport,visual_review_enabled=True),
                                       store=store,reserve_usd=Decimal("0.0001"))
        with self.assertRaisesRegex(PermissionError,"upper cost exceeds"):
            provider.execute(self.request())
        store.record_tool_usage.assert_not_called()
        transport.assert_not_called()


if __name__=="__main__":
    unittest.main()

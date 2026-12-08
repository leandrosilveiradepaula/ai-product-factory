import copy
import json
import unittest

from ai_product_factory import private_compact_edits as compact
from ai_product_factory.model_executor import ModelExecutor, ModelBudget, ModelResult, ModelRole
from ai_product_factory.pinned_line_edits import materialize_change
from ai_product_factory.private_partitioned_builder import PartitionedPrivateProducer
from test_private_partitioned_builder import item, Provider, NoFallback, MIG, TEST


PRIOR = "begin;\nold test\nrollback;\n"


def row(path, prior, status="complete", payload=None, note="specific change"):
    key = "content" if prior is None else "edits"
    return {"path":path,"base":compact.source_token(path,prior),"status":status,
            key:payload,"note":note}


class CompactEditTests(unittest.TestCase):
    def make(self, responses, *, limit=6, check=lambda:None):
        provider=Provider(responses)
        producer=PartitionedPrivateProducer(
            ModelExecutor(primary=provider,budget=ModelBudget(max_primary_calls_per_task=limit)),
            NoFallback(),checkpoint=check,deadline=720,timeout_seconds=180,
            max_tokens=4096,clock=lambda:0,compact_protocol=True)
        return producer,provider

    def test_context_preserves_governance_target_and_authorization(self):
        target="app/code.js"
        source="first\r\nsecond\nlast"
        context={"objective":{"description":"actual work","acceptance_criteria":["one"]},
                 "journey_request":{"text":"full request"},
                 "human_decisions":[{"decision":"approved"}],"constraints":["bounded"],
                 "repository_snapshot":{target:source,"AGENTS.md":"mandatory policy"*800,
                    "app/test.js":"optional"*4000,"app/staged.js":"staged code"*200}}
        before=copy.deepcopy(context)
        out=compact.project_context(context,target,source,("app/staged.js",))
        self.assertEqual(context,before)
        self.assertEqual("".join(line for _,line in out["target_source"]["rows"]),source)
        self.assertEqual(out["target_source"]["base"],compact.source_token(target,source))
        self.assertNotIn(target,out["repository_snapshot"])
        self.assertEqual(out["repository_snapshot"]["AGENTS.md"],context["repository_snapshot"]["AGENTS.md"])
        self.assertEqual(out["human_decisions"],context["human_decisions"])
        self.assertEqual(out["journey_request"],context["journey_request"])
        self.assertEqual(out["objective"],context["objective"])
        self.assertEqual(out["readonly_inventory"][1]["path"],"app/staged.js")
        self.assertIn("READ_ONLY_EXCERPT",out["repository_snapshot"]["app/test.js"])
        self.assertLess(len(json.dumps(out)),len(json.dumps(context)))
        self.assertNotEqual(compact.source_token(target,source),compact.source_token(target,source+"changed"))

    def test_atomic_compact_implementation_and_staged_continuation(self):
        first="begin;\n"
        final="begin;\ncommit;\n"
        p,provider=self.make([
            row(MIG,None,"continue",first,"finish transaction"),
            row(MIG,first,payload=[{"start":1,"end":1,"replacement":"commit;\n"}]),
            row(TEST,PRIOR,payload=[{"start":1,"end":2,"replacement":"new test\n"}])])
        artifact=p.produce(item())
        self.assertEqual(artifact.files,{MIG:final,TEST:"begin;\nnew test\nrollback;\n"})
        self.assertEqual(len(provider.requests),3)
        for req in provider.requests:
            ctx=json.loads(req.context)
            self.assertEqual(ctx["private_partition_protocol"],compact.PROTOCOL)
            self.assertEqual(ctx["repository"]["write_scopes"],list(req.files))
            self.assertNotIn("change",req.output_schema["properties"])
        self.assertEqual(json.loads(provider.requests[-1].context)["repository_snapshot"][MIG],final)
        self.assertEqual(json.loads(provider.requests[1].context)["target_source"]["base"],compact.source_token(MIG,first))

    def test_null_or_empty_change_is_discarded_once_never_noop(self):
        for invalid in (None,[],{"edits":[]},[{"start":"1","end":2,"replacement":"discarded"}]):
            p,provider=self.make([row(MIG,None,payload="select 1;"),
                row(TEST,PRIOR,payload=invalid),
                row(TEST,PRIOR,payload=[{"start":1,"end":2,"replacement":"replacement\n"}])],limit=3)
            result=p.produce(item())
            self.assertIn("replacement",result.files[TEST])
            retry=json.loads(provider.requests[-1].context)
            self.assertTrue(retry["partition"]["previous_response_discarded_reason"])
            self.assertNotIn("discarded",retry["target_source"]["rows"][1][1])
            self.assertEqual(len(provider.requests),3)
        p,provider=self.make([row(MIG,None,payload="select 1;"),
            row(TEST,PRIOR,payload=None),row(TEST,PRIOR,payload=None)],limit=4)
        with self.assertRaisesRegex(ValueError,"private compact edit contract failed"):
            p.produce(item())
        self.assertEqual(len(provider.requests),3)

    def test_invalid_path_base_range_extra_fields_and_secret_never_retry(self):
        good=row(TEST,PRIOR,payload=[{"start":1,"end":2,"replacement":"replacement\n"}])
        for bad in ({**good,"path":"other.js"},{**good,"base":"wrong"},
                    {**good,"other_file":"wrong"},
                    {**good,"edits":[{"start":1,"end":100,"replacement":"bad"}]},
                    {**good,"edits":[{"start":1,"end":2,"replacement":"Bearer "+"a"*20}]},
                    {**good,"status":"unchanged"},
                    {**good,"decision_needed":{"question":"unauthorized"}}):
            p,provider=self.make([row(MIG,None,payload="select 1;"),bad],limit=6)
            with self.assertRaises(PermissionError):
                p.produce(item())
            self.assertEqual(len(provider.requests),2)

    def test_range_materialization_keeps_existing_overlap_and_noop_guards(self):
        for edits in ([{"start":0,"end":2,"replacement":"first"},{"start":1,"end":2,"replacement":"second"}],
                      [{"start":1,"end":2,"replacement":"old test\n"}]):
            normalized=compact.normalize_response(row(TEST,PRIOR,payload=edits),path=TEST,prior=PRIOR)
            with self.assertRaises(ValueError):
                materialize_change(TEST,PRIOR,normalized["change"])

    def test_recoverable_missing_fields_and_lease_revocation_are_bounded(self):
        p,provider=self.make([{"path":MIG,"base":"new","status":"complete","note":"missing"},
            row(MIG,None,payload="select 1;"),row(TEST,PRIOR,payload=[{"start":1,"end":2,"replacement":"test\n"}])],limit=3)
        self.assertTrue(p.produce(item()).files)
        self.assertEqual(len(provider.requests),3)
        n=[0]
        def check():
            n[0]+=1
            if n[0]==3: raise PermissionError("lease revoked")
        p,provider=self.make([row(MIG,None,payload="select 1;")],check=check)
        with self.assertRaisesRegex(PermissionError,"lease revoked"):
            p.produce(item())
        self.assertEqual(len(provider.requests),1)

import json
import unittest
from dataclasses import replace
from unittest.mock import patch

from ai_product_factory.execution_worker import DirectExecutionItem
from ai_product_factory.model_executor import ModelExecutor, ModelBudget, ModelResult, ModelRole
from ai_product_factory.private_partitioned_builder import PartitionedPrivateProducer, select_partitioned_private_producer
from ai_product_factory.pinned_line_edits import PinnedLineSource
from ai_product_factory.verified_source_projection import verified_editable_projection, git_blob, _REPOSITORY
from ai_product_factory.work_unit_context import redact_repository_text, build_context_packet
from ai_product_factory.change_set_worker import ChangeSetBuilderWorker


def row(path,status="complete",content=None,edits=None,remaining="",**extra):
    change = {"content":content} if content is not None else ({"edits":edits} if edits is not None else None)
    return {"path":path,"status":status,"change":change,
            "summary":"specific target change","remaining":remaining,
            "blocked_reason":"","decision_needed":None,**extra}


def line_edit(path, prior, start, end, replacement):
    source=PinnedLineSource(path,prior)
    return {"start":source.boundary(start),"end":source.boundary(end),"replacement":replacement}


def fixture_edit():
    return line_edit(TEST,"begin;\nold test\nrollback;\n",1,2,"new test\n")


class Provider:
    def __init__(self, rows):
        self.rows=list(rows)
        self.requests=[]
    def execute(self, request):
        self.requests.append(request)
        value=self.rows.pop(0)
        if isinstance(value,ModelResult):
            return value
        return ModelResult(ModelRole.PRIMARY,json.dumps(value))


class NoFallback:
    def produce(self,item):
        raise AssertionError("unexpected unbounded fallback")


MIG="supabase/migrations/20261126160500_studio_editorial_lifecycle.sql"
TEST="supabase/tests/tenant_persistence_rls.sql"


def item():
    scopes=[MIG,TEST]
    return DirectExecutionItem("run","task","studio",_REPOSITORY,None,"Lifecycle","Scoped task",
        "factory/work",False,change_set_id="cs",work_unit_id="unit",
        context_packet={"sha256":"a"*64,"repository":{"project_kind":"greenfield",
            "write_scopes":scopes,"verified_new_file_paths":[MIG]},
            "journey_request":{"text":"authorized project"},"repair":{},
            "repository_snapshot":{TEST:"begin;\nold test\nrollback;\n"}},
        write_scopes=tuple(scopes))


class PartitionTests(unittest.TestCase):
    def make(self, rows, *, limit=6, check=lambda:None, clock=lambda:0, deadline=720):
        provider=Provider(rows)
        executor=ModelExecutor(primary=provider,budget=ModelBudget(max_primary_calls_per_task=limit))
        producer=PartitionedPrivateProducer(executor,NoFallback(),checkpoint=check,deadline=deadline,
                                           timeout_seconds=180,max_tokens=4096,clock=clock)
        return producer,provider

    def test_atomic_continuation_and_cross_file_context(self):
        producer,provider=self.make([
            row(MIG,"continue","begin;\n-- migration\n",remaining="finish transaction"),
            row(MIG,edits=[line_edit(MIG,"begin;\n-- migration\n",1,2,"-- migration\ncommit;\n")]),
            row(TEST,edits=[fixture_edit()])])
        artifact=producer.produce(item())
        self.assertEqual(artifact.files[MIG],"begin;\n-- migration\ncommit;\n")
        self.assertIn("new test",artifact.files[TEST])
        self.assertEqual(len(provider.requests),3)
        self.assertEqual(provider.requests[0].output_schema["properties"]["change"]["required"],["content"])
        self.assertEqual(provider.requests[1].output_schema["properties"]["change"]["required"],["edits"])
        self.assertEqual(provider.requests[2].output_schema["properties"]["change"]["required"],["edits"])
        for request,path in zip(provider.requests,(MIG,MIG,TEST)):
            c=json.loads(request.context)
            self.assertEqual(c["repository"]["write_scopes"],[path])
            self.assertEqual(request.run_id,"run")
            self.assertEqual(request.output_schema["properties"]["path"]["enum"],[path])
        self.assertEqual(json.loads(provider.requests[-1].context)["repository_snapshot"][MIG],
                         artifact.files[MIG])

    def test_capped_response_is_discarded_and_fragment_retry_is_bounded(self):
        producer,provider=self.make([
            ModelResult(ModelRole.PRIMARY,"partial secretless JSON",output_limit_reached=True),
            row(MIG,content="begin;\ncommit;\n"),
            row(TEST,edits=[fixture_edit()])])
        artifact=producer.produce(item())
        self.assertNotIn("partial",artifact.files[MIG])
        self.assertIn("1200",provider.requests[1].objective)
        self.assertEqual(provider.requests[0].max_output_tokens,3800)
        self.assertEqual(provider.requests[1].max_output_tokens,2800)
        self.assertEqual(len(provider.requests),3)

    def test_silent_json_cutoff_retries_smaller_without_reusing_partial_text(self):
        producer,provider=self.make([
            row(MIG,content="select 1;"),
            ModelResult(ModelRole.PRIMARY,'{"path":"DO NOT COPY PARTIAL',
                        usage={"output_tokens":4096},output_limit_reached=False,
                        output_truncated=False),
            row(TEST,edits=[fixture_edit()])],limit=3)
        artifact=producer.produce(item())
        self.assertIn("new test",artifact.files[TEST])
        self.assertEqual(len(provider.requests),3)
        retry=provider.requests[-1]
        context=json.loads(retry.context)
        self.assertEqual(context["partition"]["previous_response_discarded_reason"],"incomplete JSON")
        self.assertIn("1200",retry.objective)
        self.assertNotIn("DO NOT COPY PARTIAL",retry.context)
        self.assertEqual(context["repository_snapshot"][MIG],"select 1;")
    def test_malformed_retry_keeps_last_valid_continuation(self):
        producer,provider=self.make([
            row(MIG,"continue","begin;\n",remaining="finish the transaction"),
            ModelResult(ModelRole.PRIMARY,'{"path":'),
            row(MIG,edits=[line_edit(MIG,"begin;\n",0,1,"begin; commit;\n")]),
            row(TEST,edits=[fixture_edit()])],limit=4)
        artifact=producer.produce(item())
        self.assertEqual(artifact.files[MIG],"begin; commit;\n")
        retry=json.loads(provider.requests[2].context)
        self.assertEqual(retry["partition"]["remaining_work_in_target"],"finish the transaction")
        self.assertNotIn(MIG,retry["repository_snapshot"])
        self.assertEqual("".join(line for _,line in retry["source_lines"][MIG]["rows"]),"begin;\n")
    def test_no_retry_for_duplicate_json_keys_or_budget_exhaustion(self):
        for bad,limit in ((ModelResult(ModelRole.PRIMARY,'{"path":"one","path":"two"}'),6),
                          (ModelResult(ModelRole.PRIMARY,'{"path":'),2)):
            producer,provider=self.make([bad],limit=limit)
            with self.assertRaises(ValueError):producer.produce(item())
            self.assertEqual(len(provider.requests),1)
    def test_invalid_metadata_type_discards_response_and_retries_once(self):
        invalid=row(MIG,content="do not reuse",remaining=None)
        producer,provider=self.make([invalid,row(MIG,content="select 1;"),
                                      row(TEST,edits=[fixture_edit()])],limit=3)
        result=producer.produce(item())
        self.assertEqual(result.files[MIG],"select 1;")
        self.assertEqual(len(provider.requests),3)
        context=json.loads(provider.requests[1].context)
        self.assertIn("metadata types/status",context["partition"]["previous_response_discarded_reason"])
        self.assertNotIn("do not reuse",provider.requests[1].context)
        unsafe=row(MIG,content="select 1;",summary="Bearer "+"a"*20)
        producer,provider=self.make([unsafe],limit=3)
        with self.assertRaises(PermissionError):producer.produce(item())
        self.assertEqual(len(provider.requests),1)

    def test_missing_envelope_fields_are_discarded_and_retried_with_exact_target(self):
        omitted = {"status": "unchanged", "summary": "discard this answer"}
        producer,provider=self.make([omitted,row(MIG,content="select 1;"),
                                     row(TEST,edits=[fixture_edit()])],limit=3)
        artifact=producer.produce(item())
        self.assertEqual(artifact.files[MIG],"select 1;")
        self.assertEqual(len(provider.requests),3)
        retry=json.loads(provider.requests[1].context)
        self.assertIn("missing envelope fields",retry["partition"]["previous_response_discarded_reason"])
        self.assertNotIn("discard this answer",provider.requests[1].context)
        self.assertIn("ALL seven top-level keys",provider.requests[1].objective)
        self.assertEqual(provider.requests[1].files,(MIG,))

    def test_contract_retry_does_not_accept_extra_fields_wrong_target_secrets_or_exhaustion(self):
        for invalid in ({"path":"other.sql","status":"unchanged"},
                        {"path":MIG,"other_file":"private"},
                        {"status":"unchanged","summary":"Bearer "+"a"*20}):
            producer,provider=self.make([invalid],limit=4)
            with self.assertRaises(PermissionError):
                producer.produce(item())
            self.assertEqual(len(provider.requests),1)
        omitted={"status":"unchanged","summary":"missing envelope"}
        for limit,calls in ((2,1),(4,2)):
            producer,provider=self.make([omitted,omitted],limit=limit)
            with self.assertRaisesRegex(ValueError,"omitted required envelope"):
                producer.produce(item())
            self.assertEqual(len(provider.requests),calls)

    def test_malformed_json_retry_is_at_most_once(self):
        bad=ModelResult(ModelRole.PRIMARY,'{"path":')
        producer,provider=self.make([bad,bad],limit=6)
        with self.assertRaisesRegex(ValueError,"not complete JSON"):producer.produce(item())
        self.assertEqual(len(provider.requests),2)

    def test_no_partial_artifact_on_bad_second_target(self):
        for bad in (row("unapproved.sql",content="bad"),
                    row(TEST,edits=[{"start":"absent","end":"absent","replacement":"bad"}]),
                    row(TEST,edits=[line_edit(TEST,"begin;\nold test\nrollback;\n",1,2,"Bearer "+"a"*20+"\n")]),
                    ModelResult(ModelRole.PRIMARY,"{",output_truncated=True)):
            producer,_=self.make([row(MIG,content="select 1;"),bad],limit=2)
            with self.subTest(bad=type(bad).__name__),self.assertRaises((ValueError,PermissionError)):
                producer.produce(item())

    def test_revoked_checkpoint_or_deadline_prevents_calls(self):
        n=[0]
        def check():
            n[0]+=1
            if n[0]==3:raise PermissionError("lease revoked")
        producer,provider=self.make([row(MIG,content="select 1;")],check=check)
        with self.assertRaises(PermissionError):producer.produce(item())
        self.assertEqual(len(provider.requests),1)
        producer,provider=self.make([],clock=lambda:600)
        with self.assertRaises(RuntimeError):producer.produce(item())
        self.assertEqual(provider.requests,[])

    def test_unverified_new_path_fails_before_model(self):
        source=item()
        source.context_packet["repository"]["verified_new_file_paths"]=[]
        producer,provider=self.make([])
        with self.assertRaises(PermissionError):producer.produce(source)
        self.assertEqual(provider.requests,[])

    def test_zero_price_default_partition_has_bounded_extra_calls_only_when_fresh(self):
        from decimal import Decimal
        from ai_product_factory.private_chat_provider import SqlInfodiveProvider, PrivateChatConfig
        from ai_product_factory.private_model_metering import MeteredPrivateProvider, PrivatePricing
        config=PrivateChatConfig(base_url="http://10.66.66.1",model_id="fixture",
                                 allow_private_http=True)
        provider=SqlInfodiveProvider(config,credential=lambda:"fixture")
        metered=MeteredPrivateProvider(provider,PrivatePricing(Decimal(0),Decimal(0)))
        fallback=NoFallback()
        executor=ModelExecutor(primary=metered)
        selected=select_partitioned_private_producer(executor,fallback,checkpoint=lambda:None,deadline=720)
        self.assertEqual(selected.executor.budget.max_primary_calls_per_task,12)
        self.assertTrue(selected.compact_protocol)
        self.assertEqual(executor.budget.max_primary_calls_per_task,6)
        custom=ModelExecutor(primary=metered,budget=ModelBudget(max_primary_calls_per_task=3))
        selected=select_partitioned_private_producer(custom,fallback,checkpoint=lambda:None,deadline=720)
        self.assertIs(selected.executor,custom)
        explicit_default=ModelExecutor(primary=metered,budget=ModelBudget())
        selected=select_partitioned_private_producer(explicit_default,fallback,checkpoint=lambda:None,deadline=720)
        self.assertIs(selected.executor,explicit_default)

    def test_non_metered_provider_cannot_activate_partition(self):
        fallback=NoFallback()
        self.assertIs(select_partitioned_private_producer(ModelExecutor(primary=Provider([])),
            fallback,checkpoint=lambda:None,deadline=720),fallback)


class ProjectionTests(unittest.TestCase):
    def test_reviewed_fixture_only_exact_bytes_and_no_credential_leak(self):
        value="long-test-fixture-1234"
        raw='const host="fake.supabase.co"; const token={access_token:"'+value+'"};\n'
        raw+='assert.equal(header,"Bearer '+value+'");\nassert.equal(other,"Bearer '+value+'");\n'
        with patch("ai_product_factory.verified_source_projection._REVIEWED",
                   {"app/server.test.js":(git_blob(raw),"isolated_auth_fixture",3)}):
            clean,receipt=verified_editable_projection(repository=_REPOSITORY,path="app/server.test.js",original=raw)
            self.assertNotIn(value,clean)
            self.assertEqual(clean.count("studio-fixture"),3)
            self.assertEqual(redact_repository_text(clean),clean)
            self.assertEqual(receipt["source_blob"],git_blob(raw))
            self.assertIsNone(verified_editable_projection(repository="other/repo",path="app/server.test.js",original=raw))
            self.assertIsNone(verified_editable_projection(repository=_REPOSITORY,path="app/server.test.js",original=raw+"\nchanged"))
        marker="sb_"+"secret_*"
        doc="Never use "+marker
        with patch("ai_product_factory.verified_source_projection._REVIEWED",
                   {"app/README.md":(git_blob(doc),"public_wildcard",1)}):
            clean,_=verified_editable_projection(repository=_REPOSITORY,path="app/README.md",original=doc)
            self.assertNotIn(marker,clean)
            self.assertNotEqual(redact_repository_text(doc),doc)
        unsafe=doc+"\nBearer "+"x"*20
        with patch("ai_product_factory.verified_source_projection._REVIEWED",
                   {"app/README.md":(git_blob(unsafe),"public_wildcard",1)}):
            self.assertIsNone(verified_editable_projection(repository=_REPOSITORY,path="app/README.md",original=unsafe))

    def test_worker_projection_and_packet_receipt_without_relaxing_secret_guard(self):
        from unittest.mock import Mock
        raw="Never use "+("sb_"+"secret_*")
        worker=object.__new__(ChangeSetBuilderWorker)
        worker.github=Mock()
        worker.github.get_file_text.return_value=raw
        source={"repository":_REPOSITORY,"assignment":{"context_paths":["app/README.md"],
                "scope_keys":["app/README.md"]}}
        with patch("ai_product_factory.verified_source_projection._REVIEWED",
                   {"app/README.md":(git_blob(raw),"public_wildcard",1)}):
            snapshot,unsafe=worker._repository_snapshot_with_safety(source=source,base_commit="a"*40)
            self.assertEqual(unsafe,frozenset())
            packet=build_context_packet(source=source,impact={},base_commit="a"*40,
                                        branch="factory/work",repository_snapshot=snapshot)
            self.assertEqual(len(packet.payload["repository"]["verified_source_projections"]),1)
            self.assertNotIn("sb_"+"secret_",json.dumps(packet.payload))
        with self.assertRaisesRegex(PermissionError,"redacted secret"):
            worker._repository_snapshot_with_safety(source=source,base_commit="a"*40)

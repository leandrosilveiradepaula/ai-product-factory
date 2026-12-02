import hashlib
import json
import os
import shutil
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from ai_product_factory.change_set_store import ChangeSetBinding
from ai_product_factory.change_set_worker import ChangeSetBuilderWorker
from ai_product_factory.execution_worker import DirectExecutionItem, ImplementationArtifact
from ai_product_factory.generated_node_syntax import node_mode, require_node_for_known_targets, verify_node_syntax
from ai_product_factory.required_contract_context import declared_contract_paths, verify_paid_context_contract
from ai_product_factory.implementation_producer import ModelImplementationProducer
from ai_product_factory.pinned_line_edits import PinnedLineSource
from ai_product_factory.work_unit_context import build_context_packet

JS="app/server.js"
SQL="supabase/migrations/20261201133400_studio_generation_contract.sql"
VALID='"use strict";\nconst fs=require("node:fs");\nmodule.exports=()=>1;\n'


def fixture(description="Repair an existing runtime"):
    github=MagicMock()
    github.get_branch_sha.return_value="base"
    github.list_file_paths.return_value=(JS,SQL,"README.md",*(f"app/server-context-{i}.js" for i in range(15)))
    bodies={JS:VALID,SQL:"create function studio_append_generation() returns int language sql as 'select 1';"}
    github.get_file_text.side_effect=lambda path,ref:bodies.get(path,"// context\n")
    github.commit_files.return_value="out"
    store=MagicMock()
    store.frozen_source_commit.return_value=None
    store.bind_source.return_value=ChangeSetBinding("cs","wu","base","base","factory/change-set-cs",1)
    source={"project_key":"studio","repository":"owner/studio","change_set_id":"cs","work_unit_id":"wu",
        "plan_task_key":"server","agent_key":"development","wave":2,
        "task":{"title":"server","description":description,"acceptance_criteria":[]},
        "assignment":{"task_key":"server","agent_key":"development","scope_keys":[JS],
            "context_paths":[JS],"required_capabilities":["implementation"],"depends_on":[]},
        "repair":{},"constraints":[]}
    store.context_source.return_value=source
    producer=MagicMock()
    producer.produce.return_value=ImplementationArtifact("plan",{JS:VALID.replace("=>1","=>2")},"feat: server","title","body")
    item=DirectExecutionItem("run","task","studio","owner/studio",None,"server",description,"factory/cs/server",False,"cs","wu",2)
    impact=MagicMock()
    impact.analyze_run.return_value=SimpleNamespace(as_context=lambda:{"confidence":"high","impacted_nodes":[],"unknowns":[]})
    worker=ChangeSetBuilderWorker(github=github,store=store,producer=producer,impact_engine=impact,provenance=MagicMock())
    return worker,github,store,producer,item,bodies,source


class PinnedContractTests(unittest.TestCase):
    def test_required_contract_survives_optional_budget_and_is_not_writable(self):
        worker,github,store,producer,item,bodies,source=fixture("Factory-Read-Only-Source: "+SQL)
        source["assignment"]["context_paths"]=[]
        bodies[SQL]="-- exact contract\n"+"select 1;\n"*2400
        enriched,paths=worker._resolved_repository_context(source=source,base_commit="base")
        self.assertIn(SQL,paths)
        self.assertEqual(enriched["assignment"]["scope_keys"],[JS])
        snapshot,_=worker._repository_snapshot_with_safety(source=enriched,base_commit="base")
        self.assertEqual(snapshot[SQL],bodies[SQL])
        github.get_file_text.assert_any_call(SQL,ref="base")

    def test_bad_or_missing_required_path_blocks(self):
        for path in ("../secret.sql","https://other/x.sql","docs/.hidden.md",
                     "docs/credentials.json","supabase/migrations/missing.sql","app//server.js"):
            with self.subTest(path=path):
                worker,github,store,producer,item,bodies,source=fixture("Factory-Read-Only-Source: "+path)
                with self.assertRaises(PermissionError):
                    worker._resolved_repository_context(source=source,base_commit="base")

    def test_readonly_never_overlaps_exact_or_wildcard_writes(self):
        for scope in (SQL,"supabase/migrations/**","."):
            worker,github,store,producer,item,bodies,source=fixture("Factory-Read-Only-Source: "+SQL)
            source["assignment"]["scope_keys"]=[JS,scope]
            with self.subTest(scope=scope),self.assertRaises(PermissionError):
                worker._resolved_repository_context(source=source,base_commit="base")

    def test_missing_redacted_or_oversized_contract_stops_before_producer(self):
        for contents in ("[CONTEXT_EXCERPT path=x]", "sb_"+"secret_"+"x"*40, "x"*140000):
            worker,github,store,producer,item,bodies,source=fixture("Factory-Read-Only-Source: "+SQL)
            bodies[SQL]=contents
            with self.subTest(size=len(contents)),self.assertRaises((PermissionError,ValueError)):
                worker.execute(item)
            producer.produce.assert_not_called()
            github.commit_files.assert_not_called()

    def test_worker_rejects_write_to_declared_contract(self):
        worker,github,store,producer,item,bodies,source=fixture("Factory-Read-Only-Source: "+SQL)
        producer.produce.return_value=ImplementationArtifact("plan",{SQL:"select 2;"},"feat","title","body")
        with patch("ai_product_factory.generated_node_syntax._trusted_node",return_value="/trusted/node"):
            with self.assertRaises(PermissionError):
                worker.execute(item)
        github.commit_files.assert_not_called()
        store.complete_work_unit.assert_not_called()


class GeneratedNodeSyntaxTests(unittest.TestCase):
    def test_mode_is_bounded_and_prior_marker_cannot_be_removed(self):
        self.assertEqual(node_mode(JS,VALID,"not javascript"),"commonjs")
        self.assertEqual(node_mode("app/file.cjs",""),"commonjs")
        self.assertEqual(node_mode("app/file.mjs",""),"module")
        self.assertIsNone(node_mode("app/view.js","export default ()=> <div/>"))
        self.assertIsNone(node_mode("app/view.tsx",VALID))
        self.assertIsNone(node_mode("supabase/migrations/a.sql",VALID))

    def test_missing_trusted_node_stops_before_generation(self):
        worker,github,store,producer,item,bodies,source=fixture()
        with patch("ai_product_factory.generated_node_syntax.shutil.which",return_value=None):
            with self.assertRaisesRegex(RuntimeError,"verifier unavailable"):
                worker.execute(item)
        producer.produce.assert_not_called()
        github.commit_files.assert_not_called()

    def test_syntax_subprocess_has_no_secrets_or_candidate_execution(self):
        with patch("ai_product_factory.generated_node_syntax._trusted_node",return_value="/trusted/node"), patch(
            "ai_product_factory.generated_node_syntax.subprocess.run",
            return_value=SimpleNamespace(returncode=1,stderr=b"[stdin]:42\nprivate fixture contents")
        ) as run:
            with self.assertRaisesRegex(ValueError,r"Node syntax check failed: app/server.js:42") as caught:
                verify_node_syntax({JS:VALID+"}"},{JS:VALID})
            self.assertNotIn("private fixture",str(caught.exception))
            args=run.call_args
            self.assertEqual(args.args[0],["/trusted/node","--check","--input-type=commonjs"])
            self.assertEqual(args.kwargs["env"],{"PATH":os.defpath,"LANG":"C","LC_ALL":"C"})
            self.assertEqual(args.kwargs["timeout"],8)
            self.assertEqual(args.kwargs["input"],(VALID+"}").encode())

    @unittest.skipUnless(shutil.which("node"),"trusted Node unavailable locally")
    def test_actual_node_rejects_observed_duplicate_and_stray_brace_defects(self):
        for broken in (VALID+"}\n",VALID+"function f(){\nfunction f(){\n}",VALID+"const n=1; const n=2;"):
            with self.subTest(broken=broken),self.assertRaisesRegex(ValueError,"Node syntax check failed"):
                verify_node_syntax({JS:broken},{JS:VALID})
        # The parser must NOT run this exception, require, import or process.
        verify_node_syntax({"app/parser.cjs":"throw new Error('must not execute'); require('nonexistent');"},{})
        verify_node_syntax({"app/parser.mjs":"import 'nonexistent'; export const n=1;"},{})
        verify_node_syntax({JS:VALID},{JS:VALID})

    @unittest.skipUnless(shutil.which("node"),"trusted Node unavailable locally")
    def test_real_worker_blocks_invalid_output_without_commit_or_completion(self):
        worker,github,store,producer,item,bodies,source=fixture()
        producer.produce.return_value=ImplementationArtifact("plan",{JS:VALID+"}"},"feat","title","body")
        with self.assertRaisesRegex(ValueError,"Node syntax check failed"):
            worker.execute(item)
        github.commit_files.assert_not_called()
        store.complete_work_unit.assert_not_called()
        self.assertEqual(store.block_work_unit.call_args.kwargs["blocker_type"],"implementation_producer_error")

    @unittest.skipUnless(shutil.which("node"),"trusted Node unavailable locally")
    def test_valid_worker_still_commits_and_completes(self):
        worker,github,store,producer,item,bodies,source=fixture("Factory-Read-Only-Source: "+SQL)
        result=worker.execute(item)
        self.assertEqual(result.output_commit,"out")
        packet=producer.produce.call_args.args[0].context_packet
        self.assertIn(SQL,packet["repository_snapshot"])
        self.assertNotIn(SQL,packet["repository"]["write_scopes"])
        github.commit_files.assert_called_once()
        store.complete_work_unit.assert_called_once()



class ActualSqlRepairAdmissionRegressionTests(unittest.TestCase):
    HISTORICAL_ONE = "supabase/migrations/20261116132000_tenant_persistence_rls.sql"
    HISTORICAL_TWO = "supabase/migrations/20261126160500_studio_editorial_lifecycle.sql"
    SHELL = "scripts/verify_migration_forward_recovery.sh"
    SQL_TEST = "supabase/tests/tenant_persistence_rls.sql"
    DOC = "app/README.md"

    def setup_repair(self):
        worker,github,store,producer,item,bodies,source=fixture("Repair actual isolated SQL failure")
        # This is the real persisted scope/contract shape of the failed
        # Studio wave14, with synthetic contents comparable in byte size.
        # Do not use the live private source or a paid model in regression CI.
        paths = [SQL,self.SQL_TEST,self.SHELL,self.DOC]
        readonly = [self.HISTORICAL_ONE,self.HISTORICAL_TWO]
        source["assignment"]["scope_keys"] = paths
        source["assignment"]["context_paths"] = []
        source["task"]["implementation_description"] = (
            "Repair actual isolated SQL failure\n"
            + "\n".join("Factory-Read-Only-Source: "+path for path in readonly)
            + "\nUse the current single-artifact contract."
        )
        bodies.update({
            SQL: "-- candidate\n" + ("select 1; -- " + "x"*39 + "\n")*503,
            self.SQL_TEST: "-- repeated test\n" + ("select 2; -- " + "x"*30 + "\n")*651,
            self.SHELL: "#!/usr/bin/env bash\nset -euo pipefail\necho old\n" + ("# " + "x"*39 + "\n")*29,
            self.DOC: "# Contract\n" + ("Exact request. " + "x"*104 + "\n")*59,
            self.HISTORICAL_ONE: "-- history one\n" + ("select 3; -- " + "x"*35 + "\n")*469,
            self.HISTORICAL_TWO: "-- history two\n" + ("select 4; -- " + "x"*33 + "\n")*273,
        })
        github.list_file_paths.return_value = tuple(dict.fromkeys(
            [*paths,*readonly,*(f"app/sql-test-context-{i}.js" for i in range(20))]
        ))
        return worker,github,store,producer,item,bodies,source,paths,readonly

    def packet(self):
        worker,github,store,producer,item,bodies,source,paths,readonly=self.setup_repair()
        enriched,selected=worker._resolved_repository_context(source=source,base_commit="base")
        snapshot,_=worker._repository_snapshot_with_safety(source=enriched,base_commit="base")
        out=build_context_packet(source=enriched,impact={},base_commit="base",branch="factory/cs/server",
                                 repository_snapshot=snapshot).as_dict()
        return out,item,bodies,paths,readonly,enriched

    def test_full_effective_contracts_and_explicit_shell_choose_line_slots(self):
        packet,item,bodies,paths,readonly,_=self.packet()
        snapshot=packet["repository_snapshot"]
        for path in paths+readonly:
            self.assertEqual(snapshot[path],bodies[path])
        self.assertEqual(packet["repository"]["write_scopes"],paths)
        receipts=packet["repository"]["required_readonly_contracts"]
        self.assertEqual([r["path"] for r in receipts],readonly)
        for receipt in receipts:
            raw=bodies[receipt["path"]].encode()
            self.assertEqual(receipt["source_sha256"],hashlib.sha256(raw).hexdigest())
            self.assertEqual(receipt["byte_count"],len(raw))
        self.assertTrue(verify_paid_context_contract(packet))
        executor=MagicMock()
        editor=ModelImplementationProducer(executor)
        line= PinnedLineSource(self.SHELL,bodies[self.SHELL])
        changes={path:None for path in paths}
        changes[self.SHELL]={"edits":[{"start":line.boundary(2),"end":line.boundary(3),"replacement":"echo new\n"}]}
        executor.execute.return_value=SimpleNamespace(output=json.dumps({
            "plan_markdown":"repair","files":changes,"commit_message":"fix: recovery",
            "pr_title":"repair","pr_body":"repair","blocked_reason":"","decision_needed":None,
        }),output_truncated=False,output_limit_reached=False)
        result=editor.produce(replace(item,context_packet=packet,write_scopes=tuple(paths)))
        self.assertEqual(result.files,{self.SHELL:bodies[self.SHELL].replace("echo old","echo new")})
        request=executor.execute.call_args.args[1]
        self.assertEqual(request.output_schema["properties"]["files"]["type"],"object")
        self.assertEqual(set(request.output_schema["properties"]["files"]["properties"]),set(paths))
        projected=json.loads(request.context)
        self.assertIn(self.SHELL,projected["source_lines"])
        self.assertEqual(projected["repository_snapshot"][readonly[0]],bodies[readonly[0]])

    def test_independent_packet_fence_rejects_missing_or_excerpted_contract(self):
        packet,item,bodies,paths,readonly,enriched=self.packet()
        snapshot=dict(packet["repository_snapshot"])
        snapshot[readonly[0]]="[CONTEXT_EXCERPT path=x]"
        with self.assertRaisesRegex(PermissionError,"complete pinned source"):
            build_context_packet(source=enriched,impact={},base_commit="base",branch="b",
                                 repository_snapshot=snapshot)
        absent=dict(enriched)
        absent.pop("required_contract_context_paths")
        with self.assertRaisesRegex(PermissionError,"selection missing"):
            build_context_packet(source=absent,impact={},base_commit="base",branch="b",
                                 repository_snapshot=packet["repository_snapshot"])

    def test_older_packet_or_changed_source_blocks_before_any_paid_call(self):
        from copy import deepcopy
        for mutate in (
            lambda p:p["repository"].pop("required_readonly_contracts"),
            lambda p:p["repository_snapshot"].pop(self.SHELL),
            lambda p:p["repository_snapshot"].pop(self.HISTORICAL_ONE),
            lambda p:p["repository_snapshot"].update({self.HISTORICAL_ONE:"changed"}),
            lambda p:p["repository_snapshot"].pop(SQL),
            lambda p:p["repository"]["write_scopes"].append(self.HISTORICAL_ONE),
        ):
            packet,item,bodies,paths,readonly,_=self.packet()
            packet=deepcopy(packet)
            mutate(packet)
            executor=MagicMock()
            with self.subTest(mutation=repr(mutate)),self.assertRaises(PermissionError):
                ModelImplementationProducer(executor).produce(replace(
                    item,context_packet=packet,write_scopes=tuple(packet["repository"]["write_scopes"])))
            executor.execute.assert_not_called()

    def test_identical_declaration_in_two_fields_is_not_a_duplicate(self):
        source={"task":{"description":"Factory-Read-Only-Source: "+SQL,
                        "implementation_description":"Factory-Read-Only-Source: "+SQL}}
        self.assertEqual(declared_contract_paths(source,(SQL,)),(SQL,))
        source["task"]["implementation_description"]+="\nFactory-Read-Only-Source: "+SQL
        with self.assertRaisesRegex(PermissionError,"duplicate declared"):
            declared_contract_paths(source,(SQL,))


if __name__=="__main__":
    unittest.main()

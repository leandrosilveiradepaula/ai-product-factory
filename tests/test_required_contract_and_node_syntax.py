import os
import shutil
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from ai_product_factory.change_set_store import ChangeSetBinding
from ai_product_factory.change_set_worker import ChangeSetBuilderWorker
from ai_product_factory.execution_worker import DirectExecutionItem, ImplementationArtifact
from ai_product_factory.generated_node_syntax import node_mode, require_node_for_known_targets, verify_node_syntax
from ai_product_factory.required_contract_context import declared_contract_paths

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


if __name__=="__main__":
    unittest.main()

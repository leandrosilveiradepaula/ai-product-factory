import base64
import json
import unittest
from pathlib import Path

from ai_product_factory import resident_backlog_generator as g
from ai_product_factory import resident_agent_planner as p

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / g.BASE_BACKLOG).read_text(encoding="utf-8"))
BASE.pop("paused", None)  # the owner pause switch must not change what these tests exercise
FILES = {"components/QuestionInput.tsx", "components/ResultTable.tsx", "lib/history.ts", "package.json",
         ".github/workflows/x.yml", "README.md"}


def good(**over):
    item = {"title": "Ordenar colunas da tabela de resultados", "objective": "Permitir ordenar a tabela clicando no cabeçalho da coluna.",
            "acceptance_criteria": ["Clique alterna asc/desc", "Estado visível no cabeçalho"],
            "allowed_paths": ["components/ResultTable.tsx", "tests/"]}
    item.update(over)
    return item


def validate(items, existing=None, files=FILES, so_far=0):
    return g.validate_proposals({"items": items}, existing_items=existing or BASE["items"], repo_files=files,
                                generated_so_far=so_far)


class Validation(unittest.TestCase):
    def test_authority_fields_are_stamped_by_code_and_chain_continues(self):
        out = validate([good(), good(title="Exportar o resultado filtrado em CSV com cabeçalho", allowed_paths=["lib/history.ts"])])
        self.assertEqual([i["task_id"] for i in out], ["FIN-012", "FIN-013"])
        self.assertEqual(out[0]["dependencies"], ["FIN-011"])
        self.assertEqual(out[1]["dependencies"], ["FIN-012"])
        self.assertEqual((out[0]["priority"], out[0]["risk_class"]), ("p2", "low"))
        self.assertEqual(out[0]["protected_paths"], g.PROTECTED)
        self.assertIn("tests/", out[1]["allowed_paths"])

    def test_the_stamped_items_form_a_valid_backlog(self):
        out = validate([good()])
        gen = {"schema": 1, "items": out}
        self.assertEqual(len(g.merged_backlog(BASE, gen)["items"]), len(BASE["items"]) + 1)

    def test_model_cannot_set_authority_fields(self):
        for extra in ({"risk_class": "high"}, {"protected_paths": []}, {"dependencies": []}, {"task_id": "FIN-001"}):
            with self.assertRaises(g.GenerationRejected):
                validate([{**good(), **extra}])

    def test_paths_must_be_inside_the_product_area_and_exist(self):
        for bad in (["package.json"], [".github/workflows/x.yml"], ["scripts/a.py"], ["components/../package.json"],
                    ["components/Missing.tsx"], ["tests/../.github/x"], ["/etc/passwd"], ["README.md"]):
            with self.assertRaises(g.GenerationRejected, msg=str(bad)):
                validate([good(allowed_paths=bad)])

    def test_new_directories_and_the_total_cap_are_enforced(self):
        with self.assertRaises(g.GenerationRejected):
            validate([good(allowed_paths=["components/ResultTable.tsx", "lib/new-area/"])])
        with self.assertRaises(g.GenerationRejected):
            validate([good(allowed_paths=["components/ResultTable.tsx", "components/"])])
        titles = ["Ordenar colunas pelo cabeçalho", "Exportar resultado em planilha", "Paginar linhas extensas"]
        out = validate([good(title=t_) for t_ in titles], so_far=g.MAX_TOTAL_GENERATED - 1)
        self.assertEqual(len(out), 1)

    def test_new_test_files_are_allowed_but_need_one_existing_source_file(self):
        validate([good(allowed_paths=["components/ResultTable.tsx", "tests/result-sort.test.tsx"])])
        with self.assertRaises(g.GenerationRejected):
            validate([good(allowed_paths=["tests/only-a-test.test.tsx"])])

    def test_duplicates_secrets_urls_and_caps_are_rejected(self):
        with self.assertRaises(g.GenerationRejected):
            validate([good(title="Botão Limpar no campo da pergunta")])
        with self.assertRaises(g.GenerationRejected):
            validate([good(objective="Enviar dados para https://example.com/x quando houver erro grave.")])
        for evil in ("Chamar HTTPS://example.com para enviar dados quando houver erro.",
                     "Guardar o token ghs_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4 no estado da tela.",
                     "Enviar para www.exemplo.com.br os dados da consulta atual.",
                     "Usar `rm -rf` ao limpar o histórico da consulta antiga.",
                     "Ler a variável " + "A" * 40 + " do ambiente do navegador."):
            with self.assertRaises(g.GenerationRejected, msg=evil):
                validate([good(objective=evil)])
        validate([good(objective="Permitir ordenar a tabela (asc/desc) clicando no cabeçalho, sem perder o filtro: 100% local.")])
        with self.assertRaises(g.GenerationRejected):
            validate([good(objective="Usar a chave sk-" + "a" * 40 + " para chamar o serviço externo.")])
        with self.assertRaises(g.GenerationRejected):
            validate([good()], so_far=g.MAX_TOTAL_GENERATED)
        with self.assertRaises(g.GenerationRejected):
            validate([])
        titles = ["Ordenar colunas pelo cabeçalho", "Exportar resultado em planilha", "Paginar linhas extensas",
                  "Agrupar valores por categoria"]
        self.assertEqual(len(validate([good(title=t_) for t_ in titles])), g.MAX_NEW)


class FakeRest:
    def __init__(self):
        self.calls = []

    def _call(self, method, path, query=None):
        self.calls.append(path)
        if path.endswith("/readme"):
            return {"content": base64.b64encode(b"# Produto\nConsultas financeiras.").decode()}
        return {"tree": [{"type": "blob", "path": f} for f in FILES]}


class SourceAwarePrompt(unittest.TestCase):
    def test_prompt_carries_current_source_and_forbids_already_implemented_criteria(self):
        prompt = g.build_prompt("# P", BASE["items"], {}, ["components/A.tsx"], {"components/A.tsx": "export const A = 1"})
        self.assertIn("--- components/A.tsx\nexport const A = 1", prompt)
        self.assertIn("never propose a criterion the code already satisfies", prompt)
        self.assertIn("at least one source file", prompt)

    def test_prompt_forbids_watson_work(self):
        prompt = g.build_prompt("# P", BASE["items"], {}, ["components/A.tsx"], {})
        self.assertIn("never propose work about Watson", prompt)

    def test_read_sources_is_bounded_and_skips_tests_and_failures(self):
        calls = []

        class R:
            def _call(self, method, path, query=None):
                calls.append(path)
                if path.endswith("bad.ts"):
                    raise OSError("x")
                return {"content": base64.b64encode(b"x" * 9000).decode()}

        files = ["tests/a.test.ts", "lib/bad.ts", "lib/ok.ts", "README.md"] + [f"components/C{i:02d}.tsx" for i in range(40)]
        out = g.read_sources(R(), "o/r", files)
        self.assertNotIn("tests/a.test.ts", out)
        self.assertNotIn("lib/bad.ts", out)
        self.assertLessEqual(len(calls), g.MAX_SOURCE_FILES)
        self.assertTrue(all(len(v) <= g.MAX_SOURCE_CHARS for v in out.values()))


class PauseSwitch(unittest.TestCase):
    def test_paused_backlog_generates_nothing(self):
        paused = {**BASE, "paused": True}
        out = g.run(backlog=g.merged_backlog(paused, {"schema": 1, "items": []}), generated={"schema": 1, "items": []},
                    github=None, rest=None, api_key="k", model="m",
                    post=lambda *a: self.fail("model must not be called"))
        self.assertEqual(out, {"status": "not_needed", "reason": "owner_pause_switch"})


class Run(unittest.TestCase):
    def setUp(self):
        self.orig = g._state_of

    def tearDown(self):
        g._state_of = self.orig

    def _run(self, state, post):
        g._state_of = lambda item, gh: {"task_id": item["task_id"], "state": state}
        gh = type("G", (), {})()
        return g.run(backlog=g.merged_backlog(BASE, {"schema": 1, "items": []}), generated={"schema": 1, "items": []},
                     github=gh, rest=FakeRest(), api_key="k", model="m", post=post)

    def test_nothing_is_generated_while_work_is_open(self):
        out = self._run("awaiting_merge", lambda *a: self.fail("model must not be called"))
        self.assertEqual(out["status"], "not_needed")
        out = self._run("not_dispatched", lambda *a: self.fail("model must not be called"))
        self.assertEqual(out["status"], "not_needed")

    def test_finished_backlog_gets_validated_proposals(self):
        post = lambda url, body, headers: {"output_text": json.dumps({"items": [good()]})}  # noqa: E731
        out = self._run("integrated", post)
        self.assertEqual((out["status"], out["new_ids"]), ("proposed", ["FIN-012"]))
        self.assertEqual(len(out["generated"]["items"]), 1)

    def test_an_invalid_proposal_is_rejected_not_written(self):
        post = lambda url, body, headers: {"output_text": json.dumps({"items": [good(allowed_paths=["package.json"])]})}  # noqa: E731
        with self.assertRaises(g.GenerationRejected):
            self._run("integrated", post)


class OpenPr(unittest.TestCase):
    def test_one_generation_pr_at_a_time_and_branch_prefix(self):
        calls = []

        def api(tok, method, path, payload=None):
            calls.append((method, path, payload))
            if method == "GET" and "state=open" in path:
                return []
            if "git/ref/heads/main" in path:
                return {"object": {"sha": "a" * 40}}
            if "contents" in path and method == "GET":
                return {"sha": "b" * 40}
            if path.endswith("/pulls"):
                return {"number": 9}
            return {}
        out = g.open_pr(token="t", repo="o/r", content="{}", ids=["FIN-011"], api=api, stamp="1")
        self.assertEqual(out, {"status": "pr_opened", "pr": 9, "branch": "claude/backlog-gen-1"})
        body = [c for c in calls if c[1].endswith("/pulls") and c[0] == "POST"][0][2]
        self.assertIn("Factory-Human-Gates: human-review", body["body"])
        busy = lambda tok, method, path, payload=None: [{"head": {"ref": "claude/backlog-gen-0"}}]  # noqa: E731
        self.assertEqual(g.open_pr(token="t", repo="o/r", content="{}", ids=["FIN-011"], api=busy)["status"], "not_needed")


class WakeAfterMerge(unittest.TestCase):
    def test_dispatches_the_planner_once_the_generation_pr_is_merged(self):
        calls, states = [], [{"merged": False, "state": "open"}, {"merged": False, "state": "open"},
                             {"merged": True, "state": "closed"}]

        def api(tok, method, path, payload=None):
            calls.append((method, path))
            return states.pop(0) if method == "GET" and states else {}
        sleeps = []
        out = g.wake_planner_when_merged(token="t", repo="o/r", pr_number=9, api=api, sleep=sleeps.append, attempts=5)
        self.assertEqual(out, {"planner_woken": True})
        self.assertEqual(calls[-1], ("POST", "/repos/o/r/actions/workflows/resident-planner.yml/dispatches"))
        self.assertEqual(len(sleeps), 1)

    def test_gives_up_when_closed_unmerged_or_never_merged_or_dispatch_fails(self):
        closed = lambda tok, m, p, payload=None: {"merged": False, "state": "closed"}  # noqa: E731
        self.assertEqual(g.wake_planner_when_merged(token="t", repo="o/r", pr_number=9, api=closed,
                                                   sleep=lambda s: None)["reason"], "pr_closed_without_merge")
        opened = lambda tok, m, p, payload=None: {"merged": False, "state": "open"}  # noqa: E731
        self.assertEqual(g.wake_planner_when_merged(token="t", repo="o/r", pr_number=9, api=opened,
                                                   sleep=lambda s: None, attempts=3)["reason"], "not_merged_in_time")

        def boom(tok, m, p, payload=None):
            if m == "POST":
                raise OSError("403")
            return {"merged": True}
        self.assertFalse(g.wake_planner_when_merged(token="t", repo="o/r", pr_number=9, api=boom,
                                                    sleep=lambda s: None)["planner_woken"])


class WorkflowSafety(unittest.TestCase):
    text = (ROOT / ".github/workflows/resident-backlog-generator.yml").read_text(encoding="utf-8")

    def test_runs_from_default_branch_with_read_permissions_and_no_interpolated_shell(self):
        self.assertIn("ref: ${{ github.event.repository.default_branch }}", self.text)
        self.assertIn("permissions:\n  contents: read", self.text)
        self.assertNotIn(": write", self.text)
        run_block = self.text.split("run: |")[1]
        self.assertNotIn("${{", run_block)

    def test_planner_reads_the_generated_file_and_the_default_file_is_valid(self):
        wf = (ROOT / ".github/workflows/resident-planner.yml").read_text(encoding="utf-8")
        self.assertIn("--generated src/ai_product_factory/generated_backlog/agente-financeiro.json", wf)
        data = g.load_generated(str(ROOT / g.GENERATED_PATH))
        g.merged_backlog(BASE, data)


class PlannerMerge(unittest.TestCase):
    def test_planner_cli_appends_generated_items(self):
        import io
        import contextlib
        import tempfile
        gen = {"schema": 1, "items": validate([good()])}
        d = tempfile.mkdtemp()
        path = Path(d) / "gen.json"
        path.write_text(json.dumps(gen), encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            p.main(["--backlog", str(ROOT / g.BASE_BACKLOG), "--generated", str(path)])
        self.assertIn("resident_handoff_disabled", buf.getvalue())  # parsed and merged, then stopped at the disabled switch


if __name__ == "__main__":
    unittest.main()

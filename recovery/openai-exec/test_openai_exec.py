#!/usr/bin/env python3
"""Testes sem custo do openai_exec: servidor Responses falso em localhost."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
EXEC = os.path.join(HERE, "openai_exec.py")

SCRIPT = []  # respostas roteirizadas
REQUESTS = []


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        REQUESTS.append({"auth": self.headers.get("Authorization"), "body": body})
        status, payload = SCRIPT.pop(0)
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def resp(rid, output, inp=1000, cached=800, out=100):
    return (200, {"id": rid, "status": "completed", "output": output,
                  "usage": {"input_tokens": inp, "input_tokens_details": {"cached_tokens": cached},
                            "output_tokens": out, "output_tokens_details": {"reasoning_tokens": 10}}})


def call(cid, name, args):
    return {"type": "function_call", "call_id": cid, "name": name, "arguments": json.dumps(args)}


def msg(text):
    return {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": text}]}


class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}/v1/responses"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        SCRIPT.clear()
        REQUESTS.clear()
        self.ws = tempfile.mkdtemp()
        subprocess.run(["git", "init", "-q", self.ws], check=True)
        with open(os.path.join(self.ws, "a.txt"), "w") as fh:
            fh.write("hello world\n")
        self.schema = os.path.join(self.ws, "..", os.path.basename(self.ws) + "-schema.json")
        with open(self.schema, "w") as fh:
            json.dump({"type": "object", "properties": {"status": {"type": "string"}}, "required": ["status"],
                       "additionalProperties": False}, fh)
        self.last = self.ws + "-last.txt"

    def run_exec(self, extra_env=None, prompt="do it"):
        env = {"PATH": os.environ["PATH"], "HOME": self.ws, "OPENAI_API_KEY": "sk-test-SECRET",
               "OPENAI_EXEC_API_URL": self.url, "OPENAI_EXEC_REQUIRE_NETNS": os.environ.get("T_NETNS", "0")}
        env.update(extra_env or {})
        argv = [sys.executable, EXEC, "-a", "never", "-c", 'shell_environment_policy.inherit="none"',
                "-c", 'shell_environment_policy.set.PATH="/usr/local/bin:/usr/bin:/bin"',
                "-c", "sandbox_workspace_write.network_access=false",
                "-c", 'model="gpt-6.1-terra"', "-c", 'model_reasoning_effort="medium"',
                "exec", "--sandbox", "workspace-write", "--json", "--output-schema", self.schema,
                "--output-last-message", self.last, "-"]
        p = subprocess.run(argv, input=prompt, capture_output=True, text=True, cwd=self.ws, env=env, timeout=60)
        events = [json.loads(line) for line in p.stdout.splitlines() if line.strip()]
        return p.returncode, events, p.stderr

    def test_interactive_loop_edit_test_final(self):
        SCRIPT.extend([
            resp("r1", [call("c1", "shell", {"command": "cat a.txt; echo $OPENAI_API_KEY; env | grep -c KEY", "timeout_seconds": None})]),
            resp("r2", [call("c2", "replace_in_file", {"path": "a.txt", "old_text": "world", "new_text": "infodive"})]),
            resp("r3", [call("c3", "shell", {"command": "grep -q infodive a.txt && echo PASS", "timeout_seconds": 30})]),
            resp("r4", [msg('{"status":"done"}')]),
        ])
        rc, ev, err = self.run_exec()
        self.assertEqual(rc, 0, err)
        types = [e["type"] for e in ev]
        self.assertEqual(types[0], "thread.started")
        self.assertEqual(types[-1], "turn.completed")
        self.assertEqual(ev[-1]["usage"], {"input_tokens": 4000, "cached_input_tokens": 3200,
                                           "output_tokens": 400, "reasoning_output_tokens": 40})
        cmds = [e["item"] for e in ev if e["type"] == "item.completed" and e["item"]["type"] == "command_execution"]
        self.assertIn("hello world", cmds[0]["aggregated_output"])
        self.assertNotIn("SECRET", cmds[0]["aggregated_output"])  # chave não vaza para os comandos
        self.assertIn("PASS", cmds[1]["aggregated_output"])
        with open(os.path.join(self.ws, "a.txt")) as fh:
            self.assertEqual(fh.read(), "hello infodive\n")
        with open(self.last) as fh:
            self.assertEqual(json.loads(fh.read()), {"status": "done"})
        b1 = REQUESTS[0]["body"]
        self.assertEqual(b1["model"], "gpt-6.1-terra")
        self.assertEqual(b1["reasoning"], {"effort": "medium"})
        self.assertEqual(b1["text"]["format"]["type"], "json_schema")
        self.assertEqual(REQUESTS[1]["body"]["previous_response_id"], "r1")
        self.assertEqual(REQUESTS[1]["body"]["input"][0]["type"], "function_call_output")
        self.assertEqual(REQUESTS[0]["auth"], "Bearer sk-test-SECRET")

    def test_write_outside_workspace_refused(self):
        SCRIPT.extend([
            resp("r1", [call("c1", "write_file", {"path": "../escape.txt", "content": "x"})]),
            resp("r2", [msg('{"status":"blocked"}')]),
        ])
        rc, ev, _ = self.run_exec()
        self.assertEqual(rc, 0)
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.ws), "escape.txt")))
        self.assertIn("path outside workspace", REQUESTS[1]["body"]["input"][0]["output"])

    def test_api_error_reports_usage_and_fails(self):
        SCRIPT.extend([
            resp("r1", [call("c1", "shell", {"command": "true", "timeout_seconds": None})]),
            (400, {"error": {"message": "bad request x"}}),
        ])
        rc, ev, _ = self.run_exec()
        self.assertEqual(rc, 1)
        self.assertEqual(ev[-2]["type"], "turn.failed")
        self.assertEqual(ev[-1]["type"], "turn.completed")
        self.assertEqual(ev[-1]["status"], "failed")
        self.assertEqual(ev[-1]["usage"]["input_tokens"], 1000)
        self.assertTrue(any(e["type"] == "error" and "HTTP 400" in e["message"] for e in ev))
        self.assertFalse(os.path.exists(self.last))

    def test_run_cap_stops_loop(self):
        SCRIPT.extend([
            resp("r1", [call("c1", "shell", {"command": "true", "timeout_seconds": None})], inp=500000, cached=0, out=0),
        ])
        rc, ev, _ = self.run_exec({"OPENAI_EXEC_RUN_CAP_MICRO": "400000"})
        self.assertEqual(rc, 1)
        self.assertIn("budget cap", ev[-2]["error"]["message"])
        self.assertEqual(ev[-1]["usage"]["input_tokens"], 500000)
        self.assertEqual(len(REQUESTS), 1)

    def test_invalid_final_json(self):
        SCRIPT.extend([resp("r1", [msg("not json")])])
        rc, ev, _ = self.run_exec()
        self.assertEqual(rc, 1)

    def test_command_timeout(self):
        SCRIPT.extend([
            resp("r1", [call("c1", "shell", {"command": "sleep 5", "timeout_seconds": 1})]),
            resp("r2", [msg('{"status":"done"}')]),
        ])
        rc, ev, _ = self.run_exec()
        self.assertEqual(rc, 0)
        cmd = [e["item"] for e in ev if e["type"] == "item.completed" and e["item"]["type"] == "command_execution"][0]
        self.assertEqual(cmd["exit_code"], 124)


    def test_network_error_leaves_usage_uncertain(self):
        rc, ev, _ = self.run_exec({"OPENAI_EXEC_API_URL": "http://127.0.0.1:9/v1/responses", "OPENAI_EXEC_HTTP_TIMEOUT": "2"})
        self.assertEqual(rc, 1)
        self.assertFalse(any(e["type"] == "turn.completed" for e in ev))
        self.assertEqual(ev[-1]["type"], "turn.failed")

    def test_injects_agents_md_and_skill(self):
        with open(os.path.join(self.ws, "AGENTS.md"), "w") as fh:
            fh.write("REPO RULES XYZ")
        sk = os.path.join(self.ws, ".codexhome", "skills", "crm-infodive-autonomo")
        os.makedirs(sk)
        with open(os.path.join(sk, "SKILL.md"), "w") as fh:
            fh.write("SKILL BODY ABC")
        SCRIPT.extend([resp("r1", [msg('{"status":"done"}')])])
        rc, ev, _ = self.run_exec({"CODEX_HOME": os.path.join(self.ws, ".codexhome")},
                                  prompt="Use $crm-infodive-autonomo. Read AGENTS.md")
        self.assertEqual(rc, 0)
        ins = REQUESTS[0]["body"]["instructions"]
        self.assertIn("REPO RULES XYZ", ins)
        self.assertIn('<skill name="crm-infodive-autonomo">', ins)
        self.assertIn("SKILL BODY ABC", ins)

    def test_commands_have_no_network_when_isolated(self):
        if os.environ.get("T_NETNS") != "1":
            self.skipTest("isolation not requested")
        port = self.srv.server_port
        SCRIPT.extend([
            resp("r1", [call("c1", "shell", {"command": f"python3 -c \"import socket;socket.create_connection(('127.0.0.1',{port}),timeout=2)\" && echo NET_OPEN || echo NET_BLOCKED", "timeout_seconds": 20})]),
            resp("r2", [msg('{"status":"done"}')]),
        ])
        rc, ev, _ = self.run_exec()
        cmd = [e["item"] for e in ev if e["type"] == "item.completed" and e["item"]["type"] == "command_execution"][0]
        self.assertIn("NET_BLOCKED", cmd["aggregated_output"])

    def test_version(self):
        p = subprocess.run([sys.executable, EXEC, "--version"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)

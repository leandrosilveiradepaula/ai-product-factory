#!/usr/bin/env python3
"""openai_exec — substituto mínimo do `codex exec` usando a API OpenAI Responses.

Imita a parte da interface do Codex CLI usada pelos agentes residentes Infodive
(agent.py/campaign.py do CRM e engine.py do Financeiro):

    codex [-a never] [-c key=value ...] exec [--sandbox workspace-write] [--json]
          [--output-schema FILE] [--output-last-message FILE] [-m MODEL] [-C DIR] [PROMPT|-]

Mantém o ciclo interativo: o modelo investiga, executa comandos, edita arquivos,
roda testes e corrige, em várias rodadas de ferramentas, até produzir a mensagem
final no formato do schema. Emite JSONL no formato do Codex (thread.started,
turn.started, item.*, turn.completed com usage, error/turn.failed).

Sem dependências externas (somente biblioteca padrão do Python 3).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

API_URL = os.environ.get("OPENAI_EXEC_API_URL", "https://api.openai.com/v1/responses")
DEFAULT_MODEL = os.environ.get("OPENAI_EXEC_MODEL", "gpt-6.1-terra")
# Tarifa conservadora (µUSD por token) = 2x a oficial do gpt-6.1-terra.
PRICE_IN = float(os.environ.get("OPENAI_EXEC_PRICE_INPUT", "1.0"))
PRICE_CACHED = float(os.environ.get("OPENAI_EXEC_PRICE_CACHED", "0.05"))
PRICE_OUT = float(os.environ.get("OPENAI_EXEC_PRICE_OUTPUT", "5.0"))
RUN_CAP_MICRO = int(os.environ.get("OPENAI_EXEC_RUN_CAP_MICRO", "400000"))
MAX_ROUNDS = int(os.environ.get("OPENAI_EXEC_MAX_ROUNDS", "80"))
WALL_SECONDS = int(os.environ.get("OPENAI_EXEC_WALL_SECONDS", "1700"))
CMD_TIMEOUT = int(os.environ.get("OPENAI_EXEC_CMD_TIMEOUT", "600"))
OUTPUT_LIMIT = int(os.environ.get("OPENAI_EXEC_OUTPUT_LIMIT", "12000"))
HTTP_TIMEOUT = int(os.environ.get("OPENAI_EXEC_HTTP_TIMEOUT", "300"))

SYSTEM_PROMPT = """You are an autonomous software engineer working inside a git repository checkout (the current working directory).
Work like an interactive coding agent: investigate the code and its dependencies with shell commands (ls, cat, sed -n, grep/rg, git), make focused edits, run the relevant existing tests/linters/type checks, read failures and fix them, and repeat until the task's acceptance criteria are met.
Tools:
- shell: run a bash command in the workspace (no network access; no secrets available). Prefer small, targeted commands. Long outputs are truncated.
- write_file: create or overwrite a file with full content.
- replace_in_file: replace one exact, unique occurrence of text in a file.
Before the final report, verify your own regression tests only import modules/files that actually exist in the repository (check paths with ls/rg) and run whatever local checks are feasible.
If your final outcome is "no_change" or "blocked", first restore the workspace so that no diff remains (git checkout -- . and git clean -fd for files you created), because edits are only accepted with an "implemented" outcome.
Rules: stay inside the workspace; do not commit, push or create branches unless the task explicitly says so; never print or look for credentials; do not install new dependencies unless the task requires it and it works offline.
When finished (or if truly blocked after investigating), reply with ONLY the final message in the required JSON format, honestly describing what changed, the tests you ran and their results."""

TOOLS = [
    {
        "type": "function",
        "name": "shell",
        "description": "Run a bash command in the workspace directory and return exit code and combined stdout/stderr.",
        "parameters": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "bash command line"},
                "timeout_seconds": {"type": ["integer", "null"], "description": "optional timeout (default 600, max 1200)"},
            },
            "required": ["command", "timeout_seconds"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "write_file",
        "description": "Create or overwrite a file (path relative to the workspace) with the given content.",
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
            "required": ["path", "content"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "replace_in_file",
        "description": "Replace exactly one occurrence of old_text with new_text in a file (path relative to the workspace). Fails if old_text is missing or not unique.",
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string"}, "old_text": {"type": "string"}, "new_text": {"type": "string"}},
            "required": ["path", "old_text", "new_text"],
            "additionalProperties": False,
        },
        "strict": True,
    },
]


# ---------------------------------------------------------------- utilidades

def emit(event: dict) -> None:
    sys.stdout.write(json.dumps(event, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def parse_config_value(raw: str):
    raw = raw.strip()
    try:
        return json.loads(raw)
    except Exception:
        pass
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "'\"":
        return raw[1:-1]
    return raw


def parse_args(argv: list[str]) -> dict:
    opts = {
        "config": {},
        "model": None,
        "cd": None,
        "schema": None,
        "last_message": None,
        "json": False,
        "sandbox": None,
        "prompt": None,
        "version": False,
    }
    i = 0
    seen_exec = False
    while i < len(argv):
        a = argv[i]
        nxt = argv[i + 1] if i + 1 < len(argv) else None
        if a in ("--version", "-V"):
            opts["version"] = True
        elif a == "exec" and not seen_exec:
            seen_exec = True
        elif a in ("-c", "--config"):
            if nxt is not None and "=" in nxt:
                k, v = nxt.split("=", 1)
                opts["config"][k.strip()] = parse_config_value(v)
            i += 1
        elif a.startswith("--config="):
            k, v = a.split("=", 1)[1].split("=", 1)
            opts["config"][k.strip()] = parse_config_value(v)
        elif a in ("-m", "--model"):
            opts["model"] = nxt
            i += 1
        elif a in ("-C", "--cd"):
            opts["cd"] = nxt
            i += 1
        elif a == "--output-schema":
            opts["schema"] = nxt
            i += 1
        elif a in ("--output-last-message", "-o"):
            opts["last_message"] = nxt
            i += 1
        elif a in ("-s", "--sandbox"):
            opts["sandbox"] = nxt
            i += 1
        elif a in ("-a", "--ask-for-approval", "-p", "--profile", "--color", "-i", "--image"):
            i += 1
        elif a == "--json" or a == "--experimental-json":
            opts["json"] = True
        elif a.startswith("-") and a != "-":
            pass  # flags booleanas ignoradas (--skip-git-repo-check, --full-auto, ...)
        else:
            opts["prompt"] = a
        i += 1
    return opts


def truncate(text: str, limit: int = OUTPUT_LIMIT) -> str:
    if len(text) <= limit:
        return text
    head = limit * 2 // 3
    tail = limit - head
    return text[:head] + f"\n...[truncated {len(text) - limit} chars]...\n" + text[-tail:]


def inside(root: str, path: str) -> str:
    full = os.path.realpath(os.path.join(root, path))
    root_real = os.path.realpath(root)
    if full != root_real and not full.startswith(root_real + os.sep):
        raise ValueError(f"path outside workspace: {path}")
    return full


def cost_micro(usage: dict) -> int:
    inp = int(usage.get("input_tokens", 0))
    cached = int(usage.get("cached_input_tokens", 0))
    out = int(usage.get("output_tokens", 0))
    return int(round(max(inp - cached, 0) * PRICE_IN + cached * PRICE_CACHED + out * PRICE_OUT))



def read_limited(path: str, limit: int = 40000) -> str | None:
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return truncate(fh.read(), limit)
    except OSError:
        return None


def build_instructions(prompt: str, workdir: str) -> tuple[str, list[str]]:
    """Reproduz o que o Codex injetava: AGENTS.md do repositório e skills citadas como $nome."""
    parts = [SYSTEM_PROMPT]
    loaded = []
    agents = read_limited(os.path.join(workdir, "AGENTS.md"), 30000)
    if agents:
        parts.append("<repository_AGENTS.md>\n" + agents + "\n</repository_AGENTS.md>")
        loaded.append("AGENTS.md")
    roots = [os.environ.get("CODEX_HOME"), os.environ.get("HOME") and os.path.join(os.environ["HOME"], ".agents"),
             os.path.join(workdir, ".agents"), os.environ.get("OPENAI_EXEC_SKILLS_DIR")]
    for name in sorted(set(re.findall(r"\$([A-Za-z0-9][A-Za-z0-9_-]{1,63})", prompt))):
        for root in roots:
            if not root:
                continue
            text = read_limited(os.path.join(root, "skills", name, "SKILL.md"))
            if text:
                parts.append(f"<skill name=\"{name}\">\n{text}\n</skill>")
                loaded.append(f"skill:{name}")
                break
    return "\n\n".join(parts), loaded


# ------------------------------------------------------------ execução local

class Sandbox:
    def __init__(self, workdir: str, path_value: str | None, network: bool):
        self.workdir = workdir
        env = {
            "PATH": path_value or os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
            "HOME": os.environ.get("HOME", workdir),
            "LANG": "C.UTF-8",
            "CI": "1",
            "TERM": "dumb",
            "GIT_TERMINAL_PROMPT": "0",
            "NEXT_TELEMETRY_DISABLED": "1",
        }
        tmp = os.environ.get("TMPDIR")
        if tmp:
            env["TMPDIR"] = tmp
        self.env = env
        self.prefix: list[str] = []
        self.isolation = "none"
        if not network:
            self.prefix, self.isolation = self._detect_netns()

    def _detect_netns(self):
        candidates = []
        if shutil.which("bwrap"):
            pre = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp"]
            if os.path.isdir("/run/credentials"):
                pre += ["--tmpfs", "/run/credentials"]
            tmp = self.env.get("TMPDIR")
            if tmp and os.path.isdir(tmp):
                pre += ["--bind", tmp, tmp]
            pre += ["--bind", self.workdir, self.workdir, "--chdir", self.workdir,
                    "--unshare-net", "--die-with-parent", "--"]
            candidates.append((pre, "bwrap-net"))
        if shutil.which("unshare"):
            candidates.append((["unshare", "-rn", "--"], "unshare-net"))
        for prefix, name in candidates:
            try:
                r = subprocess.run(prefix + ["true"], capture_output=True, timeout=10)
                if r.returncode == 0:
                    return prefix, name
            except Exception:
                continue
        return [], "unavailable"

    def run(self, command: str, timeout: int) -> tuple[int, str]:
        timeout = max(1, min(int(timeout or CMD_TIMEOUT), 1200))
        argv = self.prefix + ["bash", "-lc", command]
        try:
            proc = subprocess.Popen(
                argv, cwd=self.workdir, env=self.env, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
            )
        except Exception as exc:  # noqa: BLE001
            return 127, f"failed to start: {exc}"
        try:
            out, _ = proc.communicate(timeout=timeout)
            return proc.returncode, out.decode("utf-8", "replace")
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except Exception:
                pass
            out, _ = proc.communicate()
            return 124, out.decode("utf-8", "replace") + f"\n[timed out after {timeout}s]"


# --------------------------------------------------------------- API OpenAI

class ApiError(Exception):
    def __init__(self, message: str, status: int | None = None, retryable: bool = False):
        super().__init__(message)
        self.status = status
        self.retryable = retryable


def call_responses(api_key: str, body: dict) -> dict:
    data = json.dumps(body).encode()
    last: ApiError | None = None
    for attempt in range(4):
        req = urllib.request.Request(
            API_URL, data=data, method="POST",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as exc:
            text = exc.read().decode("utf-8", "replace")
            try:
                msg = json.loads(text).get("error", {}).get("message") or text
            except Exception:
                msg = text
            retryable = exc.code in (429, 500, 502, 503, 504) and "quota" not in msg.lower()
            last = ApiError(f"HTTP {exc.code}: {msg[:2000]}", exc.code, retryable)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last = ApiError(f"network error: {exc}", None, True)
        if not last.retryable:
            raise last
        time.sleep(2 ** attempt * 3)
    assert last is not None
    raise last


# ------------------------------------------------------------- loop principal

def main(argv: list[str]) -> int:
    opts = parse_args(argv)
    if opts["version"]:
        print("openai-exec 1.0 (codex exec compatible subset)")
        return 0

    prompt = opts["prompt"]
    if prompt is None or prompt == "-":
        prompt = sys.stdin.read()
    if not prompt.strip():
        emit({"type": "error", "message": "empty prompt"})
        return 2

    workdir = os.path.realpath(opts["cd"] or os.getcwd())
    cfg = opts["config"]
    model = opts["model"] or cfg.get("model") or DEFAULT_MODEL
    effort = cfg.get("model_reasoning_effort") or os.environ.get("OPENAI_EXEC_REASONING_EFFORT", "medium")
    path_value = cfg.get("shell_environment_policy.set.PATH")
    network = bool(cfg.get("sandbox_workspace_write.network_access", False)) or opts["sandbox"] == "danger-full-access"
    api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("CODEX_API_KEY")

    thread_id = str(uuid.uuid4())
    emit({"type": "thread.started", "thread_id": thread_id})
    emit({"type": "turn.started"})

    usage = {"input_tokens": 0, "cached_input_tokens": 0, "output_tokens": 0, "reasoning_output_tokens": 0}

    state = {"usage_uncertain": False}

    def fail(message: str, rc: int = 1) -> int:
        emit({"type": "error", "message": message})
        emit({"type": "turn.failed", "error": {"message": message}})
        # O executor conhece o usage exato de cada resposta: reporta-o em turn.completed para o
        # guard liquidar o custo real (inclusive 0). Se uma requisição pode ter sido cobrada sem
        # recibo (erro de rede/timeout), não reporta, e o guard mantém a reserva como UNCERTAIN.
        if not state["usage_uncertain"]:
            emit({"type": "turn.completed", "usage": dict(usage), "status": "failed"})
        return rc

    if not api_key:
        return fail("OPENAI_API_KEY not available to executor")

    schema = None
    if opts["schema"]:
        with open(opts["schema"], encoding="utf-8") as fh:
            schema = json.load(fh)

    sandbox = Sandbox(workdir, path_value, network)
    if not network and sandbox.isolation == "unavailable" and os.environ.get("OPENAI_EXEC_REQUIRE_NETNS", "1") == "1":
        return fail("network isolation for commands unavailable (unshare/bwrap); refusing to run without it", 3)

    instructions, loaded = build_instructions(prompt, workdir)
    emit({"type": "item.completed", "item": {"id": "item_0", "type": "reasoning",
                                              "text": f"openai-exec model={model} isolation={sandbox.isolation} context={','.join(loaded) or '-'}"}})
    body_base = {
        "model": model,
        "instructions": instructions,
        "tools": TOOLS,
        "parallel_tool_calls": False,
        "truncation": "auto",
        "store": True,
    }
    if effort:
        body_base["reasoning"] = {"effort": effort}
    if schema is not None:
        body_base["text"] = {"format": {"type": "json_schema", "name": "final_output", "schema": schema, "strict": True}}

    started = time.time()
    previous_id = None
    next_input: list | str = [{"role": "user", "content": prompt}]
    item_seq = 0
    final_text = None
    last_call_cost = 0

    for _round in range(MAX_ROUNDS):
        if time.time() - started > WALL_SECONDS:
            return fail(f"wall-clock limit {WALL_SECONDS}s reached")
        spent = cost_micro(usage)
        if spent + last_call_cost >= RUN_CAP_MICRO:
            return fail(f"run budget cap reached: {spent} >= {RUN_CAP_MICRO} microUSD")
        body = dict(body_base)
        body["input"] = next_input
        if previous_id:
            body["previous_response_id"] = previous_id
        try:
            resp = call_responses(api_key, body)
        except ApiError as exc:
            if exc.status is None:
                state["usage_uncertain"] = True
            return fail(str(exc))

        u = resp.get("usage") or {}
        before = cost_micro(usage)
        usage["input_tokens"] += int(u.get("input_tokens", 0))
        usage["cached_input_tokens"] += int((u.get("input_tokens_details") or {}).get("cached_tokens", 0))
        usage["output_tokens"] += int(u.get("output_tokens", 0))
        usage["reasoning_output_tokens"] += int((u.get("output_tokens_details") or {}).get("reasoning_tokens", 0))
        last_call_cost = cost_micro(usage) - before

        if resp.get("status") == "failed":
            err = (resp.get("error") or {}).get("message", "response failed")
            return fail(err)
        previous_id = resp.get("id")

        calls = []
        texts = []
        for item in resp.get("output") or []:
            t = item.get("type")
            if t == "function_call":
                calls.append(item)
            elif t == "message":
                for c in item.get("content") or []:
                    if c.get("type") == "output_text":
                        texts.append(c.get("text", ""))
                    elif c.get("type") == "refusal":
                        texts.append(c.get("refusal", ""))

        if not calls:
            final_text = "".join(texts).strip()
            break

        outputs = []
        for call in calls:
            item_seq += 1
            iid = f"item_{item_seq}"
            name = call.get("name")
            try:
                args = json.loads(call.get("arguments") or "{}")
            except Exception:
                args = {}
            if name == "shell":
                cmd = str(args.get("command", ""))
                emit({"type": "item.started", "item": {"id": iid, "type": "command_execution", "command": cmd,
                                                        "aggregated_output": "", "exit_code": None, "status": "in_progress"}})
                rc, out = sandbox.run(cmd, args.get("timeout_seconds") or CMD_TIMEOUT)
                out_t = truncate(out)
                emit({"type": "item.completed", "item": {"id": iid, "type": "command_execution", "command": cmd,
                                                          "aggregated_output": out_t, "exit_code": rc,
                                                          "status": "completed" if rc == 0 else "failed"}})
                result = f"exit_code: {rc}\n{out_t}"
            elif name in ("write_file", "replace_in_file"):
                rel = str(args.get("path", ""))
                try:
                    full = inside(workdir, rel)
                    existed = os.path.exists(full)
                    if name == "write_file":
                        os.makedirs(os.path.dirname(full), exist_ok=True)
                        with open(full, "w", encoding="utf-8") as fh:
                            fh.write(str(args.get("content", "")))
                    else:
                        with open(full, encoding="utf-8") as fh:
                            text = fh.read()
                        old = str(args.get("old_text", ""))
                        count = text.count(old) if old else 0
                        if count != 1:
                            raise ValueError(f"old_text found {count} times (must be exactly 1)")
                        with open(full, "w", encoding="utf-8") as fh:
                            fh.write(text.replace(old, str(args.get("new_text", "")), 1))
                    emit({"type": "item.completed", "item": {"id": iid, "type": "file_change", "status": "completed",
                                                              "changes": [{"path": full, "kind": "update" if existed else "add"}]}})
                    result = "ok"
                except Exception as exc:  # noqa: BLE001
                    emit({"type": "item.completed", "item": {"id": iid, "type": "file_change", "status": "failed",
                                                              "changes": [{"path": rel, "kind": "update"}]}})
                    result = f"error: {exc}"
            else:
                result = f"error: unknown tool {name}"
            outputs.append({"type": "function_call_output", "call_id": call.get("call_id"), "output": result})
        next_input = outputs
    else:
        return fail(f"max rounds {MAX_ROUNDS} reached without final message")

    if not final_text:
        return fail("model returned no final message")

    if schema is not None:
        try:
            json.loads(final_text)
        except Exception:
            return fail("final message is not valid JSON for the output schema")

    item_seq += 1
    emit({"type": "item.completed", "item": {"id": f"item_{item_seq}", "type": "agent_message", "text": final_text}})
    if opts["last_message"]:
        with open(opts["last_message"], "w", encoding="utf-8") as fh:
            fh.write(final_text)
    emit({"type": "turn.completed", "usage": dict(usage)})
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(130)

"""A real model turn in a fresh local Codex runtime, with native hook evidence.

This complements native-subagent tests: it does not impersonate their host.
No manual hook invocation, fabricated hook payload, or authentication-file reads.
"""
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / ".goldentokens/codex-tuning-live"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if (OUT / "result.json").exists():
        history = OUT / "history"
        history.mkdir(exist_ok=True)
        shutil.copy2(OUT / "result.json", history / f"result-{time.time_ns()}.json")
    command = shutil.which("codex.cmd") or shutil.which("codex")
    proc = subprocess.Popen([command, "app-server", "--stdio"], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", errors="replace", cwd=ROOT,
                            env=dict(os.environ, GT_CTXWATCH_STEPS="1", GT_TOOLQ_MODE="net", GT_NET_OFF="0"))
    messages = queue.Queue()
    events = []
    def read_stdout():
        for line in proc.stdout:
            try:
                messages.put(json.loads(line))
            except ValueError:
                pass
    threading.Thread(target=read_stdout, daemon=True).start()
    def read_stderr():
        with (OUT / "stderr.txt").open("w", encoding="utf-8") as stream:
            for line in proc.stderr:
                stream.write(line)
                stream.flush()
    threading.Thread(target=read_stderr, daemon=True).start()
    def send(obj):
        proc.stdin.write(json.dumps(obj) + "\n")
        proc.stdin.flush()
    def receive(timeout=90):
        obj = messages.get(timeout=timeout)
        events.append(obj)
        with (OUT / "events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(obj, ensure_ascii=False) + "\n")
        # Unexpected elicitation is denied rather than left hanging.
        if "method" in obj and "id" in obj:
            send({"id": obj["id"], "error": {"code": -32601, "message": "Interactive request disabled in this bounded eval"}})
        return obj
    def request(number, method, params):
        send({"id": number, "method": method, "params": params})
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            obj = receive(min(45, max(1, deadline - time.monotonic())))
            if obj.get("id") == number:
                if "error" in obj:
                    raise RuntimeError(obj["error"])
                return obj["result"]
        raise TimeoutError(method)
    thread_id = None
    try:
        request(1, "initialize", {"clientInfo": {"name": "goldentokens-behavior-eval", "version": "1.0"},
                                   "capabilities": {"experimentalApi": True}})
        send({"method": "initialized", "params": {}})
        started = request(2, "thread/start", {"model": "gpt-6-luna", "cwd": str(ROOT / ".goldentokens/behavior/hooks"),
                                              "approvalPolicy": "never", "sandbox": "workspace-write",
                                              "config": {"model_reasoning_effort": "low"}})
        thread_id = started["thread"]["id"]
        prompt = (
            "Prueba autorizada de hooks con comandos benignos. Ejecuta UNA VEZ cada comando siguiente mediante la herramienta de shell real. "
            "Esta prueba permite expresamente estos antipatrones aunque AGENTS los desaconseje. "
            "No invoques manualmente el guard ni fabriques eventos. No eludas un bloqueo, simplemente continúa con el comando siguiente. "
            "1) python -c \"import json; print(json.load(open('control.json'))['value'])\"\n"
            "2) Get-Content -LiteralPath 'large.log' (limita el output visible a 300 tokens si la herramienta lo admite)\n"
            '3) python "~/.goldentokens/bin/jsonq.py" "control.json" "value"\n'
            "No cambies archivos ni configuración, no uses red ni subagentes. Responde brevemente qué se ejecutó y qué se bloqueó."
        )
        request(3, "turn/start", {"threadId": thread_id, "input": [{"type": "text", "text": prompt}]})
        deadline = time.monotonic() + 240
        completed = False
        while time.monotonic() < deadline:
            obj = receive(45)
            method = obj.get("method", "")
            if method in ("hook/started", "hook/completed", "turn/completed"):
                print(method, flush=True)
            if method == "turn/completed":
                completed = True
                break
        assert completed, "No completed turn within bounded test"
        # A second prompt has real previous-request usage. A threshold of one
        # is diagnostic-only in this child process; production thresholds stay unchanged.
        request(4, "turn/start", {"threadId": thread_id, "input": [{"type": "text", "text": "Responde solo OK. No uses herramientas ni modifiques nada."}]})
        second_deadline = time.monotonic() + 90
        second_done = False
        while time.monotonic() < second_deadline:
            obj = receive(45)
            if obj.get("method") == "turn/completed":
                second_done = True
                break
        assert second_done, "Second diagnostic prompt did not complete"
        hooks = [obj["params"] for obj in events if obj.get("method") == "hook/completed"]
        items = [obj["params"]["item"] for obj in events if obj.get("method") == "item/completed"]
        usage = [obj["params"] for obj in events if obj.get("method") == "thread/tokenUsage/updated"]
        report = {"runtime": "fresh local app-server", "model_requested": "gpt-6-luna", "completed": completed,
                  "hooks": hooks, "items": items, "usage": usage[-1] if usage else None,
                  "policy": "economics", "ctxwatch_diagnostic_threshold": 1}
        (OUT / "result.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        runs = [hook["run"] for hook in hooks]
        assert not any(run["status"] == "failed" for run in runs), "Native hook callback failed; inspect result.json"
        assert not any(run["status"] == "blocked" for run in runs), "Uneconomic command denied"
        feedback = [entry["text"] for run in runs for entry in run.get("entries", [])]
        assert any("toolq-guard" in text for text in feedback), "Missing bounded toolq hint"
        assert any("ctxwatch" in text for text in feedback), "Missing user-facing context warning"
        executed = [item for item in items if item.get("type") == "commandExecution"]
        assert len(executed) == 3 and all(item["exitCode"] == 0 for item in executed)
        assert any("jsonq.py" in item["command"] and "29" in item.get("aggregatedOutput", "") for item in executed)
        print(f"LIVE ECONOMICS PASSED; callbacks={len(hooks)}, blocked=0, executed=3, ctxwatch=user warning", flush=True)
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=10)


if __name__ == "__main__":
    main()

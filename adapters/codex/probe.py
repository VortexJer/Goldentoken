"""Ask the real local Codex app-server about hooks and skill discovery; no model calls."""
import json
import importlib.util
import os
from pathlib import Path
import queue
import shutil
import subprocess
import threading


def main():
    command = shutil.which("codex.cmd") or shutil.which("codex")
    if not command:
        raise RuntimeError("Codex CLI no encontrado")
    proc = subprocess.Popen([command, "app-server", "--stdio"], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", errors="replace")
    messages = queue.Queue()
    def reader():
        for line in proc.stdout:
            try:
                messages.put(json.loads(line))
            except ValueError:
                pass
    threading.Thread(target=reader, daemon=True).start()
    # Drain stderr so diagnostic output cannot block the server.
    threading.Thread(target=lambda: list(proc.stderr), daemon=True).start()
    def send(obj):
        proc.stdin.write(json.dumps(obj) + "\n")
        proc.stdin.flush()
    def request(number, method, params):
        send({"id": number, "method": method, "params": params})
        while True:
            response = messages.get(timeout=45)
            if response.get("id") == number:
                if "error" in response:
                    raise RuntimeError(response["error"])
                return response["result"]
    try:
        init = request(1, "initialize", {"clientInfo": {"name": "goldentokens-probe", "version": "1.0"},
                                          "capabilities": {"experimentalApi": True}})
        send({"method": "initialized", "params": {}})
        cwd = str(Path(__file__).resolve().parents[2])
        hooks = request(2, "hooks/list", {"cwds": [cwd]})
        skills = request(3, "skills/list", {"cwds": [cwd], "forceReload": True})
        own_hooks = [h for entry in hooks["data"] for h in entry["hooks"] if h.get("statusMessage") == "goldentokens:codex"]
        own_skills = [s for entry in skills["data"] for s in entry["skills"] if s.get("name") == "goldentokens"]
        report = {"server": init, "hooks": own_hooks, "skill": own_skills,
                  "hook_errors": [e for entry in hooks["data"] for e in entry["errors"]]}
        assert len(own_hooks) == 3, report
        assert own_skills, report
        assert not report["hook_errors"], report
        home = Path(os.environ.get("GOLDENTOKENS_HOME") or Path.home() / ".goldentokens")
        manifest = json.loads((home / "codex-install.json").read_text(encoding="utf-8"))
        spec = importlib.util.spec_from_file_location("gt_install_probe", Path(__file__).with_name("install.py"))
        installer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(installer)
        assert installer.snapshot_claude() == manifest["claude_before"], "Claude cambió desde la instalación"
        import hashlib
        hashes = manifest.get("cli_hashes") or {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (Path(cwd) / "bin").glob("*.py")}
        assert all(hashlib.sha256((home / "bin" / name).read_bytes()).hexdigest() == digest for name, digest in hashes.items())
        report["claude_unchanged"] = True
        report["installed_python_files_verified"] = len(hashes)
        path = Path(__file__).with_name("runtime-verification.json")
        path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print("CODEX DISCOVERY PASSED")
        for h in own_hooks:
            print(h["eventName"], h["trustStatus"], h["sourcePath"])
        for s in own_skills:
            print("skill:", s["name"], s["path"])
    finally:
        proc.terminate()
        proc.wait(timeout=10)


if __name__ == "__main__":
    main()

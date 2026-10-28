"""Executable integration checks: isolated install, real shells and hook handlers."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("codex_install", ROOT / "adapters/codex/install.py")
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


def run(args, **kw):
    p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)
    assert p.returncode == 0, (args, p.returncode, p.stdout, p.stderr)
    return p.stdout


def main():
    original = installer.snapshot_claude()
    with tempfile.TemporaryDirectory(prefix="goldentokens codex ") as tmp:
        base = Path(tmp).resolve()
        home, codex, skills = base / "neutral home", base / "codex home", base / "skills"
        codex.mkdir()
        (codex / "AGENTS.md").write_text("Instrucción anterior.\n", encoding="utf-8")
        (codex / "hooks.json").write_text(json.dumps({"hooks": {"PreToolUse": [
            {"matcher": "Bash", "hooks": [{"type": "command", "command": "echo existing"}]}]}}))
        installer.install(home, codex, skills, "medium")
        installer.install(home, codex, skills, "medium")
        agents = (codex / "AGENTS.md").read_text(encoding="utf-8")
        assert "Instrucción anterior." in agents and agents.count(installer.BEGIN) == 1
        hooks = json.loads((codex / "hooks.json").read_text(encoding="utf-8"))["hooks"]
        assert len(hooks["PreToolUse"]) == 2
        if os.name == "nt":
            registered = hooks["PreToolUse"][-1]["hooks"][0]["commandWindows"]
            probe = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                                "tool_input": {"command": 'python -c "import json; print(json.load(open(\'x.json\')))"'}})
            for shell in (["powershell", "-NoProfile", "-Command", registered],
                          "cmd.exe /d /s /c " + registered):
                output = run(shell, input=probe)
                assert output.strip(), (shell, "empty hook stdout", probe)
                assert output.lstrip().startswith("{"), (shell, repr(output))
                result = json.loads(output)["hookSpecificOutput"]
                assert result.get("permissionDecision") != "deny" and "additionalContext" in result, output
            print("PASS comando Windows registrado, ejecutado mediante PowerShell y cmd")
        fixture = base / "large input.json"
        fixture.write_text(json.dumps({"answer": 42, "rows": [{"id": n} for n in range(10000)]}), encoding="utf-8")
        bin_dir = home / "bin"
        env = dict(os.environ, GOLDENTOKENS_HOME=str(home))
        assert run([sys.executable, str(bin_dir / "jsonq.py"), str(fixture), "answer"], env=env).strip() == "42"
        assert run([sys.executable, str(bin_dir / "jsonq.py"), str(fixture), "rows[42].id"], env=env).strip() == "42"
        assert run([sys.executable, str(bin_dir / "jsonq.py"), str(fixture), "rows.42.id"], env=env).strip() == "42"
        handoff_path = run([sys.executable, str(bin_dir / "handoff.py"), "path", "--global"], env=env).strip()
        assert Path(handoff_path).parent == home, (handoff_path, str(home))
        if os.name == "nt":
            escaped = lambda p: str(p).replace("'", "''")
            cmd = f"& '{escaped(bin_dir / 'jsonq.cmd')}' '{escaped(fixture)}' answer"
            assert run(["powershell", "-NoProfile", "-Command", cmd]).strip() == "42"
            print("PASS PowerShell .cmd con espacios")
        bash = Path("C:/Program Files/Git/bin/bash.exe") if os.name == "nt" else Path(shutil.which("bash") or "/bin/bash")
        assert bash.is_file(), "Git Bash requerido para esta verificación"
        import shlex
        cmd = f'{shlex.quote((bin_dir / "jsonq").as_posix())} {shlex.quote(fixture.as_posix())} answer'
        assert run([str(bash), "--noprofile", "--norc", "-c", cmd]).strip() == "42"
        print("PASS Git Bash shim con espacios")
        for tool in bin_dir.glob("*.py"):
            if not tool.name.startswith("_"):
                run([sys.executable, str(tool), "--help"], env=env)
        print("PASS --help de todas las CLIs instaladas")

        def hook(command=None, name="Bash", args=None, event="PreToolUse", response=None, tier="medium", turn=None):
            manifest = home / "codex-install.json"
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["tier"] = tier
            manifest.write_text(json.dumps(data), encoding="utf-8")
            payload = {"hook_event_name": event, "tool_name": name, "cwd": str(base), "session_id": "integration",
                       "tool_input": args if args is not None else {"command": command}, "tool_response": response}
            if turn:
                payload["turn_id"] = turn
            out = run([sys.executable, str(home / "codex-hook.py")], input=json.dumps(payload), cwd=base)
            return json.loads(out) if out.strip() else {}

        def denied(result):
            return result.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"

        hint = hook('python -c "import json; print(json.load(open(\'x.json\')))"')
        assert not denied(hint) and "additionalContext" in hint["hookSpecificOutput"]
        assert not denied(hook(f'python "{bin_dir / "jsonq.py"}" "{fixture}" answer'))
        assert denied(hook('ship push --yes'))
        assert denied(hook('python "C:/path with spaces/ship.py" push --yes'))
        assert denied(hook('ship commit --yes', tier="safe"))
        assert not denied(hook('ship status'))
        assert denied(hook('head file.txt'))
        assert not denied(hook('head file.txt', args={"command": "head file.txt", "shell": "bash"}))
        assert not denied(hook('python -c "import json"', tier="safe"))
        large = base / "huge.txt"
        large.write_text("line\n" * 50000)
        assert not denied(hook(name="Read", args={"file_path": str(large)}))  # Unknown context: no cost claim.
        assert not denied(hook(name="Read", args={"file_path": str(large), "limit": 5}))
        small = base / "small.txt"
        small.write_text("hello")
        assert not denied(hook(f'Get-Content -LiteralPath "{small}"'))
        assert not denied(hook(f'Get-Content -LiteralPath "{small}"'))
        assert not denied(hook(f'Get-Content -LiteralPath "{small}"', turn="independent-agent-turn"))
        assert not denied(hook(f'Get-Content -LiteralPath "{small}"', turn="independent-agent-turn"))
        small.write_text("changed")
        assert not denied(hook(f'Get-Content -LiteralPath "{small}"'))
        post = hook(event="PostToolUse", response={"output": "x" * 9000, "exit_code": 0})
        assert "additionalContext" in post["hookSpecificOutput"]
        from PIL import Image
        image = base / "large image.png"
        Image.new("RGB", (1920, 1080), "orange").save(image)
        assert not denied(hook(name="view_image", args={"path": str(image)}))
        assert denied(hook(name="view_image", args={"path": str(image)}, tier="dangerous"))
        derived = base / ".imgout/large image.codex.png"
        assert Image.open(derived).size == (768, 432)
        assert not denied(hook(name="view_image", args={"path": str(derived)}, tier="dangerous"))
        print("PASS hooks: niveles, shell, toolq, bigread, deduplicación, output e imagen")
        saved = base / "complete log.txt"
        result = subprocess.run([sys.executable, str(bin_dir / "runq.py"), "--save", str(saved), "--",
                                 sys.executable, "-c", "print(chr(10).join('INFO '+str(i) for i in range(40))); print('ERROR sentinel'); raise SystemExit(7)"],
                                capture_output=True, text=True, env=env)
        assert result.returncode == 7 and "ERROR sentinel" in result.stdout and "ERROR sentinel" in saved.read_text()
        neutral_log = home / "goldentokens-savings.jsonl"
        assert neutral_log.exists(), "Los guards deben registrar fuera de .claude"
        assert all(json.loads(line)["measurement"] == "heuristic_not_provider_usage"
                   for line in neutral_log.read_text(encoding="utf-8").splitlines())
        final_claude = installer.snapshot_claude()
        changed_claude = sorted(key for key in set(original) | set(final_claude) if original.get(key) != final_claude.get(key))
        assert not changed_claude, changed_claude
    print("CODEX CHECKS PASSED")


if __name__ == "__main__":
    main()

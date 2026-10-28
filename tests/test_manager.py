"""Real isolated installs exercising the public unified terminal entry point."""
import importlib.util
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main():
    with tempfile.TemporaryDirectory(prefix="goldentokens unified ") as temporary:
        base = Path(temporary).resolve()
        claude = base / "claude home"
        neutral = base / "neutral home"
        codex_home = base / "codex config"
        skills = base / "skills"
        registry = base / "registry.json"
        env = dict(os.environ, CLAUDE_CONFIG_DIR=str(claude), GOLDENTOKENS_HOME=str(neutral),
                   CODEX_HOME=str(codex_home), GOLDENTOKENS_REGISTRY=str(registry), GOLDENTOKENS_NO_PATH="1")
        def command(*args, expected=0):
            proc = subprocess.run([sys.executable, str(ROOT / "goldentoken.py"), *args],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
            assert proc.returncode == expected, (args, proc.returncode, proc.stdout, proc.stderr)
            return proc.stdout
        claude.mkdir()
        settings = {"theme": "dark", "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "echo foreign-claude"}]}]}}
        (claude / "settings.json").write_text(json.dumps(settings))
        (claude / "CLAUDE.md").write_text("Foreign Claude guidance.\n")
        command("--medium", "--agent", "claude")
        assert read(claude / "goldentokens-install.json")["tier"] == "medium"
        spec = importlib.util.spec_from_file_location("gt_codex_test_manager", ROOT / "adapters/codex/install.py")
        installer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(installer)
        installs = []
        for home, config, skill_root in ((neutral, codex_home, skills), (base / "second neutral", base / "second config", base / "second skills")):
            config.mkdir(parents=True)
            (config / "AGENTS.md").write_text("Foreign Codex guidance.\n")
            (config / "hooks.json").write_text(json.dumps({"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "echo foreign-codex"}]}]}}))
            manifest = installer.install(home, config, skill_root, "medium")
            installs.append((home, config, skill_root))
            state = read(registry)
            state["installations"].append({"agent": "codex", "home": str(home), "codex_home": str(config), "skills_root": str(skill_root)})
            registry.write_text(json.dumps(state))
            (home / "bin/foreign.txt").write_text("keep")
            (skill_root / "goldentokens/foreign.txt").write_text("keep")
        listing = command("--list")
        assert listing.count("codex:") == 2 and listing.count("claude:") == 1, listing
        for flag, tier in (("--safe", "safe"), ("--dangerous", "dangerous"), ("--medium", "medium")):
            result = command(flag)
            assert "3 instalación(es)" in result and "[ERROR]" not in result
            assert read(claude / "goldentokens-install.json")["tier"] == tier
            for home, config, _ in installs:
                assert read(home / "codex-install.json")["tier"] == tier
                assert "foreign-codex" in (config / "hooks.json").read_text()
            assert "foreign-claude" in (claude / "settings.json").read_text()
        # A selector still applies to every installed instance of that agent.
        command("--safe", "--agent", "codex")
        assert read(claude / "goldentokens-install.json")["tier"] == "medium"
        assert all(read(home / "codex-install.json")["tier"] == "safe" for home, _, _ in installs)
        # Hooks-only must not reinstall user CLIs, skill, guidance or shell PATH.
        protected = [claude / "CLAUDE.md", claude / "bin/jsonq.py", claude / "skills/goldentokens/SKILL.md"]
        for home, config, skill_root in installs:
            protected.extend([home / "bin/jsonq.py", skill_root / "goldentokens/SKILL.md", config / "AGENTS.md"])
        before_hooks = {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in protected}
        command("--hooks-only")
        assert before_hooks == {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in protected}
        assert read(claude / "goldentokens-install.json")["tier"] == "medium"
        assert (claude / "goldentokens/hooks/ctxwatch.py").is_file()
        assert (claude / "goldentokens/bin/img.py").is_file()
        assert (claude / "goldentokens/bin/_gtpaths.py").is_file()
        assert all(read(home / "codex-install.json")["tier"] == "safe" for home, _, _ in installs)
        for home, config, _ in installs:
            assert "UserPromptSubmit" in read(config / "hooks.json")["hooks"]
        for home, number in ((claude, 5), (installs[0][0], 7), (installs[1][0], 11)):
            (home / "goldentokens-savings.jsonl").write_text(json.dumps({"tool": "test", "saved": number}) + "\n")
        statistics = command("--stats")
        assert "~23 tokens" in statistics and "(3 instalaciones)" in statistics, statistics
        assert "~18 tokens" in command("--stats", "--agent", "codex")
        with (claude / "goldentokens-savings.jsonl").open("a") as stream:
            stream.write(json.dumps({"tool": "deny", "saved": 99, "net": -20}) + "\n")
        with (neutral / "goldentokens-savings.jsonl").open("a") as stream:
            stream.write(json.dumps({"tool": "deny", "saved": 99, "net": 8, "net_model": "codex_input_token_equivalents_v1"}) + "\n")
        separated = command("--stats")
        assert "~23 tokens" in separated and "claude_tuning_units_v1" in separated and "codex_input_token_equivalents_v1" in separated
        assert "-20 unidades" in separated and "+8 unidades" in separated
        # Exercise uninstall compatibility with an older manifest too.
        old_path = installs[1][0] / "codex-install.json"
        older = read(old_path)
        older.pop("owned_files")
        old_path.write_text(json.dumps(older))
        command("--uninstall", "--agent", "codex")
        for home, config, skill_root in installs:
            assert not (home / "codex-install.json").exists()
            assert not (home / "bin/jsonq.py").exists()
            assert (home / "bin/foreign.txt").read_text() == "keep"
            assert (home / "goldentokens-savings.jsonl").exists()
            assert (skill_root / "goldentokens/foreign.txt").exists()
            assert "Foreign Codex guidance." in (config / "AGENTS.md").read_text()
            assert "goldentokens:codex:begin" not in (config / "AGENTS.md").read_text()
            assert "foreign-codex" in (config / "hooks.json").read_text()
            assert "goldentokens:codex" not in (config / "hooks.json").read_text()
        assert "claude:" in command("--list") and "codex:" not in command("--list")
        command("--uninstall")
        assert not (claude / "goldentokens-install.json").exists()
        assert not (claude / "goldentokens/hooks/ctxwatch.py").exists()
        assert not (claude / "goldentokens/bin/img.py").exists()
        assert "Foreign Claude guidance." in (claude / "CLAUDE.md").read_text()
        assert "foreign-claude" in (claude / "settings.json").read_text()
        assert "No hay instalaciones" in command("--list")
        assert "0 instalación(es)" in command("--uninstall")
    print("UNIFIED MANAGER CHECKS PASSED")


if __name__ == "__main__":
    main()

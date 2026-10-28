"""Codex-specific economics and hook behavior, with isolated files/processes."""
import datetime
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def main():
    economics = module("codex_economics_test", ROOT / "adapters/codex/economics.py")
    installer = module("codex_economics_installer", ROOT / "adapters/codex/install.py")
    with tempfile.TemporaryDirectory(prefix="codex economics ") as directory:
        base = Path(directory).resolve()
        transcript = base / "rollout.jsonl"
        def write_usage(size=20000, window=100000, extra=()):
            timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
            records = [{"type": "session_meta", "timestamp": timestamp, "payload": {"id": "test"}},
                       {"type": "event_msg", "timestamp": timestamp, "payload": {"type": "token_count", "info": {
                           "model_context_window": window, "total_token_usage": {"input_tokens": 900000},
                           "last_token_usage": {"input_tokens": size, "cached_input_tokens": size - 100}}}},
                       {"type": "token_usage_record", "timestamp": timestamp, "payload": {
                           "usage": {"input_tokens": size, "cached_input_tokens": size - 100},
                           "thread_token_usage": {"input_tokens": 900000}}}, *extra]
            transcript.write_text("\n".join(json.dumps(record) for record in records), encoding="utf-8")
        write_usage()
        payload = {"transcript_path": str(transcript), "session_id": "parent", "agent_id": "A"}
        assert economics.context_tokens(payload) == 20000  # Cached subset isn't added twice.
        assert economics.sample_context(payload)["model_context_window"] == 100000
        assert economics.context_tokens({}) is None
        with patch.dict(os.environ, {"GT_CODEX_REUSE_TURNS": "0", "GT_CODEX_NET_MARGIN": "1.5", "GT_CODEX_DENY_OUTPUT_TOKENS": "512", "GT_NET_OFF": "0", "GT_NET_K": "999"}):
            assert economics.factor() == 1.0 and economics.turn_cost(20000) == 20512
            assert not economics.worth(100000, 50000, 3000)
            assert not economics.worth(100000, None, 3000)
            assert economics.worth(100000, 1000, 3000)
            assert economics.net_units(12000, 50000) < 0
        assert economics.agent_key(payload) != economics.agent_key(dict(payload, agent_id="B"))
        assert economics.agent_key({"session_id": "p", "turn_id": "a"}) != economics.agent_key({"session_id": "p", "turn_id": "b"})
        assert economics.compacted_since(payload, time.time() - 1) is False
        assert economics.compacted_since({"session_id": "p", "transcript_path": str(transcript)}, time.time() - 1) is True
        future = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=2)).isoformat()
        write_usage(extra=[{"type": "compacted", "timestamp": future, "payload": {}}])
        assert economics.compacted_since(payload, time.time() - 1) is True
        assert economics.compacted_since({}, time.time()) is True
        home = base / "neutral"
        installer.install(home, base / "config", base / "skills", "medium")
        env = {key: value for key, value in os.environ.items() if not key.startswith(("GT_NET_", "GT_CODEX_", "GT_TOOLQ_", "GT_CTXWATCH_"))}
        def hook(command=None, event="PreToolUse", tool="Bash", args=None, response=None, agent="A", extra_env=None):
            data = dict(payload, hook_event_name=event, tool_name=tool, agent_id=agent,
                        cwd=str(base), tool_input=args or {"command": command}, tool_response=response)
            result = subprocess.run([sys.executable, str(home / "codex-hook.py")], input=json.dumps(data),
                                    capture_output=True, text=True, encoding="utf-8", env=dict(env, **(extra_env or {})), cwd=base)
            assert result.returncode == 0, result.stderr
            return json.loads(result.stdout) if result.stdout.strip() else {}
        def denied(value):
            return value.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"
        write_usage(50000)
        command = 'python -c "import json; print(json.load(open(\'data.json\')))"'
        for index in range(4):
            value = hook(command)
            assert not denied(value)
            assert ("additionalContext" in value.get("hookSpecificOutput", {})) == (index < 3)
        assert "additionalContext" in hook(command, agent="B")["hookSpecificOutput"]
        assert denied(hook(command, extra_env={"GT_TOOLQ_MODE": "deny"}))
        large = base / "large.txt"
        large.write_text("x" * 300000)
        assert not denied(hook(tool="Read", args={"file_path": str(large)}))
        write_usage(1000)
        assert denied(hook(tool="Read", args={"file_path": str(large)}))
        assert not denied(hook(tool="Read", args={"file_path": str(large), "limit": 20}))
        assert not denied(hook(args={"command": f'Get-Content -LiteralPath "{large}"', "max_output_tokens": 300}))
        from PIL import Image
        image = base / "large.png"
        Image.new("RGB", (2400, 1600), "white").save(image)
        assert not denied(hook(tool="Read", args={"file_path": str(image)}))
        assert not denied(hook(tool="Read", args={"file_path": str(image)}))
        duplicate = base / "duplicate.txt"
        duplicate.write_text("a" * 20000)
        assert not denied(hook(tool="Read", args={"file_path": str(duplicate)}))
        assert denied(hook(tool="Read", args={"file_path": str(duplicate)}))
        assert not denied(hook(tool="Read", args={"file_path": str(duplicate)}, agent="C"))
        after_read = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=2)).isoformat()
        write_usage(1000, extra=[{"type": "compacted", "timestamp": after_read, "payload": {}}])
        assert not denied(hook(tool="Read", args={"file_path": str(duplicate)}))
        for index in range(4):
            value = hook(event="PostToolUse", response={"output": "x" * 9000})
            assert bool(value) == (index < 3)
        assert not hook(event="PostToolUse", tool="Read", response="x" * 9000)
        assert not hook(event="PostToolUse", tool="apply_patch", response="x" * 9000)
        write_usage(60000)
        first = hook(event="UserPromptSubmit")
        assert set(first) == {"systemMessage"} and "60%" in first["systemMessage"]
        assert not hook(event="UserPromptSubmit")
        write_usage(80000)
        assert set(hook(event="UserPromptSubmit")) == {"systemMessage"}
        write_usage(20000)
        assert not hook(event="UserPromptSubmit")
        write_usage(60000)
        assert "systemMessage" in hook(event="UserPromptSubmit")
        assert not hook(event="UserPromptSubmit", extra_env={"GT_CTXWATCH_OFF": "1"})
        sys.path.insert(0, str(ROOT / "bin"))
        logger = module("codex_net_logger", ROOT / "bin/_savings.py")
        logger.LOG = str(base / "negative-net.jsonl")
        logger.log("test", 100, net_units=-20.2)
        logger.log("legacy", 100)
        logger.log("unpriced", 100, net_units=float("-inf"))
        logged = [json.loads(line) for line in Path(logger.LOG).read_text(encoding="utf-8").splitlines()]
        assert logged[0]["net"] == -20 and logged[0]["net_model"] == "codex_input_token_equivalents_v1"
        assert "net" not in logged[1]
        assert "net" not in logged[2]
    print("CODEX ECONOMICS PASSED")


if __name__ == "__main__":
    main()

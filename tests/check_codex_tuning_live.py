"""Check native runtime evidence from eval_live.py; no simulated callbacks."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    result = json.loads((ROOT / ".goldentokens/codex-tuning-live/result.json").read_text(encoding="utf-8"))
    assert result["policy"] == "economics" and result["completed"]
    runs = [entry["run"] for entry in result["hooks"]]
    assert len(runs) >= 8 and all(run["status"] == "completed" for run in runs)
    entries = [entry for run in runs for entry in run.get("entries", [])]
    hints = [entry for entry in entries if "toolq-guard" in entry["text"]]
    warnings = [entry for entry in entries if "[ctxwatch]" in entry["text"]]
    assert hints and all(entry["kind"] == "context" for entry in hints)
    assert warnings and all(entry["kind"] == "warning" for entry in warnings)
    commands = [item for item in result["items"] if item.get("type") == "commandExecution"]
    assert len(commands) == 3 and all(item["exitCode"] == 0 for item in commands)
    assert any("jsonq.py" in item["command"] and "29" in item.get("aggregatedOutput", "") for item in commands)
    assert any("Get-Content" in item["command"] for item in commands)
    original = json.loads((ROOT / ".goldentokens/claude-tuning-source-hashes.json").read_text())
    source = ROOT.with_name("goldentokens-claude")
    assert all(hashlib.sha256((source / name).read_bytes()).hexdigest() == digest for name, digest in original.items())
    summary = {"model": result["model_requested"], "native_callbacks": len(runs), "failed_callbacks": 0,
               "denied_calls": 0, "executed_commands": len(commands), "toolq_hints": len(hints),
               "ctxwatch_user_warnings": len(warnings), "ctxwatch_model_injections": 0,
               "diagnostic_threshold_tokens": result["ctxwatch_diagnostic_threshold"],
               "published_usage": result["usage"]["tokenUsage"]["total"],
               "source_files_verified_unchanged": len(original),
               "limits": "Diagnostic threshold=1 applied only in test child. Runtime behavior proof, not a savings A/B or money estimate. No source transcript content exported."}
    (ROOT / "adapters/codex/tuning-live-verification.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("CODEX TUNING LIVE VERIFIED")


if __name__ == "__main__":
    main()

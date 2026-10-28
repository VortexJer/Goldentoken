"""Independently check real-agent answers, usage records and native hook events."""
import importlib.util
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / ".goldentokens/behavior"
AGENTS = ("behavior_data", "behavior_visual", "behavior_hooks", "ab_baseline", "ab_adapted", "ab_adapted_v2")


def load_records(path):
    with path.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if isinstance(value, dict):
                yield value


def main():
    spec = importlib.util.spec_from_file_location("gt_usage_collect", ROOT / "bin/toktrack.py")
    toktrack = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(toktrack)
    sessions = Path.home() / ".codex/sessions"
    found = {}
    for path in sessions.rglob("*.jsonl"):
        records = load_records(path)
        meta = next(records, {})
        if meta.get("type") != "session_meta":
            continue
        source = (meta.get("payload") or {}).get("source")
        if not isinstance(source, dict):
            continue
        spawned = (source.get("subagent") or {}).get("thread_spawn") or {}
        name = spawned.get("agent_path", "").rsplit("/", 1)[-1]
        if name not in AGENTS:
            continue
        usage = toktrack.analyze(str(path), "codex")
        usage.pop("file", None)  # Public artifact never needs a session identity.
        call_names = []
        command_sources = []
        for record in load_records(path):
            payload = record.get("payload") or {}
            if record.get("type") == "response_item" and payload.get("type") in ("function_call", "custom_tool_call"):
                call_names.append(payload.get("name"))
                command_sources.append(str(payload.get("arguments", payload.get("input", ""))))
        usage["function_call_count"] = len(call_names)
        usage["exec_command_mentions"] = sum(source.count("tools.exec_command") for source in command_sources)
        usage["view_image_mentions"] = sum(source.count("tools.view_image") for source in command_sources)
        usage["jsonq_mentions"] = sum("jsonq.py" in source for source in command_sources)
        usage["img_mentions"] = sum("img.py" in source for source in command_sources)
        found[name] = usage
        (BASE / (name + "-calls.json")).write_text(json.dumps(command_sources, indent=2, ensure_ascii=False), encoding="utf-8")
    assert set(found) == set(AGENTS), f"Missing agent transcripts: {set(AGENTS) - set(found)}"
    assert all(usage["model"] == "gpt-6-luna" for usage in found.values())
    expected = json.loads((BASE / "answer-key.json").read_text(encoding="utf-8"))
    data_report = (BASE / "data/REPORT.md").read_text(encoding="utf-8")
    assert set(re.findall(r"job-\d{5}", data_report)) == set(expected["failed_eu_ids"])
    assert str(expected["failed_eu_count"]) in data_report
    assert str(expected["failed_eu_max_latency_ms"]) in data_report
    assert all(cause in data_report for cause in expected["log_causes"])
    visual_report = (BASE / "visual/REPORT.md").read_text(encoding="utf-8")
    assert "CONTROL PANEL 73" in visual_report and re.search(r"\b11\b", visual_report)
    ab_expected = {"failed_eu_count": expected["failed_eu_count"],
                   "failed_eu_max_latency_ms": expected["failed_eu_max_latency_ms"],
                   "error_causes": {"database_connection_timeout": 2, "certificate_expired": 1}}
    for variant in ("baseline", "adapted", "adapted-v2"):
        answer = json.loads((BASE / ("ab-" + variant) / "RESULT.json").read_text(encoding="utf-8-sig"))
        assert answer == ab_expected, (variant, answer, ab_expected)
    local = json.loads((BASE / "local-runtime/result.json").read_text(encoding="utf-8"))
    runs = [hook["run"] for hook in local["hooks"]]
    assert not any(run["status"] == "failed" for run in runs), runs
    blocked = [entry["text"] for run in runs if run["status"] == "blocked" for entry in run["entries"]]
    assert any("toolq-guard" in text for text in blocked) and any("bigread-guard" in text for text in blocked)
    commands = [item for item in local["items"] if item.get("type") == "commandExecution"]
    assert len(commands) == 1 and commands[0]["exitCode"] == 0 and "jsonq.py" in commands[0]["command"]
    assert "29" in commands[0].get("aggregatedOutput", "")
    trace = list(load_records(BASE / "native-hook-events.jsonl"))
    assert sum(record.get("decision") == "deny" for record in trace) >= 2
    assert not any(record.get("error") for record in trace)
    baseline, adapted = found["ab_baseline"], found["ab_adapted"]
    corrected = found["ab_adapted_v2"]
    failed_before_fix = sum(event.get("method") == "hook/completed" and
                           event.get("params", {}).get("run", {}).get("status") == "failed"
                           for event in load_records(BASE / "local-runtime/events.jsonl"))
    report = {"method": "Six actual native gpt-6-luna subagents plus fresh-local-runtime model turns. Per-response usage from real transcripts, deduplicated by response_id; cached input is a subset of input.",
              "agents": found, "ab": {"baseline_total": baseline["total"], "adapted_total": adapted["total"],
                                      "adapted_minus_baseline": adapted["total"] - baseline["total"],
                                      "both_answers_correct": True, "samples_per_variant": 1},
              "corrected_retest": {"total": corrected["total"], "baseline_total": baseline["total"],
                                   "change_percent": round(100 * (corrected["total"] - baseline["total"]) / baseline["total"], 2),
                                   "baseline_uncached_input": baseline["input"] - baseline["cache_read"],
                                   "corrected_uncached_input": corrected["input"] - corrected["cache_read"],
                                   "answer_correct": True, "independent_fresh_agent": True},
              "local_hooks": {"blocked_toolq": True, "blocked_bigread": True, "jsonq_value": 29,
                              "failed_callbacks": 0, "completed_callbacks": len(runs)},
              "before_fix_failed_callbacks": failed_before_fix,
              "current_native_session": {"blocking_observed": False, "repeat_report": "Private artifact: hooks-repeat/REPORT.md"},
              "limitations": "Not a statistical savings benchmark or dollar-cost estimate. Native subagents in the already-running session did not invoke local hooks; fresh local app-server did. No isolated vision-token attribution. Setup, controller usage and evaluator work excluded from A/B. Model choices and prompt variants are recorded; one sample per variant."}
    (Path(__file__).with_name("behavior-results.json")).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("BEHAVIOR EVIDENCE VERIFIED")
    print(f"A/B input+output: baseline={baseline['total']} adapted={adapted['total']}; both correct")
    print(f"Corrected fresh agent: input+output={corrected['total']}; answer correct")
    print(f"Real local callbacks={len(runs)}; blocked=2; executed jsonq=1")


if __name__ == "__main__":
    main()

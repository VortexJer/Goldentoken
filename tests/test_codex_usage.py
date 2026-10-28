"""Regression checks for actual Codex usage semantics and JSON queries."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("gt_toktrack", ROOT / "bin/toktrack.py")
toktrack = importlib.util.module_from_spec(spec)
spec.loader.exec_module(toktrack)


def main():
    with tempfile.TemporaryDirectory(prefix="gt usage ") as directory:
        path = Path(directory) / "transcript.jsonl"
        records = [
            {"type": "session_meta", "payload": {}},
            {"type": "turn_context", "payload": {"model": "test-model"}},
            {"type": "token_usage_record", "payload": {"response_id": "a", "turn_id": "t", "usage": {
                "input_tokens": 100, "cached_input_tokens": 60, "output_tokens": 12, "reasoning_output_tokens": 5},
                "thread_token_usage": {"input_tokens": 100, "output_tokens": 12}}},
            {"type": "token_usage_record", "payload": {"response_id": "b", "turn_id": "t", "usage": {
                "input_tokens": 130, "cached_input_tokens": 90, "output_tokens": 8},
                "thread_token_usage": {"input_tokens": 230, "output_tokens": 20}}},
            {"type": "event_msg", "payload": {"type": "token_count", "info": {"total_token_usage": {
                "input_tokens": 230, "cached_input_tokens": 150, "output_tokens": 20}}}},
        ]
        # A duplicate response and cumulative notifications must not double count.
        path.write_text("\n".join(json.dumps(x) for x in records + [records[2]]) + "\n[invalid\n", encoding="utf-8")
        result = toktrack.analyze(str(path))
        assert result["format"] == "codex" and result["requests"] == 2
        assert (result["input"], result["output"], result["cache_read"], result["total"]) == (230, 20, 150, 250)
        assert result["reasoning_output"] == 5 and result["turns"] == 1
        # Older cumulative-only records use the final total, never the sum.
        old = [dict(records[-1]), dict(records[-1])]
        old[-1] = {"type": "event_msg", "payload": {"type": "token_count", "info": {"total_token_usage": {
            "input_tokens": 400, "cached_input_tokens": 250, "output_tokens": 30}}}}
        path.write_text("\n".join(json.dumps(x) for x in old), encoding="utf-8")
        result = toktrack.analyze(str(path), "codex")
        assert result["total"] == 430 and result["cache_read"] == 250
        assert result["measurement"] == "codex_last_cumulative_snapshot"
        path.write_text('{"jobs":[{"state":"failed","region":"eu","latency_ms":42},{"state":"complete","region":"eu","latency_ms":9},{"state":"failed","region":"us","latency_ms":99}]}', encoding="utf-8")
        def query(*args):
            return subprocess.check_output([sys.executable, str(ROOT / "bin/jsonq.py"), *args], encoding="utf-8").strip()
        assert query(str(path), "jobs[0].latency_ms") == "42"
        assert query(str(path), "jobs.1.state") == "complete"
        assert query(str(path), "jobs[9]") == ""
        schema = query("schema", str(path))
        assert "jobs[].latency_ms: int" in schema and "jobs[].state: str" in schema
        stats = json.loads(query(str(path), "jobs", "--where", ".state==failed", "--where", ".region==eu", "--stats", "latency_ms"))
        assert stats == {"count": 1, "numeric_count": 1, "min": 42, "max": 42, "sum": 42, "mean": 42.0}
    print("CODEX USAGE CHECKS PASSED")


if __name__ == "__main__":
    main()

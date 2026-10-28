"""Agent-neutral heuristic counters; never provider usage or billing."""
import json
import math
import os
from _gtpaths import state_path

LOG = os.environ.get("GOLDENTOKENS_SAVINGS_LOG") or state_path("goldentokens-savings.jsonl")


def log(tool, saved_tokens, note="", net_units=None):
    try:
        saved = int(saved_tokens)
        if saved <= 0:
            return
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        record = {"tool": tool, "saved": saved, "note": note, "measurement": "heuristic_not_provider_usage"}
        if net_units is not None and math.isfinite(float(net_units)):
            record.update(net=int(round(net_units)), net_model="codex_input_token_equivalents_v1")
        with open(LOG, "a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        pass

"""Codex context/economic model. No Claude prices, carry factor or vision cap.

Units are input-token equivalents, not money. Default reuse horizon is zero:
without evidence of carry, a denial must beat a whole extra context round-trip.
GT_CODEX_REUSE_TURNS and GT_CODEX_DENY_OUTPUT_TOKENS are explicit assumptions.
"""
import datetime
import hashlib
import json
import math
import os
from pathlib import Path

DEFAULT_CTX = 0  # Unknown context never justifies a token-saving denial.
HARNESS_READ_CAP = 10000  # Estimation ceiling, not a claimed universal Codex hard limit.


def _records(data, limit=8 << 20):
    path = data.get("transcript_path") if isinstance(data, dict) else None
    if not isinstance(path, str) or not Path(path).is_file():
        return [], False
    try:
        with open(path, "rb") as stream:
            size = stream.seek(0, 2)
            stream.seek(max(0, size - limit))
            lines = stream.read().splitlines()
        if size > limit:
            lines = lines[1:]
        records = []
        for line in lines:
            try:
                record = json.loads(line)
            except (ValueError, UnicodeError):
                continue
            if isinstance(record, dict):
                records.append(record)
        return records, size <= limit
    except OSError:
        return [], False


def sample_context(data):
    records, _ = _records(data)
    context = cached = window = None
    for record in reversed(records):
        payload = record.get("payload") or {}
        if not isinstance(payload, dict):
            continue
        if window is None:
            info = payload.get("info") or {}
            candidate = info.get("model_context_window") if isinstance(info, dict) else None
            candidate = candidate or payload.get("model_context_window")
            if isinstance(candidate, int) and candidate > 0:
                window = candidate
        usage = None
        if record.get("type") == "token_usage_record":
            usage = payload.get("usage")  # NOT turn_token_usage/thread_token_usage.
        elif record.get("type") == "event_msg" and payload.get("type") == "token_count":
            info = payload.get("info") or {}
            usage = info.get("last_token_usage") if isinstance(info, dict) else None
        if context is None and isinstance(usage, dict):
            value = usage.get("input_tokens")
            if isinstance(value, int) and not isinstance(value, bool) and value > 0:
                context = value
                try:
                    cached = min(value, max(0, int(usage.get("cached_input_tokens") or 0)))
                except (ValueError, TypeError):
                    cached = 0
    return {"input_tokens": context, "cached_input_tokens": cached, "model_context_window": window,
            "source": "codex_last_request_usage" if context else "unknown"}


def context_tokens(data):
    return sample_context(data)["input_tokens"]


def disabled():
    return os.environ.get("GT_NET_OFF") == "1"


def factor():
    return 1.0 + max(0.0, float(os.environ.get("GT_CODEX_REUSE_TURNS", "0")))


def turn_cost(ctx):
    if not ctx or ctx <= 0:
        return math.inf
    return float(ctx) + max(0.0, float(os.environ.get("GT_CODEX_DENY_OUTPUT_TOKENS", "512")))


def breakeven_tokens(ctx):
    margin = max(1.0, float(os.environ.get("GT_CODEX_NET_MARGIN", "1.5")))
    return margin * turn_cost(ctx) / factor()


def worth(avoided_tokens, ctx, replacement_tokens=0):
    if disabled():
        return True  # Explicit opt-out for comparison, never the default.
    return min(float(avoided_tokens), HARNESS_READ_CAP) - float(replacement_tokens) >= breakeven_tokens(ctx)


def net_units(avoided_tokens, ctx, replacement_tokens=0):
    return (min(float(avoided_tokens), HARNESS_READ_CAP) - float(replacement_tokens)) * factor() - turn_cost(ctx)


def agent_key(data):
    # The documented session_id can be the parent's. Use a real context id
    # when supplied; otherwise isolate by turn rather than share false knowledge.
    identity = [data.get("session_id"), data.get("thread_id") or data.get("agent_id") or data.get("turn_id") or "unknown"]
    return "codex-" + hashlib.sha256(json.dumps(identity).encode()).hexdigest()


def _epoch(record):
    try:
        return datetime.datetime.fromisoformat(str(record["timestamp"]).replace("Z", "+00:00")).timestamp()
    except (KeyError, ValueError, TypeError):
        return None


def compacted_since(data, t_epoch):
    if not any(data.get(key) for key in ("thread_id", "agent_id", "turn_id")):
        return True  # A parent's session id alone doesn't prove shared context.
    records, complete = _records(data)
    if not records:
        return True
    covers_prior_read = complete
    for record in records:
        stamp = _epoch(record)
        if stamp is not None and stamp <= t_epoch:
            covers_prior_read = True
        payload = record.get("payload") or {}
        is_compaction = record.get("type") == "compacted" or (
            isinstance(payload, dict) and payload.get("type") in ("context_compacted", "context_compaction"))
        if is_compaction and (stamp is None or stamp >= t_epoch):
            return True
    return not covers_prior_read


def ctxwatch(data, state_dir):
    if os.environ.get("GT_CTXWATCH_OFF") == "1":
        return None
    sample = sample_context(data)
    ctx, window = sample["input_tokens"], sample["model_context_window"]
    if not ctx:
        return None
    raw = os.environ.get("GT_CTXWATCH_STEPS")
    if raw:
        try:
            steps = sorted({int(value.strip()) for value in raw.split(",") if int(value.strip()) > 0})
        except ValueError:
            steps = []
    else:
        steps = [int(window * ratio) for ratio in (0.5, 0.75, 0.9)] if window else [300000, 500000, 700000, 900000]
    crossed = max((step for step in steps if ctx >= step), default=0)
    state_dir = Path(state_dir)
    state_dir.mkdir(parents=True, exist_ok=True)
    # UserPromptSubmit is for the main conversation; don't reset warning budget
    # on every prompt/turn. Compaction or a context drop rearms crossed levels.
    identity = [data.get("session_id"), data.get("thread_id") or data.get("agent_id") or "main"]
    key = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
    path = state_dir / (key + ".json")
    try:
        previous = int(json.loads(path.read_text(encoding="utf-8")).get("level", 0))
    except (OSError, ValueError, TypeError):
        previous = 0
    path.write_text(json.dumps({"level": crossed}), encoding="utf-8")
    if crossed <= previous:
        return None
    capacity = f" ({ctx / window:.0%} de la ventana observada)" if window else ""
    return {"systemMessage": f"[ctxwatch] Contexto de ~{ctx:,} tokens{capacity}. Cada nueva petición puede reenviarlo. Considera compactar o guardar un handoff y abrir otra sesión si cambias de tarea. Solo es un aviso; no se ha modificado el contexto."}

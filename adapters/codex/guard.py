#!/usr/bin/env python3
"""Translate Codex events to existing goldentokens hook contracts."""
import importlib.util
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import time
from contextlib import redirect_stdout

ROOT = Path(__file__).resolve().parents[2]
HOME = Path(os.environ.get("GOLDENTOKENS_HOME") or Path.home() / ".goldentokens")
MANIFEST = Path(os.environ.get("GOLDENTOKENS_MANIFEST") or HOME / "codex-install.json")


def load(name, directory="hooks"):
    spec = importlib.util.spec_from_file_location(name, ROOT / directory / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def invoke(mod, payload):
    old_stdin = sys.stdin
    output = io.StringIO()
    try:
        sys.stdin = io.StringIO(json.dumps(payload))
        with redirect_stdout(output):
            mod.main()
    finally:
        sys.stdin = old_stdin
    return json.loads(output.getvalue()) if output.getvalue().strip() else None


def read_target(command):
    # Only a whole-file read as the entire command; pipes/ranges are intentional.
    m = re.fullmatch(r'\s*(?:cat|type|Get-Content(?:\s+-LiteralPath)?)\s+(?:"([^"]+)"|\x27([^\x27]+)\x27|([^\s|;]+))\s*', command, re.I)
    return next((p for p in m.groups() if p is not None), None) if m else None


def deny(reason):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
            "permissionDecision": "deny", "permissionDecisionReason": reason}}


def dispatch(payload):
    installed = json.loads(MANIFEST.read_text(encoding="utf-8"))
    tier = installed["tier"]
    medium = tier in ("medium", "dangerous")
    event = payload.get("hook_event_name")
    if event == "UserPromptSubmit":
        return sys.modules["_netcost"].ctxwatch(payload, HOME / "codex-state/ctxwatch")
    if event == "PostToolUse":
        response = payload.get("tool_response")
        if isinstance(response, dict) and isinstance(response.get("output"), str):
            payload = dict(payload, tool_response={"stdout": response["output"]})
        if payload.get("tool_name") in ("exec_command", "shell_command"):
            payload = dict(payload, tool_name="Bash")
        mod = load("output_cap")
        mod.HINT_DIR = str(HOME / "codex-state/output-cap")
        return invoke(mod, payload)
    if event != "PreToolUse":
        return None
    name = payload.get("tool_name", "")
    args = payload.get("tool_input") or {}
    if not isinstance(args, dict):
        return None
    command = args.get("command", args.get("cmd", ""))
    is_shell = name in ("Bash", "PowerShell", "exec_command", "shell_command")
    translated = dict(payload)
    path = None
    hint = None
    limit = args.get("max_output_tokens")
    if isinstance(limit, int) and limit > 0:
        sys.modules["_netcost"].HARNESS_READ_CAP = min(sys.modules["_netcost"].HARNESS_READ_CAP, limit)
    if is_shell and isinstance(command, str):
        shell = args.get("shell", installed.get("shell", "powershell" if os.name == "nt" else "bash"))
        translated["tool_name"] = "PowerShell" if re.search("powershell|pwsh", shell, re.I) else "Bash"
        translated["tool_input"] = {"command": command}
        cap = load("capability_guard")
        cap.MANIFEST = str(MANIFEST)
        cap_command = re.sub(r'["\x27]([^"\x27]*?\bship\.(?:py|cmd))["\x27]', r'\1', command)
        cap_command = re.sub(r'\bship(?:\.cmd)?\s+(push|unpush|commit|uncommit)\b', r'ship.py \1', cap_command)
        result = invoke(cap, dict(translated, tool_input={"command": cap_command}))
        if result:
            return result
        for hook in (["shell_guard", "toolq_guard"] if medium else ["shell_guard"]):
            mod = load(hook)
            if hook == "toolq_guard":
                mod.HINT_DIR = str(HOME / "codex-state/toolq")
            result = invoke(mod, translated)
            if result:
                if result.get("hookSpecificOutput", {}).get("permissionDecision") == "deny":
                    return result
                hint = result
        if medium:
            path = read_target(command)
    elif name in ("Read", "read_file"):
        path = args.get("file_path", args.get("path"))
        if args.get("offset") or args.get("limit"):
            return None
    elif name == "view_image":
        path = args.get("path")
        if tier != "dangerous":
            return None
    if not isinstance(path, str):
        return hint if is_shell else None
    target = Path(path)
    if not target.is_absolute():
        target = Path(args.get("workdir") or args.get("cwd") or payload.get("cwd") or os.getcwd()) / target
    read = dict(payload, tool_name="Read", tool_input={"file_path": str(target)})
    # Context identity and compaction are handled by the Codex economics module.
    if tier == "dangerous" and target.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
        from PIL import Image
        with Image.open(target) as im:
            dimensions = im.size
        if max(dimensions) > 768:
            img = load("img", "bin")
            derivative = target.parent / ".imgout" / (target.stem + ".codex.png")
            derivative.parent.mkdir(exist_ok=True)
            with Image.open(target) as original:
                img._thumb(original, 768).save(derivative)
            return deny(f"[img-redirect] Lee el derivado {derivative}; usa img crop para detalles. Tokens de visión: no medidos.")
    if target.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"):
        return None  # No byte/pixel pricing for vision, including duplicate reads.
    if medium:
        for hook in ("bigread_guard", "read_guard"):
            mod = load(hook)
            if hook == "read_guard":
                mod.CACHE_DIR = str(HOME / "readguard")
            result = invoke(mod, read)
            if result:
                return result
    return None


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    sys.path[:0] = [str(ROOT / "bin"), str(ROOT / "hooks")]
    os.environ.setdefault("GOLDENTOKENS_HOME", str(HOME))
    import _savings  # Pin the neutral logger before legacy guards adjust sys.path.
    sys.modules["_netcost"] = load("economics", "adapters/codex")
    sys.modules["_netcost"].HARNESS_READ_CAP = int(os.environ.get("GT_CODEX_READ_CAP_TOKENS", "10000"))
    payload = None
    result = None
    error = None
    try:
        payload = json.load(sys.stdin)
        result = dispatch(payload)
    except Exception as ex:
        error = str(ex)
        print(f"goldentokens hook error: {ex}", file=sys.stderr)
        return 1
    finally:
        # Opt-in behavioral-test evidence; never record tool responses or secrets
        # from their output. Normal installations don't enable this trace.
        try:
            config = json.loads(MANIFEST.read_text(encoding="utf-8"))
            if config.get("trace_log") and isinstance(payload, dict):
                args = payload.get("tool_input") or {}
                command = args.get("command", args.get("cmd", "")) if isinstance(args, dict) else ""
                record = {"time_ns": time.time_ns(), "event": payload.get("hook_event_name"),
                          "tool": payload.get("tool_name"), "session": payload.get("session_id"),
                          "cwd": payload.get("cwd"), "tool_use_id": payload.get("tool_use_id"),
                          "command": command[:4000] if isinstance(command, str) else "",
                          "input_keys": sorted(args) if isinstance(args, dict) else [],
                          "tool_workdir": args.get("workdir", args.get("cwd")) if isinstance(args, dict) else None,
                          "decision": (result or {}).get("hookSpecificOutput", {}).get("permissionDecision"),
                          "reason": (result or {}).get("hookSpecificOutput", {}).get("permissionDecisionReason"),
                          "hint": (result or {}).get("hookSpecificOutput", {}).get("additionalContext"),
                          "system_message": (result or {}).get("systemMessage"),
                          "error": error}
                path = Path(config["trace_log"])
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps(record, ensure_ascii=False) + "\n")
        except Exception:
            pass  # Diagnostics must never change a hook decision.
    if result:
        print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""capability-guard (PreToolUse sobre Bash/PowerShell) - hace que el NIVEL de goldentoken
sea un techo REAL de capacidades, no solo un interruptor de hooks.

Lee el nivel instalado (manifiesto ~/.claude/goldentokens-install.json) y DENIEGA
ejecutar una operación de goldentokens por encima de ese nivel. Así, en 'safe' la IA
NO PUEDE lanzar un `ship push` aunque el CLI exista.

Se instala SIEMPRE (en los 3 niveles) porque es el que impone el techo.
Si no hay manifiesto (no instalado) o no reconoce la operación -> deja pasar.

Contrato: JSON del hook por stdin {tool_name, tool_input:{command}}.
"""
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

TIER_LEVEL = {"safe": 1, "medium": 2, "dangerous": 3}
MANIFEST = os.environ.get("GOLDENTOKENS_MANIFEST") or os.path.join(os.path.expanduser("~"), ".claude", "goldentokens-install.json")

# operación (tool + subcomando) -> nivel mínimo exigido
#   se detecta por "<tool>.py <sub>" o por el dispatcher "goldentoken <tool> <sub>".
GATED = {
    ("ship", "push"): "dangerous",
    ("ship", "unpush"): "dangerous",
    ("ship", "commit"): "medium",
    ("ship", "uncommit"): "medium",
}


def installed_tier():
    try:
        with open(MANIFEST, encoding="utf-8-sig") as f:
            return json.load(f).get("tier")
    except Exception:
        return None


def detect_ops(cmd):
    """Devuelve el conjunto de (tool, sub) de goldentokens presentes en el comando."""
    ops = set()
    # forma 1: .../<tool>.py <sub>
    for m in re.finditer(r"([A-Za-z0-9_./\\-]*?([a-z_]+)\.py)\s+(--\S+\s+)*([a-z]+)", cmd):
        tool, sub = m.group(2), m.group(4)
        if (tool, sub) in GATED:
            ops.add((tool, sub))
    # forma 2: dispatcher  goldentoken <tool> <sub>
    for m in re.finditer(r"\bgoldentoken(?:\.py|\.cmd)?\s+([a-z]+)\s+([a-z]+)", cmd):
        if (m.group(1), m.group(2)) in GATED:
            ops.add((m.group(1), m.group(2)))
    return ops


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    if not isinstance(data, dict) or data.get("tool_name") not in ("Bash", "PowerShell"):
        return 0
    ti = data.get("tool_input")
    cmd = ti.get("command") if isinstance(ti, dict) else None
    if not isinstance(cmd, str) or not cmd.strip():
        return 0

    tier = installed_tier()
    if tier not in TIER_LEVEL:
        return 0  # no instalado / desconocido -> no imponer nada
    have = TIER_LEVEL[tier]

    blocked = []
    for tool, sub in detect_ops(cmd):
        need = GATED[(tool, sub)]
        if have < TIER_LEVEL[need]:
            blocked.append(f"`{tool} {sub}` exige nivel '{need}' pero tienes '{tier}'")
    if not blocked:
        return 0

    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": (
            "[capability-guard] Operación por encima del nivel instalado de goldentoken: "
            + "; ".join(blocked)
            + f". Para permitirla, reinstala con un nivel superior "
              f"(p.ej. `goldentoken --dangerous`) o hazlo a mano fuera de goldentokens.")
    }}))
    return 0


if __name__ == "__main__":
    sys.exit(main())

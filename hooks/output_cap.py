#!/usr/bin/env python3
"""output-cap (PostToolUse) - avisa cuando una salida de herramienta es gigante.

RIESGO (R2, ver RISK-TRACKING.md).

NOTA DE CAPACIDAD (honesta): en PostToolUse la salida de la herramienta YA se ha
producido y entrado en contexto; la posibilidad de REESCRIBIRLA/truncarla depende de
la version instalada de Claude Code y NO esta garantizada. Por eso:
- La forma FIABLE de acotar salidas es usar `runq -- <cmd>` de goldentokens (que poda
  ANTES de que entren al contexto). Ese es el mecanismo recomendado.
- Este hook actua como RED de seguridad: cuando detecta una salida enorme, inyecta un
  aviso para que la proxima vez se use runq y, si la version lo soporta, sugiere el corte.

Contrato: JSON del hook por stdin {tool_name, tool_response|tool_output}.
"""
import json
import sys

CAP_CHARS = 8000  # ~2000 tokens


def _extract(data):
    for k in ("tool_response", "tool_output", "output"):
        v = data.get(k)
        if isinstance(v, str):
            return v
        if isinstance(v, dict):
            for kk in ("stdout", "content", "text"):
                if isinstance(v.get(kk), str):
                    return v[kk]
    return ""


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    out = _extract(data)
    if len(out) <= CAP_CHARS:
        return 0
    tool = data.get("tool_name", "?")
    n = len(out)
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": (
                f"[output-cap] La salida de {tool} fue enorme (~{n//4} tok). Para la proxima, "
                f"envuelve el comando en `runq -- <cmd>` (goldentokens) para podarla ANTES de que "
                f"entre al contexto, conservando siempre las lineas de error.")
        }
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())

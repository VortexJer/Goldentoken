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

AJUSTE con el historial real (tests/history_report.json): el hook se registra con matcher
`*` y se disparaba con CUALQUIER herramienta -> 456 avisos en 182 sesiones. De los ~400
disparos reconstruibles solo 73 (18%) eran de Bash/PowerShell; 166 eran Write (su "salida"
es el propio contenido escrito, que el modelo no recibe) y 136 eran Read, donde `runq` no
aplica. Cada aviso se arrastra en contexto sin cambiar nada. Ahora solo actua sobre
Bash/PowerShell (lo unico que `runq` puede envolver), con un maximo de HINT_CAP avisos por
agente.

NO se poda la salida aunque la documentacion de hooks ya permita `updatedToolOutput`: en el
historial la salida de Bash casi nunca supera ~3k tokens (p99 2.7k, max 6.9k), ahi el
recorte ahorraria menos de lo que arriesga (R2: ocultar una linea util).

Contrato: JSON del hook por stdin {tool_name, tool_response|tool_output}.
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _netcost  # noqa: E402

HINT_CAP = 3
HINT_DIR = os.path.join(tempfile.gettempdir(), "goldentokens-outputcap")
CMD_TOOLS = ("Bash", "PowerShell")

CAP_CHARS = 8000  # ~2000 tokens


def _blocks_text(v):
    """Forma real de Anthropic: content = [{'type':'text','text':...}, ...]."""
    out = []
    for b in v:
        if isinstance(b, dict):
            if isinstance(b.get("text"), str):
                out.append(b["text"])
            elif isinstance(b.get("content"), str):
                out.append(b["content"])
        elif isinstance(b, str):
            out.append(b)
    return "\n".join(out)


def _extract(data):
    for k in ("tool_response", "tool_output", "output"):
        v = data.get(k)
        if isinstance(v, str):
            return v
        if isinstance(v, list):            # content-blocks al nivel superior
            return _blocks_text(v)
        if isinstance(v, dict):
            for kk in ("stdout", "content", "text"):
                got = v.get(kk)
                if isinstance(got, str):
                    return got
                if isinstance(got, list):  # content como lista de bloques
                    return _blocks_text(got)
    return ""


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    if not isinstance(data, dict):
        return 0
    tool = data.get("tool_name", "?")
    if tool not in CMD_TOOLS:          # runq solo envuelve comandos de shell
        return 0
    out = _extract(data)
    if len(out) <= CAP_CHARS:
        return 0
    try:
        os.makedirs(HINT_DIR, exist_ok=True)
        f = os.path.join(HINT_DIR, _netcost.agent_key(data) + ".json")
        try:
            n_seen = int(json.load(open(f, encoding="utf-8")).get("n", 0))
        except Exception:
            n_seen = 0
        if n_seen >= HINT_CAP:
            return 0
        json.dump({"n": n_seen + 1}, open(f, "w", encoding="utf-8"))
    except Exception:
        pass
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

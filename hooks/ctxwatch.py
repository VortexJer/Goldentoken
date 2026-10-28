#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ctxwatch (UserPromptSubmit) - avisa AL USUARIO cuando el contexto de la sesion ya es tan
grande que cada turno nuevo sale caro. Solo informa: no bloquea, no modifica el prompt y el
mensaje NO llega al modelo (campo `systemMessage`, que se muestra al usuario).

POR QUE (medido sobre el historial real, tests/history_report.json): el coste de una sesion
no esta en los resultados de herramientas sino en RELEER el contexto en cada turno. Con 182
transcripts / 11k turnos, los turnos con >=400k tokens de contexto fueron el 31% de los
turnos y el 59% del coste (los de >=700k: 12% de los turnos, 28% del coste). Ningun guard
de goldentokens puede ahorrar eso; solo cambiar de sesion (o compactar) lo hace, y esa
decision es del usuario porque compactar pierde detalle.

RIESGO: ninguno sobre el resultado (no toca prompts, herramientas ni contexto). Coste: una
linea al cruzar cada umbral, una sola vez por umbral y sesion.

Umbrales (tokens, env GT_CTXWATCH_STEPS, def "300000,500000,700000,900000").
GT_CTXWATCH_OFF=1 lo desactiva.

Contrato: lee JSON del hook por stdin {session_id, transcript_path, ...}.
"""
import json
import os
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _netcost  # noqa: E402

STATE_DIR = os.path.join(tempfile.gettempdir(), "goldentokens-ctxwatch")


def _steps():
    raw = os.environ.get("GT_CTXWATCH_STEPS", "300000,500000,700000,900000")
    out = []
    for p in raw.split(","):
        try:
            out.append(int(p.strip()))
        except ValueError:
            continue
    return sorted(set(out)) or [300000]


def _level(ctx, steps):
    """Mayor umbral <= ctx, o 0."""
    best = 0
    for s in steps:
        if ctx >= s:
            best = s
    return best


def main():
    if os.environ.get("GT_CTXWATCH_OFF") == "1":
        return 0
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    if not isinstance(data, dict):
        return 0
    ctx = _netcost.context_tokens(data)
    if not ctx:
        return 0
    steps = _steps()
    level = _level(ctx, steps)

    # un estado por sesion (el contexto de un subagente no pasa por UserPromptSubmit)
    os.makedirs(STATE_DIR, exist_ok=True)
    f = os.path.join(STATE_DIR, _netcost.agent_key(data) + ".json")
    try:
        last = int(json.load(open(f, encoding="utf-8")).get("level", 0))
    except Exception:
        last = 0
    # si el contexto bajo (compactacion o /clear), rearmar los avisos
    if level < last:
        last = level
    if level <= last:
        try:
            json.dump({"level": last}, open(f, "w", encoding="utf-8"))
        except Exception:
            pass
        return 0
    try:
        json.dump({"level": level}, open(f, "w", encoding="utf-8"))
    except Exception:
        pass

    per_turn = round(_netcost.turn_cost(ctx) / 1000)
    print(json.dumps({"systemMessage": (
        f"[ctxwatch] Contexto de ~{ctx // 1000}k tokens: cada turno vuelve a leerlo entero "
        f"(~{per_turn}k unidades). En tu historial los turnos con >400k de contexto fueron "
        f"el 31% de los turnos y el 59% del coste. Si vas a cambiar de tarea: `/compact`, o "
        f"`handoff write` y sesion nueva. Solo es un aviso; no se ha tocado nada."
    )}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

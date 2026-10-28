#!/usr/bin/env python3
"""read-guard (PreToolUse sobre Read) - evita releer un fichero IDENTICO ya en contexto.

Deduplica por CONTENIDO (sha), no por nombre: si el fichero cambio desde la ultima
lectura (edit, re-render), SE PERMITE. Solo deniega si es byte-identico a lo ya leido
en esta sesion -> ese contenido ya esta en el contexto, releerlo es tokens tirados.

RIESGO (R3, ver RISK-TRACKING.md): podria bloquear una relectura legitima. Mitigacion:
solo deniega ante contenido byte-identico; cualquier cambio lo deja pasar.

ENDURECIDO con el historial real (ver tests/history_report.json y _netcost.py). El deny
original tenia tres fallos medidos y uno de coste:
  - CONTEXTO COMPARTIDO FALSO: la clave era solo la sesion. Un subagente comparte session_id
    con su padre pero NO su contexto -> se le decia "ya lo tienes" sin que fuera cierto.
    Ahora la clave incluye agent_id.
  - COMPACTACION: tras compactar, lo leido antes ya no esta en contexto. Ahora, si el
    transcript registra una compactacion posterior a la lectura previa, se PERMITE.
  - RELECTURAS LEJANAS: una relectura 440 turnos despues no es un descuido (el 36% de los
    deniegos acabo en bypass con cat/python). Solo se deniega dentro de GT_READ_WINDOW_S
    (def 1800 s) desde la lectura previa.
  - ECONOMIA: bloquear cuesta un viaje; si el fichero es pequeno la relectura es mas barata
    que el deny (ver _netcost.worth).

Contrato: lee JSON del hook por stdin {tool_name, tool_input:{file_path}, session_id?}.
"""
import hashlib
import json
import os
import re
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _netcost  # noqa: E402

WINDOW_S = int(os.environ.get("GT_READ_WINDOW_S", "1800"))
CACHE_DIR = os.path.join(tempfile.gettempdir(), "goldentokens-readguard")


def _sha(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for c in iter(lambda: f.read(1 << 16), b""):
            h.update(c)
    return h.hexdigest()


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    if not isinstance(data, dict) or data.get("tool_name") != "Read":
        return 0
    ti = data.get("tool_input")
    if not isinstance(ti, dict):
        return 0
    fp = ti.get("file_path")
    if not isinstance(fp, str) or not fp or not os.path.isfile(fp):
        return 0
    # no interferir con lecturas por rango (offset/limit): esas son intencionadas
    ti = data.get("tool_input") or {}
    if ti.get("offset") or ti.get("limit"):
        return 0

    # clave = sesion + agente (sanea ambos: nunca escribir fuera de CACHE_DIR)
    os.makedirs(CACHE_DIR, exist_ok=True)
    cache_f = os.path.join(CACHE_DIR, f"{_netcost.agent_key(data)}.json")
    try:
        cache = json.load(open(cache_f, encoding="utf-8"))
    except Exception:
        cache = {}

    key = os.path.abspath(fp)
    try:
        sha = _sha(fp)
        size = os.path.getsize(fp)
    except Exception:
        return 0
    now = time.time()

    prev = cache.get(key)
    if isinstance(prev, str):          # formato antiguo: solo sha, sin instante -> no fiable
        prev = {"sha": prev, "t": 0}

    deny = False
    ctx = _netcost.DEFAULT_CTX
    if isinstance(prev, dict) and prev.get("sha") == sha:
        fresh = (now - float(prev.get("t") or 0)) <= WINDOW_S
        ctx = _netcost.context_tokens(data) or _netcost.DEFAULT_CTX
        if fresh and not _netcost.compacted_since(data, float(prev.get("t") or 0))                 and _netcost.worth(size / 4.0, ctx):
            deny = True

    if deny:
        try:
            import _savings
            _savings.log("read-guard", round(size / 4), "relectura evitada",
                         net_units=_netcost.net_units(size / 4.0, ctx))
        except Exception:
            pass
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": (
                "[read-guard] Este fichero ya esta en tu contexto sin cambios desde la ultima "
                "lectura (contenido identico). No lo releas. Si necesitas una parte concreta usa "
                "Read con offset/limit; si de verdad cambio, ha cambiado su hash y este aviso no saldria.")
        }}))
        return 0

    cache[key] = {"sha": sha, "t": now}
    try:
        json.dump(cache, open(cache_f, "w", encoding="utf-8"))
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

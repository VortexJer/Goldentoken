#!/usr/bin/env python3
"""read-guard (PreToolUse sobre Read) - evita releer un fichero IDENTICO ya en contexto.

Deduplica por CONTENIDO (sha), no por nombre: si el fichero cambio desde la ultima
lectura (edit, re-render), SE PERMITE. Solo deniega si es byte-identico a lo ya leido
en esta sesion -> ese contenido ya esta en el contexto, releerlo es tokens tirados.

RIESGO (R3, ver RISK-TRACKING.md): podria bloquear una relectura legitima. Mitigacion:
solo deniega ante contenido byte-identico; cualquier cambio lo deja pasar.

Contrato: lee JSON del hook por stdin {tool_name, tool_input:{file_path}, session_id?}.
"""
import hashlib
import json
import os
import re
import sys
import tempfile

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

    # sanear session_id: solo chars seguros -> nunca escribir fuera de CACHE_DIR (path traversal)
    sess = re.sub(r"[^A-Za-z0-9_-]", "_", str(data.get("session_id", "global")))[:80] or "global"
    os.makedirs(CACHE_DIR, exist_ok=True)
    cache_f = os.path.join(CACHE_DIR, f"{sess}.json")
    try:
        cache = json.load(open(cache_f, encoding="utf-8"))
    except Exception:
        cache = {}

    key = os.path.abspath(fp)
    try:
        sha = _sha(fp)
    except Exception:
        return 0

    if cache.get(key) == sha:
        try:
            import _savings
            _savings.log("read-guard", round(os.path.getsize(fp) / 4), "relectura evitada")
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

    cache[key] = sha
    try:
        json.dump(cache, open(cache_f, "w", encoding="utf-8"))
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""pathcheck - verifica rutas ANTES de un cd/ls/cat/cp que asumiria que existen.

Evita el fallo 'No such file or directory' (56 en 47 transcritos), agravado en
Windows por espacios y doble anidamiento. Para cada ruta: existe?, tipo, abspath,
ancestro existente mas cercano, y hermanos por glob (para pistas de nombre).

Uso:
  pathcheck <path...> [--json]
"""
import argparse
import glob
import json
import os
import sys

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def _winpath(p):
    if os.name == "nt" and len(p) > 2 and p[0] == "/" and p[2] == "/" and p[1].isalpha():
        return p[1].upper() + ":/" + p[3:]
    return p


def check(p):
    wp = _winpath(p)
    ap = os.path.abspath(wp)
    info = {"path": p, "abspath": ap, "exists": os.path.exists(wp)}
    if info["exists"]:
        info["kind"] = "dir" if os.path.isdir(wp) else "file"
        return info
    # ancestro existente mas cercano
    cur = ap
    while cur and not os.path.exists(cur):
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    # el bucle puede salir en la raiz sintactica (UNC //server, unidad Z:) SIN que exista:
    # no afirmar que existe algo que no verificamos
    info["nearest_existing"] = cur if (cur and os.path.exists(cur)) else None
    # hermanos (pistas de nombre)
    try:
        base = os.path.basename(ap)
        sibs = [os.path.basename(x) for x in glob.glob(os.path.join(cur, base[:3] + "*"))][:8] if cur else []
        info["siblings_hint"] = sibs
    except Exception:
        info["siblings_hint"] = []
    return info


def main():
    ap = argparse.ArgumentParser(prog="pathcheck")
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    res = [check(p) for p in a.paths]
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if all(r["exists"] for r in res) else 1
    for r in res:
        if r["exists"]:
            print(f"OK  [{r['kind']:4}] {r['path']}")
        else:
            print(f"NO  {r['path']}")
            print(f"      existe mas cercano: {r.get('nearest_existing')}")
            if r.get("siblings_hint"):
                print(f"      hermanos: {', '.join(r['siblings_hint'])}")
    return 0 if all(r["exists"] for r in res) else 1


if __name__ == "__main__":
    sys.exit(main())

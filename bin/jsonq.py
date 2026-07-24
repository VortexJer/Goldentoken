#!/usr/bin/env python3
"""jsonq - consultas JSON/JSONL sin escribir json.load a mano (reemplazo de jq, que NO esta instalado).

Uso:
  jsonq <file> '<ruta.puntos[]>' [--keys] [--len] [--raw] [--where '.campo==valor'] [--pick a,b]
  jsonq schema <file>     # infiere claves/tipos muestreando (JSON o JSONL)
  ... | jsonq - '<ruta>'  # acepta stdin

Ejemplos:
  jsonq scene.json 'parts[].name'
  jsonq report.json 'validation.errors' --len
  jsonq log.jsonl --where '.type==tool_use' --pick name,input.file_path
"""
import argparse
import json
import os
import sys

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def _winpath(p):
    import os
    if os.name == "nt" and len(p) > 2 and p[0] == "/" and p[2] == "/" and p[1].isalpha():
        return p[1].upper() + ":/" + p[3:]
    return p


def _read_records(path):
    """Devuelve (records, is_jsonl). JSONL -> lista de objetos; JSON -> [objeto]."""
    if path == "-":
        data = sys.stdin.read()
    else:
        wp = _winpath(path)
        if not os.path.exists(wp):
            print(f"jsonq: no existe {path}", file=sys.stderr)
            sys.exit(2)
        if os.path.isdir(wp):
            print(f"jsonq: {path} es un directorio, no un fichero", file=sys.stderr)
            sys.exit(2)
        raw = open(wp, "rb").read()
        for enc in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                data = raw.decode(enc)
                break
            except Exception:
                continue
        else:
            data = raw.decode("utf-8", "replace")
    data = data.lstrip("﻿").strip()   # BOM tolerante tambien via stdin
    if not data:
        return [], False
    # intentar JSON entero
    try:
        obj = json.loads(data)
        return [obj], False
    except Exception:
        pass
    # JSONL
    recs = []
    nonempty = bad = 0
    for line in data.splitlines():
        line = line.strip()
        if not line:
            continue
        nonempty += 1
        try:
            recs.append(json.loads(line))
        except Exception:
            bad += 1
    if bad:
        print(f"jsonq: {bad}/{nonempty} lineas no parseables (ignoradas)", file=sys.stderr)
    if nonempty and not recs:
        print(f"jsonq: 0/{nonempty} lineas parseadas — el fichero no es JSON ni JSONL valido", file=sys.stderr)
    return recs, True


def _get(obj, path):
    """Evalua a.b[].c sobre obj; [] expande arrays. Devuelve lista de resultados."""
    if not path:
        return [obj]
    cur = [obj]
    for part in path.replace("[]", ".[]").split("."):
        if part == "":
            continue
        nxt = []
        for c in cur:
            if part == "[]":
                if isinstance(c, list):
                    nxt.extend(c)
            elif isinstance(c, dict):
                if part in c:
                    nxt.append(c[part])
            elif isinstance(c, list):
                # aplicar clave a cada elemento
                for e in c:
                    if isinstance(e, dict) and part in e:
                        nxt.append(e[part])
        cur = nxt
    return cur


def _where(rec, expr):
    # '.campo.sub==valor'  o  '.campo!=valor'
    op = "==" if "==" in expr else ("!=" if "!=" in expr else None)
    if not op:
        return True
    lhs, rhs = expr.split(op, 1)
    lhs = lhs.strip().lstrip(".")
    rhs = rhs.strip().strip('"').strip("'")
    vals = _get(rec, lhs)
    got = vals[0] if vals else ""

    def _num(x):
        try:
            return float(x)
        except (TypeError, ValueError):
            return None
    gn, rn = _num(got), _num(rhs)
    if gn is not None and rn is not None:   # ambos numericos -> comparar como numeros (1 == 1.0)
        eq = (gn == rn)
    else:
        eq = (str(got) == rhs)
    return eq if op == "==" else (not eq)


def _pick(rec, fields):
    out = {}
    for f in fields:
        vals = _get(rec, f.strip().lstrip("."))
        out[f] = vals[0] if len(vals) == 1 else (vals or None)
    return out


def cmd_schema(path):
    recs, is_jsonl = _read_records(path)
    if not recs:
        print("(vacio)")
        return 0
    sample = recs[: min(200, len(recs))]
    keys = {}
    for r in sample:
        if isinstance(r, dict):
            for k, v in r.items():
                keys.setdefault(k, type(v).__name__)
    print(f"{'JSONL' if is_jsonl else 'JSON'} - {len(recs)} registros; muestra {len(sample)}")
    for k, t in sorted(keys.items()):
        print(f"  {k}: {t}")
    return 0


def main():
    p = argparse.ArgumentParser(prog="jsonq", description="Consultas JSON/JSONL (reemplazo de jq)")
    p.add_argument("file", help="ruta o '-' para stdin; o 'schema' como primer arg")
    p.add_argument("path", nargs="?", default="", help="ruta.puntos[]")
    p.add_argument("--keys", action="store_true", help="lista claves del resultado (si es dict)")
    p.add_argument("--len", dest="length", action="store_true", help="imprime longitud del resultado")
    p.add_argument("--raw", action="store_true", help="strings sin comillas")
    p.add_argument("--where", help=".campo==valor (filtra registros; util en JSONL)")
    p.add_argument("--pick", help="a,b,c campos a extraer por registro")
    a = p.parse_args()

    if a.file == "schema":
        return cmd_schema(a.path)

    # validar --where: operador desconocido no debe pasar como "todo coincide" (falso positivo)
    if a.where and "==" not in a.where and "!=" not in a.where:
        print(f"jsonq: --where '{a.where}' sin operador valido; usa '==' o '!=' "
              f"(un solo '=' no filtra nada).", file=sys.stderr)
        return 2

    recs, _ = _read_records(a.file)
    # si hay ruta + filtro, filtrar los ELEMENTOS de esa ruta (JSON unico con array anidado)
    path_consumed = False
    if a.path and (a.where or a.pick):
        expanded = []
        for r in recs:
            for got in _get(r, a.path):
                if isinstance(got, list):   # array anidado -> cada elemento es un registro
                    expanded.extend(got)
                else:
                    expanded.append(got)
        recs = expanded
        path_consumed = True

    if a.where:
        recs = [r for r in recs if _where(r, a.where)]
    if a.pick:
        fields = a.pick.split(",")
        recs = [_pick(r, fields) for r in recs]
        for r in recs:
            print(json.dumps(r, ensure_ascii=False))
        return 0

    results = []
    for r in recs:
        results.extend([r] if path_consumed else _get(r, a.path))

    if a.length:
        if len(results) == 1 and isinstance(results[0], (list, dict)):
            print(len(results[0]))
        else:
            print(len(results))
        return 0
    if a.keys:
        for r in results:
            if isinstance(r, dict):
                print(" ".join(r.keys()))
        return 0
    for r in results:
        if a.raw and isinstance(r, str):
            print(r)
        else:
            print(json.dumps(r, ensure_ascii=False) if not isinstance(r, str) else r)
    return 0


if __name__ == "__main__":
    sys.exit(main())

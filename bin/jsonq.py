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
  jsonq rules.json '[]' --group action.type        # cuenta cuantos por cada valor (como Counter)
  jsonq rules.json '[]' --group condition.resourceTypes --top 5

Regla: para inspeccionar/analizar un JSON NO escribas un `python -c "import json..."`;
esto (con --keys/--len/--where/--pick/--group) lo cubre y gasta menos tokens.
"""
import argparse
import json
import os
import re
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
    # Support jq-like array indexes as well as the existing [] expansion.
    normalized = re.sub(r"\[(\d+)\]", r".\1", path).replace("[]", ".[]")
    for part in normalized.split("."):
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
                if part.isdigit():
                    index = int(part)
                    if index < len(c):
                        nxt.append(c[index])
                    continue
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

    def _norm(x):   # booleanos/None como en JSON, para que '.activo==true' funcione
        if isinstance(x, bool):
            return "true" if x else "false"
        if x is None:
            return "null"
        return str(x)
    gn, rn = _num(got), _num(rhs)
    # ambos numericos (y no un bool disfrazado) -> comparar como numeros (1 == 1.0)
    if gn is not None and rn is not None and not isinstance(got, bool):
        eq = (gn == rn)
    else:
        eq = (_norm(got) == rhs)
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
    def sample_fields(value, prefix="", depth=0):
        if depth > 3 or len(keys) >= 80:
            return
        if isinstance(value, dict):
            for key, child in list(value.items())[:40]:
                if len(keys) >= 80:
                    break
                name = prefix + key
                keys.setdefault(name, type(child).__name__)
                sample_fields(child, name + ("[]." if isinstance(child, list) else "."), depth + 1)
        elif isinstance(value, list):
            for child in value[:3]:
                sample_fields(child, prefix, depth)
    for r in sample:
        sample_fields(r)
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
    p.add_argument("--where", action="append", help=".campo==valor; repite --where para combinar condiciones AND")
    p.add_argument("--stats", metavar="FIELD", help="resumen numérico: count, numeric_count, min, max, sum, mean")
    p.add_argument("--pick", help="a,b,c campos a extraer por registro")
    p.add_argument("--group", help="cuenta registros agrupando por el valor de esta ruta "
                                    "(listas se cuentan por elemento). Sustituye a un Counter en script")
    p.add_argument("--top", type=int, default=40, help="con --group, cuantos grupos mostrar (0 = todos)")
    a = p.parse_args()

    if a.file == "schema":
        return cmd_schema(a.path)

    # validar --where: operador desconocido no debe pasar como "todo coincide" (falso positivo)
    for condition in a.where or []:
        if "==" not in condition and "!=" not in condition:
            print(f"jsonq: --where '{condition}' sin operador valido; usa '==' o '!=' "
                  f"(un solo '=' no filtra nada).", file=sys.stderr)
            return 2

    recs, _ = _read_records(a.file)
    # si hay ruta + filtro/agg, filtrar los ELEMENTOS de esa ruta (JSON unico con array anidado)
    path_consumed = False
    if a.path and (a.where or a.pick or a.group or a.stats):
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
        recs = [r for r in recs if all(_where(r, condition) for condition in a.where)]

    if a.stats:
        if not path_consumed and len(recs) == 1 and isinstance(recs[0], list):
            recs = recs[0]
        values = [value for record in recs for value in _get(record, a.stats)
                  if isinstance(value, (int, float)) and not isinstance(value, bool)]
        print(json.dumps({"count": len(recs), "numeric_count": len(values),
                          "min": min(values) if values else None, "max": max(values) if values else None,
                          "sum": sum(values), "mean": sum(values) / len(values) if values else None}, ensure_ascii=False))
        return 0

    if a.group:
        # DWIM: `jsonq f.json --group x` sin ruta sobre un JSON que es un array -> agrupar sus elementos
        if not path_consumed and len(recs) == 1 and isinstance(recs[0], list):
            recs = recs[0]
        from collections import Counter

        def _gkey(v):
            return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
        c = Counter()
        n = 0
        for r in recs:
            n += 1
            vals = _get(r, a.group.strip().lstrip("."))
            if not vals:
                c["<sin valor>"] += 1
                continue
            for v in vals:
                if isinstance(v, list):
                    for e in v:
                        c[_gkey(e)] += 1
                elif isinstance(v, dict):
                    c["<dict>"] += 1
                else:
                    c[_gkey(v)] += 1
        print(f"# group by {a.group}: {len(c)} distintos sobre {n} registros")
        items = c.most_common(None if a.top == 0 else a.top)
        for val, cnt in items:
            print(f"  {cnt:>6}  {val}")
        if a.top and len(c) > a.top:
            print(f"  ... {len(c) - a.top} grupos mas (--top 0 para todos)")
        return 0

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

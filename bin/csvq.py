#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""csvq - inspecciona/consulta un CSV sin leerlo entero (como jsonq, para tablas).

  csvq f.csv                 esquema: columnas, tipos, nº filas, muestra
  csvq f.csv --cols          solo nombres de columna
  csvq f.csv --head 5        primeras N filas
  csvq f.csv --stats         min/max/media por columna numerica; top valores por categorica
  csvq f.csv --select a,b    solo esas columnas (combina con --where/--head)
  csvq f.csv --where 'col==x' filtra filas (==, !=, >, <, >=, <=)
  csvq f.csv --count         solo el nº de filas

Autodetecta el delimitador (, ; \\t |). Falla limpio (rc=2) si el archivo no existe.
"""
import argparse
import csv
import io
import os
import sys

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def sniff(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as f:
        sample = f.read(8192)
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        return dialect.delimiter
    except Exception:
        return ","


def load(path):
    delim = sniff(path)
    with open(path, encoding="utf-8", errors="replace", newline="") as f:
        rd = csv.reader(f, delimiter=delim)
        rows = list(rd)
    if not rows:
        return [], []
    return rows[0], rows[1:]


def _isnum(v):
    try:
        float(v)
        return True
    except (ValueError, TypeError):
        return False


def coltype(vals):
    nn = [v for v in vals if v not in ("", None)]
    if nn and all(_isnum(v) for v in nn):
        return "num"
    return "str"


def do_schema(header, data):
    print(f"# {len(data)} filas x {len(header)} columnas")
    for j, col in enumerate(header):
        vals = [r[j] if j < len(r) else "" for r in data]
        t = coltype(vals)
        nonempty = sum(1 for v in vals if v not in ("", None))
        extra = ""
        if t == "str":
            uniq = len(set(vals))
            extra = f", {uniq} distintos"
        print(f"  [{j}] {col} ({t}, {nonempty}/{len(data)} con valor{extra})")
    if data:
        print("\n  muestra (fila 1):")
        for col, v in zip(header, data[0]):
            print(f"    {col} = {v}")


def do_stats(header, data):
    for j, col in enumerate(header):
        vals = [r[j] for r in data if j < len(r) and r[j] not in ("", None)]
        if vals and all(_isnum(v) for v in vals):
            nums = [float(v) for v in vals]
            print(f"  {col}: min={min(nums):g} max={max(nums):g} "
                  f"media={sum(nums)/len(nums):g} n={len(nums)}")
        else:
            from collections import Counter
            top = Counter(vals).most_common(5)
            tops = ", ".join(f"{k}({c})" for k, c in top)
            print(f"  {col}: {len(set(vals))} distintos; top: {tops}")


def parse_where(expr):
    for op in (">=", "<=", "!=", "==", ">", "<"):
        if op in expr:
            k, v = expr.split(op, 1)
            return k.strip(), op, v.strip()
    return None


def match(op, cell, val):
    if op in (">", "<", ">=", "<=") and _isnum(cell) and _isnum(val):
        c, v = float(cell), float(val)
        return {">": c > v, "<": c < v, ">=": c >= v, "<=": c <= v}[op]
    if op == "==":
        return cell == val
    if op == "!=":
        return cell != val
    return False


def do_rows(header, data, sel, where, limit):
    idx = list(range(len(header)))
    if sel:
        want = [s.strip() for s in sel.split(",")]
        idx = [header.index(w) for w in want if w in header]
    wj = None
    if where:
        parsed = parse_where(where)
        if not parsed:
            print(f"csvq: --where invalido: {where}", file=sys.stderr)
            return 2
        k, op, v = parsed
        if k not in header:
            print(f"csvq: columna '{k}' no existe", file=sys.stderr)
            return 2
        wj = (header.index(k), op, v)
    out = csv.writer(sys.stdout)
    out.writerow([header[j] for j in idx])
    n = 0
    for r in data:
        if wj and not (wj[0] < len(r) and match(wj[1], r[wj[0]], wj[2])):
            continue
        out.writerow([r[j] if j < len(r) else "" for j in idx])
        n += 1
        if limit and n >= limit:
            break
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="csvq")
    p.add_argument("file")
    p.add_argument("--cols", action="store_true")
    p.add_argument("--head", type=int)
    p.add_argument("--stats", action="store_true")
    p.add_argument("--select")
    p.add_argument("--where")
    p.add_argument("--count", action="store_true")
    a = p.parse_args(argv)

    if not os.path.isfile(a.file):
        print(f"csvq: no existe: {a.file}", file=sys.stderr)
        return 2
    header, data = load(a.file)
    if not header:
        print("csvq: CSV vacio", file=sys.stderr)
        return 2

    if a.count:
        print(len(data))
        return 0
    if a.cols:
        print("\n".join(header))
        return 0
    if a.stats:
        do_stats(header, data)
        return 0
    if a.select or a.where or a.head:
        return do_rows(header, data, a.select, a.where, a.head)
    do_schema(header, data)
    return 0


if __name__ == "__main__":
    sys.exit(main())

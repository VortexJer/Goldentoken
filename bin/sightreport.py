#!/usr/bin/env python3
"""sightreport - lee el report.json de las herramientas *sight sin reescribir json.load.

Autodescubre el report.json mas reciente (out*/report.json) y muestra una tabla
compacta: solo WARN/FAIL por defecto. Exit != 0 si hay algun FAIL.

Uso:
  sightreport [report.json] [--fails-only] [--all] [--check <id>] [--parts] [--pairs] [--json]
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


def _discover():
    cands = glob.glob("out*/report.json") + glob.glob("**/report.json", recursive=True)
    cands = list(dict.fromkeys(cands))
    if not cands:
        return None
    return max(cands, key=lambda p: os.path.getmtime(p))


def _checks(data):
    if isinstance(data, list):
        return data
    if not isinstance(data, dict):   # escalar top-level (numero/string/null)
        return []
    for key in ("checks", "validation", "results"):
        v = data.get(key)
        if isinstance(v, list):
            return v
        if isinstance(v, dict):
            if isinstance(v.get("checks"), list):
                return v["checks"]
            # esquema alternativo: checks = {id: {level,message,...}} -> normalizar a lista
            vals = [dict(x, id=x.get("id", k)) for k, x in v.items() if isinstance(x, dict)]
            if vals:
                return vals
    return []


def _lvl(c):
    return str(c.get("level") or c.get("status") or c.get("severity") or "?").upper()


def main():
    p = argparse.ArgumentParser(prog="sightreport")
    p.add_argument("report", nargs="?")
    p.add_argument("--fails-only", dest="fails_only", action="store_true")
    p.add_argument("--all", action="store_true", help="incluye PASS/INFO")
    p.add_argument("--check")
    p.add_argument("--parts", action="store_true")
    p.add_argument("--pairs", action="store_true")
    p.add_argument("--json", action="store_true")
    a = p.parse_args()

    path = _winpath(a.report) if a.report else _discover()
    if not path or not os.path.exists(path):
        print("sightreport: no encuentro report.json (pasa la ruta o corre desde el dir del build)", file=sys.stderr)
        return 2
    if os.path.isdir(path):
        print(f"sightreport: {path} es un directorio, no un report.json", file=sys.stderr)
        return 2

    try:
        with open(path, encoding="utf-8-sig") as f:   # tolera BOM
            data = json.load(f)
    except (json.JSONDecodeError, ValueError):
        print(f"sightreport: {os.path.basename(path)} corrupto o incompleto (JSON invalido)", file=sys.stderr)
        return 2

    checks = [c for c in _checks(data) if isinstance(c, dict)]  # ignora elementos no-dict (no crashear)
    if a.check:
        checks = [c for c in checks if isinstance(c, dict) and str(c.get("id", "")) == a.check]

    n_fail = sum(1 for c in checks if _lvl(c) in ("FAIL", "ERROR"))
    n_warn = sum(1 for c in checks if _lvl(c) in ("WARN", "WARNING"))

    # filtro compartido por texto y --json
    show = []
    for c in checks:
        lv = _lvl(c)
        if a.all or (a.fails_only and lv in ("FAIL", "ERROR")) or (not a.fails_only and lv in ("FAIL", "ERROR", "WARN", "WARNING")):
            show.append(c)

    if a.json:
        print(json.dumps({"report": path, "fails": n_fail, "warns": n_warn, "checks": show}, ensure_ascii=False, indent=2))
        return 1 if n_fail else 0

    print(f"# {os.path.relpath(path)} - {n_fail} FAIL, {n_warn} WARN, {len(checks)} checks")
    for c in show:
        print(f"  {_lvl(c):5} {str(c.get('id','')):24} {c.get('message','')}")
    if not show:
        print("  (sin FAIL/WARN)" if not a.all else "  (sin checks)")

    def _as_list(v):
        # 'parts'/'pairs' puede venir como lista, o como dict {name: {...}} -> normalizar a lista de dicts
        if isinstance(v, list):
            return [x for x in v if isinstance(x, dict)]
        if isinstance(v, dict):
            out = []
            for k, val in v.items():
                if isinstance(val, dict):
                    out.append({"name": k, **val})
            return out
        return []

    meta = data if isinstance(data, dict) else {}
    if a.parts:
        parts = _as_list(meta.get("parts"))
        print(f"\n# parts ({len(parts)})")
        for pt in parts:
            print(f"  {pt.get('name','?'):20} bbox={pt.get('bbox','?')} vol={pt.get('volume_mm3', pt.get('volume','?'))}")
    if a.pairs:
        pairs = _as_list(meta.get("pairs"))
        print(f"\n# pairs ({len(pairs)})")
        for pr in pairs:
            print(f"  {pr.get('a','?')} <> {pr.get('b','?')} overlap={pr.get('overlap_mm3','?')}")

    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())

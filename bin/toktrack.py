#!/usr/bin/env python3
"""toktrack - telemetria de tokens de un transcript de Claude Code (.jsonl).

Lee el campo message.usage de las lineas assistant (input/output/cache) y agrega
por sesion: coste real, uso de cache, top herramientas, y reintentos (tool_result
is_error). Medir para gestionar.

Uso:
  toktrack <transcript.jsonl> [--json]
  toktrack --dir <carpeta>   # resume todos los .jsonl de la carpeta
"""
import argparse
import glob
import json
import os
import sys
from collections import Counter

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def _winpath(p):
    if os.name == "nt" and len(p) > 2 and p[0] == "/" and p[2] == "/" and p[1].isalpha():
        return p[1].upper() + ":/" + p[3:]
    return p


def analyze(path):
    inp = out = cc = cr = 0
    turns = 0
    tools = Counter()
    errors = 0
    img_reads = 0
    def _num(x):
        try:
            return int(x)
        except (TypeError, ValueError):
            return 0
    with open(_winpath(path), encoding="utf-8-sig", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                o = json.loads(line)
            except Exception:
                continue
            msg = o.get("message", {}) if isinstance(o.get("message"), dict) else {}
            u = msg.get("usage") or {}
            if u:
                inp += _num(u.get("input_tokens", 0))
                out += _num(u.get("output_tokens", 0))
                cc += _num(u.get("cache_creation_input_tokens", 0))
                cr += _num(u.get("cache_read_input_tokens", 0))
                turns += 1
            content = msg.get("content")
            if isinstance(content, list):
                for b in content:
                    if not isinstance(b, dict):
                        continue
                    if b.get("type") == "tool_use":
                        tools[b.get("name", "?")] += 1
                    if b.get("type") == "tool_result":
                        if b.get("is_error"):
                            errors += 1
                        c = b.get("content")
                        s = json.dumps(c) if not isinstance(c, str) else c
                        if '"type": "image"' in s or '"type":"image"' in s:
                            img_reads += 1
    return {"file": os.path.basename(path), "turns": turns,
            "input": inp, "output": out, "cache_creation": cc, "cache_read": cr,
            "tools": dict(tools.most_common(12)), "tool_errors": errors, "image_reads": img_reads}


def show(a):
    real = a["input"] + a["output"] + a["cache_creation"] + round(a["cache_read"] * 0.1)
    cache_ratio = (a["cache_read"] / (a["input"] + a["cache_read"]) * 100) if (a["input"] + a["cache_read"]) else 0
    print(f"# {a['file']} - {a['turns']} turnos")
    print(f"  input={a['input']:>10}  output={a['output']:>9}  cache_write={a['cache_creation']:>9}  cache_read={a['cache_read']:>10}")
    print(f"  coste efectivo ~= {real:,} tok (cache_read a 0.1x)  |  cache hit ~= {cache_ratio:.0f}%")
    print(f"  lecturas de imagen: {a['image_reads']}  |  tool_results de error: {a['tool_errors']}")
    if a["tools"]:
        top = "  ".join(f"{k}:{v}" for k, v in a["tools"].items())
        print(f"  top tools: {top}")


def main():
    ap = argparse.ArgumentParser(prog="toktrack")
    ap.add_argument("transcript", nargs="?")
    ap.add_argument("--dir")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    paths = []
    if a.dir:
        paths = sorted(glob.glob(os.path.join(_winpath(a.dir), "*.jsonl")))
    elif a.transcript:
        paths = [a.transcript]
    else:
        ap.error("pasa un .jsonl o --dir")

    faltan = [p for p in paths if not os.path.isfile(_winpath(p))]
    if faltan:
        print(f"toktrack: no existe(n): {', '.join(faltan)}", file=sys.stderr)
        return 2
    if not paths:
        print("toktrack: no hay .jsonl que analizar", file=sys.stderr)
        return 2

    reports = [analyze(p) for p in paths]
    if a.json:
        print(json.dumps(reports, ensure_ascii=False, indent=2))
        return 0
    for r in reports:
        show(r)
    if len(reports) > 1:
        tot = sum(r["input"] + r["output"] + r["cache_creation"] + round(r["cache_read"] * 0.1) for r in reports)
        print(f"\n= {len(reports)} sesiones, coste efectivo total ~= {tot:,} tok, "
              f"{sum(r['image_reads'] for r in reports)} lecturas de imagen")
    return 0


if __name__ == "__main__":
    sys.exit(main())

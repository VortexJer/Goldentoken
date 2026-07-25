#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Investigación de AHORRO DE TOKENS por herramienta — 100% local, 0 tokens de IA.

Método (determinista, sin llamar al modelo):
  - IMÁGENES: tokens = round(w*h/750)  (fórmula oficial de Anthropic). Exacto.
  - TEXTO   : tokens ≈ chars/4. Para comparaciones texto-vs-texto el % de ahorro
              (raw-tool)/raw NO depende del divisor -> el porcentaje es robusto.
Cada fila compara el coste CRUDO (lo que gastarías sin la tool) contra el coste
con la TOOL, sobre fixtures realistas. No mide calidad (eso es parity.py); mide bytes.
"""
import json
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
BIN = os.path.join(REPO, "bin")
PY = sys.executable
FIX = os.path.join(HERE, "_bench_fix")
os.makedirs(FIX, exist_ok=True)

try:
    from PIL import Image, ImageDraw
except Exception:
    print("Falta Pillow (pip install pillow)"); sys.exit(1)


def toktext(s):
    return max(1, round(len(s) / 4))


def tokimg(w, h):
    return round(w * h / 750)


def run(tool, args):
    r = subprocess.run([PY, os.path.join(BIN, tool)] + args,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return (r.stdout or "") + (r.stderr or "")


ROWS = []  # (categoria, caso, raw_tok, tool_tok)


def row(cat, caso, raw, tool):
    ROWS.append((cat, caso, raw, tool))


# ---------------------------------------------------------------- IMG (fórmula exacta)
def img_png(name, w, h):
    p = os.path.join(FIX, name)
    im = Image.new("RGB", (w, h), (90, 92, 98))
    d = ImageDraw.Draw(im)
    for i in range(0, w, 137):
        d.line([(i, 0), (i, h)], fill=(120, 120, 128), width=2)
    im.save(p)
    return p


def img_view_out(path, mx):
    out = run("img.py", ["view", path, "--max", str(mx)])
    first = out.strip().splitlines()[0] if out.strip() else ""
    # "wrote <ruta> WxH (from ...)"
    import re
    m = re.search(r" (\d+)x(\d+) \(from", first)
    return (int(m.group(1)), int(m.group(2))) if m else (mx, mx)


IMG_CASES = [
    ("render solidsight 1600x1200", 1600, 1200),
    ("render 4K 3840x2160", 3840, 2160),
    ("foto ref movil 4032x3024", 4032, 3024),
]
for caso, w, h in IMG_CASES:
    p = img_png(f"img_{w}x{h}.png", w, h)
    dw, dh = img_view_out(p, 768)
    row("img view (768px)", caso, tokimg(w, h), tokimg(dw, dh))

# ---------------------------------------------------------------- RUNQ (logs reales)
def make_log(name, lines):
    p = os.path.join(FIX, name)
    open(p, "w", encoding="utf-8").write("\n".join(lines))
    return p


RUNQ_CASES = [
    ("build 300 mods + link error",
     [f"[compile] modulo_{i}.o ok" for i in range(300)] +
     ["ld: error: undefined symbol 'inject_fuel'", "make: *** Error 1"]),
    ("pytest 200 pass + 1 fail",
     [f"test_{i} PASSED" for i in range(200)] +
     ["test_x FAILED", "AssertionError: expected 5 got 4"]),
    ("servicio 200 heartbeats + fatal",
     ["INFO arrancando"] + [f"INFO heartbeat {i}" for i in range(200)] +
     ["WARNING: config 'max_connections' invalida", "FATAL: pool vacio, abortando"]),
]
for caso, lines in RUNQ_CASES:
    log = make_log("rq.log", lines)
    scr = os.path.join(FIX, "emit.py")
    open(scr, "w", encoding="utf-8").write(
        f"import sys;sys.stdout.write(open(r'{log}',encoding='utf-8').read());sys.exit(1)")
    tool_out = run("runq.py", ["--", PY, scr])
    raw = "\n".join(lines)
    row("runq (poda log)", caso, toktext(raw), toktext(tool_out))

# ---------------------------------------------------------------- PEEK (código grande)
def make_module(name, nfns):
    parts = ["import math, os, sys\n"]
    for i in range(nfns):
        parts.append(f"def funcion_util_{i}(a, b, c):\n"
                     f"    # hace algo con {i}\n"
                     f"    total = a + b * {i} - c\n"
                     f"    return total if total > 0 else 0\n")
    src = "\n".join(parts)
    p = os.path.join(FIX, name)
    open(p, "w", encoding="utf-8").write(src)
    return p, src


for caso, nfns in [("modulo 60 funciones", 60), ("modulo 150 funciones", 150)]:
    p, src = make_module(f"mod_{nfns}.py", nfns)
    tool_out = run("peek.py", [p])
    row("peek (esqueleto)", caso, toktext(src), toktext(tool_out))

# ---------------------------------------------------------------- JSONQ / SIGHTREPORT
report = {
    "meta": {"tool": "solidsight", "version": "1.4", "timestamp": "2026-07-25"},
    "checks": [
        {"id": f"chk_{i}", "level": ("FAIL" if i % 37 == 0 else "WARN" if i % 13 == 0 else "OK"),
         "part": f"pieza_{i}", "msg": f"detalle de la comprobacion numero {i} con texto explicativo"}
        for i in range(400)
    ],
    "parts": {f"pieza_{i}": {"volume": i * 1.5, "watertight": i % 5 != 0} for i in range(400)},
}
rep_path = os.path.join(FIX, "report.json")
json.dump(report, open(rep_path, "w", encoding="utf-8"), ensure_ascii=False)
raw_report = json.dumps(report, ensure_ascii=False)

# jsonq: sacar solo los checks que fallan
q = run("jsonq.py", [rep_path, "checks", "--where", "level=FAIL", "--pick", "id,part,msg"])
row("jsonq (slice)", "checks WHERE level=FAIL (de 400)", toktext(raw_report), toktext(q))

# sightreport: tabla compacta WARN/FAIL
sr = run("sightreport.py", ["--file", rep_path])
row("sightreport (tabla)", "report.json 400 checks -> solo WARN/FAIL", toktext(raw_report), toktext(sr))

# ---------------------------------------------------------------- EDITPRE (evita re-leer entero)
big_code = make_module("edit_target.py", 120)[1]
etarget = os.path.join(FIX, "edit_target.py")
ep = run("editpre.py", [etarget, "--old", "def funcion_util_60(a, b, c):"])
# crudo tipico: el edit falla y re-lees el fichero ENTERO para reintentar
row("editpre (preflight)", "validar un Edit en fichero de 120 fns", toktext(big_code), toktext(ep))

# ---------------------------------------------------------------- READ-GUARD (relectura evitada)
readme = os.path.join(REPO, "README.md")
rd_src = open(readme, encoding="utf-8").read()
row("read-guard (dedup)", "2a lectura de un fichero identico", toktext(rd_src), 0)

# ================================================================ INFORME
def pct(raw, tool):
    return 0.0 if raw <= 0 else round(100 * (raw - tool) / raw, 1)


print("\n# Investigación de ahorro de tokens (medición local, 0 tokens de IA)\n")
print("| categoría | caso | tok CRUDO | tok TOOL | ahorro |")
print("|---|---|---:|---:|---:|")
tot_raw = tot_tool = 0
for cat, caso, raw, tool in ROWS:
    tot_raw += raw
    tot_tool += tool
    print(f"| {cat} | {caso} | {raw:,} | {tool:,} | **{pct(raw, tool)}%** |")

print(f"\n**Ahorro agregado sobre estos casos:** "
      f"{tot_raw:,} -> {tot_tool:,} tok = **{pct(tot_raw, tot_tool)}%**")

# por categoría
print("\n## Por herramienta (media de ahorro)\n")
by = {}
for cat, caso, raw, tool in ROWS:
    by.setdefault(cat, []).append(pct(raw, tool))
print("| herramienta | casos | ahorro medio |")
print("|---|---:|---:|")
for cat, ps in by.items():
    print(f"| {cat} | {len(ps)} | **{round(sum(ps)/len(ps),1)}%** |")

out = os.path.join(HERE, "bench_savings_result.json")
json.dump([{"cat": c, "caso": k, "raw": r, "tool": t, "pct": pct(r, t)} for c, k, r, t in ROWS],
          open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(f"\n(resultados -> {out})")

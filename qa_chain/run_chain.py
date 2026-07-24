#!/usr/bin/env python3
"""Ejecuta el bucle real: por cada iteracion del manifest, sobreescribe
render.png (mismo nombre) y llama a `img view --hash`, cronometrando cada
invocacion y registrando tokens baseline vs tool."""
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = r"C:\Users\Joaquin ERE\Desktop\goldentokens\bin\img.py"
RDIR = os.path.join(HERE, "renders")
WORKING = os.path.join(RDIR, "render.png")
CACHE = os.path.join(os.path.expanduser("~"), ".img-cache.json")

# cache limpia para esta ruta especifica (no tocar otras entradas)
try:
    with open(CACHE, encoding="utf-8") as f:
        c = json.load(f)
except Exception:
    c = {}
c.pop(os.path.abspath(WORKING), None)
with open(CACHE, "w", encoding="utf-8") as f:
    json.dump(c, f)

with open(os.path.join(HERE, "manifest.json"), encoding="utf-8") as f:
    manifest = json.load(f)


def anthropic_tokens(w, h):
    total = w * h
    cap = 1192464
    maxside = 1568
    s = 1.0
    if max(w, h) > maxside:
        s = min(s, maxside / max(w, h))
    if total * s * s > cap:
        s = min(s, (cap / total) ** 0.5)
    eff = total * s * s
    return eff / 750.0


from PIL import Image

results = []
cum_baseline = 0.0
cum_tool = 0.0
for m in manifest:
    i = m["i"]
    shutil.copyfile(m["numbered"], WORKING)  # simula re-render con MISMO nombre
    # --- baseline: leer el PNG a resolucion completa ---
    with Image.open(WORKING) as im:
        w, h = im.size
    base_tok = anthropic_tokens(w, h)

    # --- tool: img view --hash, cronometrado ---
    t0 = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, BIN, "view", WORKING, "--hash"],
        capture_output=True, text=True,
    )
    ms = (time.perf_counter() - t0) * 1000
    out = proc.stdout.strip()
    unchanged = out.startswith("UNCHANGED")
    if unchanged:
        tool_tok = len(out) / 4.0  # solo texto de stdout, ni una imagen se lee
        derived_size = None
    else:
        mobj = re.search(r"(\d+)x(\d+) \(from", out)
        if not mobj:
            print(f"DEBUG iter {i}: stdout={out!r} stderr={proc.stderr!r} rc={proc.returncode}", file=sys.stderr)
            raise SystemExit(1)
        dw, dh = int(mobj.group(1)), int(mobj.group(2))
        derived_size = (dw, dh)
        tool_tok = anthropic_tokens(dw, dh) + len(out) / 4.0

    cum_baseline += base_tok
    cum_tool += tool_tok
    results.append(dict(
        i=i, dup=m["dup"], note=m["note"], src_size=(w, h), base_tok=round(base_tok, 1),
        tool_tok=round(tool_tok, 1), unchanged=unchanged, derived_size=derived_size,
        ms=round(ms, 1), stdout=out, returncode=proc.returncode, stderr=proc.stderr.strip(),
        cum_baseline=round(cum_baseline, 1), cum_tool=round(cum_tool, 1),
    ))

with open(os.path.join(HERE, "chain_results.json"), "w", encoding="utf-8") as f:
    json.dump(results, f, indent=2)

print(json.dumps(results, indent=2))
print()
print(f"TOTAL baseline_tok={cum_baseline:.1f} tool_tok={cum_tool:.1f} "
      f"saved_pct={100*(1-cum_tool/cum_baseline):.1f}%")

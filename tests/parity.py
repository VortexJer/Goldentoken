#!/usr/bin/env python3
"""parity - prueba CON-vs-SIN: demuestra que usar la tool da EL MISMO resultado
que NO usarla (el metodo crudo), no solo que ahorra tokens.

La pregunta del proyecto no es "¿ahorra?" sino "¿llego a la MISMA conclusion?".
Para las tools sin perdida (jsonq/editpre/runq/sightreport/peek/pathcheck/envkv/
toktrack) esto se demuestra a 0 tokens: se ejecuta el metodo CRUDO (leer todo /
salida completa / bytes on-disk) y el metodo CON TOOL, y se comprueba que la
informacion RELEVANTE PARA LA DECISION es identica.

Para `img` (downscale) la perdida es fisica: se mide cuantas features sobreviven
a cada resolucion -> ese es el piso R1 (el unico donde el juicio final lo das tu
mirando el original). Se reporta cuantitativamente, no se afirma paridad ciega.

    python tests/parity.py
"""
import json
import os
import re
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(ROOT, "bin")
PY = sys.executable
TMP = tempfile.mkdtemp(prefix="gt_parity_")
R = []


def run(tool, args, stdin=None):
    p = subprocess.run([PY, os.path.join(BIN, tool)] + args, input=stdin,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.stdout, p.stderr, p.returncode


def par(name, sin, con, equal=None):
    """Compara resultado SIN tool vs CON tool. equal: comparador (por defecto ==)."""
    ok = (sin == con) if equal is None else equal(sin, con)
    R.append((name, ok))
    print(("PARIDAD  " if ok else "DIVERGE  ") + name)
    if not ok:
        print(f"    SIN tool: {repr(sin)[:200]}")
        print(f"    CON tool: {repr(con)[:200]}")


print("=" * 70)
print("CON vs SIN — ¿la tool da el mismo resultado que el metodo crudo?")
print("=" * 70)

# ---------------------------------------------------------------- jsonq
# SIN: json.load + navegar a mano.  CON: jsonq.
data = {"validation": {"errors": [{"id": "e1", "msg": "a"}, {"id": "e2", "msg": "b"}]},
        "parts": [{"name": "cuerpo"}, {"name": "tapa"}, {"name": "eje"}]}
jf = os.path.join(TMP, "d.json"); json.dump(data, open(jf, "w"))
sin = [p["name"] for p in data["parts"]]
o, _, _ = run("jsonq.py", [jf, "parts[].name"])
con = o.split()
par("jsonq: nombres de parts == navegacion manual", sin, con)
sin_n = len(data["validation"]["errors"])
o, _, _ = run("jsonq.py", [jf, "validation.errors", "--len"])
par("jsonq: nº de errores == len manual", str(sin_n), o.strip())

# ---------------------------------------------------------------- editpre
# SIN: leer el fichero entero y sacar los bytes EXACTOS on-disk de esa region.
# CON: editpre.suggested_old_string. Deben ser identicos (byte a byte).
raw = b"def f():\n    x = \xe2\x80\x9chola\xe2\x80\x9d  # comilla curva\r\n    return x\n"
ef = os.path.join(TMP, "e.py"); open(ef, "wb").write(raw)
text = raw.decode("utf-8")
# SIN tool que FUNCIONA: releer y copiar los bytes EXACTOS que casan tu busqueda
# (comillas curvas reales del disco, SIN el fin de linea porque tu --old no lo pedia).
linea_disco = text.split("\n")[1].rstrip("\r")   # '    x = "hola"  # comilla curva' (curvas)
o, _, _ = run("editpre.py", [ef, "--old", '    x = "hola"  # comilla curva', "--json"])
con = json.loads(o).get("suggested_old_string", "")
par("editpre: bytes sugeridos == bytes reales on-disk (comilla curva, sin releer todo)",
    linea_disco, con)

# ---------------------------------------------------------------- runq
# SIN: ver la salida COMPLETA (todas las lineas).  CON: runq podado.
# Paridad = TODA linea de error de la salida cruda sigue presente con la tool.
prog = ("import sys\n"
        "for i in range(200): print('info linea', i)\n"
        "print('ERROR: algo se rompio en el paso 3')\n"
        "print('Traceback (most recent call last):')\n"
        "print('ValueError: dato invalido')\n"
        "sys.exit(1)\n")
pf = os.path.join(TMP, "p.py"); open(pf, "w").write(prog)
crudo = subprocess.run([PY, pf], capture_output=True, text=True)
full = (crudo.stdout + crudo.stderr).splitlines()
ERR = re.compile(r"error|traceback|valueerror", re.IGNORECASE)
errores_crudos = [l for l in full if ERR.search(l)]
o, _, rc = run("runq.py", ["--", PY, pf])
con_lineas = o.splitlines()
sobreviven = all(any(ec in cl for cl in con_lineas) for ec in errores_crudos)
par("runq: TODA linea de error de la salida cruda sobrevive", True, sobreviven)
par("runq: propaga el MISMO exit code que el crudo", crudo.returncode, rc)

# ---------------------------------------------------------------- sightreport
# SIN: escanear todos los checks y decidir pass/fail.  CON: sightreport.
checks = [{"level": "PASS", "id": "a", "message": "ok"},
          {"level": "FAIL", "id": "open_net", "message": "net abierta"},
          {"level": "WARN", "id": "clear", "message": "holgura"},
          {"level": "PASS", "id": "b", "message": "ok"}]
rf = os.path.join(TMP, "report.json"); json.dump({"checks": checks}, open(rf, "w"))
sin_fails = sorted(c["id"] for c in checks if c["level"] in ("FAIL", "ERROR"))
sin_verdict = 1 if sin_fails else 0
o, _, rc = run("sightreport.py", [rf])
con_fails = sorted(re.findall(r"FAIL\s+(\S+)", o))
par("sightreport: MISMO conjunto de FAIL que el escaneo manual", sin_fails, con_fails)
par("sightreport: MISMO veredicto pass/fail (exit code)", sin_verdict, rc)

# ---------------------------------------------------------------- peek
# SIN: leer el fichero ENTERO y localizar cada def/class.  CON: peek skeleton.
# Paridad = NINGUN simbolo se pierde (todos aparecen con su nº de linea correcto).
src = ("import os\n\n"
       "def alpha(x):\n    return x\n\n"
       "class Motor:\n    def arranca(self):\n        pass\n\n"
       "def omega():\n    return 9\n")
sf = os.path.join(TMP, "s.py"); open(sf, "w").write(src)
sin_syms = {}
for i, ln in enumerate(src.splitlines(), 1):
    m = re.match(r"\s*(def|class)\s+(\w+)", ln)
    if m:
        sin_syms[m.group(2)] = i
o, _, _ = run("peek.py", [sf])
# extraer simbolo->linea del output de peek
con_syms = {}
for ln in o.splitlines():
    m = re.match(r"\s*L(\d+)\s+\w+\s+(?:def|class)\s+(\w+)", ln)
    if m:
        con_syms[m.group(2)] = int(m.group(1))
par("peek: TODOS los def/class (y su linea) que veria leyendo entero", sin_syms, con_syms)

# ---------------------------------------------------------------- pathcheck
# SIN: os.path.exists a mano por cada ruta.  CON: pathcheck.
rutas = [sf, os.path.join(TMP, "noexiste.txt"), TMP]
sin_ex = [os.path.exists(r) for r in rutas]
o, _, _ = run("pathcheck.py", ["--json"] + rutas)
con_ex = [x["exists"] for x in json.loads(o)]
par("pathcheck: MISMOS veredictos de existencia", sin_ex, con_ex)

# ---------------------------------------------------------------- envkv
# SIN: leer .env a mano.  CON: envkv get. Y set idempotente NO pierde otras claves.
envf = os.path.join(TMP, ".env")
open(envf, "w").write("A=uno\nB=dos\n# comentario\nC=tres\n")
run("envkv.py", ["set", "B", "DOS_NUEVO", "--file", envf])   # actualizar B
# SIN tool: parse manual tras el set
manual = {}
for ln in open(envf):
    ln = ln.strip()
    if ln and not ln.startswith("#") and "=" in ln:
        k, v = ln.split("=", 1); manual[k] = v
par("envkv: A y C intactas tras actualizar B (no pierde claves)",
    {"A": "uno", "C": "tres"}, {"A": manual.get("A"), "C": manual.get("C")})
o, _, _ = run("envkv.py", ["get", "B", "--file", envf])
par("envkv: get(B) == valor actualizado", "DOS_NUEVO", o.strip())

# ---------------------------------------------------------------- toktrack
# SIN: sumar usage a mano.  CON: toktrack.
lines = []
tot_in = tot_out = 0
for i in range(5):
    u = {"input_tokens": 100 + i, "output_tokens": 10 + i}
    tot_in += u["input_tokens"]; tot_out += u["output_tokens"]
    lines.append(json.dumps({"message": {"usage": u, "content": []}}))
tf = os.path.join(TMP, "t.jsonl"); open(tf, "w").write("\n".join(lines) + "\n")
o, _, _ = run("toktrack.py", [tf, "--json"])
d = json.loads(o)[0]
par("toktrack: suma input == suma manual", tot_in, d["input"])
par("toktrack: suma output == suma manual", tot_out, d["output"])

# ---------------------------------------------------------------- img (LOSSY - R1)
# Aqui SI hay perdida fisica. No afirmo paridad: MIDO cuantas features sobreviven
# al downscale, para cuantificar el piso R1 (el unico juicio que das tu mirando).
print("\n" + "-" * 70)
print("img downscale (R1) — perdida FISICA, se MIDE el piso (no se afirma paridad ciega).")
print("Rejillas de distinto PASO sobre un render 2000px; % = contraste conservado tras reducir.\n")


def _contrast(path, max_px, row_frac):
    """Contraste (desv.tipica) de una fila tras downscale. ~0 = la rejilla colapso a gris
    (detalle PERDIDO); alto = el patron sigue distinguible."""
    im = Image.open(path).convert("L")
    if max_px:
        s = max_px / max(im.size)
        im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)
    a = np.asarray(im).astype(float)
    return float(a[int(a.shape[0] * row_frac)].std())


# render 2000x300: 3 rejillas de distinto PASO (grueso 40px / medio 12px / fino 6px)
W, Hh = 2000, 300
im = Image.new("L", (W, Hh), 210)
px = im.load()
bandas = [(0.2, 40, "paso 40px"), (0.5, 12, "paso 12px"), (0.8, 6, "paso 6px")]
for yf, pitch, _ in bandas:
    y0 = int(Hh * yf) - 30
    for y in range(y0, y0 + 60):
        for x in range(W):
            if (x // (pitch // 2)) % 2 == 0:
                px[x, y] = 20
grat = os.path.join(TMP, "grat.png"); im.save(grat)

full_c = {yf: _contrast(grat, 0, yf) for yf, _, _ in bandas}
print(f"    {'resolucion':10} | " + " | ".join(f"{name:12}" for _, _, name in bandas))
for mx in (0, 1200, 900, 768, 640, 512, 384):
    etiqueta = "full-res" if mx == 0 else f"{mx}px"
    cols = []
    for yf, _, _ in bandas:
        c = _contrast(grat, mx, yf)
        frac = c / full_c[yf] if full_c[yf] else 0
        estado = "OK   " if frac > 0.5 else ("debil" if frac > 0.15 else "PERD ")
        cols.append(f"{estado} {frac*100:3.0f}%")
    print(f"    {etiqueta:10} | " + " | ".join(f"{c:12}" for c in cols))
print("\n    Lectura: el paso GRUESO conserva contraste hasta muy abajo; el FINO colapsa a")
print("    gris (0%) = lo verias 'liso' cuando no lo es -> piso R1. Guia: >=512 geometria /")
print("    768+ texto / `img crop` detalle fino. El juicio final fino lo das TU releyendo")
print("    el original (img_redirect SIEMPRE lo ofrece). No se afirma paridad donde no la hay.")

# =========================================================================
n_ok = sum(1 for _, ok in R if ok)
print("\n" + "=" * 70)
print(f"PARIDAD deterministica (0 tokens): {n_ok}/{len(R)} tools dan el MISMO resultado que sin usarlas")
if n_ok != len(R):
    for name, ok in R:
        if not ok:
            print("  DIVERGE: " + name)
print("img = perdida fisica medida arriba (R1, documentado): tu juzgas el detalle fino.")
sys.exit(0 if n_ok == len(R) else 1)

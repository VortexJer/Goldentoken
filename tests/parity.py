#!/usr/bin/env python3
"""parity - prueba CON-vs-SIN a lo ANCHO de la dificultad: simple / normal / dificil / extremo.

La pregunta del proyecto: no "¿ahorra?" sino "¿llego a la MISMA conclusion que SIN la
tool?" — y eso hay que probarlo en casos faciles Y complicados, no en uno solo.

Para cada tool se ejecuta el metodo CRUDO (leer todo / salida completa / bytes on-disk /
calculo a mano) y el metodo CON TOOL, y se comprueba que la info relevante para la
decision es identica. 0 tokens de LLM (todo deterministico).

`img` (downscale) es perdida FISICA: se mide el piso R1 con rejillas de distinto paso.

    python tests/parity.py
"""
import json
import os
import re
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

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
_cur = "?"


def run(tool, args, stdin=None):
    p = subprocess.run([PY, os.path.join(BIN, tool)] + args, input=stdin,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.stdout, p.stderr, p.returncode


def par(nivel, name, sin, con, equal=None):
    ok = (sin == con) if equal is None else equal(sin, con)
    R.append((_cur, nivel, name, ok))
    tag = "PARIDAD " if ok else "DIVERGE "
    print(f"  [{nivel:7}] {tag} {name}")
    if not ok:
        print(f"      SIN: {repr(sin)[:180]}")
        print(f"      CON: {repr(con)[:180]}")


def head(tool):
    global _cur
    _cur = tool
    print(f"\n### {tool}")


def w(name, data, mode="w"):
    p = os.path.join(TMP, name)
    if isinstance(data, bytes):
        open(p, "wb").write(data)
    else:
        open(p, mode, encoding="utf-8", newline="").write(data)
    return p


print("=" * 72)
print("CON vs SIN — misma conclusion que el metodo crudo, en simple/normal/dificil/extremo")
print("=" * 72)

# ============================================================ jsonq
head("jsonq")
# simple: clave plana
f = w("j1.json", json.dumps({"version": "3.2.1", "ok": True}))
o, _, _ = run("jsonq.py", [f, "version", "--raw"])
par("simple", "clave plana == valor real", "3.2.1", o.strip())
# normal: array con []
obj = {"parts": [{"name": "a"}, {"name": "b"}, {"name": "c"}]}
f = w("j2.json", json.dumps(obj))
par("normal", "parts[].name == extraccion manual",
    [p["name"] for p in obj["parts"]], run("jsonq.py", [f, "parts[].name"])[0].split())
# dificil: where + pick sobre array anidado
obj = {"items": [{"n": "x", "t": "hole"}, {"n": "y", "t": "boss"}, {"n": "z", "t": "hole"}]}
f = w("j3.json", json.dumps(obj))
sin = [i["n"] for i in obj["items"] if i["t"] == "hole"]
o, _, _ = run("jsonq.py", [f, "items", "--where", ".t==hole", "--pick", "n"])
con = [json.loads(l)["n"] for l in o.splitlines() if l.strip()]
par("dificil", "where+pick == filtrado manual", sin, con)
# dificil: JSONL con lineas mixtas
f = w("j4.jsonl", '{"type":"tool_use","name":"Read"}\n{"type":"text"}\n{"type":"tool_use","name":"Bash"}\n')
sin = ["Read", "Bash"]
o, _, _ = run("jsonq.py", [f, "--where", ".type==tool_use", "--pick", "name"])
con = [json.loads(l)["name"] for l in o.splitlines() if l.strip()]
par("dificil", "JSONL where+pick == scan manual", sin, con)
# extremo: fichero con BOM UTF-8 (Windows) -> mismo valor que sin BOM
f = w("j5.json", b"\xef\xbb\xbf" + b'{"n": 42}')
o, _, _ = run("jsonq.py", [f, "n", "--raw"])
par("extremo", "JSON con BOM == mismo valor (42)", "42", o.strip())
# extremo: unicode profundo
obj = {"a": {"b": {"c": {"d": "\u00f1o\u00f1o \u2764"}}}}
f = w("j6.json", json.dumps(obj, ensure_ascii=False))
o, _, _ = run("jsonq.py", [f, "a.b.c.d", "--raw"])
par("extremo", "anidado+unicode == valor real", "\u00f1o\u00f1o \u2764", o.strip())

# ============================================================ editpre
head("editpre")
def _editpre_case(nivel, raw_bytes, old, esperado):
    f = w("ep.bin", raw_bytes)
    o, _, _ = run("editpre.py", [f, "--old", old, "--json"])
    con = json.loads(o).get("suggested_old_string", "")
    par(nivel, f"bytes on-disk exactos ({nivel})", esperado, con)
# simple: match unico plano
_editpre_case("simple", b"uno\ndos\ntres\n", "dos", "dos")
# normal: comillas curvas cp1252 -> devuelve las curvas reales
_editpre_case("normal", 'x = \u201chola\u201d\n'.encode("utf-8"), 'x = "hola"', 'x = \u201chola\u201d')
# dificil: CRLF/LF MIXTO -> bytes reales (sin reinyectar \r global)
_editpre_case("dificil", b"a\r\nlinea dos\nlinea tres\r\n", "linea dos\nlinea tres", "linea dos\nlinea tres")
# dificil: guion largo em-dash
_editpre_case("dificil", "rango 1\u20142\n".encode("utf-8"), "rango 1-2", "rango 1\u20142")
# extremo: old empieza por @ literal (decorador) sin fichero homonimo
f = w("deco.py", "class F:\n    @cached_property\n    def g(self): pass\n")
o, _, _ = run("editpre.py", [f, "--old", "@cached_property", "--json"])
par("extremo", "@literal encontrado (no lo trata como fichero)",
    True, json.loads(o).get("exact_match"))
# extremo: ambiguo -> mismo recuento que contar a mano
f = w("amb.txt", "z\nz\nz\nz\n")
o, _, _ = run("editpre.py", [f, "--old", "z", "--json"])
par("extremo", "nº de ocurrencias == conteo manual", 4, json.loads(o).get("occurrences"))

# ============================================================ runq
head("runq")
def _runq_prog(nivel, body, exit_code, label):
    f = w("rq.py", body + f"\nimport sys; sys.exit({exit_code})\n")
    crudo = subprocess.run([PY, f], capture_output=True, text=True, encoding="utf-8", errors="replace")
    full = (crudo.stdout + crudo.stderr).splitlines()
    ERR = re.compile(r"error|traceback|exception|fail|panic|\u2718|npm err|crashloop", re.IGNORECASE)
    err_crudos = [l for l in full if ERR.search(l)]
    o, _, rc = run("runq.py", ["--", PY, f])
    con = o.splitlines()
    sob = all(any(ec in cl for cl in con) for ec in err_crudos)
    par(nivel, f"toda linea de error sobrevive ({label})", True, sob)
    par(nivel, f"mismo exit code ({label})", crudo.returncode, rc)
# simple: sin errores, exit 0
_runq_prog("simple", "print('todo ok')\nprint('listo')", 0, "sin error")
# normal: error enterrado en ruido
_runq_prog("normal", "\n".join([f"print('info {i}')" for i in range(120)]) +
           "\nprint('ERROR: fallo en paso 7')", 1, "error enterrado")
# dificil: error solo en stderr + traceback
_runq_prog("dificil", "\n".join([f"print('log {i}')" for i in range(80)]) +
           "\nimport sys; print('Traceback (most recent call last):', file=sys.stderr)"
           "\nprint('ValueError: x', file=sys.stderr)", 1, "stderr+traceback")
# dificil: marcadores no estandar (npm/K8s) con acentos
_runq_prog("dificil", "print('construcción en curso')\nprint('npm ERR! code ELIFECYCLE')"
           "\nprint('Reason: CrashLoopBackOff')", 1, "npm/k8s+acentos")
# extremo: exit!=0 SIN marcador reconocible -> red de seguridad (no oculta nada)
f = w("rq2.py", "\n".join([f"print('raro {i}')" for i in range(100)]) + "\nimport sys; sys.exit(3)")
crudo = subprocess.run([PY, f], capture_output=True, text=True)
o, _, rc = run("runq.py", ["--", PY, f])
ultima_crudo = crudo.stdout.splitlines()[-1]
par("extremo", "exit!=0 sin marcador: ultima linea presente (red seguridad)",
    True, ultima_crudo in o)
par("extremo", "mismo exit code sin marcador", 3, rc)

# ============================================================ sightreport
head("sightreport")
def _sr_case(nivel, doc, label):
    f = w("rep.json", json.dumps(doc))
    checks = doc if isinstance(doc, list) else doc.get("checks", [])
    if isinstance(checks, dict):
        checks = [dict(v, id=v.get("id", k)) for k, v in checks.items()]
    sin_fails = sorted(str(c.get("id")) for c in checks
                       if str(c.get("level", c.get("status", ""))).upper() in ("FAIL", "ERROR"))
    o, _, rc = run("sightreport.py", [f])
    con_fails = sorted(re.findall(r"(?:FAIL|ERROR)\s+(\S+)", o))
    par(nivel, f"mismo conjunto FAIL ({label})", sin_fails, con_fails)
    par(nivel, f"mismo veredicto pass/fail ({label})", 1 if sin_fails else 0, rc)
# simple: todo pasa
_sr_case("simple", {"checks": [{"level": "PASS", "id": "a", "message": "ok"}]}, "todo pass")
# normal: mezcla FAIL/WARN/PASS
_sr_case("normal", {"checks": [{"level": "FAIL", "id": "net", "message": "x"},
                               {"level": "WARN", "id": "clr", "message": "y"},
                               {"level": "PASS", "id": "z", "message": "w"}]}, "mezcla")
# dificil: lista top-level
_sr_case("dificil", [{"level": "FAIL", "id": "top1", "message": "m"},
                     {"level": "PASS", "id": "top2", "message": "m"}], "lista top-level")
# dificil: checks como dict keyed-by-id + claves de nivel alternativas
_sr_case("dificil", {"checks": {"c1": {"status": "ERROR", "message": "e"},
                                "c2": {"status": "PASS", "message": "p"}}}, "dict+status")
# extremo: varios FAIL desordenados
_sr_case("extremo", {"checks": [{"level": "FAIL", "id": "b"}, {"level": "PASS", "id": "a"},
                                {"level": "FAIL", "id": "d"}, {"level": "WARN", "id": "c"}]}, "multi-FAIL")

# ============================================================ peek
head("peek")
def _peek_case(nivel, fname, src, label):
    f = w(fname, src)
    # nombres reales que veria leyendo el fichero ENTERO
    nombres = set(re.findall(r"(?:def|class|function)\s+(\w+)", src))
    nombres |= set(re.findall(r"const\s+(\w+)\s*=", src))
    o, _, _ = run("peek.py", [f])
    # paridad: cada nombre real aparece en el esqueleto (ninguno perdido)
    perdidos = {n for n in nombres if not re.search(rf"\b{re.escape(n)}\b", o)}
    par(nivel, f"ningun simbolo perdido ({label})", set(), perdidos)
# simple: dos funciones
_peek_case("simple", "a.py", "def uno():\n    pass\ndef dos():\n    pass\n", "2 def")
# normal: clase con metodos + import
_peek_case("normal", "b.py", "import os\nclass Motor:\n    def run(self):\n        pass\ndef libre():\n    return 1\n", "clase+libre")
# dificil: muchos simbolos
src = "".join(f"def f{i}(x):\n    return x\n" for i in range(40))
_peek_case("dificil", "c.py", src, "40 funciones")
# extremo: JS con function/class/const-arrow
js = "export function alpha(){}\nclass Beta{}\nexport const gamma = () => 1\n"
_peek_case("extremo", "d.js", js, "js mixto")

# ============================================================ pathcheck
head("pathcheck")
d1 = w("pc.txt", "x"); ddir = os.path.join(TMP, "sub"); os.makedirs(ddir, exist_ok=True)
casos = [
    ("simple", [d1], "existente"),
    ("normal", [d1, os.path.join(TMP, "nope.txt")], "existe+falta"),
    ("dificil", [ddir, os.path.join(TMP, "a", "b", "c.txt"), d1], "dir+profundo+file"),
    ("extremo", ["Z:/no/such.txt", d1], "unidad inexistente"),
]
for nivel, rutas, label in casos:
    sin = [os.path.exists(r if not r.startswith("Z:") else r) for r in rutas]
    o, _, _ = run("pathcheck.py", ["--json"] + rutas)
    con = [x["exists"] for x in json.loads(o)]
    par(nivel, f"mismos veredictos exists ({label})", sin, con)

# ============================================================ envkv
head("envkv")
# simple: get de clave existente
f = w(".env1", "TOKEN=abc123\n")
par("simple", "get == valor real", "abc123", run("envkv.py", ["get", "TOKEN", "--file", f])[0].strip())
# normal: set idempotente actualiza sin duplicar
f = w(".env2", "A=1\nB=2\n")
run("envkv.py", ["set", "A", "99", "--file", f])
run("envkv.py", ["set", "A", "99", "--file", f])
manual = [l for l in open(f) if l.startswith("A=")]
par("normal", "set idempotente: A aparece 1 vez", 1, len(manual))
par("normal", "get(A) == actualizado", "99", run("envkv.py", ["get", "A", "--file", f])[0].strip())
# dificil: preserva comentarios y otras claves
f = w(".env3", "# cabecera\nX=10\n# nota\nY=20\nZ=30\n")
run("envkv.py", ["set", "Y", "200", "--file", f])
txt = open(f).read()
par("dificil", "comentarios preservados", True, "# cabecera" in txt and "# nota" in txt)
par("dificil", "X y Z intactas tras tocar Y", ("10", "30"),
    (next(l.split("=")[1].strip() for l in open(f) if l.startswith("X=")),
     next(l.split("=")[1].strip() for l in open(f) if l.startswith("Z="))))
# extremo: valor que contiene '='
f = w(".env4", "")
run("envkv.py", ["set", "URL", "a=b=c", "--file", f])
par("extremo", "valor con '=' round-trip", "a=b=c", run("envkv.py", ["get", "URL", "--file", f])[0].strip())

# ============================================================ toktrack
head("toktrack")
def _tok_case(nivel, recs, label):
    f = w("t.jsonl", "\n".join(json.dumps(r) for r in recs) + "\n")
    ti = to = 0
    for r in recs:
        u = r.get("message", {}).get("usage", {})
        ti += u.get("input_tokens", 0) or 0
        to += u.get("output_tokens", 0) or 0
    o, _, _ = run("toktrack.py", [f, "--json"])
    d = json.loads(o)[0]
    par(nivel, f"suma input == manual ({label})", ti, d["input"])
    par(nivel, f"suma output == manual ({label})", to, d["output"])
# simple
_tok_case("simple", [{"message": {"usage": {"input_tokens": 100, "output_tokens": 10}}}], "1 turno")
# normal: varios turnos + tool_use
_tok_case("normal", [{"message": {"usage": {"input_tokens": 100 + i, "output_tokens": 5 + i},
                                  "content": [{"type": "tool_use", "name": "Read"}]}} for i in range(6)], "6 turnos")
# dificil: cache fields presentes (no deben contarse como input/output)
_tok_case("dificil", [{"message": {"usage": {"input_tokens": 50, "output_tokens": 5,
                                             "cache_read_input_tokens": 9000,
                                             "cache_creation_input_tokens": 200}}}], "con cache")

# ============================================================ ESTRES (muchos casos generados)
# Cada tool vs un ORACULO manual, en decenas de entradas aleatorias/grandes/limite. 0 tokens.
import random
random.seed(20260724)
head("ESTRES jsonq")
# 40 docs aleatorios con ruta anidada -> jsonq == navegacion Python
def _dig(d, path):
    cur = d
    for p in path.split("."):
        cur = cur[p]
    return cur
fallos = 0
for _ in range(40):
    depth = random.randint(1, 4)
    keys = [random.choice("abcdefg") for _ in range(depth)]
    val = random.choice([random.randint(-1000, 1000), round(random.uniform(-9, 9), 2),
                         "".join(random.choice("xyz09") for _ in range(5))])
    doc = val
    for k in reversed(keys):
        doc = {k: doc}
    f = w("st.json", json.dumps(doc))
    o, _, _ = run("jsonq.py", [f, ".".join(keys), "--raw"])
    if o.strip() != str(val):
        fallos += 1
par("estres", "40 docs anidados aleatorios == navegacion Python", 0, fallos)
# array gigante: contar == len real
big = {"xs": list(range(5000))}
f = w("big.json", json.dumps(big))
par("estres", "array de 5000 elementos: --len == 5000", "5000", run("jsonq.py", [f, "xs", "--len"])[0].strip())
# where numerico sobre 200 registros
recs = [{"n": random.randint(0, 9)} for _ in range(200)]
f = w("big.jsonl", "\n".join(json.dumps(r) for r in recs) + "\n")
sin = sum(1 for r in recs if r["n"] == 5)
o, _, _ = run("jsonq.py", [f, "--where", ".n==5", "--pick", "n"])
con = len([l for l in o.splitlines() if l.strip()])
par("estres", "where==5 sobre 200 regs == conteo manual", sin, con)

head("ESTRES runq")
# 30 logs: error en posicion aleatoria + exit aleatorio -> error sobrevive + exit igual
fallos_err = fallos_exit = 0
for _ in range(30):
    n = random.randint(20, 400)
    pos = random.randint(0, n - 1)
    ec = random.choice([0, 1, 2, 3, 127])
    lines = [f"print('info {i}')" for i in range(n)]
    marca = f"MARCADOR_ERROR_{random.randint(1000,9999)}"
    lines[pos] = f"print('ERROR fatal: {marca}')"
    body = "\n".join(lines) + f"\nimport sys; sys.exit({ec})\n"
    sf = w("stq.py", body)
    o, _, rc = run("runq.py", ["--", PY, sf])
    if marca not in o:
        fallos_err += 1
    if rc != ec:
        fallos_exit += 1
par("estres", "30 logs: el marcador de error SIEMPRE sobrevive", 0, fallos_err)
par("estres", "30 logs: exit code SIEMPRE identico", 0, fallos_exit)

head("ESTRES sightreport")
fallos_fail = fallos_verd = 0
for _ in range(30):
    k = random.randint(1, 40)
    checks = [{"level": random.choice(["PASS", "FAIL", "WARN", "ERROR", "INFO"]),
               "id": f"c{i}", "message": "m"} for i in range(k)]
    f = w("strep.json", json.dumps({"checks": checks}))
    sin_fails = sorted(c["id"] for c in checks if c["level"] in ("FAIL", "ERROR"))
    o, _, rc = run("sightreport.py", [f])
    con_fails = sorted(re.findall(r"(?:FAIL|ERROR)\s+(\S+)", o))
    if sin_fails != con_fails:
        fallos_fail += 1
    if (1 if sin_fails else 0) != rc:
        fallos_verd += 1
par("estres", "30 reports: mismo conjunto FAIL que scan manual", 0, fallos_fail)
par("estres", "30 reports: mismo veredicto pass/fail", 0, fallos_verd)

head("ESTRES editpre")
# 25 ficheros con saltos MIXTOS + substring objetivo -> bytes sugeridos == oraculo on-disk
def _ondisk(text, sub_lf):
    tlf = text.replace("\r\n", "\n")
    idx = tlf.find(sub_lf)
    if idx < 0:
        return None
    # reconstruir bytes reales (mismo algoritmo de referencia, independiente)
    orig_start = None; lf_i = 0; i = 0; n = len(text)
    while True:
        if lf_i == idx and orig_start is None:
            orig_start = i
        if lf_i == idx + len(sub_lf):
            return text[orig_start:i]
        if i >= n:
            break
        if text[i] == "\r" and i + 1 < n and text[i + 1] == "\n":
            i += 2
        else:
            i += 1
        lf_i += 1
    return text[orig_start:] if orig_start is not None else None
fallos_ep = 0
for _ in range(25):
    nlines = random.randint(3, 8)
    parts = []
    for j in range(nlines):
        eol = random.choice(["\n", "\r\n"])
        parts.append(f"linea numero {j} contenido {random.randint(0,99)}{eol}")
    text = "".join(parts)
    # elegir 1-2 lineas consecutivas como objetivo (en forma LF)
    a = random.randint(0, nlines - 2)
    sub_lf = "".join(p.replace("\r\n", "\n") for p in parts[a:a + 2]).rstrip("\n")
    f = w("sted.bin", text.encode("utf-8"))
    o, _, _ = run("editpre.py", [f, "--old", sub_lf, "--json"])
    con = json.loads(o).get("suggested_old_string", "")
    if con != _ondisk(text, sub_lf):
        fallos_ep += 1
par("estres", "25 ficheros EOL-mixto: bytes sugeridos == oraculo on-disk", 0, fallos_ep)

head("ESTRES peek")
fallos_pk = 0
for _ in range(15):
    nfns = random.randint(5, 60)
    nombres = [f"fn_{random.randint(0,99999)}_{j}" for j in range(nfns)]
    src = "".join(f"def {nm}(a, b):\n    return a\n" for nm in nombres)
    f = w("stpk.py", src)
    o, _, _ = run("peek.py", [f])
    perdidos = [nm for nm in nombres if nm not in o]
    if perdidos:
        fallos_pk += 1
par("estres", "15 modulos (hasta 60 funcs): ningun simbolo perdido", 0, fallos_pk)

head("ESTRES envkv")
# 20 secuencias de sets aleatorios -> estado final == oraculo dict
fallos_ev = 0
for _ in range(20):
    f = w("stenv.env", "")
    oracle = {}
    for _ in range(random.randint(1, 15)):
        k = "K" + str(random.randint(0, 5))
        v = "v" + str(random.randint(0, 999))
        run("envkv.py", ["set", k, v, "--file", f])
        oracle[k] = v
    # comparar cada clave via get
    bad = False
    for k, v in oracle.items():
        got, _, _ = run("envkv.py", ["get", k, "--file", f])
        if got.strip() != v:
            bad = True
    if bad:
        fallos_ev += 1
par("estres", "20 secuencias de sets: estado final == oraculo dict", 0, fallos_ev)

head("ESTRES toktrack")
fallos_tk = 0
for _ in range(15):
    recs = []
    ti = to = 0
    for _ in range(random.randint(1, 50)):
        a = random.randint(0, 5000); b = random.randint(0, 500)
        ti += a; to += b
        recs.append({"message": {"usage": {"input_tokens": a, "output_tokens": b,
                                            "cache_read_input_tokens": random.randint(0, 99999)}}})
    f = w("sttok.jsonl", "\n".join(json.dumps(r) for r in recs) + "\n")
    o, _, _ = run("toktrack.py", [f, "--json"])
    d = json.loads(o)[0]
    if d["input"] != ti or d["output"] != to:
        fallos_tk += 1
par("estres", "15 transcripts aleatorios: sumas input/output == oraculo", 0, fallos_tk)

# ============================================================ refprep
head("refprep")
from PIL import ImageDraw as _ID
# simple: measure envolvente == bbox manual del rectangulo dibujado
rect = (100, 80, 260, 220)  # x0,y0,x1,y1
im = Image.new("RGB", (400, 300), (0, 200, 40)); _ID.Draw(im).rectangle(rect, fill=(180, 90, 60))
gp = os.path.join(TMP, "green.png"); im.save(gp)
w_px_manual = rect[2] - rect[0] + 1
h_px_manual = rect[3] - rect[1] + 1
o, _, _ = run("refprep.py", ["measure", gp, "--scale-mm-px", "1.0", "--bg", "green"])
m_w = int(re.search(r"ancho\s*=\s*(\d+) px", o).group(1))
m_h = int(re.search(r"alto\s*=\s*(\d+) px", o).group(1))
par("simple", "measure ancho px == bbox manual", w_px_manual, m_w)
par("normal", "measure alto px == bbox manual", h_px_manual, m_h)
# dificil: silhouette -> fraccion de sujeto == area manual / frame
frac_manual = round((w_px_manual * h_px_manual) / (400 * 300) * 100, 1)
o, _, _ = run("refprep.py", ["silhouette", gp, "--bg", "green"])
frac_tool = float(re.search(r"sujeto=([\d.]+)%", o).group(1))
par("dificil", "silhouette %sujeto ~= area manual", True, abs(frac_manual - frac_tool) < 1.0)
# extremo: fondo ruidoso -> AMBOS (crudo y tool) fallan la segmentacion; la tool AVISA
noisy = w("noisy.png", b"")
Image.fromarray((np.random.rand(300, 300, 3) * 255).astype("uint8")).save(noisy)
o, e, _ = run("refprep.py", ["silhouette", noisy, "--bg", "auto"])
par("extremo", "fondo imposible: la tool AVISA (no finge exito)", True, "AVISO" in (o + e))

# ============================================================ waitfor
head("waitfor")
import socket
import threading
# puerto ABIERTO: un socket escuchando (connect_ex==0 sin necesidad de accept)
srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
srv.bind(("127.0.0.1", 0)); srv.listen(4)
oport = srv.getsockname()[1]
def _manual_open(p):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.settimeout(1)
    r = s.connect_ex(("127.0.0.1", p)); s.close(); return r == 0
sin_abierto = _manual_open(oport)
_, _, rc = run("waitfor.py", ["--port", str(oport), "--timeout", "3", "--interval", "1"])
par("normal", "waitfor 'listo' == socket manual abierto", sin_abierto, rc == 0)
srv.close()
# puerto CERRADO: nadie escucha
cs = socket.socket(); cs.bind(("127.0.0.1", 0)); cport = cs.getsockname()[1]; cs.close()
sin_cerrado = _manual_open(cport)
_, _, rc = run("waitfor.py", ["--port", str(cport), "--timeout", "1", "--interval", "1"])
par("dificil", "waitfor 'timeout' == socket manual cerrado", sin_cerrado, rc == 0)

# ============================================================ HOOKS (paridad de comportamiento)
HOOKS = os.path.join(ROOT, "hooks")
def hrun(name, payload):
    p = subprocess.run([PY, os.path.join(HOOKS, name)], input=json.dumps(payload),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.stdout

head("shell_guard")
# paridad = lo VALIDO nunca se bloquea (agente procede igual que sin hook); solo footguns
validos = [("Bash", "ls -la /c/Users"), ("Bash", "git status"), ("PowerShell", "Get-ChildItem"),
           ("PowerShell", 'git commit -m "arregla a && b"'), ("Bash", "python bin/img.py view x.png"),
           ("PowerShell", "npm install")]
bloqueos_validos = sum(1 for t, c in validos if "deny" in hrun("shell_guard.py", {"tool_name": t, "tool_input": {"command": c}}))
par("normal", "0 falsos positivos sobre comandos validos", 0, bloqueos_validos)
footguns = [("PowerShell", "cd x && ls"), ("PowerShell", "head -5 f.txt"), ("Bash", "cat C:\\Users\\x\\f.txt")]
cazados = sum(1 for t, c in footguns if "deny" in hrun("shell_guard.py", {"tool_name": t, "tool_input": {"command": c}}))
par("dificil", "footguns (que fallarian igual) todos cazados con fix", len(footguns), cazados)

head("read_guard")
rgf = w("rg.txt", "contenido original")
sess = {"tool_name": "Read", "tool_input": {"file_path": rgf}, "session_id": "parity_rg"}
o1 = hrun("read_guard.py", sess)                       # 1a vez: info nueva -> permitido
o2 = hrun("read_guard.py", sess)                       # 2a identica -> bloqueada (ya en contexto)
w("rg.txt", "contenido CAMBIADO ahora")                # cambia el contenido
o3 = hrun("read_guard.py", sess)                       # info nueva otra vez -> permitido
par("simple", "1a lectura (info nueva) permitida == sin hook", "", o1.strip())
par("normal", "re-lectura identica bloqueada (0 info nueva perdida)", True, "deny" in o2)
par("dificil", "tras cambiar contenido, permitido de nuevo (misma info que sin hook)", "", o3.strip())

head("img_redirect")
# pequena -> pasa igual que sin hook; grande -> redirige pero SIEMPRE ofrece el original
small = w("small.png", b""); Image.new("RGB", (300, 300), (10, 20, 30)).save(small)
big = w("big.png", b""); Image.new("RGB", (1400, 1000), (10, 20, 30)).save(big)
o_small = hrun("img_redirect.py", {"tool_name": "Read", "tool_input": {"file_path": small}})
o_big = hrun("img_redirect.py", {"tool_name": "Read", "tool_input": {"file_path": big}})
par("simple", "imagen pequena pasa igual que sin hook", "", o_small.strip())
par("normal", "imagen grande redirige (R1) PERO ofrece el original",
    True, "deny" in o_big and "original" in o_big)

head("output_cap")
# advisory (PostToolUse): NO altera la salida -> no puede cambiar ninguna conclusion
big_out = {"tool_name": "Bash", "tool_response": {"stdout": "x" * 9000}}
o = hrun("output_cap.py", big_out)
par("simple", "no es un gate: no emite permissionDecision (no altera salida)",
    True, "permissionDecision" not in o)
par("normal", "solo aconseja usar runq (additionalContext)", True, "additionalContext" in o and "runq" in o)

# ============================================================ img (LOSSY - R1)
print("\n### img (downscale, R1) — perdida FISICA: se MIDE el piso (no se afirma paridad ciega)")
print("Rejillas de distinto PASO sobre render 2000px; % = contraste conservado tras reducir.\n")


def _contrast(path, max_px, row_frac):
    im = Image.open(path).convert("L")
    if max_px:
        s = max_px / max(im.size)
        im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)
    a = np.asarray(im).astype(float)
    return float(a[int(a.shape[0] * row_frac)].std())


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
grat = w("grat.png", b"")
im.save(grat)
full_c = {yf: _contrast(grat, 0, yf) for yf, _, _ in bandas}
print(f"    {'resolucion':10} | " + " | ".join(f"{n:12}" for _, _, n in bandas))
for mx in (0, 1200, 900, 768, 640, 512, 384):
    et = "full-res" if mx == 0 else f"{mx}px"
    cols = []
    for yf, _, _ in bandas:
        frac = (_contrast(grat, mx, yf) / full_c[yf]) if full_c[yf] else 0
        estado = "OK   " if frac > 0.5 else ("debil" if frac > 0.15 else "PERD ")
        cols.append(f"{estado} {frac*100:3.0f}%")
    print(f"    {et:10} | " + " | ".join(f"{c:12}" for c in cols))
print("\n    El paso FINO colapsa a gris por debajo de ~512px = lo verias 'liso' sin serlo.")
print("    Guia R1: >=512 geometria / 768+ texto / `img crop` detalle fino; el original")
print("    a un clic (img_redirect siempre lo ofrece). No se afirma paridad donde no la hay.")

# ============================================================ resumen
print("\n" + "=" * 72)
tools = {}
for tool, nivel, name, ok in R:
    tools.setdefault(tool, []).append(ok)
n_ok = sum(1 for *_, ok in R if ok)
for tool, oks in tools.items():
    print(f"  {tool:12} {sum(oks)}/{len(oks)} paridad")
print(f"\nPARIDAD deterministica (0 tokens): {n_ok}/{len(R)} casos con-vs-sin identicos "
      f"(simple/normal/dificil/extremo)")
if n_ok != len(R):
    for tool, nivel, name, ok in R:
        if not ok:
            print(f"  DIVERGE [{nivel}] {tool}: {name}")
print("\nNO parity-testables aqui (son wrappers de ACCION, no de informacion):")
print("  - skillreload: envuelve pip install; ci-await: envuelve gh/PyPI. No hay 'conclusion'")
print("    que comparar; su correctness (rutas, fallos limpios) esta en tests/test_all.py.")
print("img = perdida fisica medida arriba (R1); el detalle fino lo juzgas releyendo el original.")
base = set(t.replace("ESTRES ", "") for t in tools)
print(f"\nCobertura: {len(base)} tools con paridad medible (incl. lotes de ESTRES con cientos de")
print(f"iteraciones internas) + img(R1) + 2 wrappers de accion = 17/17 tools. {n_ok}/{len(R)} checks OK.")
print("Paridad-con-IA (subagentes, aparte): ver AI-PARITY en RISK-TRACKING (11/12; solo 512px-holes rompe = R1).")
sys.exit(0 if n_ok == len(R) else 1)

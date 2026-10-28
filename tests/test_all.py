#!/usr/bin/env python3
"""test_all - bateria maestra de goldentokens: CLIs + hooks, angulos normal + extremo.

Hermetica: fixtures en un temp dir; las tools que tocan red/pip se prueban SOLO en su
ruta de fallo controlado (no instalan ni salen a internet). Sin Traceback en ningun
fallo esperado = contrato de "errores limpios".

    python tests/test_all.py            # todo
    python tests/test_all.py -v         # imprime salida de los que fallan
"""
import json
import os
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(ROOT, "bin")
HOOKS = os.path.join(ROOT, "hooks")
PY = sys.executable
VERBOSE = "-v" in sys.argv
TMP = tempfile.mkdtemp(prefix="gt_all_")
os.environ["GOLDENTOKENS_SAVINGS_LOG"] = os.path.join(TMP, "test-savings.jsonl")
os.environ["TMP"] = os.environ["TEMP"] = os.environ["TMPDIR"] = TMP

RESULTS = []


def _run(script, args, stdin=None, base=BIN):
    r = subprocess.run([PY, os.path.join(base, script)] + args, input=stdin,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout, r.stderr, r.returncode


def check(name, cond, out="", err=""):
    RESULTS.append((name, bool(cond)))
    tag = "PASS" if cond else "FAIL"
    print(f"{tag}  {name}")
    if not cond and VERBOSE:
        for label, blob in (("stdout", out), ("stderr", err)):
            if blob:
                print(f"      --{label}--")
                for ln in blob.splitlines()[:15]:
                    print("      " + ln)


def no_tb(*blobs):
    return not any("Traceback" in (b or "") for b in blobs)


def section(title):
    print(f"\n===== {title} =====")


# ---------- fixtures ----------
def _png(name, size, color, draw=None):
    im = Image.new("RGB", size, color)
    if draw:
        draw(ImageDraw.Draw(im))
    p = os.path.join(TMP, name)
    im.save(p)
    return p


BIG = _png("big.png", (2000, 2000), (40, 42, 46),
           lambda d: d.rectangle([400, 400, 1600, 1600], fill=(150, 152, 156)))
SMALL = _png("small.png", (300, 300), (90, 120, 150))
GREY = _png("grey.png", (900, 900), (180, 180, 180))


# =========================================================================
section("img (P0)")

# view normal
o, e, rc = _run("img.py", ["view", GREY, "--max", "512"])
check("img view normal -> wrote", rc == 0 and "wrote" in o, o, e)

# view MSYS path (/c/Users/...)
msys = "/" + GREY[0].lower() + GREY[2:].replace("\\", "/")
o, e, rc = _run("img.py", ["view", msys, "--max", "400"])
check("img view ruta MSYS /c/...", rc == 0 and "wrote" in o, o, e)

# view inexistente -> error limpio
o, e, rc = _run("img.py", ["view", os.path.join(TMP, "nope.png")])
check("img view inexistente -> limpio (rc=1, sin traceback)", rc == 1 and no_tb(e), o, e)

# crop normal
o, e, rc = _run("img.py", ["crop", BIG, "--box", "400,400,600,600", "--max", "400"])
check("img crop normal", rc == 0 and "wrote" in o, o, e)

# crop fuera de limites -> error limpio (rc=2)
o, e, rc = _run("img.py", ["crop", BIG, "--box", "9000,9000,100,100"])
check("img crop fuera de limites -> limpio rc=2", rc == 2 and no_tb(e), o, e)

# grid
o, e, rc = _run("img.py", ["grid", GREY, "--step", "150", "--max", "600"])
check("img grid", rc == 0 and "wrote" in o, o, e)

# montage N=8 -> rejilla (no fila unica)
paths8 = [_png(f"m{i}.png", (300, 300), (100 + i * 12, 100, 100)) for i in range(8)]
o, e, rc = _run("img.py", ["montage"] + paths8)
check("img montage N=8 -> rejilla 3x", rc == 0 and "rejilla 3x" in o, o, e)

# montage 1 solo
o, e, rc = _run("img.py", ["montage", GREY])
check("img montage 1 imagen", rc == 0 and "wrote" in o, o, e)

# convert --rgb --max
o, e, rc = _run("img.py", ["convert", BIG, "--rgb", "--max", "256"])
check("img convert rgb+max", rc == 0 and "wrote" in o, o, e)

# hash por pixeles: re-guardar identico -> UNCHANGED
h = _png("h.png", (900, 900), (50, 90, 130))
_run("img.py", ["view", h, "--hash"])
Image.new("RGB", (900, 900), (50, 90, 130)).save(h)  # mismos pixeles, re-escrito
o, e, rc = _run("img.py", ["view", h, "--hash"])
check("img --hash por pixeles (re-save identico -> UNCHANGED)", "UNCHANGED" in o, o, e)

# hash cambia si cambian pixeles
Image.new("RGB", (900, 900), (51, 90, 130)).save(h)
o, e, rc = _run("img.py", ["view", h, "--hash"])
check("img --hash detecta cambio real de pixeles", "UNCHANGED" not in o, o, e)

# diff: aguja de 8px NO se pierde + AVISO localizado
bneedle = _png("bneedle.png", (2000, 2000), (40, 42, 46),
               lambda d: (d.rectangle([400, 400, 1600, 1600], fill=(150, 152, 156)),
                          d.ellipse([1000, 1000, 1008, 1008], fill=(0, 0, 0))))
o, e, rc = _run("img.py", ["diff", BIG, bneedle])
m = json.loads([l for l in o.splitlines() if "metricas" in l][0].split("metricas: ")[1])
check("img diff detecta aguja de 8px (n>0)", m.get("px_divergentes_n", 0) > 0, o, e)
check("img diff AVISA cambio localizado", "cambio LOCALIZADO" in o, o, e)
check("img diff mide a resolucion alta (1600)", m.get("res_medida", "").startswith("1600"), o, e)

# diff identicas -> sin falso aviso
o, e, rc = _run("img.py", ["diff", BIG, BIG])
check("img diff identicas -> sin falso aviso de aguja", "cambio LOCALIZADO" not in o, o, e)


# =========================================================================
section("jsonq")

j_obj = os.path.join(TMP, "o.json")
json.dump({"parts": [{"name": "a", "t": "hole"}, {"name": "b", "t": "boss"}]}, open(j_obj, "w"))
o, e, rc = _run("jsonq.py", [j_obj, "parts[].name"])
lines = o.split()
check("jsonq ruta.puntos[] (strings raw sin comillas)", rc == 0 and "a" in lines and "b" in lines, o, e)

o, e, rc = _run("jsonq.py", [j_obj, "parts", "--where", ".t==hole", "--pick", "name"])
check("jsonq where/pick sobre array anidado", '"a"' in o and '"b"' not in o, o, e)

o, e, rc = _run("jsonq.py", [j_obj, "parts", "--len"])
check("jsonq --len", o.strip() == "2", o, e)

# JSONL
j_l = os.path.join(TMP, "l.jsonl")
open(j_l, "w").write('{"type":"tool_use","name":"Read"}\n{"type":"text"}\n')
o, e, rc = _run("jsonq.py", [j_l, "--where", ".type==tool_use", "--pick", "name"])
check("jsonq JSONL where/pick", '"Read"' in o, o, e)

# malformado -> aviso a stderr
bad = os.path.join(TMP, "bad.json"); open(bad, "w").write("{ no json ]")
o, e, rc = _run("jsonq.py", [bad, "x"])
check("jsonq malformado -> aviso stderr", ("no es JSON" in e or "no parseable" in e) and no_tb(e), o, e)

# schema
o, e, rc = _run("jsonq.py", ["schema", j_obj])
check("jsonq schema", rc == 0 and "parts" in o, o, e)

# stdin
o, e, rc = _run("jsonq.py", ["-", "a"], stdin='{"a":42}')
check("jsonq stdin", "42" in o, o, e)

# --group: agregacion tipo Counter (sustituye a un python -c json.load)
j_g = os.path.join(TMP, "g.json")
json.dump([{"t": "block", "res": ["a", "b"]}, {"t": "block", "res": ["a"]},
           {"t": "allow", "res": ["c"], "on": False}], open(j_g, "w"))
o, e, rc = _run("jsonq.py", [j_g, "[]", "--group", "t"])
check("jsonq --group cuenta por valor", rc == 0 and "2  block" in o and "1  allow" in o, o, e)
o, e, rc = _run("jsonq.py", [j_g, "--group", "t"])  # DWIM: array top-level sin ruta
check("jsonq --group DWIM (array sin ruta)", rc == 0 and "sobre 3 registros" in o, o, e)
o, e, rc = _run("jsonq.py", [j_g, "[]", "--group", "res"])  # lista -> cuenta por elemento
check("jsonq --group sobre lista cuenta cada elemento", rc == 0 and "2  a" in o, o, e)
o, e, rc = _run("jsonq.py", [j_g, "[]", "--group", "t", "--top", "1"])
check("jsonq --group --top acota + avisa del resto", rc == 0 and "1 grupos mas" in o, o, e)
# --where booleano (antes fallaba: str(True)!='true')
o, e, rc = _run("jsonq.py", [j_g, "[]", "--where", ".on==false", "--pick", "t"])
check("jsonq --where booleano (.on==false)", rc == 0 and o.count("allow") == 1 and "block" not in o, o, e)


# =========================================================================
section("editpre")

f_lf = os.path.join(TMP, "lf.txt"); open(f_lf, "w", newline="").write("uno\ndos\ntres\n")
o, e, rc = _run("editpre.py", [f_lf, "--old", "dos"])
check("editpre match unico -> OK rc=0", rc == 0 and "OK" in o, o, e)

o, e, rc = _run("editpre.py", [f_lf, "--old", "NO_EXISTE"])
check("editpre no encontrado -> rc=1 limpio", rc == 1 and no_tb(e), o, e)

# comillas curvas -> sugiere bytes exactos
f_cur = os.path.join(TMP, "cur.txt")
open(f_cur, "w", encoding="utf-8").write('say \u201chola\u201d ok\n')  # comillas tipograficas
o, e, rc = _run("editpre.py", [f_cur, "--old", 'say "hola"'])
check("editpre comillas curvas -> CASI + sugerencia", "CASI" in o and "\u201c" in o, o, e)

# CRLF
f_crlf = os.path.join(TMP, "crlf.txt")
open(f_crlf, "wb").write(b"line one\r\nline two\r\nline three\r\n")
o, e, rc = _run("editpre.py", [f_crlf, "--old", "line one\nline two", "--json"])
d = json.loads(o)
check("editpre CRLF -> suggested lleva \\r\\n", "\r\n" in d.get("suggested_old_string", ""), o, e)

# ambiguo
f_amb = os.path.join(TMP, "amb.txt"); open(f_amb, "w").write("x\nx\nx\n")
o, e, rc = _run("editpre.py", [f_amb, "--old", "x"])
check("editpre ambiguo -> avisa", "AMBIGUO" in o, o, e)


# =========================================================================
section("runq")

def _runq(lines, exit_code, extra=None):
    body = "; ".join(f"print({l!r})" for l in lines) + f"; import sys; sys.exit({exit_code})"
    return _run("runq.py", (extra or []) + ["--", PY, "-c", body])

noise = [f"info paso {i}" for i in range(30)]
o, e, rc = _runq(noise + ["npm ERR! code ELIFECYCLE"], 1)
check("runq conserva 'npm ERR!'", "npm ERR! code ELIFECYCLE" in (o + e), o, e)
o, e, rc = _runq(noise + ["Reason: CrashLoopBackOff"], 1)
check("runq conserva 'CrashLoopBackOff'", "CrashLoopBackOff" in (o + e), o, e)
o, e, rc = _runq(noise + ["svc: Main process exited status=203"], 1)
check("runq conserva 'Main process exited'", "Main process exited" in (o + e), o, e)
o, e, rc = _runq([f"raro {i}" for i in range(80)] + ["katastrophe 0xDEAD"], 3)
check("runq red de seguridad (exit!=0 sin marcador -> AVISO + cola)",
      "AVISO" in (o + e) and "katastrophe 0xDEAD" in (o + e), o, e)
o, e, rc = _runq(noise, 0, extra=["--last", "4"])
check("runq exito -> SIGUE podando", "ocultas" in (o + e), o, e)
check("runq propaga exit code real", rc == 0, o, e)
o, e, rc = _runq(noise + ["ValueError: x"], 1)
check("runq exit!=0 con marcador -> poda normal (sin red seguridad)",
      "ValueError: x" in (o + e) and "AVISO" not in (o + e), o, e)


# =========================================================================
section("sightreport")

rep = os.path.join(TMP, "report.json")
json.dump({"checks": [
    {"level": "FAIL", "id": "open_net", "message": "net abierta"},
    {"level": "WARN", "id": "clearance", "message": "holgura baja"},
    {"level": "PASS", "id": "ok1", "message": "bien"},
]}, open(rep, "w"))
o, e, rc = _run("sightreport.py", [rep])
check("sightreport default -> FAIL/WARN, rc=1 por FAIL", rc == 1 and "open_net" in o and "ok1" not in o, o, e)
o, e, rc = _run("sightreport.py", [rep, "--all"])
check("sightreport --all incluye PASS", "ok1" in o, o, e)
o, e, rc = _run("sightreport.py", [rep, "--fails-only"])
check("sightreport --fails-only oculta WARN", "open_net" in o and "clearance" not in o, o, e)
o, e, rc = _run("sightreport.py", [rep, "--json"])
d = json.loads(o)
check("sightreport --json respeta filtro (solo FAIL/WARN)", d["fails"] == 1 and len(d["checks"]) == 2, o, e)

# lista top-level
lst = os.path.join(TMP, "lst.json")
json.dump([{"level": "FAIL", "id": "z", "message": "m"}], open(lst, "w"))
o, e, rc = _run("sightreport.py", [lst])
check("sightreport lista top-level", rc == 1 and "z" in o, o, e)

# corrupto -> limpio rc=2
corr = os.path.join(TMP, "corr.json"); open(corr, "w").write("{ trunc")
o, e, rc = _run("sightreport.py", [corr])
check("sightreport corrupto -> rc=2 limpio", rc == 2 and no_tb(e), o, e)


# =========================================================================
section("peek")

pf = os.path.join(TMP, "mod.py")
open(pf, "w").write("import os\n\ndef foo(x):\n    return x\n\nclass Bar:\n    def m(self):\n        pass\n")
o, e, rc = _run("peek.py", [pf])
check("peek .py lista def/class/import con linea", rc == 0 and "foo" in o and "Bar" in o and "L1" in o, o, e)
o, e, rc = _run("peek.py", [pf, "--grep", "return"])
check("peek --grep", "match" in o and "return x" in o, o, e)
o, e, rc = _run("peek.py", [os.path.join(TMP, "nope.py")])
check("peek inexistente -> rc=2 limpio", rc == 2 and no_tb(e), o, e)


# =========================================================================
section("pathcheck")

o, e, rc = _run("pathcheck.py", [GREY])
check("pathcheck existente -> OK rc=0", rc == 0 and "OK" in o, o, e)
o, e, rc = _run("pathcheck.py", [os.path.join(TMP, "no", "such", "file.png")])
check("pathcheck inexistente -> NO + ancestro, rc=1", rc == 1 and "NO" in o and "cercano" in o, o, e)
o, e, rc = _run("pathcheck.py", [GREY, "--json"])
check("pathcheck --json", json.loads(o)[0]["exists"] is True, o, e)


# =========================================================================
section("envkv")

envf = os.path.join(TMP, ".env")
o, e, rc = _run("envkv.py", ["set", "API_KEY", "abc123", "--file", envf])
check("envkv set (anadir)", "anadido" in o, o, e)
o, e, rc = _run("envkv.py", ["set", "API_KEY", "xyz789", "--file", envf])
check("envkv set idempotente (actualiza, no duplica)", "actualizado" in o, o, e)
# comprobar que no duplico
n_keys = sum(1 for ln in open(envf) if ln.startswith("API_KEY="))
check("envkv no duplica la clave", n_keys == 1, "", "")
o, e, rc = _run("envkv.py", ["get", "API_KEY", "--file", envf])
check("envkv get devuelve valor actualizado", o.strip() == "xyz789", o, e)
o, e, rc = _run("envkv.py", ["has", "NOPE", "--file", envf])
check("envkv has ausente -> no, rc=1", rc == 1 and "no" in o, o, e)
# valor largo (>8) para verificar enmascarado; los cortos pasan por diseno
_run("envkv.py", ["set", "SECRET", "supersecretvalue123", "--file", envf])
o, e, rc = _run("envkv.py", ["list", "--file", envf])
check("envkv list enmascara secreto largo (>8)", "SECRET=" in o and "supersecretvalue123" not in o and "..." in o, o, e)


# =========================================================================
section("toktrack")

tr = os.path.join(TMP, "t.jsonl")
lines = [
    json.dumps({"message": {"role": "assistant",
                            "usage": {"input_tokens": 100, "output_tokens": 50,
                                      "cache_read_input_tokens": 900, "cache_creation_input_tokens": 20},
                            "content": [{"type": "tool_use", "name": "Read"},
                                        {"type": "tool_use", "name": "Bash"}]}}),
    json.dumps({"message": {"role": "user",
                            "content": [{"type": "tool_result", "is_error": True, "content": "boom"}]}}),
]
open(tr, "w", encoding="utf-8").write("\n".join(lines) + "\n")
o, e, rc = _run("toktrack.py", [tr])
check("toktrack agrega turnos/cache/tools", rc == 0 and "cache hit" in o and "Read" in o, o, e)
o, e, rc = _run("toktrack.py", [tr, "--json"])
d = json.loads(o)[0]
check("toktrack --json cuenta tool_errors", d["tool_errors"] == 1 and d["tools"]["Read"] == 1, o, e)


# =========================================================================
section("refprep")

# green-screen limpio -> segmenta bien, sin aviso
gs = _png("gs.png", (400, 400), (30, 200, 40),
          lambda d: d.rectangle([150, 150, 250, 250], fill=(180, 90, 60)))
o, e, rc = _run("refprep.py", ["silhouette", gs, "--bg", "green"])
check("refprep green-screen -> silueta sin aviso", rc == 0 and "wrote" in o and "AVISO" not in (o + e), o, e)

# fondo ruidoso -> AVISO (fail-loud)
noisy = os.path.join(TMP, "noisy.png")
Image.fromarray((np.random.rand(400, 400, 3) * 255).astype("uint8")).save(noisy)
o, e, rc = _run("refprep.py", ["silhouette", noisy, "--bg", "auto"])
check("refprep fondo ruidoso -> AVISO de segmentacion", "AVISO" in (o + e), o, e)

# measure
o, e, rc = _run("refprep.py", ["measure", gs, "--scale-mm-px", "2.0", "--bg", "green"])
check("refprep measure -> ancho/alto en mm", rc == 0 and "mm" in o, o, e)


# =========================================================================
section("tools de red/pip (solo ruta de fallo controlado)")

# waitfor: puerto cerrado, timeout corto -> rc=1 limpio
o, e, rc = _run("waitfor.py", ["--port", "1", "--host", "127.0.0.1", "--timeout", "1", "--interval", "1"])
check("waitfor puerto cerrado -> timeout rc=1 limpio", rc == 1 and no_tb(e), o, e)
o, e, rc = _run("waitfor.py", [])
check("waitfor sin args -> error de uso (no crash)", rc != 0 and no_tb(e), o, e)

# skillreload: --dir inexistente -> pip falla limpio (no instala nada)
o, e, rc = _run("skillreload.py", ["fantasma", "--dir", os.path.join(TMP, "no_pkg_dir")])
check("skillreload dir inexistente -> falla limpio (rc!=0, sin traceback)", rc != 0 and no_tb(e), o, e)

# ci-await: repo inexistente / gh ausente, timeout 1 -> rc!=0 limpio
o, e, rc = _run("ci-await.py", ["--repo", "gt-nonexistent/xxx", "--timeout", "1", "--interval", "1"])
check("ci-await repo/gh no valido -> rc!=0 limpio", rc != 0 and no_tb(e), o, e)


# =========================================================================
section("HOOKS")

def hook(name, payload):
    return _run(name, [], stdin=json.dumps(payload), base=HOOKS)

# --- shell_guard ---
o, e, rc = hook("shell_guard.py", {"tool_name": "PowerShell", "tool_input": {"command": "cd x && ls"}})
check("shell_guard: && real -> deny", "deny" in o, o, e)
o, e, rc = hook("shell_guard.py", {"tool_name": "PowerShell", "tool_input": {"command": 'git commit -m "a && b"'}})
check("shell_guard: && dentro de comillas -> NO deny", "deny" not in o, o, e)
o, e, rc = hook("shell_guard.py", {"tool_name": "PowerShell", "tool_input": {"command": "head -5 f.txt"}})
check("shell_guard: 'head' en PS -> deny con equivalente", "deny" in o and "Get-Content" in o, o, e)
o, e, rc = hook("shell_guard.py", {"tool_name": "Bash", "tool_input": {"command": "cat C:\\Users\\x\\f.txt"}})
check("shell_guard: ruta backslash sin comillar en Bash -> deny", "deny" in o, o, e)
o, e, rc = hook("shell_guard.py", {"tool_name": "Bash", "tool_input": {"command": "ls -la /c/Users"}})
check("shell_guard: comando Bash normal -> sin output (pasa)", o.strip() == "", o, e)
o, e, rc = hook("shell_guard.py", {"tool_name": "PowerShell", "tool_input": {"command": "Get-ChildItem"}})
check("shell_guard: PS normal -> sin output (pasa)", o.strip() == "", o, e)

# --- read_guard --- (dedup por contenido, no por nombre)
rgf = os.path.join(TMP, "rg.txt"); open(rgf, "w").write("contenido A\n" * 4000)   # ~48KB: compensa
_rgt = os.path.join(TMP, "rg_transcript.jsonl")
open(_rgt, "w").write(json.dumps({"type": "assistant", "message": {"usage": {
    "cache_read_input_tokens": 100000, "cache_creation_input_tokens": 0, "input_tokens": 0}}}) + "\n")
sess = {"tool_name": "Read", "tool_input": {"file_path": rgf}, "session_id": "sess_test_all",
        "transcript_path": _rgt}
o1, e1, _ = hook("read_guard.py", sess)  # primera -> cachea, pasa
o2, e2, _ = hook("read_guard.py", sess)  # segunda identica -> deny
check("read_guard: 1a lectura pasa", o1.strip() == "", o1, e1)
check("read_guard: 2a lectura identica -> deny", "deny" in o2, o2, e2)
open(rgf, "w").write("contenido B DISTINTO\n" * 4000)  # cambia el contenido
o3, e3, _ = hook("read_guard.py", sess)
check("read_guard: tras cambiar contenido -> PASA (dedup por sha, no nombre)", o3.strip() == "", o3, e3)
# lectura por rango -> nunca interfiere
o4, e4, _ = hook("read_guard.py", {**sess, "tool_input": {"file_path": rgf, "offset": 5, "limit": 10}})
check("read_guard: lectura por rango -> no interfiere", o4.strip() == "", o4, e4)

# --- img_redirect ---
o, e, rc = hook("img_redirect.py", {"tool_name": "Read", "tool_input": {"file_path": BIG}})
check("img_redirect: imagen grande -> deny + derivado", "deny" in o and "img-redirect" in o, o, e)
if "deny" in o:
    reason = json.loads(o)["hookSpecificOutput"]["permissionDecisionReason"]
    # el derivado que sugiere debe existir en disco
    import re as _re
    mderiv = _re.search(r"LEE ESTA -> (\S+)", reason)
    check("img_redirect: el derivado sugerido existe en disco",
          bool(mderiv) and os.path.isfile(mderiv.group(1)), reason, "")
    check("img_redirect: SIEMPRE ofrece releer el original", "el original" in reason, reason, "")
o, e, rc = hook("img_redirect.py", {"tool_name": "Read", "tool_input": {"file_path": SMALL}})
check("img_redirect: imagen pequena -> sin output (pasa)", o.strip() == "", o, e)
o, e, rc = hook("img_redirect.py", {"tool_name": "Read", "tool_input": {"file_path": pf}})
check("img_redirect: no-imagen -> sin output (pasa)", o.strip() == "", o, e)

# --- output_cap ---
o, e, rc = hook("output_cap.py", {"tool_name": "Bash", "tool_response": {"stdout": "x" * 9000}})
check("output_cap: salida enorme -> additionalContext sugiere runq", "additionalContext" in o and "runq" in o, o, e)
o, e, rc = hook("output_cap.py", {"tool_name": "Bash", "tool_response": {"stdout": "corto"}})
check("output_cap: salida corta -> sin output", o.strip() == "", o, e)


# =========================================================================
section("HIGH de la flota adversarial (15 bugs reales)")

# 1) img grid --step negativo -> antes bucle infinito; ahora rc=2 inmediato
o, e, rc = _run("img.py", ["grid", GREY, "--step", "-10"])
check("img grid --step negativo -> rc=2 (no cuelga)", rc == 2 and "step" in (o + e), o, e)

# 2) jsonq BOM UTF-8 -> antes 'invalido'; ahora parsea
bom = os.path.join(TMP, "bom.json"); open(bom, "wb").write(b"\xef\xbb\xbf{\"a\":1}")
o, e, rc = _run("jsonq.py", [bom, "a"])
check("jsonq BOM UTF-8 -> parsea (devuelve 1)", o.strip() == "1", o, e)

# 3) jsonq --where con '=' simple -> antes devolvia todo; ahora rc=2
wj = os.path.join(TMP, "w.jsonl"); open(wj, "w").write('{"n":1}\n{"n":2}\n')
o, e, rc = _run("jsonq.py", [wj, "--where", ".n=1"])
check("jsonq --where operador invalido -> rc=2 (no falso positivo)", rc == 2 and "operador" in (o + e), o, e)

# 4) editpre CRLF/LF MIXTO -> bytes on-disk exactos (\n solo donde el fichero tiene \n)
mixed = os.path.join(TMP, "mixed.txt")
open(mixed, "wb").write(b"linea uno\r\nlinea dos\nlinea tres\r\n")
o, e, rc = _run("editpre.py", [mixed, "--old", "linea dos\nlinea tres", "--json"])
sug = json.loads(o)["suggested_old_string"]
check("editpre CRLF/LF mixto -> bytes exactos on-disk", sug == "linea dos\nlinea tres", o, e)

# 5) editpre --old que empieza por '@' (sin fichero homonimo) -> literal, encuentra match
deco = os.path.join(TMP, "deco.py")
open(deco, "w").write("class Foo:\n    @zzznotafile\n    def bar(self): pass\n")
o, e, rc = _run("editpre.py", [deco, "--old", "@zzznotafile", "--json"])
check("editpre '@literal' sin fichero -> exact_match", json.loads(o).get("exact_match") is True, o, e)

# 6) runq salida no-ASCII -> antes crash; ahora ok
o, e, rc = _runq(["construccion completada", "linea numero dos con acento: nino"], 0)
check("runq salida no-ASCII -> sin crash", no_tb(o, e) and rc == 0, o, e)

# 7) runq caracter unicode no representable en consola -> sin crash
o, e, rc = _run("runq.py", ["--", PY, "-c",
                            "import sys; sys.stdout.buffer.write('build failed \u2718 mark\\n'.encode('utf-8')); sys.exit(1)"])
check("runq unicode raro -> sin UnicodeEncodeError", no_tb(o, e), o, e)

# 8) sightreport checks con elementos no-dict -> antes crash; ahora ignora y muestra FAIL real
mix = os.path.join(TMP, "mix.json")
json.dump({"checks": ["all good", "warn txt", {"id": "c1", "level": "FAIL", "message": "real fail"}]}, open(mix, "w"))
o, e, rc = _run("sightreport.py", [mix, "--all"])
check("sightreport checks no-dict -> sin crash, muestra FAIL real", no_tb(e) and "real fail" in o, o, e)

# 9) peek ReDoS -> antes cuelga; ahora corta con timeout (~4s) rc=2
redos = os.path.join(TMP, "redos.txt"); open(redos, "w").write("a" * 34 + "\n")  # sin 'b' -> backtracking catastrofico
o, e, rc = _run("peek.py", [redos, "--grep", "(a+)+b"])
check("peek --grep catastrofico -> rc=2 (no cuelga)", rc == 2 and ("lento" in e or "catastr" in e), o, e)

# 10) pathcheck unidad inexistente -> nearest_existing NO miente
o, e, rc = _run("pathcheck.py", ["--json", "Z:/no/such/deep/path.txt"])
ne = json.loads(o)[0].get("nearest_existing")
check("pathcheck nearest_existing no afirma ruta inexistente", ne is None or os.path.exists(ne), o, e)

# 11) envkv inyeccion por salto de linea -> rechazado, sin clave EVIL
cenv = os.path.join(TMP, "corrupt.env")
o, e, rc = _run("envkv.py", ["set", "FOO", "line1\nEVIL=hijacked", "--file", cenv])
check("envkv rechaza \\n en valor (rc=2)", rc == 2, o, e)
o2, e2, rc2 = _run("envkv.py", ["get", "EVIL", "--file", cenv])
check("envkv: no se creo la clave inyectada EVIL", rc2 != 0 and o2.strip() == "", o2, e2)

# 12) refprep --bg invalido -> argparse lo rechaza limpio
o, e, rc = _run("refprep.py", ["silhouette", GREY, "--bg", "Whyte"])
check("refprep --bg invalido -> rechazado (rc!=0, no cae en auto)", rc != 0 and no_tb(e), o, e)

# 13) skillreload --dir relativo existente -> tratado como ruta local (no PyPI)
os.makedirs(os.path.join(TMP, "mylocalskill"), exist_ok=True)
o, e, rc = _run("skillreload.py", ["mylocalskill", "--dir", os.path.join(TMP, "mylocalskill")])
check("skillreload --dir local -> no busca en PyPI, falla limpio",
      rc != 0 and "satisfies the requirement" not in (o + e) and no_tb(e), o, e)

# 14) read_guard session_id con traversal -> NO escribe fuera de CACHE_DIR
import tempfile as _tf
cache_parent = _tf.gettempdir()
marker = "gt_evil_marker_test"
evil_path = os.path.join(cache_parent, marker + ".json")
if os.path.exists(evil_path):
    os.remove(evil_path)
rgf2 = os.path.join(TMP, "rg2.txt"); open(rgf2, "w").write("x")
_run("read_guard.py", [], stdin=json.dumps(
    {"tool_name": "Read", "tool_input": {"file_path": rgf2}, "session_id": "../" + marker}), base=HOOKS)
check("read_guard: session_id traversal NO escribe fuera de CACHE_DIR", not os.path.exists(evil_path), "", "")

# 15) img_redirect con ESPACIOS en la ruta -> antes no redirigia; ahora deny + derivado
spacedir = os.path.join(TMP, "con espacio")
os.makedirs(spacedir, exist_ok=True)
bigspace = os.path.join(spacedir, "big.png")
Image.new("RGB", (1200, 900), (1, 2, 3)).save(bigspace)
o, e, rc = _run("img_redirect.py", [], stdin=json.dumps(
    {"tool_name": "Read", "tool_input": {"file_path": bigspace}}), base=HOOKS)
check("img_redirect: ruta con espacios -> deny + derivado", "deny" in o and "img-redirect" in o, o, e)


# =========================================================================
section("MEDIUM de la flota: crashes con input malformado -> errores limpios")

adir = os.path.join(TMP, "undir"); os.makedirs(adir, exist_ok=True)

# CLIs: directorio-como-fichero -> rc limpio, sin traceback
for tool, args in [("jsonq.py", [adir, "x"]), ("sightreport.py", [adir]),
                   ("peek.py", [adir]), ("editpre.py", [adir, "--old", "x"]),
                   ("refprep.py", ["silhouette", adir])]:
    o, e, rc = _run(tool, args)
    check(f"{tool} directorio-como-fichero -> limpio", rc != 0 and no_tb(e), o, e)

# CLIs: fichero inexistente -> limpio
for tool, args in [("jsonq.py", [os.path.join(TMP, "no.json"), "x"]),
                   ("toktrack.py", [os.path.join(TMP, "no.jsonl")]),
                   ("refprep.py", ["silhouette", os.path.join(TMP, "no.png")])]:
    o, e, rc = _run(tool, args)
    check(f"{tool} inexistente -> limpio", rc != 0 and no_tb(e), o, e)

# jsonq: encoding no-UTF8 (latin-1) -> no crashea
lat = os.path.join(TMP, "lat.json"); open(lat, "wb").write('{"n":"año"}'.encode("latin-1"))
o, e, rc = _run("jsonq.py", [lat, "n"])
check("jsonq latin-1 -> sin crash", no_tb(e), o, e)

# jsonq: --where numerico tipado (1 == 1.0)
nj = os.path.join(TMP, "nums.jsonl"); open(nj, "w").write('{"n":1}\n{"n":2}\n')
o, e, rc = _run("jsonq.py", [nj, "--where", ".n==1.0"])
check("jsonq --where numerico (1==1.0)", '{"n": 1}' in o and '{"n": 2}' not in o, o, e)

# sightreport: escalar top-level y parts/pairs como dict -> sin crash
sc = os.path.join(TMP, "scalar.json"); open(sc, "w").write("42")
o, e, rc = _run("sightreport.py", [sc])
check("sightreport escalar top-level -> sin crash", no_tb(e), o, e)
pd = os.path.join(TMP, "pdict.json")
json.dump({"checks": [], "parts": {"cuerpo": {"bbox": [0, 0, 1, 1], "volume": 5}}}, open(pd, "w"))
o, e, rc = _run("sightreport.py", [pd, "--parts"])
check("sightreport parts como dict -> normaliza sin crash", no_tb(e) and "cuerpo" in o, o, e)

# runq: --grep invalida y comando inexistente -> limpio
o, e, rc = _run("runq.py", ["--grep", "(unbalanced", "--", PY, "-c", "print(1)"])
check("runq --grep invalida -> rc=2 limpio", rc == 2 and no_tb(e), o, e)
o, e, rc = _run("runq.py", ["--", "comando_que_no_existe_xyz"])
check("runq comando inexistente -> rc=127 limpio", rc == 127 and no_tb(e), o, e)

# peek: --grep regex invalida -> rc=2
o, e, rc = _run("peek.py", [pf, "--grep", "(unbalanced"])
check("peek --grep invalida -> rc=2 limpio", rc == 2 and no_tb(e), o, e)

# envkv: aridad -> get/has/set sin clave, run sin comando (--file ANTES para no chocar con '--')
xenv = os.path.join(TMP, "x.env")
for args in (["get"], ["has"], ["set"], ["run"]):
    o, e, rc = _run("envkv.py", ["--file", xenv] + args)
    check(f"envkv {args[0]} sin args -> rc=2 limpio", rc == 2 and no_tb(e), o, e)

# waitfor: puerto fuera de rango, intervalo negativo, DNS
o, e, rc = _run("waitfor.py", ["--port", "99999", "--timeout", "1"])
check("waitfor puerto fuera de rango -> rc=2", rc == 2 and no_tb(e), o, e)
o, e, rc = _run("waitfor.py", ["--port", "80", "--interval", "-1", "--timeout", "1"])
check("waitfor intervalo negativo -> rc=2", rc == 2 and no_tb(e), o, e)

# refprep: --channel invalido -> rc=2
o, e, rc = _run("refprep.py", ["mask", GREY, "--channel", "q-z"])
check("refprep --channel invalido -> rc=2 limpio", rc == 2 and no_tb(e), o, e)

# img convert --to honrado (jpg real, no png silencioso)
o, e, rc = _run("img.py", ["convert", GREY, "--to", "jpg"])
check("img convert --to jpg -> escribe .jpg", rc == 0 and ".jpg" in o, o, e)

# toktrack: campos usage no-numericos -> sin crash
badu = os.path.join(TMP, "badu.jsonl")
open(badu, "w").write(json.dumps({"message": {"usage": {"input_tokens": "NaN", "output_tokens": 5}}}) + "\n")
o, e, rc = _run("toktrack.py", [badu])
check("toktrack usage no-numerico -> sin crash", no_tb(e) and rc == 0, o, e)

# HOOKS: JSON top-level no-dict / campos de tipo raro -> nunca crashean, salen sin output
for hk in ("shell_guard.py", "read_guard.py", "output_cap.py"):
    o, e, rc = _run(hk, [], stdin="[1,2,3]", base=HOOKS)
    check(f"{hk} top-level lista -> sin crash, sin deny", no_tb(e) and o.strip() == "", o, e)
    o, e, rc = _run(hk, [], stdin="null", base=HOOKS)
    check(f"{hk} top-level null -> sin crash", no_tb(e), o, e)

# shell_guard: command no-string -> sin crash
o, e, rc = _run("shell_guard.py", [], stdin=json.dumps(
    {"tool_name": "Bash", "tool_input": {"command": ["ls", "-la"]}}), base=HOOKS)
check("shell_guard command no-string -> sin crash", no_tb(e), o, e)

# read_guard: file_path no-string -> sin crash
o, e, rc = _run("read_guard.py", [], stdin=json.dumps(
    {"tool_name": "Read", "tool_input": {"file_path": {"a": 1}}}), base=HOOKS)
check("read_guard file_path no-string -> sin crash", no_tb(e), o, e)

# output_cap: content como lista de bloques (forma real de Anthropic) -> detecta salida grande
big_blocks = {"tool_name": "Bash", "tool_response": {"content": [{"type": "text", "text": "x" * 9000}]}}
o, e, rc = _run("output_cap.py", [], stdin=json.dumps(big_blocks), base=HOOKS)
check("output_cap content-como-lista (forma Anthropic) -> dispara", "additionalContext" in o, o, e)


# =========================================================================
section("LOW de la flota")

# img_redirect: JSON top-level no-dict -> sin crash
o, e, rc = _run("img_redirect.py", [], stdin="[1,2]", base=HOOKS)
check("img_redirect top-level lista -> sin crash", no_tb(e) and o.strip() == "", o, e)

# envkv: --file es directorio -> rc=2
o, e, rc = _run("envkv.py", ["--file", adir, "list"])
check("envkv --file directorio -> rc=2", rc == 2 and no_tb(e), o, e)

# peek: --grep cadena vacia -> no casa con todo (trata como sin grep)
o, e, rc = _run("peek.py", [pf, "--grep", ""])
check("peek --grep vacio -> como sin grep (lista simbolos)", rc == 0 and "foo" in o, o, e)

# refprep: measure --axis y -> produce perfil-y (antes no)
o, e, rc = _run("refprep.py", ["measure", gs, "--scale-mm-px", "2.0", "--bg", "green", "--axis", "y"])
check("refprep measure --axis y -> perfil-y", rc == 0 and "perfil-y" in o, o, e)

# sightreport: checks como dict keyed-by-id -> normaliza
cd_ = os.path.join(TMP, "cdict.json")
json.dump({"checks": {"c1": {"level": "FAIL", "message": "x"}, "c2": {"level": "PASS", "message": "y"}}}, open(cd_, "w"))
o, e, rc = _run("sightreport.py", [cd_])
check("sightreport checks-como-dict -> muestra FAIL, rc=1", rc == 1 and "c1" in o, o, e)

# ci-await: --json honrado en ruta de fallo (repo/gh)
o, e, rc = _run("ci-await.py", ["--repo", "gt-nonexistent/xxx", "--timeout", "1", "--json"])
check("ci-await --json en fallo -> emite JSON", rc != 0 and ('"error"' in o or '"conclusion"' in o), o, e)

# waitfor: --port 0 y negativo (cubiertos por el rango) -> rc=2
o, e, rc = _run("waitfor.py", ["--port", "0", "--timeout", "1"])
check("waitfor --port 0 -> rc=2", rc == 2 and no_tb(e), o, e)


# =========================================================================
# NUEVOS CLIs: ship, aiapi, webshot (rutas seguras/fallo controlado, sin red ni git real)
# -------------------------------------------------------------------------
import subprocess as _sp

# --- ship: repo git temporal hermético ---
_shiprepo = os.path.join(TMP, "shiprepo")
os.makedirs(_shiprepo, exist_ok=True)
def _git(args):
    return _sp.run(["git"] + args, cwd=_shiprepo, capture_output=True, text=True,
                   encoding="utf-8", errors="replace")
_git_ok = _git(["--version"]).returncode == 0
if _git_ok:
    _git(["init", "-q"]); _git(["config", "user.email", "t@t.co"]); _git(["config", "user.name", "t"])
    open(os.path.join(_shiprepo, "a.txt"), "w").write("hola\n")
    _git(["add", "a.txt"]); _git(["commit", "-qm", "init"]); _git(["branch", "-M", "main"])

    def _runship(args, stdin=None):
        r = _sp.run([PY, os.path.join(BIN, "ship.py")] + args, cwd=_shiprepo, input=stdin,
                    capture_output=True, text=True, encoding="utf-8", errors="replace")
        return r.stdout, r.stderr, r.returncode

    # commit en main -> se niega (rama por defecto)
    open(os.path.join(_shiprepo, "a.txt"), "w").write("cambio\n")
    o, e, rc = _runship(["commit", "-m", "x"])
    check("ship commit en main -> rc=2 (exige rama)", rc == 2 and no_tb(e), o, e)

    # dry-run con rama nueva -> no crea la rama ni commitea
    o, e, rc = _runship(["commit", "-m", "x", "--new-branch", "feat/dry"])
    _br = _git(["rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
    check("ship dry-run -> no toca (sigue en main)", rc == 0 and _br == "main" and "dry-run" in o, o, e)

    # guard .env: aborta rc=3 y NO deja rama colgando
    open(os.path.join(_shiprepo, ".env"), "w").write("S=1\n")
    o, e, rc = _runship(["commit", ".env", "-m", "x", "--new-branch", "feat/env", "--yes"])
    _env_no_branch = _git(["rev-parse", "--verify", "feat/env"]).returncode != 0
    check("ship guard .env -> rc=3, sin rama colgando", rc == 3 and _env_no_branch and no_tb(e), o, e)
    os.remove(os.path.join(_shiprepo, ".env"))

    # commit real en rama nueva conserva el mensaje sin atribución automática
    o, e, rc = _runship(["commit", "-m", "real", "--new-branch", "feat/z", "--yes"])
    _foot = "Co-Authored-By" in _git(["log", "-1", "--pretty=%b"]).stdout
    check("ship commit --yes -> rama nueva sin pie co-autoria", rc == 0 and not _foot, o, e)

    # uncommit real -> deshace commit, conserva cambios staged
    _before = _git(["rev-parse", "HEAD"]).stdout.strip()
    o, e, rc = _runship(["uncommit", "--yes"])
    _after = _git(["rev-parse", "HEAD"]).stdout.strip()
    _staged = _git(["diff", "--cached", "--name-only"]).stdout.strip()
    check("ship uncommit --yes -> deshace y conserva staged", rc == 0 and _before != _after and "a.txt" in _staged, o, e)

    # unpush sin upstream -> crea revert local, historial +1 (no reescribe)
    _git(["commit", "-qm", "rehecho"])
    _n0 = _git(["rev-list", "--count", "HEAD"]).stdout.strip()
    o, e, rc = _runship(["unpush", "--yes"])
    _n1 = _git(["rev-list", "--count", "HEAD"]).stdout.strip()
    _isrev = "revert" in _git(["log", "-1", "--pretty=%s"]).stdout.lower()
    check("ship unpush --yes -> revert (historial intacto)", rc == 0 and int(_n1) == int(_n0) + 1 and _isrev, o, e)
else:
    check("ship (git no disponible; omitido)", True)

# --- aiapi: sin salir a la red ---
o, e, rc = _run("aiapi.py", ["providers"])
check("aiapi providers -> lista sin crash", rc == 0 and "openrouter" in o, o, e)
o, e, rc = _run("aiapi.py", ["list", "nosuch"])
check("aiapi proveedor desconocido -> rc=2 limpio", rc == 2 and no_tb(e), o, e)
o, e, rc = _run("aiapi.py", ["list", "openai"])  # sin OPENAI_API_KEY en el entorno de test
_nokey = rc == 2 and no_tb(e) and "OPENAI_API_KEY" in (o + e)
check("aiapi sin clave -> rc=2 pide la env var", _nokey or rc == 0, o, e)
o, e, rc = _run("aiapi.py", ["list", "openrouter", "--raw-url"])
check("aiapi --raw-url -> imprime endpoint sin red", rc == 0 and o.strip().startswith("http"), o, e)

# --- webshot: ruta de fallo controlada (sin playwright) o normalizacion de url ---
o, e, rc = _run("webshot.py", ["http://127.0.0.1:1", "--timeout", "0.2"])
check("webshot sin playwright/url -> rc limpio (1/4), sin traceback", rc in (1, 4) and no_tb(e), o, e)

# --- capability-guard: el nivel es un techo REAL (manifiesto temporal via USERPROFILE) ---
_cgtmp = os.path.join(TMP, "cghome")
os.makedirs(os.path.join(_cgtmp, ".claude"), exist_ok=True)
def _cg(cmd, tier):
    if tier is None:
        try: os.remove(os.path.join(_cgtmp, ".claude", "goldentokens-install.json"))
        except OSError: pass
    else:
        json.dump({"version": 3, "tier": tier},
                  open(os.path.join(_cgtmp, ".claude", "goldentokens-install.json"), "w"))
    env = dict(os.environ); env["USERPROFILE"] = _cgtmp; env["HOME"] = _cgtmp
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}})
    r = subprocess.run([PY, os.path.join(HOOKS, "capability_guard.py")], input=payload,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    return r.stdout, r.stderr, r.returncode

o, e, rc = _cg("python bin/ship.py push -m x --yes", "safe")
check("capability-guard: ship push en safe -> DENY", '"deny"' in o and no_tb(e), o, e)
o, e, rc = _cg("python bin/ship.py commit -m x --new-branch f --yes", "safe")
check("capability-guard: ship commit en safe -> DENY", '"deny"' in o, o, e)
o, e, rc = _cg("python bin/ship.py commit -m x --new-branch f --yes", "medium")
check("capability-guard: ship commit en medium -> permitido", o.strip() == "" and no_tb(e), o, e)
o, e, rc = _cg("python bin/ship.py push -m x --yes", "dangerous")
check("capability-guard: ship push en dangerous -> permitido", o.strip() == "", o, e)
o, e, rc = _cg("python bin/img.py view f.png --max 512", "safe")
check("capability-guard: img manual en safe -> permitido (no es op peligrosa)", o.strip() == "", o, e)
o, e, rc = _cg("python bin/ship.py push -m x --yes", None)
check("capability-guard: sin manifiesto -> inerte (permitido)", o.strip() == "" and no_tb(e), o, e)

# --- bigread-guard: bloquea lecturas enormes/generadas, respeta rangos ---
section("bigread-guard")
def _bigread(fp, extra=None):
    ti = {"file_path": fp}
    if extra:
        ti.update(extra)
    payload = json.dumps({"tool_name": "Read", "tool_input": ti})
    return _run("bigread_guard.py", [], stdin=payload, base=HOOKS)

_small = os.path.join(TMP, "chico.txt")
open(_small, "w").write("hola\n" * 10)
o, e, rc = _bigread(_small)
check("bigread: archivo pequeno normal -> PERMITE (vacio)", o.strip() == "" and no_tb(e), o, e)

_lock = os.path.join(TMP, "package-lock.json")
open(_lock, "w").write('{"x":1}\n' * 12000)   # ~96KB: lo evitado compensa el viaje del deny
o, e, rc = _bigread(_lock)
check("bigread: lockfile grande -> DENY", '"deny"' in o and no_tb(e), o, e)
_locksm = os.path.join(TMP, "sub", "package-lock.json"); os.makedirs(os.path.dirname(_locksm), exist_ok=True)
open(_locksm, "w").write('{"x":1}')
o, e, rc = _bigread(_locksm)
check("bigread: lockfile de 7 bytes -> PERMITE (el deny costaria mas que leerlo)", o.strip() == "" and no_tb(e), o, e)

_min = os.path.join(TMP, "app.min.js")
open(_min, "w").write("var a=1;" * 12000)
o, e, rc = _bigread(_min)
check("bigread: *.min.js grande -> DENY", '"deny"' in o, o, e)

_big = os.path.join(TMP, "grande.txt")
open(_big, "w").write("x" * 250000)
o, e, rc = _bigread(_big)
check("bigread: >200KB -> DENY", '"deny"' in o, o, e)
o, e, rc = _bigread(_big, {"offset": 1, "limit": 20})
check("bigread: >200KB con offset/limit -> PERMITE (lectura intencionada)", o.strip() == "", o, e)

_img = os.path.join(TMP, "render.png")
open(_img, "wb").write(os.urandom(300000))
o, e, rc = _bigread(_img)
check("bigread: imagen de 300KB -> PERMITE (el arnes la limita a <=1600 tok)", o.strip() == "" and no_tb(e), o, e)

o, e, rc = _bigread(os.path.join(TMP, "no_existe_zzz.txt"))
check("bigread: archivo inexistente -> inerte (vacio)", o.strip() == "" and no_tb(e), o, e)

# --- toolq-guard: deniega shell derrochador, respeta lo legitimo (cero falsos positivos) ---
section("toolq-guard")
_tq_n = [0]
def _toolq(cmd, tool="Bash"):
    _tq_n[0] += 1       # sesion distinta por llamada: el limite de pistas es por agente
    return hook("toolq_guard.py", {"tool_name": tool, "tool_input": {"command": cmd},
                                   "session_id": "tq%d" % _tq_n[0]})
# DEBE denegar (los derroches confesados)
o, e, rc = _toolq('python -c "import json; json.load(open(1))"')
check("toolq: python -c import json -> PISTA sin deny (jsonq)", '"deny"' not in o and "additionalContext" in o and "jsonq" in o and no_tb(e), o, e)
o, e, rc = _toolq('python -c "import csv; csv.reader(open(1))"')
check("toolq: python -c import csv -> PISTA sin deny (csvq)", '"deny"' not in o and "additionalContext" in o and "csvq" in o, o, e)
o, e, rc = _toolq("grep -rn TODO src/")
check("toolq: grep recursivo -> PISTA sin deny (grepq)", '"deny"' not in o and "additionalContext" in o and "grepq" in o, o, e)
o, e, rc = _toolq("sed -n '10,40p' tools.py")
check("toolq: sed -n rango -> PISTA sin deny (Read offset)", '"deny"' not in o and "additionalContext" in o and "offset" in o, o, e)
_tqbig = os.path.join(TMP, "toolq_big.json"); open(_tqbig, "w").write("x" * 80000)
o, e, rc = _toolq("cat " + _tqbig)
check("toolq: cat fichero grande a contexto -> DENY", '"deny"' in o, o, e)
# DEBE pasar (legitimo / barato)
o, e, rc = _toolq("grep -n TODO tools.py")
check("toolq: grep un solo fichero -> PERMITE", o.strip() == "" and no_tb(e), o, e)
o, e, rc = _toolq("git grep -rn foo")
check("toolq: git grep -> PERMITE (respeta ignore)", o.strip() == "", o, e)
o, e, rc = _toolq("sed 's/a/b/g' f.py")
check("toolq: sed sustitucion (no rango) -> PERMITE", o.strip() == "", o, e)
o, e, rc = _toolq('python -c "print(2+2)"')
check("toolq: python -c sin json/csv -> PERMITE", o.strip() == "", o, e)
o, e, rc = _toolq("cat " + _tqbig + " | grep foo")
check("toolq: cat grande pipeado (no va a contexto) -> PERMITE", o.strip() == "", o, e)
_tqsmall = os.path.join(TMP, "toolq_small.txt"); open(_tqsmall, "w").write("hola\n")
o, e, rc = _toolq("cat " + _tqsmall)
check("toolq: cat fichero pequeno -> PERMITE", o.strip() == "", o, e)
# falsos positivos: el patron como TEXTO (argumento de otro comando), no como comando
o, e, rc = _toolq('git commit -m "fix python -c import json bug"')
check("toolq: commit -m menciona python -c json -> PERMITE", o.strip() == "", o, e)
o, e, rc = _toolq('git commit -m "add grep -r guard"')
check("toolq: commit -m menciona grep -r -> PERMITE", o.strip() == "", o, e)
o, e, rc = _toolq('git commit -F - <<\'EOF\'\nfix\n\npython -c "import json" -> jsonq\ngrep -rn -> grepq\nEOF')
check("toolq: heredoc con patrones en el cuerpo -> PERMITE", o.strip() == "", o, e)
o, e, rc = _toolq('echo "import json" ; python -c "print(1)"')
check("toolq: python -c print (json solo en echo previo) -> PERMITE", o.strip() == "", o, e)
o, e, rc = _toolq('python -c "import json; print(json.load(open(1)))"')
check("toolq: python -c json con ; interno -> PISTA sin deny", '"deny"' not in o and "additionalContext" in o, o, e)

# --- repomap: construye mapa, consulta simbolos ---
section("repomap")
_rmdir = os.path.join(TMP, "minirepo")
os.makedirs(os.path.join(_rmdir, "sub"), exist_ok=True)
open(os.path.join(_rmdir, "a.py"), "w").write("def alpha():\n    pass\nclass Beta:\n    pass\n")
open(os.path.join(_rmdir, "sub", "b.js"), "w").write("export function gamma(){}\n")
def _rm(args):
    r = subprocess.run([PY, os.path.join(BIN, "repomap.py")] + args, cwd=_rmdir,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout, r.stderr, r.returncode
o, e, rc = _rm(["build"])
check("repomap build -> escribe mapa", rc == 0 and "2 archivos" in o and no_tb(e), o, e)
o, e, rc = _rm(["query", "alpha"])
check("repomap query encuentra simbolo 'alpha'", rc == 0 and "a.py" in o and "alpha" in o, o, e)
o, e, rc = _rm(["query", "zzzznope"])
check("repomap query sin match -> mensaje limpio", rc == 0 and "sin coincidencias" in o, o, e)
o, e, rc = _rm(["stat"])
check("repomap stat -> tamano del mapa", rc == 0 and "simbolos" in o, o, e)
_nomap = os.path.join(TMP, "sinmapa")
os.makedirs(_nomap, exist_ok=True)
_r = subprocess.run([PY, os.path.join(BIN, "repomap.py"), "show"], cwd=_nomap,
                    capture_output=True, text=True, encoding="utf-8", errors="replace")
check("repomap show sin mapa -> rc=2 limpio", _r.returncode == 2 and no_tb(_r.stderr), _r.stdout, _r.stderr)

# --- pdftext: extrae texto (si hay backend) o falla limpio ---
section("pdftext")
try:
    import fitz as _fitz
    _pdf = os.path.join(TMP, "doc.pdf")
    _d = _fitz.open(); _p = _d.new_page(); _p.insert_text((72, 72), "Hola mundo PDF"); _d.save(_pdf); _d.close()
    o, e, rc = _run("pdftext.py", ["info", _pdf])
    check("pdftext info -> detecta paginas/texto", rc == 0 and "paginas" in o and no_tb(e), o, e)
    o, e, rc = _run("pdftext.py", ["text", _pdf])
    check("pdftext text -> extrae 'Hola mundo PDF'", rc == 0 and "Hola mundo PDF" in o, o, e)
    o, e, rc = _run("pdftext.py", ["text", os.path.join(TMP, "no.pdf")])
    check("pdftext PDF inexistente -> rc=2 limpio", rc == 2 and no_tb(e), o, e)
    _badpdf = os.path.join(TMP, "corrupt.pdf")
    open(_badpdf, "w").write("no soy un pdf")
    o, e, rc = _run("pdftext.py", ["info", _badpdf])
    check("pdftext PDF corrupto -> rc=2 limpio (sin traceback)", rc == 2 and no_tb(e), o, e)
except Exception:
    o, e, rc = _run("pdftext.py", ["info", "x.pdf"])
    check("pdftext sin backend -> rc=4 limpio (pip install)", rc == 4 and no_tb(e), o, e)
o, e, rc = _run("pdftext.py", [])
check("pdftext sin args -> ayuda rc=2", rc == 2 and no_tb(e), o, e)

# --- runq: guarda la salida completa a archivo ---
section("runq --save")
_rqdir = os.path.join(TMP, "rqsave")
os.makedirs(_rqdir, exist_ok=True)
_savef = os.path.join(_rqdir, "full.txt")
_prog = "for i in range(50): print('n', i)"
r = subprocess.run([PY, os.path.join(BIN, "runq.py"), "--last", "2", "--save", _savef,
                    "--", PY, "-c", _prog], capture_output=True, text=True,
                   encoding="utf-8", errors="replace")
check("runq --save -> guarda salida completa", os.path.isfile(_savef)
      and "n 49" in open(_savef, encoding="utf-8").read()
      and "ocultas" in (r.stdout + r.stderr), r.stdout, r.stderr)

# --- grepq: resumen en vez de volcado ---
section("grepq")
_gq = os.path.join(TMP, "gq")
os.makedirs(_gq, exist_ok=True)
open(os.path.join(_gq, "a.py"), "w").write("x = 1  # TODO fix\ny = 2\n# TODO later\n")
open(os.path.join(_gq, "b.py"), "w").write("# TODO once\nz = 3\n")
def _grepq(args):
    r = subprocess.run([PY, os.path.join(BIN, "grepq.py")] + args, cwd=_gq,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout, r.stderr, r.returncode
o, e, rc = _grepq(["TODO", "."])
check("grepq cuenta total + por archivo", rc == 0 and "3 coincidencias" in o and "2 archivos" in o, o, e)
o, e, rc = _grepq(["TODO", ".", "--files"])
check("grepq --files -> sin muestra", rc == 0 and "muestra" not in o, o, e)
o, e, rc = _grepq(["NOPEXXX", "."])
check("grepq 0 matches -> rc=1 limpio", rc == 1 and no_tb(e), o, e)
o, e, rc = _grepq(["(a+", "."])
check("grepq regex invalida -> rc=2 limpio", rc == 2 and no_tb(e), o, e)
# RIESGO: regex ReDoS no debe colgar -> se corta por timeout (env corto para el test)
open(os.path.join(_gq, "redos.txt"), "w").write("a" * 60 + "!\n")
_env = dict(os.environ); _env["GT_GREPQ_TIMEOUT"] = "2"
_r = subprocess.run([PY, os.path.join(BIN, "grepq.py"), "(a+)+$", "redos.txt"], cwd=_gq,
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                    env=_env, timeout=20)
check("grepq ReDoS -> se corta (rc=2), NO se cuelga", _r.returncode == 2
      and "demasiado lento" in _r.stderr and no_tb(_r.stderr), _r.stdout, _r.stderr)

# --- csvq: inspeccion/consulta tabular ---
section("csvq")
_csv = os.path.join(TMP, "t.csv")
open(_csv, "w", encoding="utf-8").write("nombre,edad,ciudad\nAna,30,Madrid\nLuis,25,Vigo\nEva,40,Madrid\n")
o, e, rc = _run("csvq.py", [_csv])
check("csvq esquema -> filas x columnas + tipos", rc == 0 and "3 filas x 3 columnas" in o and "edad (num" in o, o, e)
o, e, rc = _run("csvq.py", [_csv, "--cols"])
check("csvq --cols", rc == 0 and o.split() == ["nombre", "edad", "ciudad"], o, e)
o, e, rc = _run("csvq.py", [_csv, "--count"])
check("csvq --count", rc == 0 and o.strip() == "3", o, e)
o, e, rc = _run("csvq.py", [_csv, "--stats"])
check("csvq --stats numerica+categorica", rc == 0 and "media=" in o and "Madrid(2)" in o, o, e)
o, e, rc = _run("csvq.py", [_csv, "--where", "ciudad==Madrid", "--select", "nombre"])
check("csvq --where + --select", rc == 0 and "Ana" in o and "Luis" not in o, o, e)
o, e, rc = _run("csvq.py", [os.path.join(TMP, "no.csv")])
check("csvq inexistente -> rc=2 limpio", rc == 2 and no_tb(e), o, e)

# --- decide: filtro de clasificacion en lote (Laya, local) ---
section("decide")
o, e, rc = _run("decide.py", [_csv, "--lines"])
check("decide sin pregunta -> rc=2 limpio", rc == 2 and "--choice" in e and no_tb(e), o, e)
o, e, rc = _run("decide.py", [_csv, "--lines", "--choice", "a|b", "--keep", "zzz"])
check("decide --keep fuera de opciones -> rc=2", rc == 2 and "zzz" in e, o, e)
o, e, rc = _run("decide.py", [os.path.join(TMP, "no.jsonl"), "--choice", "a|b"])
check("decide inexistente -> rc=2 limpio", rc == 2 and no_tb(e), o, e)
try:
    import laya  # noqa: F401
    _have_laya = True
except Exception:
    _have_laya = False
if _have_laya and "--with-model" in sys.argv:
    _fx = os.path.join(TMP, "decide_issues.jsonl")   # 30 issues es/en etiquetadas (tests/_fixtures va en .gitignore)
    open(_fx, "w", encoding="utf-8").write("\n".join([
        '{"number": 126, "gold": "spam", "body": "Buy cheap followers now"}',
        '{"number": 116, "gold": "question", "body": "¿Cómo configuro el proxy detrás del firewall?"}',
        '{"number": 111, "gold": "feature", "body": "Please add keyboard shortcuts for the editor"}',
        '{"number": 110, "gold": "feature", "body": "Soporte para autenticación con passkeys"}',
        '{"number": 123, "gold": "question", "body": "¿Hay documentación en español?"}',
        '{"number": 101, "gold": "bug", "body": "TypeError: cannot read properties of undefined at Dashboard.tsx:42"}',
        '{"number": 105, "gold": "bug", "body": "Los acentos se ven mal en el PDF exportado"}',
        '{"number": 129, "gold": "spam", "body": "Consigue tu préstamo en 5 minutos sin aval"}',
        '{"number": 107, "gold": "bug", "body": "La barra de progreso se queda al 99% para siempre"}',
        '{"number": 120, "gold": "question", "body": "How do I migrate from v2 to v3?"}',
        '{"number": 109, "gold": "feature", "body": "Add dark mode toggle to settings"}',
        '{"number": 128, "gold": "spam", "body": "SEO services best price contact me"}',
        '{"number": 117, "gold": "question", "body": "Is there a way to run this on Windows without WSL?"}',
        '{"number": 113, "gold": "feature", "body": "Integration with Slack notifications"}',
        '{"number": 100, "gold": "bug", "body": "La app se cierra al abrir el menú de ajustes"}',
        '{"number": 119, "gold": "question", "body": "¿Dónde se guardan los logs?"}',
        '{"number": 122, "gold": "question", "body": "What is the difference between plan A and plan B?"}',
        '{"number": 106, "gold": "bug", "body": "Crash on startup on macOS 15 with M3"}',
        '{"number": 112, "gold": "feature", "body": "Poder ordenar la tabla por fecha"}',
        '{"number": 121, "gold": "question", "body": "¿Se puede usar con Python 3.13?"}',
        '{"number": 114, "gold": "feature", "body": "Un modo compacto para pantallas pequeñas"}',
        '{"number": 115, "gold": "feature", "body": "Allow custom themes"}',
        '{"number": 103, "gold": "bug", "body": "El instalador falla con access denied aunque soy admin"}',
        '{"number": 108, "gold": "feature", "body": "Estaría bien exportar el informe a PDF"}',
        '{"number": 102, "gold": "bug", "body": "Memory leak when websocket reconnects"}',
        '{"number": 124, "gold": "spam", "body": "Gana dinero desde casa!!! http://bit.ly/xxx"}',
        '{"number": 125, "gold": "spam", "body": "Check out my new crypto token, 1000x guaranteed"}',
        '{"number": 127, "gold": "spam", "body": "Oferta exclusiva de casino online, regístrate ya"}',
        '{"number": 118, "gold": "question", "body": "Which license applies for commercial use?"}',
        '{"number": 104, "gold": "bug", "body": "Login returns 500 after the last deploy"}',
    ]))
    _dout = os.path.join(TMP, "decide_out.jsonl")
    o, e, rc = _run("decide.py", [_fx, "--field", "body", "--id-field", "number", "--out", _dout,
                                  "--choice", "bug=broken, crashes, errors|feature=request for new functionality|"
                                  "question=asking how to do something|spam=unsolicited advertising",
                                  "--keep", "spam", "--min-conf", "0.6"])
    _gold = {json.loads(l)["number"]: json.loads(l)["gold"] for l in open(_fx, encoding="utf-8")}
    _rows = [json.loads(l) for l in open(_dout, encoding="utf-8")] if os.path.isfile(_dout) else []
    _acc = sum(1 for r in _rows if r["label"] == _gold.get(r["id"])) / max(1, len(_rows))
    check("decide choice: recuento + kept spam 6/6", rc == 0 and "30 items" in o and "kept (spam" in o
          and o.count("\n#") == 6, o, e)
    check(f"decide choice: acierto >= 0.85 en la bateria ({_acc:.2f})", _acc >= 0.85, o, e)
    o, e, rc = _run("decide.py", [_fx, "--field", "body", "--noul", "Is `text` unsolicited spam or advertising?",
                                  "--keep", "true", "--min-conf", "0.95"])
    check("decide noul: spam true >= 5", rc == 0 and o.count("\n#") >= 5, o, e)
    o, e, rc = _run("decide.py", ["status"])
    check("decide status -> servidor activo", rc == 0 and "activo" in o, o, e)
else:
    print("  (inferencia opcional: requiere laya y --with-model; pruebas CLI ejecutadas)")

# --- nbstrip: quita el base64 de las salidas ---
section("nbstrip")
import base64 as _b64
_blob = _b64.b64encode(b"\x89PNG" + b"x" * 4000).decode()
_nb = {"cells": [
    {"cell_type": "markdown", "source": ["# Titulo"]},
    {"cell_type": "code", "source": ["plt.plot(x)"],
     "outputs": [{"output_type": "display_data", "data": {"image/png": _blob, "text/plain": ["<Fig>"]}}]},
    {"cell_type": "code", "source": ["print(1)"], "outputs": [{"output_type": "stream", "text": ["1\n"]}]},
], "nbformat": 4}
_nbf = os.path.join(TMP, "n.ipynb")
json.dump(_nb, open(_nbf, "w", encoding="utf-8"))
o, e, rc = _run("nbstrip.py", [_nbf])
check("nbstrip muestra codigo, OMITE base64", rc == 0 and "plt.plot(x)" in o
      and "base64 omitidos" in o and _blob[:50] not in o, o, e)
o, e, rc = _run("nbstrip.py", [_nbf, "--code-only"])
check("nbstrip --code-only -> sin markdown", rc == 0 and "Titulo" not in o, o, e)
o, e, rc = _run("nbstrip.py", [os.path.join(TMP, "no.ipynb")])
check("nbstrip inexistente -> rc=2 limpio", rc == 2 and no_tb(e), o, e)
# RIESGO: JSON corrupto / no-notebook
_bad = os.path.join(TMP, "bad.ipynb")
open(_bad, "w").write("{corrupto")
o, e, rc = _run("nbstrip.py", [_bad])
check("nbstrip JSON corrupto -> rc=2 limpio (sin traceback)", rc == 2 and no_tb(e), o, e)
open(_bad, "w").write('{"foo":1}')
o, e, rc = _run("nbstrip.py", [_bad])
check("nbstrip JSON sin celdas -> 0 celdas, sin crash", rc == 0 and "0 celdas" in o, o, e)

# --- handoff: memoria de sesion en disco ---
section("handoff")
_ho = os.path.join(TMP, "ho")
os.makedirs(_ho, exist_ok=True)
def _hoff(args):
    r = subprocess.run([PY, os.path.join(BIN, "handoff.py")] + args, cwd=_ho,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout, r.stderr, r.returncode
o, e, rc = _hoff(["save", "--text", "estado A"])
check("handoff save -> añade entrada", rc == 0 and "añadida" in o, o, e)
o, e, rc = _hoff(["save", "--text", "estado B"])
o, e, rc = _hoff(["show"])
check("handoff show -> conserva ambas entradas", rc == 0 and "estado A" in o and "estado B" in o, o, e)
o, e, rc = _hoff(["set", "--text", "solo esto"])
o, e, rc = _hoff(["show"])
check("handoff set -> reemplaza todo", rc == 0 and "solo esto" in o and "estado A" not in o, o, e)
o, e, rc = _hoff(["clear"])
o2, e2, rc2 = _hoff(["show"])
check("handoff clear -> vacio", rc == 0 and "vacio" in o2, o2, e2)
o, e, rc = _hoff(["save"])
check("handoff save sin texto -> rc=2 limpio", rc == 2 and no_tb(e), o, e)

# =========================================================================
n_pass = sum(1 for _, ok in RESULTS if ok)
n = len(RESULTS)
print(f"\n{'='*60}\n{n_pass}/{n} PASS")
if n_pass != n:
    print("FALLOS:")
    for name, ok in RESULTS:
        if not ok:
            print("  - " + name)
sys.exit(0 if n_pass == n else 1)

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bateria hermetica de los guards con economia (_netcost) y del hook ctxwatch.
Cada hook se ejecuta como proceso real, con su estado aislado en un TMP propio."""
import base64
import datetime
import json
import os
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
HOOKS = os.path.join(ROOT, "hooks")
sys.path.insert(0, HOOKS)
sys.path.insert(0, HERE)

TMP = tempfile.mkdtemp(prefix="gt_net_")
SAV = os.path.join(TMP, "savings.jsonl")
RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond)))
    print(("PASS  " if cond else "FAIL  ") + name + ("" if cond else "   -> " + str(detail)[:300]))


def env_for(sub, extra=None):
    d = os.path.join(TMP, sub)
    os.makedirs(d, exist_ok=True)
    e = dict(os.environ, TMP=d, TEMP=d, TMPDIR=d, GOLDENTOKENS_SAVINGS_LOG=SAV)
    for k in ("GT_NET_OFF", "GT_NET_K", "GT_NET_MARGIN", "GT_TOOLQ_MODE", "GT_READ_WINDOW_S",
              "GT_CTXWATCH_OFF", "GT_CTXWATCH_STEPS"):
        e.pop(k, None)
    e.update(extra or {})
    return e


def run(hook, payload, env):
    r = subprocess.run([sys.executable, os.path.join(HOOKS, hook)], input=json.dumps(payload),
                       capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    return r.stdout, r.stderr


def transcript(name, ctx, extra_lines=()):
    p = os.path.join(TMP, name)
    with open(p, "w", encoding="utf-8") as f:
        f.write(json.dumps({"type": "assistant", "message": {"usage": {
            "cache_read_input_tokens": ctx, "cache_creation_input_tokens": 0,
            "input_tokens": 0, "output_tokens": 50}}}) + "\n")
        for ln in extra_lines:
            f.write(ln + "\n")
    return p


def decision(out):
    if not out.strip():
        return "allow"
    h = json.loads(out).get("hookSpecificOutput", {})
    if h.get("permissionDecision") == "deny":
        return "deny"
    if h.get("additionalContext"):
        return "hint"
    if "systemMessage" in json.loads(out):
        return "msg"
    return "allow"


# ------------------------------------------------------------------ _netcost (unidad)
import _netcost as N  # noqa: E402

check("breakeven crece con el contexto",
      N.breakeven_tokens(50000) < N.breakeven_tokens(250000) < N.breakeven_tokens(900000))
check("breakeven a 250k tokens de contexto es de unos miles de tokens",
      2000 < N.breakeven_tokens(250000) < 9000, N.breakeven_tokens(250000))
check("worth: lo evitado enorme compensa; lo pequeno no",
      N.worth(25000, 250000) and not N.worth(500, 250000))
check("net_units negativo cuando no compensa, positivo cuando si",
      N.net_units(300, 250000) < 0 < N.net_units(26000, 250000))
check("agent_key separa agente y sesion",
      N._netcost_ok if False else N.agent_key({"session_id": "a", "agent_id": "x"})
      != N.agent_key({"session_id": "a"}))
check("agent_key sanea separadores de ruta",
      "/" not in N.agent_key({"session_id": "../../x", "agent_id": "..\\y"}))

big_line = json.dumps({"type": "user", "message": {"content": "x" * 3_000_000}})
tp = os.path.join(TMP, "big.jsonl")
with open(tp, "w", encoding="utf-8") as f:
    f.write(json.dumps({"type": "assistant", "message": {"usage": {
        "cache_read_input_tokens": 111000, "cache_creation_input_tokens": 500,
        "input_tokens": 5}}}) + "\n")
    f.write(big_line + "\n")      # una linea gigante (captura de pantalla) tras el ultimo usage
check("context_tokens lee el ultimo usage aunque lo siga una linea de 3 MB",
      N.context_tokens({"transcript_path": tp}) == 111505, N.context_tokens({"transcript_path": tp}))
check("context_tokens sin transcript -> None",
      N.context_tokens({}) is None and N.context_tokens({"transcript_path": "/no/existe"}) is None)

t0 = datetime.datetime.now(datetime.timezone.utc).timestamp()
iso = lambda t: datetime.datetime.fromtimestamp(t, datetime.timezone.utc).isoformat().replace("+00:00", "Z")
tp_c = transcript("compact.jsonl", 100000, [json.dumps(
    {"type": "system", "subtype": "compact_boundary", "timestamp": iso(t0 + 60)})])
check("compacted_since: compactacion POSTERIOR a la lectura -> True",
      N.compacted_since({"transcript_path": tp_c}, t0) is True)
check("compacted_since: compactacion ANTERIOR a la lectura -> False",
      N.compacted_since({"transcript_path": tp_c}, t0 + 120) is False)
check("compacted_since: sin transcript no se puede comprobar -> True (no denegar)",
      N.compacted_since({}, t0) is True)

# ------------------------------------------------------------------ bigread-guard
e = env_for("bigread")
t250 = transcript("c250.jsonl", 250000)
t5m = transcript("c5m.jsonl", 5_000_000)


def bigread(fp, tpath=t250, env=e, **ti):
    return decision(run("bigread_guard.py", {"tool_name": "Read", "session_id": "b",
                                             "transcript_path": tpath,
                                             "tool_input": dict({"file_path": fp}, **ti)}, env)[0])


png = os.path.join(TMP, "shot.png"); open(png, "wb").write(os.urandom(400_000))
txt = os.path.join(TMP, "grande.txt"); open(txt, "w").write(("linea de texto de relleno\n") * 12000)  # ~300KB
lock_big = os.path.join(TMP, "yarn.lock"); open(lock_big, "w").write("dep@1.0:\n  v 1\n" * 8000)   # ~120KB
lock_small = os.path.join(TMP, "s", "yarn.lock"); os.makedirs(os.path.dirname(lock_small), exist_ok=True)
open(lock_small, "w").write("dep@1.0:\n")
check("bigread: imagen de 400KB -> allow (cuesta <=1600 tok, el deny costaria mas)", bigread(png) == "allow")
check("bigread: GT_NET_OFF=1 restaura el deny de la imagen",
      bigread(png, env=env_for("bigread2", {"GT_NET_OFF": "1"})) == "deny")
check("bigread: texto de 300KB -> deny", bigread(txt) == "deny")
check("bigread: con contexto de 5M tokens el mismo deny YA NO compensa -> allow",
      bigread(txt, tpath=t5m) == "allow")
check("bigread: lockfile de 120KB -> deny", bigread(lock_big) == "deny")
check("bigread: lockfile minimo -> allow", bigread(lock_small) == "allow")
check("bigread: rango offset/limit nunca se toca", bigread(txt, offset=1, limit=50) == "allow")

# ------------------------------------------------------------------ toolq-guard
e = env_for("toolq")


def toolq(cmd, sess="q", env=e, tpath=t250):
    return decision(run("toolq_guard.py", {"tool_name": "Bash", "session_id": sess,
                                           "transcript_path": tpath,
                                           "tool_input": {"command": cmd}}, env)[0])


check("toolq: sed -n -> pista, NO deny (lo evitado es ~0, el deny costaba un viaje)",
      toolq("sed -n '1,20p' x.py", "s1") == "hint")
check("toolq: python -c json -> pista, NO deny", toolq('python -c "import json; json.load(open(1))"', "s2") == "hint")
check("toolq: grep -r -> pista, NO deny", toolq("grep -rn foo src/", "s3") == "hint")
r1 = [toolq("sed -n '1,5p' a", "cap") for _ in range(5)]
check("toolq: maximo 3 pistas por patron y agente", r1 == ["hint", "hint", "hint", "allow", "allow"], r1)
check("toolq: otro agente recibe su propia pista",
      toolq("sed -n '1,5p' a", "cap2") == "hint")
check("toolq: GT_TOOLQ_MODE=deny restaura el deny",
      toolq("sed -n '1,5p' a", "s9", env=env_for("toolq2", {"GT_TOOLQ_MODE": "deny"})) == "deny")
cat_big = os.path.join(TMP, "dump.txt"); open(cat_big, "w").write("y" * 300_000)
cat_mid = os.path.join(TMP, "mid.txt"); open(cat_mid, "w").write("y" * 52_000)
check("toolq: cat de 300KB medido -> deny", toolq("cat " + cat_big, "s4") == "deny")
check("toolq: cat de 300KB con contexto de 5M -> allow (no compensa)", toolq("cat " + cat_big, "s5", tpath=t5m) == "allow")
check("toolq: cat de 52KB (apenas sobre el umbral de bytes) con contexto grande -> allow",
      toolq("cat " + cat_mid, "s6", tpath=transcript("c1m.jsonl", 1_000_000)) == "allow")
check("toolq: comando normal -> allow", toolq("ls -la", "s7") == "allow")
check("toolq: git commit que menciona los patrones -> allow", toolq('git commit -m "no uses grep -r ni sed -n"', "s8") == "allow")

# ------------------------------------------------------------------ read-guard
e = env_for("read")
rg = os.path.join(TMP, "leido.txt"); open(rg, "w").write("contenido estable\n" * 3000)   # ~54KB
t100 = transcript("c100.jsonl", 100000)


def rread(path=rg, sess="r1", agent=None, tpath=t100, env=e, **ti):
    d = {"tool_name": "Read", "session_id": sess, "transcript_path": tpath,
         "tool_input": dict({"file_path": path}, **ti)}
    if agent:
        d["agent_id"] = agent
    return decision(run("read_guard.py", d, env)[0])


check("read_guard: 1a lectura -> allow", rread() == "allow")
check("read_guard: relectura identica reciente y sin compactar -> deny", rread() == "deny")
check("read_guard: OTRO agente (subagente) no hereda el 'ya lo leiste'", rread(agent="sub1") == "allow")
check("read_guard: ese mismo subagente si lo tiene tras su primera lectura", rread(agent="sub1") == "deny")

rg2 = os.path.join(TMP, "leido2.txt"); open(rg2, "w").write("otro contenido\n" * 3000)
tcomp = transcript("c_comp.jsonl", 100000)
rread(rg2, "r2", tpath=tcomp)
with open(tcomp, "a", encoding="utf-8") as f:
    f.write(json.dumps({"type": "system", "subtype": "compact_boundary",
                        "timestamp": iso(datetime.datetime.now(datetime.timezone.utc).timestamp() + 5)}) + "\n")
check("read_guard: tras una COMPACTACION el fichero ya no esta en contexto -> allow",
      rread(rg2, "r2", tpath=tcomp) == "allow")

rg3 = os.path.join(TMP, "leido3.txt"); open(rg3, "w").write("c\n" * 3000)
rread(rg3, "r3")
check("read_guard: fuera de la ventana temporal -> allow",
      rread(rg3, "r3", env=env_for("read", {"GT_READ_WINDOW_S": "0"})) == "allow")
rg4 = os.path.join(TMP, "pequeno.txt"); open(rg4, "w").write("hola\n")
rread(rg4, "r4")
check("read_guard: fichero diminuto -> allow (releerlo es mas barato que el deny)", rread(rg4, "r4") == "allow")
rg5 = os.path.join(TMP, "sintranscript.txt"); open(rg5, "w").write("z\n" * 4000)
d5 = lambda: decision(run("read_guard.py", {"tool_name": "Read", "session_id": "r5",
                                            "tool_input": {"file_path": rg5}}, e)[0])
d5()
check("read_guard: sin transcript no puede descartar una compactacion -> allow", d5() == "allow")
check("read_guard: lectura por rango no interfiere", rread(rg, offset=3, limit=5) == "allow")

# ------------------------------------------------------------------ output-cap
e = env_for("ocap")


def ocap(tool, out_len, sess="o"):
    resp = {"stdout": "z" * out_len} if tool in ("Bash", "PowerShell") else {"content": "z" * out_len}
    return decision(run("output_cap.py", {"tool_name": tool, "session_id": sess,
                                          "tool_response": resp}, e)[0])


check("output_cap: Write enorme (su 'salida' es el propio contenido) -> silencio", ocap("Write", 30000, "ow") == "allow")
check("output_cap: Read enorme -> silencio (runq no aplica)", ocap("Read", 30000, "orr") == "allow")
check("output_cap: herramienta MCP -> silencio", ocap("mcp__x__y", 30000, "om") == "allow")
check("output_cap: Bash enorme -> aviso", ocap("Bash", 30000, "ob") == "hint")
check("output_cap: PowerShell enorme -> aviso", ocap("PowerShell", 30000, "op") == "hint")
check("output_cap: Bash pequeno -> silencio", ocap("Bash", 500, "ob2") == "allow")
seq = [ocap("Bash", 30000, "ocap") for _ in range(5)]
check("output_cap: maximo 3 avisos por agente", seq == ["hint", "hint", "hint", "allow", "allow"], seq)

# ------------------------------------------------------------------ ctxwatch
e = env_for("ctxw")


def cw(ctx, sess="w", env=e):
    p = transcript("cw_%s_%d.jsonl" % (sess, ctx), ctx)
    out = run("ctxwatch.py", {"session_id": sess, "transcript_path": p, "prompt": "hola"}, env)[0]
    return decision(out), out


check("ctxwatch: contexto de 120k -> silencio", cw(120000)[0] == "allow")
d, out = cw(350000)
check("ctxwatch: cruzar 300k -> mensaje al usuario (systemMessage), nada para el modelo",
      d == "msg" and "systemMessage" in out and "additionalContext" not in out, out)
check("ctxwatch: mismo nivel otra vez -> silencio", cw(360000)[0] == "allow")
check("ctxwatch: cruzar 500k -> nuevo mensaje", cw(520000)[0] == "msg")
check("ctxwatch: tras compactar (contexto baja) se rearma", cw(90000)[0] == "allow" and cw(340000)[0] == "msg")
check("ctxwatch: GT_CTXWATCH_OFF=1 -> silencio", cw(800000, "w2", env_for("ctxw2", {"GT_CTXWATCH_OFF": "1"}))[0] == "allow")
check("ctxwatch: sin transcript -> silencio y sin crash",
      run("ctxwatch.py", {"session_id": "w3"}, e)[0].strip() == "")
check("ctxwatch: entrada basura -> sin crash",
      subprocess.run([sys.executable, os.path.join(HOOKS, "ctxwatch.py")], input="no es json",
                     capture_output=True, text=True, env=e).returncode == 0)

# ------------------------------------------------------------------ _savings + analizador
sys.path.insert(0, HOOKS)
os.environ["GOLDENTOKENS_SAVINGS_LOG"] = SAV
import importlib  # noqa: E402
import _savings  # noqa: E402
importlib.reload(_savings)
_savings.log("unit", 1234, "nota", net_units=-4321.4)
last = json.loads(open(SAV, encoding="utf-8").read().strip().splitlines()[-1])
check("_savings.log guarda tokens y NETO (puede ser negativo)",
      last["saved"] == 1234 and last["net"] == -4321, last)
_savings.log("unit", 10, "sin neto")
last = json.loads(open(SAV, encoding="utf-8").read().strip().splitlines()[-1])
check("_savings.log sin net_units no inventa el campo", "net" not in last, last)

import analyze_history as A  # noqa: E402


def mk_png(w, h):
    hdr = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", w, h) + b"\x08\x06\x00\x00\x00"
    return base64.b64encode(hdr + b"\x00" * 64).decode()


check("analizador: dimensiones PNG leidas del encabezado", A.img_dims(mk_png(1920, 1080)) == (1920, 1080))
check("analizador: una imagen gigante cuesta como mucho 1600 tokens",
      A.image_tokens(mk_png(8000, 6000))[0] <= 1600 and A.image_tokens(mk_png(100, 100))[0] < 20)
check("analizador: cmd_head ignora 'cd \"ruta con espacios\" &&'",
      A.cmd_head('cd "C:/Users/Joaquin ERE/x" && git status') == "git status", A.cmd_head('cd "C:/Users/Joaquin ERE/x" && git status'))
check("analizador: el informe versionado no contiene rutas ni identidad",
      not any(s in open(os.path.join(HERE, "history_report.json"), encoding="utf-8").read()
              for s in ("C:\\\\Users", "/c/Users", "@gmail", "Joaquin")))

ok = sum(1 for _, c in RESULTS if c)
print("=" * 60)
print("%d/%d PASS" % (ok, len(RESULTS)))
if ok == len(RESULTS):
    print("NETCOST CHECKS PASSED")
    sys.exit(0)
print("FALLOS:")
for n, c in RESULTS:
    if not c:
        print("  -", n)
sys.exit(1)

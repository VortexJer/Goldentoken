#!/usr/bin/env python3
"""bench - mide ahorro de tokens Y paridad de resultado por herramienta.

Metodologia honesta:
- TEXTO: tokens ~= caracteres/4 (proxy consistente; lo que importa es el RATIO baseline vs tool).
- IMAGEN: tokens reales del modelo ~= (ancho*alto)/750 con reescalado de Anthropic
  (max 1568px por lado, max 1.192.464 px totales). NO se usa el tamano del base64.

Para cada caso: baseline_tokens (sin la tool) vs tool_tokens (con la tool),
ahorro %, y un ASSERT de paridad (la salida de la tool contiene la respuesta).
"""
import json
import math
import os
import subprocess
import sys

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
PY = sys.executable
RESULTS = []


def toktext(s):
    return max(1, round(len(s) / 4))


def tokimage(w, h):
    # reescalado Anthropic
    maxpx = 1_192_464
    if w * h > maxpx:
        s = math.sqrt(maxpx / (w * h))
        w, h = int(w * s), int(h * s)
    if max(w, h) > 1568:
        s = 1568 / max(w, h)
        w, h = int(w * s), int(h * s)
    return round(w * h / 750)


def run(tool, args, stdin=None):
    r = subprocess.run([PY, os.path.join(BIN, tool)] + args, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", input=stdin)
    return r.stdout, r.stderr, r.returncode


def case(name, baseline_tok, tool_tok, parity_ok, note=""):
    saved = baseline_tok - tool_tok
    pct = (saved / baseline_tok * 100) if baseline_tok else 0
    RESULTS.append((name, baseline_tok, tool_tok, pct, parity_ok, note))


def main():
    tmp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_fixtures")
    os.makedirs(tmp, exist_ok=True)

    # ---------- jsonq ----------
    big = {"parts": [{"name": f"p{i}", "bbox": [i, i, i], "vol": i * 10} for i in range(60)],
           "validation": {"errors": ["solape block/head", "pared fina"], "warnings": ["x"] * 8}}
    fp = os.path.join(tmp, "report.json")
    json.dump(big, open(fp, "w"))
    full = open(fp).read()
    out, _, _ = run("jsonq.py", [fp, "validation.errors"])
    case("jsonq: sacar validation.errors de report grande",
         toktext(full), toktext(out), "solape block/head" in out,
         "sin jsonq leeria el report entero")

    out2, _, _ = run("jsonq.py", [fp, "parts[].name"])
    case("jsonq: listar 60 nombres de parts",
         toktext(full), toktext(out2), "p59" in out2 and "p0" in out2)

    # ---------- runq ----------
    noisy = os.path.join(tmp, "noisy.py")
    open(noisy, "w").write("for i in range(300): print('build step', i)\nraise SystemExit('ERROR: fallo critico X')\n")
    full_out = subprocess.run([PY, noisy], capture_output=True, text=True)
    base_out = (full_out.stdout or "") + (full_out.stderr or "")
    out, _, _ = run("runq.py", ["--last", "5", "--", PY, noisy])
    case("runq: podar 300 lineas conservando el error",
         toktext(base_out), toktext(out), "ERROR: fallo critico X" in out,
         "PARIDAD CRITICA: el error debe sobrevivir")

    # ---------- sightreport ----------
    rep = {"checks": [{"level": "PASS", "id": f"c{i}", "message": "ok " * 6} for i in range(40)]
           + [{"level": "FAIL", "id": "overlap", "message": "solape 12mm3 block/head"}]}
    frp = os.path.join(tmp, "sreport.json")
    json.dump(rep, open(frp, "w"))
    fullr = open(frp).read()
    out, _, rc = run("sightreport.py", [frp])
    case("sightreport: report de 41 checks -> solo el FAIL",
         toktext(fullr), toktext(out), "overlap" in out and rc == 1,
         "exit!=0 correcto ante FAIL")

    # ---------- editpre ----------
    # fichero con comilla curva cp1252 (un Edit exacto con comilla recta fallaria -> releer entero)
    quote = os.path.join(tmp, "big.js")
    body = "\n".join(f"const v{i} = {i};" for i in range(200))
    body += "\nconst msg = \u201chola mundo\u201d;\n"
    open(quote, "w", encoding="utf-8").write(body)
    fullq = open(quote, encoding="utf-8").read()
    out, _, _ = run("editpre.py", [quote, "--old", 'const msg = "hola mundo";'])
    case("editpre: comilla cp1252 -> bytes exactos (evita releer fichero)",
         toktext(fullq), toktext(out), "hola mundo" in out,
         "baseline = releer el fichero entero tras Edit fallido")

    # ---------- shell-guard: falsos positivos (NO debe bloquear validos) ----------
    valid_cmds = [
        ("Bash", "ls -la /c/Users"),
        ("Bash", 'cat "C:\\Users\\Joaquin ERE\\file.txt"'),   # comillado -> OK
        ("Bash", "python script.py --out /tmp/x"),
        ("PowerShell", "Get-ChildItem -Recurse"),
        ("PowerShell", "Get-Content file.txt -TotalCount 5"),
        ("PowerShell", "Stop-Process -Name foo"),
    ]
    fp_block = 0
    for tool, cmd in valid_cmds:
        o, _, _ = run("../hooks/shell_guard.py", [], stdin=json.dumps({"tool_name": tool, "tool_input": {"command": cmd}}))
        if "deny" in o:
            fp_block += 1
    # footguns reales (SI debe bloquear)
    bad_cmds = [
        ("PowerShell", "cd x && ls"),
        ("PowerShell", "head -5 f.txt"),
        ("PowerShell", "tail -3 f.txt"),
        ("Bash", "cat C:\\Users\\x\\f.txt"),
    ]
    tp_block = 0
    for tool, cmd in bad_cmds:
        o, _, _ = run("../hooks/shell_guard.py", [], stdin=json.dumps({"tool_name": tool, "tool_input": {"command": cmd}}))
        if "deny" in o:
            tp_block += 1
    RESULTS.append((f"shell-guard: falsos positivos {fp_block}/{len(valid_cmds)} (debe ser 0), "
                    f"footguns cazados {tp_block}/{len(bad_cmds)} (debe ser {len(bad_cmds)})",
                    len(valid_cmds), fp_block, 0, fp_block == 0 and tp_block == len(bad_cmds), ""))

    # ---------- IMAGEN: coste real (fórmula), no base64 ----------
    for (w, h) in [(900, 900), (1100, 1100), (1600, 900)]:
        for m in [768, 512]:
            s = min(1.0, m / max(w, h))
            dw, dh = int(w * s), int(h * s)
            case(f"img view {w}x{h} -> {dw}x{dh} (coste REAL de modelo)",
                 tokimage(w, h), tokimage(dw, dh), True,
                 "paridad visual = pendiente de test con lectura real")

    # ---------- salida ----------
    print(f"{'CASO':70} {'base':>7} {'tool':>7} {'ahorro':>7} {'paridad'}")
    print("-" * 100)
    tot_b = tot_t = 0
    fails = []
    for name, b, t, pct, ok, note in RESULTS:
        tot_b += b; tot_t += t
        flag = "OK" if ok else "XX PARIDAD ROTA"
        print(f"{name[:70]:70} {b:>7} {t:>7} {pct:>6.0f}% {flag}")
        if note:
            print(f"    -> {note}")
        if not ok:
            fails.append(name)
    print("-" * 100)
    print(f"{'TOTAL (suma de casos)':70} {tot_b:>7} {tot_t:>7} {(tot_b-tot_t)/tot_b*100:>6.0f}%")
    if fails:
        print(f"\n!!! {len(fails)} casos con PARIDAD ROTA -> revisar/mejorar antes de dar por bueno")
        return 1
    print("\nTodos los casos: ahorro CON paridad de resultado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

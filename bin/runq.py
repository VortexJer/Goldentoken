#!/usr/bin/env python3
"""runq - ejecuta un comando y poda su salida verbosa SIN perder los errores.

Comandos como `solidsight build`, pytest, npm o curl vuelcan cientos de lineas
al contexto. runq captura stdout+stderr, imprime SIEMPRE las lineas de
error/fail/traceback + las ultimas N, con conteo de lineas ocultas, y devuelve
el exit code REAL.

Uso:
  runq [--last 8] [--errors-only] [--grep RE] [--preset solidsight] [--save F] -- <comando...>
  runq --last 12 -- pytest -q

La salida COMPLETA se guarda siempre (por defecto .goldentokens/runq-last.txt) para
que puedas `peek`/Read solo si hace falta.
"""
import argparse
import os
import re
import subprocess
import sys

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# logger de ahorro compartido (opcional; nunca rompe si no esta)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hooks"))
try:
    import _savings
except Exception:
    _savings = None

ERR_RE = re.compile(
    r"error|fail|traceback|exception|fatal|panic|❌|✗|\bE\d{3}\b|warning|assert|"
    r"no such file|not found|cannot|denied|refused|"
    # npm / node
    r"npm err|elifecycle|eresolve|gyp err|\berr!|unhandled|rejected|"
    # systemd / journald
    r"segfault|core dump|main process exited|unit .* entered failed|"
    r"\bdegraded\b|activating \(auto-restart\)|"
    # kubernetes / contenedores
    r"crashloopbackoff|imagepullbackoff|errimagepull|oomkilled|evicted|"
    r"backoff|probe failed|failedscheduling|failedmount|exit code|"
    # severidades de log (syslog/log4j/etc.)
    r"\[error\]|\[fatal\]|\[crit\]|severe|critical|\balert\b|\bemerg\b|\bcrit\b|"
    # salidas de proceso genericas
    r"exited with|non-?zero|returned non-?zero|abort|killed|timeout|timed out|"
    r"is not recognized|permission denied|connection (refused|reset)",
    re.IGNORECASE,
)

PRESETS = {
    "solidsight": re.compile(r"BUILD|ERROR|FAIL|scene|WARN|wrote|report", re.IGNORECASE),
}


def main():
    p = argparse.ArgumentParser(prog="runq")
    p.add_argument("--last", type=int, default=8)
    p.add_argument("--errors-only", dest="errors_only", action="store_true")
    p.add_argument("--grep")
    p.add_argument("--preset", choices=list(PRESETS))
    p.add_argument("--save", metavar="FILE",
                   help="donde volcar la salida COMPLETA (def: .goldentokens/runq-last.txt)")
    p.add_argument("--no-save", action="store_true", help="no guardar la salida completa")
    p.add_argument("cmd", nargs=argparse.REMAINDER, help="-- <comando...>")
    a = p.parse_args()

    cmd = a.cmd
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        print("runq: falta el comando (usa: runq [opts] -- <cmd...>)", file=sys.stderr)
        return 2

    keep_re = None
    if a.grep:
        try:
            keep_re = re.compile(a.grep, re.IGNORECASE)
        except re.error as ex:
            print(f"runq: --grep regex invalida: {ex}", file=sys.stderr)
            return 2

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        print(f"runq: comando no encontrado: {cmd[0]}", file=sys.stderr)
        return 127
    out = (proc.stdout or "") + (proc.stderr or "")
    lines = out.splitlines()

    # Guardar SIEMPRE la salida completa para poder inspeccionarla luego con peek/Read.
    saved_to = None
    if not a.no_save:
        saved_to = a.save or os.path.join(".goldentokens", "runq-last.txt")
        try:
            d = os.path.dirname(saved_to)
            if d:
                os.makedirs(d, exist_ok=True)
            with open(saved_to, "w", encoding="utf-8") as f:
                f.write(out)
        except Exception:
            saved_to = None

    if a.preset and not keep_re:
        keep_re = PRESETS[a.preset]

    n = len(lines)
    keep_idx = set()
    n_err = 0
    # SIEMPRE conservar lineas de error (nunca se podan)
    for i, ln in enumerate(lines):
        if ERR_RE.search(ln):
            keep_idx.add(i)
            n_err += 1
        if keep_re and keep_re.search(ln):
            keep_idx.add(i)
    if not a.errors_only:
        for i in range(max(0, n - a.last), n):
            keep_idx.add(i)

    # RED DE SEGURIDAD: el proceso fallo pero NINGUN patron de error caso ->
    # el marcador es no estandar; NO podamos (imposible ocultar un error que no
    # supimos reconocer). Mostrar todo o, si es enorme, una cola generosa.
    safety_net = False
    if proc.returncode != 0 and n_err == 0 and not a.errors_only:
        safety_net = True
        tail = max(a.last, 60)
        for i in range(max(0, n - tail), n):
            keep_idx.add(i)

    shown = sorted(keep_idx)
    hidden = n - len(shown)
    prev = -1
    for i in shown:
        if i != prev + 1 and prev != -1:
            print(f"   ... ({i - prev - 1} lineas ocultas)")
        print(lines[i])
        prev = i
    tail_note = f" | completa en {saved_to}" if saved_to and hidden > 0 else ""
    if safety_net:
        print(f"[runq] AVISO: exit={proc.returncode} sin marcador de error reconocido "
              f"-> no se podo la cola (posible error en formato no estandar). "
              f"{hidden}/{n} lineas ocultas.{tail_note}")
    elif hidden > 0:
        print(f"[runq] {hidden}/{n} lineas ocultas | exit={proc.returncode}{tail_note}")
    else:
        print(f"[runq] exit={proc.returncode}")

    # Loguear ahorro estimado: caracteres de las lineas podadas / 4.
    if _savings and hidden > 0 and not safety_net:
        hidden_chars = sum(len(lines[i]) + 1 for i in range(n) if i not in keep_idx)
        _savings.log("runq", hidden_chars // 4, note=f"{hidden} lineas podadas")
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())

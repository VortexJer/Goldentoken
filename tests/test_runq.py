import os, subprocess, sys

RUNQ = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "runq.py")
PY = sys.executable
OK = []

def run_with(script_lines, exit_code, extra=None):
    """Genera un script python que imprime lineas y sale con exit_code, lo pasa por runq."""
    body = "; ".join([f'print({l!r})' for l in script_lines]) + f"; import sys; sys.exit({exit_code})"
    cmd = [PY, RUNQ] + (extra or []) + ["--", PY, "-c", body]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout + r.stderr

def check(name, cond, out=""):
    OK.append(cond)
    print(("PASS" if cond else "FAIL") + " " + name)
    if not cond:
        print("   ---\n" + "\n".join("   " + l for l in out.splitlines()[:20]))

# relleno de ruido para forzar poda
noise = [f"info: paso {i} ok" for i in range(30)]

# 1) npm: "npm ERR! code ELIFECYCLE" (antes NO casaba: 'ERR' != 'error')
out = run_with(noise + ["npm ERR! code ELIFECYCLE", "npm ERR! errno 1"], 1)
check("runq conserva 'npm ERR!'", "npm ERR! code ELIFECYCLE" in out, out)

# 2) K8s: CrashLoopBackOff
out = run_with(noise + ["State: Waiting  Reason: CrashLoopBackOff"], 1)
check("runq conserva 'CrashLoopBackOff'", "CrashLoopBackOff" in out, out)

# 3) systemd: Main process exited
out = run_with(noise + ["myservice.service: Main process exited, code=exited, status=203"], 1)
check("runq conserva 'Main process exited'", "Main process exited" in out, out)

# 4) severidad syslog [error]
out = run_with(noise + ["2026-07-24 [error] upstream timed out"], 1)
check("runq conserva '[error]'", "[error] upstream timed out" in out, out)

# 5) RED DE SEGURIDAD: exit!=0, marcador raro no reconocido -> NO poda
weird = [f"linea rara {i}" for i in range(80)] + ["katastrophe kernel 0xDEAD"]
out = run_with(weird, 3)
check("runq red de seguridad: exit!=0 sin marcador -> muestra cola + AVISO",
      "AVISO" in out and "katastrophe kernel 0xDEAD" in out, out)

# 6) caso normal exito: SI poda (no rompemos el ahorro)
out = run_with(noise, 0, extra=["--last", "4"])
check("runq exito normal SIGUE podando", "lineas ocultas" in out, out)

# 7) exit!=0 pero CON marcador estandar -> poda normal (no dispara red de seguridad)
out = run_with(noise + ["Traceback (most recent call last):", "ValueError: x"], 1)
check("runq exit!=0 con marcador -> poda normal (sin red de seguridad)",
      "ValueError: x" in out and "AVISO" not in out, out)

print(f"\n{sum(OK)}/{len(OK)} PASS")
sys.exit(0 if all(OK) else 1)

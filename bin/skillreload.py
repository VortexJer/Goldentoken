#!/usr/bin/env python3
"""skillreload - recarga una skill *sight tras editarla, en un comando.

Sustituye el ritual manual: matar el proceso .exe, pip install
--force-reinstall --no-deps ./<skill>, e importar para verificar version.

Uso:
  skillreload <nombre> [--dir <ruta-al-paquete>] [--python <exe>]
"""
import argparse
import os
import subprocess
import sys

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        class _R:
            returncode, stdout, stderr = 127, "", f"no encontrado: {cmd[0]}"
        return _R()


def main():
    p = argparse.ArgumentParser(prog="skillreload")
    p.add_argument("name")
    p.add_argument("--dir", help="ruta al paquete (default: ./<name> o .)")
    p.add_argument("--python", default=sys.executable)
    a = p.parse_args()

    # pip trata 'nombre' sin './' como paquete de PyPI; forzar ruta local con os.path.join
    def _local(d):
        # normaliza un dir local relativo ('mypkg') a './mypkg' para que pip no lo busque en PyPI
        if os.path.isdir(d) and not d.startswith((".", "/", "\\")) and not (len(d) > 1 and d[1] == ":"):
            return os.path.join(".", d)
        return d
    pkg = _local(a.dir) if a.dir else (os.path.join(".", a.name) if os.path.isdir(a.name) else ".")

    # 1) matar el .exe homonimo si corre (Windows)
    if os.name == "nt":
        run(["taskkill", "/F", "/IM", f"{a.name}.exe"])
    else:
        run(["pkill", "-f", a.name])

    # 2) reinstalar
    print(f"reinstalando {a.name} desde {pkg} ...")
    r = run([a.python, "-m", "pip", "install", "--force-reinstall", "--no-deps", "-q", pkg])
    if r.returncode != 0:
        print(r.stdout[-800:])
        print(r.stderr[-800:])
        print(f"[skillreload] pip fallo (exit {r.returncode})")
        return r.returncode

    # 3) verificar import + version
    code = f"import {a.name} as m; print('{a.name}', getattr(m,'__version__','?'), 'OK')"
    r = run([a.python, "-c", code])
    out = (r.stdout + r.stderr).strip()
    print(out)
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""envkv - leer/comprobar/anadir claves en .env sin duplicar ni corromper (idempotente).

Sustituye los hacks: grep -q '^KEY=' && ... || printf 'KEY=...' >> .env, y
set -a && source <(grep -v '^#' .env).

Uso:
  envkv get KEY [--file .env]
  envkv has KEY
  envkv set KEY VALUE       # idempotente: actualiza si existe, anade si no
  envkv list
  envkv run -- <cmd...>     # ejecuta el comando con el .env cargado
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


def _read(fn):
    d, order = {}, []
    if os.path.exists(fn):
        for line in open(fn, encoding="utf-8"):
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                order.append(("raw", line.rstrip("\n")))
                continue
            k, v = s.split("=", 1)
            d[k.strip()] = v.strip()
            order.append(("kv", k.strip()))
    return d, order


def _write(fn, d, order):
    seen = set()
    out = []
    for kind, val in order:
        if kind == "raw":
            out.append(val)
        elif val in d and val not in seen:
            out.append(f"{val}={d[val]}")
            seen.add(val)
    for k, v in d.items():
        if k not in seen:
            out.append(f"{k}={v}")
    open(fn, "w", encoding="utf-8").write("\n".join(out) + "\n")


def main():
    ap = argparse.ArgumentParser(prog="envkv")
    ap.add_argument("action", choices=["get", "has", "set", "list", "run"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--file", default=".env")
    a = ap.parse_args()
    fn = a.file
    if os.path.isdir(fn):
        print(f"envkv: --file {fn} es un directorio", file=sys.stderr)
        return 2
    try:
        d, order = _read(fn)
    except (UnicodeDecodeError, OSError) as ex:
        print(f"envkv: no puedo leer {fn}: {ex}", file=sys.stderr)
        return 2

    # validar aridad antes de indexar (evita IndexError)
    need = {"get": 1, "has": 1, "set": 1}
    if a.action in need and len(a.args) < need[a.action]:
        print(f"envkv: '{a.action}' necesita una clave (uso: envkv {a.action} CLAVE)", file=sys.stderr)
        return 2

    if a.action == "get":
        k = a.args[0]
        print(d.get(k, ""))
        return 0 if k in d else 1
    if a.action == "has":
        k = a.args[0]
        print("yes" if k in d else "no")
        return 0 if k in d else 1
    if a.action == "list":
        for k, v in d.items():
            masked = v[:4] + "..." if len(v) > 8 else v
            print(f"{k}={masked}")
        return 0
    if a.action == "set":
        k, v = a.args[0], a.args[1] if len(a.args) > 1 else ""
        if "\n" in (k + v) or "\r" in (k + v):
            print("envkv: clave/valor no puede contener saltos de linea (evita inyeccion de claves)",
                  file=sys.stderr)
            return 2
        if "\n" in k or "=" in k or not k.strip():
            print("envkv: clave invalida", file=sys.stderr)
            return 2
        existed = k in d
        d[k] = v
        _write(fn, d, order)
        print(f"{'actualizado' if existed else 'anadido'} {k}")
        return 0
    if a.action == "run":
        cmd = a.args
        if cmd and cmd[0] == "--":
            cmd = cmd[1:]
        if not cmd:
            print("envkv: 'run' necesita un comando (uso: envkv run -- <cmd...>)", file=sys.stderr)
            return 2
        env = dict(os.environ)
        env.update(d)
        return subprocess.run(cmd, env=env).returncode
    return 0


if __name__ == "__main__":
    sys.exit(main())

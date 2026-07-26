#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""handoff - memoria de sesion en DISCO: apunta el estado del trabajo para poder
hacer /clear agresivo y retomar barato en la siguiente sesion.

El historial de conversacion crece sin parar y se reenvia entero cada turno. Con
handoff guardas "lo hecho / decisiones / siguiente paso" en un archivo pequeno;
luego /clear (tiras el historial) y `handoff show` te devuelve solo ese resumen.

  handoff save   [--text '...'|-]   AÑADE una entrada fechada (o desde stdin)
  handoff set    [--text '...'|-]   REEMPLAZA todo el handoff
  handoff show                      imprime el handoff actual (esto lees tras /clear)
  handoff clear                     vacia el handoff
  handoff path                      ruta del archivo

Por defecto es del proyecto (.goldentokens/handoff.md). --global lo pone en ~/.claude.
"""
import argparse
import datetime
import os
import sys

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def target(is_global):
    if is_global:
        return os.path.join(os.path.expanduser("~"), ".claude", "goldentokens-handoff.md")
    return os.path.join(".goldentokens", "handoff.md")


def read_text(a):
    if a.text == "-" or (a.text is None and not sys.stdin.isatty()):
        return sys.stdin.read().strip()
    if a.text:
        return a.text.strip()
    return ""


def main(argv=None):
    p = argparse.ArgumentParser(prog="handoff")
    p.add_argument("cmd", choices=["save", "set", "show", "clear", "path"])
    p.add_argument("--text", "-t", help="texto ('-' = stdin)")
    p.add_argument("--global", dest="is_global", action="store_true")
    a = p.parse_args(argv)

    path = target(a.is_global)

    if a.cmd == "path":
        print(os.path.abspath(path))
        return 0
    if a.cmd == "show":
        if not os.path.isfile(path):
            print("handoff: (vacio) — nada guardado todavia.")
            return 0
        with open(path, encoding="utf-8") as f:
            sys.stdout.write(f.read())
        return 0
    if a.cmd == "clear":
        if os.path.isfile(path):
            os.remove(path)
        print("handoff: limpiado.")
        return 0

    txt = read_text(a)
    if not txt:
        print("handoff: nada que guardar (usa --text '...' o pásalo por stdin).", file=sys.stderr)
        return 2
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    if a.cmd == "set":
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"# handoff (actualizado {stamp})\n\n{txt}\n")
        print(f"handoff: reemplazado ({len(txt)} chars) -> {path}")
    else:  # save = append
        new = not os.path.isfile(path)
        with open(path, "a", encoding="utf-8") as f:
            if new:
                f.write("# handoff\n")
            f.write(f"\n## {stamp}\n{txt}\n")
        print(f"handoff: entrada añadida ({len(txt)} chars) -> {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

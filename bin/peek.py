#!/usr/bin/env python3
"""peek - esqueleto de un fichero grande al ~5% de tokens, para leer por rango solo lo necesario.

En vez de Read del fichero entero (a menudo >500 lineas), peek devuelve el MAPA:
cabeceras/firmas de funcion-clase/imports con su numero de linea. Luego se hace un
Read con offset/limit dirigido a la parte que importa.

Uso:
  peek <file> [--full-signatures] [--grep RE]
Soporta .py .js/.ts/.jsx/.tsx .md y generico.
"""
import argparse
import os
import re
import sys

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

PATTERNS = {
    "py": [
        (r'^\s*(async\s+def|def)\s+\w+\s*\(', "def"),
        (r'^\s*class\s+\w+', "class"),
        (r'^\s*@\w+', "deco"),
        (r'^(import|from)\s+\S', "import"),
    ],
    "js": [
        (r'^\s*(export\s+)?(async\s+)?function\s+\w+', "func"),
        (r'^\s*(export\s+)?(default\s+)?class\s+\w+', "class"),
        (r'^\s*(export\s+)?const\s+\w+\s*=\s*(async\s*)?\(', "arrow"),
        (r'^\s*(export\s+)?(const|let|var)\s+\w+\s*=', "var"),
        (r'^\s*(import|export)\s', "mod"),
        (r'^\s*\w+\s*\([^)]*\)\s*\{', "method"),
    ],
    "md": [(r'^#{1,6}\s+\S', "head")],
}
EXT = {".py": "py", ".js": "js", ".ts": "js", ".jsx": "js", ".tsx": "js", ".mjs": "js",
       ".md": "md", ".markdown": "md"}


def _winpath(p):
    if os.name == "nt" and len(p) > 2 and p[0] == "/" and p[2] == "/" and p[1].isalpha():
        return p[1].upper() + ":/" + p[3:]
    return p


def _scan_lines(lines, grep_src, lang, full):
    """Escaneo puro (top-level para que sea picklable por multiprocessing)."""
    pats = PATTERNS.get(lang, [])
    grep = re.compile(grep_src, re.IGNORECASE) if grep_src else None
    hits = []
    for i, ln in enumerate(lines, 1):
        if grep and grep.search(ln):
            hits.append((i, "match", ln.strip()[:100]))
            continue
        for rx, kind in pats:
            if re.match(rx, ln):
                sig = ln.strip()
                if not full and len(sig) > 90:
                    sig = sig[:90] + "..."
                hits.append((i, kind, sig))
                break
    return hits


def _scan_worker(lines, grep_src, lang, full, q):
    q.put(_scan_lines(lines, grep_src, lang, full))


def main():
    ap = argparse.ArgumentParser(prog="peek")
    ap.add_argument("file")
    ap.add_argument("--full-signatures", dest="full", action="store_true")
    ap.add_argument("--grep")
    a = ap.parse_args()

    path = _winpath(a.file)
    if not os.path.exists(path):
        print(f"peek: no existe {a.file}", file=sys.stderr)
        return 2
    if os.path.isdir(path):
        print(f"peek: {a.file} es un directorio, no un fichero", file=sys.stderr)
        return 2
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()

    lang = EXT.get(os.path.splitext(path)[1].lower(), "generic")
    if a.grep == "":
        a.grep = None   # cadena vacia casa con todo -> tratar como 'sin grep'
    if a.grep:
        try:
            re.compile(a.grep, re.IGNORECASE)
        except re.error as ex:
            print(f"peek: --grep regex invalida: {ex}", file=sys.stderr)
            return 2
        # Un patron SIN metacaracteres de regex es un literal: no puede hacer backtracking
        # catastrofico, asi que se escanea en linea (rapido y fiable; evita el coste de
        # spawn de multiprocessing en Windows, que con 4s daba falsos "demasiado lento").
        if not re.search(r"[.^$*+?{}\[\]\\|()]", a.grep):
            hits = _scan_lines(lines, a.grep, lang, a.full)
            print(f"# {os.path.basename(path)} - {len(lines)} lineas, {lang}, {len(hits)} simbolos")
            if not hits:
                print("  (sin coincidencias)")
            for i, kind, sig in hits:
                print(f"  L{i:<5} {kind:6} {sig}")
            print(f"\n-> Read {a.file} con offset/limit sobre la linea que interese "
                  f"(fichero de {len(lines)} lineas).")
            return 0
        # una regex de usuario puede tener backtracking catastrofico (ReDoS) y el motor
        # corre en C bloqueando el GIL -> un hilo no se puede matar. Aislar en un PROCESO
        # que SI se puede terminar por timeout.
        import multiprocessing as mp
        import queue as _queue
        q = mp.Queue()
        proc = mp.Process(target=_scan_worker, args=(lines, a.grep, lang, a.full, q))
        proc.start()
        # Vaciar la cola ANTES de join: si el resultado es grande el hijo se bloquea
        # escribiendo en la tuberia llena y no termina -> join() daria un timeout falso.
        # Un ReDoS real nunca llega a poner nada -> q.get agota el timeout y lo matamos.
        try:
            hits = q.get(timeout=6.0)
        except _queue.Empty:
            hits = None
        proc.join(1.0)
        if proc.is_alive():
            proc.terminate()
            proc.join()
        if hits is None:
            print(f"peek: --grep '{a.grep}' demasiado lento (posible backtracking catastrofico); "
                  f"simplifica el patron.", file=sys.stderr)
            return 2
    else:
        hits = _scan_lines(lines, None, lang, a.full)

    print(f"# {os.path.basename(path)} - {len(lines)} lineas, {lang}, {len(hits)} simbolos")
    if not hits:
        print("  (sin simbolos reconocidos; usa Read con rango o --grep)")
    for i, kind, sig in hits:
        print(f"  L{i:<5} {kind:6} {sig}")
    print(f"\n-> Read {a.file} con offset/limit sobre la linea que interese "
          f"(fichero de {len(lines)} lineas).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

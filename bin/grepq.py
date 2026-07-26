#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""grepq - busqueda que RESUME en vez de volcar cada coincidencia.

Un grep normal de una palabra comun escupe cientos de lineas al contexto. grepq
devuelve: total de coincidencias, conteo POR ARCHIVO, y una MUESTRA de N lineas
representativas (con archivo:linea). Si necesitas verlo todo, ya sabes que archivo
abrir por rango.

  grepq PATRON [RUTA...] [--glob '*.py'] [--sample 8] [--files] [-i] [--fixed]
  grepq "TODO" .              resumen de TODOs por archivo
  grepq "def main" --files    solo archivos+conteo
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

SKIP_DIRS = {".git", "node_modules", "dist", "build", "out", "target", "vendor",
             ".goldentokens", "__pycache__", ".venv", "venv", ".next", "coverage",
             ".idea", ".vscode", ".mypy_cache", ".pytest_cache", ".cache", ".imgout"}
SKIP_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip", ".gz",
            ".tar", ".exe", ".dll", ".so", ".dylib", ".bin", ".lock", ".map", ".woff",
            ".woff2", ".ttf", ".mp4", ".mp3", ".pyc", ".class", ".min.js", ".min.css"}
MAX_BYTES = 2_000_000


META = re.compile(r"[.^$*+?{}\[\]\\|()]")  # si el patron no tiene esto, es literal -> no ReDoS


def iter_files(paths, globpat):
    for p in paths:
        if os.path.isfile(p):
            yield p
            continue
        for dp, dns, fns in os.walk(p):
            dns[:] = [d for d in dns if d not in SKIP_DIRS]
            for fn in fns:
                if os.path.splitext(fn)[1].lower() in SKIP_EXT:
                    continue
                if globpat:
                    import fnmatch
                    if not fnmatch.fnmatch(fn, globpat):
                        continue
                yield os.path.join(dp, fn)


def _search(paths, globpat, pat, flags, sample):
    """Escaneo puro (top-level -> picklable por multiprocessing). Devuelve
    (total, per_file, samples)."""
    rx = re.compile(pat, flags)
    per_file, samples, total = {}, [], 0
    for fp in iter_files(paths, globpat):
        try:
            if os.path.getsize(fp) > MAX_BYTES:
                continue
        except OSError:
            continue
        try:
            with open(fp, encoding="utf-8", errors="replace") as f:
                cnt = 0
                for i, ln in enumerate(f, 1):
                    if rx.search(ln):
                        cnt += 1
                        total += 1
                        if len(samples) < sample:
                            rel = os.path.relpath(fp).replace("\\", "/")
                            samples.append(f"{rel}:{i}: {ln.strip()[:160]}")
                if cnt:
                    per_file[os.path.relpath(fp).replace("\\", "/")] = cnt
        except Exception:
            continue
    return total, per_file, samples


def _search_worker(paths, globpat, pat, flags, sample, q):
    q.put(_search(paths, globpat, pat, flags, sample))


def main(argv=None):
    p = argparse.ArgumentParser(prog="grepq")
    p.add_argument("pattern")
    p.add_argument("paths", nargs="*", default=["."])
    p.add_argument("--glob", help="filtra por nombre, p.ej. '*.py'")
    p.add_argument("--sample", type=int, default=8, help="lineas de muestra (def 8)")
    p.add_argument("--files", action="store_true", help="solo archivos + conteo")
    p.add_argument("-i", "--ignore-case", action="store_true")
    p.add_argument("--fixed", action="store_true", help="patron literal, no regex")
    a = p.parse_args(argv)

    pat = re.escape(a.pattern) if a.fixed else a.pattern
    flags = re.IGNORECASE if a.ignore_case else 0
    try:
        re.compile(pat, flags)
    except re.error as ex:
        print(f"grepq: regex invalida: {ex}", file=sys.stderr)
        return 2

    paths = a.paths or ["."]
    literal = a.fixed or not META.search(a.pattern)
    if literal:
        # un literal no puede hacer backtracking catastrofico -> escaneo directo
        total, per_file, samples = _search(paths, a.glob, pat, flags, a.sample)
    else:
        # regex de usuario: puede tener ReDoS (bloquea el GIL en C, un hilo no se mata).
        # Aislar en un PROCESO que si se puede terminar por timeout. Vaciar la cola antes
        # de join (payload pequeño, pero seguimos el patron seguro de peek).
        import multiprocessing as mp
        import queue as _queue
        q = mp.Queue()
        proc = mp.Process(target=_search_worker, args=(paths, a.glob, pat, flags, a.sample, q))
        proc.start()
        try:
            total, per_file, samples = q.get(timeout=float(os.environ.get("GT_GREPQ_TIMEOUT", "8")))
        except _queue.Empty:
            proc.terminate()
            proc.join()
            print(f"grepq: patron /{a.pattern}/ demasiado lento (posible ReDoS); "
                  f"simplificalo o usa --fixed.", file=sys.stderr)
            return 2
        proc.join(1.0)
        if proc.is_alive():
            proc.terminate()
            proc.join()

    if total == 0:
        print(f"grepq: 0 coincidencias de /{a.pattern}/")
        return 1
    print(f"# /{a.pattern}/  -> {total} coincidencias en {len(per_file)} archivos")
    for rel, c in sorted(per_file.items(), key=lambda x: -x[1]):
        print(f"  {c:>4}  {rel}")
    if not a.files:
        print(f"\n  muestra ({len(samples)}/{total}):")
        for s in samples:
            print(f"    {s}")
        if total > len(samples):
            print(f"    ... {total - len(samples)} mas (abre el archivo por rango si hace falta)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

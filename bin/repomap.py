#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""repomap - memoria de proyecto: un mapa compacto del repo, generado UNA vez y
consultado barato, para no re-explorar con grep/glob/read en cada sesion.

  repomap build [root]        escanea y escribe .goldentokens/repomap.json
  repomap show  [--files]     resumen compacto (arbol + simbolos clave)
  repomap query TERM          archivos/simbolos que casan TERM (sin re-grep)
  repomap stat                tamano del repo y del mapa

El mapa guarda, por archivo fuente: ruta, lineas, y simbolos de nivel superior
(funciones/clases/exports). Se salta .git, node_modules, dist, build, binarios y
archivos enormes. Pensado para que la IA pregunte "donde esta X" en ~200 tokens
en vez de leer medio repo.
"""
import argparse
import json
import os
import re
import sys

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

MAP_DIR = ".goldentokens"
MAP_FILE = os.path.join(MAP_DIR, "repomap.json")

SKIP_DIRS = {".git", "node_modules", "dist", "build", "out", "target", "vendor",
             ".goldentokens", "__pycache__", ".venv", "venv", ".next", "coverage",
             ".idea", ".vscode", ".mypy_cache", ".pytest_cache", ".cache", "bin.obj"}
SKIP_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip",
            ".gz", ".tar", ".exe", ".dll", ".so", ".dylib", ".bin", ".lock",
            ".map", ".woff", ".woff2", ".ttf", ".mp4", ".mp3", ".pyc", ".class"}
MAX_BYTES = 400_000  # un archivo mayor no se indexa por simbolos (solo se lista)

# lenguaje por extension
LANG = {".py": "py", ".js": "js", ".jsx": "js", ".ts": "ts", ".tsx": "ts",
        ".mjs": "js", ".cjs": "js", ".go": "go", ".rs": "rs", ".java": "java",
        ".rb": "rb", ".php": "php", ".c": "c", ".h": "c", ".cpp": "cpp",
        ".cs": "cs", ".kt": "kt", ".swift": "swift", ".sh": "sh"}

# patrones de simbolo de nivel superior por lenguaje (regex, etiqueta)
SYM = {
    "py": [(r"^\s*def\s+(\w+)", "def"), (r"^\s*class\s+(\w+)", "class")],
    "js": [(r"^\s*(?:export\s+)?(?:async\s+)?function\s+(\w+)", "fn"),
           (r"^\s*(?:export\s+)?class\s+(\w+)", "class"),
           (r"^\s*(?:export\s+)?const\s+(\w+)\s*=\s*(?:async\s*)?\(", "fn")],
    "ts": [(r"^\s*(?:export\s+)?(?:async\s+)?function\s+(\w+)", "fn"),
           (r"^\s*(?:export\s+)?(?:abstract\s+)?class\s+(\w+)", "class"),
           (r"^\s*(?:export\s+)?interface\s+(\w+)", "iface"),
           (r"^\s*(?:export\s+)?type\s+(\w+)", "type"),
           (r"^\s*(?:export\s+)?const\s+(\w+)\s*[:=]", "const")],
    "go": [(r"^\s*func\s+(?:\([^)]*\)\s*)?(\w+)", "func"),
           (r"^\s*type\s+(\w+)\s+", "type")],
    "rs": [(r"^\s*(?:pub\s+)?fn\s+(\w+)", "fn"),
           (r"^\s*(?:pub\s+)?struct\s+(\w+)", "struct"),
           (r"^\s*(?:pub\s+)?enum\s+(\w+)", "enum"),
           (r"^\s*(?:pub\s+)?trait\s+(\w+)", "trait")],
    "java": [(r"^\s*(?:public|private|protected).*\bclass\s+(\w+)", "class"),
             (r"^\s*(?:public|private|protected).*\binterface\s+(\w+)", "iface")],
    "rb": [(r"^\s*def\s+(\w+)", "def"), (r"^\s*class\s+(\w+)", "class"),
           (r"^\s*module\s+(\w+)", "module")],
    "c": [(r"^\w[\w\s\*]*\s+(\w+)\s*\([^;]*\)\s*\{?\s*$", "fn")],
    "cpp": [(r"^\w[\w\s\*:<>]*\s+(\w+)\s*\([^;]*\)\s*\{?\s*$", "fn"),
            (r"^\s*class\s+(\w+)", "class")],
    "cs": [(r"^\s*(?:public|private|protected|internal).*\bclass\s+(\w+)", "class"),
           (r"^\s*(?:public|private|protected|internal).*\binterface\s+(\w+)", "iface")],
    "sh": [(r"^\s*(?:function\s+)?(\w+)\s*\(\)\s*\{", "fn")],
}
_SYM_C = {lang: [(re.compile(rx), tag) for rx, tag in pats] for lang, pats in SYM.items()}


def iter_files(root):
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP_DIRS and not d.startswith(".git")]
        for fn in fns:
            ext = os.path.splitext(fn)[1].lower()
            if ext in SKIP_EXT:
                continue
            yield os.path.join(dp, fn), ext


def symbols(path, lang, cap=40):
    out = []
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for i, ln in enumerate(f, 1):
                if len(ln) > 400:
                    continue
                for rx, tag in _SYM_C.get(lang, []):
                    m = rx.match(ln)
                    if m:
                        out.append([i, tag, m.group(1)])
                        break
                if len(out) >= cap:
                    break
    except Exception:
        pass
    return out


def do_build(root):
    root = os.path.abspath(root)
    files = {}
    n_sym = 0
    for path, ext in iter_files(root):
        try:
            size = os.path.getsize(path)
        except OSError:
            continue
        rel = os.path.relpath(path, root).replace("\\", "/")
        lang = LANG.get(ext, ext.lstrip(".") or "?")
        entry = {"bytes": size, "lang": lang}
        if ext in LANG and size <= MAX_BYTES:
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    entry["lines"] = sum(1 for _ in f)
            except Exception:
                entry["lines"] = 0
            syms = symbols(path, lang)
            if syms:
                entry["symbols"] = syms
                n_sym += len(syms)
        files[rel] = entry
    os.makedirs(os.path.join(root, MAP_DIR), exist_ok=True)
    data = {"root": root, "n_files": len(files), "n_symbols": n_sym, "files": files}
    with open(os.path.join(root, MAP_FILE), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    print(f"repomap: {len(files)} archivos, {n_sym} simbolos -> {MAP_FILE}")
    return 0


def load():
    if not os.path.isfile(MAP_FILE):
        print(f"repomap: no hay mapa. Ejecuta primero: repomap build", file=sys.stderr)
        return None
    with open(MAP_FILE, encoding="utf-8") as f:
        return json.load(f)


def do_show(files_only):
    data = load()
    if not data:
        return 2
    files = data["files"]
    print(f"# repomap: {data['n_files']} archivos, {data['n_symbols']} simbolos")
    for rel in sorted(files):
        e = files[rel]
        ln = f" {e['lines']}L" if "lines" in e else ""
        print(f"  {rel} [{e['lang']}{ln}]")
        if not files_only:
            for i, tag, name in e.get("symbols", [])[:12]:
                print(f"      L{i:<4} {tag:6} {name}")
    return 0


def do_query(term):
    data = load()
    if not data:
        return 2
    t = term.lower()
    hits = 0
    for rel in sorted(data["files"]):
        e = data["files"][rel]
        file_hit = t in rel.lower()
        sym_hits = [(i, tag, name) for i, tag, name in e.get("symbols", [])
                    if t in name.lower()]
        if file_hit or sym_hits:
            hits += 1
            print(f"  {rel} [{e['lang']}]")
            for i, tag, name in sym_hits[:20]:
                print(f"      L{i:<4} {tag:6} {name}")
    if not hits:
        print(f"repomap: sin coincidencias para '{term}'")
    return 0


def do_stat():
    data = load()
    if not data:
        return 2
    tot = sum(e["bytes"] for e in data["files"].values())
    map_bytes = os.path.getsize(MAP_FILE)
    print(f"repomap: {data['n_files']} archivos ({tot:,} bytes de codigo), "
          f"{data['n_symbols']} simbolos. Mapa: {map_bytes:,} bytes "
          f"(~{map_bytes // 4:,} tokens para tenerlo entero).")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="repomap")
    sub = p.add_subparsers(dest="cmd")
    b = sub.add_parser("build"); b.add_argument("root", nargs="?", default=".")
    s = sub.add_parser("show"); s.add_argument("--files", action="store_true")
    q = sub.add_parser("query"); q.add_argument("term")
    sub.add_parser("stat")
    a = p.parse_args(argv)
    if a.cmd == "build":
        return do_build(a.root)
    if a.cmd == "show":
        return do_show(a.files)
    if a.cmd == "query":
        return do_query(a.term)
    if a.cmd == "stat":
        return do_stat()
    p.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())

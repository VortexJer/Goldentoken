#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""nbstrip - lee un Jupyter .ipynb SIN sus salidas pesadas (imagenes en base64).

Un notebook con graficos lleva las imagenes PNG embebidas en base64 dentro del JSON:
leerlo crudo mete cientos de miles de tokens. nbstrip muestra el CODIGO (y markdown),
y por cada salida pone un marcador con su tamano en vez del blob.

  nbstrip f.ipynb                 codigo + markdown, salidas resumidas
  nbstrip f.ipynb --code-only     solo celdas de codigo
  nbstrip f.ipynb --with-text     incluye salidas de texto (truncadas), nunca imagenes
  nbstrip f.ipynb --max-out 800   limite de chars por salida de texto (def 800)
"""
import argparse
import json
import os
import sys

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def _txt(x):
    return "".join(x) if isinstance(x, list) else str(x)


def summarize_output(out, with_text, max_out):
    t = out.get("output_type")
    data = out.get("data", {})
    # imagenes / blobs: NUNCA volcar el base64
    for mime in ("image/png", "image/jpeg", "image/gif", "application/pdf"):
        if mime in data:
            blob = _txt(data[mime])
            return f"    [output {mime}: {len(blob)} chars base64 omitidos -> usa img si lo necesitas]"
    if t == "stream":
        txt = _txt(out.get("text", ""))
        if with_text:
            return "    [stream]\n" + _trunc(txt, max_out)
        return f"    [stream: {len(txt)} chars omitidos]"
    if t in ("execute_result", "display_data"):
        if "text/plain" in data:
            txt = _txt(data["text/plain"])
            if with_text:
                return "    [text/plain]\n" + _trunc(txt, max_out)
            return f"    [text/plain: {len(txt)} chars omitidos]"
        if "text/html" in data:
            return f"    [text/html: {len(_txt(data['text/html']))} chars omitidos]"
        return f"    [{t}: {', '.join(data.keys())}]"
    if t == "error":
        ename = out.get("ename", "")
        evalue = out.get("evalue", "")
        return f"    [error] {ename}: {evalue}"
    return f"    [{t}]"


def _trunc(txt, n):
    lines = txt.rstrip("\n").split("\n")
    body = "\n".join("      " + ln for ln in lines)
    if len(body) > n:
        body = body[:n] + f"\n      ... (+{len(body) - n} chars)"
    return body


def main(argv=None):
    p = argparse.ArgumentParser(prog="nbstrip")
    p.add_argument("file")
    p.add_argument("--code-only", action="store_true")
    p.add_argument("--with-text", action="store_true", help="incluye salidas de texto")
    p.add_argument("--max-out", type=int, default=800)
    a = p.parse_args(argv)

    if not os.path.isfile(a.file):
        print(f"nbstrip: no existe: {a.file}", file=sys.stderr)
        return 2
    try:
        with open(a.file, encoding="utf-8", errors="replace") as f:
            nb = json.load(f)
    except Exception as ex:
        print(f"nbstrip: no es un .ipynb valido: {ex}", file=sys.stderr)
        return 2

    cells = nb.get("cells", [])
    print(f"# {os.path.basename(a.file)} - {len(cells)} celdas")
    saved_blobs = 0
    for i, cell in enumerate(cells):
        ctype = cell.get("cell_type")
        src = _txt(cell.get("source", "")).rstrip("\n")
        if ctype == "code":
            print(f"\n--- [{i}] code ---")
            print(src if src else "  (vacia)")
            if not a.code_only:
                for out in cell.get("outputs", []):
                    line = summarize_output(out, a.with_text, a.max_out)
                    if "base64 omitidos" in line:
                        saved_blobs += 1
                    print(line)
        elif ctype == "markdown" and not a.code_only:
            print(f"\n--- [{i}] markdown ---")
            print(_trunc(src, a.max_out).replace("      ", "  "))
    if saved_blobs:
        print(f"\n[nbstrip] {saved_blobs} salidas de imagen omitidas (base64).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

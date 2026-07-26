#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pdftext - saca el TEXTO de un PDF (barato) en vez de leerlo como imagen (caro).

  pdftext info  <f.pdf>                 paginas + si tiene texto seleccionable
  pdftext text  <f.pdf> [--pages 1-5] [--max-chars N]
  pdftext render <f.pdf> [--pages 1-3] [--dpi 120]   paginas -> PNG para `img view`

Un PDF volcado como imagen cuesta ~1300 tokens por pagina; su texto suele costar
una fraccion. Para PDFs escaneados (sin texto) usa `render` y luego `img view`.

Requiere PyMuPDF (fitz) o pypdf. Si no hay ninguno: rc=4 con instruccion de pip.
"""
import argparse
import os
import sys

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

_BACKEND = None
try:
    import fitz  # PyMuPDF
    _BACKEND = "fitz"
except Exception:
    try:
        import pypdf
        _BACKEND = "pypdf"
    except Exception:
        _BACKEND = None


def _need():
    if _BACKEND:
        return True
    print("pdftext: falta PyMuPDF o pypdf -> pip install pymupdf", file=sys.stderr)
    return False


def parse_pages(spec, n):
    """'1-5' / '3' / '2,4,6' -> lista de indices 0-based dentro de [0,n)."""
    if not spec:
        return list(range(n))
    out = []
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            a, _, b = part.partition("-")
            try:
                a, b = int(a), int(b)
            except ValueError:
                continue
            out += list(range(a, b + 1))
        elif part.isdigit():
            out.append(int(part))
    return [p - 1 for p in out if 1 <= p <= n]


def _open(path):
    if not os.path.isfile(path):
        print(f"pdftext: no existe: {path}", file=sys.stderr)
        return None
    try:
        if _BACKEND == "fitz":
            return fitz.open(path)
        return pypdf.PdfReader(path)
    except Exception as ex:
        print(f"pdftext: no se pudo abrir el PDF (¿corrupto o cifrado?): {ex}", file=sys.stderr)
        return None


def _npages(doc):
    return doc.page_count if _BACKEND == "fitz" else len(doc.pages)


def _page_text(doc, i):
    if _BACKEND == "fitz":
        return doc[i].get_text()
    return doc.pages[i].extract_text() or ""


def do_info(path):
    doc = _open(path)
    if doc is None:
        return 2
    n = _npages(doc)
    sample = "".join(_page_text(doc, i) for i in range(min(n, 3)))
    has_text = len(sample.strip()) > 20
    print(f"pdftext: {os.path.basename(path)} - {n} paginas, backend={_BACKEND}")
    if has_text:
        est = len(sample) // 4
        print(f"  texto seleccionable: SI (primeras paginas ~{est:,} tok de texto).")
        print(f"  -> pdftext text {os.path.basename(path)}")
    else:
        print("  texto seleccionable: NO (probable escaneo).")
        print(f"  -> pdftext render {os.path.basename(path)} && img view <png>")
    return 0


def do_text(path, pages, max_chars):
    doc = _open(path)
    if doc is None:
        return 2
    n = _npages(doc)
    idxs = parse_pages(pages, n)
    total = 0
    empty = 0
    for i in idxs:
        t = _page_text(doc, i).strip()
        if not t:
            empty += 1
            continue
        header = f"\n----- pagina {i + 1} -----\n"
        room = max_chars - total
        if room <= 0:
            print(f"\n[pdftext] cortado en {max_chars:,} chars; usa --pages o sube --max-chars.")
            break
        body = t[:room]
        sys.stdout.write(header + body + "\n")
        total += len(body)
    if empty == len(idxs) and idxs:
        print("[pdftext] esas paginas no tienen texto (escaneo?). Usa `pdftext render`.")
    print(f"[pdftext] {total:,} chars (~{total // 4:,} tok) de {len(idxs)} paginas.")
    return 0


def do_render(path, pages, dpi):
    if _BACKEND != "fitz":
        print("pdftext render: requiere PyMuPDF (fitz) -> pip install pymupdf", file=sys.stderr)
        return 4
    doc = _open(path)
    if doc is None:
        return 2
    n = _npages(doc)
    idxs = parse_pages(pages, n)
    outdir = ".goldentokens"
    os.makedirs(outdir, exist_ok=True)
    base = os.path.splitext(os.path.basename(path))[0]
    zoom = dpi / 72.0
    mat = fitz.Matrix(zoom, zoom)
    made = []
    for i in idxs:
        pix = doc[i].get_pixmap(matrix=mat)
        out = os.path.join(outdir, f"{base}.p{i + 1}.png")
        pix.save(out)
        made.append(out)
    for m in made:
        print(m)
    print(f"[pdftext] {len(made)} paginas renderizadas. Leelas con: img view <png>")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="pdftext")
    sub = p.add_subparsers(dest="cmd")
    pi = sub.add_parser("info"); pi.add_argument("pdf")
    pt = sub.add_parser("text"); pt.add_argument("pdf")
    pt.add_argument("--pages"); pt.add_argument("--max-chars", type=int, default=24000)
    pr = sub.add_parser("render"); pr.add_argument("pdf")
    pr.add_argument("--pages"); pr.add_argument("--dpi", type=int, default=120)
    a = p.parse_args(argv)
    if not a.cmd:
        p.print_help()
        return 2
    if not _need():
        return 4
    if a.cmd == "info":
        return do_info(a.pdf)
    if a.cmd == "text":
        return do_text(a.pdf, a.pages, a.max_chars)
    if a.cmd == "render":
        return do_render(a.pdf, a.pages, a.dpi)
    return 2


if __name__ == "__main__":
    sys.exit(main())

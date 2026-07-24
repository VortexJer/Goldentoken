#!/usr/bin/env python3
"""editpre - preflight de un Edit ANTES de emitirlo.

Un Edit falla cuando old_string no casa EXACTO (comillas curvas cp1252<->utf8,
guiones largos, CRLF vs LF, o contenido ya cambiado) o si el fichero no se leyo.
La reaccion habitual es releer el fichero ENTERO (~3-4k tok) y reintentar.
editpre diagnostica sin escribir y devuelve los BYTES EXACTOS on-disk a usar.

Uso:
  editpre <file> --old "<texto|@fichero>" [--new "<texto|@fichero>"] [--json]
Salida: occurrences, exact_match, suggested_old_string, line_start/end, context, ambiguous.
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

# normalizaciones 1:1 (preservan longitud -> offsets mapeables)
NORM = {
    0x2018: 0x27, 0x2019: 0x27, 0x201b: 0x27,      # ' ' ‛ -> '
    0x201c: 0x22, 0x201d: 0x22,                      # " " -> "
    0x2013: 0x2d, 0x2014: 0x2d, 0x2212: 0x2d,        # – — − -> -
    0x00a0: 0x20,                                     # nbsp -> space
}


def _winpath(p):
    if os.name == "nt" and len(p) > 2 and p[0] == "/" and p[2] == "/" and p[1].isalpha():
        return p[1].upper() + ":/" + p[3:]
    return p


def _read(path):
    with open(_winpath(path), "rb") as f:
        raw = f.read()
    for enc in ("utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(enc), enc
        except Exception:
            continue
    return raw.decode("utf-8", "replace"), "utf-8?"


def _arg(v):
    # '@@x' -> literal '@x' (escape); '@fichero' -> contenido del fichero SOLO si existe
    # (asi '@property', '@app.route'... se tratan como literales cuando no hay tal fichero)
    if v and v.startswith("@@"):
        return v[1:]
    if v and v.startswith("@"):
        fp = _winpath(v[1:])
        if os.path.exists(fp):
            with open(fp, encoding="utf-8") as f:
                return f.read()
        return v  # no existe el fichero -> es un literal que empieza por '@'
    return v or ""


def _ondisk_slice(text, lf_start, lf_len):
    """Devuelve la subcadena EXACTA on-disk (con sus CRLF/LF reales) que corresponde
    a text_lf[lf_start:lf_start+lf_len]. Immune a saltos de linea MIXTOS: no reinyecta
    \\r\\n global, extrae los bytes tal cual estan en el fichero."""
    orig_start = None
    lf_i = 0
    i = 0
    n = len(text)
    while True:
        if lf_i == lf_start and orig_start is None:
            orig_start = i
        if lf_i == lf_start + lf_len:
            return text[orig_start:i]
        if i >= n:
            break
        if text[i] == "\r" and i + 1 < n and text[i + 1] == "\n":
            i += 2  # \r\n cuenta como UN char en text_lf
        else:
            i += 1
        lf_i += 1
    return text[orig_start:] if orig_start is not None else ""


def _lines_at(text, idx):
    start = text.count("\n", 0, idx) + 1
    return start


def main():
    p = argparse.ArgumentParser(prog="editpre")
    p.add_argument("file")
    p.add_argument("--old", required=True)
    p.add_argument("--new")
    p.add_argument("--json", action="store_true")
    a = p.parse_args()

    if not os.path.exists(_winpath(a.file)):
        out = {"error": "file_not_found", "file": a.file}
        print(json.dumps(out) if a.json else f"ERROR: no existe {a.file}")
        return 2
    if os.path.isdir(_winpath(a.file)):
        out = {"error": "is_a_directory", "file": a.file}
        print(json.dumps(out) if a.json else f"ERROR: {a.file} es un directorio")
        return 2

    text, enc = _read(a.file)
    old = _arg(a.old)
    old_lf = old.replace("\r\n", "\n")
    text_lf = text.replace("\r\n", "\n")

    result = {"file": a.file, "encoding": enc, "exact_match": False,
              "occurrences": 0, "ambiguous": False}

    # 1) exacto
    n = text.count(old)
    if n == 0 and old_lf != old:
        n = text_lf.count(old_lf)
    if n >= 1:
        idx = text_lf.find(old_lf)
        result.update(exact_match=True, occurrences=n, ambiguous=(n > 1),
                      line_start=_lines_at(text_lf, idx),
                      line_end=_lines_at(text_lf, idx + len(old_lf)),
                      suggested_old_string=_ondisk_slice(text, idx, len(old_lf)))
        _emit(result, a, ok=(n == 1))
        return 0 if n == 1 else 1

    # 2) normalizado (comillas/guiones/nbsp/CRLF) -> recuperar bytes exactos
    tn = text_lf.translate(NORM)
    on = old_lf.translate(NORM)
    idx = tn.find(on)
    if idx >= 0:
        exact = _ondisk_slice(text, idx, len(on))   # bytes REALES on-disk (CRLF/LF mixtos incl.)
        amb = tn.count(on) > 1
        result.update(occurrences=tn.count(on), ambiguous=amb,
                      exact_match=False,
                      reason="difiere solo en comillas/guiones/espacios/CRLF",
                      line_start=_lines_at(text_lf, idx),
                      line_end=_lines_at(text_lf, idx + len(on)),
                      suggested_old_string=exact,
                      context=text_lf[max(0, idx - 40): idx + len(on) + 40])
        _emit(result, a, ok=False)
        return 1

    # 3) no encontrado
    result.update(reason="no encontrado ni tras normalizar; el contenido pudo cambiar")
    _emit(result, a, ok=False)
    return 1


def _emit(result, a, ok):
    if a.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    if result.get("exact_match") and ok:
        print(f"OK: match unico en lineas {result['line_start']}-{result['line_end']}. El Edit aplicara limpio.")
    elif result.get("exact_match") and result.get("ambiguous"):
        print(f"AMBIGUO: {result['occurrences']} coincidencias exactas. Usa replace_all o amplia el old_string.")
    elif result.get("suggested_old_string") and not result.get("exact_match"):
        print(f"CASI: {result.get('reason','')}. Usa ESTE old_string exacto (lineas {result['line_start']}-{result['line_end']}):")
        print("-----8<-----")
        print(result["suggested_old_string"])
        print("----->8-----")
        if result.get("ambiguous"):
            print("(ojo: aparece mas de una vez)")
    else:
        print(f"NO ENCONTRADO: {result.get('reason','')}. Relee el rango exacto antes de editar.")


if __name__ == "__main__":
    sys.exit(main())

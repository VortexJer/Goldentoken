#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bigread-guard (PreToolUse sobre Read) - evita la lectura catastrofica de un
archivo ENORME o generado de golpe (lockfiles, minificados, source-maps, dist/,
archivos con base64 incrustado, o cualquier fichero por encima del umbral).

En vez de volcar 30-100k tokens de un tiron, DENIEGA la lectura completa y sugiere
el camino barato: jsonq para JSON, img para imagenes, o peek / Read con offset+limit.

RIESGO (medium): podria bloquear una lectura completa legitima de un archivo grande.
Mitigacion: NO interfiere con lecturas por rango (offset/limit) -> si de verdad
necesitas el archivo entero, pidelo por trozos; y el umbral es configurable
(env GT_BIGREAD_BYTES, def 200000).

ECONOMIA (medida en el historial real, ver _netcost.py): bloquear cuesta un viaje entero
(~25-45k unidades), asi que SOLO se bloquea si lo evitado lo supera.
  - IMAGENES: nunca se bloquean por tamano. El arnes las reescala y una imagen cuesta
    <=1600 tokens aunque pese 3 MB; 39 de los 44 deniegos historicos eran imagenes y
    cada uno costaba mas de lo que "ahorraba". (R1/img_redirect sigue siendo la via
    para reducir resolucion, y es opt-in.)
  - TEXTO: lo evitado se acota por lo que Read ya recorta solo (~28k tokens) y se le
    resta lo que costara la alternativa (peek/rango, ~3k).
  - Ficheros generados pequenos (un lockfile de 2 KB) ya no se bloquean.

Contrato: lee JSON del hook por stdin {tool_name, tool_input:{file_path,offset?,limit?}}.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _netcost  # noqa: E402

SIZE_DENY = int(os.environ.get("GT_BIGREAD_BYTES", "200000"))  # ~50k tokens

# archivos generados / no aptos para leer enteros (por nombre exacto o patron)
GENERATED_NAMES = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "npm-shrinkwrap.json",
    "poetry.lock", "cargo.lock", "composer.lock", "gemfile.lock", "pdm.lock",
    "flake.lock", "packages.lock.json", "go.sum",
}
GENERATED_RE = re.compile(
    r"\.min\.(?:js|css|mjs)$|\.map$|\.bundle\.js$|-lock\.json$|\.min\.map$",
    re.IGNORECASE,
)
# carpetas que casi nunca quieres leer enteras
GEN_DIR_RE = re.compile(r"(?:^|[\\/])(?:node_modules|dist|build|out|vendor|target|"
                        r"\.next|coverage|__pycache__)[\\/]", re.IGNORECASE)


def _looks_base64(fp, size):
    """Muestrea el inicio: si hay lineas larguisimas casi puro base64, es un blob."""
    if size < 20000:
        return False
    try:
        with open(fp, "rb") as f:
            chunk = f.read(65536)
    except Exception:
        return False
    try:
        text = chunk.decode("utf-8", "replace")
    except Exception:
        return False
    for ln in text.splitlines():
        if len(ln) > 3000:
            b64 = sum(c.isalnum() or c in "+/=" for c in ln)
            if b64 / len(ln) > 0.95:
                return True
    return False


def _suggest(fp):
    ext = os.path.splitext(fp)[1].lower()
    if ext == ".json":
        return "usa `jsonq <archivo> <ruta>` para sacar solo el campo que necesitas"
    if ext in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".pdf"):
        return "usa `img view <archivo>` (o `pdftext` para PDF) en vez de leerlo crudo"
    if ext in (".csv", ".tsv", ".log", ".txt"):
        return "usa `peek <archivo> --grep ...` o Read con offset+limit sobre la parte util"
    return "usa `peek <archivo>` o Read con offset+limit sobre la parte util"


IMG_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
REPLACEMENT_TOKENS = 3000   # coste tipico de peek / Read por rango tras el deny


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    if not isinstance(data, dict) or data.get("tool_name") != "Read":
        return 0
    ti = data.get("tool_input")
    if not isinstance(ti, dict):
        return 0
    fp = ti.get("file_path")
    if not isinstance(fp, str) or not fp or not os.path.isfile(fp):
        return 0
    # lecturas por rango = intencionadas: nunca interferir (es justo lo que sugerimos)
    if ti.get("offset") or ti.get("limit"):
        return 0

    name = os.path.basename(fp).lower()
    try:
        size = os.path.getsize(fp)
    except OSError:
        return 0
    # las imagenes cuestan <=1600 tokens (el arnes las reescala): bloquear no compensa nunca
    if os.path.splitext(name)[1] in IMG_EXT and not _netcost.disabled():
        return 0

    reason = None
    if name in GENERATED_NAMES or GENERATED_RE.search(name):
        reason = "es un archivo generado (lockfile/minificado/source-map)"
    elif GEN_DIR_RE.search(fp):
        reason = "esta en una carpeta generada (node_modules/dist/build/...)"
    elif size > SIZE_DENY:
        reason = f"pesa {size:,} bytes (~{size // 4:,} tokens de un tiron)"
    elif _looks_base64(fp, size):
        reason = "contiene datos base64 incrustados (blob binario en texto)"

    if not reason:
        return 0

    # economia: lo evitado es lo que Read devolveria (acotado por su propio recorte)
    avoided = min(size / 4.0, _netcost.HARNESS_READ_CAP)
    ctx = _netcost.context_tokens(data) or _netcost.DEFAULT_CTX
    if not _netcost.worth(avoided, ctx, REPLACEMENT_TOKENS):
        return 0
    try:
        import _savings
        _savings.log("bigread-guard", round(avoided - REPLACEMENT_TOKENS), reason,
                     net_units=_netcost.net_units(avoided, ctx, REPLACEMENT_TOKENS))
    except Exception:
        pass

    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": (
            f"[bigread-guard] Leer '{os.path.basename(fp)}' entero desperdicia tokens: {reason}. "
            f"En su lugar: {_suggest(fp)}. "
            f"Si de verdad necesitas el archivo completo, pidelo con Read offset+limit por trozos "
            f"(o sube GT_BIGREAD_BYTES).")
    }}))
    return 0


if __name__ == "__main__":
    sys.exit(main())

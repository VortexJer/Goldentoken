#!/usr/bin/env python3
"""img-redirect (PreToolUse sobre Read) - auto-downscale de imagenes grandes.

Antes de que leas una imagen grande a resolucion completa (~1080 tok a 900px),
genera una version reducida con img y te redirige a ella (~350 tok a 512px).
Convierte el ahorro de `img` en AUTOMATICO: no hay que acordarse de llamarlo.

PreToolUse no puede reescribir el input, asi que: genera el derivado y DENIEGA la
lectura original indicando la ruta reducida a leer.

RIESGO (R1, ALTO, ver RISK-TRACKING.md): perder detalle visual fino. Mitigaciones:
- solo actua por encima de un umbral de pixeles (imagenes pequenas pasan sin tocar).
- el mensaje SIEMPRE ofrece leer el original si hace falta el detalle completo.
- usa 768px (no 512) por defecto para conservar texto/features finos.

Contrato: JSON del hook por stdin {tool_name, tool_input:{file_path}}.
"""
import json
import os
import re
import subprocess
import sys

IMG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "img.py")
EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
THRESHOLD_PX = 640          # por debajo de esto, no merece la pena
DEFAULT_MAX = 768           # conserva texto/feature fino


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    if not isinstance(data, dict) or data.get("tool_name") != "Read":
        return 0
    ti = data.get("tool_input")
    fp = ti.get("file_path") if isinstance(ti, dict) else None
    if not isinstance(fp, str) or os.path.splitext(fp)[1].lower() not in EXT or not os.path.isfile(fp):
        return 0

    try:
        from PIL import Image
        with Image.open(fp) as im:
            w, h = im.size
    except Exception:
        return 0
    if max(w, h) <= THRESHOLD_PX:
        return 0  # ya es pequena

    # generar derivado
    try:
        r = subprocess.run([sys.executable, IMG, "view", fp, "--max", str(DEFAULT_MAX)],
                           capture_output=True, text=True, timeout=20)
        first = r.stdout.strip().splitlines()[0] if r.stdout.strip() else ""
        # formato: "wrote <ruta con posibles espacios> WxH (from ...)"
        m = re.match(r"wrote (.+) \d+x\d+ \(from", first)
        deriv = m.group(1) if m else None
    except Exception:
        return 0
    if not deriv or not os.path.isfile(deriv):
        return 0

    est_full = round(w * h / 750)
    try:
        with Image.open(deriv) as _d:
            _dw, _dh = _d.size
        import _savings
        _savings.log("img-redirect", est_full - round(_dw * _dh / 750), f"{w}x{h}->{_dw}x{_dh}")
    except Exception:
        pass
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": (
            f"[img-redirect] Imagen {w}x{h} (~{est_full} tok a resolucion completa). "
            f"He generado una version reducida a {DEFAULT_MAX}px mucho mas barata: LEE ESTA -> {deriv}. "
            f"Si de verdad necesitas el detalle a resolucion completa, vuelve a leer el original {fp}. "
            f"AVISO (piso R1): para CONTAR o MEDIR features finos/densos (filas de taladros, "
            f"cotas pequenas, aristas de <1% del lado) incluso {DEFAULT_MAX}px puede ir justo y "
            f"perder/duplicar alguno -> en ese caso NO te fies del reducido: usa `img crop` de la "
            f"zona a resolucion completa y cuenta/mide ahi. Nunca bajes de {DEFAULT_MAX}px para "
            f"detalle fino (a 512px el conteo de features densos es inestable en ambos sentidos).")
    }}))
    return 0


if __name__ == "__main__":
    sys.exit(main())

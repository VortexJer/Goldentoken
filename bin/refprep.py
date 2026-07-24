#!/usr/bin/env python3
"""refprep - prepara una foto de referencia para modelado (silueta/mascara/medida).

Cada comision solidsight/curveform empieza binarizando la foto de estudio en
silueta negro-sobre-blanco, sacando mascaras de rasgos, o midiendo envolventes.
refprep encapsula ese algoritmo (mismo motor, distinto umbral).

Uso:
  refprep silhouette foto.jpg [--bg auto|green|white|gray|dark] [-o sil.png]
  refprep mask foto.jpg --channel r-b [--thresh 40] [-o mask.png]
  refprep measure foto.jpg --scale-mm-px 3.25 [--axis x|y]
  refprep crop foto.jpg --to nose|tail|belt|left|right|top|bottom [-o c.png]
"""
import argparse
import os
import sys

import numpy as np
from PIL import Image

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def _warn_if_bad(bb, size):
    """Avisa si el bbox toca los 4 bordes: sintoma de segmentacion fallida."""
    if not bb:
        return
    x0, y0, x1, y1 = bb
    w, h = size
    if x0 <= 1 and y0 <= 1 and x1 >= w - 2 and y1 >= h - 2:
        print("  AVISO: el sujeto detectado ocupa TODO el frame -> la segmentacion "
              "probablemente fallo (fondo no separado). Prueba otro --bg o recorta antes.",
              file=sys.stderr)


def _winpath(p):
    if os.name == "nt" and len(p) > 2 and p[0] == "/" and p[2] == "/" and p[1].isalpha():
        return p[1].upper() + ":/" + p[3:]
    return p


def _load(path):
    wp = _winpath(path)
    if not os.path.exists(wp):
        print(f"refprep: no existe {path}", file=sys.stderr)
        sys.exit(2)
    if os.path.isdir(wp):
        print(f"refprep: {path} es un directorio, no una imagen", file=sys.stderr)
        sys.exit(2)
    try:
        return Image.open(wp).convert("RGB")
    except Exception as ex:
        print(f"refprep: no puedo abrir '{path}' como imagen: {ex}", file=sys.stderr)
        sys.exit(2)


def _arr(path):
    return np.asarray(_load(path)).astype(np.int16)


def _out(inp, op, override):
    if override:
        return _winpath(override)
    d = os.path.dirname(os.path.abspath(_winpath(inp))) or "."
    stem = os.path.splitext(os.path.basename(inp))[0]
    od = os.path.join(d, ".refprep")
    os.makedirs(od, exist_ok=True)
    return os.path.join(od, f"{stem}.{op}.png")


def _bg_mask(a, bg):
    """Devuelve mascara booleana del SUJETO (True = sujeto, False = fondo)."""
    R, G, B = a[..., 0], a[..., 1], a[..., 2]
    if bg == "green":
        fondo = (G > R + 15) & (G > B + 15)
    elif bg == "white":
        fondo = (R > 200) & (G > 200) & (B > 200)
    elif bg == "gray":
        mx, mn = a.max(2), a.min(2)
        fondo = (mx - mn < 20) & (mn > 90) & (mn < 200)
    elif bg == "dark":
        fondo = a.max(2) < 60
    else:  # auto: fondo = color dominante de las 4 esquinas
        h, w = a.shape[:2]
        corners = np.stack([a[0, 0], a[0, w - 1], a[h - 1, 0], a[h - 1, w - 1]])
        ref = np.median(corners, axis=0)
        dist = np.abs(a - ref).sum(2)
        fondo = dist < 45
    return ~fondo


def _bbox(mask):
    ys, xs = np.where(mask)
    if len(xs) == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


def cmd_silhouette(a):
    arr = _arr(a.input)
    subj = _bg_mask(arr, a.bg)
    bb = _bbox(subj)
    img = np.where(subj, 0, 255).astype(np.uint8)  # sujeto negro, fondo blanco
    im = Image.fromarray(img, "L")
    if bb:
        im = im.crop((bb[0], bb[1], bb[2] + 1, bb[3] + 1))
    outp = _out(a.input, "sil", a.out)
    im.save(outp)
    frac = subj.mean() * 100
    print(f"wrote {outp} {im.size[0]}x{im.size[1]} (sujeto={frac:.1f}% del frame, bg={a.bg})")
    _warn_if_bad(bb, (arr.shape[1], arr.shape[0]))
    return 0


def cmd_mask(a):
    arr = _arr(a.input)
    ch = {"r": 0, "g": 1, "b": 2}
    expr = a.channel.lower().strip()
    parts = expr.split("-") if "-" in expr else [expr]
    if not all(p in ch for p in parts) or len(parts) > 2:
        print(f"refprep: --channel invalido '{a.channel}' (usa r|g|b o forma 'r-b')", file=sys.stderr)
        return 2
    if len(parts) == 2:
        val = arr[..., ch[parts[0]]] - arr[..., ch[parts[1]]]
    else:
        val = arr[..., ch[parts[0]]]
    m = val > a.thresh
    bb = _bbox(m)
    im = Image.fromarray(np.where(m, 255, 0).astype(np.uint8), "L")
    outp = _out(a.input, "mask", a.out)
    im.save(outp)
    print(f"wrote {outp} {im.size[0]}x{im.size[1]} (canal={a.channel} thresh={a.thresh}, "
          f"{m.mean()*100:.1f}% activo, bbox={bb})")
    return 0


def cmd_measure(a):
    arr = _arr(a.input)
    subj = _bg_mask(arr, a.bg)
    bb = _bbox(subj)
    if not bb:
        print("measure: no detecto sujeto", file=sys.stderr)
        return 2
    x0, y0, x1, y1 = bb
    w_px, h_px = x1 - x0 + 1, y1 - y0 + 1
    s = a.scale_mm_px
    print(f"# envolvente del sujeto (bg={a.bg}, escala={s} mm/px)")
    print(f"  ancho  = {w_px} px = {w_px*s:.1f} mm")
    print(f"  alto   = {h_px} px = {h_px*s:.1f} mm")
    print(f"  bbox px = {bb}")
    _warn_if_bad(bb, (arr.shape[1], arr.shape[0]))
    # perfil por columnas (x) o filas (y)
    sub = subj[y0:y1 + 1, x0:x1 + 1]
    if a.axis == "x":
        prof = sub.sum(0) * s
        print("  perfil-x (altura en mm por columna, cada 10%):")
    else:  # y
        prof = sub.sum(1) * s
        print("  perfil-y (anchura en mm por fila, cada 10%):")
    idx = np.linspace(0, len(prof) - 1, 11).astype(int)
    print("   " + " ".join(f"{prof[i]:.0f}" for i in idx))
    return 0


def cmd_crop(a):
    im = _load(a.input)
    w, h = im.size
    regions = {
        "left": (0, 0, w // 2, h), "right": (w // 2, 0, w, h),
        "top": (0, 0, w, h // 2), "bottom": (0, h // 2, w, h),
        "nose": (0, 0, w // 3, h), "tail": (2 * w // 3, 0, w, h),
        "belt": (0, h // 3, w, 2 * h // 3),
    }
    box = regions.get(a.to)
    if not box:
        print(f"crop: --to desconocido: {a.to}", file=sys.stderr)
        return 2
    im = im.crop(box)
    outp = _out(a.input, f"crop-{a.to}", a.out)
    im.save(outp)
    print(f"wrote {outp} {im.size[0]}x{im.size[1]} ({a.to})")
    return 0


def main():
    p = argparse.ArgumentParser(prog="refprep")
    sub = p.add_subparsers(dest="cmd", required=True)

    BG = ["auto", "green", "white", "gray", "dark"]
    s = sub.add_parser("silhouette")
    s.add_argument("input"); s.add_argument("--bg", default="auto", choices=BG); s.add_argument("-o", dest="out")
    s.set_defaults(fn=cmd_silhouette)

    m = sub.add_parser("mask")
    m.add_argument("input"); m.add_argument("--channel", required=True)
    m.add_argument("--thresh", type=int, default=40); m.add_argument("-o", dest="out")
    m.set_defaults(fn=cmd_mask)

    me = sub.add_parser("measure")
    me.add_argument("input"); me.add_argument("--scale-mm-px", dest="scale_mm_px", type=float, required=True)
    me.add_argument("--axis", choices=["x", "y"], default="x"); me.add_argument("--bg", default="auto", choices=BG)
    me.set_defaults(fn=cmd_measure)

    c = sub.add_parser("crop")
    c.add_argument("input"); c.add_argument("--to", required=True); c.add_argument("-o", dest="out")
    c.set_defaults(fn=cmd_crop)

    a = p.parse_args()
    sys.exit(a.fn(a))


if __name__ == "__main__":
    main()

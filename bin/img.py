#!/usr/bin/env python3
"""img - motor generico de inspeccion de imagenes para agentes de IA.

El coste de vision depende del modelo y del transporte; no se infiere de pixeles.
img devuelve derivados <=--max px para leer, y deduplica por HASH
DE PIXELES (no por nombre: un render re-generado con el mismo nombre NO es duplicado).

Subcomandos: view crop grid montage sheet diff convert.
Todo escribe un PNG e imprime: wrote <ruta> WxH (from WxH) sha=....
"""
import argparse
import glob as globmod
import hashlib
import json
import math
import os
import sys
from _gtpaths import state_path

from PIL import Image, ImageDraw, ImageFont
import numpy as np

# Windows: consola cp1252 revienta con acentos/emoji -> forzar UTF-8
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
# el proposito de img es tragarse renders grandes: subir el limite anti-bomba de PIL
Image.MAX_IMAGE_PIXELS = None

CACHE = state_path("img-cache.json")


def _winpath(p):
    if os.name == "nt" and len(p) > 2 and p[0] == "/" and p[2] == "/" and p[1].isalpha():
        return p[1].upper() + ":/" + p[3:]
    return p


def _load_cache():
    try:
        with open(CACHE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_cache(c):
    try:
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        with open(CACHE, "w", encoding="utf-8") as f:
            json.dump(c, f)
    except Exception:
        pass


def _open(path):
    im = Image.open(_winpath(path))
    if im.mode not in ("RGB", "RGBA", "L"):
        im = im.convert("RGB")
    return im


def _pixhash(im):
    # hash de PIXELES decodificados: inmune a metadata/timestamp/encoder del PNG
    return hashlib.sha1(im.convert("RGBA").tobytes()).hexdigest()


def _flatten(im, bg=(0, 0, 0)):
    """Compone RGBA sobre un fondo explicito (negro por defecto), sin asumir blanco."""
    if im.mode == "RGBA":
        canvas = Image.new("RGB", im.size, bg)
        canvas.paste(im, mask=im.split()[3])
        return canvas
    return im.convert("RGB")


def _thumb(im, maxdim):
    w, h = im.size
    if maxdim and max(w, h) > maxdim:
        s = maxdim / max(w, h)
        im = im.resize((max(1, int(w * s)), max(1, int(h * s))), Image.LANCZOS)
    return im


def _out_path(inp, op, override, ext="png"):
    if override:
        return _winpath(override)
    d = os.path.dirname(os.path.abspath(_winpath(inp))) or "."
    stem = os.path.splitext(os.path.basename(inp))[0]
    od = os.path.join(d, ".imgout")
    os.makedirs(od, exist_ok=True)
    return os.path.join(od, f"{stem}.{op}.{ext.lstrip('.').lower()}")


def _font(size=14):
    for name in ("consola.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _report(outp, out_im, src_size, sha=None):
    ow, oh = out_im.size
    sw, sh = src_size
    tag = f" sha={sha[:8]}" if sha else ""
    print(f"wrote {outp} {ow}x{oh} (from {sw}x{sh}){tag}")


def cmd_view(a):
    a.input = _winpath(a.input)
    im = _open(a.input)
    src = im.size
    ph = _pixhash(im)
    if a.hash:
        cache = _load_cache()
        key = os.path.abspath(a.input)
        if cache.get(key) == ph:
            print(f"UNCHANGED {a.input} sha={ph[:8]} (pixeles identicos a la vista previa; NO re-leer)")
            return 0
        cache[key] = ph
        _save_cache(cache)
    im = _thumb(im, a.max)
    outp = _out_path(a.input, "view", a.out)
    _flatten(im).save(outp)
    _report(outp, im, src, ph)
    return 0


def _parse_box(box, box_frac, size):
    w, h = size
    if box_frac:
        x, y, bw, bh = (float(v) for v in box_frac.split(","))
        return int(x * w), int(y * h), int(bw * w), int(bh * h)
    x, y, bw, bh = (int(v) for v in box.split(","))
    return x, y, bw, bh


def _clamp_box(x, y, bw, bh, size):
    """Devuelve (x1,y1,x2,y2) recortados a la imagen, o None si no hay interseccion."""
    w, h = size
    x1, y1 = max(0, x), max(0, y)
    x2, y2 = min(x + bw, w), min(y + bh, h)
    if x2 <= x1 or y2 <= y1:
        return None
    return x1, y1, x2, y2


def cmd_crop(a):
    a.input = _winpath(a.input)
    im = _open(a.input)
    src = im.size
    x, y, bw, bh = _parse_box(a.box, a.box_frac, im.size)
    if bw <= 0 or bh <= 0:
        print(f"crop: box con ancho/alto no positivo ({bw}x{bh})", file=sys.stderr)
        return 2
    cl = _clamp_box(x, y, bw, bh, src)
    if cl is None:
        print(f"crop: box ({x},{y},{bw},{bh}) fuera de la imagen {src[0]}x{src[1]}", file=sys.stderr)
        return 2
    x1, y1, x2, y2 = cl
    im = im.crop((x1, y1, x2, y2))
    if a.zoom and a.zoom != 1:
        im = im.resize((int(im.width * a.zoom), int(im.height * a.zoom)), Image.LANCZOS)
    im = _thumb(im, a.max)
    outp = _out_path(a.input, "crop", a.out)
    _flatten(im).save(outp)
    _report(outp, im, src)
    print(f"  box solicitado: {x},{y},{bw},{bh} | efectivo (tras clamp): {x1},{y1},{x2-x1},{y2-y1} (coords del original {src[0]}x{src[1]})")
    return 0


def cmd_grid(a):
    if a.step <= 0:
        print(f"grid: --step debe ser > 0 (recibido {a.step})", file=sys.stderr)
        return 2
    if a.major <= 0:
        print(f"grid: --major debe ser > 0 (recibido {a.major})", file=sys.stderr)
        return 2
    a.input = _winpath(a.input)
    im = _open(a.input).convert("RGB")
    src = im.size
    ox = oy = 0
    if a.box or a.box_frac:
        x, y, bw, bh = _parse_box(a.box, a.box_frac, im.size)
        cl = _clamp_box(x, y, bw, bh, src)
        if cl is None:
            print(f"grid: box fuera de la imagen {src[0]}x{src[1]}", file=sys.stderr)
            return 2
        x1, y1, x2, y2 = cl
        im = im.crop((x1, y1, x2, y2))
        ox, oy = x1, y1
    if a.max and max(im.size) > a.max:
        s = a.max / max(im.size)
        im = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
    else:
        s = 1.0
    d = ImageDraw.Draw(im)
    fnt = _font(13)
    step = a.step
    ix = ox - (ox % step) + (step if ox % step else 0)
    while ix <= ox + (im.width / s):
        px = int((ix - ox) * s)
        major = (ix % a.major == 0)
        d.line([(px, 0), (px, im.height)], fill=(255, 60, 60) if major else (255, 180, 180), width=1)
        if a.label and major:
            d.text((px + 2, 2), str(ix), fill=(200, 0, 0), font=fnt)
        ix += step
    iy = oy - (oy % step) + (step if oy % step else 0)
    while iy <= oy + (im.height / s):
        py = int((iy - oy) * s)
        major = (iy % a.major == 0)
        d.line([(0, py), (im.width, py)], fill=(60, 60, 255) if major else (180, 180, 255), width=1)
        if a.label and major:
            d.text((2, py + 2), str(iy), fill=(0, 0, 200), font=fnt)
        iy += step
    outp = _out_path(a.input, "grid", a.out)
    im.save(outp)
    _report(outp, im, src)
    print(f"  rejilla cada {step}px, mayor cada {a.major}px, etiquetas en coords del original")
    return 0


def _label_bar(im, text, h=22):
    bar = Image.new("RGB", (im.width, h), (24, 24, 28))
    d = ImageDraw.Draw(bar)
    d.text((4, 3), text, fill=(230, 230, 230), font=_font(14))
    out = Image.new("RGB", (im.width, im.height + h), (24, 24, 28))
    out.paste(bar, (0, 0))
    out.paste(_flatten(im), (0, h))
    return out


def cmd_montage(a):
    paths = [_winpath(a.ref)] + [_winpath(p) for p in a.others]
    labels = a.labels.split(",") if a.labels else [os.path.basename(p) for p in paths]
    tiles = []
    for i, p in enumerate(paths):
        im = _thumb(_open(p), a.max)
        lab = labels[i] if i < len(labels) else os.path.basename(p)
        tiles.append(_label_bar(im, lab))
    n = len(tiles)
    cols = a.cols if a.cols else (math.ceil(math.sqrt(n)) if n > 4 else n)
    rows = (n + cols - 1) // cols
    cw = max(t.width for t in tiles)
    ch = max(t.height for t in tiles)
    canvas = Image.new("RGB", (cw * cols, ch * rows), (12, 12, 14))
    for i, t in enumerate(tiles):
        r, c = divmod(i, cols)
        canvas.paste(t, (c * cw, r * ch))
    # no dejar que el canvas supere el limite de reescalado de Anthropic (1568px)
    canvas = _thumb(canvas, max(1568, a.max))
    outp = _out_path(a.ref, "montage", a.out)
    canvas.save(outp)
    _report(outp, canvas, canvas.size)
    print(f"  {n} imagenes en rejilla {cols}x{rows}")
    return 0


def cmd_sheet(a):
    src = _winpath(a.pattern)
    if os.path.isdir(src):
        src = os.path.join(src, "*.[pjPJ][npNP][gG]*")
    frames = []
    if src.lower().endswith(".gif"):
        gif = Image.open(src)
        nf = getattr(gif, "n_frames", 1)
        idxs = np.linspace(0, nf - 1, min(a.frames, nf)).astype(int)
        for i in idxs:
            gif.seek(int(i))
            frames.append(gif.convert("RGB").copy())
        base = src
    else:
        files = sorted(globmod.glob(src))
        files = [f for f in files if os.path.splitext(f)[1].lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp")]
        for p in files:
            frames.append(_flatten(_open(p)))
        base = files[0] if files else src
    if not frames:
        print("sheet: sin imagenes que coincidan", file=sys.stderr)
        return 2
    tiles = [_thumb(f, a.tile) for f in frames]
    cols = a.cols
    rows = (len(tiles) + cols - 1) // cols
    cw = max(t.width for t in tiles)
    ch = max(t.height for t in tiles)
    canvas = Image.new("RGB", (cw * cols, ch * rows), (12, 12, 14))
    for i, t in enumerate(tiles):
        r, c = divmod(i, cols)
        canvas.paste(t, (c * cw, r * ch))
    canvas = _thumb(canvas, 1568)
    outp = _out_path(base, "sheet", a.out)
    canvas.save(outp)
    _report(outp, canvas, canvas.size)
    print(f"  {len(tiles)} imagenes en rejilla {cols}x{rows}")
    return 0


def _silhouette_mask(im):
    arr = np.asarray(im.convert("RGB")).astype(np.int16)
    bg = arr[0, 0]
    return np.abs(arr - bg).sum(axis=2) > 40


def cmd_diff(a):
    A = _flatten(_open(_winpath(a.a)))
    B = _flatten(_open(_winpath(a.b)))
    aspect_warn = abs(A.width / A.height - B.width / B.height) > 0.02

    # --- METRICAS a resolucion ALTA (capada a 1600) para NO perder una "aguja":
    # un cambio pequeno (taladro movido, costilla fina) se borra si medimos a 400.
    MA = _thumb(A, 1600)
    MB = _thumb(B, 1600)
    if MA.size != MB.size:
        MB = MB.resize(MA.size, Image.LANCZOS)
    ma_arr = np.asarray(MA).astype(np.int16)
    mb_arr = np.asarray(MB).astype(np.int16)
    mdelta = np.abs(ma_arr - mb_arr).sum(axis=2)
    div_mask = mdelta > 30
    n_div = int(div_mask.sum())
    divergent = float(div_mask.mean() * 100)
    dmax = int(mdelta.max())
    # umbral SUTIL: cambios de sombra/tono que no cruzan 30 pero no son ruido
    n_subtle = int((mdelta > 12).sum())
    metrics = {"px_divergentes_%": round(divergent, 3), "px_divergentes_n": n_div,
               "delta_max": dmax, "px_sutiles_n(>12)": n_subtle,
               "res_medida": f"{MA.size[0]}x{MA.size[1]}"}
    # detector de AGUJA: si hay cambio, localizarlo por bbox; un bbox pequeno con
    # pocos px = cambio localizado real (no ruido global disperso).
    needle = None
    if n_div:
        ys, xs = np.where(div_mask)
        bx0, by0, bx1, by1 = int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())
        bw, bh = bx1 - bx0 + 1, by1 - by0 + 1
        frac_area = (bw * bh) / div_mask.size * 100
        metrics["cambio_bbox"] = [bx0, by0, bx1, by1]
        metrics["cambio_bbox_area_%"] = round(frac_area, 2)
        if divergent < 0.5 and frac_area < 5:
            needle = (bx0, by0, bx1, by1)

    # visual a resolucion barata (display); las metricas de arriba son las que mandan
    A = _thumb(A, a.max)
    B = _thumb(B, a.max)
    if A.size != B.size:
        B = B.resize(A.size, Image.LANCZOS)
    na = np.asarray(A).astype(np.int16)
    nb = np.asarray(B).astype(np.int16)
    delta = np.abs(na - nb).sum(axis=2)
    if a.align == "silhouette":
        ma, mb = _silhouette_mask(A), _silhouette_mask(B)
        inter = int(np.logical_and(ma, mb).sum())
        union = int(np.logical_or(ma, mb).sum())
        metrics["IoU_silueta"] = round(inter / union, 3) if union else 0.0
    # heatmap con escala ABSOLUTA (no relativa al max de esta imagen)
    heat = np.zeros((*delta.shape, 3), dtype=np.uint8)
    heat[..., 0] = np.clip(delta * 4, 0, 255).astype(np.uint8)
    over = Image.fromarray(heat)
    tiles = [_label_bar(A, "A: " + os.path.basename(a.a)),
             _label_bar(B, "B: " + os.path.basename(a.b)),
             _label_bar(over, "diff (rojo=divergente)")]
    cw = max(t.width for t in tiles)
    ch = max(t.height for t in tiles)
    canvas = Image.new("RGB", (cw * 3, ch), (12, 12, 14))
    for i, t in enumerate(tiles):
        canvas.paste(t, (i * cw, 0))
    outp = _out_path(a.a, "diff", a.out)
    canvas.save(outp)
    _report(outp, canvas, canvas.size)
    if aspect_warn:
        print("  AVISO: A y B tienen aspect ratio distinto; la comparacion fuerza distorsion.")
    if needle:
        print(f"  AVISO: cambio LOCALIZADO pequeno detectado en bbox {list(needle)} "
              f"(pocos px pero agrupados) -> NO es 'identico'; usa "
              f"'img crop {os.path.basename(a.a)} --box {needle[0]},{needle[1]},"
              f"{needle[2]-needle[0]},{needle[3]-needle[1]}' para verlo a resolucion.")
    elif n_div == 0 and n_subtle > 0:
        print(f"  AVISO: 0 px cruzan el umbral fuerte pero {n_subtle} px tienen cambio "
              f"sutil (>12) -> hay una diferencia leve de tono/sombra, no es identico.")
    print("  metricas: " + json.dumps(metrics, ensure_ascii=False))
    return 0


def cmd_convert(a):
    a.input = _winpath(a.input)
    im = _open(a.input)
    src = im.size
    ext = (a.to or "png").lstrip(".").lower()
    if ext in ("jpg", "jpeg") and (a.rgb or im.mode in ("RGBA", "P", "LA")):
        im = _flatten(im)   # JPEG no admite alpha
    elif a.rgb:
        im = _flatten(im)
    im = _thumb(im, a.max) if a.max else im
    outp = _out_path(a.input, "conv", a.out, ext=ext)
    try:
        im.save(outp)
    except (KeyError, OSError, ValueError) as ex:
        print(f"img convert: formato '--to {a.to}' no soportado o invalido: {ex}", file=sys.stderr)
        return 2
    _report(outp, im, src)
    return 0


def main():
    p = argparse.ArgumentParser(prog="img", description="Inspeccion barata de imagenes para agentes")
    sub = p.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("view"); v.add_argument("input"); v.add_argument("--max", type=int, default=768)
    v.add_argument("--hash", action="store_true"); v.add_argument("--out"); v.set_defaults(fn=cmd_view)

    c = sub.add_parser("crop"); c.add_argument("input"); c.add_argument("--box", default="0,0,100,100", help="x,y,width,height en píxeles de la imagen original")
    c.add_argument("--box-frac", dest="box_frac"); c.add_argument("--zoom", type=float, default=1.0)
    c.add_argument("--max", type=int, default=800); c.add_argument("--out"); c.set_defaults(fn=cmd_crop)

    g = sub.add_parser("grid"); g.add_argument("input"); g.add_argument("--box"); g.add_argument("--box-frac", dest="box_frac")
    g.add_argument("--step", type=int, default=100); g.add_argument("--major", type=int, default=500)
    g.add_argument("--label", action="store_true"); g.add_argument("--max", type=int, default=900)
    g.add_argument("--out"); g.set_defaults(fn=cmd_grid)

    m = sub.add_parser("montage"); m.add_argument("ref"); m.add_argument("others", nargs="*")
    m.add_argument("--cols", type=int, default=0); m.add_argument("--labels")
    m.add_argument("--max", type=int, default=384); m.add_argument("--out"); m.set_defaults(fn=cmd_montage)

    s = sub.add_parser("sheet"); s.add_argument("pattern"); s.add_argument("--cols", type=int, default=3)
    s.add_argument("--tile", type=int, default=300); s.add_argument("--frames", type=int, default=8)
    s.add_argument("--out"); s.set_defaults(fn=cmd_sheet)

    d = sub.add_parser("diff"); d.add_argument("a"); d.add_argument("b")
    d.add_argument("--align", choices=["none", "silhouette"], default="none")
    d.add_argument("--max", type=int, default=400); d.add_argument("--out"); d.set_defaults(fn=cmd_diff)

    cv = sub.add_parser("convert"); cv.add_argument("input"); cv.add_argument("--to", default="png")
    cv.add_argument("--rgb", action="store_true"); cv.add_argument("--max", type=int, default=0)
    cv.add_argument("--out"); cv.set_defaults(fn=cmd_convert)

    a = p.parse_args()
    try:
        return a.fn(a)
    except FileNotFoundError as e:
        print(f"img: no existe el fichero: {e.filename or e}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"img: error: {type(e).__name__}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""img - motor generico de inspeccion de imagenes para agentes de IA.

El 88% de los tokens de una sesion de modelado se van en leer renders/fotos a
resolucion completa (~110k tok cada uno). img devuelve derivados <=768px
(~2-5k tok) para que el agente los lea baratos, y deduplica por HASH DE
CONTENIDO (no por nombre: un render re-generado con el mismo nombre NO es un
duplicado).

Subcomandos:
  view <in>      downscale + (opcional) dedup por hash de contenido
  crop <in>      recorte (px o fraccion) con zoom
  grid <in>      rejilla-regla con etiquetas en coords ORIGINALES
  montage a b... varias imagenes en una sola (una lectura en vez de N)
  sheet <glob>   hoja de contacto / muestreo de frames
  diff a b       panel a|b|overlay + metricas (%px divergentes, IoU silueta)
  convert <in>   normaliza a PNG RGB

Todo escribe un PNG <=--max px e imprime: wrote <ruta> WxH (from WxH) sha=....
El agente hace UN Read del derivado pequeno.
"""
import argparse
import glob as globmod
import hashlib
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont
import numpy as np

CACHE = os.path.join(os.path.expanduser("~"), ".img-cache.json")


def _winpath(p):
    """Normaliza rutas estilo MSYS/Git-Bash (/c/Users/...) a Windows (C:/Users/...).
    Windows Python no resuelve /c/... con glob; esto lo arregla."""
    if os.name == "nt" and len(p) > 2 and p[0] == "/" and p[2] == "/" and p[1].isalpha():
        p = p[1].upper() + ":/" + p[3:]
    return p


def _sha(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_cache():
    try:
        with open(CACHE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_cache(c):
    try:
        with open(CACHE, "w", encoding="utf-8") as f:
            json.dump(c, f)
    except Exception:
        pass


def _open(path):
    im = Image.open(_winpath(path))
    if im.mode not in ("RGB", "RGBA", "L"):
        im = im.convert("RGB")
    return im


def _thumb(im, maxdim):
    w, h = im.size
    if maxdim and max(w, h) > maxdim:
        s = maxdim / max(w, h)
        im = im.resize((max(1, int(w * s)), max(1, int(h * s))), Image.LANCZOS)
    return im


def _out_path(inp, op, override):
    if override:
        return override
    d = os.path.dirname(os.path.abspath(inp)) or "."
    stem = os.path.splitext(os.path.basename(inp))[0]
    od = os.path.join(d, ".imgout")
    os.makedirs(od, exist_ok=True)
    return os.path.join(od, f"{stem}.{op}.png")


def _font(size=14):
    try:
        return ImageFont.truetype("consola.ttf", size)
    except Exception:
        try:
            return ImageFont.truetype("arial.ttf", size)
        except Exception:
            return ImageFont.load_default()


def _report(outp, out_im, src_size, sha=None):
    ow, oh = out_im.size
    sw, sh = src_size
    tag = f" sha={sha[:8]}" if sha else ""
    print(f"wrote {outp} {ow}x{oh} (from {sw}x{sh}){tag}")


def cmd_view(a):
    src_sha = _sha(a.input)
    if a.hash:
        cache = _load_cache()
        key = os.path.abspath(a.input)
        if cache.get(key) == src_sha:
            print(f"UNCHANGED {a.input} sha={src_sha[:8]} (contenido identico a la vista previa; NO re-leer)")
            return 0
        cache[key] = src_sha
        _save_cache(cache)
    im = _open(a.input)
    src = im.size
    im = _thumb(im, a.max)
    outp = _out_path(a.input, "view", a.out)
    im.convert("RGB").save(outp)
    _report(outp, im, src, src_sha)
    return 0


def _parse_box(box, box_frac, size):
    w, h = size
    if box_frac:
        x, y, bw, bh = (float(v) for v in box_frac.split(","))
        return int(x * w), int(y * h), int(bw * w), int(bh * h)
    x, y, bw, bh = (int(v) for v in box.split(","))
    return x, y, bw, bh


def cmd_crop(a):
    im = _open(a.input)
    src = im.size
    x, y, bw, bh = _parse_box(a.box, a.box_frac, im.size)
    x2, y2 = min(x + bw, src[0]), min(y + bh, src[1])
    im = im.crop((max(0, x), max(0, y), x2, y2))
    if a.zoom and a.zoom != 1:
        im = im.resize((int(im.width * a.zoom), int(im.height * a.zoom)), Image.LANCZOS)
    im = _thumb(im, a.max)
    outp = _out_path(a.input, "crop", a.out)
    im.convert("RGB").save(outp)
    _report(outp, im, src)
    print(f"  box origen: x={x} y={y} w={bw} h={bh} (coords del original {src[0]}x{src[1]})")
    return 0


def cmd_grid(a):
    im = _open(a.input).convert("RGB")
    src = im.size
    ox = oy = 0
    if a.box or a.box_frac:
        x, y, bw, bh = _parse_box(a.box, a.box_frac, im.size)
        im = im.crop((x, y, x + bw, y + bh))
        ox, oy = x, y
    if a.max and max(im.size) > a.max:
        s = a.max / max(im.size)
        im = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
    else:
        s = 1.0
    d = ImageDraw.Draw(im)
    fnt = _font(13)
    step = a.step
    # lineas menores + mayores, etiquetadas en coords ORIGINALES
    x = 0
    orig_x = ox - (ox % step) + (step if ox % step else 0)
    ix = orig_x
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
    out.paste(im.convert("RGB"), (0, h))
    return out


def cmd_montage(a):
    paths = [a.ref] + a.others
    labels = a.labels.split(",") if a.labels else [os.path.basename(p) for p in paths]
    tiles = []
    th = a.max
    for i, p in enumerate(paths):
        im = _thumb(_open(p), th).convert("RGB")
        lab = labels[i] if i < len(labels) else os.path.basename(p)
        tiles.append(_label_bar(im, lab))
    cols = a.cols or len(tiles)
    rows = (len(tiles) + cols - 1) // cols
    cw = max(t.width for t in tiles)
    ch = max(t.height for t in tiles)
    canvas = Image.new("RGB", (cw * cols, ch * rows), (12, 12, 14))
    for i, t in enumerate(tiles):
        r, c = divmod(i, cols)
        canvas.paste(t, (c * cw, r * ch))
    canvas = _thumb(canvas, max(a.max * cols, a.max))
    outp = a.out or _out_path(a.ref, "montage", None)
    canvas.save(outp)
    _report(outp, canvas, canvas.size)
    return 0


def cmd_sheet(a):
    src = _winpath(a.pattern)
    # si es un directorio, glob de imagenes comunes dentro
    if os.path.isdir(src):
        src = os.path.join(src, "*.[pjPJ][npNP][gG]*")
    frames = []
    if src.lower().endswith(".gif"):
        gif = Image.open(src)
        n = getattr(gif, "n_frames", 1)
        idxs = np.linspace(0, n - 1, min(a.frames, n)).astype(int)
        for i in idxs:
            gif.seek(int(i))
            frames.append(gif.convert("RGB").copy())
        base = src
    else:
        files = sorted(globmod.glob(src))
        files = [f for f in files if os.path.splitext(f)[1].lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp")]
        for p in files:
            frames.append(_open(p).convert("RGB"))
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
    outp = a.out or _out_path(base, "sheet", None)
    canvas.save(outp)
    _report(outp, canvas, canvas.size)
    print(f"  {len(tiles)} imagenes en rejilla {cols}x{rows}")
    return 0


def _silhouette_mask(im):
    a = np.asarray(im.convert("RGB")).astype(np.int16)
    # heuristica: fondo = esquina superior izquierda
    bg = a[0, 0]
    dist = np.abs(a - bg).sum(axis=2)
    return dist > 40


def cmd_diff(a):
    A = _open(a.a).convert("RGB")
    B = _open(a.b).convert("RGB")
    if A.size != B.size:
        B = B.resize(A.size, Image.LANCZOS)
    na = np.asarray(A).astype(np.int16)
    nb = np.asarray(B).astype(np.int16)
    delta = np.abs(na - nb).sum(axis=2)
    divergent = float((delta > 30).mean() * 100)
    metrics = {"px_divergentes_%": round(divergent, 2)}
    if a.align == "silhouette":
        ma, mb = _silhouette_mask(A), _silhouette_mask(B)
        inter = np.logical_and(ma, mb).sum()
        union = np.logical_or(ma, mb).sum()
        metrics["IoU_silueta"] = round(float(inter / union) if union else 0.0, 3)
    # panel A | B | overlay(heat)
    heat = np.zeros((*delta.shape, 3), dtype=np.uint8)
    d = (255 * delta / max(delta.max(), 1)).astype(np.uint8)
    heat[..., 0] = d
    over = Image.fromarray(heat)
    tiles = [_label_bar(_thumb(A, a.max), "A: " + os.path.basename(a.a)),
             _label_bar(_thumb(B, a.max), "B: " + os.path.basename(a.b)),
             _label_bar(_thumb(over, a.max), "diff (rojo=divergente)")]
    cw = max(t.width for t in tiles)
    ch = max(t.height for t in tiles)
    canvas = Image.new("RGB", (cw * 3, ch), (12, 12, 14))
    for i, t in enumerate(tiles):
        canvas.paste(t, (i * cw, 0))
    outp = a.out or _out_path(a.a, "diff", None)
    canvas.save(outp)
    _report(outp, canvas, canvas.size)
    print("  metricas: " + json.dumps(metrics, ensure_ascii=False))
    return 0


def cmd_convert(a):
    im = _open(a.input)
    src = im.size
    if a.rgb:
        im = im.convert("RGB")
    im = _thumb(im, a.max) if a.max else im
    outp = _out_path(a.input, "conv", a.out)
    im.save(outp)
    _report(outp, im, src)
    return 0


def main():
    p = argparse.ArgumentParser(prog="img", description="Inspeccion barata de imagenes para agentes")
    sub = p.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("view", help="downscale + dedup por hash de contenido")
    v.add_argument("input")
    v.add_argument("--max", type=int, default=768)
    v.add_argument("--hash", action="store_true", help="si el contenido es identico a la vista previa, imprime UNCHANGED")
    v.add_argument("--out")
    v.set_defaults(fn=cmd_view)

    c = sub.add_parser("crop", help="recorte (px o fraccion) con zoom")
    c.add_argument("input")
    c.add_argument("--box", default="0,0,100,100", help="x,y,w,h en px")
    c.add_argument("--box-frac", dest="box_frac", help="x,y,w,h en fraccion 0..1")
    c.add_argument("--zoom", type=float, default=1.0)
    c.add_argument("--max", type=int, default=800)
    c.add_argument("--out")
    c.set_defaults(fn=cmd_crop)

    g = sub.add_parser("grid", help="rejilla-regla con etiquetas en coords originales")
    g.add_argument("input")
    g.add_argument("--box")
    g.add_argument("--box-frac", dest="box_frac")
    g.add_argument("--step", type=int, default=100)
    g.add_argument("--major", type=int, default=500)
    g.add_argument("--label", action="store_true")
    g.add_argument("--max", type=int, default=900)
    g.add_argument("--out")
    g.set_defaults(fn=cmd_grid)

    m = sub.add_parser("montage", help="varias imagenes en una sola")
    m.add_argument("ref")
    m.add_argument("others", nargs="*")
    m.add_argument("--cols", type=int, default=0)
    m.add_argument("--labels")
    m.add_argument("--max", type=int, default=384)
    m.add_argument("--out")
    m.set_defaults(fn=cmd_montage)

    s = sub.add_parser("sheet", help="hoja de contacto / frames de gif")
    s.add_argument("pattern", help="glob de ficheros o un .gif")
    s.add_argument("--cols", type=int, default=3)
    s.add_argument("--tile", type=int, default=300)
    s.add_argument("--frames", type=int, default=8)
    s.add_argument("--out")
    s.set_defaults(fn=cmd_sheet)

    d = sub.add_parser("diff", help="panel A|B|overlay + metricas")
    d.add_argument("a")
    d.add_argument("b")
    d.add_argument("--align", choices=["none", "silhouette"], default="none")
    d.add_argument("--max", type=int, default=400)
    d.add_argument("--out")
    d.set_defaults(fn=cmd_diff)

    cv = sub.add_parser("convert", help="normaliza a PNG")
    cv.add_argument("input")
    cv.add_argument("--to", default="png")
    cv.add_argument("--rgb", action="store_true")
    cv.add_argument("--max", type=int, default=0)
    cv.add_argument("--out")
    cv.set_defaults(fn=cmd_convert)

    a = p.parse_args()
    sys.exit(a.fn(a))


if __name__ == "__main__":
    main()

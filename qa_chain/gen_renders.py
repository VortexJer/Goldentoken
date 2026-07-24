#!/usr/bin/env python3
"""Genera una cadena de 8 'renders' realistas (1920x1080) simulando el bucle
build -> view -> juzgar -> re-render (mismo nombre 'render.png' sobreescrito).
Algunas iteraciones son visualmente IDENTICAS a la anterior (rebuild sin cambio
visual) para probar el dedup por hash de contenido de `img view --hash`.
"""
import os
import shutil
from PIL import Image, ImageDraw, ImageFont

OUT = os.path.dirname(os.path.abspath(__file__))
RDIR = os.path.join(OUT, "renders")
os.makedirs(RDIR, exist_ok=True)

W, H = 1920, 1080

def font(sz):
    try:
        return ImageFont.truetype("consola.ttf", sz)
    except Exception:
        return ImageFont.load_default()

def make_render(seed_shape_x, seed_color, dim_label, note):
    im = Image.new("RGB", (W, H), (235, 236, 240))
    d = ImageDraw.Draw(im)
    # "suelo" y sombra
    d.rectangle([0, H - 200, W, H], fill=(210, 212, 218))
    # cuerpo principal (una "pieza" tipo enclosure)
    bx0, by0 = seed_shape_x, 300
    bx1, by1 = seed_shape_x + 700, 780
    d.rounded_rectangle([bx0, by0, bx1, by1], radius=40, fill=seed_color, outline=(20, 20, 24), width=4)
    # un taladro / feature
    cx, cy = bx0 + 550, by0 + 120
    d.ellipse([cx - 30, cy - 30, cx + 30, cy + 30], fill=(30, 30, 34))
    # cota de dimension
    d.line([(bx0, by1 + 40), (bx1, by1 + 40)], fill=(180, 20, 20), width=2)
    d.text((bx0, by1 + 45), dim_label, fill=(180, 20, 20), font=font(28))
    d.text((40, 40), note, fill=(30, 30, 34), font=font(30))
    return im

# 8 iteraciones. dup=True => copia EXACTA de bytes de la iteracion anterior
# (rebuild sin cambio visual real, para probar hash dedup).
plan = [
    dict(i=1, x=430, color=(120, 140, 210), dim="700.0 mm", note="iter1 base", dup=False),
    dict(i=2, x=520, color=(120, 140, 210), dim="700.0 mm", note="iter2 movido +90mm", dup=False),
    dict(i=3, x=520, color=(120, 140, 210), dim="700.0 mm", note="iter3 rebuild (sin cambio)", dup=True),
    dict(i=4, x=520, color=(120, 140, 210), dim="742.5 mm", note="iter4 cota corregida", dup=False),
    dict(i=5, x=520, color=(120, 140, 210), dim="742.5 mm", note="iter5 rebuild (sin cambio)", dup=True),
    dict(i=6, x=520, color=(90, 170, 120), dim="742.5 mm", note="iter6 color cambiado", dup=False),
    dict(i=7, x=520, color=(90, 170, 120), dim="742.5 mm", note="iter7 taladro reubicado", dup=False, extra_hole=True),
    dict(i=8, x=520, color=(90, 170, 120), dim="742.5 mm", note="iter7 taladro reubicado", dup=True, extra_hole=True),
]

manifest = []
prev_path = None
for step in plan:
    i = step["i"]
    numbered = os.path.join(RDIR, f"iter{i:02d}.png")
    working = os.path.join(RDIR, "render.png")  # SIEMPRE el mismo nombre (overwrite)
    if step["dup"]:
        shutil.copyfile(prev_path, numbered)
    else:
        im = make_render(step["x"], step["color"], step["dim"], step["note"])
        if step.get("extra_hole"):
            d = ImageDraw.Draw(im)
            d.ellipse([step["x"] + 150, 650, step["x"] + 210, 710], fill=(30, 30, 34))
        im.save(numbered)
    shutil.copyfile(numbered, working)
    manifest.append(dict(i=i, numbered=numbered, working=working, dup=step["dup"], note=step["note"]))
    prev_path = numbered

import json
with open(os.path.join(OUT, "manifest.json"), "w", encoding="utf-8") as f:
    json.dump(manifest, f, indent=2)

print(f"Generadas {len(plan)} iteraciones en {RDIR}")
for m in manifest:
    sz = os.path.getsize(m["numbered"])
    print(f"  iter{m['i']:02d} dup={m['dup']} bytes={sz} note={m['note']}")

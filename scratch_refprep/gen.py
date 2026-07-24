#!/usr/bin/env python3
"""Genera fotos sinteticas con sujeto de forma conocida sobre fondos variados."""
import json
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT = os.path.dirname(os.path.abspath(__file__))
W, H = 600, 400

# Sujeto: cuerpo rect (150,100)-(450,300) + "piloto" rojo (400,150)-(440,190)
BODY_BOX = (150, 100, 450, 300)   # x0,y0,x1,y1 inclusive-ish
FEAT_BOX = (400, 150, 440, 190)
BODY_COLOR = (70, 90, 160)   # azul acero, no gris puro
FEAT_COLOR = (200, 30, 30)   # rojo piloto

GT = {}

def base_canvas(bg_fill):
    im = Image.new("RGB", (W, H), bg_fill)
    return im

def draw_subject(im, body_color=BODY_COLOR, feat_color=FEAT_COLOR):
    d = ImageDraw.Draw(im)
    d.rectangle(BODY_BOX, fill=body_color)
    d.rectangle(FEAT_BOX, fill=feat_color)
    return im

def expected_bbox():
    # bbox del sujeto completo = union body+feat = body (feat esta dentro en x pero mismo y range es subset)
    x0 = min(BODY_BOX[0], FEAT_BOX[0]); y0 = min(BODY_BOX[1], FEAT_BOX[1])
    x1 = max(BODY_BOX[2], FEAT_BOX[2]); y1 = max(BODY_BOX[3], FEAT_BOX[3])
    return (x0, y0, x1, y1)

def wh_from_bbox(bb):
    x0, y0, x1, y1 = bb
    return (x1 - x0), (y1 - y0)

cases = {}

# 1. verde estudio uniforme
im = base_canvas((40, 180, 60)); draw_subject(im)
cases["01_green_studio"] = dict(img=im, bg="green")

# 2. blanco uniforme
im = base_canvas((250, 250, 250)); draw_subject(im)
cases["02_white_studio"] = dict(img=im, bg="white")

# 3. gris uniforme
im = base_canvas((150, 150, 150)); draw_subject(im)
cases["03_gray_studio"] = dict(img=im, bg="gray")

# 4. oscuro uniforme
im = base_canvas((20, 20, 20)); draw_subject(im)
cases["04_dark_studio"] = dict(img=im, bg="dark")

# 5. bajo contraste: fondo gris muy parecido al cuerpo azulado (mismo luminance approx)
im = base_canvas((95, 100, 130)); draw_subject(im, body_color=(70, 90, 160))
cases["05_low_contrast"] = dict(img=im, bg="auto")

# 6. blanco con sombra radial bajo el objeto (gradiente blanco->gris)
im = base_canvas((250, 250, 250))
# sombra: gradiente radial oscureciendo zona inferior-central antes de dibujar sujeto
arr = np.asarray(im).astype(np.float32)
yy, xx = np.mgrid[0:H, 0:W]
cx, cy = 300, 340
dist = np.sqrt((xx - cx) ** 2 + ((yy - cy) * 1.5) ** 2)
shadow = np.clip(1 - dist / 260, 0, 1) * 90  # hasta -90 en el centro de la sombra
for c in range(3):
    arr[..., c] -= shadow
arr = np.clip(arr, 0, 255).astype(np.uint8)
im = Image.fromarray(arr)
draw_subject(im)
cases["06_white_with_shadow"] = dict(img=im, bg="white")

# 7. fondo gris con vignette (esquinas mas oscuras que el centro) -> stress para auto (referencia = esquinas)
im = base_canvas((150, 150, 150))
arr = np.asarray(im).astype(np.float32)
yy, xx = np.mgrid[0:H, 0:W]
cx, cy = W / 2, H / 2
dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
maxd = np.sqrt(cx ** 2 + cy ** 2)
vig = (dist / maxd) * 70  # esquinas hasta -70 respecto centro
for c in range(3):
    arr[..., c] -= vig
arr = np.clip(arr, 0, 255).astype(np.uint8)
im = Image.fromarray(arr)
draw_subject(im)
cases["07_vignette_gray"] = dict(img=im, bg="auto")

# 8. verde con spill/gradiente desigual (verde estudio mal iluminado, un lado mas oscuro)
im = base_canvas((40, 180, 60))
arr = np.asarray(im).astype(np.float32)
grad = np.tile(np.linspace(0, 80, W), (H, 1))
arr[..., 1] -= grad  # reduce canal G en el lado derecho -> menos verde ahi
arr = np.clip(arr, 0, 255).astype(np.uint8)
im = Image.fromarray(arr)
draw_subject(im)
cases["08_green_uneven"] = dict(img=im, bg="green")

# 9. verde con sujeto verdoso (chroma-key clasico: parte del sujeto queda "transparente")
im = base_canvas((40, 180, 60))
draw_subject(im, body_color=(60, 170, 70))  # cuerpo verde similar al fondo
cases["09_green_subject_greenish"] = dict(img=im, bg="green")

# 10. fondo con textura/ruido (suelo sucio)
rng = np.random.default_rng(42)
base = np.full((H, W, 3), 170, dtype=np.float32)
noise = rng.normal(0, 25, (H, W, 3))
arr = np.clip(base + noise, 0, 255).astype(np.uint8)
im = Image.fromarray(arr)
draw_subject(im)
cases["10_textured_noisy_bg"] = dict(img=im, bg="gray")

# guarda imagenes + ground truth
gt_bbox = expected_bbox()
gt_w, gt_h = wh_from_bbox(gt_bbox)
GT["_meta"] = dict(bbox=gt_bbox, w=gt_w, h=gt_h, body_box=BODY_BOX, feat_box=FEAT_BOX,
                    body_color=BODY_COLOR, feat_color=FEAT_COLOR, canvas=(W, H))

for name, c in cases.items():
    path = os.path.join(OUT, f"{name}.png")
    c["img"].save(path)
    GT[name] = dict(bg_correct=c["bg"], path=path)

with open(os.path.join(OUT, "ground_truth.json"), "w") as f:
    json.dump(GT, f, indent=2)

print("generated", len(cases), "cases into", OUT)
print(json.dumps(GT["_meta"], indent=2))

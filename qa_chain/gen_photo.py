#!/usr/bin/env python3
"""Genera una 'foto de estudio' sintetica (sujeto sobre fondo gris uniforme,
como una foto de recambio de eBay) a resolucion de foto de telefono real."""
import os
from PIL import Image, ImageDraw

OUT = os.path.dirname(os.path.abspath(__file__))
W, H = 3024, 4032  # tipico retrato de movil

im = Image.new("RGB", (W, H), (128, 130, 132))  # fondo gris uniforme
d = ImageDraw.Draw(im)
# "pieza" en primer plano: una carcasa con dos taladros y una nervadura
bx0, by0, bx1, by1 = 700, 1200, 2300, 2900
d.rounded_rectangle([bx0, by0, bx1, by1], radius=120, fill=(70, 55, 40), outline=(20, 15, 10), width=10)
d.ellipse([bx0 + 200, by0 + 200, bx0 + 380, by0 + 380], fill=(30, 30, 30))
d.ellipse([bx1 - 380, by1 - 380, bx1 - 200, by1 - 200], fill=(30, 30, 30))
d.line([(bx0 + 100, (by0 + by1) // 2), (bx1 - 100, (by0 + by1) // 2)], fill=(40, 30, 20), width=30)

path = os.path.join(OUT, "photo_pieza.png")
im.save(path)
print(f"foto generada: {path} {W}x{H}")

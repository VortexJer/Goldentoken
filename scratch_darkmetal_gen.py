#!/usr/bin/env python3
"""Genera renders sinteticos de metal oscuro sobre fondo oscuro para probar img.py view/convert."""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT = r"C:\Users\Joaquin ERE\Desktop\goldentokens\scratch_darkmetal"
os.makedirs(OUT, exist_ok=True)


def save(name, im):
    p = os.path.join(OUT, name)
    im.save(p)
    print(name, im.size)


def sphere_gradient(w, h, cx, cy, r, base, rim_boost, bg):
    """Esfera metalica oscura: base ~ (20,20,22) tipo, con o sin rim light brillante."""
    yy, xx = np.mgrid[0:h, 0:w]
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    mask = d <= r
    # normal z aproximada para shading esferico
    nz = np.zeros((h, w))
    inside = mask
    nz[inside] = np.sqrt(np.clip(1 - (d[inside] / r) ** 2, 0, 1))
    # luz principal desde arriba-izquierda tenue + rim light en el borde si rim_boost>0
    shade = 0.15 + 0.35 * nz  # sombreado suave, oscuro
    rim = rim_boost * np.clip(1.0 - nz, 0, 1) ** 6  # se enciende solo cerca del borde (nz->0)
    val = shade + rim
    img = np.zeros((h, w, 3), dtype=np.float32)
    for c in range(3):
        img[..., c] = bg[c]
    for c in range(3):
        img[inside, c] = np.clip(val[inside] * base[c], 0, 255)
    return img.astype(np.uint8), mask


# --- CASO 1: esfera metalica oscura CON rim light brillante sobre negro ---
w, h = 2400, 1800
bg = (8, 8, 10)
base = (60, 62, 68)  # gris metal oscuro
img, mask = sphere_gradient(w, h, w // 2, h // 2, 650, base, rim_boost=180, bg=bg)
Image.fromarray(img).save(os.path.join(OUT, "01_sphere_rim.png"))
print("01_sphere_rim.png", (w, h))

# --- CASO 2: misma esfera SIN rim light (solo gradiente sutil, bajo contraste con bg) ---
img2, mask2 = sphere_gradient(w, h, w // 2, h // 2, 650, base, rim_boost=0, bg=bg)
Image.fromarray(img2).save(os.path.join(OUT, "02_sphere_norim.png"))
print("02_sphere_norim.png", (w, h))

# --- CASO 3: ensamblaje de varias piezas metalicas oscuras solapadas sobre negro ---
w3, h3 = 2200, 1600
canvas = Image.new("RGB", (w3, h3), (6, 6, 8))
d = ImageDraw.Draw(canvas)
# tres "piezas" con grises muy cercanos entre si y al fondo
d.rectangle([300, 400, 1100, 1200], fill=(28, 28, 30))
d.ellipse([700, 300, 1500, 1100], fill=(42, 43, 48))
d.polygon([(1400, 200), (2000, 500), (1800, 1400), (1200, 1200)], fill=(35, 36, 40))
canvas = canvas.filter(ImageFilter.GaussianBlur(1.2))
canvas.save(os.path.join(OUT, "03_assembly_dark.png"))
print("03_assembly_dark.png", (w3, h3))

# --- CASO 4: panel metalico oscuro con detalles finos (agujeros, filetes 1-3px equiv) ---
w4, h4 = 2000, 1500
canvas4 = Image.new("RGB", (w4, h4), (10, 10, 12))
d4 = ImageDraw.Draw(canvas4)
d4.rectangle([200, 200, 1800, 1300], fill=(33, 34, 38))
# filete claro fino delineando el borde (1-2 px reales)
d4.rectangle([200, 200, 1800, 1300], outline=(70, 72, 78), width=2)
# agujeros de tornillo pequenos
for cx, cy in [(300, 300), (1700, 300), (300, 1200), (1700, 1200), (1000, 750)]:
    d4.ellipse([cx - 18, cy - 18, cx + 18, cy + 18], fill=(8, 8, 10), outline=(60, 62, 68), width=1)
# lineas de mecanizado finas (1px) muy sutiles
for x in range(250, 1800, 40):
    d4.line([(x, 250), (x, 1250)], fill=(38, 39, 43), width=1)
canvas4.save(os.path.join(OUT, "04_panel_thinfeatures.png"))
print("04_panel_thinfeatures.png", (w4, h4))

# --- CASO 5: gradiente casi-negro full-frame (riesgo de banding tras resize) ---
w5, h5 = 1920, 1080
yy, xx = np.mgrid[0:h5, 0:w5]
grad = 5 + 25 * (xx / w5)  # de nivel 5 a nivel 30 aprox, muy sutil
img5 = np.stack([grad, grad * 1.02, grad * 1.05], axis=-1)
img5 = np.clip(img5, 0, 255).astype(np.uint8)
Image.fromarray(img5).save(os.path.join(OUT, "05_gradient_banding.png"))
print("05_gradient_banding.png", (w5, h5))

# --- CASO 6: escena HD con objeto metalico oscuro en una esquina (para crop) ---
w6, h6 = 1920, 1080
canvas6 = Image.new("RGB", (w6, h6), (4, 4, 6))
d6 = ImageDraw.Draw(canvas6)
d6.rounded_rectangle([1400, 700, 1850, 1020], radius=30, fill=(30, 31, 34))
d6.ellipse([1500, 750, 1750, 970], fill=(45, 46, 52))
canvas6 = canvas6.filter(ImageFilter.GaussianBlur(0.8))
canvas6.save(os.path.join(OUT, "06_hd_scene.png"))
print("06_hd_scene.png", (w6, h6))

# --- CASO 7: imagen de referencia para prueba de --max (mismo sphere_rim, distintos max) ---
# reutiliza 01_sphere_rim.png

# --- CASO 8a: RGBA con fondo transparente, subyacente NEGRO bajo alpha=0 (caso comun/benigno) ---
w8, h8 = 1600, 1200
rgba_black = np.zeros((h8, w8, 4), dtype=np.uint8)
yy, xx = np.mgrid[0:h8, 0:w8]
cx, cy, r = w8 // 2, h8 // 2, 400
d8 = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
mask8 = d8 <= r
rgba_black[..., 3] = 0
rgba_black[mask8, 3] = 255
rgba_black[mask8, 0] = 32
rgba_black[mask8, 1] = 33
rgba_black[mask8, 2] = 37
# bajo alpha=0 el RGB subyacente ya es (0,0,0) por defecto (np.zeros)
Image.fromarray(rgba_black, mode="RGBA").save(os.path.join(OUT, "08a_rgba_transparent_blackunder.png"))
print("08a_rgba_transparent_blackunder.png", (w8, h8))

# --- CASO 8b: RGBA con fondo transparente, subyacente BLANCO bajo alpha=0 (exportador tipo "premultiplied inverso") ---
rgba_white = np.zeros((h8, w8, 4), dtype=np.uint8)
rgba_white[..., 0] = 255
rgba_white[..., 1] = 255
rgba_white[..., 2] = 255
rgba_white[..., 3] = 0
rgba_white[mask8, 3] = 255
rgba_white[mask8, 0] = 32
rgba_white[mask8, 1] = 33
rgba_white[mask8, 2] = 37
Image.fromarray(rgba_white, mode="RGBA").save(os.path.join(OUT, "08b_rgba_transparent_whiteunder.png"))
print("08b_rgba_transparent_whiteunder.png", (w8, h8))

# --- CASO 9: crop de zona oscura para probar grid overlay ---
# reutiliza 04_panel_thinfeatures.png con --box-frac

# --- CASO 10: dos renders casi identicos de metal oscuro con un defecto pequeno (para diff) ---
w10, h10 = 1800, 1400
def make_panel(defect=False):
    c = Image.new("RGB", (w10, h10), (9, 9, 11))
    dd = ImageDraw.Draw(c)
    dd.rectangle([250, 250, 1550, 1150], fill=(36, 37, 41))
    dd.rectangle([250, 250, 1550, 1150], outline=(65, 67, 72), width=2)
    if defect:
        # pequeno rayon/abolladura: mancha ligeramente mas clara
        dd.ellipse([900, 650, 980, 700], fill=(70, 60, 55))
    return c

make_panel(False).save(os.path.join(OUT, "10a_panel_ok.png"))
make_panel(True).save(os.path.join(OUT, "10b_panel_defect.png"))
print("10a/10b panel diff pair", (w10, h10))

print("DONE")

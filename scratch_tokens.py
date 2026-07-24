import os
from PIL import Image

def rescale(w, h):
    scale = 1.0
    if max(w, h) > 1568:
        scale = 1568 / max(w, h)
    w2, h2 = w * scale, h * scale
    if w2 * h2 > 1192464:
        scale2 = (1192464 / (w2 * h2)) ** 0.5
        w2, h2 = w2 * scale2, h2 * scale2
    return w2, h2

def tokens(w, h):
    w2, h2 = rescale(w, h)
    return (w2 * h2) / 750

files = [
    ("01 sphere_rim ORIGINAL", r"scratch_darkmetal\01_sphere_rim.png"),
    ("01 sphere_rim VIEW",     r"scratch_darkmetal\.imgout\01_sphere_rim.view.png"),
    ("02 sphere_norim ORIGINAL", r"scratch_darkmetal\02_sphere_norim.png"),
    ("02 sphere_norim VIEW",     r"scratch_darkmetal\.imgout\02_sphere_norim.view.png"),
    ("03 assembly ORIGINAL", r"scratch_darkmetal\03_assembly_dark.png"),
    ("03 assembly VIEW",     r"scratch_darkmetal\.imgout\03_assembly_dark.view.png"),
    ("04 panel ORIGINAL", r"scratch_darkmetal\04_panel_thinfeatures.png"),
    ("04 panel VIEW768",  r"scratch_darkmetal\.imgout\04_panel_thinfeatures.view.png"),
    ("04 panel VIEW384",  r"scratch_darkmetal\04b_panel_max384.png"),
    ("05 gradient ORIGINAL", r"scratch_darkmetal\05_gradient_banding.png"),
    ("05 gradient VIEW",     r"scratch_darkmetal\.imgout\05_gradient_banding.view.png"),
    ("06 hd_scene ORIGINAL (baseline, to find obj)", r"scratch_darkmetal\06_hd_scene.png"),
    ("06 hd_scene CROP",     r"scratch_darkmetal\.imgout\06_hd_scene.crop.png"),
    ("08a rgba-black ORIGINAL", r"scratch_darkmetal\08a_rgba_transparent_blackunder.png"),
    ("08a rgba-black VIEW",     r"scratch_darkmetal\.imgout\08a_rgba_transparent_blackunder.view.png"),
    ("08a rgba-black CONVERT(no-max)", r"scratch_darkmetal\.imgout\08a_rgba_transparent_blackunder.conv.png"),
    ("08b rgba-white ORIGINAL", r"scratch_darkmetal\08b_rgba_transparent_whiteunder.png"),
    ("08b rgba-white VIEW",     r"scratch_darkmetal\.imgout\08b_rgba_transparent_whiteunder.view.png"),
    ("08b rgba-white CONVERT(no-max)", r"scratch_darkmetal\.imgout\08b_rgba_transparent_whiteunder.conv.png"),
    ("10a panel_ok ORIGINAL", r"scratch_darkmetal\10a_panel_ok.png"),
    ("10b panel_defect ORIGINAL", r"scratch_darkmetal\10b_panel_defect.png"),
    ("10 diff PANEL (A+B+overlay in one read)", r"scratch_darkmetal\.imgout\10a_panel_ok.diff.png"),
]

base = r"C:\Users\Joaquin ERE\Desktop\goldentokens"
for label, rel in files:
    p = os.path.join(base, rel)
    if not os.path.exists(p):
        print(label, "MISSING", p)
        continue
    im = Image.open(p)
    w, h = im.size
    t = tokens(w, h)
    print(f"{label:55s} {w:5d}x{h:<5d} -> tokens~={t:8.1f}")

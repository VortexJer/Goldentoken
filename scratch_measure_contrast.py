import numpy as np
from PIL import Image

def stats(path, cx_frac=0.5, cy_frac=0.5, edge_off=0.28):
    im = np.asarray(Image.open(path).convert("RGB")).astype(np.int32)
    h, w, _ = im.shape
    cx, cy = int(w*cx_frac), int(h*cy_frac)
    center = im[cy, cx]
    bg = im[5, 5]
    # sample a ring near the object edge (radius ~ edge_off*min(w,h) from center horizontally)
    ex = int(cx + edge_off*min(w,h))
    edge_in = im[cy, ex-3] if ex-3 < w else None
    edge_out = im[cy, min(ex+15, w-1)]
    print(f"{path}: size={w}x{h} bg={tuple(bg)} center={tuple(center)} edge_in~{tuple(edge_in) if edge_in is not None else None} edge_out~{tuple(edge_out)}")
    print(f"   |center-bg| sum = {np.abs(center-bg).sum()}   |edge_in-edge_out| sum = {np.abs(edge_in-edge_out).sum() if edge_in is not None else 'n/a'}")

for p in [
    r"C:\Users\Joaquin ERE\Desktop\goldentokens\scratch_darkmetal\02_sphere_norim.png",
    r"C:\Users\Joaquin ERE\Desktop\goldentokens\scratch_darkmetal\.imgout\02_sphere_norim.view.png",
    r"C:\Users\Joaquin ERE\Desktop\goldentokens\scratch_darkmetal\07c_norim_max384.png",
]:
    stats(p)

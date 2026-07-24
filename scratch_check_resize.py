import numpy as np
from PIL import Image

src = r"C:\Users\Joaquin ERE\Desktop\goldentokens\scratch_darkmetal\08b_rgba_transparent_whiteunder.png"
im = Image.open(src)
print("mode", im.mode, im.size)
a0 = np.asarray(im)
print("corner before resize RGBA:", a0[5,5])

resized = im.resize((768,576), Image.LANCZOS)
a1 = np.asarray(resized)
print("corner after LANCZOS resize RGBA:", a1[5,5])

rgb = resized.convert("RGB")
a2 = np.asarray(rgb)
print("corner after convert(RGB) post-resize:", a2[5,5])

# also test convert to RGB BEFORE resize (this is what cmd_convert does with --max, order differs)
rgb_first = im.convert("RGB")
a3 = np.asarray(rgb_first)
print("corner convert(RGB) on ORIGINAL (no resize):", a3[5,5])

rgb_first_resized = rgb_first.resize((768,576), Image.LANCZOS)
a4 = np.asarray(rgb_first_resized)
print("corner convert(RGB) THEN resize:", a4[5,5])

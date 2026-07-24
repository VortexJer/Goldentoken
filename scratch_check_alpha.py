import numpy as np
from PIL import Image

src = r"C:\Users\Joaquin ERE\Desktop\goldentokens\scratch_darkmetal\08b_rgba_transparent_whiteunder.png"
view = r"C:\Users\Joaquin ERE\Desktop\goldentokens\scratch_darkmetal\.imgout\08b_rgba_transparent_whiteunder.view.png"
conv = r"C:\Users\Joaquin ERE\Desktop\goldentokens\scratch_darkmetal\.imgout\08b_rgba_transparent_whiteunder.conv.png"

im_src = Image.open(src)
print("src mode:", im_src.mode, im_src.size)
a = np.asarray(im_src)
print("src corner pixel (RGBA):", a[5,5])

im_view = Image.open(view)
print("view mode:", im_view.mode, im_view.size)
av = np.asarray(im_view.convert("RGB"))
print("view corner pixel (RGB):", av[5,5])

im_conv = Image.open(conv)
print("conv mode:", im_conv.mode, im_conv.size)
ac = np.asarray(im_conv.convert("RGB"))
print("conv corner pixel (RGB):", ac[5,5])

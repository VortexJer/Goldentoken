import hashlib
import io
import time
from PIL import Image, PngImagePlugin

im = Image.new("RGB", (800, 600), (100, 120, 200))

def sha_of_save(path, meta_ts):
    info = PngImagePlugin.PngInfo()
    info.add_text("render_timestamp", meta_ts)
    im.save(path, pnginfo=info)
    h = hashlib.sha1()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()

s1 = sha_of_save("meta1.png", "2026-07-24T10:00:00")
time.sleep(0.05)
s2 = sha_of_save("meta2.png", "2026-07-24T10:00:05")

print("pixels identicos, metadata (timestamp) distinta:")
print("sha1 archivo1:", s1)
print("sha1 archivo2:", s2)
print("MISMO sha pese a pixeles identicos?" , s1 == s2)

# y sin pnginfo, guardando dos veces "sin cambios" reales
im.save("plain1.png")
im.save("plain2.png")
h1 = hashlib.sha1(open("plain1.png","rb").read()).hexdigest()
h2 = hashlib.sha1(open("plain2.png","rb").read()).hexdigest()
print("\nsin metadata extra, guardado 2x el mismo objeto:")
print("sha1 plain1:", h1, "plain2:", h2, "iguales?", h1 == h2)
